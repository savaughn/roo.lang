#!/usr/bin/env python3
"""Generate the 4bpp font tiles used by the scenario pair-glyph probe."""
import argparse
import json
from pathlib import Path
import re
import struct

from PIL import Image

ROOT = Path(__file__).resolve().parents[3]


def latin_font():
    raw = (ROOT / 'runtime/font_latin.h').read_text()
    font = bytes(int(value, 16) for value in re.findall(r'0x([0-9a-f]{2})', raw))
    index = {}
    for slot in range(int.from_bytes(font[:2], 'big')):
        row = font[2 + 5 * slot:7 + 5 * slot]
        index[chr(int.from_bytes(row[:2], 'big'))] = int.from_bytes(row[2:], 'big')
    return font, index


def render_letter(font, offset):
    glyph = font[offset:]
    width, height = glyph[1] >> 4, glyph[1] & 15
    x_offset, y_offset = glyph[2] >> 4, glyph[2] & 15
    letter = Image.new('L', (max(1, width + x_offset), 16))
    stride = 2 if width > 8 else 1
    for y in range(min(height, 16 - y_offset)):
        bits = int.from_bytes(glyph[3 + y * stride:3 + (y + 1) * stride], 'big')
        for x in range(width):
            if bits & (1 << (stride * 8 - 1 - x)):
                letter.putpixel((x + x_offset, y + y_offset), 255)
    return letter.resize((min(7, letter.width), 12), Image.Resampling.BOX)


def render_pairs(text):
    if not text or any(not 0x20 <= ord(character) <= 0x7e for character in text):
        raise ValueError('Supply one nonempty line of printable ASCII')
    font, index = latin_font()
    letters = {character: render_letter(font, index[character]) for character in set(text + ' ')}
    pairs = [text[start:start + 2].ljust(2) for start in range(0, len(text), 2)]
    tiles = []
    for pair in pairs:
        tile = Image.new('L', (16, 12))
        for column, character in enumerate(pair):
            tile.paste(letters[character], (column * 8, 0))
        tiles.append(bytes(((tile.getpixel((x, y)) >= 96) << 4) | (tile.getpixel((x + 1, y)) >= 96)
                           for y in range(12) for x in range(0, 16, 2)))
    return pairs, tiles


TILE_WIDTH, TILE_HEIGHT = 16, 12
# The native sprite builder (0x0604ef5a) draws the 16x12 glyph sprites at a 13 px column stride, so a
# tile only owns its first 13 columns; columns 13..15 stay blank or they would overdraw the next tile.
# See research/tile-renderer-findings.json.
TILE_ADVANCE = 13


def pack_tile(tile):
    """Pack a 16x12 'L' image into the 96-byte 4bpp tile format used by render_pairs."""
    if tile.size != (TILE_WIDTH, TILE_HEIGHT):
        raise ValueError('A tile must be 16x12 pixels')
    return bytes(((tile.getpixel((x, y)) >= 96) << 4) | (tile.getpixel((x + 1, y)) >= 96)
                 for y in range(TILE_HEIGHT) for x in range(0, TILE_WIDTH, 2))


class ProportionalFont:
    """Render one continuous line using the Latin font's own advances.

    Glyphs keep the font's horizontal geometry and are squashed vertically from the
    16 px design height to the native 12 px tile height (the same BOX filter and
    threshold as render_pairs). A glyph never touches the previous glyph's ink:
    at least `letter_gap` blank pixels separate adjacent inked glyphs (the font's own
    advances already give this for most glyphs; 'a', 't', 'f', 'y' etc. are widened).
    A space moves the pen by `space_width` (default: the font's own advance, 4 px).
    """

    def __init__(self, letter_gap=1, space_width=None, x_scale=1.0):
        self.font, self.index = latin_font()
        self.letter_gap = letter_gap
        self.space_width = space_width
        self.x_scale = x_scale
        self._glyphs = {}
        self._widths = {}

    def _glyph(self, character):
        if character not in self._glyphs:
            if character not in self.index:
                raise ValueError(f'Latin font has no glyph for {character!r}')
            offset = self.index[character]
            glyph = self.font[offset:]
            advance = glyph[0]
            width, height = glyph[1] >> 4, glyph[1] & 15
            x_offset = glyph[2] >> 4
            ink = render_ink(self.font, offset)
            if self.x_scale != 1.0 and ink is not None:
                ink = ink.resize((max(1, round(ink.width * self.x_scale)), 16), Image.Resampling.BOX)
                x_offset = round(x_offset * self.x_scale)
            if character == ' ' and self.space_width is not None:
                advance = self.space_width
            elif self.x_scale != 1.0:
                advance = max(1, round(advance * self.x_scale))
            blank = ink is None or width == 0 or height == 0
            self._glyphs[character] = (advance, x_offset, ink, blank)
        return self._glyphs[character]

    def layout(self, text):
        """Return ([(x, character)], total_width) with `x` the left edge of each glyph bitmap."""
        pen, ink_right, placed, total = 0, None, [], 0
        for character in text:
            advance, x_offset, ink, blank = self._glyph(character)
            if not blank and ink is not None:
                if ink_right is not None and pen + x_offset < ink_right + self.letter_gap:
                    pen = ink_right + self.letter_gap - x_offset
                placed.append((pen, character))
                ink_right = pen + ink.width
                total = max(total, ink_right)
            else:
                ink_right = None
            pen += advance
        return placed, total

    def width(self, text):
        """Pixels from the line's left edge to its last inked column (trailing spaces ignored)."""
        if text not in self._widths:
            self._widths[text] = self.layout(text.rstrip(' '))[1] if text.strip(' ') else 0
        return self._widths[text]

    def render(self, text, width=None):
        """Return a binarized ('L', 0/255) bitmap, 12 px tall, `width` px wide (default: tight)."""
        placed, total = self.layout(text.rstrip(' '))
        if width is None:
            width = total
        if total > width:
            raise ValueError(f'Line needs {total} px but only {width} px are available')
        canvas = Image.new('L', (max(1, width), TILE_HEIGHT))
        for x, character in placed:
            ink = self._squashed(character)
            if ink is not None:
                canvas.paste(255, (x, 0), ink)
        return canvas

    def _squashed(self, character):
        """The glyph squashed from 16 to 12 rows (BOX filter, threshold 96, same row mapping for every glyph),
        keeping one blank row wherever the design separates components vertically (the dots of ! ? i j : ;),
        which plain averaging fills in ("!" would read as "l")."""
        cache = self.__dict__.setdefault('_squash_cache', {})
        if character not in cache:
            ink = self._glyph(character)[2]
            if ink is None:
                cache[character] = None
            else:
                small = ink.resize((ink.width, TILE_HEIGHT), Image.Resampling.BOX).point(
                    lambda value: 255 if value >= 96 else 0)
                cache[character] = keep_vertical_gaps(ink, small)
        return cache[character]

    def tiles(self, text, cells):
        """Slice the line every TILE_ADVANCE px into `cells` 16x12 tiles (96-byte 4bpp each); the rest is blank."""
        return slice_tiles(self.render(text, cells * TILE_ADVANCE), cells)


def keep_vertical_gaps(source, small):
    """Clear one output row inside each internal blank run of the 16-row `source` mask, when the ink above
    and below the run both survive in the 12-row `small` mask."""
    rows = [any(source.getpixel((x, y)) for x in range(source.width)) for y in range(16)]
    inked = [y for y, has in enumerate(rows) if has]
    if not inked:
        return small
    out = small.copy()
    y = inked[0]
    while y <= inked[-1]:
        if rows[y]:
            y += 1
            continue
        start = y
        while not rows[y]:
            y += 1
        end = y  # source gap is [start, end)
        scale = 16 / TILE_HEIGHT
        # output row whose source span [r*scale, (r+1)*scale) overlaps the gap most
        best = max(range(TILE_HEIGHT),
                   key=lambda r: min(end, (r + 1) * scale) - max(start, r * scale))
        def row_ink(img, r):
            return any(img.getpixel((x, r)) for x in range(img.width))
        above = any(row_ink(out, r) for r in range(0, best))
        below = any(row_ink(out, r) for r in range(best + 1, TILE_HEIGHT))
        if above and below and row_ink(out, best):
            for x in range(out.width):
                out.putpixel((x, best), 0)
    return out


def render_ink(font, offset):
    """The glyph mask on a 16 px tall canvas, positioned at its x/y offsets (None if empty)."""
    glyph = font[offset:]
    width, height = glyph[1] >> 4, glyph[1] & 15
    x_offset, y_offset = glyph[2] >> 4, glyph[2] & 15
    if not width or not height:
        return None
    mask = Image.new('L', (width + x_offset, 16))
    stride = 2 if width > 8 else 1
    for y in range(min(height, 16 - y_offset)):
        bits = int.from_bytes(glyph[3 + y * stride:3 + (y + 1) * stride], 'big')
        for x in range(width):
            if bits & (1 << (stride * 8 - 1 - x)):
                mask.putpixel((x + x_offset, y + y_offset), 255)
    return mask


def slice_tiles(bitmap, cells, stride=TILE_ADVANCE):
    """Cut a 12 px tall bitmap every `stride` px into `cells` tiles of 16 px.

    Each slice is pasted at column 0 of its tile, so columns `stride`..15 stay blank (the next sprite
    is drawn `stride` px further right and would cover them anyway).
    """
    if not 0 < stride <= TILE_WIDTH:
        raise ValueError('stride must be 1..16 px')
    if bitmap.height != TILE_HEIGHT or bitmap.width > cells * stride:
        raise ValueError('Bitmap does not fit the requested cells')
    padded = Image.new('L', (cells * stride, TILE_HEIGHT))
    padded.paste(bitmap, (0, 0))
    tiles = []
    for cell in range(cells):
        tile = Image.new('L', (TILE_WIDTH, TILE_HEIGHT))
        tile.paste(padded.crop((cell * stride, 0, (cell + 1) * stride, TILE_HEIGHT)), (0, 0))
        tiles.append(pack_tile(tile))
    return tiles


def unpack_tile(tile):
    """Inverse of pack_tile: a 16x12 'L' image (0/255)."""
    image = Image.new('L', (TILE_WIDTH, TILE_HEIGHT))
    for y in range(TILE_HEIGHT):
        for pair in range(TILE_WIDTH // 2):
            byte = tile[y * 8 + pair]
            image.putpixel((pair * 2, y), 255 if byte >> 4 else 0)
            image.putpixel((pair * 2 + 1, y), 255 if byte & 15 else 0)
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--text', required=True)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    pairs, tiles = render_pairs(args.text)
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / 'expected.bin').write_bytes(b''.join(tiles))
    words = [struct.unpack('>24I', tile) for tile in tiles]
    header = 'static const roo_u32 paired_tiles[][24] = {\n'
    header += ''.join('    {' + ', '.join(f'{value:#010x}u' for value in row) + '},\n' for row in words)
    (args.out / 'paired_tiles.h').write_text(header + '};\n')
    (args.out / 'pairs.json').write_text(json.dumps(dict(text=args.text, pairs=pairs, first_token=0x0800), indent=2) + '\n')
    print(f'Generated {len(tiles)} scenario font tiles')


if __name__ == '__main__':
    main()
