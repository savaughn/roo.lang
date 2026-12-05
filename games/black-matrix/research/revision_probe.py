#!/usr/bin/env python3
"""Revision-bound read-only inventory. Output metadata only, no game payloads."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import zlib

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
from saturn_disc import Disc

EXPECTED_ID = b'T-20113G  V1.000'
EXPECTED_EXE = '038136d962e55b85751e64e8e61e348eaafc0b0443a15d6a6f29e74e877f1c37'


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--cue', required=True, type=Path)
    ap.add_argument('--out', required=True, type=Path)
    a = ap.parse_args()
    with Disc(a.cue) as d:
        identity, ip_crc = d.identity()
        if identity != EXPECTED_ID:
            raise ValueError('Unsupported product/version')
        files = list(d.files())
        exe_row = next(r for r in files if r[0] == '1ST.BIN')
        exe = d.file_bytes(*exe_row[1:])
        if hashlib.sha256(exe).hexdigest() != EXPECTED_EXE:
            raise ValueError('Unsupported executable revision')
        rows = []
        for name, fad, size in files:
            if fad - 150 + (size + 2047) // 2048 > d.sector_count:
                rows.append(dict(name=name, fad=fad, size=size, sha256=None,
                                 status='extent outside first data track; not read by this probe'))
                continue
            h = hashlib.sha256()
            for chunk in d.chunks(fad, size):
                h.update(chunk)
            rows.append(dict(name=name, fad=fad, size=size, sha256=h.hexdigest()))
        result = dict(
            evidence='offline read-only metadata; no runtime validation',
            product_version=identity.decode('ascii'),
            ip_date=d.ip[0x30:0x38].decode('ascii'),
            ip_crc32=f'{ip_crc:08x}',
            executable=dict(name=exe_row[0], fad=exe_row[1], size=exe_row[2],
                            sha256=EXPECTED_EXE, crc32=f'{zlib.crc32(exe):08x}',
                            load_address=f'0x{int.from_bytes(d.ip[0xf0:0xf4], "big"):08x}',
                            entry_original_12=exe[:12].hex()),
            files=rows,
        )
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(dict(out=str(a.out), files=len(rows), executable_sha256=EXPECTED_EXE)))


if __name__ == '__main__':
    main()
