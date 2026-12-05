#!/usr/bin/env python3
"""Compare local emulator dumps with original archive members; emit metadata only.

lowram.bin must cover physical 0x00200000..0x0023ffff. highram.bin must
start at 0x0607e000. This does not establish hook safety or physical-disc support.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'tools'))
from saturn_disc import Disc

EXPECTED = '038136d962e55b85751e64e8e61e348eaafc0b0443a15d6a6f29e74e877f1c37'


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--cue', required=True, type=Path)
    ap.add_argument('--dumps', required=True, type=Path)
    ap.add_argument('--out', required=True, type=Path)
    a = ap.parse_args()
    low = (a.dumps / 'lowram.bin').read_bytes()
    high = (a.dumps / 'highram.bin').read_bytes()
    if len(low) != 0x40000 or len(high) < 0xf0:
        raise ValueError('Dump dimensions do not match this probe')
    with Disc(a.cue) as d:
        files = {n: (f, s) for n, f, s in d.files()}
        if hashlib.sha256(d.file_bytes(*files['1ST.BIN'])).hexdigest() != EXPECTED:
            raise ValueError('Unsupported executable')
        def member(name, index):
            fad, size = files[name]
            head = d.file_bytes(fad, min(size, 4096))
            if index >= int.from_bytes(head[8:10], 'big'):
                raise ValueError('Member index out of range')
            start, sectors = struct.unpack_from('>HH', head, 16 + index * 4)
            if start * 2048 + sectors * 2048 > size:
                raise ValueError('Member outside archive')
            return d.file_bytes(fad + start, sectors * 2048)
        font = member('SYSTEM.DAT', 5)
        font_match = font == low[0x14000:0x14000 + len(font)]
        matches = []
        fad, size = files['SCENARIO.DAT']
        head = d.file_bytes(fad, 2048)
        for i in range(int.from_bytes(head[8:10], 'big')):
            b = member('SCENARIO.DAT', i)
            if b == low[0x4000:0x4000 + len(b)]:
                matches.append(dict(index=i, bytes=len(b), sha256=hashlib.sha256(b).hexdigest()))
    result = dict(evidence='emulator final RAM comparison, not hook or hardware validation',
                  dumps=str(a.dumps), executable_sha256=EXPECTED,
                  font=dict(source_bytes=len(font), source_bytes_per_glyph=24,
                            glyph_count=len(font) // 24, exact_raw_member_match=font_match,
                            sha256=hashlib.sha256(font).hexdigest()),
                  scenario_exact_raw_member_matches=matches,
                  vm_cursor=f'0x{struct.unpack_from(">I", high, 0xec)[0]:08x}')
    a.out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
