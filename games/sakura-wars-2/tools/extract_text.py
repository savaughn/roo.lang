#!/usr/bin/env python3
"""Export Sakura Wars 2 scenario text banks as glyph-index records.

Bank layout (GS-9169 V1.004, first seen in SAKURA1/SK0101.BIN):
  six BE32 words: script offset, 0x18 (index table), message table offset,
  message words offset, font offset, font byte size (file ends after font).
  Message table: BE32 word count N, then N-1 BE32 offsets counted in BE16
  words from the message section. Message words are per-bank glyph numbers;
  0xFFFE is a line break and 0xFFFF ends a message; 0xFFFA-0xFFFD also occur
  (meaning not traced) and are exported as negative numbers.
  Font: 16x16 4bpp cells, 128 bytes each, numbered by first use in the bank.

Scans every file on each disc for that shape, so it finds banks by structure
and not by name. Writes records.json, glyphs.bin (unique cells across all
banks) and banks.json (per-bank hashes and counts) to --out. Read-only on the
disc images.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
from saturn_disc import Disc  # noqa: E402

CELL = 128


WITH_ARGUMENT = (0xFFFA, 0xFFFB, 0xFFFC)  # one argument word follows (seen 1-180: frame delays, modes)
ARG_BASE = -0x20000  # argument words are stored as ARG_BASE + value (so value = word & 0xFFFF)


def parse_bank(data):
    """Return (messages, font) or None when the file is not a text bank."""
    if len(data) < 24 + 8:
        return None
    script, index, table, words, font, font_size = struct.unpack_from('>6I', data)
    if index != 0x18 or not index < script < table < words < font:
        return None
    if font + font_size != len(data) or font_size % CELL or (words - table) % 4 or (font - words) % 2:
        return None
    count = struct.unpack_from('>I', data, table)[0]
    if count * 4 != words - table or count < 1:
        return None
    offsets = struct.unpack_from(f'>{count - 1}I', data, table + 4)
    stream = struct.unpack_from(f'>{(font - words) // 2}H', data, words)
    glyphs = font_size // CELL
    if list(offsets) != sorted(offsets) or (offsets and offsets[-1] >= len(stream)):
        return None
    messages = []
    for start in offsets:
        lines, end, argument = [[]], None, False
        for pos in range(start, len(stream)):
            word = stream[pos]
            if argument:
                # the word after FFFA/FFFB/FFFC is that control's argument (a delay or mode
                # number), not a glyph; kept as ARG_BASE + value so `& 0xFFFF` gives the value
                lines[-1].append(ARG_BASE + word)
                argument = False
                continue
            if word == 0xFFFF:
                end = pos
                break
            if word == 0xFFFE:
                lines.append([])
            elif word < glyphs:
                lines[-1].append(word)
            elif word >= 0xFFF0:
                lines[-1].append(word - 0x10000)  # other control word, kept as a negative number
                argument = word in WITH_ARGUMENT
            else:
                return None
        if end is None:
            return None
        messages.append({'word': start, 'lines': lines})
    return messages, data[font:font + font_size], script_hints(data[script:table])


def script_hints(section):
    """Static reading of the script words, not a traced interpreter.

    Statements appear to end with 0x7FFE; 0xCnnn pushes a 12-bit constant and
    the last word is the operation. Operation 0x0103 takes (message number
    from 1, voice number or 0) in every bank checked, and 0x0102 precedes it
    with what look like character/portrait arguments. Returned per message
    index as {'voice': n, 'op102': [...]}; treat both as leads.
    """
    words = struct.unpack_from(f'>{len(section) // 2}H', section)
    hints, statement, last102 = {}, [], None
    for word in words:
        if word != 0x7FFE:
            statement.append(word)
            continue
        pushes = [w & 0xFFF for w in statement[:-1] if w >> 12 == 0xC]
        if statement and statement[-1] == 0x0102:
            last102 = pushes
        elif statement and statement[-1] == 0x0103 and len(pushes) >= 2 and pushes[0]:
            hints.setdefault(pushes[0] - 1, {'voice': pushes[1], 'op102': last102})
        statement = []
    return hints


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--image', action='append', required=True, help='disc CUE; repeat per disc')
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    table, ids, banks, records, seen = [], {}, [], [], {}
    for number, cue in enumerate(args.image, 1):
        with Disc(cue) as disc:
            product = disc.identity()[0].decode('ascii', 'replace')
            for path, fad, size in sorted(disc.files()):
                if size < 32 or size > 4 * 1024 * 1024 or fad + (size + 2047) // 2048 > disc.sector_count + 150:
                    continue
                head = disc.file_bytes(fad, 24)
                if len(head) < 24 or struct.unpack_from('>I', head, 4)[0] != 0x18:
                    continue
                data = disc.file_bytes(fad, size)
                parsed = parse_bank(data)
                if not parsed:
                    continue
                digest = hashlib.sha256(data).hexdigest()
                if digest in seen:
                    seen[digest]['discs'].append(number)
                    continue
                messages, font, hints = parsed
                local = []
                for i in range(0, len(font), CELL):
                    cell = font[i:i + CELL]
                    if cell not in ids:
                        ids[cell] = len(table)
                        table.append(cell)
                    local.append(ids[cell])
                recs = [{'lines': [[local[g] if g >= 0 else g for g in line] for line in m['lines']],
                         'local': m['lines'], 'word': m['word'], 'hint': hints.get(i)}
                        for i, m in enumerate(messages)]
                bank = {'file': path, 'product': product, 'discs': [number], 'sha256': digest, 'size': size,
                        'messages': len(recs), 'font_cells': len(local),
                        'messages_with_script_hint': sum(1 for r in recs if r['hint']),
                        'voiced_hint': sum(1 for r in recs if r['hint'] and r['hint']['voice'])}
                seen[digest] = bank
                banks.append(bank)
                records.append({'file': path, 'sha256': digest, 'records': recs})
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / 'records.json').write_text(json.dumps(records))
    (args.out / 'glyphs.bin').write_bytes(b''.join(table))
    (args.out / 'banks.json').write_text(json.dumps(banks, indent=1) + '\n')
    total = sum(b['messages'] for b in banks)
    uses = sum(sum(g >= 0 for g in line) for f in records for r in f['records'] for line in r['lines'])
    print(f'{len(banks)} banks, {total} messages, {uses} glyph uses, {len(table)} unique glyph cells')


if __name__ == '__main__':
    main()
