#!/usr/bin/env python3
"""Carry one bank's translation rows over to another pressing's copy of the bank.

A bank's rows name it by SHA-256 and hold each message's per-bank glyph
numbers, so rows made for one pressing don't build against another whose bank
differs. Glyph cells are numbered by first use, so one changed character
renumbers every later cell. This matches messages by record number and by the
bitmaps of their glyphs, not the numbers, and writes rows for the new bank
with its numbers and SHA-256.

A message whose bitmaps differ stops the port unless it is named with
--changed RECORD=JAPANESE, which records the new pressing's Japanese for that
row. Its English is kept, so read both before allowing it.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from build_bank import _is_argument, split_lines
from extract_text import parse_bank

CELL = 128


def messages(data):
    script, index, table, words, font_at, font_size = struct.unpack_from('>6I', data)
    count = struct.unpack_from('>I', data, table)[0]
    offsets = struct.unpack_from(f'>{count - 1}I', data, table + 4)
    stream = struct.unpack_from(f'>{(font_at - words) // 2}H', data, words)
    out = [list(stream[s:stream.index(0xFFFF, s) + 1]) for s in offsets]
    cells = [data[font_at + g * CELL:font_at + (g + 1) * CELL] for g in range(font_size // CELL)]
    return out, cells


def bitmaps(message, cells):
    return [w if w >= 0xFFF0 or _is_argument(message, i) else cells[w] for i, w in enumerate(message)]


def glyphs(message):
    return '/'.join(' '.join(f'{w:04x}' for w in line) for line in split_lines(message))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--rows', type=Path, required=True, help='rows for the old bank')
    ap.add_argument('--old', type=Path, required=True, help='the bank those rows were made for')
    ap.add_argument('--new', type=Path, required=True, help='the other pressing\'s bank')
    ap.add_argument('--out', type=Path, required=True, help='new rows file')
    ap.add_argument('--changed', action='append', default=[], metavar='RECORD=JAPANESE')
    ap.add_argument('--pressing', required=True, help='name of the new pressing, for the row notes')
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit(f'{args.out} exists')
    old, new = args.old.read_bytes(), args.new.read_bytes()
    batch = json.loads(args.rows.read_text())
    if batch.get('sourceId') != hashlib.sha256(old).hexdigest():
        raise SystemExit('--old is not the bank the rows were made for')
    if not parse_bank(old) or not parse_bank(new):
        raise SystemExit('not a text bank')
    changed = {int(k): v for k, v in (c.split('=', 1) for c in args.changed)}
    (om, oc), (nm, nc) = messages(old), messages(new)
    if len(om) != len(nm):
        raise SystemExit(f'message counts differ: {len(om)} and {len(nm)}')
    differ = [i for i in range(len(om)) if bitmaps(om[i], oc) != bitmaps(nm[i], nc)]
    if set(differ) != set(changed):
        raise SystemExit(f'messages that differ: {differ}; named with --changed: {sorted(changed)}')
    rows = []
    for row in batch['rows']:
        n = row['record']
        if row['glyphs'] != glyphs(om[n]):
            raise SystemExit(f'record {n}: row glyphs do not match the old bank')
        row = dict(row, glyphs=glyphs(nm[n]))
        if n in changed:
            note = f'{args.pressing} Japanese differs from the pressing translated: was {row["original"]!r}.'
            row.update(original=changed[n], note=' '.join(x for x in (row.get('note'), note) if x))
        rows.append(row)
    out = dict(batch, sourceId=hashlib.sha256(new).hexdigest(), rows=rows,
               portedFrom={'sourceId': batch['sourceId'], 'pressing': args.pressing, 'changedRecords': sorted(changed)})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n')
    print(f'{args.out}: {len(rows)} rows, {len(changed)} with different Japanese, '
          f'{sum(1 for a, b in zip(om, nm) if a != b)} renumbered')


if __name__ == '__main__':
    main()
