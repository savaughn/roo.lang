#!/usr/bin/env python3
"""Build a physical-disc pack for Sega Rally Championship (Japan) GS-9047 V1.000.

No sector is replaced. The stub in BLOB (disc_entry.S) rewrites six source
pointers in 0RALLY.DAT's RAM image so they point to English compressed blocks
held in BLOB: five decompression-record pointers into SCRL_SLT.DAT and one
pointer into BACKUP.DAT.
"""
import argparse, struct, subprocess, sys, zlib
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
from saturn_disc import Disc
from eng_fmap import serialize_pack
from toolchain import tool

BASE = 0x02800000
# The game adds r13 to every source pointer before decoding (add r13,r4 at
# 0x6022f8e); r13 is 0xfde40200 when the SCRL_SLT data sits in LWRAM at 0x244000
# (so 0x02408608 becomes 0x00248808). The stored pointer is therefore the BLOB
# address minus that delta. --delta 0 stores BLOB addresses directly.
DELTA = 0xfde40200
# The BACKUP.DAT pointer uses its own delta (--backup-delta).
BACKUP_DELTA = 0xfd97e000
BACKUP_BLOCK_LEN = 47161
LOAD = 0x06004000
# (patch address, original pointer, block offset, block source)
# The source picks both the file the block is copied from and the delta used.
PATCHES = [
    (0x0602203c, 0x02408608, 0x4808, 'scrl'),
    (0x06022048, 0x02409df4, 0x5ff4, 'scrl'),
    (0x06021fb4, 0x0240ea6c, 0xac6c, 'scrl'),
    (0x06022300, 0x0240ea6c, 0xac6c, 'scrl'),
    (0x060226ec, 0x0240ea6c, 0xac6c, 'scrl'),
    (0x060303d0, 0x02882000, 0x800, 'backup'),
]


def block_at(data, off, src):
    """Return the stored block at off: 4-byte big-endian length plus stream."""
    if off < 0 or off + 4 > len(data):
        raise ValueError(f'{src} block at {off:#x} has no complete length field')
    n = struct.unpack_from('>I', data, off)[0]
    if off + 4 + n > len(data):
        raise ValueError(f'{src} block at {off:#x} runs past end of file')
    return n, data[off:off + 4 + n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--image', default=str(ROOT / 'build/sega-rally/disc/Sega Rally Championship (Japan).cue'))
    ap.add_argument('--english', default=str(ROOT / 'build/sega-rally/menu-v4/SCRL_SLT.DAT'))
    ap.add_argument('--backup', default=str(ROOT / 'build/sega-rally/menu-v6/BACKUP.DAT'))
    ap.add_argument('--original-backup', default=str(ROOT / 'build/sega-rally/files/BACKUP.DAT'))
    ap.add_argument('--out', default=str(ROOT / 'build/sega-rally/menu-disc-v2'))
    ap.add_argument('--delta', type=lambda x: int(x, 0), default=DELTA)
    ap.add_argument('--backup-delta', type=lambda x: int(x, 0), default=BACKUP_DELTA)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    sources = {'scrl': Path(a.english).read_bytes(), 'backup': Path(a.backup).read_bytes()}
    deltas = {'scrl': a.delta, 'backup': a.backup_delta}
    original_backup = Path(a.original_backup).read_bytes()

    # The BACKUP.DAT block must be the same length in the original and the
    # translation, otherwise the stored length would no longer match the patch.
    for label, data in (('original', original_backup), ('english', sources['backup'])):
        n, _ = block_at(data, 0x800, f'{label} BACKUP.DAT')
        if n != BACKUP_BLOCK_LEN:
            raise ValueError(f'{label} BACKUP.DAT length at 0x800 is {n}, expected {BACKUP_BLOCK_LEN}')

    with Disc(a.image) as d:
        name, ffad, fsize = d.first()
        first = d.file_bytes(ffad, fsize)
        entry_addr = struct.unpack_from('>I', d.ip, 0xf0)[0]
        ident = d.identity()
    if (name, ffad, fsize, entry_addr) != ('0RALLY.DAT', 178, 240208, LOAD):
        raise ValueError('unexpected first-read file or entry')
    if first[:12].hex() != 'e0f0400ed0316f03d8316082':
        raise ValueError('unexpected original entry bytes')
    for addr, orig, _, _ in PATCHES:
        got = struct.unpack_from('>I', first, addr - LOAD)[0]
        if got != orig:
            raise ValueError(f'{addr:#x}: {got:#x} != {orig:#x}')

    gcc, objcopy, nm = tool('gcc'), tool('objcopy'), tool('nm')
    elf, binf = out / 'disc_entry.elf', out / 'disc_entry.bin'
    ld = out / 'ldscript'
    # Discard everything but .text so no .stack section can inflate the BLOB.
    ld.write_text('OUTPUT_FORMAT("elf32-sh")\nENTRY(_start)\nSECTIONS {\n . = 0x02800000;\n'
                  ' .text : { *(.text*) }\n /DISCARD/ : { *(*) }\n}\n')
    subprocess.run([str(gcc), '-m2', '-nostartfiles', '-nostdlib', '-T', str(ld),
                    str(HERE.parent / 'disc_entry.S'), '-o', str(elf)], check=True)
    subprocess.run([str(objcopy), '-O', 'binary', '-j', '.text', str(elf), str(binf)], check=True)
    syms = {r[2]: int(r[0], 16) - BASE for l in subprocess.check_output([str(nm), '-n', str(elf)], text=True).splitlines()
            if len(r := l.split()) == 3}
    blob = bytearray(binf.read_bytes())
    if syms['patch_table'] != len(blob) or len(blob) % 4:
        raise ValueError('patch_table is not at the end of the stub')

    # English blocks, 4-byte aligned, each with its 4-byte stored length.
    # Keyed by (source, offset) because the same offset can exist in two files.
    needed = {}
    for _, _, off, src in PATCHES:
        needed.setdefault((src, off), None)
    # layout: stub | table | blocks; SCRL blocks first, as before
    table_len = (len(PATCHES) + 1) * 12
    cursor = len(blob) + table_len
    place = {}
    blocks = bytearray()
    for key in sorted(needed, key=lambda k: (k[0] != 'scrl', k[1])):
        src, off = key
        n, data = block_at(sources[src], off, src)
        if src == 'backup' and n != BACKUP_BLOCK_LEN:
            raise ValueError(f'backup block length {n}, expected {BACKUP_BLOCK_LEN}')
        place[key] = BASE + cursor + len(blocks)
        if place[key] % 4:
            raise ValueError(f'{src} block at {off:#x} is not 4-byte aligned')
        blocks += data + b'\0' * (-len(data) % 4)
    table = bytearray()
    for addr, orig, off, src in PATCHES:
        table += struct.pack('>III', addr, orig, (place[(src, off)] - deltas[src]) & 0xffffffff)
    table += struct.pack('>III', 0, 0, 0)
    assert len(table) == table_len
    struct.pack_into('>I', blob, syms['entry_address'], entry_addr)
    blob[syms['original_bytes']:syms['original_bytes'] + 12] = first[:12]
    blob += table + blocks
    if not 0 < len(blob) <= 0x800000:
        raise ValueError('BLOB too large')

    mtch = ident[0] + struct.pack('<IIII', ident[1], zlib.crc32(first), ffad, fsize)
    entr = struct.pack('<IHHI', ffad, 0, 0, entry_addr) + first[:12]
    pack = serialize_pack({b'MTCH': mtch, b'ENTR': entr,
                           b'BLOB': struct.pack('<II', BASE, len(blob)) + bytes(blob),
                           b'DISC': struct.pack('<I', 0xffffffff)}, version=1)
    p = out / 'Sega Rally Championship (Japan).lang'
    p.write_bytes(pack)
    print(f'{p}: {len(pack)} bytes, BLOB {len(blob)} (stub {syms["patch_table"]}, table {table_len}, blocks {len(blocks)})')
    for addr, orig, off, src in PATCHES:
        print(f'  {addr:#010x}: {orig:#010x} -> {(place[(src, off)] - deltas[src]) & 0xffffffff:#010x} '
              f'(reads {place[(src, off)]:#010x}, {src}, delta {deltas[src]:#010x})')


main()
