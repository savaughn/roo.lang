#!/usr/bin/env python3
"""Vote each unique Sakura Wars 2 glyph cell to a character with Vision OCR.

Reuses the Rayearth line-vote method (games/rayearth/tools/identify_glyphs.py)
on the records.json and glyphs.bin written by extract_text.py. Only the cell
renderer differs: these cells are outlined, so the fill colours (palette
entries 1-3) are drawn black, the inner edge (6-7) mid grey, and the outer
outline/shadow entries are dropped. On the SK0101 opening this read almost
every character; fill-only and outline-only renderings lost dakuten and kanji.
Writes glyph_votes.json to --dir. The votes are unreviewed OCR output.
"""
import importlib.util
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('rayearth_identify', ROOT / 'games/rayearth/tools/identify_glyphs.py')
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

INK = {1: 0, 2: 0, 3: 0, 6: 120, 7: 120}


def glyph_image(bitmap):
    im = Image.new('L', (16, 16), 255)
    im.putdata([INK.get(n, 255) for b in bitmap for n in (b >> 4, b & 15)])
    return im


base.glyph_image = glyph_image

if __name__ == '__main__':
    base.main()
