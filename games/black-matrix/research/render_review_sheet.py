#!/usr/bin/env python3
"""Render exact native glyphs and controls for a bounded translation batch."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw

from read_scenario_glyphs import read_native_banks, read_records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True, type=Path)
    parser.add_argument('--index', required=True, type=Path, help='candidate index or collect_trace.py output')
    parser.add_argument('--member', required=True, type=int)
    parser.add_argument('--start', type=lambda value: int(value, 0), default=0)
    parser.add_argument('--count', type=int, default=16)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    if not 1 <= args.count <= 64:
        raise ValueError('Select between 1 and 64 records per review batch')
    index = json.loads(args.index.read_text())
    if isinstance(index, list):
        source = [dict(row, member=args.member) for row in index if args.member in row['members']]
    else:
        source = index['candidates']
    selected = {}
    for row in source:
        if row['member'] == args.member and row['offset'] >= args.start:
            selected.setdefault(row['offset'], row)
    rows = [selected[offset] for offset in sorted(selected)[:args.count]]
    if not rows:
        raise ValueError('No candidate records in this member range')
    scenario, font, _ = read_native_banks(args.image)
    records = read_records({'candidates': rows}, scenario)
    for row, record in zip(rows, records):
        row['native_line_cells'] = [len(line) for line in record]
    args.out.mkdir(parents=True, exist_ok=False)
    for first in range(0, len(rows), 8):
        group = records[first:first + 8]
        width = max(512, 12 + 32 * max(len(line) for record in group for line in record))
        height = sum(24 + 30 * len(record) for record in group)
        sheet = Image.new('RGB', (width, height), '#151515')
        draw = ImageDraw.Draw(sheet)
        y = 0
        for row, record in zip(rows[first:first + 8], group):
            draw.text((5, y), f'Member {args.member}  offset {row["offset"]:#x}', fill='white')
            y += 24
            for line in record:
                for column, token in enumerate(line):
                    x = 5 + column * 32
                    if token >= len(font) // 24:
                        draw.text((x, y), f'{token:04x}', fill='yellow')
                    else:
                        glyph = Image.frombytes('1', (16, 12), font[token * 24:(token + 1) * 24])
                        sheet.paste(glyph.convert('RGB').resize((32, 24), Image.Resampling.NEAREST), (x, y))
                y += 30
        sheet.save(args.out / f'sheet-{first // 8 + 1}.png')
    (args.out / 'review.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n')
    print(f'Rendered {len(rows)} disc-checked candidate records in {args.out}')


if __name__ == '__main__':
    main()
