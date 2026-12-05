#!/usr/bin/env python3
"""Render before/after review strips for Black/Matrix localized text rows.

For each row the strip shows the line tiles the builder would emit with the current
paired layout and with the proportional layout plus build-time word wrap (english_lines
are joined into paragraphs and re-wrapped, as `build_sd.py --layout proportional
--reflow-lines` does). Both come from the real builder encoders and the tile bitmaps
they emit, not from a separate renderer. Rows are laid out in a 3x3 mosaic per image.
Grey boxes are lines the builder keeps byte for byte (dynamic names, null lines).
The native record geometry comes from the original disc (--image); this is a layout
review aid, not an emulator capture.
"""
import argparse
import json
from pathlib import Path
import struct
import sys

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(HERE.parent / 'translation'))
import build_sd  # noqa: E402
import paired_tiles  # noqa: E402

SCALE = 2
PANEL_PAD = 8
LABEL_H = 12
BG, INK, FAINT, KEPT, TEXT = (24, 26, 32), (235, 235, 225), (70, 74, 90), (58, 60, 68), (170, 190, 220)


def record_lines(scenario, member, offset):
    start, _ = build_sd.read_member(scenario, member)
    count = struct.unpack_from('>H', scenario, start + offset)[0]
    tokens = struct.unpack_from(f'>{count}H', scenario, start + offset + 2)
    lines = [[]]
    for token in tokens:
        if token == 0xf000:
            lines.append([])
        else:
            lines[-1].append(token)
    return lines


def tile_images(tokens, glyphs):
    """token -> 16x12 image for the table a build produced."""
    images = {}
    font = paired_tiles.ProportionalFont()
    for key, token in tokens.items():
        if isinstance(key, bytes):
            images[token] = paired_tiles.unpack_tile(key)
        else:
            images[token] = paired_tiles.unpack_tile(paired_tiles.render_pairs(key)[1][0])
    for char, token in glyphs.items():
        if token not in images:
            tile = Image.new('L', (16, 12))
            if char != ' ':
                tile.paste(font.render(char), (2, 0))
            images[token] = tile
    return images


def draw_lines(lines, originals, images, show_cells):
    """Stack the 16x12 tile rows of every line; kept lines are shown as grey boxes."""
    width = max((len(line) for line in originals), default=1) * 16
    height = len(lines) * 13
    canvas = Image.new('RGB', (width, height), BG)
    for row, (line, original) in enumerate(zip(lines, originals)):
        y = row * 13
        if line == original:  # untouched native tokens (dynamic names, null lines)
            canvas.paste(KEPT, (0, y, len(line) * 16, y + 12))
            continue
        for cell, token in enumerate(line):
            tile = images.get(token)
            if tile is None:
                canvas.paste(KEPT, (cell * 16, y, cell * 16 + 16, y + 12))
                continue
            canvas.paste(Image.new('RGB', tile.size, INK), (cell * 16, y), tile)
        if show_cells:
            for cell in range(1, len(line)):
                canvas.putpixel((cell * 16, y + 12), FAINT)
            for cell in range(len(line)):
                canvas.putpixel((cell * 16, y + 11), FAINT)
    return canvas.resize((width * SCALE, height * SCALE), Image.Resampling.NEAREST)


def build_panel(label, before, after, panel_width):
    canvas = Image.new('RGB', (panel_width, LABEL_H * 3 + before.height + after.height + PANEL_PAD * 2), BG)
    draw = ImageDraw.Draw(canvas)
    draw.text((2, 0), label, fill=TEXT)
    draw.text((2, LABEL_H), 'paired', fill=FAINT)
    canvas.paste(before, (0, LABEL_H * 2))
    y = LABEL_H * 2 + before.height + PANEL_PAD
    draw.text((2, y - 2), 'proportional + wrap', fill=FAINT)
    canvas.paste(after, (0, y + LABEL_H - 2))
    return canvas


def preview_file(rows_path, scenario, glyphs, out_dir):
    rows = json.loads(rows_path.read_text())
    panels = []
    for row in rows:
        member, offset = row['member'], row['offset']
        base = dict(row, also_members=[])
        originals = record_lines(scenario, member, offset)
        label = f'm{member} {offset:#x}'
        results = []
        for options in (dict(layout='rows'), dict(layout='proportional', reflow=True)):
            tokens, report = {}, []
            data = build_sd.replace_messages(scenario, [base], glyphs, tokens, report=report, **options)
            lines = record_lines(data, member, offset)
            results.append(draw_lines(lines, originals, tile_images(tokens, glyphs), options['layout'] != 'rows'))
        panels.append((label, *results))
    pages = []
    for first in range(0, len(panels), 9):
        group = panels[first:first + 9]
        cell_w = max(max(p[1].width, p[2].width) for p in group) + 2 * PANEL_PAD
        rendered = [build_panel(label, before, after, cell_w - 2 * PANEL_PAD) for label, before, after in group]
        cell_h = max(p.height for p in rendered) + 2 * PANEL_PAD
        page = Image.new('RGB', (cell_w * 3, cell_h * 3), (12, 13, 16))
        for index, panel in enumerate(rendered):
            page.paste(panel, ((index % 3) * cell_w + PANEL_PAD, (index // 3) * cell_h + PANEL_PAD))
        pages.append(page)
    names = []
    for number, page in enumerate(pages, 1):
        name = out_dir / f'{rows_path.stem}-{number:02d}.png'
        page.save(name)
        names.append(name)
    return names


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rows', type=Path, nargs='+', help='reviewed row files')
    parser.add_argument('--image', type=Path,
                        default=ROOT / 'build/black-matrix/rerelease/Black-Matrix (Japan) (Rerelease).cue')
    parser.add_argument('--out', type=Path, default=ROOT / 'build/black-matrix/layout-preview')
    args = parser.parse_args()
    from executable_sdk import fingerprint
    from saturn_disc import Disc
    target = json.loads((HERE / 'rerelease-target.json').read_text())
    mapping = json.loads((HERE.parent / 'translation/latin-glyphs.json').read_text())
    with Disc(args.image) as disc:
        if fingerprint(disc) != target:
            raise ValueError('Disc does not match T-20115G V1.001 target')
        files = {name: (fad, size) for name, fad, size in disc.files()}
        scenario = disc.file_bytes(*files['SCENARIO.DAT'])
    args.out.mkdir(parents=True, exist_ok=True)
    for path in args.rows:
        for name in preview_file(path, scenario, mapping['glyphs'], args.out):
            print(name)


if __name__ == '__main__':
    main()
