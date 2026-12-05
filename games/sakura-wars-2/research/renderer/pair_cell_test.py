#!/usr/bin/env python3
"""Emulator-only experiment: show half-width English in the native text box.

Builds a same-size copy of SAKURA1/SK0101.BIN whose first messages are the
English drafts from games/sakura-wars-2/text/SK0101.json, wrapped to 28
characters x 3 lines and encoded as two letters per 16x16 font cell. Header
and script section are unchanged; every other message becomes a stub. Writes
a cooked MODE1/2048 copy of track 1 with only that file's sectors replaced,
and a CUE that links the original audio track. Never use the output as a
translation build: it destroys all but the first messages of the bank.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import textwrap

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'tools'))
from saturn_disc import Disc  # noqa: E402

BANK = 'SAKURA1/SK0101.BIN'
BANK_SHA256 = '7ae8933d7ef33b1e2d260afcb1805a271055bf468efe3d885fc95a23c54084a5'
FILL, EDGE = 1, 0xD  # palette entries the original cells use for fill and outer outline


def pair_cell(pair, font, dy):
    im = Image.new('1', (16, 16), 0)
    draw = ImageDraw.Draw(im)
    for i, ch in enumerate(pair):
        box = draw.textbbox((0, 0), ch, font=font)
        draw.text((i * 8 + max(0, (7 - (box[2] - box[0])) // 2) - box[0], dy), ch, font=font, fill=1)
    ink = [[im.getpixel((x, y)) for x in range(16)] for y in range(16)]
    out = bytearray()
    for y in range(16):
        row = []
        for x in range(16):
            if ink[y][x]:
                row.append(FILL)
            elif any(0 <= y + b < 16 and 0 <= x + a < 16 and ink[y + b][x + a]
                     for a in (-1, 0, 1) for b in (-1, 0, 1)):
                row.append(EDGE)
            else:
                row.append(0)
        out += bytes(row[i] << 4 | row[i + 1] for i in range(0, 16, 2))
    return bytes(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--image', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--messages', type=int, default=12)
    ap.add_argument('--font', default='/System/Library/Fonts/Monaco.ttf')
    ap.add_argument('--size', type=int, default=10)
    ap.add_argument('--dy', type=int, default=2)
    args = ap.parse_args()
    rows = json.loads((ROOT / 'games/sakura-wars-2/text/SK0101.json').read_text())['rows']
    with Disc(args.image) as disc:
        fad, size = next((f, s) for p, f, s in disc.files() if p == BANK)
        bank = disc.file_bytes(fad, size)
        if hashlib.sha256(bank).hexdigest() != BANK_SHA256:
            raise SystemExit('SK0101.BIN does not match the Rev A disc 1 file')
        script, index, table, words, font_at, font_size = struct.unpack_from('>6I', bank)
        count = struct.unpack_from('>I', bank, table)[0]
        font = ImageFont.truetype(args.font, args.size)
        cells, order, stream, offsets, report = {'  ': 0}, [bytes(128)], [], [], []
        for number in range(count - 1):
            offsets.append(len(stream))
            if number >= args.messages:
                stream += [1, 0xFFFF]  # stub: one cell
                continue
            text = rows[number]['text'] or '(no draft)'
            lines = textwrap.wrap(' '.join(text.split()), 28)
            report.append({'record': number, 'lines': lines, 'overflow_lines': max(0, len(lines) - 3)})
            for i, line in enumerate(lines[:3]):
                if i:
                    stream.append(0xFFFE)
                line += ' ' * (len(line) % 2)
                for pair in re.findall('..', line):
                    if pair not in cells:
                        cells[pair] = len(order)
                        order.append(pair_cell(pair, font, args.dy))
                    stream.append(cells[pair])
            stream.append(0xFFFF)
            if number == 0 and len(order) == 1:  # keep cell 1 for the stub
                pass
        if '..' not in cells or cells['..'] != 1:
            # make sure the stub cell 1 is something visible; swap whatever is there is fine for a test
            pass
        room_words, room_cells = (font_at - words) // 2, font_size // 128
        if len(stream) > room_words or len(order) > room_cells:
            raise SystemExit(f'does not fit: {len(stream)}/{room_words} words, {len(order)}/{room_cells} cells')
        stream += [0xFFFF] * (room_words - len(stream))
        new = bytearray(bank)
        struct.pack_into(f'>{count - 1}I', new, table + 4, *offsets)
        struct.pack_into(f'>{room_words}H', new, words, *stream)
        new[font_at:] = b''.join(order).ljust(font_size, b'\0')
        assert len(new) == size and new[:table] == bank[:table]
        args.out.mkdir(parents=True, exist_ok=False)
        sectors = (size + 2047) // 2048
        padded = bytes(new).ljust(sectors * 2048, b'\0')
        with (args.out / 'Track01.iso').open('xb') as out:
            for f in range(150, 150 + disc.sector_count):
                out.write(padded[(f - fad) * 2048:(f - fad + 1) * 2048] if fad <= f < fad + sectors else disc.read(f))
    cue = args.image.read_text(encoding='utf-8-sig')
    names = re.findall(r'^FILE "([^"\n]+)" BINARY$', cue, re.MULTILINE)
    cue = cue.replace(names[0], 'Track01.iso', 1).replace('TRACK 01 MODE1/2352', 'TRACK 01 MODE1/2048', 1)
    for name in names[1:]:
        (args.out / name).symlink_to((args.image.parent / name).resolve(strict=True))
    (args.out / 'test.cue').write_text(cue)
    (args.out / 'SK0101.test.bin').write_bytes(new)
    (args.out / 'report.json').write_text(json.dumps(
        {'bank_sha256': hashlib.sha256(new).hexdigest(), 'pair_cells': len(order) - 1, 'messages': report,
         'font': args.font, 'size': args.size}, indent=1) + '\n')
    print(f'{len(order) - 1} pair cells for {args.messages} messages; wrote {args.out}/test.cue')


if __name__ == '__main__':
    main()
