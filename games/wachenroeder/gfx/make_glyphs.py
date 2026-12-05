#!/usr/bin/env python3
"""Two-cell English labels for slots that hold two 16x16 glyphs.

The shop's tab labels (恒久 制限 消費 特殊) and buttons (購入 売却 取消) are
two full-width glyphs each. This draws each English word into a 32x16 strip
from the game's own font letters (ASCII.PAC section 0), squeezed horizontally
(columns OR-sampled, so strokes stay solid), and cuts the strip into two
16x16 glyphs. The glyphs go into font cells 0xd00.. (0xcec-0xd52 are blank in
the original font and no original text uses them); the runtime copies them
into the decoded font buffer (see runtime/hook.c, wach_apply_glyphs).

usage: python3 -I make_glyphs.py ASCII.PAC OUT_DIR
writes font_glyphs.bin (glyph bytes), font_glyphs.json (word -> tokens) and
review_glyphs.png (4x).
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tools'))
import wachfont  # noqa: E402
import wachpac  # noqa: E402

FIRST_GLYPH = 0xd00
WORDS = [  # (Japanese, English); tabs first, in screen order
    ('恒久', 'Perm'), ('制限', 'Ltd.'), ('消費', 'Item'), ('特殊', 'Spec'),
    ('購入', 'Buy'), ('売却', 'Sell'), ('取消', 'Back'),
]
SCALES = (0.7, 0.66, 0.62, 0.58, 0.55)
GAP = 1


def font_bits(font, glyph):
    return [[(int.from_bytes(font[glyph * 32 + 2 * r:glyph * 32 + 2 * r + 2], 'big') >> (15 - x)) & 1
             for x in range(16)] for r in range(16)]


def squeeze(font, ch, scale):
    m = font_bits(font, wachfont.char_to_code(ch) - wachfont.CODE_OFFSET)
    cols = [x for x in range(16) if any(m[r][x] for r in range(16))]
    x0, x1 = min(cols), max(cols)
    w = x1 - x0 + 1
    nw = max(1, round(w * scale))
    out = [[0] * nw for _ in range(16)]
    for r in range(16):
        for x in range(w):
            if m[r][x0 + x]:
                out[r][min(nw - 1, x * nw // w)] = 1
    return out


def strip(font, word):
    for scale in SCALES:
        parts = [squeeze(font, c, scale) for c in word]
        width = sum(len(p[0]) for p in parts) + GAP * (len(parts) - 1)
        if width <= 31:
            break
    else:
        raise SystemExit('%r does not fit in 32 px' % word)
    s = [[0] * 32 for _ in range(16)]
    x = (32 - width) // 2
    for p in parts:
        for r in range(16):
            for c, v in enumerate(p[r]):
                s[r][x + c] |= v
        x += len(p[0]) + GAP
    return s, scale


def glyph_bytes(s, left):
    out = bytearray()
    for r in range(16):
        v = 0
        for x in range(16):
            v = (v << 1) | s[r][left + x]
        out += v.to_bytes(2, 'big')
    return bytes(out)


def main(pac, out):
    data = pac.read_bytes()
    a, b = wachpac.section_spans(data)[0]
    font = wachpac.decode_stream(data[a:b])
    blob, table, strips = bytearray(), [], []
    for i, (jp, en) in enumerate(WORDS):
        s, scale = strip(font, en)
        g = FIRST_GLYPH + 2 * i
        blob += glyph_bytes(s, 0) + glyph_bytes(s, 16)
        table.append({'jp': jp, 'en': en, 'glyphs': [g, g + 1],
                      'tokens': ['%04x' % (g + wachfont.CODE_OFFSET), '%04x' % (g + 1 + wachfont.CODE_OFFSET)],
                      'scale': scale})
        strips.append(s)
    assert all(font[g * 32:g * 32 + 32] == bytes(32) for g in range(FIRST_GLYPH, FIRST_GLYPH + len(blob) // 32))
    out.mkdir(parents=True, exist_ok=True)
    (out / 'font_glyphs.bin').write_bytes(bytes(blob))
    (out / 'font_glyphs.json').write_text(json.dumps({'first_glyph': FIRST_GLYPH, 'words': table},
                                                     ensure_ascii=False, indent=1) + '\n')
    try:
        from PIL import Image
    except ImportError:
        return
    k = 4
    img = Image.new('L', (36 * k, 20 * k * len(strips)), 48)
    for i, s in enumerate(strips):
        for r in range(16):
            for x in range(32):
                if s[r][x]:
                    img.paste(255, ((x + 2) * k, (i * 20 + r + 2) * k, (x + 3) * k, (i * 20 + r + 3) * k))
    img.save(out / 'review_glyphs.png')


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
