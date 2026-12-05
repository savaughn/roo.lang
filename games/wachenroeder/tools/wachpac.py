#!/usr/bin/env python3
"""Codec for Wachenroeder (Sega Saturn, GS-9183 V1.005) ``.PAC`` archives.

Archive layout
--------------
A ``.PAC`` file starts with a table of big-endian u32 section offsets.  The
first offset equals the table length in bytes, so ``count = first_offset / 4``.
Sections are contiguous and sorted; the last one runs to the end of the file.

Section layout
--------------
``N`` (big-endian 24 bit) followed by exactly ``N`` bytes of stream, so the
stored section length is ``N + 3``.  The stream is Philip Gage's byte-pair
encoding ("BPE") expand format, as a sequence of blocks until the stream ends.

Block layout
------------
1. Pair table loader.  ``left[i] = i`` (identity / literal) for all 256 byte
   values to begin with, then::

       count = next byte
       loop:
           if count > 127: index += count - 127; count = 0   # skip identities
           if index == 256: break
           repeat count + 1 times:       # (so exactly one entry after a skip)
               left[index] = next byte
               if left[index] != index: right[index] = next byte
               index += 1
           if index == 256: break
           count = next byte

   An entry with ``left[i] != i`` is a pair: symbol ``i`` expands to
   ``left[i]`` then ``right[i]``, each of which may itself be a pair.
2. Big-endian u16 count of compressed symbols that follow.
3. That many symbols, expanded with a stack (pop; literal -> output, pair ->
   push right then left).

This matches the game's own decoder at Saturn address 0x060343a0.

Encoder
-------
Gage's algorithm per input block: repeatedly replace the most frequent
adjacent byte pair with a byte value unused in the block, record the pair,
stop when the best pair is too rare or no byte value is free.  Blocks are at
most 65535 input bytes so the u16 symbol count always fits.  ``store=True``
emits identity-dictionary blocks only.

CLI::

    wachpac.py unpack IN.PAC OUTDIR      # writes OUTDIR/IN.PAC.N
    wachpac.py pack OUTDIR_or_files... -o OUT.PAC
    wachpac.py verify IN.PAC
"""
import argparse
import re
import struct
import sys
from collections import Counter
from pathlib import Path

MAX_STREAM = (1 << 24) - 1
MAX_BLOCK = 0xFFFF
MAX_DECODED = 1 << 28  # guard against cyclic pair tables
DEFAULT_BLOCK = 8192
DEFAULT_THRESHOLD = 3


class PacFormatError(ValueError):
    """Raised for malformed archives or compressed streams."""


# --------------------------------------------------------------------------
# Stream decoder
# --------------------------------------------------------------------------

def decode_stream_ex(section):
    """Decode one section (3-byte length + stream).

    Returns ``(decoded, consumed, n)``: bytes decoded, stream bytes consumed
    and the declared stream length N.
    """
    if len(section) < 3:
        raise PacFormatError('section shorter than its 3-byte length')
    n = int.from_bytes(section[:3], 'big')
    if 3 + n > len(section):
        raise PacFormatError('stream length %d exceeds section (%d bytes)' % (n, len(section) - 3))
    src = memoryview(section)[3:3 + n]
    p = 0
    out = bytearray()

    def get():
        nonlocal p
        if p >= len(src):
            raise PacFormatError('input exhausted')
        r = src[p]
        p += 1
        return r

    while p < len(src):
        left = list(range(256))
        right = [0] * 256
        i = 0
        count = get()
        while True:
            if count > 127:
                i += count - 127
                count = 0
            if i >= 256:
                break
            for _ in range(count + 1):
                if i >= 256:
                    raise PacFormatError('dictionary bound')
                left[i] = get()
                if left[i] != i:
                    right[i] = get()
                i += 1
            if i == 256:
                break
            count = get()
        if i > 256:
            raise PacFormatError('dictionary skip past end')
        count = get() * 256 + get()
        stack = []
        while count or stack:
            if stack:
                c = stack.pop()
            else:
                c = get()
                count -= 1
            if left[c] == c:
                out.append(c)
                if len(out) > MAX_DECODED:
                    raise PacFormatError('decoded size limit exceeded (cyclic pair table?)')
            else:
                stack.append(right[c])
                stack.append(left[c])
                if len(stack) > 1024:  # an acyclic table never nests past ~257
                    raise PacFormatError('pair expansion too deep (cyclic table?)')
    return bytes(out), p, n


def decode_stream(section, strict=True):
    """Decode a section; with ``strict`` it must be exactly N + 3 bytes."""
    out, consumed, n = decode_stream_ex(section)
    if strict and (consumed != n or n + 3 != len(section)):
        raise PacFormatError('inexact stream extent (N=%d consumed=%d stored=%d)' % (n, consumed, len(section)))
    return out


# --------------------------------------------------------------------------
# Stream encoder
# --------------------------------------------------------------------------

def _write_table(left, right):
    """Serialize the pair table in the loader format (see module docstring)."""
    out = bytearray()

    def identity_run(i):
        j = i
        while j < 256 and left[j] == j:
            j += 1
        return j - i

    def entry(i):
        out.append(left[i])
        if left[i] != i:
            out.append(right[i])

    i = 0
    while i < 256:
        run = identity_run(i)
        if run >= 4:
            s = min(run, 128)
            out.append(127 + s)
            i += s
            if i < 256:
                entry(i)  # a skip is always followed by exactly one entry
                i += 1
            continue
        # literal group: up to 128 entries, ending before a long identity run
        start = i
        while i < 256 and i - start < 128:
            if left[i] == i and identity_run(i) >= 4 and i > start:
                break
            i += 1
        out.append(i - start - 1)
        for k in range(start, i):
            entry(k)
    return bytes(out)


def _encode_block(block, store, threshold):
    data = bytearray(block)
    left = list(range(256))
    right = [0] * 256
    if not store:
        free = [c for c in range(256) if c not in set(data)]
        while free and len(data) > 1:
            counts = Counter(zip(data, data[1:]))
            (a, b), _ = counts.most_common(1)[0]
            pair = bytes((a, b))
            if data.count(pair) < threshold:
                break
            c = free.pop(0)
            left[c], right[c] = a, b
            data = data.replace(pair, bytes((c,)))
    return _write_table(left, right) + struct.pack('>H', len(data)) + bytes(data)


def encode_stream(data, store=False, block_size=DEFAULT_BLOCK, threshold=DEFAULT_THRESHOLD):
    """Compress ``data`` into a section: BE24 length prefix + BPE stream."""
    if not 1 <= block_size <= MAX_BLOCK:
        raise ValueError('block_size must be 1..65535')
    data = bytes(data)
    if store:
        block_size = MAX_BLOCK
    body = b''.join(_encode_block(data[o:o + block_size], store, threshold)
                    for o in range(0, len(data), block_size))
    if len(body) > MAX_STREAM:
        raise PacFormatError('compressed stream too large for 24-bit length')
    return len(body).to_bytes(3, 'big') + body


# --------------------------------------------------------------------------
# Archive
# --------------------------------------------------------------------------

def section_spans(pac):
    """Validate the offset table and return ``[(start, end), ...]``."""
    if len(pac) < 4:
        raise PacFormatError('file too small for an offset table')
    first = int.from_bytes(pac[:4], 'big')
    if first == 0 or first % 4 or first > len(pac):
        raise PacFormatError('invalid first offset 0x%x' % first)
    offs = struct.unpack_from('>%dI' % (first // 4), pac)
    for i, o in enumerate(offs):
        if o > len(pac):
            raise PacFormatError('offset %d (0x%x) beyond end of file' % (i, o))
        if i and o < offs[i - 1]:
            raise PacFormatError('offsets not sorted at entry %d' % i)
        if o < first:
            raise PacFormatError('offset %d points inside the table' % i)
    ends = list(offs[1:]) + [len(pac)]
    return list(zip(offs, ends))


def classify_section(section):
    """Return ``(kind, decoded)`` for one stored section.

    kind is ``'stream'`` (exact N + 3 extent), ``'padded'`` (valid stream
    followed only by zero padding, e.g. the 1056-byte first slot of many
    PACs) or ``'raw'`` (not a BPE stream; decoded is the stored bytes, e.g.
    uncompressed data or a nested offset table).
    """
    try:
        out, consumed, n = decode_stream_ex(section)
    except PacFormatError:
        return 'raw', bytes(section)
    if consumed != n:
        return 'raw', bytes(section)
    if n + 3 == len(section):
        return 'stream', out
    if not any(section[n + 3:]) and n > 0:
        return 'padded', out
    return 'raw', bytes(section)


def unpack_ex(pac):
    """Return ``[(kind, data), ...]`` for each section (see classify_section)."""
    return [classify_section(pac[a:b]) for a, b in section_spans(pac)]


def unpack(pac, strict=True):
    """Return the list of decoded sections of a PAC file.

    With ``strict`` every section must be an exact stream (PacFormatError
    otherwise); non-strict also accepts zero-padded streams and returns raw
    sections verbatim.
    """
    out = []
    for k, (kind, data) in enumerate(unpack_ex(pac)):
        if strict and kind != 'stream':
            raise PacFormatError('section %d is not an exact stream (%s)' % (k, kind))
        out.append(data)
    return out


def pack(sections, store=False, block_size=DEFAULT_BLOCK, threshold=DEFAULT_THRESHOLD,
         raw=(), pad_to=None):
    """Build a PAC file (offset table + encoded sections).

    ``raw``: indices of sections stored verbatim (not compressed).
    ``pad_to``: ``{index: length}`` zero-pads that encoded section up to the
    given stored length (original discs pad many first sections to 1056).
    """
    if not sections:
        raise ValueError('need at least one section')
    raw = set(raw)
    pad_to = pad_to or {}
    encoded = []
    for i, sec in enumerate(sections):
        e = bytes(sec) if i in raw else encode_stream(sec, store, block_size, threshold)
        if len(e) < pad_to.get(i, 0):
            e += bytes(pad_to[i] - len(e))
        encoded.append(e)
    off = 4 * len(encoded)
    table = bytearray()
    for e in encoded:
        table += struct.pack('>I', off)
        off += len(e)
    return bytes(table) + b''.join(encoded)


def verify(pac, **kw):
    """Roundtrip every stream section; returns a stats dict.

    Keys: sections, stream, padded, raw (index lists), orig (N + 3 summed over
    stream/padded sections), new (re-encoded size of the same sections),
    stored (total stored bytes of the file's sections).
    Raises AssertionError on a roundtrip mismatch.
    """
    spans = section_spans(pac)
    st = {'sections': len(spans), 'stream': [], 'padded': [], 'raw': [],
          'orig': 0, 'new': 0, 'stored': sum(b - a for a, b in spans)}
    for k, (a, b) in enumerate(spans):
        kind, dec = classify_section(pac[a:b])
        st[kind].append(k)
        if kind == 'raw':
            continue
        enc = encode_stream(dec, **kw)
        if decode_stream(enc) != dec:
            raise AssertionError('roundtrip mismatch in section %d' % k)
        st['orig'] += int.from_bytes(pac[a:a + 3], 'big') + 3
        st['new'] += len(enc)
    return st


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    u = sub.add_parser('unpack')
    u.add_argument('pac')
    u.add_argument('outdir')
    p = sub.add_parser('pack')
    p.add_argument('inputs', nargs='+')
    p.add_argument('-o', '--output', required=True)
    p.add_argument('--store', action='store_true', help='identity dictionaries only')
    p.add_argument('--block-size', type=int, default=DEFAULT_BLOCK)
    v = sub.add_parser('verify')
    v.add_argument('pac')
    args = ap.parse_args(argv)

    if args.cmd == 'unpack':
        src = Path(args.pac)
        out = Path(args.outdir)
        out.mkdir(parents=True, exist_ok=True)
        for i, (kind, sec) in enumerate(unpack_ex(src.read_bytes())):
            (out / ('%s.%d' % (src.name, i))).write_bytes(sec)
            print(src.name, i, len(sec), kind)
    elif args.cmd == 'pack':
        files = []
        for item in args.inputs:
            path = Path(item)
            if path.is_dir():
                found = [(int(m.group(1)), f) for f in path.iterdir()
                         if (m := re.search(r'\.(\d+)$', f.name))]
                files += [f for _, f in sorted(found)]
            else:
                files.append(path)
        data = pack([f.read_bytes() for f in files], store=args.store, block_size=args.block_size)
        Path(args.output).write_bytes(data)
        print('wrote %s: %d sections, %d bytes' % (args.output, len(files), len(data)))
    else:
        pac = Path(args.pac).read_bytes()
        for k, (a, b) in enumerate(section_spans(pac)):
            kind, dec = classify_section(pac[a:b])
            if kind == 'raw':
                print('section %d: raw, stored %d' % (k, b - a))
                continue
            enc = encode_stream(dec)
            if decode_stream(enc) != dec:
                print('MISMATCH section', k)
                return 1
            print('section %d: %s decoded %d stored %d re-encoded %d' % (k, kind, len(dec), b - a, len(enc)))
        print('OK')
    return 0


if __name__ == '__main__':
    sys.exit(_main())
