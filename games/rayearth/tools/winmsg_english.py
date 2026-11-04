#!/usr/bin/env python3
"""Rebuild Rayearth JP WINMSG.BIN with English menu text, at the same file size.

Records below --english come from a US-text image; later records and their
glyphs stay Japanese. Writes the file and an IPS for `trans import-ips`.

Message file layout (big-endian): u32 12, u32 glyph offset, u32 file size, then
a pointer table of offsets relative to byte 12. Glyphs are 128 bytes each
(16x16, 4bpp). Code 0x21+i selects glyph i; `1c xx` selects glyph 223+xx.
Bytes below 0x21 are control codes.
"""
import argparse
import collections
from pathlib import Path
import re
import runpy
import struct
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
Disc = runpy.run_path(str(ROOT / 'tools/trans'))['Disc']

NAME = 'WINMSG.BIN'
MAX_LINE = 17  # tiles that fit the in-game help box
FG, EDGE = 1, 0xc  # the most common JP glyph body nibble and a dark edge
ONE_BYTE_GLYPHS = 0xff - 0x21 + 1
FONT = bytes(int(x, 16) for x in re.findall(r'0x([0-9a-f]{2})', (ROOT / 'runtime/font_latin.h').read_text()))
font_index = {}
for i in range((FONT[0] << 8) | FONT[1]):
    p = FONT[2 + i * 5:7 + i * 5]
    font_index[(p[0] << 8) | p[1]] = FONT[(p[2] << 16) + (p[3] << 8) + p[4]:]


def advance(ch):
    g = font_index.get(ord(ch))
    return g[0] if g else 6


def draw_tiles(text, width):
    px = [[0] * width for _ in range(16)]
    x = 0
    for ch in text:
        g = font_index.get(ord(ch))
        if g:
            w, h, ox, oy = g[1] >> 4, g[1] & 15, g[2] >> 4, g[2] & 15
            for row in range(h):
                bits = ((g[3 + row * 2] << 8) | g[4 + row * 2]) if w > 8 else g[3 + row]
                for col in range(w):
                    if bits & (1 << ((16 if w > 8 else 8) - 1 - col)):
                        gx, gy = x + ox + col, oy + row
                        if gx < width and gy < 16:
                            px[gy][gx] = FG
        x += advance(ch)
    for y in range(15, -1, -1):
        for xx in range(width - 1, -1, -1):
            if px[y][xx] == FG:
                for dx, dy in ((1, 0), (0, 1), (1, 1)):
                    if xx + dx < width and y + dy < 16 and not px[y + dy][xx + dx]:
                        px[y + dy][xx + dx] = EDGE
    return tuple(
        bytes((px[y][x] << 4) | px[y][x + 1]
              for y in range(16) for x in range(left, left + 16, 2))
        for left in range(0, width, 16)
    )


def draw_tile(text):
    return draw_tiles(text, 16)[0]


def draw_line(text):
    width = sum(map(advance, text))
    return draw_tiles(text, ((width + 15) // 16) * 16)


def read_file(cue):
    disc = Disc(str(cue))
    fad, size = {n.upper(): (f, s) for n, f, s in disc.files()}[NAME]
    return disc.file_bytes(fad, size)


def table(d):
    hdr = struct.unpack_from('>3I', d)
    first = struct.unpack_from('>I', d, 12)[0] + 12
    count = (first - 12) // 4
    offs = [o + 12 for o in struct.unpack_from(f'>{count}I', d, 12)]
    return hdr, first, count, [d[offs[i]:(offs[i + 1] if i + 1 < count else hdr[1])] for i in range(count)]


def parse_jp(r):
    res, i = [], 0
    while i < len(r):
        if r[i] == 0x1c:
            res.append(('g', ONE_BYTE_GLYPHS + r[i + 1]))
            i += 2
        elif r[i] >= 0x21:
            res.append(('g', r[i] - 0x21))
            i += 1
        else:
            res.append(('c', r[i:i + 1]))
            i += 1
    return res


def parse_us(r, jp_newlines):
    """US text runs are 0x18...'}'. US 0x21/0x22 are brackets, JP 0x21/0x25."""
    res, i, newlines = [], 0, r.count(b'\x0a')
    while i < len(r):
        if r[i] == 0x18:
            j = r.index(b'}', i)
            res.append(('t', r[i + 1:j].decode('latin1')))
            i = j + 1
            if i < len(r) and r[i] == 0x18:
                if newlines < jp_newlines:
                    res.append(('c', b'\x0a'))
                    newlines += 1
                else:
                    res.append(('c', b'\x10'))
            continue
        if r[i] == 0x21:
            res.append(('g', 0))
        elif r[i] == 0x22:
            res.append(('g', 0x25 - 0x21))
        else:
            res.append(('c', r[i:i + 1]))
        i += 1
    return res


def tile_line(line, allowed):
    best = [(0, [])] + [None] * len(line)
    for i in range(len(line)):
        cost, path = best[i]
        for option in [line[i]] + ([line[i:i + 2]] if line[i:i + 2] in allowed else []):
            j = i + len(option)
            if best[j] is None or best[j][0] > cost + 1:
                best[j] = (cost + 1, path + [option])
    return best[len(line)][1]


def assemble(parsed, lines, first, allowed):
    tiled = {line: tile_line(line, allowed) for line in lines}
    order, seen = [], set()
    for rec in parsed:
        for kind, value in rec:
            items = [('g', value)] if kind == 'g' else [('t', t) for t in tiled[value]] if kind == 't' else []
            for item in items:
                if item not in seen:
                    seen.add(item)
                    order.append(item)
    code = {item: bytes([0x21 + i]) if i < ONE_BYTE_GLYPHS else bytes([0x1c, i - ONE_BYTE_GLYPHS])
            for i, item in enumerate(order)}
    body, offs = bytearray(), []
    for rec in parsed:
        offs.append(first + len(body) - 12)
        for kind, value in rec:
            if kind == 'c':
                body += value
            elif kind == 'g':
                body += code[('g', value)]
            else:
                body += b''.join(code[('t', t)] for t in tiled[value])
    body += bytes(-(first + len(body)) % 4)
    return first + len(body) + 128 * len(order), order, body, offs, tiled


def make_ips(old, new):
    ips, i = bytearray(b'PATCH'), 0
    while i < len(old):
        if new[i] == old[i]:
            i += 1
            continue
        j = i
        while j < len(old) and j - i < 0xfff0 and (new[j] != old[j] or new[j:j + 8] != old[j:j + 8]):
            j += 1
        ips += i.to_bytes(3, 'big') + (j - i).to_bytes(2, 'big') + new[i:j]
        i = j
    return bytes(ips + b'EOF')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--jp', type=Path, required=True, help='JP GS-9018 V1.007 cue')
    ap.add_argument('--us', type=Path, required=True, help='cue of an image with US-format WINMSG.BIN')
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--english', type=int, default=55, help='records below this use English')
    args = ap.parse_args()

    src = read_file(args.jp)
    hdr, first, count, recs_jp = table(src)
    recs_us = table(read_file(args.us))[3]
    jp_glyphs = src[hdr[1]:]
    parsed = [parse_us(us, jp.count(b'\x0a')) if i < args.english else parse_jp(jp)
              for i, (jp, us) in enumerate(zip(recs_jp, recs_us))]
    lines = [value for rec in parsed for kind, value in rec if kind == 't']

    pairs = collections.Counter()
    for line in lines:
        for a, b in zip(line, line[1:]):
            if advance(a) + advance(b) <= 16:
                pairs[a + b] += 1
    allowed = set()
    for pair, _ in pairs.most_common():
        if assemble(parsed, lines, first, allowed | {pair})[0] <= len(src):
            allowed.add(pair)
    total, order, body, offs, tiled = assemble(parsed, lines, first, allowed)
    if total > len(src):
        raise SystemExit(f'{total} bytes do not fit in {len(src)}')

    gfx_off = first + len(body)
    glyphs = b''.join(draw_tile(v) if k == 't' else jp_glyphs[v * 128:(v + 1) * 128] for k, v in order)
    new = struct.pack('>3I', hdr[0], gfx_off, len(src)) + struct.pack(f'>{count}I', *offs)
    new += bytes(body) + glyphs + bytes(len(src) - total)
    if len(new) != len(src):
        raise SystemExit('internal size error')

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / 'WINMSG.BIN').write_bytes(new)
    (args.out / 'WINMSG.ips').write_bytes(make_ips(src, new))
    print(f'{len(lines)} lines, {len(allowed)} two-letter tiles, {len(order)} glyphs, {total}/{len(src)} bytes')
    for line, tiles in tiled.items():
        if len(tiles) > MAX_LINE:
            print(f'too long ({len(tiles)} tiles): {line}')


if __name__ == '__main__':
    main()
