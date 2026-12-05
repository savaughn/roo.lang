#!/usr/bin/env python3
"""Wachenroeder save data (WACHEN_DATA, 0x2560 bytes) for emulator tests.

Layout learned on 2026-11-08 from a fresh save and the user's Lv01 save:
  0x00 u32  checksum = byte sum of 0x04..end
  0x04 u16  changing it starts a new game on load (do not edit)
  0x0a u16  field map, 1-31 (the MMnn map files); 32 shows the CD player,
            33+ load a garbage background
  0x10 u32  save timestamp
Everything else is zero at the start of chapter 1.

ssrun keeps Saturn save memory in OUT/.mednafen/sav/<game>.bkr: 64-byte
blocks of a 4-byte tag and 60 data bytes. In a .bkr where WACHEN_DATA is the
first save (directory block 2), its data stream starts at DATA0.

usage:
  wachsave.py extract-saroo SS_SAVE.BIN OUT.bin   # from a SAROO card copy
  wachsave.py put BKR_IN DATA.bin BKR_OUT [--map N]
"""
import argparse
import struct
import sys

SIZE = 0x2560
DATA0 = 0x1e + 2 * 165 + 2


def bkr_offset(p):
    return 2 * 0x40 + (p // 60) * 0x40 + 4 + (p % 60)


def bkr_read(bkr):
    if bkr[0x84:0x84 + 11] != b'WACHEN_DATA':
        raise SystemExit('WACHEN_DATA is not the first save in this .bkr')
    return bytes(bkr[bkr_offset(DATA0 + i)] for i in range(SIZE))


def bkr_write(bkr, data):
    out = bytearray(bkr)
    if out[0x84:0x84 + 11] != b'WACHEN_DATA' or len(data) != SIZE:
        raise SystemExit('need a .bkr whose first save is WACHEN_DATA')
    for i, x in enumerate(data):
        out[bkr_offset(DATA0 + i)] = x
    return bytes(out)


def fix_checksum(data):
    d = bytearray(data)
    d[0:4] = (sum(d[4:]) & 0xffffffff).to_bytes(4, 'big')
    return bytes(d)


def set_map(data, n):
    if not 1 <= n <= 31:
        raise SystemExit('field map must be 1-31')
    d = bytearray(data)
    struct.pack_into('>H', d, 0x0a, n)
    return fix_checksum(d)


def saroo_extract(card, product=b'GS-9183'):
    """WACHEN_DATA from a SAROO SS_SAVE.BIN (slots of 0x10000, 128-byte blocks).

    Checked on one card (Wachenroeder slot at 0x4a0000, header block 1).
    """
    if not card.startswith(b'Saroo Save File'):
        raise SystemExit('not a SAROO SS_SAVE.BIN')
    for slot in range(1, len(card) // 0x10000):
        if card[0x10 * slot:0x10 * slot + len(product)] != product:
            continue
        base = slot * 0x10000
        for blk in range(1, 0x200):
            h = base + blk * 0x80
            if card[h:h + 11] == b'WACHEN_DATA':
                size = struct.unpack_from('>I', card, h + 0x0c)[0]
                bitmap = card[h + 0x40:h + 0x80]
                blocks = [i for i in range(512) if bitmap[i // 8] >> (7 - i % 8) & 1]
                first = blk + 1  # bitmap bit i = block (header block + 1 + i)
                data = b''.join(card[base + (first + b) * 0x80:base + (first + b) * 0x80 + 0x80] for b in blocks)
                return data[:size]
    raise SystemExit('no WACHEN_DATA found')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    e = sub.add_parser('extract-saroo')
    e.add_argument('card')
    e.add_argument('out')
    w = sub.add_parser('put')
    w.add_argument('bkr_in')
    w.add_argument('data')
    w.add_argument('bkr_out')
    w.add_argument('--map', type=int)
    a = p.parse_args(argv)
    if a.cmd == 'extract-saroo':
        data = saroo_extract(open(a.card, 'rb').read())
        open(a.out, 'wb').write(data)
        print(len(data), 'bytes, checksum ok' if fix_checksum(data) == data else 'bytes, checksum differs')
    else:
        data = open(a.data, 'rb').read()
        if a.map:
            data = set_map(data, a.map)
        open(a.bkr_out, 'wb').write(bkr_write(open(a.bkr_in, 'rb').read(), data))


if __name__ == '__main__':
    sys.exit(main())
