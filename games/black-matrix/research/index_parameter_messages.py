#!/usr/bin/env python3
"""Index the fixed text slots in the T-20115G parameter message bank."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

GAME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GAME / 'translation'))
from build_sd import Disc, fingerprint, read_member

SLOT_SIZE = 128
MEMBER = 5


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--hints', type=Path, help='optional local scenario-kanji-hints.json')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    target = json.loads((GAME / 'research/rerelease-target.json').read_text())
    with Disc(args.image) as disc:
        if fingerprint(disc) != target:
            raise ValueError('Disc does not match T-20115G V1.001 target')
        fad, size = next((fad, size) for name, fad, size in disc.files()
                         if name == 'PARAMETA.DAT')
        archive = disc.file_bytes(fad, size)
    start, end = read_member(archive, MEMBER)
    bank = archive[start:end]
    if len(bank) != 96 * SLOT_SIZE:
        raise ValueError('Unexpected parameter message bank allocation')
    translation = GAME / 'translation'
    latin = json.loads((translation / 'latin-glyphs.json').read_text())['glyphs']
    known = {token: character for character, token in latin.items()}
    for name in ('japanese-kana', 'japanese-extra-glyphs'):
        data = json.loads((translation / f'{name}.json').read_text())
        known.update({int(token): character for token, character in data['glyphs'].items()})
    hints = json.loads(args.hints.read_text())['suggestions'] if args.hints else {}
    records = []
    for slot, offset in enumerate(range(0, len(bank), SLOT_SIZE)):
        count = struct.unpack_from('>H', bank, offset)[0]
        if count > (SLOT_SIZE - 2) // 2:
            raise ValueError(f'Slot {slot}: token count exceeds its native allocation')
        if not count:
            continue
        record = bank[offset:offset + 2 + 2 * count]
        tokens = struct.unpack_from(f'>{count}H', record, 2)
        lines = [[]]
        widths = [0]
        for token in tokens:
            if token == 0xf000:
                lines.append([])
                widths.append(0)
                continue
            widths[-1] += 1
            hint = hints.get(str(token), {}).get('suggestion')
            marked = f'⟦{token:04x}:{hint}⟧' if hint else f'⟦{token:04x}⟧'
            lines[-1].append(known.get(token, marked))
        records.append(dict(member=MEMBER, slot=slot, offset=offset,
                            source_sha256=hashlib.sha256(record).hexdigest(),
                            native_line_cells=widths, japanese=[''.join(line) for line in lines],
                            tokens=[f'{token:04x}' for token in tokens]))
    with args.out.open('x') as file:
        json.dump(records, file, ensure_ascii=False, indent=2)
        file.write('\n')
    print(f'Indexed {len(records)} parameter message slots in {args.out}')


if __name__ == '__main__':
    main()
