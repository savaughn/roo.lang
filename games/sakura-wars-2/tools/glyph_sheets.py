#!/usr/bin/env python3
"""Render contact sheets of uncertain Sakura Wars 2 glyph cells for visual review.

Review set: ocr-weak/unread cells, cells sharing a char with another cell, and
ocr-strong cells with fewer than 5 votes. Each row shows the cell enlarged
(fill-only and any-ink renderings), index, current char, and two context lines
drawn from real bitmaps (cell boxed in red) plus the same lines as map text.
Writes review-set.json and sheet_NN.png to --out.
"""
import argparse, collections, json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
FONT = '/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc'
INK = {1: 0, 2: 0, 3: 0, 6: 120, 7: 120}


def total_votes(v):
    return sum(n for _, n in v['votes'])


def review_set(g):
    chars = collections.Counter(v['char'] for v in g.values())
    return sorted((k for k, v in g.items()
                   if v['status'] in ('ocr-weak', 'unread') or chars[v['char']] > 1
                   or (v['status'] == 'ocr-strong' and total_votes(v) < 5)),
                  key=lambda k: g[k]['cell'])


def cell_img(bm, mode):
    if mode == 'fill':
        px = [INK.get(n, 255) for b in bm for n in (b >> 4, b & 15)]
    else:
        px = [0 if n else 255 for b in bm for n in (b >> 4, b & 15)]
    im = Image.new('L', (16, 16)); im.putdata(px); return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(ROOT / 'build/sakura-wars-2/text/review'))
    ap.add_argument('--per', type=int, default=24)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    data = (ROOT / 'build/sakura-wars-2/text/glyphs.bin').read_bytes()
    bms = [data[i:i + 128] for i in range(0, len(data), 128)]
    g = json.load(open(ROOT / 'games/sakura-wars-2/text/glyph-map.json'))['glyphs']
    cell2char = {v['cell']: v['char'] for v in g.values()}
    recs = json.load(open(ROOT / 'build/sakura-wars-2/text/records.json'))
    occ = collections.defaultdict(list)
    for b in recs:
        for r in b['records']:
            for ln in r['lines']:
                for i, c in enumerate(ln):
                    if c >= 0 and len(occ[c]) < 400:
                        occ[c].append((ln, i))
    rs = review_set(g)
    json.dump([{'sha1': k, 'cell': g[k]['cell'], 'char': g[k]['char']} for k in rs],
              open(out / 'review-set.json', 'w'), ensure_ascii=False)
    f = ImageFont.truetype(FONT, 18); fs = ImageFont.truetype(FONT, 14)
    W = 6 * 0 + 780; RH = 124; W2 = 2; WIN = 8
    cache = {}
    def glyph(c, scale):
        k = (c, scale)
        if k not in cache:
            cache[k] = cell_img(bms[c], 'fill').resize((16 * scale,) * 2, Image.NEAREST)
        return cache[k]
    def pick(c):
        lst = occ.get(c, [])
        if not lst: return []
        # prefer distinct neighbours, spread across the list
        res, seen = [], set()
        for j in [0, len(lst) // 2, len(lst) - 1, len(lst) // 3, 2 * len(lst) // 3]:
            ln, i = lst[j]
            key = tuple(ln[max(0, i - 1):i + 2])
            if key in seen: continue
            seen.add(key); res.append((ln, i))
            if len(res) == 2: break
        return res
    n = len(rs); sheets = (n + a.per - 1) // a.per
    for s in range(sheets):
        chunk = rs[s * a.per:(s + 1) * a.per]
        rows = (len(chunk) + 1) // 2
        im = Image.new('RGB', (W * 2, RH * rows + 24), 'white'); d = ImageDraw.Draw(im)
        d.text((4, 2), f'sheet {s} cells {g[chunk[0]]["cell"]}..{g[chunk[-1]]["cell"]}', font=fs, fill='blue')
        for idx, k in enumerate(chunk):
            col, row = idx % 2, idx // 2
            x0, y0 = col * W, 24 + row * RH
            c = g[k]['cell']
            d.rectangle([x0, y0, x0 + W - 2, y0 + RH - 2], outline=(180, 180, 180))
            im.paste(cell_img(bms[c], 'fill').resize((96, 96), Image.NEAREST).convert('RGB'), (x0 + 4, y0 + 4))
            im.paste(cell_img(bms[c], 'any').resize((96, 96), Image.NEAREST).convert('RGB'), (x0 + 104, y0 + 4))
            d.text((x0 + 4, y0 + 102), f'#{c} {g[k]["char"]} {g[k]["status"][:6]}', font=fs, fill='red')
            cx = x0 + 206
            cy = y0 + 4
            for ln, i in pick(c):
                lo = max(0, i - WIN); hi = min(len(ln), i + WIN + 1)
                x = cx
                txt = ''
                for j in range(lo, hi):
                    v = ln[j]
                    if v < 0:
                        d.text((x + 4, cy + 8), '|', font=fs, fill='gray'); txt += '|'; x += 24; continue
                    im.paste(glyph(v, 1).resize((24, 24), Image.NEAREST).convert('RGB'), (x, cy))
                    if j == i: d.rectangle([x - 1, cy - 1, x + 24, cy + 24], outline='red')
                    txt += cell2char.get(v, '?'); x += 24
                d.text((cx, cy + 27), txt, font=f, fill='black')
                cy += 56
        im.save(out / f'sheet_{s:02d}.png')
    print(n, 'cells', sheets, 'sheets ->', out)


if __name__ == '__main__':
    main()
