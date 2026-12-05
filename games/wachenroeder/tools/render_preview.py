#!/usr/bin/env python3
"""Render rebuilt English message sections with the game's 16x16 font.

A preview aid for screens the emulator cannot reach (shops, saves, gallery
lists): each record is rebuilt exactly as build_sections.py does, then drawn
glyph by glyph from ASCII.PAC section 0, with gfx/font_glyphs.bin and the
half-width caption pairs (tools/halfwidth.py) copied in as the runtime does. Lines break at 0x0000, pages at 0x0001; other controls are
skipped. This shows glyph shapes and line widths only, not the game's box
positions, colours or scrolling.

usage: python3 render_preview.py --cue CUE --out DIR STEM [STEM ...]
"""
import argparse
import json
from pathlib import Path

import build_sections as b
import wachmsg
import wachpac
from saturn_disc import Disc
from PIL import Image

HERE = Path(__file__).resolve().parent
GAME = HERE.parent
SCALE = 2
COLS = 20


def load_font(disc, files):
    pac = disc.file_bytes(*files['ASCII.PAC'])
    start, end = wachpac.section_spans(pac)[0]
    font = bytearray(wachpac.decode_stream(pac[start:end]))
    glyphs = GAME / 'gfx' / 'font_glyphs.bin'
    if glyphs.exists():
        meta = json.loads(glyphs.with_suffix('.json').read_text(encoding='utf-8'))
        data = glyphs.read_bytes()
        font[meta['first_glyph'] * 32:meta['first_glyph'] * 32 + len(data)] = data
    return bytes(font)


def draw_glyph(img, font, glyph, x, y):
    for r in range(16):
        row = int.from_bytes(font[glyph * 32 + 2 * r:glyph * 32 + 2 * r + 2], 'big')
        for c in range(16):
            if row >> (15 - c) & 1:
                img.paste(255, ((x + c) * SCALE, (y + r) * SCALE, (x + c + 1) * SCALE, (y + r + 1) * SCALE))


def lines_of(words):
    lines, cur, i = [], [], 1  # skip the lead word
    while i < len(words):
        w = words[i]
        if w >= 0x20:
            cur.append(w)
        elif w in (0x0000, 0x0001):
            lines.append(cur)
            cur = []
            if w == 0x0001:
                lines.append(None)  # page break
        elif w == 0x0006:
            i += 1  # cue argument
        i += 1
    lines.append(cur)
    return lines


def render(stem, disc, files, font, out):
    text = json.loads((GAME / 'text' / (stem + '.json')).read_text(encoding='utf-8'))
    profile = b.profile_for(text['file'])
    pac = disc.file_bytes(*files[text['file']])
    spans = wachpac.section_spans(pac)
    rows = []
    for section in text['sections']:
        start, end = spans[section['index']]
        original = wachmsg.parse_section(wachpac.decode_stream(pac[start:end]))
        rebuilt = b.rebuild_section(original, section['records'], profile, {'warnings': [], 'translated': 0, 'kept': 0, 'pieces': 0, 'from_en': 0, 'from_en_ref': 0}, section)
        parsed = wachmsg.parse_section(rebuilt)
        for i, rec in enumerate(parsed['records']):
            rows.append(('s%d #%d' % (section['index'], i), lines_of(wachmsg.build_record_words(rec))))
    if b.PAIRS.cells:
        first, data = b.PAIRS.block(font)
        font = font[:first * 32] + data + font[first * 32 + len(data):]
    height = sum(len(r[1]) + 1 for r in rows)
    img = Image.new('L', ((COLS * 16 + 64) * SCALE, (height * 18 + 8) * SCALE), 24)
    y = 4
    for label, lines in rows:
        img.paste(90, (0, y * SCALE, (COLS * 16 + 64) * SCALE, y * SCALE + 1))
        for line in lines:
            if line is None:
                img.paste(60, (64 * SCALE, (y + 8) * SCALE, (COLS * 16 + 64) * SCALE, (y + 8) * SCALE + 1))
            else:
                for k, t in enumerate(line[:COLS]):
                    draw_glyph(img, font, t - 0x20, 64 + 16 * k, y + 1)
            y += 18
        y += 18
    path = out / ('preview_%s.png' % stem)
    img.save(path)
    return path, len(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--cue', required=True, type=Path)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('stems', nargs='+')
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    with Disc(a.cue) as disc:
        files = {n: (f, z) for n, f, z in disc.files()}
        font = load_font(disc, files)
        for stem in a.stems:
            print(*render(stem, disc, files, font, a.out))


if __name__ == '__main__':
    main()
