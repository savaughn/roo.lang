#!/usr/bin/env python3
"""Recheck original BACKUP.DAT against captured save-warning VDP2 memory."""
import argparse
import hashlib
import json
import struct
from pathlib import Path

from bpe import dec


def prove(source, vram, alternate=None, screen='warning'):
    spec = json.loads((Path(__file__).resolve().parent.parent / 'save-warning-map.json').read_text())
    assert hashlib.sha256(source).hexdigest() == spec['asset']['sha256']
    block = spec['block']
    raw = dec(source[block['file_offset']:block['file_offset'] + 4 + block['stored']])[0]
    count = 0
    for label, layout in spec['layouts'].items():
        if layout.get('screen', 'warning') != screen:
            continue
        x, y = layout['map_origin']
        for dy, row in enumerate(layout['tiles']):
            record = next(r for r in spec['proof']['rows'] if r['label'] == label and r['map_row'] == y + dy)
            for dx, tile in enumerate(row):
                off = 0x28000 + ((y + dy) * 64 + x + dx) * 4
                cell = struct.unpack_from('>I', vram, off)[0]
                stored = struct.unpack_from('>I', source, record['source_map_offset'] + dx * 4)[0]
                assert cell & 0xffff == stored & 0xffff, (label, dx, dy, 'map')
                addr = (cell & 0xffff) * 32
                decoded = addr - block['vram_base']
                assert vram[addr:addr+64] == raw[decoded:decoded+64], (label, dx, dy, 'pixels')
                if tile is not None:
                    assert decoded == tile * 64
                if alternate is not None:
                    other = struct.unpack_from('>I', alternate, off)[0]
                    assert cell & 0xffff == other & 0xffff, (label, 'highlight tiles')
                count += 1
    return count


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', required=True, type=Path)
    p.add_argument('--vram', required=True, type=Path)
    p.add_argument('--alternate-vram', type=Path)
    p.add_argument('--screen', choices=('warning', 'capacity'), default='warning')
    a = p.parse_args()
    count = prove(a.source.read_bytes(), a.vram.read_bytes(), a.alternate_vram.read_bytes() if a.alternate_vram else None, a.screen)
    print('OK: %d character cells match source maps and decoded tile bytes' % count)
