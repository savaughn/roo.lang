#!/usr/bin/env python3
"""Export the extra font-text sections (MEM*/MM*/MES_TLE) to text/extra/*.json.

    python3 -I export_extra.py --orig-dir ORIG --patched-dir PATCHED --out games/wachenroeder/text/extra

Covers sections 2, 5, 9, 10, 11 of MEM01-17.PAC and MM01-31.PS plus MES_TLE.PS
(one BPE stream, called section 0).  Section 5 and MES_TLE are message sections
(``wachmsg``), the rest are offset-table string sections (``wachstr``); MM
section 11 is binary map data and is listed in INDEX.json only.  Sections whose
decoded bytes are identical are exported once, named after the first file that
carries them (MEM before MM before MES_TLE).

The fan patch (``--patched-dir``) provides ``en_ref``.  It uses a re-ordered
font, so only glyphs known to match the original are turned into ASCII: space,
full-width ASCII (digits, Latin letters and ASCII punctuation forms) and a few
punctuation marks; every other token stays ``<hhhh>``.

Third-party data: run with ``python3 -I`` and pass paths as arguments.
"""
import argparse
import json
import sys
from collections import OrderedDict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import wachfont  # noqa: E402
import wachmsg  # noqa: E402
import wachpac  # noqa: E402
import wachstr  # noqa: E402

LINE, PAUSE, CUE = 0x0000, 0x0001, 0x0006

# Tokens (outside the full-width ASCII block) that decode to the same English
# punctuation in the patched font: ellipsis, apostrophe, closing quote, minus.
PATCH_EXTRA = {0x43: '...', 0x46: "'", 0x48: '"', 0x5c: '-'}


def render(words, patched=False):
    """Body words -> text; 0000 -> ' | ', 0001 -> ' / ', controls as <hhhh>."""
    out = []
    i = 0
    while i < len(words):
        t = words[i]
        if t == CUE and i + 1 < len(words):
            out.append('<0006 %04x>' % words[i + 1])
            i += 2
            continue
        i += 1
        if t == LINE:
            out.append(' | ')
            continue
        if t == PAUSE:
            out.append(' / ')
            continue
        ch = wachfont.code_to_char(t) if 0x20 <= t < 0x8000 else None
        if patched:
            if t == 0x20:
                out.append(' ')
            elif ch and 0xFF01 <= ord(ch) <= 0xFF5E:
                out.append(chr(ord(ch) - 0xFEE0))
            elif t in PATCH_EXTRA:
                out.append(PATCH_EXTRA[t])
            else:
                out.append('<%04x>' % t)
        else:
            out.append(ch if ch else '<%04x>' % t)
    return ''.join(out)


def record_words(section_format, data, slot_words=None):
    """Return ``(extra, [words per record])`` for a decoded section."""
    if section_format == 'message':
        obj = wachmsg.parse_section(data, slot_words=slot_words)
        return obj, [wachmsg.build_record_words(r) for r in obj['records']]
    obj = wachstr.parse_strings(data)
    return obj, [list(s) for s in obj['strings']]


def body(words):
    return words[1:-1] if len(words) >= 2 else list(words)


def hexw(words):
    return ['%04x' % w for w in words]


# --------------------------------------------------------------------------
def load(dirpath):
    """``{(file, section): (kind, decoded)}`` for the covered sections."""
    res = OrderedDict()
    for name, n, kind, data in wachstr.iter_sections([dirpath]):
        res[(name, n)] = (kind, data)
    return res


def export_section(fmt, files, odata, pdata, psrc, pvariants):
    first_file, first_sec = files[0]
    obj, orecs = record_words(fmt, odata)
    doc = OrderedDict()
    doc['file'] = first_file
    doc['section'] = first_sec
    doc['format'] = fmt
    doc['files'] = [{'file': f, 'section': s} for f, s in files]
    doc['original_length'] = len(odata)
    if fmt == 'message':
        doc['header_len'] = 4 + 2 * len(obj['header_words'])
        doc['slots'] = [{'index': i, 'jp': render(n), 'en': ''}
                        for i, n in enumerate(wachmsg.slot_names(obj))]

    prec = None
    pobj = None
    status = 'missing'
    perr = None
    if pdata is not None:
        try:
            pobj, prec = record_words(fmt, pdata, slot_words=16 if fmt == 'message' else None)
            status = 'aligned' if len(prec) == len(orecs) else 'unaligned'
        except ValueError as e:
            status = 'unaligned'
            perr = str(e)
    doc['en_ref_status'] = status
    doc['en_ref_source'] = None if psrc is None else {'file': psrc[0], 'section': psrc[1]}
    doc['en_ref_variants'] = pvariants
    if perr:
        doc['en_ref_error'] = perr
    if pdata is not None:
        doc['en_ref_identical_to_jp'] = pdata == odata
    if fmt == 'message' and pobj is not None:
        doc['en_ref_slots'] = [render(n, True) for n in wachmsg.slot_names(pobj)]
    if status == 'unaligned' and prec is not None:
        doc['en_ref_strings'] = [render(body(w), True) for w in prec]

    recs = []
    for i, w in enumerate(orecs):
        r = OrderedDict()
        r['index'] = i
        r['lead'] = '%04x' % w[0] if w else None
        r['terminator'] = '%04x' % w[-1] if w else None
        r['jp'] = render(body(w))
        r['tokens'] = hexw(w)
        if status == 'aligned':
            r['en_ref'] = render(body(prec[i]), True)
            r['en_ref_status'] = 'aligned'
        else:
            r['en_ref'] = ''
            r['en_ref_status'] = status
        r['en'] = ''
        recs.append(r)
    doc['records'] = recs
    return doc, status


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--orig-dir', required=True)
    ap.add_argument('--patched-dir', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    orig = load(a.orig_dir)
    patched = load(a.patched_dir)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    groups = OrderedDict()   # (fmt, bytes) -> [(file, section)]
    skipped = []
    for (f, n), (kind, data) in orig.items():
        if kind == 'binary':
            skipped.append({'file': f, 'section': n, 'bytes': len(data)})
            continue
        groups.setdefault((kind, data), []).append((f, n))

    index = OrderedDict()
    index['note'] = ('Unique decoded sections of MEM01-17.PAC / MM01-31.PS sections 2,5,9,10,11 and '
                     'MES_TLE.PS (section 0). en_ref = 2021 fan patch, reference only.')
    index['sections'] = []
    tot = {'unique_sections': 0, 'message': 0, 'strings': 0, 'records': 0,
           'with_en_ref': 0, 'en_ref_differs': 0, 'unaligned_sections': 0, 'missing_sections': 0}
    for (fmt, data), files in groups.items():
        variants = set()
        for key in files:
            p = patched.get(key)
            variants.add(p[1] if p else None)
        psrc = files[0] if patched.get(files[0]) else None
        pdata = patched[files[0]][1] if psrc else None
        doc, status = export_section(fmt, files, data, pdata, psrc, len(variants))
        name = '%s_s%d.json' % (files[0][0].rsplit('.', 1)[0], files[0][1])
        (out / name).write_text(json.dumps(doc, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        recs = doc['records']
        withref = sum(1 for r in recs if r['en_ref_status'] == 'aligned' and r['en_ref'] != '')
        differs = sum(1 for r in recs if r['en_ref_status'] == 'aligned' and r['en_ref'] != ''
                      and r['en_ref'] != r['jp'])
        index['sections'].append(OrderedDict([
            ('json', name), ('format', fmt), ('original_length', len(data)),
            ('strings', len(recs)), ('en_ref_status', status),
            ('with_en_ref', withref), ('en_ref_differs_from_jp', differs),
            ('en_ref_variants', len(variants)),
            ('files', ['%s:%d' % k for k in files])]))
        tot['unique_sections'] += 1
        tot[fmt] += 1
        tot['records'] += len(recs)
        tot['with_en_ref'] += withref
        tot['en_ref_differs'] += differs
        tot['unaligned_sections'] += status == 'unaligned'
        tot['missing_sections'] += status == 'missing'
    index['files'] = OrderedDict()
    for (fmt, data), files in groups.items():
        name = '%s_s%d.json' % (files[0][0].rsplit('.', 1)[0], files[0][1])
        for f, n in files:
            index['files'].setdefault(f, OrderedDict())[str(n)] = name
    index['skipped_binary'] = skipped
    index['totals'] = tot
    (out / 'INDEX.json').write_text(json.dumps(index, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(tot), 'skipped binary:', len(skipped))
    return 0


if __name__ == '__main__':
    sys.exit(main())
