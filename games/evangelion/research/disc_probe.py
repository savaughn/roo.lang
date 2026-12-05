#!/usr/bin/env python3
"""Read-only revision/inventory probe; emits metadata, never media payloads."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
from saturn_disc import Disc
from executable_sdk import fingerprint


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as fp:
        for b in iter(lambda: fp.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image', required=True, type=Path)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--extract-track1', type=Path)
    a = p.parse_args()
    with Disc(a.image) as d:
        target = fingerprint(d)
        expected = json.loads((ROOT / 'games/evangelion/target.json').read_text())
        if target != expected:
            raise ValueError('Revision fingerprint differs from target.json')
        inventory = []
        for name, fad, size in d.files():
            row = dict(name=name, fad=fad, size=size)
            if fad - 150 + (size + 2047) // 2048 <= d.sector_count:
                b = d.file_bytes(fad, size)
                row['sha256'] = hashlib.sha256(b).hexdigest()
                if a.extract_track1:
                    dest = a.extract_track1 / name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    if dest.exists() and dest.read_bytes() != b:
                        raise ValueError(f'Refusing to replace changed extraction {dest}')
                    if not dest.exists():
                        dest.write_bytes(b)
            else:
                row['storage'] = 'outside track1; requires interleave-aware stream probe'
            inventory.append(row)
        first = d.file_bytes(*[target['first_read'][k] for k in ('fad', 'size')])
        result = dict(target=target, ip_date=d.ip[0x30:0x38].decode('ascii'),
                      entry12=first[:12].hex(), file_count=len(inventory), files=inventory)
    tracks = []
    for name in re.findall(r'FILE\s+"([^"]+)"\s+BINARY', a.image.read_text(), re.I):
        path = a.image.parent / name
        tracks.append(dict(name=name, bytes=path.stat().st_size, sha256=digest(path)))
    result['raw_tracks'] = tracks
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: result[k] for k in ('target', 'ip_date', 'entry12', 'file_count')}))


if __name__ == '__main__':
    main()
