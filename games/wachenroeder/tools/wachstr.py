#!/usr/bin/env python3
"""Offset-table string sections of Wachenroeder (Saturn, GS-9183 V1.005).

Used by sections 2, 9, 10 and 11 of ``MEM01-17.PAC`` and sections 2, 9, 10 of
``MM01-31.PS`` (section 11 of the MM files is binary map data, not strings).
This is the message-section layout of ``wachmsg.py`` *without* the name-slot
header::

    u32  offsets[n]       absolute byte offsets of the strings;
                          offsets[0] == 4 * n, so the table ends where the
                          first string begins (n = offsets[0] / 4)
    u16  string words...  strings are contiguous and tile the section; the last
                          one runs to the end of the section

String (big-endian u16 tokens): ``lead body... terminator``.  The lead word is
``0000`` in every original string, the terminator is ``0004`` and no other
terminator word (0002..0005, outside a ``0006 NNNN`` pair) occurs inside.
Sections 9 and 10 hold exactly one string (``offsets == [4]``) that is a grid
of fixed-width cells; section 2 holds one short string per menu label.

``parse_strings`` accepts exactly the canonical layout (so that
``build_strings(parse_strings(x)) == x``) and raises ``StrFormatError``
otherwise; it does not require the terminator, ``check_terminated`` does.

CLI::

    wachstr.py roundtrip DIR_OR_FILE...   # MEM*/MM*/MES_TLE originals, asserts
    wachstr.py dump SECTION.bin           # print strings as <hhhh> tokens
"""
import argparse
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import wachmsg  # noqa: E402
import wachpac  # noqa: E402

CUE = 0x0006
TERMINATORS = (2, 3, 4, 5)
STRING_END = 0x0004


class StrFormatError(ValueError):
    """Raised when a section is not a canonical offset-table string section."""


def _words(b):
    return list(struct.unpack('>%dH' % (len(b) // 2), b))


def parse_strings(data):
    """Parse a decoded section into ``{'strings': [[word, ...], ...]}``."""
    data = bytes(data)
    if len(data) < 6 or len(data) % 2:
        raise StrFormatError('length %d is not a string section' % len(data))
    first = struct.unpack_from('>I', data, 0)[0]
    if first < 4 or first % 4 or first >= len(data):
        raise StrFormatError('bad first offset %#x' % first)
    n = first // 4
    offs = list(struct.unpack_from('>%dI' % n, data, 0))
    prev = first
    for i, o in enumerate(offs):
        if o % 2 or o >= len(data) or (i and o <= prev):
            raise StrFormatError('bad offset %d (%#x)' % (i, o))
        prev = o
    strings = []
    for i, o in enumerate(offs):
        e = offs[i + 1] if i + 1 < n else len(data)
        strings.append(_words(data[o:e]))
    return {'strings': strings}


def build_strings(obj):
    """Inverse of ``parse_strings``: the table is derived from the lengths."""
    strings = obj['strings']
    pos = 4 * len(strings)
    offs = []
    for w in strings:
        offs.append(pos)
        pos += 2 * len(w)
    out = bytearray(struct.pack('>%dI' % len(offs), *offs))
    for w in strings:
        out += struct.pack('>%dH' % len(w), *w)
    return bytes(out)


def check_terminated(words):
    """True when ``words`` is ``lead body 0004`` with no inner terminator."""
    if len(words) < 2 or words[-1] != STRING_END:
        return False
    i = 1
    while i < len(words) - 1:
        if words[i] == CUE:
            i += 2
            continue
        if words[i] in TERMINATORS:
            return False
        i += 1
    return i == len(words) - 1


def is_strings_section(data):
    """True when ``data`` parses canonically and every string is terminated."""
    try:
        obj = parse_strings(data)
    except StrFormatError:
        return False
    return all(check_terminated(s) for s in obj['strings'])


# --------------------------------------------------------------------------
# roundtrip over the original disc files
# --------------------------------------------------------------------------
MESSAGE_SECTIONS = (5,)
STRING_SECTIONS = (2, 9, 10, 11)


def _stem_ok(name):
    return (name.startswith('MEM') and name.endswith('.PAC')) or \
           (name.startswith('MM') and name.endswith('.PS'))


def iter_sections(paths):
    """Yield ``(file, section_index, kind, decoded)`` for the covered sections.

    kind is ``'message'``, ``'strings'`` or ``'binary'`` (a section 11 that is
    not an offset-table string section).
    """
    files = []
    for p in map(Path, paths):
        if p.is_dir():
            files += sorted(q for q in p.iterdir() if _stem_ok(q.name) or q.name == 'MES_TLE.PS')
        else:
            files.append(p)
    order = lambda q: (0 if q.name.startswith('MEM') else 1 if q.name.startswith('MM') else 2, q.name)
    for p in sorted(files, key=order):
        raw = p.read_bytes()
        if p.name == 'MES_TLE.PS':
            yield p.name, 0, 'message', wachpac.decode_stream(raw)
            continue
        secs = wachpac.unpack_ex(raw)
        for n in MESSAGE_SECTIONS + STRING_SECTIONS:
            if n >= len(secs):
                continue
            data = secs[n][1]
            if n in MESSAGE_SECTIONS:
                yield p.name, n, 'message', data
            elif is_strings_section(data):
                yield p.name, n, 'strings', data
            else:
                yield p.name, n, 'binary', data


def roundtrip(paths):
    """Return ``(counts, failures)``; failures lists non-exact sections."""
    counts = {'message': 0, 'strings': 0, 'binary': 0}
    failures = []
    for name, n, kind, data in iter_sections(paths):
        counts[kind] += 1
        try:
            if kind == 'message':
                ok = wachmsg.build_section(wachmsg.parse_section(data)) == data
            elif kind == 'strings':
                ok = build_strings(parse_strings(data)) == data
            else:
                ok = True
        except ValueError as e:
            ok = False
            failures.append('%s s%d (%s): %s' % (name, n, kind, e))
            continue
        if not ok:
            failures.append('%s s%d (%s): rebuilt bytes differ' % (name, n, kind))
    return counts, failures


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('roundtrip', help='assert byte-exact parse/build on original sections')
    r.add_argument('paths', nargs='+')
    d = sub.add_parser('dump', help='print the strings of a decoded section')
    d.add_argument('section')
    a = ap.parse_args(argv)
    if a.cmd == 'roundtrip':
        counts, failures = roundtrip(a.paths)
        total = counts['message'] + counts['strings']
        print('message sections: %d, string sections: %d, binary (skipped): %d'
              % (counts['message'], counts['strings'], counts['binary']))
        for f in failures:
            print('FAIL', f)
        print('%d/%d byte-exact' % (total - len(failures), total))
        return 1 if failures or total == 0 else 0
    obj = parse_strings(Path(a.section).read_bytes())
    for i, s in enumerate(obj['strings']):
        print(i, ' '.join('%04x' % w for w in s))
    return 0


if __name__ == '__main__':
    sys.exit(main())
