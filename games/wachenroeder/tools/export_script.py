#!/usr/bin/env python3
"""Export Wachenroeder message sections (JP original + English fan-patch reference) to JSON.

    python3 export_script.py --cue CUE --patched-dir DIR --out games/wachenroeder/text

Writes one JSON per PAC file plus INDEX.json.  See text/README.md for the schema.
"""
import argparse
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2] / 'tools'))
import wachmsg  # noqa: E402
import wachfont  # noqa: E402


# ---------------------------------------------------------------- PAC decode
def decode(b):
    n = int.from_bytes(b[:3], 'big')
    src = memoryview(b)[3:3 + n]
    p = 0
    out = bytearray()

    def get():
        nonlocal p
        if p >= len(src):
            raise ValueError('input exhausted')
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
            if i == 256:
                break
            for j in range(count + 1):
                if i >= 256:
                    raise ValueError('dictionary bound')
                left[i] = get()
                if left[i] != i:
                    right[i] = get()
                i += 1
            if i == 256:
                break
            count = get()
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
            else:
                stack.extend((right[c], left[c]))
    return bytes(out), p, n


def sections(b):
    table = int.from_bytes(b[:4], 'big')
    offs = struct.unpack_from('>' + str(table // 4) + 'I', b)
    res = []
    for i, x in enumerate(offs):
        end = offs[i + 1] if i + 1 < len(offs) else len(b)
        out, cons, nb = decode(b[x:end])
        res.append((out, cons == nb and nb + 3 == end - x))
    return res


# ---------------------------------------------------------------- file plan
def plan():
    p = []
    p.append(('OPMES.PAC', list(range(12))))
    p.append(('VTKALL.PAC', list(range(18))))
    p.append(('TACTEVT.PAC', list(range(1, 118, 2))))
    for n in list(range(1, 58)) + [59, 60, 61, 99]:
        p.append(('EVTTK%02d.PAC' % n, [1]))
    p.append(('BUP_DATA.PAC', [4]))
    p.append(('SHOPDATA.PAC', [0]))
    p.append(('STDAT.PAC', [0]))
    p.append(('TITLE.PAC', [3]))
    return p


# ---------------------------------------------------------------- rendering
def fw_to_ascii(s):
    out = []
    for ch in s:
        o = ord(ch)
        if 0xFF01 <= o <= 0xFF5E:
            out.append(chr(o - 0xFEE0))
        elif o == 0x3000:
            out.append(' ')
        else:
            out.append(ch)
    return ''.join(out)


def render_line(tokens, norm):
    """tokens: list of hex strings -> text with controls as <xxxx>."""
    ts = [int(t, 16) for t in tokens]
    out = []
    i = 0
    while i < len(ts):
        t = ts[i]
        if t == wachmsg.CUE and i + 1 < len(ts):
            out.append('<0006 %04x>' % ts[i + 1])
            i += 2
            continue
        ch = None
        if 0x20 <= t < 0x8000:
            try:
                ch = wachfont.code_to_char(t)
            except Exception:
                ch = None
        if ch:
            out.append(fw_to_ascii(ch) if norm else ch)
        else:
            out.append('<%04x>' % t)
        i += 1
    return ''.join(out)


def glyph_count(rec):
    n = 0
    for p in rec['pages']:
        for l in p['lines']:
            for t in l['tokens']:
                v = int(t, 16)
                if v >= 0x20:
                    n += 1
    return n


def rec_view(r, norm):
    if 'raw' in r:
        return None
    pages = [[render_line(l['tokens'], norm) for l in p['lines']] for p in r['pages']]
    return pages


def join_pages(pages):
    return ' / '.join(' | '.join(p) for p in pages)


def parse_any(data, slot_words=None):
    obj = wachmsg.parse_section(data, slot_words=slot_words)
    return wachmsg.to_json(obj)


# ---------------------------------------------------------------- alignment
def align(jr, pr):
    """jr, pr: lists of json records (orig, patch).  returns (status list, ref list, unaligned list)"""
    n = len(jr)
    status = ['unaligned'] * n
    ref = [None] * n
    unal = []
    if len(jr) == len(pr):
        return ['aligned'] * n, list(range(n)), []
    key = lambda r: r.get('lead')
    # prefix/suffix matching on lead values is only meaningful when leads vary
    if len({key(r) for r in jr}) < 2:
        return status, ref, list(range(len(pr)))
    pre = 0
    while pre < min(n, len(pr)) and key(jr[pre]) == key(pr[pre]) and 'raw' not in jr[pre]:
        pre += 1
    suf = 0
    while (suf < min(n, len(pr)) - pre and key(jr[n - 1 - suf]) == key(pr[len(pr) - 1 - suf])
           and 'raw' not in jr[n - 1 - suf]):
        suf += 1
    for i in range(pre):
        status[i] = 'aligned'
        ref[i] = i
    for k in range(suf):
        status[n - 1 - k] = 'aligned'
        ref[n - 1 - k] = len(pr) - 1 - k
    return status, ref, list(range(len(pr)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cue', required=True)
    ap.add_argument('--patched-dir', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    from saturn_disc import Disc
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    pdir = Path(a.patched_dir)
    index = {'files': {}, 'parse_failures': []}
    with Disc(Path(a.cue)) as d:
        files = {n: (fad, size) for n, fad, size in d.files()}
        for fname, secs in plan():
            key = None
            for cand in (fname, fname + ';1'):
                if cand in files:
                    key = cand
                    break
            if key is None:
                index['parse_failures'].append({'file': fname, 'section': None, 'error': 'not on disc'})
                continue
            fad, size = files[key]
            osecs = sections(d.file_bytes(fad, size))
            psecs = None
            pp = pdir / fname
            if pp.exists():
                try:
                    psecs = sections(pp.read_bytes())
                except Exception as e:
                    index['parse_failures'].append({'file': fname, 'section': None, 'error': 'patch decode: %s' % e})
            doc = {'file': fname, 'sections': []}
            idx_secs = {}
            for s in secs:
                odata = osecs[s][0]
                oj = parse_any(odata)
                pj = None
                perr = None
                if psecs is not None and s < len(psecs):
                    try:
                        pj = parse_any(psecs[s][0], slot_words=16)
                    except Exception as e:
                        perr = str(e)
                        index['parse_failures'].append({'file': fname, 'section': s, 'error': 'patch: %s' % e})
                elif psecs is not None:
                    perr = 'section missing in patch'
                orecs = oj['records']
                counts = {'aligned': 0, 'merged': 0, 'unaligned': 0, 'missing': 0}
                jp_g = en_g = 0
                if pj is None:
                    status = ['missing'] * len(orecs)
                    ref = [None] * len(orecs)
                    unal = []
                    precs = []
                else:
                    precs = pj['records']
                    status, ref, ulist = align(orecs, precs)
                    unal = ulist
                pviews = [rec_view(r, True) for r in precs]
                records = []
                for i, r in enumerate(orecs):
                    if 'raw' in r:
                        records.append({'index': i, 'raw': r['raw'], 'en': '', 'en_ref': '',
                                        'en_ref_status': status[i]})
                        counts[status[i]] += 1
                        continue
                    pages = rec_view(r, False)
                    st = status[i]
                    er = ''
                    if st == 'aligned' and ref[i] is not None and pviews[ref[i]] is not None:
                        er = join_pages(pviews[ref[i]])
                        en_g += glyph_count(precs[ref[i]])
                    elif st == 'aligned':
                        st = 'unaligned'
                    counts[st] += 1
                    jp_g += glyph_count(r)
                    records.append({
                        'index': i, 'lead': r['lead'], 'speaker': r['speaker'],
                        'flag15': r['flag15'], 'jp': join_pages(pages), 'jp_pages': pages,
                        'en': '', 'en_ref': er, 'en_ref_status': st,
                        'tail_cue': r['tail_cue'], 'terminator': r['terminator']})
                sec = {'index': s, 'header_len': oj['header_len'],
                       'slots': [{'index': sl['index'], 'jp': sl['text'], 'en': ''} for sl in oj['slots']],
                       'records': records}
                if pj is not None:
                    sec['en_ref_slots'] = [sl['text'] and fw_to_ascii(sl['text']) for sl in pj['slots']]
                if perr:
                    sec['en_ref_error'] = perr
                if status.count('aligned') != len(orecs):
                    sec['en_ref_unaligned'] = [join_pages(v) if v is not None else '<raw>' for v in pviews]
                    if pj is not None and len(precs) != len(orecs):
                        pass
                    else:
                        sec['en_ref_unaligned'] = []
                doc['sections'].append(sec)
                idx_secs[str(s)] = {'records': len(orecs), 'en_ref_records': len(precs) if pj else None,
                                    'jp_glyph_tokens': jp_g, 'en_ref_glyph_tokens': en_g,
                                    'alignment': counts}
            (out / (fname.rsplit('.', 1)[0] + '.json')).write_text(
                json.dumps(doc, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
            index['files'][fname] = idx_secs
    tot = {'aligned': 0, 'merged': 0, 'unaligned': 0, 'missing': 0, 'records': 0}
    for f in index['files'].values():
        for s in f.values():
            tot['records'] += s['records']
            for k, v in s['alignment'].items():
                tot[k] += v
    index['totals'] = tot
    (out / 'INDEX.json').write_text(json.dumps(index, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(tot), 'failures:', index['parse_failures'])


if __name__ == '__main__':
    main()
