#!/usr/bin/env python3
"""Match captured rerelease message calls to their exact disc records."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / 'translation'))
from build_sd import Disc, fingerprint, read_member


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--blob-dump', type=Path, required=True)
    parser.add_argument('--trace-audit', type=Path, required=True)
    parser.add_argument('--scenario', type=Path, help='optional rebuilt SCENARIO.DAT from the trace pack')
    parser.add_argument('--reference', type=Path, help='original trace from the same input replay')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    audit = json.loads(args.trace_audit.read_text())
    boot = audit['sdk_boot_info_offset']
    blob = args.blob_dump.read_bytes()
    if blob[boot:boot + 8] != b'ROO1\x00\x00\x00\x30' or blob[boot + 32:boot + 36] != b'DONE':
        raise ValueError('Trace SDK startup did not finish')
    address, stride, count = struct.unpack_from('>III', blob, boot + 36)
    start = address - audit.get('blob_base', 0x02800000)
    if stride != 140 or not 0 < count <= 128 or start < 0 or start + count * stride > len(blob):
        raise ValueError('Trace record bounds do not match the diagnostic runtime')
    with Disc(args.image) as disc:
        expected = json.loads((PROJECT / 'research' / 'rerelease-target.json').read_text())
        if fingerprint(disc) != expected:
            raise ValueError('Disc does not match T-20115G V1.001 target')
        if audit['target'] != expected:
            raise ValueError('Trace pack audit does not match the disc target')
        fad, size = next((fad, size) for name, fad, size in disc.files() if name == 'SCENARIO.DAT')
        archive = disc.file_bytes(fad, size)
    if args.scenario:
        replacement = args.scenario.read_bytes()
        entry = next((row for row in audit['replacements'] if row['file'] == 'SCENARIO.DAT'), None)
        if (entry is None or entry['source_sha256'] != hashlib.sha256(archive).hexdigest()
                or entry['localized_sha256'] != hashlib.sha256(replacement).hexdigest()):
            raise ValueError('Rebuilt scenario does not match the trace pack audit')
        archive = replacement
    extents = [read_member(archive, i) for i in range(struct.unpack_from('>H', archive, 8)[0])]
    rows = []
    for index in range(count):
        at = start + index * stride
        offset, style, tokens = struct.unpack_from('>IIH', blob, at)
        if not 0 < tokens <= 64:
            raise ValueError(f'Invalid token count in trace record {index}')
        raw = blob[at + 8:at + 10 + 2 * tokens]
        matches = [i for i, (lo, hi) in enumerate(extents)
                   if lo + offset + len(raw) <= hi and archive[lo + offset:lo + offset + len(raw)] == raw]
        rows.append(dict(trace=index, offset=offset, style=style, count=tokens, members=matches,
                         source_sha256=hashlib.sha256(raw).hexdigest()))
    if args.reference:
        reference = json.loads(args.reference.read_text())
        if len(reference) != len(rows):
            raise ValueError(f'Trace count changed from {len(reference)} to {len(rows)}')
        changed = 0
        for original, current in zip(reference, rows):
            if (any(original[key] != current[key] for key in ('offset', 'style', 'count'))
                    or not set(original['members']).intersection(current['members'])):
                raise ValueError(f'Trace call {current["trace"]} differs in order, style, count or source member')
            changed += original['source_sha256'] != current['source_sha256']
        print(f'{changed} calls have translated payloads and preserve the original call sequence.')
    args.out.write_text(json.dumps(rows, indent=2) + '\n')
    print(f'Checked {len(rows)} trace records. Matched {sum(bool(row["members"]) for row in rows)}.')


if __name__ == '__main__':
    main()
