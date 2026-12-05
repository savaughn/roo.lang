#!/usr/bin/env python3
"""Decode and encode Rayearth illustrated-diary pages (DIARY/ENIKKI*.BIN).

An ENIKKI file is a big-endian count, that many entry sizes, then the entries.
Each entry is a compressed 320x224 8bpp picture: a 16-byte header, 256 RGB555
palette words, then 71,680 pixel bytes. PRESEA*.BIN hold the same picture
uncompressed.

Compression: 16-bit flag words, most significant bit first. A set bit is one
literal 16-bit word. A clear bit is a 16-bit match: the high 10 bits are a
negative distance in words (0x400 - value), the low 6 bits are length - 1 in
words. A match word of zero ends the stream (the game's routine at 0x060a1cee
in V1.007 returns there), and entries are padded to a 4-byte boundary.
"""
import argparse
import struct
from pathlib import Path

WIDTH, HEIGHT = 320, 224
HEADER = bytes.fromhex('00010100014000e00000021000011800')
RAW_SIZE = 16 + 512 + WIDTH * HEIGHT


def decompress(src, limit=RAW_SIZE):
    out = bytearray()
    i = 0
    while i + 2 <= len(src) and len(out) < limit:
        flag = struct.unpack_from('>H', src, i)[0]
        i += 2
        for k in range(16):
            if i + 2 > len(src) or len(out) >= limit:
                break
            word = struct.unpack_from('>H', src, i)[0]
            i += 2
            if flag & (0x8000 >> k):
                out += struct.pack('>H', word)
            elif word == 0:
                return bytes(out[:limit])
            else:
                dist = (0x400 - (word >> 6)) * 2
                if not 0 < dist <= len(out):
                    raise ValueError(f'bad match {word:04x} at {i - 2:#x}')
                for _ in range(((word & 63) + 1) * 2):
                    out.append(out[-dist])
    return bytes(out[:limit])


def compress(raw):
    """Greedy word LZ with a hash chain; output is padded to 4 bytes."""
    assert len(raw) % 2 == 0
    words = struct.unpack(f'>{len(raw) // 2}H', raw)
    n = len(words)
    out = bytearray()
    chains = {}
    pos = 0
    tokens = []
    def insert(p):
        if p + 1 < n:
            chains.setdefault((words[p], words[p + 1]), []).append(p)
    while pos < n:
        best_len, best_dist = 0, 0
        if pos + 1 < n:
            cand = chains.get((words[pos], words[pos + 1]), ())
            for c in reversed(cand):
                if pos - c > 0x3ff:
                    break
                length = 0
                while length < 64 and pos + length < n and words[c + length] == words[pos + length]:
                    length += 1
                if length > best_len:
                    best_len, best_dist = length, pos - c
                    if length == 64:
                        break
        # distance 0x400 would encode as 0, which the game reads as 0x400 too,
        # but keep to the range seen on the disc.
        if best_len >= 2 or (best_len == 1 and False):
            tokens.append((0, ((0x400 - best_dist) << 6) | (best_len - 1)))
            for p in range(pos, pos + best_len):
                insert(p)
            pos += best_len
        else:
            if pos >= 1 and words[pos] == words[pos - 1]:
                # single repeated word: literal is the same size as a match
                pass
            tokens.append((1, words[pos]))
            insert(pos)
            pos += 1
    tokens.append((0, 0))             # the terminator the game stops on
    for i in range(0, len(tokens), 16):
        group = tokens[i:i + 16]
        flag = 0
        for k, (lit, _) in enumerate(group):
            flag |= lit << (15 - k)
        out += struct.pack('>H', flag)
        for _, word in group:
            out += struct.pack('>H', word)
    while len(out) % 4:
        out += b'\0'
    return bytes(out)


def entries(data):
    count = struct.unpack_from('>I', data)[0]
    sizes = struct.unpack_from(f'>{count}I', data, 4)
    pos = 4 + 4 * count
    result = []
    for size in sizes:
        result.append(data[pos:pos + size])
        pos += size
    if pos != len(data):
        raise ValueError('entry sizes do not add up to the file size')
    return result


def pack_entries(items):
    return struct.pack(f'>I{len(items)}I', len(items), *map(len, items)) + b''.join(items)


def split_raw(raw):
    if raw[:16] != HEADER:
        raise ValueError('unexpected picture header')
    palette = struct.unpack('>256H', raw[16:528])
    return palette, raw[528:528 + WIDTH * HEIGHT]


def to_image(raw):
    from PIL import Image
    palette, pixels = split_raw(raw)
    image = Image.frombytes('P', (WIDTH, HEIGHT), pixels)
    flat = []
    for c in palette:
        flat += [(c & 31) * 255 // 31, (c >> 5 & 31) * 255 // 31, (c >> 10 & 31) * 255 // 31]
    image.putpalette(flat)
    return image


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('folder', help='folder with the extracted DIARY files')
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for path in sorted(Path(args.folder).glob('*.BIN')):
        data = path.read_bytes()
        if path.name.startswith('ENIKKI'):
            for index, entry in enumerate(entries(data)):
                to_image(decompress(entry)).save(out / f'{path.stem}_{index}.png')
        elif path.name.startswith('PRESEA'):
            to_image(data).save(out / f'{path.stem}.png')


if __name__ == '__main__':
    main()
