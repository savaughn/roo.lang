#!/usr/bin/env python3
"""Redraw verified menu sprites on the Japanese 4M disc."""
from hashlib import sha256
import struct

from winmsg_english import draw_line

TITLE_FILE = 'ADV/INITIAL.BIN'
TITLE_SHA256 = 'adfc0205babdf29ce33a8124afdec716525bf309e0a415171902e121abfc2d02'
TITLE_LABELS = {9: 'Continue', 10: 'New Game', 11: 'Mokona Theater'}
SAVE_FILE = 'ADV/LOADETC.BIN'
SAVE_SHA256 = '93e3684e67ce184b0238d7dff92ccef0e473382aead4123c113b8e6589ab810c'
# The save menu stores its own raster copies of the location names.
SAVE_LABELS = {
    3: 'Cave of Invitation', 4: 'Aiai of the Mirage', 5: 'Zagato Castle',
    6: 'Rustling Forest', 7: 'Secret Great Cave', 8: 'Cave of Bewilderment',
    9: 'Riley Outskirts', 10: 'Rakataku Falls', 11: 'Eternal Ice',
    12: 'Fire Hall', 13: 'Taflon by the Sea', 14: 'Aeria Sky Garden',
    15: 'Crimson Tunnel', 16: "Rainbow Man's Shop", 17: 'Volcano of Truth',
    18: 'Tree of Life', 19: 'Riley, Tree of Life', 20: 'West Forest',
    21: 'Quiet Sea', 22: "Guru's Hut", 23: 'Azure Labyrinth',
    24: 'Great Whirlpool', 25: 'Silent Forest', 26: 'Spring Eterna',
    27: 'Legend Cape', 28: 'East Forest', 29: 'Tokyo Tower',
    30: 'Rosen of the White Ice', 31: 'Poliz, Veil of Magic',
    32: 'Requide of the Distant Lake', 33: 'Empty journal', 34: 'Unavailable',
}
OPTIONS_FILE = '2NDWIN.BIN'
OPTIONS_SHA256 = '8b8bad19199a143d5f802a5ec3cdb774fcac79c8f5402c230e15ccaf1cb5f6b0'
OPTIONS_LABELS = {
    43: 'Type', 46: 'Text Speed', 47: 'Sound', 48: 'Output', 49: 'Set Controls',
    50: 'Cartridge', 54: 'Dash', 55: 'Switch Hero', 56: 'Full Map',
    57: 'Select Magic', 58: 'Attack', 61: 'Jump',
}
SECTOR_BYTES = 2048


def label_pixels(text, width, height, *, background=0, ink=1, outline=None, condense=False):
    """Rasterize proportional letters using the sprite’s existing palette."""
    tiles = draw_line(text)
    mask = {
        (tile_x * 16 + x, y)
        for tile_x, tile in enumerate(tiles)
        for y in range(16)
        for x in range(16)
        if (tile[y * 8 + x // 2] >> (0 if x % 2 else 4)) & 15 == 1
    }
    left, right = min(x for x, _ in mask), max(x for x, _ in mask)
    top, bottom = min(y for _, y in mask), max(y for _, y in mask)
    # Leave room for the outline and align with the source sprite's left edge.
    ink_width, ink_height = right - left + 1, bottom - top + 1
    target_width = min(ink_width, width - 2)
    if (ink_width > target_width and not condense) or ink_height + 2 > height:
        raise ValueError(f'Menu label exceeds its sprite: {text}')
    mask = {((x - left) * target_width // ink_width + 1,
             y - top + (height - ink_height) // 2)
            for x, y in mask}
    pixels = bytearray([background]) * (width * height)
    if outline is not None:
        for x, y in mask:
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    pixels[(y + dy) * width + x + dx] = outline
    for x, y in mask:
        pixels[y * width + x] = ink
    return pixels


def sprite(data, index, *, pixels_per_byte=1):
    offset = struct.unpack_from('>I', data, index * 4)[0]
    _, _, width, height, _, pixel_offset, size = struct.unpack_from('>6HI', data, offset)
    if size * pixels_per_byte != width * height:
        raise ValueError(f'Unexpected menu sprite dimensions at index {index}')
    return offset + pixel_offset, width, height


def redraw_title(edited):
    for index, text in TITLE_LABELS.items():
        start, width, height = sprite(edited, index)
        edited[start:start + width * height] = label_pixels(text, width, height, outline=255)


def redraw_save_menu(edited):
    start, width, _ = sprite(edited, 0)
    # Keep the Load Data frame, palette and cursor coordinates intact.
    for y, text in [(23, 'Console RAM'), (47, 'Cartridge RAM')]:
        label_width = 144
        label = label_pixels(text, label_width, 16, background=2, ink=17)
        for row in range(16):
            left = start + (y + row) * width + 23
            edited[left:left + label_width] = label[row * label_width:(row + 1) * label_width]

    for index, text in SAVE_LABELS.items():
        start, width, height = sprite(edited, index)
        edited[start:start + width * height] = label_pixels(text, width, height, background=2, ink=17, condense=True)


def redraw_options(edited):
    for index, text in OPTIONS_LABELS.items():
        start, width, height = sprite(edited, index, pixels_per_byte=2)
        pixels = label_pixels(text, width, height, condense=True)
        packed = bytes((pixels[i] << 4) | pixels[i + 1] for i in range(0, len(pixels), 2))
        edited[start:start + len(packed)] = packed


def file_sectors(disc, filename, digest, redraw):
    fad, size = next((fad, size) for name, fad, size in disc.files()
                     if name.upper() == filename)
    original = disc.file_bytes(fad, size)
    if sha256(original).hexdigest() != digest:
        raise ValueError(f'{filename} does not match the reviewed sprites')
    edited = bytearray(original)
    redraw(edited)

    replacements = {}
    for start in range(0, len(edited), SECTOR_BYTES):
        end = start + SECTOR_BYTES
        chunk = edited[start:end]
        if chunk != original[start:end]:
            sector = fad + start // SECTOR_BYTES
            replacements[sector] = bytes(chunk) + disc.read(sector)[len(chunk):]
    return replacements


def menu_sectors(disc):
    if disc.identity()[0].split() != [b'GS-9018', b'V1.007']:
        raise ValueError('Menu graphics require the Japanese 4M GS-9018 V1.007 disc')
    return (file_sectors(disc, TITLE_FILE, TITLE_SHA256, redraw_title) |
            file_sectors(disc, SAVE_FILE, SAVE_SHA256, redraw_save_menu) |
            file_sectors(disc, OPTIONS_FILE, OPTIONS_SHA256, redraw_options))


def main():
    import argparse
    from pathlib import Path

    from eng_fmap import combine_replacements
    from saturn_disc import Disc

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('pack', type=Path)
    parser.add_argument('-o', '--out', type=Path, required=True)
    args = parser.parse_args()
    with Disc(args.image) as disc:
        output = combine_replacements(args.pack.read_bytes(), menu_sectors(disc), disc)
    with args.out.open('xb') as stream:
        stream.write(output)


if __name__ == '__main__':
    main()
