#!/usr/bin/env python3
"""English save-screen menu sprites (BUP_DATA.PAC section 1).

BUP_DATA.PAC section 0 is a sprite table (w, h, vram address/8, mode word);
section 1 is the 8bpp pixel pool, starting at address 0x2000. Two sprites are
Japanese menus on the save screen (user's hardware photos, draft-23):
  sprite 2 (152x48)  本体RAM / カートリッジRAM  -> System RAM / Cartridge RAM
  sprite 3 (64x48)   セーブ / ロード            -> Save / Load
Each line is one 16-row band (rows 8-23, 24-39) with its own bar and text
colour indices, which the game swaps to move the highlight: sprite 2 uses
129/133 and 130/134, sprite 3 131/135 and 132/136 (bar/text). The Japanese
text pixels are set to the line's bar index and the English is drawn in the
line's text index with the half-width letters the captions use
(tools/halfwidth.py), centred between columns 8 and w-8. The pool keeps its
length, so the section is swapped by hash like the other graphics.

Section 3 is the 8bpp VDP2 cell scene behind the save/load list. Its last
cells are not in the scene's name table: the game writes them into cell row 1
to build the header strip, e.g. ロード 本体RAM as units 192 194 196 | 218 220
222 224 228 (seen in VDP2 VRAM at the load screen, draft-24). Char units are
128 bytes, so a 16x16 8bpp cell is two units and only even units are cells.
Each group keeps its role, as in the 2021 fan patch (LOAD:/SAVE:/SYSTEM RAM/
CARTRIDGE RAM on the same units):
  192-196 ロード -> Load:        210-214 and 230-234 セーブ -> Save:
  218-224 (+228 cap) 本体RAM -> System RAM
  198-208 カートリッジRAM -> Cartridge RAM
  216, 226 blank bar (216 carried a dakuten spill)
The bar's inside is rows 2-11 (fill 23), too short for the half-width
caption letters, so the English uses the game's 8x16 small font (ASCII.PAC
section 1, top 8 rows, ink in columns 1-5 and rows 1-6) at a 6 px advance, in
white (17) at rows 4-9. The Japanese text colours (17-22) inside rows 2-11 are
set to the fill first; caps (11-14) stay.

usage: python3 -I make_bup.py CUE OUT_DIR
writes OUT_DIR/BUP_DATA_s1.bin, OUT_DIR/BUP_DATA_s3.bin and
OUT_DIR/review_BUP_DATA_s1.png, OUT_DIR/review_BUP_DATA_s3.png (3x).
"""
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tools'))
sys.path.insert(0, str(HERE.parents[2] / 'tools'))
import halfwidth  # noqa: E402
import wachfont  # noqa: E402
import wachgfx as G  # noqa: E402
import wachpac  # noqa: E402
from saturn_disc import Disc  # noqa: E402

POOL_BASE = 0x2000
MENUS = {  # sprite -> [(first row, bar index, text index, English)]
    2: [(8, 129, 133, 'System RAM'), (24, 130, 134, 'Cartridge RAM')],
    3: [(8, 131, 135, 'Save'), (24, 132, 136, 'Load')],
}


HEADER = [  # (units in screen order, x of first letter, English)
    ((192, 194, 196), 4, 'Load:'),
    ((210, 212, 214), 4, 'Save:'),
    ((230, 232, 234), 4, 'Save:'),
    ((218, 220, 222, 224), 2, 'System RAM'),
    ((198, 200, 202, 204, 206, 208), 2, 'Cartridge RAM'),
    ((216,), 0, ''),
    ((226,), 0, ''),
]
SCENE_CHARS = 0x820  # char data offset in section 3 (header word 0)
FILL, INK, TEXT_COLOURS = 23, 17, range(17, 23)
BAR_ROWS = range(2, 12)
ADVANCE, TEXT_ROW = 6, 3  # small-font ink rows 1-6 land on cell rows 4-9


def load(cue, small=False):
    with Disc(cue) as d:
        files = {n: (f, z) for n, f, z in d.files()}
        bup = d.file_bytes(*files['BUP_DATA.PAC'])
        asc = d.file_bytes(*files['ASCII.PAC'])
    secs = [wachpac.classify_section(bup[a:b])[1] for a, b in wachpac.section_spans(bup)]
    spans = wachpac.section_spans(asc)
    font = wachpac.decode_stream(asc[spans[0][0]:spans[0][1]])
    if small:
        return secs, font, wachpac.decode_stream(asc[spans[1][0]:spans[1][1]])
    return secs, font


def small_strip(small, text, width):
    """(8, width) bool: text in the small font, 6 px per letter."""
    out = np.zeros((8, width), bool)
    for i, ch in enumerate(text):
        g = np.unpackbits(np.frombuffer(small[ord(ch) * 16:ord(ch) * 16 + 8], np.uint8)).reshape(8, 8)
        x = i * ADVANCE - 1  # ink column 1 -> x
        for c in range(1, 8):
            if 0 <= x + c < width:
                out[:, x + c] |= g[:, c].astype(bool)
    return out


def header_cells(scene, small):
    """New section 3 bytes with the header cells in English."""
    data = bytearray(scene)
    for units, x0, text in HEADER:
        cells = [np.frombuffer(bytes(data[SCENE_CHARS + u * 128:SCENE_CHARS + u * 128 + 256]), np.uint8)
                 for u in units]
        strip = np.concatenate([G._decode_cell(bytes(c), 8) for c in cells], axis=1)
        for r in BAR_ROWS:
            row = strip[r]
            row[np.isin(row, TEXT_COLOURS)] = FILL
        if text:
            w = strip.shape[1]
            bm = small_strip(small, text, w - x0)
            if bm[:, -2:].any():
                raise SystemExit('header %r does not fit units %s' % (text, units))
            region = strip[TEXT_ROW:TEXT_ROW + 8, x0:]
            region[bm & (region == FILL)] = INK
        for k, u in enumerate(units):
            data[SCENE_CHARS + u * 128:SCENE_CHARS + u * 128 + 256] = G._encode_cell(strip[:, 16 * k:16 * k + 16], 8)
    return bytes(data)


def line_bitmap(font, text):
    toks = wachfont.encode_text(text)
    out = np.zeros((16, 8 * len(toks)), bool)
    for i, t in enumerate(toks):
        out[:, 8 * i:8 * i + 8] = np.array(halfwidth.half_letter(font, t), bool)
    return out


REVIEW_LINES = [  # header rows as the game lays them out (load + system seen in VRAM)
    (192, 194, 196, 218, 220, 222, 224, 228),
    (210, 212, 214, 218, 220, 222, 224, 228),
    (192, 194, 196, 198, 200, 202, 204, 206, 208),
    (230, 232, 234, 216, 226, 228),
]


def review_header(old, new, palette, out):
    lut = np.array(palette, np.uint8)
    rows = []
    for scene in (old, new):
        for line in REVIEW_LINES:
            rows.append(np.concatenate([G._decode_cell(scene[SCENE_CHARS + u * 128:SCENE_CHARS + u * 128 + 256], 8)
                                        for u in line], axis=1))
    W = max(r.shape[1] for r in rows)
    sheet = np.full((len(rows) * 20, W), 0, np.uint8)
    for i, r in enumerate(rows):
        sheet[i * 20:i * 20 + 16, :r.shape[1]] = r
    Image.fromarray(lut[sheet]).resize((W * 3, len(rows) * 60), Image.NEAREST).save(out)


def main(cue, out):
    secs, font, small = load(cue, small=True)
    table, pool, scene = secs[0], bytearray(secs[1]), secs[3]
    new_scene = header_cells(scene, small)
    assert len(new_scene) == len(scene)
    palette = G.parse_palette(scene, struct.unpack('>I', scene[8:12])[0])
    review = []
    for k, lines in MENUS.items():
        w, h, addr, _ = struct.unpack('>4H', table[k * 8:k * 8 + 8])
        off = (addr - POOL_BASE) * 8
        img = np.frombuffer(bytes(pool[off:off + w * h]), np.uint8).reshape(h, w).copy()
        before = img.copy()
        for y0, bar, ink, text in lines:
            band = img[y0:y0 + 16, 8:w - 8]
            band[band == ink] = bar
            bm = line_bitmap(font, text)
            if bm.shape[1] > w - 16:
                raise SystemExit('sprite %d: %r too wide' % (k, text))
            x = 8 + (w - 16 - bm.shape[1]) // 2
            img[y0:y0 + 16, x:x + bm.shape[1]][bm] = ink
        pool[off:off + w * h] = img.tobytes()
        review.append((G.indexed_to_rgb(before, palette), G.indexed_to_rgb(img, palette)))
    assert len(pool) == len(secs[1])
    out.mkdir(parents=True, exist_ok=True)
    (out / 'BUP_DATA_s1.bin').write_bytes(bytes(pool))
    (out / 'BUP_DATA_s3.bin').write_bytes(new_scene)
    review_header(scene, new_scene, palette, out / 'review_BUP_DATA_s3.png')
    W = max(a.size[0] for a, _ in review) * 2 + 8
    H = sum(a.size[1] for a, _ in review) + 8 * len(review)
    sheet = Image.new('RGB', (W, H), (40, 40, 40))
    y = 0
    for a, b in review:
        sheet.paste(a, (0, y))
        sheet.paste(b, (a.size[0] + 8, y))
        y += a.size[1] + 8
    sheet.resize((W * 3, H * 3), Image.NEAREST).save(out / 'review_BUP_DATA_s1.png')


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
