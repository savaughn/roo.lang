#!/usr/bin/env python3
"""Redraw the illustrated-diary pages (DIARY/ENIKKI*.BIN) with English text.

The diary text is part of each page picture. For every page this removes the
Japanese writing, restores the paper under it, and draws the English row from
games/rayearth/diary/text in a small pixel font. Pictures, page titles and
palettes are left as they are.

  diary_english.py --jp DIR_WITH_JP_DIARY_FILES --text games/rayearth/diary/text --out OUT

Writes OUT/DIARY/ENIKKI*.BIN (same size as the originals), OUT/preview/*.png
and OUT/report.json.
"""
import argparse
import json
import struct
from pathlib import Path

import numpy as np

import diary_font as font
import diary_pages as dp

W, H = dp.WIDTH, dp.HEIGHT
WRITERS = ('Hikaru', 'Umi', 'Fuu')
LINE = 16


def lum(a):
    return (a & 31) + ((a >> 5) & 31) + ((a >> 10) & 31)


class Page:
    def __init__(self, name, entry, raw):
        self.name, self.entry = name, entry
        palette, pixels = dp.split_raw(raw)
        self.palette = np.array(palette, dtype=np.uint16)
        self.index = np.frombuffer(pixels, dtype=np.uint8).reshape(H, W).copy()
        self.rgb = self.palette[self.index]

    def writer(self):
        if self.name == 'ENIKKIXX':
            return 'Kuro'
        return WRITERS[self.entry % 3]


def placeholder(name, entry):
    return (name == 'ENIKKI00' and entry in (1, 2)) or (name == 'ENIKKI29' and entry >= 3)


def counted_mode(stack, colours):
    """Per pixel, the colour from `colours` that most pages show there."""
    counts = np.stack([(stack == c).sum(axis=0) for c in colours])
    return np.array(colours, dtype=np.uint16)[counts.argmax(axis=0)], counts.max(axis=0)


def common_colours(stack, region, count):
    y0, y1, x0, x1 = region
    values, n = np.unique(stack[:, y0:y1, x0:x1], return_counts=True)
    return [int(v) for v in values[np.argsort(-n)[:count]]]


# ---------------------------------------------------------------- Hikaru
HIKARU_PAPER = (0x73df, 0x7fff, 0x6b9f, 0x675f)
HIKARU_PICTURE = (16, 122, 14, 160)     # y0, y1, x0, x1 with its shadow


def hikaru(page, ctx):
    if 'hikaru' not in ctx:
        ctx['hikaru'] = counted_mode(ctx['stacks']['Hikaru'], HIKARU_PAPER)[0]
    new = page.rgb.copy()
    zone = np.zeros((H, W), bool)
    zone[62:H, :] = True
    y0, y1, x0, x1 = HIKARU_PICTURE
    inside = page.rgb[y0 + 8:y1 - 14, x0 + 8:x1 - 14]
    no_picture = np.isin(inside, HIKARU_PAPER).mean() > 0.8
    if not no_picture:
        zone[y0:y1, x0:x1] = False
    new[zone] = ctx['hikaru'][zone]
    if no_picture:
        # No clean paper is known where the picture usually sits; the pattern
        # repeats every 32 rows, so take it from 64 rows further down.
        new[65:y1, x0:x1] = ctx['hikaru'][129:y1 + 64, x0:x1]
        new[62:65, x0:x1] = ctx['hikaru'][62:65, x1:x1 + 1]
    slots = [(22 if no_picture else 162, 302, 65 + LINE * k) for k in range(4)]
    slots += [(22, 302, 65 + LINE * k) for k in range(4, 9)]
    return new, slots, 4


# ------------------------------------------------------------------- Umi
UMI_BOX = (46, 208, 136, 296)
UMI_BANDS = (0x7bba, 0x7796)


def near(cells, colour, tol=1):
    ok = np.ones(cells.shape, bool)
    for s in (0, 5, 10):
        ok &= np.abs(((cells >> s) & 31).astype(int) - ((colour >> s) & 31)) <= tol
    return ok


def umi(page, ctx):
    y0, y1, x0, x1 = UMI_BOX
    new = page.rgb.copy()
    # Palettes differ a little from page to page: take this page's two bands.
    bands = []
    for y in (54, 70):
        values, n = np.unique(page.rgb[y:y + 4, x0:x1], return_counts=True)
        bands.append(int(values[n.argmax()]))
    band = lambda y: bands[((y - 48) // LINE) % 2]
    both = lambda cells: near(cells, bands[0]) | near(cells, bands[1])
    for y in range(y0, y1 + 4):
        row = new[y, x0 - 6:x1 + 2]
        row[ink_like(row, band(y), 0.97, 3)] = band(y)
    slots = [(139, 293, 50 + LINE * k) for k in range(10)]
    # Her signature is drawn in the lower right; stop lines short of it.
    avoid = []
    for k, (a, b, top) in enumerate(slots):
        cells = new[top + 2:top + 13, 200:x1 - 2]
        other = ~both(cells) & ~ink_like(cells, band(top + 6), 1.01, 4)
        cols = np.where(other.sum(axis=0) >= 2)[0]
        avoid.append((a, min(b, 200 + int(cols.min()) - 4) if len(cols) and k >= 5 else b, top))
    # Some pages run the last lines under a shorter picture.
    left = page.rgb[150:206, 30:126]
    rows = np.where(both(left).mean(axis=1) > 0.4)[0] + 150
    if len(rows) >= 8:
        top = int(rows.min())
        for y in range(top, 210):
            cells = new[y, 24:136]
            xs = np.where(both(cells))[0]
            if len(xs):
                seg = cells[xs.min():xs.max() + 1]
                seg[ink_like(seg, band(y), 0.93, 4)] = band(y)
        for k in range(10):
            if 50 + LINE * k + 4 >= top:
                slots[k] = (32, 293, 50 + LINE * k)
                avoid[k] = (32, avoid[k][1], avoid[k][2])
    return new, [avoid, slots], 2


# ------------------------------------------------------------------- Fuu
FUU_GREEN = 0x03e0


def ink_like(cells, background, limit=0.86, tol=2.5):
    """True where a colour is the background darkened toward black."""
    ch = [((cells >> s) & 31).astype(float) for s in (0, 5, 10)]
    bg = [float((background >> s) & 31) for s in (0, 5, 10)]
    t = sum(c for c in ch) / max(sum(bg), 1)
    ok = t < limit
    for c, b in zip(ch, bg):
        ok &= np.abs(c - t * b) <= tol
    return ok


def fuu(page, ctx):
    values, n = np.unique(page.rgb, return_counts=True)
    background = int(values[n.argmax()])
    new = page.rgb.copy()
    green = near(page.rgb, FUU_GREEN, 2)
    slots = []
    def longest(row):
        xs = np.where(green[row])[0]
        runs = []
        for x in xs:
            if runs and x - runs[-1][1] <= 12:       # small breaks: frame edge, stray pixel
                runs[-1][1] = x
            else:
                runs.append([x, x])
        runs = [r for r in runs if r[1] - r[0] >= 60]
        return max(runs, key=lambda r: r[1] - r[0]) if runs else None

    y = 40
    while y < H - 6:
        if longest(y) is None:
            y += 1
            continue
        # the ribbon is a few rows thick; use the row where it is longest
        y = max(range(y, y + 4), key=lambda r: (lambda run: run[1] - run[0] if run else -1)(longest(r)))
        a, b = longest(y)
        top = y - 14
        area = page.rgb[top:y, a:b + 1]
        mask = ink_like(area, background)
        # the ribbon's curled end is drawn in greens; never touch those
        new[top:y, a:b + 1][mask] = background
        # Strokes that ran into the ribbon: put each ribbon row back to its own colour.
        inner0, inner1 = a + (18 if a < 100 else 2), b - 16
        for r in range(y - 3, y + 5):
            seg = new[r, inner0:inner1]
            values, n = np.unique(seg, return_counts=True)
            mode = values[n.argmax()]
            seg[(seg != mode) & (lum(seg) < lum(mode))] = mode
        slots.append((a + (16 if a < 100 else 4), b - 13, top + 3))
        y += 6
    return new, slots, 0


# ------------------------------------------------------------------ Kuro
KURO_PAPER = (0x5ef7, 0x6739, 0x56d5)
KURO_RULE = 0x1ce7


def kuro(page, ctx):
    new = page.rgb.copy()
    rgb = page.rgb
    # The three paper greys shift a little with each page's palette.
    values, n = np.unique(rgb[130:206, 24:296], return_counts=True)
    light = lum(values) >= 30
    KURO_PAPER = [int(v) for v in values[light][np.argsort(-n[light])[:3]]]
    rule_values, rule_n = np.unique(rgb[175, 40:290], return_counts=True)
    KURO_RULE = int(rule_values[rule_n.argmax()])
    is_paper = np.isin(rgb, KURO_PAPER)
    paper = is_paper | (lum(rgb) < 30)
    # The paper is a 16x16 tile; rebuild it from the pixels with no writing.
    tile = np.zeros((16, 16), np.uint16)
    for ty in range(16):
        for tx in range(16):
            cells = rgb[128 + ty:208:16, 24 + tx:296:16]
            values, n = np.unique(cells[np.isin(cells, KURO_PAPER)], return_counts=True)
            tile[(128 + ty) % 16, (24 + tx) % 16] = values[n.argmax()] if len(values) else KURO_PAPER[0]
    # The picture is the block of other colours at the top left.
    busy = (~paper[44:120, :]).mean(axis=0) > 0.25
    picture_x1 = int(np.where(busy[:230])[0].max()) + 6
    rows_busy = (~paper[:, 24:picture_x1 - 6]).mean(axis=1) > 0.25
    picture_y1 = int(np.where(rows_busy[:150])[0].max()) + 4
    slots = []
    for rule in range(63, 208, LINE):
        short = rule - 13 < picture_y1
        x0 = picture_x1 if short else 24
        top = rule - 15
        for y in range(top, rule + 1):
            row = new[y, x0:302]
            dark = (lum(row) < 30) & ~is_paper[y, x0:302]
            if y == rule:
                row[dark] = KURO_RULE
            else:
                xs = np.where(dark)[0]
                row[xs] = tile[y % 16, (xs + x0) % 16]
        slots.append((x0 + 3, 293, top + 3))
    tail = new[208:214, 24:302]                      # writing that hung below the last rule
    ys, xs = np.where((lum(tail) < 30) & ~is_paper[208:214, 24:302])
    tail[ys, xs] = tile[(ys + 208) % 16, (xs + 24) % 16]
    return new, slots, 0


RENDER = {'Hikaru': hikaru, 'Umi': umi, 'Fuu': fuu, 'Kuro': kuro}


# ---------------------------------------------------------------- layout
def wrap(text, slots, bold):
    """Greedy word wrap into the slots. Returns lines or None if it overflows."""
    words = text.split()
    lines = []
    i = 0
    for x0, x1, _ in slots:
        room = x1 - x0
        line = ''
        while i < len(words):
            trial = (line + ' ' + words[i]) if line else words[i]
            if font.width(trial, bold) > room:
                break
            line = trial
            i += 1
        if not line and i < len(words):
            return None                # one word wider than the slot
        lines.append(line)
        if i == len(words):
            return lines
    return None


def nearest(palette, colour):
    exact = np.where(palette == colour)[0]
    if len(exact):
        return int(exact[0]), 0
    ch = lambda v: np.stack([(v >> s) & 31 for s in (0, 5, 10)]).astype(int)
    d = np.abs(ch(palette) - ch(np.uint16(colour))[:, None]).sum(axis=0)
    return int(d.argmin()), int(d.min())


def render(page, text, ctx):
    new, slots, y_offset = RENDER[page.writer()](page, ctx)
    choices = slots if isinstance(slots[0], list) else [slots]     # preferred layout first
    darkest = int(page.palette[lum(page.palette).argmin()])
    info = {'bold': True, 'overflow': False, 'slots': len(choices[0]), 'layout': 0}
    lines = None
    for bold in (True, False):
        for n, slots in enumerate(choices):
            lines = wrap(text, slots, bold)
            if lines is not None:
                info['bold'], info['layout'] = bold, n
                break
        if lines is not None:
            break
    if lines is None:
        info['overflow'] = True
        lines = []
    info['lines'] = len(lines)

    def put(x, y):
        if 0 <= x < W and 0 <= y < H:
            new[y, x] = darkest
    for (x0, _, top), line in zip(slots, lines):
        font.draw(put, x0, top + y_offset, line, info['bold'])

    index = page.index.copy()
    changed = new != page.rgb
    worst = 0
    cache = {}
    for colour in np.unique(new[changed]):
        cache[int(colour)] = nearest(page.palette, colour)
        worst = max(worst, cache[int(colour)][1])
    ys, xs = np.where(changed)
    for y, x in zip(ys, xs):
        index[y, x] = cache[int(new[y, x])][0]
    info['palette_error'] = worst
    raw = dp.HEADER + struct.pack('>256H', *page.palette.tolist()) + index.tobytes()
    return raw, info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--jp', required=True, help='folder with the Japanese DIARY files')
    ap.add_argument('--text', required=True, help='folder with ENIKKI*.json English rows')
    ap.add_argument('--out', required=True)
    ap.add_argument('--only', help='file stem to build, for quick previews')
    args = ap.parse_args()
    jp, out = Path(args.jp), Path(args.out)
    (out / 'DIARY').mkdir(parents=True, exist_ok=True)
    (out / 'preview').mkdir(exist_ok=True)

    files = {}
    for path in sorted(jp.glob('ENIKKI*.BIN')):
        data = path.read_bytes()
        files[path.stem] = (data, [Page(path.stem, i, dp.decompress(e)) for i, e in enumerate(dp.entries(data))])
    stacks = {}
    for writer in WRITERS:
        stacks[writer] = np.stack([p.rgb for name, (_, pages) in files.items() if name != 'ENIKKIXX'
                                   for p in pages if p.writer() == writer and not placeholder(name, p.entry)])
    ctx = {'stacks': stacks}

    report = []
    for name, (data, pages) in files.items():
        if args.only and name != args.only:
            continue
        rows = {r['id']: r for r in json.loads((Path(args.text) / f'{name}.json').read_text())['rows']}
        originals = dp.entries(data)
        entries = []
        for page in pages:
            row = rows[f'DIARY/{name}.BIN:{page.entry}']
            source = page
            if name == 'ENIKKIXX' and page.entry >= 7:
                row = rows['DIARY/ENIKKIXX.BIN:0']       # these two repeat entry 0
            if row.get('skip') or not row.get('text'):
                entries.append(originals[page.entry])
                continue
            raw, info = render(source, row['text'], ctx)
            packed = dp.compress(raw)
            assert dp.decompress(packed) == raw
            entries.append(packed)
            dp.to_image(raw).save(out / 'preview' / f'{name}_{page.entry}.png')
            report.append({'id': row['id'], 'entry': page.entry, 'file': name, 'writer': page.writer(),
                           'chars': len(row['text']), 'jp_bytes': len(originals[page.entry]),
                           'en_bytes': len(packed), **info})
        built = dp.pack_entries(entries)
        if len(built) > len(data):
            raise SystemExit(f'{name}: English file is {len(built) - len(data)} bytes larger than the original')
        (out / 'DIARY' / f'{name}.BIN').write_bytes(built + bytes(len(data) - len(built)))
    (out / 'report.json').write_text(json.dumps(report, indent=1))
    bad = [r['id'] for r in report if r['overflow']]
    thin = sum(not r['bold'] for r in report)
    print(f'{len(report)} pages drawn, {thin} in the thin font, {len(bad)} overflow')
    for b in bad:
        print('  overflow', b)
    worst = max((r['palette_error'] for r in report), default=0)
    print('largest palette mismatch', worst)


if __name__ == '__main__':
    main()
