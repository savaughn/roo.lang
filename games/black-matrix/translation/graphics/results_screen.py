#!/usr/bin/env python3
"""Post-battle results screen (CHAR.DAT SCR member 54) for the Black/Matrix English pack (T-20115G V1.001).

Same technique as battle_cards.py: the labels are drawn with palette indices whose disc colours blend into the
background, and the game reveals each group by rewriting colour RAM (see results-screen.json for the groups). The
Japanese labels (戦闘/勝利/結果 title, 取得/ボーナス/持ち越し, ターン数/コマンド時間) are turned back into the background
(nearest base index to their own disc colour), the kept English (EXP, MONEY, BLOOD, TOTAL, RANK), the colons and the rule
are left alone, and the English is drawn as binary pixels with the group index nearest to the background under it.
Cells shared by several screen positions are only rewritten in place when every position sharing one ends up with
the same pixels; otherwise the build fails closed. Name table, palette and header stay byte-identical (checked).
"""
import hashlib
import json
from pathlib import Path
import struct
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'research'))
import battle_cards as bc  # noqa: E402  (reuses its palette, font and canvas helpers)
import graphics_text as gt  # noqa: E402

SPEC = HERE / 'results-screen.json'


def load_spec():
    return json.loads(SPEC.read_text())


def group_base(index):
    return index // 16 * 16


def shared_pixels(names):
    """Bool (240, 320) mask of pixels whose cell is shared by several screen positions (cannot hold new ink)."""
    count = {}
    cell_of = np.zeros((30, 40), int)
    for r in range(30):
        for c in range(40):
            cell_of[r, c] = (names[r * 64 + c] & 0xfff) // 2
            count[cell_of[r, c]] = count.get(cell_of[r, c], 0) + 1
    shared = np.array([[count[cell_of[r, c]] > 1 for c in range(40)] for r in range(30)])
    return np.kron(shared, np.ones((8, 8), bool))


def find_place(mask, box, shared, align):
    """(left, top) inside box=(x0, y0, x1, y1) keeping all ink off shared-cell pixels: nearest to the preferred spot
    (align 'left' or 'centre' horizontally, centred vertically); None when there is none."""
    x0, y0, x1, y1 = box
    h, w = mask.shape
    slack_x, slack_y = x1 - x0 + 1 - w, y1 - y0 + 1 - h
    if slack_x < 0 or slack_y < 0:
        return None
    pref_x = slack_x // 2 if align == 'centre' else 0
    pref_y = slack_y // 2
    spots = sorted(((abs(dx - pref_x) + abs(dy - pref_y), dx, dy) for dx in range(slack_x + 1)
                    for dy in range(slack_y + 1)))
    for _, dx, dy in spots:
        if not (shared[y0 + dy:y0 + dy + h, x0 + dx:x0 + dx + w] & mask).any():
            return x0 + dx, y0 + dy
    return None


def label_footprints(img, spec):
    """Per label band: (x0 of the label ink, x1, colon x0) from the original pixels of its group."""
    out = []
    for lab in spec['labels']:
        lo = lab['group']
        for y0, y1 in lab['bands']:
            band = (img[y0:y1 + 1] >= lo) & (img[y0:y1 + 1] < lo + 16)
            band[:, :lab['x0']] = False
            xs = np.where(band.any(0))[0]
            colon0 = int(xs.max()) - 1  # the kept ' :' is the last two columns of ink
            ink = xs[xs < colon0 - 1]
            out.append(dict(lab=lab, band=(y0, y1), x0=int(ink.min()), x1=int(ink.max()), colon0=colon0))
    return out


def render(buf, spec=None):
    """(new member bytes, info). ValueError on any hash, fit or invariant failure."""
    spec = spec or load_spec()
    if hashlib.sha256(buf).hexdigest() != spec['source']['sha256']:
        raise ValueError('CHAR.DAT member 54: original hash mismatch')
    names, cells, secs, img = gt.decode_scr_indexed(buf)
    rgb = bc.palette_rgb(struct.unpack_from('>256H', buf, secs[2][0] + 16))
    limit = spec['base_limit']
    erase = {i: bc.nearest(rgb, rgb[i], 0, limit) for i in range(limit, 256)}
    shades = {g: {i: bc.nearest(rgb, rgb[i], g, g + 16) for i in range(limit)} for g in range(160, 256, 16)}
    font = spec['font']
    new = img.copy()
    shared = shared_pixels(names)
    canvas = bc.Canvas(new)
    info = dict(member=spec['source']['member'], lines=[])

    def erase_box(x0, y0, x1, y1, lo, hi):
        sub = new[y0:y1 + 1, x0:x1 + 1]
        for y, x in zip(*np.where((sub >= lo) & (sub < hi))):
            sub[y, x] = erase[int(sub[y, x])]

    # title: three words in the three kanji bands, common size (largest first), centred in the footprint
    t = spec['title']
    bx0, by0, bx1, by1 = t['box']
    erase_box(bx0, by0, bx1, by1, 160, 192)
    fits = None
    for size in t['sizes']:
        for squeeze in t['squeeze']:
            masks = [bc.text_mask(font, size, line['text'], squeeze) for line in t['lines']]
            spots = [find_place(m[0], (bx0, b[0], bx1, b[1]), shared, 'centre') for m, b in zip(masks, t['bands'])]
            if all(spots):
                fits = (masks, size, squeeze, spots)
                break
        if fits:
            break
    if not fits:
        raise ValueError('title does not fit its footprint')
    masks, size, squeeze, spots = fits
    for (mask, base, _), (y0, y1), line, (left, top) in zip(masks, t['bands'], t['lines'], spots):
        canvas.put(mask, left, top, line['group'], (bx0, y0, bx1, y1))
    info['title'] = dict(size=size, squeeze=squeeze, lines=[line['text'] for line in t['lines']])

    # labels: each Japanese label erased up to (not including) its ' :'; English left aligned in the slot up to the
    # colon, one common size per label block
    info['labels'] = []
    prints = label_footprints(img, spec)
    for lab in spec['labels']:
        rows = [fp for fp in prints if fp['lab'] is lab]
        slots = []
        for fp in rows:
            y0, y1 = fp['band']
            erase_box(lab['x0'], y0, fp['colon0'] - 1, y1, lab['group'], lab['group'] + 16)
            slots.append((fp['x0'], y0, fp['colon0'] - 3, y1))
        fits = None
        for size in lab['sizes']:
            for squeeze in lab['squeeze']:
                masks = [bc.text_mask(font, size, text, squeeze) for text in lab['text']]
                spots = [find_place(m[0], box, shared, 'left') for m, box in zip(masks, slots)]
                if all(spots):
                    fits = (masks, size, squeeze, spots)
                    break
            if fits:
                break
        if not fits:
            raise ValueError(f'labels {lab["text"]} do not fit')
        masks, size, squeeze, spots = fits
        for (mask, base, _), text, box, (left, top) in zip(masks, lab['text'], slots, spots):
            canvas.put(mask, left, top, lab['group'], box)
            info['labels'].append(dict(text=text, group=lab['group'], size=size, squeeze=squeeze, box=list(box)))

    for y, x in zip(*np.where(canvas.owner != '')):
        new[y, x] = shades[canvas.owner[y, x]][int(new[y, x])]
    out = write_cells(buf, names, cells, secs, img, new)
    cell_lo, cell_hi = secs[1][0] + 16, secs[1][0] + secs[1][1]
    n2 = gt.decode_scr_indexed(out)
    if (n2[3] != new).any() or n2[0] != names:
        raise ValueError('results screen: cell round trip failed')
    if len(out) != len(buf) or out[:cell_lo] != buf[:cell_lo] or out[cell_hi:] != buf[cell_hi:]:
        raise ValueError('results screen: bytes outside the cell section changed')
    for g in range(160, 256, 16):
        if not ((new >= g) & (new < g + 16)).any():
            raise ValueError(f'results screen: group {g} is empty after replacement')
    changed = np.where(new != img)
    info.update(cells=(cell_lo, cell_hi), image=new, original=img, rgb=rgb, changed_pixels=int(len(changed[0])))
    return out, info


def write_cells(buf, names, cells, secs, img, new):
    """Rewrite changed cells in place; fail when a shared cell would need two different contents."""
    want = {}
    for r in range(30):
        for c in range(40):
            cell = (names[r * 64 + c] & 0xfff) // 2
            block = new[r * 8:r * 8 + 8, c * 8:c * 8 + 8].astype(np.uint8).tobytes()
            if want.setdefault(cell, block) != block:
                raise ValueError(f'results screen: cell {cell} is shared by positions that need different pixels '
                                 f'(first seen again at row {r}, col {c})')
            if any(names[r * 64 + c] & 0xf000 for _ in (0,)):
                raise ValueError('results screen: flipped cell reference')
    out = bytearray(buf)
    base = secs[1][0] + 16
    for cell, block in want.items():
        out[base + cell * 64:base + cell * 64 + 64] = block
    return bytes(out)


def apply_char(archive, members_of, spec=None):
    """CHAR.DAT with member 54 replaced; returns (bytes, extents, report)."""
    spec = spec or load_spec()
    start, end = members_of(archive, spec['source']['member'])
    new, info = render(archive[start:end], spec)
    out = bytearray(archive)
    out[start:end] = new
    lo, hi = info['cells']
    return bytes(out), [(start + lo, start + hi)], info


def review_image(info, spec, path):
    """Before / after PNG (3x) with the reveal palette applied."""
    from PIL import Image
    pal = info['rgb'].copy()
    for g, colour in spec['reveal'].items():
        pal[int(g):int(g) + 16] = colour
    before, after = (pal[info[k]].astype(np.uint8) for k in ('original', 'image'))
    sheet = np.concatenate([before, np.full((240, 8, 3), 90, np.uint8), after], 1)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(sheet).resize((sheet.shape[1] * 3, sheet.shape[0] * 3), Image.NEAREST).save(path)


def report_row(info):
    return {k: v for k, v in info.items() if k not in ('image', 'original', 'rgb', 'cells')}


if __name__ == '__main__':
    arch = gt.archive('CHAR.DAT')
    s, c = gt.members(arch)[54]
    spec = load_spec()
    new, info = render(arch[s:s + c], spec)
    print(json.dumps(report_row(info), ensure_ascii=False, indent=1))
    review_image(info, spec, gt.OUT / 'results-screen' / 'results-screen.png')
