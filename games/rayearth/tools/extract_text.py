#!/usr/bin/env python3
"""Extract Rayearth JP message text as glyph sequences.

Each message file carries its own font, numbered in order of first use, so a
new code arriving out of sequence means the parser misread a control byte.
Writes records.json and glyphs.bin (unique bitmaps) to --out.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import runpy
import struct
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
Disc = runpy.run_path(str(ROOT / 'tools/trans'))['Disc']

ONE_BYTE_GLYPHS = 0xff - 0x21 + 1
GLYPH_BYTES = 128
SPACE = 0x10
# Fixed bytes after a control code's leading value. A value with its high bit
# set takes two bytes. Without this, argument bytes look like glyph codes.
VALUE_ARGS = {0x12: 0, 0x14: 1, 0x15: 1}
FIXED_ARGS = {0x0f: 4, 0x13: 2, 0x17: 2}


def control_length(rec, i):
    b = rec[i]
    if b == 0x11:
        op = rec[i + 1] if i + 1 < len(rec) else 0xff
        if op > 5:
            return 3
        # Speaker change: op, argument, then mouth-shape bytes up to a zero.
        j = i + 3
        while j < len(rec) and rec[j]:
            j += 1
        return j + 1 - i
    if b in VALUE_ARGS:
        long_value = i + 1 < len(rec) and rec[i + 1] & 0x80
        return 1 + (2 if long_value else 1) + VALUE_ARGS[b]
    return 1 + FIXED_ARGS.get(b, 0)


def is_message_file(head, size):
    table_end, glyphs, glyphs_end, first = struct.unpack_from('>I', head)[0], *struct.unpack_from('>3I', head, 4)
    return (table_end == 12 and first >= 4 and first % 4 == 0 and first + 12 <= glyphs
            and glyphs <= glyphs_end <= size and (glyphs_end - glyphs) % GLYPH_BYTES == 0)


def records(data):
    glyphs = struct.unpack_from('>I', data, 4)[0]
    first = struct.unpack_from('>I', data, 12)[0] + 12
    offs = [o + 12 for o in struct.unpack_from(f'>{(first - 12) // 4}I', data, 12)]
    return [data[o:(offs[i + 1] if i + 1 < len(offs) else glyphs)] for i, o in enumerate(offs)]


def tokens(rec):
    """Yields ('g', glyph index), ('s', space) or ('c', control bytes)."""
    i = 0
    while i < len(rec):
        b = rec[i]
        if b == 0x1c:
            yield 'g', ONE_BYTE_GLYPHS + rec[i + 1]
            i += 2
        elif b >= 0x21:
            yield 'g', b - 0x21
            i += 1
        elif b == SPACE:
            yield 's', b
            i += 1
        else:
            n = control_length(rec, i)
            yield 'c', rec[i:i + n]
            i += n


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--image', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    disc = Disc(str(args.image))
    unique, table = {}, []
    out_files, bad, totals = [], [], collections.Counter()
    for name, fad, size in disc.files():
        name = name.upper()
        if size < 32 or name.endswith(('.CPK', '.ADP', '.SND')) or name == 'CDDA1':
            continue
        if not is_message_file(disc.read(fad), size):
            continue
        data = disc.file_bytes(fad, size)
        glyph_off, glyph_end = struct.unpack_from('>2I', data, 4)
        glyph_count = (glyph_end - glyph_off) // GLYPH_BYTES
        next_new, violations, seen, recs = 0, [], set(), []
        for index, rec in enumerate(records(data)):
            lines, line = [], []
            for kind, value in tokens(rec):
                if kind == 'g':
                    if value not in seen:
                        if value != next_new:
                            violations.append((index, value, next_new))
                        seen.add(value)
                        next_new = max(next_new, value + 1)
                    if value >= glyph_count:
                        violations.append((index, value, 'past end'))
                        continue
                    bitmap = data[glyph_off + value * GLYPH_BYTES:glyph_off + (value + 1) * GLYPH_BYTES]
                    key = hashlib.sha1(bitmap).hexdigest()
                    if key not in unique:
                        unique[key] = len(table)
                        table.append(bitmap)
                    line.append(unique[key])
                elif kind == 's':
                    line.append(-1)
                elif line:
                    lines.append(line)
                    line = []
            if line:
                lines.append(line)
            recs.append({'lines': lines, 'raw': rec.hex()})
        totals['files'] += 1
        totals['records'] += len(recs)
        totals['lines'] += sum(len(r['lines']) for r in recs)
        totals['glyph_uses'] += sum(1 for r in recs for ln in r['lines'] for g in ln if g >= 0)
        if violations:
            bad.append((name, glyph_count, len(seen), violations[:3]))
        totals['unused_glyphs'] += glyph_count - len(seen)
        out_files.append({'file': name, 'records': recs})
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / 'records.json').write_text(json.dumps(out_files))
    (args.out / 'glyphs.bin').write_bytes(b''.join(table))
    print(dict(totals), 'unique glyph bitmaps', len(table))
    print('files failing the first-use check:', len(bad))
    for row in bad[:25]:
        print(' ', row)


if __name__ == '__main__':
    main()
