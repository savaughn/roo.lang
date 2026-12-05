#!/usr/bin/env python3
"""Check a Grandia .lang against the fan English disc it carries.

Applies the pack to the Japanese image the way the firmware serves it (XTND
appended sectors, then FMAP runs), walks the resulting ISO tree from the PVD,
and compares every file with the same path on the English image. The first-read
program stays Japanese: on disc 1 the fan `0` is a splash program embedding the
Japanese one at 0x73D50, which must match. Prints a summary and exits non-zero
on any difference. This is a data check only: it says nothing about timing or
what the console draws.
"""
import argparse
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from eng_fmap import ExtendedDisc, parse_pack, xtnd_count  # noqa: E402
from saturn_disc import Disc  # noqa: E402
from build_pack import walk  # noqa: E402


class Patched:
    def __init__(self, disc, pack):
        version, sections = parse_pack(pack)
        extra = xtnd_count(sections, version)
        self.base = ExtendedDisc(disc, extra) if extra else disc
        self.map = {}
        fmap = sections[b'FMAP']
        count = struct.unpack_from('<I', fmap)[0]
        for i in range(count):
            fad, n, off, _, _ = struct.unpack_from('<IIIII', fmap, 4 + i * 20)
            for k in range(n):
                self.map[fad + k] = fmap[off + k * 2048:off + (k + 1) * 2048]
        self.blob = sections[b'BLOB'][8:]

    def read(self, fad):
        return self.map.get(fad) or self.base.read(fad)

    def file_bytes(self, fad, size):
        out = bytearray()
        while len(out) < size:
            out += self.read(fad)
            fad += 1
        return bytes(out[:size])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('pack', type=Path)
    ap.add_argument('--image', type=Path, required=True)
    ap.add_argument('--english', type=Path, required=True)
    args = ap.parse_args()
    jp, en = Disc(args.image), Disc(args.english)
    p = Patched(jp, args.pack.read_bytes())
    _, _, got = walk(p)
    _, _, want = walk(en)
    first = next(iter(jp.files()))[0]
    bad, same, boot = [], 0, None
    for path, (lba, size, is_dir) in want.items():
        if is_dir:
            continue
        if path not in got:
            bad.append(f'{path}: missing')
            continue
        glba, gsize, _ = got[path]
        if lba + 150 >= en.tracks[0].fad_end:
            continue                      # CD-DA pointer, checked by the builder
        wdata = en.file_bytes(lba + 150, size)
        gdata = p.file_bytes(glba + 150, gsize)
        if path == first and gdata != wdata:
            # disc 1: the fan splash program embeds the Japanese `0`; the pack keeps it
            boot = 'Japanese (fan splash dropped)' if wdata[0x73D50:0x73D50 + len(gdata)] == gdata else 'MISMATCH'
            if boot == 'MISMATCH':
                bad.append(f'{path}: not the Japanese program embedded in the fan splash')
            continue
        if gdata != wdata:
            bad.append(f'{path}: differs ({gsize} vs {size} bytes)')
        else:
            same += 1
    extra = sorted(set(got) - set(want))
    if extra:
        bad.append(f'paths only in the patched image: {extra[:5]}')
    print(f'{same} files identical to the English disc; first-read program: {boot or "unchanged"}; '
          f'{len(bad)} problems')
    for b in bad[:20]:
        print('  ', b)
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
