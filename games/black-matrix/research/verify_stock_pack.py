#!/usr/bin/env python3
"""Compare Japanese and FMAP-materialized stock emulator traces."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / 'translation'))
from build_sd import read_member
from eng_fmap import _decode_fmap_runs, parse_pack


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True, type=Path)
    parser.add_argument('--pack', required=True, type=Path)
    parser.add_argument('--probe', required=True, type=Path)
    parser.add_argument('--original-run', required=True, type=Path)
    parser.add_argument('--translated-run', required=True, type=Path)
    parser.add_argument('--expected-translated', required=True, type=int)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    data = args.pack.read_bytes()
    pack_hash = hashlib.sha256(data).hexdigest()
    pack_audit = json.loads(args.pack.with_suffix('.audit.json').read_text())
    if pack_audit['pack_sha256'] != pack_hash:
        raise ValueError('Pack differs from its build audit')
    version, sections = parse_pack(data)
    if version != 2 or b'FMAP' not in sections:
        raise ValueError('Expected a checked FMAP SD pack')
    subprocess.run([sys.executable, str(ROOT / 'tools/trans'), 'check', str(args.pack), str(args.image)], check=True)
    archive = args.pack.parent / 'SCENARIO.DAT'
    original_audit = args.probe / 'trace-audit.json'
    translated_audit = json.loads(original_audit.read_text())
    translated_audit['replacements'] = pack_audit['replacements']
    collector = [sys.executable, str(HERE / 'collect_trace.py'), '--image', str(args.image)]
    with tempfile.TemporaryDirectory(prefix='bm-verify-', dir=args.out.parent) as directory:
        temp = Path(directory)
        native = temp / 'original.json'
        localized = temp / 'translated.json'
        audit = temp / 'translated-audit.json'
        audit.write_text(json.dumps(translated_audit))
        subprocess.run([*collector, '--blob-dump', str(args.original_run / 'blob.bin'),
                        '--trace-audit', str(original_audit), '--out', str(native)], check=True)
        subprocess.run([*collector, '--blob-dump', str(args.translated_run / 'blob.bin'),
                        '--trace-audit', str(audit), '--scenario', str(archive),
                        '--reference', str(native), '--out', str(localized)], check=True)
        before = json.loads(native.read_text())
        after = json.loads(localized.read_text())
    translated = sum(a['source_sha256'] != b['source_sha256'] for a, b in zip(before, after, strict=True))
    if translated != args.expected_translated:
        raise ValueError(f'Expected {args.expected_translated} English calls, observed {translated}')
    japanese_ram = (args.original_run / 'highram.bin').read_bytes()
    english_ram = (args.translated_run / 'highram.bin').read_bytes()
    cursors = {}
    for name, offset in [('vm', 0x270), ('message', 0xe130)]:
        original = struct.unpack_from('>I', japanese_ram, offset)[0]
        current = struct.unpack_from('>I', english_ram, offset)[0]
        if original != current:
            raise ValueError(f'{name} cursor differs: {original:#x} and {current:#x}')
        cursors[name] = f'{current:#010x}'
    active = (args.translated_run / 'lowram.bin').read_bytes()
    scenario = archive.read_bytes()
    members = []
    for index in range(struct.unpack_from('>H', scenario, 8)[0]):
        start, end = read_member(scenario, index)
        if active[0x4000:0x4000 + end - start] == scenario[start:end]:
            members.append(index)
    if not members:
        raise ValueError('Active scenario in RAM does not match the rebuilt archive')
    report = dict(target='T-20115G V1.001', pack_sha256=pack_hash,
                  fmap_sectors=sum(count for _, count, _, _ in _decode_fmap_runs(sections[b'FMAP'])),
                  stock_backend=dict(evidence='Cooked image from SD pack sectors with stock RAM trace probe.',
                                     matching_loaded_members=members, cursors=cursors,
                                     native_initializer_calls=len(after), translated_calls=translated,
                                     matching_original_order_counts_and_styles=True),
                  original_trace=before, translated_trace=after)
    with args.out.open('x') as file:
        json.dump(report, file, indent=2)
        file.write('\n')
    print(f'Original cursors matched. Loaded members {members}. Wrote {args.out}.')


if __name__ == '__main__':
    main()
