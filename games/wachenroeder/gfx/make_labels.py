"""English command-label sprites for MEM01.PAC s1 and MM01.PS s1 (raw nested sprite sheets).

usage: python3 -I make_labels.py ORIG_DIR OUT_DIR   (OUT_DIR gets MEM_s1.bin, MM_s1.bin, review_labels.png)
Only the pixels of sprites 14..25 change. Ink nibble 1 on transparent nibble 0
for 14..23; nibbles 11 (fill) / 15 (outline) on 0 for 24, 25. These are exactly
the nibbles the originals use.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import wachgfx as G  # noqa: E402
import wachpac  # noqa: E402

FD = '/System/Library/Fonts/Supplemental/'
REG, BOLD = FD + 'Tahoma.ttf', FD + 'Tahoma Bold.ttf'
# sprite -> (Japanese, candidate English strings best first, min font size)
LABELS = {
    14: ('移動', ['Move'], 8), 15: ('攻撃', ['Attack', 'Atk'], 9), 16: ('アクション', ['Action'], 8),
    17: ('待機', ['Wait'], 8), 18: ('通常攻撃', ['Normal'], 8), 19: ('装器技', ['Tech'], 8),
    20: ('超装器技', ['SuperTech', 'Super'], 8), 21: ('スイッチ', ['Switch'], 8),
    22: ('アイテム', ['Item'], 8), 23: ('回復', ['Recover', 'Heal'], 9),
    24: ('はい', ['Yes'], 8), 25: ('いいえ', ['No'], 8)}


def render(text, w, h, bold, size, base):
    f = ImageFont.truetype(BOLD, size)
    lay = Image.new('L', (w + 20, h + 20), 0)
    d = ImageDraw.Draw(lay)
    d.fontmode = '1'
    bb = f.getbbox(text, anchor='ls')
    x = 1 - bb[0] + 10
    d.text((x, base + 10), text, font=f, fill=255, anchor='ls')
    a = np.array(lay) > 0
    return a


def fit_label(w, h, cands, minsize, bold):
    for text in cands:
        for size in range(14, minsize - 1, -1):
            base = 12 if bold else 11
            a = render(text, w, h, bold, size, base)
            if bold:
                p = np.pad(a, 1)
                o = (p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
                     | p[:-2, :-2] | p[:-2, 2:] | p[2:, :-2] | p[2:, 2:])
            else:
                o = a
            ys, xs = np.nonzero(o)
            x0, x1, y0, y1 = xs.min() - 10, xs.max() - 10, ys.min() - 10, ys.max() - 10
            if x0 >= 0 and x1 < w and y0 >= 0 and y1 <= 14:
                return text, size, a[10:10 + h, 10:10 + w], o[10:10 + h, 10:10 + w]
    return None


def edit(sheet):
    out = {}
    for i, (jp, cands, minsize) in LABELS.items():
        off, w, h, bpp = G.sprite_location(sheet, i)
        assert bpp == 4 and (w, h) == (sheet['entries'][i][0], sheet['entries'][i][1])
        bold = i >= 24
        res = fit_label(w, h, cands, minsize, bold)
        if res is None:
            out[i] = {'jp': jp, 'status': 'DID NOT FIT', 'tried': cands}
            continue
        text, size, a, o = res
        px = np.zeros((h, w), np.uint8)
        if bold:
            px[o] = 15
            px[a] = 11
        else:
            px[a] = 1
        G.put_sprite(sheet, i, px)
        out[i] = {'jp': jp, 'en': text, 'size': size, 'w': w, 'h': h, 'status': 'ok'}
    return out


def colour(px, w, h, ink_label):
    """Illustrative render with palette bank 1 (nibble 0 transparent)."""
    return px


def main(orig, out):
    out.mkdir(parents=True, exist_ok=True)
    src = {'MEM': wachpac.unpack_ex((orig / 'MEM01.PAC').read_bytes())[1][1],
           'MM': wachpac.unpack_ex((orig / 'MM01.PS').read_bytes())[1][1]}
    report = {}
    sheets = {}
    for k, raw in src.items():
        sheet = G.parse_sprite_sheet(raw)
        before = {i: G.get_sprite(sheet, i) for i in LABELS}
        rep = edit(sheet)
        data, info = G.rebuild_sprite_sheet(sheet)
        assert len(data) == len(raw)
        (out / ('%s_s1.bin' % k)).write_bytes(data)
        report[k] = {'orig_len': len(raw), 'new_len': len(data), 'encode': info,
                     'labels': {str(i): v for i, v in rep.items()}}
        sheets[k] = (before, sheet)
        print(k, len(raw), len(data), info)
    for i, v in report['MEM']['labels'].items():
        print(i, v)
    (out / 'labels_report.json').write_text(json.dumps(report, indent=1, ensure_ascii=False))
    # review sheet (from MEM; MM labels are identical sprites): grey + colour (bank 1), 4x
    before, sheet = sheets['MEM']
    pal = G.parse_palette(sheet['palette_raw'], 0)
    rows = []
    for i in LABELS:
        b, a = before[i], G.get_sprite(sheet, i)
        rows.append((i, b, a))

    def col(px, panel):
        h, w = px.shape
        img = np.zeros((h, w, 3), np.uint8)
        for y in range(h):
            for x in range(w):
                v = int(px[y, x])
                img[y, x] = panel if v == 0 else pal[16 + v]
        return Image.fromarray(img)
    S = Image.new('RGB', (2 * 72 * 4 + 40, len(rows) * (16 * 4 + 6) + 6), (40, 0, 40))
    for k, (i, b, a) in enumerate(rows):
        panel = (222, 214, 196) if i < 24 else (70, 70, 110)
        y = 6 + k * 70
        for j, px in enumerate((b, a)):
            im = col(px, panel).resize((px.shape[1] * 4, 64), Image.NEAREST)
            S.paste(im, (6 + j * (72 * 4 + 14), y))
    S.save(out / 'review_labels.png')


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
