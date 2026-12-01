#!/usr/bin/env python3
"""Contributor-owned executable: translated BPE blocks + custom SH-2 startup.

This deliberately uses no SDK startup, roo_main, or adapter manifest. The ELF
contains the entire original-entry restore, verified RAM patches and English
assets. `trans pack` treats all of it as opaque code/data.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
from executable_sdk import fingerprint
from saturn_disc import Disc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True)
    parser.add_argument('--menu', type=Path, required=True, help='reviewed localized SCRL_SLT.DAT')
    parser.add_argument('--backup', type=Path, required=True, help='reviewed localized BACKUP.DAT')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists():
        raise ValueError('output directory already exists')
    # These facts belong to this contributor project, not the SDK or firmware.
    with Disc(args.image) as disc:
        target = fingerprint(disc)
        first = disc.file_bytes(178, 240208)
    if (target['identity_hex'] != b'GS-9047   V1.000'.hex()
            or target['ip_crc32'] != 0x3e145450
            or target['first_read']['name'] != '0RALLY.DAT'
            or target['first_read']['fad'] != 178
            or target['first_read']['size'] != 240208
            or target['first_read']['load_address'] != 0x06004000
            or target['first_read']['sha256'] != '795a792c3ca194226bad1e90a9de00b580be32d2c7a5c88991eeb5d0fae1a656'):
        raise ValueError('requires the exact GS-9047 V1.000 executable revision')
    pointers = [
        (0x0602203c, 0x02408608, 'title', 0xfde40200),
        (0x06022048, 0x02409df4, 'mode', 0xfde40200),
        (0x06021fb4, 0x0240ea6c, 'controls', 0xfde40200),
        (0x06022300, 0x0240ea6c, 'controls', 0xfde40200),
        (0x060226ec, 0x0240ea6c, 'controls', 0xfde40200),
        (0x060303d0, 0x02882000, 'save_warning', 0xfd97e000),
    ]
    for address, expected, _, _ in pointers:
        if struct.unpack_from('>I', first, address - 0x06004000)[0] != expected:
            raise ValueError(f'original pointer mismatch at {address:#x}')
    if first[:12].hex() != 'e0f0400ed0316f03d8316082':
        raise ValueError('unexpected game entry bytes')
    sources = {'menu': args.menu.resolve(), 'backup': args.backup.resolve()}
    blocks = [('title', 'menu', 0x4808), ('mode', 'menu', 0x5ff4),
              ('controls', 'menu', 0xac6c), ('save_warning', 'backup', 0x800)]
    assets = []
    for label, source, offset in blocks:
        data = sources[source].read_bytes()
        if offset + 4 > len(data):
            raise ValueError('localized asset has no length word')
        length = struct.unpack_from('>I', data, offset)[0]
        if not length or offset + 4 + length > len(data):
            raise ValueError('localized block is truncated')
        if source == 'backup' and length != 47161:
            raise ValueError('save-warning block length changed')
        assets.append((label, sources[source], offset, length + 4))
    # Copy the existing contributor's checked assembly startup as source, then
    # fully resolve its entry bytes, pointer table and assets before linking.
    source = (ROOT / 'games/sega-rally/disc_entry.S').read_text()
    source = source.replace('entry_address:\n .long 0', 'entry_address:\n .long 0x06004000')
    source = source.replace('original_bytes:\n .space 12',
                            'original_bytes:\n .byte ' + ','.join(str(b) for b in first[:12]))
    for address, expected, label, delta in pointers:
        source += f' .long 0x{address:x},0x{expected:x},english_{label}-0x{delta:x}\n'
    source += ' .long 0,0,0\n'
    for label, path, offset, length in assets:
        source += f'.align 2\nenglish_{label}:\n .incbin {json.dumps(str(path))},{offset},{length}\n'
    out.mkdir(parents=True)
    assembly = out / 'translation.S'
    assembly.write_text(source)
    target_path = out / 'target.json'
    target_path.write_text(json.dumps(target, indent=2) + '\n')
    def run(*argv):
        subprocess.run([str(a) for a in argv], check=True)
    elf, pack = out / 'translation.elf', out / 'translation.lang'
    run(sys.executable, ROOT / 'tools/trans', 'compile', '--no-startup', assembly, '-o', elf)
    run(sys.executable, ROOT / 'tools/trans', 'pack', '--elf', elf,
        '--image', args.image, '--target', target_path, '--physical-disc', '-o', pack)
    audit = {'source_entry': str(ROOT / 'games/sega-rally/disc_entry.S'),
             'source_entry_sha256': hashlib.sha256((ROOT / 'games/sega-rally/disc_entry.S').read_bytes()).hexdigest(),
             'localized_inputs': {name: {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
                                  for name, path in sources.items()},
             'startup': 'custom contributor assembly; no SDK boot object or adapter',
             'physical_hardware_tested': False}
    (out / 'example-inputs.json').write_text(json.dumps(audit, indent=2) + '\n')
    print(pack)


if __name__ == '__main__':
    main()
