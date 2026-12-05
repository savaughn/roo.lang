#!/usr/bin/env python3
"""English save-memory warning screens (BACKUP.PAC).

BACKUP.PAC holds three raw (not BPE) VDP2 cell scenes that the game shows at
boot when the Saturn's save memory cannot take its save:
  s0  backup memory not formatted (system RAM)
  s1  cartridge RAM not formatted
  s2  not enough free space for a new save (150 blocks); "Start the game?"
      with はい/いいえ, highlighted by swapping palette bank 1, so "Yes" keeps
      はい's colour index (bank 1, 15) and "No" いいえ's (bank 1, 14), both
      inside the bank-1 cells (rows 7-8, columns 7-12).
The Japanese is plain white (bank 0 index 15) on horizontal gradient bands.
Each text pixel is replaced by its row's band colour, then the English is
drawn with the half-width letters the captions use (tools/halfwidth.py, the
game's own font squeezed to 8 px), and the scene is re-cut into its own char
slots (wachgfx.edit_scene), so every section keeps its size and offset.

usage: python3 -I make_backup.py CUE OUT_DIR
writes OUT_DIR/BACKUP.PAC (whole file, same length as the original) and
OUT_DIR/review_BACKUP.png (original above English, 2x).
"""
import collections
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

WHITE = 15
X0, X1, Y0, Y1 = 16, 304, 16, 176  # box interior, pixels
LEFT = 32  # on a cell boundary; text rows are cell aligned too, so cells dedupe
TEXT = {  # section -> [(y, line, align)]
    0: [(32, 'Backup memory is not ready', 'l'), (48, '(it has not been formatted).', 'l'),
        (64, "Erase all saves in the Saturn's", 'l'), (80, 'save data manager.', 'l'),
        (112, 'Press A or C to go to the', 'c'), (128, 'Multi Player screen.', 'c')],
    1: [(32, 'Cartridge RAM backup is not', 'l'), (48, 'ready (it has not been', 'l'),
        (64, "formatted). Erase all saves in", 'l'), (80, "the Saturn's save data manager.", 'l')],
    2: [(32, 'There is not enough free space', 'l'), (48, 'for a new save. A new save', 'l'),
        (64, 'needs 150 free blocks.', 'l'), (96, 'Start the game?', 'c')],
}
CHOICES = [('Yes', 112, 160, 15), ('No', 160, 208, 14)]  # bank-1 cells, colour index in bank 1
CHOICE_Y = 112  # cell row 7


def load(cue):
    with Disc(cue) as d:
        files = {n: (f, z) for n, f, z in d.files()}
        pac = d.file_bytes(*files['BACKUP.PAC'])
        asc = d.file_bytes(*files['ASCII.PAC'])
    a, b = wachpac.section_spans(asc)[0]
    return pac, wachpac.decode_stream(asc[a:b])


def text_pixels(font, line):
    """(rows, cols) boolean bitmap of a line in half-width letters."""
    toks = wachfont.encode_text(line)
    out = np.zeros((16, 8 * len(toks)), bool)
    for i, t in enumerate(toks):
        out[:, 8 * i:8 * i + 8] = np.array(halfwidth.half_letter(font, t), bool)
    return out


def band_fill(plane, banks):
    """Replace text pixels (index 15 of their bank) with the row's band colour."""
    out = plane.copy()
    for y in range(Y0, Y1):
        for bank in set(banks[y // 16, X0 // 16:X1 // 16].tolist()):
            cols = [x for x in range(X0, X1) if banks[y // 16, x // 16] == bank]
            row = out[y, cols]
            ink = (row & 15) >= 14
            bg = collections.Counter((row[~ink]).tolist()).most_common(1)
            if bg and ink.any():
                row[ink] = bg[0][0]
                out[y, cols] = row
    return out


def draw(plane, bitmap, x, y, index):
    h, w = bitmap.shape
    region = plane[y:y + h, x:x + w]
    region[bitmap] = index


def make(section, data, font):
    img, meta = G.decode_scene(data)
    base = G.scene_indexed(meta)
    banks = meta['banks']
    plane = band_fill(base, banks)
    for y, line, align in TEXT[section]:
        bm = text_pixels(font, line)
        if bm.shape[1] > X1 - LEFT:
            raise SystemExit('s%d line too wide: %r' % (section, line))
        x = LEFT if align == 'l' else (320 - bm.shape[1]) // 32 * 16
        draw(plane, bm, x, y, WHITE)
    if section == 2:
        for word, x0, x1, index in CHOICES:
            bm = text_pixels(font, word)
            draw(plane, bm, x0 + (x1 - x0 - bm.shape[1]) // 2, CHOICE_Y, 16 + index)
    new, info = G.edit_scene(meta, plane)
    assert len(new) == len(data)
    return new, info, base, plane, meta


def main(cue, out):
    pac, font = load(cue)
    spans = wachpac.section_spans(pac)
    new_pac = bytearray(pac)
    rows = []
    for s, (a, b) in enumerate(spans):
        new, info, base, plane, meta = make(s, pac[a:b], font)
        new_pac[a:b] = new
        check = G.scene_indexed(G.decode_scene(new)[1])
        rows.append((G.render_indexed(base, meta['palette']), G.render_indexed(check, meta['palette'])))
        print('s%d' % s, info)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'BACKUP.PAC').write_bytes(bytes(new_pac))
    sheet = Image.new('RGB', (640 * 2, 448 * len(rows)))
    for i, (o, n) in enumerate(rows):
        sheet.paste(o.resize((640, 448), Image.NEAREST), (0, i * 448))
        sheet.paste(n.resize((640, 448), Image.NEAREST), (640, i * 448))
    sheet.save(out / 'review_BACKUP.png')


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
