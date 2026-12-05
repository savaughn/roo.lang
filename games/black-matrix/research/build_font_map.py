#!/usr/bin/env python3
"""Build a glyph-index -> Unicode map for the native Black/Matrix font.

Sources, highest confidence first:
  1. reviewed maps (japanese-kana, japanese-extra-glyphs, latin-glyphs) and a
     small table of eye-checked symbols (VISUAL below)
  2. the kanji block, aligned monotonically against the JIS X 0208 kanji order
     (level 1 then level 2) with dynamic programming. Scores are shape
     similarity of the native 16x12 bitmap against locally rendered reference
     fonts. Reviewed kanji are fixed points. Confidence comes from max-marginals:
     the score lost when this glyph is forced to its best alternative.
  3. unreviewed non-kanji glyphs: nearest shape among JIS symbol rows and ASCII.

Everything here is shape matching. The map stores no bitmaps or game text.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT.parents[1]
sys.path.insert(0, str(PROJECT / 'research'))
import transcribe_scenario as ts

FONT_BIN = ROOT / 'build/black-matrix/rerelease-font.bin'
OUT_MAP = PROJECT / 'translation/japanese-font-map.json'
OUT_DIR = ROOT / 'build/black-matrix/font-map'
KANJI_FIRST, KANJI_LAST = 304, 1743
# 304..1568 follow JIS order (level 1 reading order to 腕 at 1552, then a sparse level 2 run in
# radical order); 1569..1743 are common kanji in no JIS order (checked by eye) and are matched by shape only.
ORDERED_LAST = 1568
HIRAGINO = '/System/Library/Fonts/'
DEFAULT_FONTS = [HIRAGINO + 'ヒラギノ角ゴシック W3.ttc', HIRAGINO + 'ヒラギノ角ゴシック W5.ttc']
SKIP_PENALTY = 0.2
NEG = -1e9

# Symbols checked by eye on rendered sheets (build/black-matrix/font-map/review-*.png)
# against the 1bpp bitmaps. These override unreviewed shape guesses and, where noted,
# disagree with latin-glyphs.json.
VISUAL = {
    0: '(', 1: '〔', 2: '[', 3: '{', 4: '〈', 5: '《', 6: '「',
    22: ')', 23: '〕', 24: ']', 25: '}', 26: '〉', 27: '》', 28: '」',
    31: '…', 33: '・', 34: ':', 35: '々', 38: '〜', 41: '×',
    1598: '祭', 1604: '凍', 1650: '諸', 1710: '砂',
    299: '○', 300: '▼', 301: '△', 302: '■',
}


def load_font(path):
    font = Path(path).read_bytes()
    if len(font) != 2048 * 24:
        raise ValueError('Unexpected font size')
    return font


def bitmaps(font):
    out = np.zeros((2048, 12, 16), dtype=np.float32)
    for g in range(2048):
        out[g] = np.asarray(Image.frombytes('1', (16, 12), font[g * 24:g * 24 + 24]).convert('L'),
                            dtype=np.float32) / 255.0
    return out


def jis_kanji():
    letters = []
    for lead in (*range(0x88, 0xa0), *range(0xe0, 0xeb)):
        for trail in range(0x40, 0xfd):
            try:
                character = bytes((lead, trail)).decode('shift_jis')
            except UnicodeDecodeError:
                continue
            if '一' <= character <= '鿿':
                letters.append(character)
    return letters


def jis_symbols():
    """JIS rows 1-8 plus ASCII: candidate pool for non-kanji glyphs."""
    pool = [chr(c) for c in range(0x21, 0x7f)]
    for lead, spans in ((0x81, [(0x40, 0xfc)]), (0x82, [(0x4f, 0x9a)]), (0x83, [(0x40, 0xd6)]),
                        (0x84, [(0x40, 0xbe)]), (0x87, [(0x40, 0x9c)])):
        for first, last in spans:
            for trail in range(first, last + 1):
                try:
                    pool.append(bytes((lead, trail)).decode('shift_jis'))
                except UnicodeDecodeError:
                    pass
    return list(dict.fromkeys(pool))


def blur(a):
    k = np.array([0.25, 0.5, 0.25], dtype=np.float32)
    for axis in (-1, -2):
        p = np.pad(a, [(0, 0)] * (a.ndim - 2) + [(1, 1) if axis == -2 else (0, 0),
                                                  (1, 1) if axis == -1 else (0, 0)])
        n = a.shape[axis]
        sl = lambda s: tuple(slice(s, s + n) if i == a.ndim + axis else slice(None) for i in range(a.ndim))
        a = k[0] * p[sl(0)] + k[1] * p[sl(1)] + k[2] * p[sl(2)]
    return a


def normalize(vec):
    vec = vec - vec.mean(axis=-1, keepdims=True)
    return vec / np.maximum(1e-6, np.linalg.norm(vec, axis=-1, keepdims=True))


def render_frames(chars, font_path, size=48):
    """Return (N,12,12) em-box renders area-averaged to 12x12 and (N,16,16) bbox renders."""
    face = ImageFont.truetype(font_path, size)
    frame = np.zeros((len(chars), 12, 12), dtype=np.float32)
    boxed = np.zeros((len(chars), 16, 16), dtype=np.float32)
    for i, ch in enumerate(chars):
        image = Image.new('L', (size + 16, size + 16))
        ImageDraw.Draw(image).text((8, 8), ch, font=face, fill=255)
        arr = np.asarray(image.crop((8, 8, 8 + size, 8 + size)), dtype=np.float32) / 255.0
        frame[i] = arr.reshape(12, size // 12, 12, size // 12).mean(axis=(1, 3))
        box = image.getbbox()
        if box:
            boxed[i] = np.asarray(image.crop(box).resize((16, 16), Image.Resampling.BILINEAR),
                                  dtype=np.float32) / 255.0
    return frame, boxed


def native_bbox_feature(bm):
    out = np.zeros((len(bm), 16, 16), dtype=np.float32)
    for g in range(len(bm)):
        ys, xs = np.nonzero(bm[g] > 0.5)
        if len(ys):
            crop = Image.fromarray((bm[g][ys.min():ys.max() + 1, xs.min():xs.max() + 1] * 255).astype(np.uint8))
            out[g] = np.asarray(crop.resize((16, 16), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    return out


class Matcher:
    """Shape similarity between native glyphs and reference characters."""

    def __init__(self, bm, fonts, cache_dir):
        self.bm, self.fonts, self.cache_dir = bm, fonts, cache_dir
        ink = bm[KANJI_FIRST:KANJI_LAST + 1]
        xs = np.arange(16)
        mass = ink.sum(axis=1)
        self.native_cx = float((mass * xs).sum() / mass.sum())
        self.native_frame = normalize(blur(bm).reshape(len(bm), -1))
        self.native_box = normalize(blur(native_bbox_feature(bm)).reshape(len(bm), -1))
        self.shifts = [(dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]

    def reference(self, chars, tag):
        key = hashlib.sha256((tag + ''.join(chars) + ''.join(self.fonts)).encode()).hexdigest()[:16]
        path = self.cache_dir / f'ref-{tag}-{key}.npz'
        if path.exists():
            z = np.load(path)
            return z['frames'], z['boxes']
        frames, boxes = [], []
        for font in self.fonts:
            f, b = render_frames(chars, font)
            frames.append(f)
            boxes.append(b)
        np.savez_compressed(path, frames=np.stack(frames), boxes=np.stack(boxes))
        return np.stack(frames), np.stack(boxes)

    def scores(self, native_ids, chars, tag):
        frames, boxes = self.reference(chars, tag)
        nat_f, nat_b = self.native_frame[native_ids], self.native_box[native_ids]
        best = None
        for fr, bx in zip(frames, boxes):
            mass = fr.sum(axis=1)
            cx = float((mass * np.arange(12)).sum() / mass.sum())
            ox = int(round(self.native_cx - cx))
            canvas = np.zeros((len(fr), 12, 16), dtype=np.float32)
            lo = max(0, ox)
            hi = min(16, ox + 12)
            canvas[:, :, lo:hi] = fr[:, :, lo - ox:hi - ox]
            box_s = nat_b @ normalize(blur(bx).reshape(len(bx), -1)).T
            frame_s = None
            for dy, dx in self.shifts:
                shifted = np.roll(np.roll(canvas, dy, axis=1), dx, axis=2)
                if dy == 1:
                    shifted[:, 0] = 0
                if dy == -1:
                    shifted[:, -1] = 0
                s = nat_f @ normalize(blur(shifted).reshape(len(shifted), -1)).T
                frame_s = s if frame_s is None else np.maximum(frame_s, s)
            total = 0.5 * (box_s + frame_s)
            best = total if best is None else np.maximum(best, total)
        return best.astype(np.float64)


def ordered_anchors(pairs):
    """Longest strictly increasing (glyph, rank) chain; returns accepted, rejected."""
    pairs = sorted(pairs)
    best = []
    chains = []
    for cur in pairs:
        prior = max((c for c in chains if c[-1][1] < cur[1]), key=len, default=[])
        chains.append([*prior, cur])
    best = max(chains, key=len, default=[])
    return best, [p for p in pairs if p not in best]


def align(scores, anchors, penalty=SKIP_PENALTY):
    """Max-marginal monotone alignment. scores: (N,R) for glyphs KANJI_FIRST+i.

    anchors: {row: rank} fixed points. Returns (rank or -1, margin, best_total)
    per row, where margin is the optimum minus the best solution that changes
    this glyph's decision.
    """
    n, r = scores.shape
    s = scores.copy()
    skip_ok = np.ones(n, dtype=bool)
    for row, rank in anchors.items():
        keep = s[row, rank]
        s[row, :] = NEG
        s[row, rank] = keep
        skip_ok[row] = False
    fwd = np.full((n + 1, r + 1), NEG)  # fwd[i][k]: first i glyphs, ranks < k
    fwd[0, :] = 0.0
    for i in range(n):
        prev = fwd[i]
        take = s[i] + prev[:-1]
        skip = prev[1:] + penalty if skip_ok[i] else np.full(r, NEG)
        cur = np.maximum(take, skip)
        fwd[i + 1, 1:] = np.maximum.accumulate(cur)
        fwd[i + 1, 0] = fwd[i, 0] + penalty if skip_ok[i] else NEG
    bwd = np.full((n + 2, r + 2), NEG)  # bwd[i][k]: glyphs i.. , ranks >= k
    bwd[n, :] = 0.0
    bwd[n + 1, :] = 0.0
    for i in range(n - 1, -1, -1):
        nxt = bwd[i + 1]
        take = s[i] + nxt[1:r + 1]
        skip = nxt[:r] + penalty if skip_ok[i] else np.full(r, NEG)
        cur = np.maximum(take, skip)
        bwd[i, :r] = np.maximum.accumulate(cur[::-1])[::-1]
        bwd[i, r] = nxt[r] + penalty if skip_ok[i] else NEG
    optimum = fwd[n, r]
    out = []
    for i in range(n):
        total = s[i] + fwd[i, :r] + bwd[i + 1, 1:r + 1]
        # skip: ranks < k before, >= k after, any split point
        skip_total = (np.max(fwd[i, :r + 1] + bwd[i + 1, :r + 1]) + penalty) if skip_ok[i] else NEG
        ordered = np.argsort(total)[::-1]
        top, second = ordered[0], ordered[1]
        if skip_total > total[top]:
            out.append((-1, float(skip_total - total[top]), float(skip_total)))
        else:
            runner = max(total[second], skip_total)
            out.append((int(top), float(total[top] - runner), float(total[top])))
    return out, float(optimum)


def run_alignment(matcher, letters, anchors_all, held=()):
    ids = np.arange(KANJI_FIRST, ORDERED_LAST + 1)
    scores = matcher.scores(ids, letters, 'kanji')
    anchors = {g - KANJI_FIRST: rank for g, rank in anchors_all.items() if g not in held}
    result, optimum = align(scores, anchors)
    return result, scores


THRESHOLDS = (0.0, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.75, 1.0)


def margin_table(folds):
    rows = [(m, ok) for fold in folds for _, ok, m, _ in fold]
    table = []
    for t in THRESHOLDS:
        sel = [ok for m, ok in rows if m >= t]
        table.append(dict(margin_at_least=t, n=len(sel), accuracy=round(sum(sel) / len(sel), 3) if sel else None))
    return table


def calibrate(table, target=0.95):
    """Smallest margin whose held-out accuracy reaches the target (>= 10 samples)."""
    for row in table:
        if row['n'] >= 10 and row['accuracy'] >= target:
            return row['margin_at_least']
    return THRESHOLDS[-1]


def tail_validation(matcher, letters, glyphs, ranks, scores_cache, trials=6, size=175):
    """Simulate the unordered tail on glyphs whose identity is trusted.

    Truth = reviewed anchors plus aligned glyphs with margin >= 0.3. Each trial hides
    `size` of them, removes all other trusted kanji from the candidate pool (as the real
    run does for the ordered block) and records argmax correctness against margin.
    """
    trusted = [g for g, v in glyphs.items() if KANJI_FIRST <= g <= ORDERED_LAST and v['char'] in ranks
               and (v['confidence'] == 'anchor' or (v['confidence'] == 'aligned-high' and v['margin'] >= 0.3))]
    ids = np.array(sorted(trusted))
    scores = matcher.scores(ids, letters, 'kanji')
    pool_rank = {g: ranks[glyphs[g]['char']] for g in trusted}
    rng = random.Random(7)
    rows = []
    for _ in range(trials):
        held = set(rng.sample(sorted(trusted), min(size, len(trusted) // 2)))
        free = np.ones(len(letters), dtype=bool)
        for g in trusted:
            if g not in held:
                free[pool_rank[g]] = False
        for g in held:
            row = int(np.searchsorted(ids, g))
            sc = np.where(free, scores[row], -9)
            top = np.argsort(sc)[::-1][:2]
            rows.append((float(sc[top[0]] - sc[top[1]]), int(top[0]) == pool_rank[g]))
    table = []
    for t in (0.0, 0.02, 0.05, 0.1, 0.15, 0.2, 0.3):
        sel = [ok for m, ok in rows if m >= t]
        table.append(dict(margin_at_least=t, n=len(sel), accuracy=round(sum(sel) / len(sel), 3) if sel else None))
    threshold = next((r['margin_at_least'] for r in table if r['n'] >= 30 and r['accuracy'] >= 0.95), 0.3)
    return table, threshold


def review_sheets(bm, glyphs, out_dir, fonts, per_sheet=40, sheets=3):
    """Native bitmap | chosen candidate | next shapes, lowest margin first (used glyphs)."""
    low = sorted((g for g, v in glyphs.items() if v['confidence'] in ('aligned-low', 'shape-low', 'unmapped')
                  and v.get('records_using')), key=lambda g: glyphs[g].get('margin', 0))
    face = ImageFont.truetype(fonts[0], 36)
    label = ImageFont.load_default()
    paths = []
    for n in range(sheets):
        chunk = low[n * per_sheet:(n + 1) * per_sheet]
        if not chunk:
            break
        cols, cw, ch = 4, 250, 66
        rows = (len(chunk) + cols - 1) // cols
        im = Image.new('RGB', (cols * cw, rows * ch), (24, 24, 24))
        d = ImageDraw.Draw(im)
        for i, g in enumerate(chunk):
            x, y = (i % cols) * cw, (i // cols) * ch
            v = glyphs[g]
            nat = Image.fromarray((bm[g] * 255).astype(np.uint8)).resize((64, 48), Image.Resampling.NEAREST)
            im.paste(Image.merge('RGB', [nat] * 3), (x + 4, y + 10))
            d.text((x + 4, y), f'{g}', fill=(120, 160, 255), font=label)
            for k, ch_ in enumerate([v['char']] + list(v.get('nearest_shapes', []))[:1]):
                if ch_ is None:
                    continue
                d.text((x + 76 + 50 * k, y + 8), ch_, font=face, fill=(255, 255, 255) if k == 0 else (150, 150, 150))
            d.text((x + 76, y + 52), f"m={v.get('margin')} n={v.get('records_using')}", fill=(200, 200, 90), font=label)
        path = out_dir / f'review-{n}.png'
        im.save(path)
        paths.append(str(path))
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--font-bin', type=Path, default=FONT_BIN)
    parser.add_argument('--image', type=Path, default=ts.DEFAULT_IMAGE)
    parser.add_argument('--records', type=Path, default=ts.DEFAULT_RECORDS)
    parser.add_argument('--reference-font', action='append', help='repeatable; default Hiragino Kaku Gothic W3+W5')
    parser.add_argument('--out', type=Path, default=OUT_MAP)
    parser.add_argument('--out-dir', type=Path, default=OUT_DIR)
    parser.add_argument('--folds', type=int, default=5, help='held-out fraction is 1/folds')
    parser.add_argument('--seed', type=int, default=1)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    font = load_font(args.font_bin)
    sha = hashlib.sha256(font).hexdigest()
    reviewed = {}
    for name in ('latin-glyphs.json', 'japanese-kana.json', 'japanese-extra-glyphs.json'):
        data = json.loads((PROJECT / 'translation' / name).read_text())
        if data['font_sha256'] != sha:
            raise ValueError(f'{name} refers to a different font')
        for key, value in data['glyphs'].items():
            g, ch = (int(key), value) if name != 'latin-glyphs.json' else (value, key)
            if g in reviewed and reviewed[g][0] != ch:
                raise ValueError(f'Conflict at glyph {g}')
            reviewed[g] = (ch, name.removesuffix('.json'))
    glyphs, conflicts = {}, []
    for g, (ch, src) in reviewed.items():
        glyphs[g] = dict(char=ch, confidence='anchor', method=f'reviewed:{src}')
    for g, ch in VISUAL.items():
        if g in glyphs and glyphs[g]['char'] != ch:
            conflicts.append(dict(glyph=g, reviewed=glyphs[g]['char'], visual=ch))
        glyphs[g] = dict(char=ch, confidence='visual', method='eye-check of rendered bitmap sheet')
        if conflicts and conflicts[-1]['glyph'] == g:
            glyphs[g]['overrides'] = conflicts[-1]['reviewed']

    bm = bitmaps(font)
    fonts = args.reference_font or DEFAULT_FONTS
    matcher = Matcher(bm, fonts, args.out_dir)
    letters = jis_kanji()
    ranks = {c: i for i, c in enumerate(letters)}
    pairs = [(g, ranks[ch]) for g, (ch, src) in reviewed.items()
             if ch in ranks and KANJI_FIRST <= g <= ORDERED_LAST]
    accepted, rejected = ordered_anchors(pairs)
    anchors = dict(accepted)

    # held-out validation: k folds, each anchor predicted once from the rest
    rng = random.Random(args.seed)
    order = [g for g, _ in accepted]
    rng.shuffle(order)
    folds = []
    for k in range(args.folds):
        held = set(order[k::args.folds])
        result, scores = run_alignment(matcher, letters, anchors, held)
        fold = []
        for g in held:
            rank, margin, _ = result[g - KANJI_FIRST]
            fold.append((g, rank == anchors[g], margin, rank))
        folds.append(fold)
    # stress regime for calibration: hide half the anchors (3 seeds x 2 folds) so margins
    # reflect the sparser anchor coverage that unreviewed glyphs actually see
    stress = []
    for seed in range(3):
        shuffled = list(order)
        random.Random(100 + seed).shuffle(shuffled)
        for k in range(2):
            held = set(shuffled[k::2])
            res, _ = run_alignment(matcher, letters, anchors, held)
            stress.append([(g, res[g - KANJI_FIRST][0] == anchors[g], res[g - KANJI_FIRST][1],
                            res[g - KANJI_FIRST][0]) for g in held])
    stress_table = margin_table(stress)
    # floor: anchors are frequent, distinctive glyphs, so held-out accuracy is optimistic
    threshold = max(calibrate(stress_table), 0.1)
    fold_table = margin_table(folds)
    checked = sum(len(f) for f in folds)
    correct = sum(ok for f in folds for _, ok, _, _ in f)

    # real run with every anchor fixed
    result, scores = run_alignment(matcher, letters, anchors)
    for i, (rank, margin, total) in enumerate(result):
        g = KANJI_FIRST + i
        if g in glyphs or rank < 0:
            if rank < 0 and g not in glyphs:
                glyphs[g] = dict(char=None, confidence='unmapped', method='skipped by alignment (not JIS kanji or blank)',
                                 margin=round(margin, 3))
            continue
        top = np.argsort(scores[i])[::-1][:3]
        glyphs[g] = dict(char=letters[rank], confidence='aligned-high' if margin >= threshold else 'aligned-low',
                         method='jis-order-dp+shape', margin=round(margin, 3),
                         score=round(float(scores[i, rank]), 3),
                         nearest_shapes=[letters[j] for j in top if j != rank][:2])

    # unordered tail: nearest shape among kanji not already claimed by the ordered block
    claimed = {v['char'] for v in glyphs.values()
               if v['confidence'] in ('anchor', 'aligned-high') and v['char'] in ranks}
    free = np.array([c not in claimed for c in letters])
    tail_ids = np.arange(ORDERED_LAST + 1, KANJI_LAST + 1)
    tail_scores = matcher.scores(tail_ids, letters, 'kanji')
    tail_table, tail_thr = tail_validation(matcher, letters, glyphs, ranks, None)
    tail_thr = max(tail_thr, 0.1)  # same optimism floor as the ordered block
    for row, g in enumerate(tail_ids):
        if g in glyphs:
            continue
        sc = np.where(free, tail_scores[row], -9)
        top = np.argsort(sc)[::-1][:3]
        margin = float(sc[top[0]] - sc[top[1]])
        glyphs[int(g)] = dict(char=letters[top[0]],
                              confidence='shape-high' if margin >= tail_thr else 'shape-low',
                              method='nearest-shape (unordered tail) excluding kanji claimed by ordered block',
                              margin=round(margin, 3), score=round(float(sc[top[0]]), 3),
                              nearest_shapes=[letters[j] for j in top[1:]])

    # non-kanji glyphs: nearest shape over JIS symbol rows (unordered)
    pool = jis_symbols()
    rest = [g for g in range(KANJI_FIRST) if g not in glyphs]
    rest += [g for g in range(KANJI_LAST + 1, 2048) if g not in glyphs]
    # skip empty cells and the repeated placeholder tile
    blank = [g for g in rest if bm[g].sum() == 0]
    pattern = Counter(bm[g].tobytes() for g in rest if bm[g].sum() > 0)
    placeholder_bytes = pattern.most_common(1)[0][0]
    placeholders = [g for g in rest if bm[g].sum() > 0 and bm[g].tobytes() == placeholder_bytes]
    for g in blank:
        glyphs[g] = dict(char=' ', confidence='visual', method='all-zero bitmap (blank)')
    for g in placeholders:
        glyphs[g] = dict(char=None, confidence='placeholder', method='repeated swirl placeholder tile')
    todo = [g for g in rest if g not in glyphs and g < 1744 + 0]
    todo = [g for g in rest if g not in glyphs]
    if todo:
        sc = matcher.scores(np.array(todo), pool, 'symbols')
        for row, g in enumerate(todo):
            order_ = np.argsort(sc[row])[::-1]
            margin = float(sc[row, order_[0]] - sc[row, order_[1]])
            glyphs[g] = dict(char=pool[order_[0]], confidence='shape-low', method='nearest-shape (unordered) over JIS rows 1-8 + ASCII',
                             margin=round(margin, 3), score=round(float(sc[row, order_[0]]), 3),
                             nearest_shapes=[pool[j] for j in order_[1:3]])

    # usage statistics from the record list
    rows = ts.load_rows(args.records)
    scenario = ts.load_scenario(args.image)
    uniq = ts.unique_records(scenario, rows)
    used = Counter()
    for entry in uniq.values():
        used.update(t for t in set(entry['tokens']) if t < 2048)
    for g, n in used.items():
        if g in glyphs:
            glyphs[g]['records_using'] = n
    summary = {}
    for scope, subset in (('all', glyphs), ('used_in_records', {g: v for g, v in glyphs.items() if g in used}),
                          ('used_missing_from_map', None)):
        if subset is None:
            summary[scope] = sorted(g for g in used if g not in glyphs)
        else:
            summary[scope] = dict(Counter(v['confidence'] for v in subset.values()))
    high_levels = {'anchor', 'visual', 'aligned-high', 'shape-high', 'placeholder'}
    full = 0
    for entry in uniq.values():
        cells = {t for t in entry['tokens'] if t < 2048}
        if all(t in glyphs and glyphs[t]['confidence'] in high_levels and glyphs[t]['char'] is not None
               or (t in glyphs and glyphs[t]['char'] == ' ') for t in cells):
            full += 1
    validation = dict(method=f'{args.folds}-fold: each fold hides {100 // args.folds}% of reviewed kanji anchors, '
                             'aligns, checks the hidden glyphs',
                      kanji_anchors_in_chain=len(accepted), anchors_rejected_as_out_of_order=rejected,
                      held_out_checked=checked, held_out_correct=correct,
                      held_out_accuracy=round(correct / checked, 3),
                      high_confidence_margin_threshold=threshold, accuracy_by_margin_20pct_holdout=fold_table,
                      unordered_tail_threshold=tail_thr, unordered_tail_simulation=tail_table,
                      accuracy_by_margin_50pct_holdout_calibration=stress_table,
                      stress_checked=sum(len(f) for f in stress),
                      stress_correct=sum(ok for f in stress for _, ok, _, _ in f),
                      held_out_detail=[dict(glyph=g, ok=ok, margin=round(m, 3),
                                            predicted=letters[r] if r >= 0 else None, truth=letters[anchors[g]])
                                       for f in folds for g, ok, m, r in f])
    result_json = dict(
        evidence='Glyph index -> character map. anchor = reviewed bitmap check; visual = eye-checked here; '
                 'aligned-high/low = JIS-order DP + shape similarity (not listened to or verified in game); '
                 'shape-low = nearest-shape guess. Use the margin, not the character, as the trust signal.',
        font_sha256=sha, kanji_glyph_range=[KANJI_FIRST, KANJI_LAST], reference_fonts=[Path(f).name for f in fonts],
        skip_penalty=SKIP_PENALTY, summary=summary, scenario_records_all_high_confidence=full,
        scenario_records_total=len(uniq), conflicts_with_reviewed=conflicts, validation=validation,
        glyphs={str(g): glyphs[g] for g in sorted(glyphs)})
    sheets = review_sheets(bm, glyphs, args.out_dir, fonts)
    args.out.write_text(json.dumps(result_json, ensure_ascii=False, indent=1) + '\n')
    (args.out_dir / 'validation.json').write_text(json.dumps(validation, ensure_ascii=False, indent=1) + '\n')
    print(json.dumps(dict(summary=summary['all'], used=summary['used_in_records'],
                          held_out=f'{correct}/{checked}', threshold=threshold,
                          records_high=f'{full}/{len(uniq)}')))


if __name__ == '__main__':
    main()
