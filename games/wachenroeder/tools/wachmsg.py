#!/usr/bin/env python3
"""Parser/serializer for Wachenroeder (Saturn, GS-9183 V1.005) message sections.

A message section is a *decoded* (BPE-expanded, see wachpac.py) PAC section:

    u32  header_len                       bytes, including this field
    u16  header_words[(header_len-4)/2]   speaker/title name slots (glyph
                                          tokens, zero padded). Original slots
                                          are 12 words (24 bytes); the English
                                          fan patch uses 16 words (32 bytes).
    u32  offsets[n]                       absolute byte offsets of the records;
                                          offsets[0] == header_len + 4*n
    u16  record words...                  records are contiguous, the last one
                                          runs to the end of the section

Record (big-endian u16 tokens)::

    lead            speaker slot index (bits 0-14) | bit 15 flag; 0 in sections
                    whose header has one name slot (OPMES, VTKALL, menus)
    body            text glyph tokens (>= 0x20, glyph = token - 0x20) and
                    controls:  0000 line break    0001 pause / page separator
                               0006 NNNN cue (2 words)  0007 (rare, unknown)
    [0006 NNNN]     optional trailing cue directly before the terminator
    terminator      last word: 0002, 0003, 0004 (last record) or 0005

Parsed object (plain dict, JSON friendly apart from ints)::

    {'header_words': [...], 'slot_words': 12,
     'records': [{'lead': int, 'pages': [[line, ...], ...],
                  'tail_cue': int|None, 'terminator': int}, ...]}

``page`` = tokens between 0001 separators, ``line`` = list of int tokens
between 0000 separators (a 0006 cue and its parameter stay inline inside the
line as two consecutive ints).  Records that are too short to follow this
layout are kept as ``{'raw': [words]}``.  ``build_section`` is the exact
inverse of ``parse_section`` for every section on the original disc and the
English patch that was checked (see research/message-format.md).

CLI::

    wachmsg.py dump SECTION.bin [-o out.json]
    wachmsg.py build IN.json -o SECTION.bin
    wachmsg.py roundtrip FILE...      # parse -> build, plus JSON path
"""
import argparse
import json
import struct
import sys
from pathlib import Path

LINE, PAUSE, CUE = 0x0000, 0x0001, 0x0006
TERMINATORS = (2, 3, 4, 5)
CODE_OFFSET = 0x20          # text token c >= 0x20 draws font glyph c - 0x20


# --------------------------------------------------------------------------
# glyph -> text
# --------------------------------------------------------------------------
def _load_wachfont():
    here = str(Path(__file__).resolve().parent)
    try:
        if here not in sys.path:
            sys.path.insert(0, here)
        import wachfont
        return wachfont
    except Exception:
        return None


def _latin_fallback(code):
    g = code - CODE_OFFSET
    if g == 0:
        return ' '
    if 0x6c <= g <= 0x75:
        return chr(ord('0') + g - 0x6c)
    if 0x76 <= g <= 0x8f:
        return chr(ord('A') + g - 0x76)
    if 0x90 <= g <= 0xa9:
        return chr(ord('a') + g - 0x90)
    return None


def default_glyph(code):
    """token -> str or None.  Uses wachfont.code_to_char when available."""
    if code < CODE_OFFSET:
        return None
    wf = _load_wachfont()
    if wf is not None:
        try:
            ch = wf.code_to_char(code)
            if ch:
                return ch
        except Exception:
            pass
        return None
    return _latin_fallback(code)


def tokens_to_text(tokens, glyph_fn=default_glyph):
    out = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t == CUE and i + 1 < len(tokens):
            out.append('<cue:%04x>' % tokens[i + 1])
            i += 2
            continue
        ch = glyph_fn(t) if t >= CODE_OFFSET and t < 0x8000 else None
        out.append(ch if ch else '<%04x>' % t)
        i += 1
    return ''.join(out)


# --------------------------------------------------------------------------
# parse / build
# --------------------------------------------------------------------------
def _words(b):
    return list(struct.unpack('>%dH' % (len(b) // 2), b))


def _lex_body(words):
    """Split body words into pages -> lines, treating 0006 as a 2-word token."""
    pages = [[[]]]
    i = 0
    while i < len(words):
        w = words[i]
        if w == CUE and i + 1 < len(words):
            pages[-1][-1].extend((w, words[i + 1]))
            i += 2
            continue
        if w == LINE:
            pages[-1].append([])
        elif w == PAUSE:
            pages.append([[]])
        else:
            pages[-1][-1].append(w)
        i += 1
    return pages


def parse_record(words):
    if len(words) < 2:
        return {'raw': list(words)}
    lead, term = words[0], words[-1]
    body = words[1:-1]
    tail = None
    # trailing 0006 NNNN directly before the terminator (VTKALL layout).
    # Only treat it as a tail cue if 0006 is at a lexical token boundary.
    i = 0
    cue_at = None
    while i < len(body):
        if body[i] == CUE and i + 1 < len(body):
            if i + 2 == len(body):
                cue_at = i
            i += 2
        else:
            i += 1
    if cue_at is not None:
        tail = body[cue_at + 1]
        body = body[:cue_at]
    return {'lead': lead, 'pages': _lex_body(body), 'tail_cue': tail,
            'terminator': term}


def build_record_words(rec):
    if 'raw' in rec:
        return list(rec['raw'])
    out = [rec['lead']]
    for pi, page in enumerate(rec['pages']):
        if pi:
            out.append(PAUSE)
        for li, line in enumerate(page):
            if li:
                out.append(LINE)
            out.extend(line)
    if rec.get('tail_cue') is not None:
        out.extend((CUE, rec['tail_cue']))
    out.append(rec['terminator'])
    return out


def guess_slot_words(header_len):
    """Slot width (words) for the name table: 12 when it divides, else 16."""
    n = header_len - 4
    if n % 24 == 0:
        return 12
    if n % 32 == 0:
        return 16
    return 12


def parse_section(data, slot_words=None):
    data = bytes(data)
    if len(data) < 8 or len(data) % 2:
        raise ValueError('not a message section (length)')
    hl = struct.unpack_from('>I', data, 0)[0]
    if hl < 4 or hl % 2 or hl + 4 > len(data):
        raise ValueError('bad header length %#x' % hl)
    first = struct.unpack_from('>I', data, hl)[0]
    if first < hl + 4 or (first - hl) % 4 or first > len(data):
        raise ValueError('bad first offset %#x' % first)
    n = (first - hl) // 4
    offs = list(struct.unpack_from('>%dI' % n, data, hl))
    for a, b in zip(offs, offs[1:]):
        if not a < b:
            raise ValueError('offsets not increasing')
    if offs[-1] >= len(data) or any(o % 2 for o in offs):
        raise ValueError('offset out of range')
    recs = []
    for i, o in enumerate(offs):
        e = offs[i + 1] if i + 1 < n else len(data)
        recs.append(parse_record(_words(data[o:e])))
    return {'header_words': _words(data[4:hl]),
            'slot_words': slot_words or guess_slot_words(hl),
            'records': recs}


def build_section(obj):
    hw = obj['header_words']
    hl = 4 + 2 * len(hw)
    rwords = [build_record_words(r) for r in obj['records']]
    base = hl + 4 * len(rwords)
    offs = []
    pos = base
    for w in rwords:
        offs.append(pos)
        pos += 2 * len(w)
    out = bytearray(struct.pack('>I', hl))
    out += struct.pack('>%dH' % len(hw), *hw)
    out += struct.pack('>%dI' % len(offs), *offs)
    for w in rwords:
        out += struct.pack('>%dH' % len(w), *w)
    return bytes(out)


def slot_names(obj):
    """Header words -> list of token lists (one per speaker slot)."""
    sw, hw = obj['slot_words'], obj['header_words']
    return [[t for t in hw[i:i + sw] if t] for i in range(0, len(hw), sw)]


# --------------------------------------------------------------------------
# JSON
# --------------------------------------------------------------------------
def _h(v):
    return '%04x' % v


def _line_json(line, glyph_fn):
    return {'tokens': [_h(t) for t in line], 'text': tokens_to_text(line, glyph_fn)}


def to_json(obj, glyph_fn=default_glyph):
    names = slot_names(obj)
    out = {'header_len': 4 + 2 * len(obj['header_words']),
           'slot_words': obj['slot_words'],
           'header_words': [_h(t) for t in obj['header_words']],
           'slots': [{'index': i, 'tokens': [_h(t) for t in n],
                      'text': tokens_to_text(n, glyph_fn)}
                     for i, n in enumerate(names)],
           'records': []}
    for i, r in enumerate(obj['records']):
        if 'raw' in r:
            out['records'].append({'index': i, 'raw': [_h(t) for t in r['raw']]})
            continue
        lead = r['lead']
        spk = lead & 0x7fff
        out['records'].append({
            'index': i, 'lead': _h(lead), 'speaker_slot': spk,
            'flag15': bool(lead & 0x8000),
            'speaker': tokens_to_text(names[spk], glyph_fn) if spk < len(names) else None,
            'pages': [{'lines': [_line_json(l, glyph_fn) for l in p]} for p in r['pages']],
            'tail_cue': None if r['tail_cue'] is None else _h(r['tail_cue']),
            'terminator': _h(r['terminator'])})
    return out


def from_json(j):
    hx = lambda s: int(s, 16)
    recs = []
    for r in j['records']:
        if 'raw' in r:
            recs.append({'raw': [hx(t) for t in r['raw']]})
            continue
        recs.append({'lead': hx(r['lead']),
                     'pages': [[[hx(t) for t in l['tokens']] for l in p['lines']]
                               for p in r['pages']],
                     'tail_cue': None if r['tail_cue'] is None else hx(r['tail_cue']),
                     'terminator': hx(r['terminator'])})
    return {'header_words': [hx(t) for t in j['header_words']],
            'slot_words': j.get('slot_words', 12), 'records': recs}


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def roundtrip_file(path):
    data = Path(path).read_bytes()
    obj = parse_section(data)
    ok_direct = build_section(obj) == data
    ok_json = build_section(from_json(json.loads(json.dumps(to_json(obj))))) == data
    return ok_direct, ok_json, len(obj['records'])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    d = sub.add_parser('dump')
    d.add_argument('section')
    d.add_argument('-o', '--output')
    b = sub.add_parser('build')
    b.add_argument('json')
    b.add_argument('-o', '--output', required=True)
    r = sub.add_parser('roundtrip')
    r.add_argument('files', nargs='+')
    a = ap.parse_args(argv)
    if a.cmd == 'dump':
        txt = json.dumps(to_json(parse_section(Path(a.section).read_bytes())),
                         ensure_ascii=False, indent=1)
        if a.output:
            Path(a.output).write_text(txt, encoding='utf-8')
        else:
            print(txt)
    elif a.cmd == 'build':
        Path(a.output).write_bytes(build_section(from_json(json.loads(Path(a.json).read_text('utf-8')))))
    else:
        bad = 0
        for f in a.files:
            try:
                ok1, ok2, n = roundtrip_file(f)
                status = 'OK' if ok1 and ok2 else 'MISMATCH'
                bad += status != 'OK'
                print('%s %s records=%d direct=%s json=%s' % (status, f, n, ok1, ok2))
            except Exception as e:
                bad += 1
                print('ERROR %s %s' % (f, e))
        return 1 if bad else 0
    return 0


if __name__ == '__main__':
    sys.exit(main())
