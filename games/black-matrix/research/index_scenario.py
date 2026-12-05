#!/usr/bin/env python3
"""Inventory plausible short scenario messages for local review and tracing."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import sys

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / 'translation'))
from build_sd import Disc, fingerprint, read_member


def candidates(member):
    # This tests the known message operand shape at every byte. Other opcodes
    # can contain the same bytes. An entry needs independent review or trace.
    for opcode_offset in range(16, len(member) - 3):
        opcode, skip = member[opcode_offset:opcode_offset + 2]
        if opcode not in (20, 21, 22) or skip > 4:
            continue
        offset = opcode_offset + 2 + skip
        if offset % 2 or offset + 2 > len(member):
            continue
        count = struct.unpack_from('>H', member, offset)[0]
        end = offset + 2 + 2 * count
        if not 6 <= count <= 64 or end > len(member):
            continue
        raw = member[offset:end]
        tokens = struct.unpack_from(f'>{count}H', raw, 2)
        if len(set(tokens)) < 5 or any(token >= 2048 and token != 0xf000
                                      and token >> 8 not in (0xf1, 0xf2) for token in tokens):
            continue
        widths = [0]
        controls = []
        for token in tokens:
            if token == 0xf000:
                widths.append(0)
            else:
                widths[-1] += 1
                if token >= 2048:
                    controls.append(f'{token:04x}')
        yield dict(offset=offset, opcode_offset=opcode_offset, opcode=opcode,
                   source_sha256=hashlib.sha256(raw).hexdigest(),
                   native_line_cells=widths, controls=controls)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    expected = json.loads((PROJECT / 'research' / 'rerelease-target.json').read_text())
    with Disc(args.image) as disc:
        if fingerprint(disc) != expected:
            raise ValueError('Disc does not match T-20115G V1.001 target')
        fad, size = next((fad, size) for name, fad, size in disc.files() if name == 'SCENARIO.DAT')
        archive = disc.file_bytes(fad, size)
    member_count = struct.unpack_from('>H', archive, 8)[0]
    rows = []
    for index in range(member_count):
        start, end = read_member(archive, index)
        rows.extend(dict(row, member=index) for row in candidates(archive[start:end]))
    counts = Counter(row['source_sha256'] for row in rows)
    stats = dict(member_count=member_count, candidate_count=len(rows), unique_record_hashes=len(counts),
                 candidates_with_extra_controls=sum(bool(row['controls']) for row in rows))
    report = dict(evidence='Heuristic scan of bounded opcode and operand shapes. Review and trace before packing.',
                  stats=stats, candidates=rows)
    with args.out.open('x') as file:
        json.dump(report, file, indent=2)
        file.write('\n')
    print(json.dumps(stats))


if __name__ == '__main__':
    main()
