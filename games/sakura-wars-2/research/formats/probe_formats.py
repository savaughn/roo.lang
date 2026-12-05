#!/usr/bin/env python3
"""Bounded, read-only signature/catalog probe for Sakura Taisen 2 Saturn discs.

Reads the ISO files through tools/saturn_disc.py. Emits metadata only, never file payload.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'tools'))
from saturn_disc import Disc

DEFAULT_NAMES = (
    'SAKURA.BIN', 'SAKURA1/ADV1_1.SE', 'SAKURA1/SK2MV_00.CAK',
    'SAKURA2/EV00001.SE', 'SAKURA2/EV01001.SE', 'SAKURA2/SYS00.MES',
    'SAKURA2/STNSYS00.MES', 'SAKURA2/VCETBL.BIN', 'SAKURA2/SENDPRG.BIN',
    'SAKURA2/0000DAIF.BIN',
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('cue', type=Path)
    parser.add_argument('--name', action='append', help='ISO path; repeatable')
    args = parser.parse_args()
    names = args.name or DEFAULT_NAMES
    with Disc(args.cue) as disc:
        index = {name.upper(): (fad, size) for name, fad, size in disc.files()}
        ident, pvd_crc = disc.identity()
        print(json.dumps({'cue': args.cue.name, 'identity': ident.decode('ascii', 'replace').strip(),
                          'pvd_crc32': f'{pvd_crc:08x}', 'sector_size': disc.sector_size,
                          'sector_count': disc.sector_count}, ensure_ascii=False))
        for name in names:
            entry = index.get(name.upper())
            if entry is None:
                print(json.dumps({'name': name, 'present': False}))
                continue
            fad, size = entry
            if size > 32 * 1024 * 1024:
                print(json.dumps({'name': name, 'present': True, 'fad': fad, 'size': size,
                                  'probe': 'skipped: exceeds 32 MiB bound'}))
                continue
            data = disc.file_bytes(fad, size)
            print(json.dumps({'name': name, 'present': True, 'fad': fad, 'size': size,
                              'sha256': hashlib.sha256(data).hexdigest(),
                              'prefix_hex': data[:64].hex(), 'nonzero_prefix': next((i for i, b in enumerate(data) if b), None),
                              'zero_fraction': round(data.count(0) / len(data), 4) if data else 1.0,
                              'ascii_tags': [tag.decode('ascii') for tag in (b'FILM', b'FDSC', b'cvid', b'STAB', b'STRE') if tag in data[:512]]}))

if __name__ == '__main__':
    main()
