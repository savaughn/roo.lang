#!/usr/bin/env python3
"""Minimal QuickTime atom reader for Grandia FIELD/*.MOV (moov header followed by raw sample data)."""
import struct, sys
CONTAINERS = {b'moov', b'trak', b'mdia', b'minf', b'stbl', b'edts', b'dinf', b'udta'}

def atoms(b, off, end, depth=0, out=None):
    out = [] if out is None else out
    while off + 8 <= end:
        size, kind = struct.unpack_from('>I4s', b, off)
        if size < 8 or off + size > end: break
        out.append((depth, kind, off, size))
        if kind in CONTAINERS: atoms(b, off + 8, off + size, depth + 1, out)
        off += size
    return out

def tables(b):
    """Return dict of trak index -> {stsz, stco, stsc, stts, stss, stsd} raw lists."""
    res = []; cur = None
    for depth, kind, off, size in atoms(b, 0, len(b)):
        p = off + 8
        if kind == b'trak': cur = {}; res.append(cur)
        elif kind == b'hdlr': cur['handler'] = b[p+8:p+12]
        elif kind == b'stsd': cur['codec'] = b[p+12:p+16]
        elif kind in (b'stco', b'stss'):
            n = struct.unpack_from('>I', b, p+4)[0]; cur[kind.decode()] = list(struct.unpack_from('>%dI' % n, b, p+8))
        elif kind == b'stsz':
            fixed, n = struct.unpack_from('>II', b, p+4)
            cur['stsz'] = [fixed]*n if fixed else list(struct.unpack_from('>%dI' % n, b, p+12))
        elif kind in (b'stsc', b'stts'):
            n = struct.unpack_from('>I', b, p+4)[0]; w = 3 if kind == b'stsc' else 2
            v = struct.unpack_from('>%dI' % (n*w), b, p+8); cur[kind.decode()] = [v[i:i+w] for i in range(0, len(v), w)]
    return res

if __name__ == '__main__':
    b = open(sys.argv[1], 'rb').read()
    for depth, kind, off, size in atoms(b, 0, len(b)):
        print('  '*depth + kind.decode('latin1'), off, size)
    for i, t in enumerate(tables(b)):
        print(i, t.get('handler'), t.get('codec'), {k: (len(v), v[:4]) for k, v in t.items() if isinstance(v, list)})
