#!/usr/bin/env python3
"""Cook a test image of a Grandia pack for the stock Mednafen backend (emulator only).

The stock backend ignores .lang packs. This writes the pack's effect into a new
CUE/BIN: the Japanese track 1 with every FMAP sector applied, the XTND sectors
appended (zero unless replaced), and the Japanese audio track copied after it.
Sectors get a valid Mode 1 sync/header; EDC/ECC are left zero (Mednafen reads
the user data). When the pack's BLOB carries the English first-read program
(disc 1), the stock backend has no BLOB to copy it from, so this test image also
appends that program and points the root record of `0` at it. That one change
exists only here: on SAROO the pack keeps the Japanese `0` and the BLOB copies
the program at boot. Never distribute a cooked image.
"""
import argparse
import shutil
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from saturn_disc import Disc  # noqa: E402
from verify_pack import Patched  # noqa: E402
from build_pack import records, put_both32, sectors, walk  # noqa: E402


def bcd(v):
    return ((v // 10) << 4) | (v % 10)


def raw_mode1(fad, data):
    return (b'\x00' + b'\xff' * 10 + b'\x00' + bytes([bcd(fad // 4500), bcd(fad // 75 % 60), bcd(fad % 75), 1])
            + data + bytes(288))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--image', type=Path, required=True)
    ap.add_argument('--pack', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True, help='new directory')
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit(f'{args.out} exists')
    jp = Disc(args.image)
    p = Patched(jp, args.pack.read_bytes())
    t1 = jp.tracks[0]
    end = t1.fad_end
    extra = getattr(p.base, 'extra', 0)
    replaced = dict(p.map)
    # Disc 1 test-only: append the English first-read program and repoint `0`.
    first = next(iter(jp.files()))[0]
    boot = None
    exe_size = 486736
    if len(p.blob) > exe_size:
        # exe.S places the program in .rodata; find it by the known entry words.
        at = p.blob.find(bytes.fromhex('d0046f03d002402b'))
        if at < 0:
            raise SystemExit('English first-read program not found in BLOB')
        boot = p.blob[at:at + exe_size]
        boot_lba = end - 150 + extra
        for i in range(sectors(exe_size)):
            replaced[end + extra + i] = boot[i * 2048:(i + 1) * 2048].ljust(2048, b'\0')
        pvd, dirs, _ = walk(p)
        root = dirs[0]
        data = bytearray(root['data'])
        for off, rec in records(data):
            if rec[33:33 + rec[32]].split(b';')[0] == first.encode():
                put_both32(data, off + 2, boot_lba)
                put_both32(data, off + 10, exe_size)
        for i in range(sectors(root['size'])):
            replaced[root['lba'] + 150 + i] = bytes(data[i * 2048:(i + 1) * 2048])
        pv = bytearray(p.read(166))
        put_both32(pv, 80, struct.unpack_from('<I', pv, 80)[0] + sectors(exe_size))
        replaced[166] = bytes(pv)
        extra += sectors(exe_size)
    args.out.mkdir(parents=True)
    out1 = args.out / 'track1.bin'
    shutil.copyfile(t1.file, out1)
    with open(out1, 'r+b') as f:
        for fad, data in sorted(replaced.items()):
            if fad >= end + extra:
                raise SystemExit(f'FAD {fad} past the appended sectors')
            f.seek((fad - 150) * 2352)
            f.write(raw_mode1(fad, data))
        f.seek((end - 150) * 2352)
        for fad in range(end, end + extra):
            if fad not in replaced:
                f.write(raw_mode1(fad, bytes(2048)))
            else:
                f.seek(2352, 1)
    cue = 'FILE "track1.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
    for i, t in enumerate(jp.tracks[1:], 2):
        name = f'track{i}.bin'
        shutil.copyfile(t.file, args.out / name)
        cue += f'FILE "{name}" BINARY\n  TRACK {i:02d} AUDIO\n    INDEX 00 00:00:00\n    INDEX 01 00:02:00\n'
    (args.out / 'cooked.cue').write_text(cue)
    print(f'{args.out}/cooked.cue: {len(replaced)} sectors written, {extra} appended'
          f'{", English 0 appended (test-only)" if boot else ""}')


if __name__ == '__main__':
    main()
