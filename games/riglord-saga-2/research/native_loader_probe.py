#!/usr/bin/env python3
"""Read-only first-read filename/literal evidence; does not establish hooks."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'tools'))
from saturn_disc import Disc


def probe(path):
    with Disc(path) as disc:
        name, fad, size = disc.first()
        data = disc.file_bytes(fad, size)
        base = struct.unpack_from('>I', disc.ip, 0xf0)[0]
        constants = []
        for match in re.finditer(rb'[A-Za-z0-9_./]{3,}\.(?:BIN|DAT|MAP)', data):
            address = base + match.start()
            pointer = struct.pack('>I', address)
            literals = []
            for offset in range(0, len(data) - 3, 4):
                if data[offset:offset + 4] != pointer:
                    continue
                refs = []
                for code_off in range(0, offset, 2):
                    word = struct.unpack_from('>H', data, code_off)[0]
                    if word >> 12 == 0xd:
                        target = ((base + code_off + 4) & ~3) + (word & 255) * 4
                        if target == base + offset:
                            refs.append(hex(base + code_off))
                literals.append({'address': hex(base + offset), 'pc_relative_load_candidates': refs})
            constants.append({'text': match.group().decode('ascii'), 'address': hex(address),
                              'pointer_literals': literals})
        return {'cue': str(Path(path).resolve()), 'identity': disc.identity()[0].decode('ascii'),
                'first_read': name, 'load_address': hex(base), 'sha256': hashlib.sha256(data).hexdigest(),
                'filename_constants': constants,
                'limit': 'PC-relative matches are static candidates, not verified reachable code or safe hooks.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cue')
    args = parser.parse_args()
    print(json.dumps(probe(args.cue), indent=2))
