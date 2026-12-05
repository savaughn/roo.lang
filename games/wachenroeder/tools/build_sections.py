#!/usr/bin/env python3
"""Lay out English text from games/wachenroeder/text/*.json into replacement
PAC sections and emit the C table the runtime hook links into the BLOB.

For every message section of the chosen files the original section is read
from the matching disc, each record whose JSON row carries English is rebuilt
(records without English keep their original words), the section is BPE
encoded with wachpac, and the original stream's length and FNV-1a hash are
recorded so the decoder hook can recognise it at run time.

Layout profiles (verified in the emulator on 2026-11-07/08 unless marked):
  subtitle  OPMES, VTKALL: a one-line box, 18 glyphs wide, that advances on
            its own.  The English is written in half-width letter pairs
            (tools/halfwidth.py), 36 letters to the line.  The lead word is
            kept on the first piece only.  Each wrapped line becomes its own record; a VTKALL
            record's `0006 NN` display cue is divided between the pieces so
            the total time is unchanged.  `0001` must not be used here: the
            box shows a wait marker and stops.
  dialogue  TACTEVT, EVTTK: speaker boxes.  Up to DIALOGUE_LINES lines of 18
            glyphs per page, pages separated by `0001`; record count, lead
            word, leading cue and terminator are preserved.  Box height is
            inferred from the Japanese data (3 lines), not yet seen in game.
  menu      TITLE, BUP_DATA, STDAT: fixed screen layouts.  The English is used
            verbatim: ` / ` pages and ` | ` lines exactly as written, spaces
            kept (padding included), inline `<xxxx>` markers turned back into
            tokens.  The 2021 fan patch's layout for these screens is copied
            this way, so its widths are not re-derived here.
  shop      SHOPDATA: like menu, but only authored `en` is used (the patch's
            `en_ref` there is placeholder labels).  The Japanese breaks the
            shopkeeper's lines by hand at 13 glyphs, so a line may be no wider
            than max(13, the record's widest Japanese line) and a record may
            have no more lines than max(4, its Japanese lines).  Not yet seen
            in game.

English source precedence per record: `en`, then a normalised `en_ref`.
Authored `en` may contain ` | ` to force a line break and ` / ` to force a
page break; otherwise words are wrapped automatically.
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2] / 'tools'))
import halfwidth  # noqa: E402
import wachfont  # noqa: E402
import wachmsg  # noqa: E402
import wachpac  # noqa: E402
import wachstr  # noqa: E402
from saturn_disc import Disc  # noqa: E402

LINE_GLYPHS = 18
DIALOGUE_LINES = 2  # emulator 2026-11-08: a 3rd line is drawn below the box
MAP_LINE_GLYPHS = 14  # map-event box: the page arrow sits at column 15 (emulator, 2026-11-08)
DIALOGUE_LETTERS = 2 * LINE_GLYPHS  # half-width letters (tools/halfwidth.py); boxes with no speaker
# Speaker boxes: a portrait covers the box from cell 16 and the page arrow sits
# in cell 15 of the second line (user's hardware photos, draft-20, 2026-11-08);
# the Japanese never puts more than 15 glyphs on a speaker line.
SPEAKER_GLYPHS = 14
SPEAKER_LETTERS = 2 * SPEAKER_GLYPHS
MAP_LETTERS = 2 * MAP_LINE_GLYPHS
PAIR_PROFILES = ('subtitle', 'dialogue', 'mapdialogue')  # written in half-width letter pairs
NAME_GLYPHS = 11  # 12-word slots, keep one zero terminator
NAME_SHORT = {'Assassin Squad': 'Assassins', 'Man in Black': 'Black Suit', 'Blind-Girl A': 'BlindGirl A',
              'Blind-Girl B': 'BlindGirl B', 'Small fish 1': 'Small Fry 1', 'Small fish 2': 'Small Fry 2',
              'Walter Guard': 'Walter Grd.'}
CUE, LINE, PAUSE = 0x0006, 0x0000, 0x0001
PROFILES = {'OPMES': 'subtitle', 'VTKALL': 'subtitle', 'TACTEVT': 'dialogue', 'EVTTK': 'dialogue',
            'TITLE': 'menu', 'BUP_DATA': 'menu', 'STDAT': 'menu', 'SHOPDATA': 'shop'}
SHOP_GLYPHS, SHOP_LINES = 13, 4
UNTRACED_BUFFER = {'shop'}  # may not decode larger than the original
FLAGGED = re.compile(r'<(8[0-9a-f]{3})>')
MARKER = re.compile(r'<[0-9a-f]{4}(?: [0-9a-f]{4})?>|<cue:[0-9a-f]{4}>')
PAIRS = halfwidth.PairTable()  # letter pairs used by subtitle records in this build
EMITTED = set()  # glyph indices drawn by every other emitted record (checked against PAIRS)


def note_tokens(words):
    """Record the glyphs a record draws: skip the lead word, controls and cue arguments."""
    i = 1
    while i < len(words):
        w = words[i]
        if w == CUE:
            i += 2
            continue
        if 0x20 <= w < 0x8000:
            EMITTED.add(w - wachfont.CODE_OFFSET)
        i += 1


def fnv1a(data):
    h = 0x811c9dc5
    for b in data:
        h = ((h ^ b) * 0x01000193) & 0xffffffff
    return h


def profile_for(file_name):
    stem = file_name.split('.')[0]
    return PROFILES.get('EVTTK' if stem.startswith('EVTTK') else stem)


def english_verbatim(record):
    """(text, source) for menu records: authored `en` only, spacing kept.

    The fan patch's `en_ref` for menus assumes its own half-width renderer
    (its lines are about twice as wide as the Japanese), so it is not used."""
    en = record.get('en') or ''
    return (en, 'en') if en.strip() else ('', None)


def line_widths(words):
    """Glyph count of every line of every page of a record's words (lead and terminator excluded)."""
    pages, lines, n, i = [], [], 0, 0
    body = words[1:-1]
    while i < len(body):
        w = body[i]
        if w == CUE:
            i += 2
            continue
        if w == LINE:
            lines.append(n)
            n = 0
        elif w == PAUSE:
            lines.append(n)
            pages.append(lines)
            lines, n = [], 0
        elif w >= 0x20:
            n += 1
        i += 1
    lines.append(n)
    pages.append(lines)
    return pages


def rebuild_menu_fixed(record, text):
    """Menu layout: every English line must be exactly as wide as the Japanese line."""
    pieces = rebuild_menu(record, text)
    want = line_widths(wachmsg.build_record_words(record))
    got = line_widths(pieces[0])
    if want != got:
        raise KeyError('menu widths %s, Japanese %s' % (got, want))
    return pieces


TOKEN_MARKER = re.compile(r'<([0-9a-f]{4})(?: ([0-9a-f]{4}))?>')


def encode_verbatim_line(line):
    """Encode one line keeping spaces; `<hhhh>`/`<hhhh hhhh>` become tokens."""
    words, pos = [], 0
    for m in TOKEN_MARKER.finditer(line):
        words.extend(wachfont.encode_text(line[pos:m.start()], smart_quotes=False))
        words.extend(int(g, 16) for g in m.groups() if g)
        pos = m.end()
    words.extend(wachfont.encode_text(line[pos:], smart_quotes=False))
    return words


def english_shop(record):
    en = record.get('en') or ''
    return (en, 'en') if en.strip() else ('', None)


def rebuild_shop(record, text):
    jp_lines = [l for page in record['pages'] for l in page]
    width = max([SHOP_GLYPHS] + [len([t for t in l if t >= 0x20]) for l in jp_lines])
    lines = text.split(' | ')
    if ' / ' in text or len(lines) > max(SHOP_LINES, len(jp_lines)):
        raise KeyError('%d shop lines' % len(lines))
    for line in lines:
        if len(encode_verbatim_line(line)) > width:
            raise KeyError('shop line %r wider than %d' % (line, width))
    return rebuild_menu(record, text)


def rebuild_menu(record, text):
    words = [record['lead']]
    for pi, page in enumerate(text.split(' / ')):
        if pi:
            words.append(PAUSE)
        for li, line in enumerate(page.split(' | ')):
            if li:
                words.append(LINE)
            words.extend(encode_verbatim_line(line))
    if record['tail_cue'] is not None:
        words.extend((CUE, record['tail_cue']))
    words.append(record['terminator'])
    return [words]


def english_for(record):
    """Return (text, source) where source is 'en', 'en_ref' or None."""
    en = (record.get('en') or '').strip()
    if en:
        return en, 'en'
    ref = record.get('en_ref') or ''
    if not ref or record.get('en_ref_status') not in ('aligned', 'merged'):
        return '', None
    # The fan patch folded bit 15 into a glyph word (e.g. <80a9> = flag + "T");
    # keep the glyph, drop the flag. Other control markers are removed.
    ref = FLAGGED.sub(lambda m: wachfont.code_to_char(int(m.group(1), 16) & 0x7fff) or '', ref)
    ref = MARKER.sub('', ref)
    ref = ref.replace(' / ', ' ').replace(' | ', ' ')
    ref = re.sub(r'\s+', ' ', ref).strip()
    return ref, 'en_ref'


def wrap_words(text, width=LINE_GLYPHS):
    """Greedy wrap by glyph count; a word longer than the line is cut."""
    lines, current = [], []
    for word in text.split(' '):
        if not word:
            continue
        glyphs = len(wachfont.encode_text(word))
        while glyphs > width:
            if current:
                lines.append(' '.join(current))
                current = []
            lines.append(word[:width])
            word = word[width:]
            glyphs = len(wachfont.encode_text(word))
        trial = current + [word]
        if len(wachfont.encode_text(' '.join(trial))) <= width:
            current = trial
        else:
            lines.append(' '.join(current))
            current = [word]
    if current:
        lines.append(' '.join(current))
    return lines


def layout_pages(text, lines_per_page, width=LINE_GLYPHS):
    """Honour explicit ' / ' pages and ' | ' lines, wrap the rest."""
    pages = []
    for page_text in text.split(' / '):
        lines = []
        for part in page_text.split(' | '):
            lines.extend(wrap_words(part, width))
        for i in range(0, len(lines), lines_per_page):
            pages.append(lines[i:i + lines_per_page])
    return [p for p in pages if p]


def leading_cues(record):
    """`0006 NNNN` pairs at the very start of the original body."""
    cues = []
    first = record['pages'][0][0] if record['pages'] and record['pages'][0] else []
    i = 0
    while i + 1 < len(first) and first[i] == CUE:
        cues.extend(first[i:i + 2])
        i += 2
    return cues


def voice_segments(record):
    """Split the original body at `0006 NNNN` cues after the leading ones.
    Returns [(cue pair or None, Japanese glyph count)]; the first segment has
    no cue of its own (its cues are the leading ones). In EVTTK/TACTEVT the
    cue is a voice clip, and a second clip starts on a new page (`0001 0006 NNNN`)."""
    body = [w for pi, page in enumerate(record['pages'])
            for w in ([PAUSE] if pi else []) + [x for li, line in enumerate(page)
                                                 for x in ([LINE] if li else []) + line]]
    i = len(leading_cues(record))
    segments = [[None, 0]]
    while i < len(body):
        w = body[i]
        if w == CUE and i + 1 < len(body):
            segments.append([(CUE, body[i + 1]), 0])
            i += 2
            continue
        if w >= 0x20:
            segments[-1][1] += 1
        i += 1
    return [tuple(seg) for seg in segments]


SENTENCE = re.compile(r'(?<=[.!?\u2026])["\u201d\u2019)]*\s+')


def split_for_segments(text, weights):
    """Cut English into len(weights) non-empty parts at sentence ends (or,
    when there are too few sentences, at word breaks), sized like the weights."""
    n = len(weights)
    units = [u for u in SENTENCE.split(text) if u.strip()]
    if len(units) < n:
        units = text.split()
    if len(units) < n:
        return None
    sizes = [len(u) + 1 for u in units]
    total, wsum = sum(sizes), sum(weights) or n
    cuts, acc, k = [], 0, 0
    targets = [total * sum(weights[:j + 1]) / wsum for j in range(n - 1)]
    for j, target in enumerate(targets):
        best = None
        for c in range(k + 1, len(units) - (n - 1 - j) + 1):
            pos = sum(sizes[:c])
            if best is None or abs(pos - target) < abs(best[1] - target):
                best = (c, pos)
        cuts.append(best[0])
        k = best[0]
    bounds = [0] + cuts + [len(units)]
    return [' '.join(units[bounds[j]:bounds[j + 1]]) for j in range(n)]


def rebuild_dialogue(record, text, width=None):
    if width is None:
        width = SPEAKER_LETTERS if record['lead'] & 0x7fff else DIALOGUE_LETTERS
    segments = voice_segments(record)
    parts = split_for_segments(text, [g for _, g in segments]) if len(segments) > 1 else None
    if parts is None and len(segments) > 1:
        raise KeyError('%d voice cues but too few English words to give each its own page' % (len(segments) - 1))
    if parts is None:
        parts = [text]
    words = [record['lead']] + leading_cues(record)
    first = True
    for (cue, _), part in zip(segments, parts):
        for pi, page in enumerate(layout_pages(part, DIALOGUE_LINES, width)):
            if not first:
                words.append(PAUSE)
            if pi == 0 and cue:
                words.extend(cue)
            first = False
            for li, line in enumerate(page):
                if li:
                    words.append(LINE)
                words.extend(PAIRS.encode(line))
    if record['tail_cue'] is not None:
        words.extend((CUE, record['tail_cue']))
    words.append(record['terminator'])
    return [words]


def balanced_lines(text, width):
    """Like layout_pages(text, 1, width), but each part is wrapped as evenly
    as its line count allows, so no piece is left with one short word."""
    lines = []
    for part in text.replace(' / ', ' | ').split(' | '):
        greedy = wrap_words(part, width)
        if len(greedy) < 2:
            lines.extend(greedy)
            continue
        size = len(wachfont.encode_text(' '.join(greedy)))
        for w in range(-(-size // len(greedy)), width + 1):
            trial = wrap_words(part, w)
            if len(trial) == len(greedy):
                lines.extend(trial)
                break
    return [line for line in lines if line]


def rebuild_subtitle(record, text):
    lines = balanced_lines(text, halfwidth.HALF_LINE)
    count = len(lines)
    cue = record['tail_cue']
    shares = None
    if cue is not None:
        shares = [cue // count] * count
        shares[-1] += cue - sum(shares)
    pieces = []
    for i, line in enumerate(lines):
        # The original lead word (0x0000, or 0x8000 on the bird screen) stays
        # a separate control word on the first piece; its glyph bits are never
        # drawn (emulator, 2026-11-08: merging the flag into a glyph hid it).
        lead = record['lead'] if i == 0 else record['lead'] & 0x7fff
        words = [lead] + (leading_cues(record) if i == 0 else []) + PAIRS.encode(line)
        if shares is not None:
            words.extend((CUE, shares[i]))
        words.append(record['terminator'] if i == count - 1 else 0x0002)
        pieces.append(words)
    return pieces


def slot_english(slot, ref):
    """English speaker name for one header slot, or None to keep Japanese."""
    name = (slot.get('en') or '').strip()
    if not name and ref:
        name = ref.strip().rstrip(':').strip()
        name = NAME_SHORT.get(name, name)
    return name or None


def rebuild_header(original, section, report):
    """Replace speaker-name slots with English, keeping the slot size."""
    words = list(original['header_words'])
    sw = original['slot_words']
    slots = section.get('slots') or []
    refs = section.get('en_ref_slots') or []
    if len(slots) < 2:  # narration and menus: one title slot, left alone
        return words
    for slot in slots:
        i = slot['index']
        name = slot_english(slot, refs[i] if i < len(refs) else None)
        if not name or not slot.get('jp'):
            continue
        tokens = wachfont.encode_text(name, smart_quotes=False)
        if len(tokens) > min(NAME_GLYPHS, sw - 1):
            report['warnings'].append('slot %d %r too long; kept Japanese' % (i, name))
            continue
        words[i * sw:(i + 1) * sw] = tokens + [0] * (sw - len(tokens))
        report['names'] = report.get('names', 0) + 1
    return words


def rebuild_section(original, rows, profile, report, section=None):
    """original: wachmsg object; rows: JSON records. Returns new section bytes."""
    new_records = []
    for rec, row in zip(original['records'], rows):
        text, source = {'menu': english_verbatim, 'shop': english_shop}.get(profile, english_for)(row)
        if 'raw' in rec or not text:
            new_records.append({'raw': wachmsg.build_record_words(rec)})
            note_tokens(new_records[-1]['raw'])
            report['kept'] += 1
            continue
        try:
            pieces = {'subtitle': rebuild_subtitle, 'dialogue': rebuild_dialogue,
                      'mapdialogue': lambda r, t: rebuild_dialogue(r, t, MAP_LETTERS),
                      'menu': rebuild_menu_fixed, 'shop': rebuild_shop}[profile](rec, text)
        except KeyError as exc:
            report['warnings'].append('record %d: %s; kept Japanese' % (row['index'], exc))
            new_records.append({'raw': wachmsg.build_record_words(rec)})
            note_tokens(new_records[-1]['raw'])
            report['kept'] += 1
            continue
        for words in pieces:
            new_records.append({'raw': words})
            if profile not in PAIR_PROFILES:
                note_tokens(words)
        report['translated'] += 1
        report['from_' + source] += 1
        report['pieces'] += len(pieces)
    header = rebuild_header(original, section, report) if section and profile in ('dialogue', 'mapdialogue') else original['header_words']
    note_tokens([0] + [w for w in header if w])
    return wachmsg.build_section({'header_words': header,
                                  'slot_words': original['slot_words'],
                                  'records': new_records})


REPLACEMENT = re.compile(r'^(?P<file>.+)_s(?P<section>\d+)\.bin$')


def file_sections(data, name):
    """[(start, end)] of BPE sections: a PAC's table, or a whole single-stream .PS file."""
    try:
        return wachpac.section_spans(data)
    except wachpac.PacFormatError:
        if name.endswith('.PS'):
            return [(0, len(data))]
        raise


def emit(original_image, new, cname, out, table, report, store):
    stream_length = int.from_bytes(original_image[:3], 'big')
    image = wachpac.encode_stream(new, store=store)
    assert wachpac.decode_stream(image) == new
    out.append(c_bytes(cname, image))
    table.append('    {%du, 0x%08xu, %s, %du},' % (stream_length, fnv1a(original_image[3:3 + stream_length]),
                                                    cname, len(image)))
    report['image_bytes'] = len(image)


def add_extra(path, disc, files, out, table, reports, store):
    """One unique MEM/MM/MES_TLE section from text/extra (identical copies share its hash)."""
    d = json.loads(path.read_text(encoding='utf-8'))
    first = d['files'][0] if isinstance(d['files'], list) else {'file': d['file'], 'section': d['section']}
    name, index = first['file'], first['section']
    data = disc.file_bytes(*files[name])
    start, end = file_sections(data, name)[index]
    original_image = data[start:end]
    kind, decoded = wachpac.classify_section(original_image)
    report = {'file': name, 'section': index, 'profile': d['format'], 'translated': 0, 'kept': 0,
              'pieces': 0, 'from_en': 0, 'from_en_ref': 0, 'warnings': [], 'decoded_original': len(decoded)}
    if d['format'] == 'message':
        if d['file'] == 'MES_TLE.PS':
            report['warnings'] = []  # identical to TITLE.PAC section 3, translated there
            report['decoded_new'] = len(decoded)
            reports.append(report)
            return
        original = wachmsg.parse_section(decoded)
        new = rebuild_section(original, d['records'], 'mapdialogue', report, d)
        limit = max(len(decoded), d.get('patch_decoded_length', 0))
    else:
        obj = wachstr.parse_strings(decoded)
        strings = []
        for words, row in zip(obj['strings'], d.get('strings') or d['records']):
            text = (row.get('en') or '')
            rec = {'lead': words[0], 'tail_cue': None, 'terminator': words[-1]}
            if not text.strip():
                strings.append(words)
                note_tokens(words)
                report['kept'] += 1
                continue
            new_words = rebuild_menu(rec, text)[0]
            if line_widths(new_words) != line_widths(words):
                report['warnings'].append('string %d: widths %s, Japanese %s; kept Japanese'
                                          % (row['index'], line_widths(new_words), line_widths(words)))
                strings.append(words)
                note_tokens(words)
                report['kept'] += 1
                continue
            strings.append(new_words)
            note_tokens(new_words)
            report['translated'] += 1
            report['from_en'] += 1
        new = wachstr.build_strings({'strings': strings})
        limit = len(decoded)
    report['decoded_new'] = len(new)
    if len(new) > limit:
        report['warnings'].append('decoded %d > limit %d; section kept Japanese' % (len(new), limit))
        report['translated'] = 0
    if kind not in ('stream', 'padded'):
        report['warnings'].append('section is %s, not decoded by the hooked routine' % kind)
        report['translated'] = 0
    if report['translated']:
        emit(original_image, new, 'ext_%s' % re.sub(r'\W', '_', path.stem.lower()), out, table, report, store)
    reports.append(report)


FONT_FILE = 'ASCII.PAC'
FONT_CHECK = 1024


def check_pair_cells():
    """The pair cells must not be drawn by any other record this build emits."""
    first = PAIRS.first_cell()
    clash = sorted(g for g in EMITTED if first <= g < halfwidth.TOP_CELL)
    if clash:
        raise SystemExit('half-width pair cells 0x%x-0x%x are still used by emitted text: %s'
                         % (first, halfwidth.TOP_CELL - 1, ' '.join('0x%x' % g for g in clash[:20])))


def add_glyphs(path, disc, files, out, reports):
    """Extra glyphs for the 16x16 font, as blocks the runtime copies into the
    decoded font while each block still holds its original bytes: the
    two-cell shop labels (gfx/make_glyphs.py, blank cells) and the half-width
    letter pairs of this build's captions (tools/halfwidth.py, unused kanji)."""
    pac = disc.file_bytes(*files[FONT_FILE])
    start, end = wachpac.section_spans(pac)[0]
    image = pac[start:end]
    font = wachpac.decode_stream(image)
    blocks = []
    if path.exists():
        meta = json.loads(path.with_suffix('.json').read_text(encoding='utf-8'))
        blocks.append(('wach_glyphs_shop', meta['first_glyph'], path.read_bytes()))
        offset = meta['first_glyph'] * 32
        if font[offset:offset + len(blocks[-1][2])] != bytes(len(blocks[-1][2])):
            raise SystemExit('font cells at 0x%x are not blank on this disc' % meta['first_glyph'])
    if PAIRS.cells:
        check_pair_cells()
        first, data = PAIRS.block(font)
        blocks.append(('wach_glyphs_pairs', first, data))
    rows = []
    for name, first, data in blocks:
        offset = first * 32
        out.append(c_bytes(name, data))
        rows.append('    {0x%xu, %du, %s, 0x%08xu},' % (offset, len(data), name,
                                                      fnv1a(font[offset:offset + len(data)])))
        reports.append({'file': FONT_FILE, 'section': 0, 'profile': 'glyphs', 'translated': 0,
                        'glyphs': len(data) // 32, 'kept': 0, 'warnings': [], 'first_glyph': first,
                        'decoded_original': len(font), 'decoded_new': len(font)})
    out.append('const struct wach_glyph_block wach_glyph_blocks[] = {')
    out.extend(rows or ['    {0u, 0u, 0, 0u},'])
    out.append('};')
    out.append('const roo_u32 wach_glyph_block_count = %du;' % len(rows))
    length = int.from_bytes(image[:3], 'big')
    values = dict(font_trigger_length=length, font_trigger_fnv=fnv1a(image[3:3 + length]),
                  font_check_length=FONT_CHECK, font_check_fnv=fnv1a(font[:FONT_CHECK]))
    for k, v in values.items():
        out.append('const roo_u32 wach_%s = 0x%08xu;' % (k, v))


def add_raw_backup(path, disc, files, out, reports):
    """English BACKUP.PAC (gfx/make_backup.py): the whole file, copied over the
    loaded original by the runtime's loader wrapper (runtime/hook.c)."""
    original = disc.file_bytes(*files['BACKUP.PAC'])
    if not path.exists():
        out.append('const roo_u8 wach_raw_backup[] = {0};')
        values = (0, 0)
    else:
        data = path.read_bytes()
        if len(data) != len(original):
            raise SystemExit('%s: %d bytes, original BACKUP.PAC is %d' % (path, len(data), len(original)))
        out.append(c_bytes('wach_raw_backup', data).replace('static const', 'const', 1))
        values = (len(data), fnv1a(original))
        reports.append({'file': 'BACKUP.PAC', 'section': None, 'profile': 'raw-file', 'translated': 0, 'screens': 3,
                        'kept': 0, 'warnings': [], 'decoded_original': len(original), 'decoded_new': len(data)})
    out.append('const roo_u32 wach_raw_backup_length = %du;' % values[0])
    out.append('const roo_u32 wach_raw_backup_fnv = 0x%08xu;' % values[1])


SIDE_FILES = {'MEM': 'MEM_s1.bin', 'MM': 'MM_s1.bin'}  # raw section 1 of MEMnn.PAC / MMnn.PS


def add_sides(side_dir, disc, files, out, reports, table, store):
    """Raw section 1 of MEM/MM files (command-label sprites) is not BPE, so the
    decoder never sees it; it is replaced in place when section 2, which follows
    it directly in the loaded file, is decoded."""
    entries, seen, data_names = [], set(), {}
    if not side_dir.is_dir():
        return entries
    for name in sorted(files):
        family = 'MEM' if name.startswith('MEM') and name.endswith('.PAC') else \
                 'MM' if name.startswith('MM') and name.endswith('.PS') else None
        path = side_dir / SIDE_FILES[family] if family else None
        if path is None or not path.exists():
            continue
        data = disc.file_bytes(*files[name])
        spans = wachpac.section_spans(data)
        (r0, r1), (t0, t1) = spans[1], spans[2]
        region, trigger = data[r0:r1], data[t0:t1]
        new = path.read_bytes()
        report = {'file': name, 'section': 1, 'profile': 'side', 'translated': 0, 'kept': 0,
                  'decoded_original': len(region), 'decoded_new': len(new), 'warnings': []}
        if r1 != t0 or len(new) != len(region):
            report['warnings'].append('section 1 does not end where section 2 starts, or size differs; skipped')
            reports.append(report)
            continue
        stream_length = int.from_bytes(trigger[:3], 'big')
        key = (stream_length, fnv1a(trigger[3:3 + stream_length]), len(region), fnv1a(region))
        if key not in seen:
            seen.add(key)
            if family not in data_names:
                data_names[family] = 'side_%s_s1' % family.lower()
                out.append(c_bytes(data_names[family], new))
                add_nested_pool(region, new, family, out, table, reports, store)
            cname = data_names[family]
            entries.append('    {%du, 0x%08xu, %du, %du, 0x%08xu, %s},' % (key[0], key[1], len(region), key[2], key[3], cname))
            report['translated'] = 1
        reports.append(report)
    return entries


def add_nested_pool(region, new, family, out, table, reports, store):
    """Section 1 is itself a small PAC whose sub-section 0 (sprite pixels) is a
    BPE stream; if the game expands it with the hooked decoder, swap it by hash."""
    old_spans, new_spans = wachpac.section_spans(region), wachpac.section_spans(new)
    (a0, a1), (b0, b1) = old_spans[0], new_spans[0]
    old_img, new_img = region[a0:a1], new[b0:b1]
    kind, old_dec = wachpac.classify_section(old_img)
    nkind, new_dec = wachpac.classify_section(new_img)
    report = {'file': '%s section 1' % family, 'section': 0, 'profile': 'replace', 'translated': 0, 'kept': 0,
              'decoded_original': len(old_dec), 'decoded_new': len(new_dec), 'warnings': []}
    if kind not in ('stream', 'padded') or nkind not in ('stream', 'padded') or len(new_dec) != len(old_dec):
        report['warnings'].append('nested pool not a same-size stream; only the in-place patch is used')
    else:
        report['translated'] = 1
        emit(old_img, new_dec, 'pool_%s_s1' % family.lower(), out, table, report, store)
    reports.append(report)


def add_replacement(path, disc, files, out, table, reports, store):
    """Swap a whole decoded section (graphics) for the file in gfx/."""
    m = REPLACEMENT.match(path.name)
    stem, index = m.group('file'), int(m.group('section'))
    name = next((n for n in (stem + '.PAC', stem + '.PS') if n in files), None)
    if name is None:
        raise SystemExit('%s: no %s.PAC or %s.PS on the disc' % (path.name, stem, stem))
    data = disc.file_bytes(*files[name])
    start, end = file_sections(data, name)[index]
    original_image = data[start:end]
    kind, decoded = wachpac.classify_section(original_image)
    if kind not in ('stream', 'padded'):
        raise SystemExit('%s: section is %s, not decoded by the hooked routine' % (path.name, kind))
    new = path.read_bytes()
    report = {'file': name, 'section': index, 'profile': 'replace', 'translated': 1, 'kept': 0,
              'decoded_original': len(decoded), 'decoded_new': len(new), 'warnings': []}
    if len(new) > len(decoded):
        report['warnings'].append('replacement larger than the original (%d > %d); skipped' % (len(new), len(decoded)))
        report['translated'] = 0
        reports.append(report)
        return
    stream_length = int.from_bytes(original_image[:3], 'big')
    key = (stream_length, fnv1a(original_image[3:3 + stream_length]))
    image = wachpac.encode_stream(new, store=store)
    assert wachpac.decode_stream(image) == new
    cname = 'gfx_%s_%d' % (re.sub(r'\W', '_', stem.lower()), index)
    out.append(c_bytes(cname, image))
    table.append('    {%du, 0x%08xu, %s, %du},' % (key[0], key[1], cname, len(image)))
    report['image_bytes'] = len(image)
    reports.append(report)


def c_bytes(name, data):
    rows = [','.join('0x%02x' % b for b in data[i:i + 20]) for i in range(0, len(data), 20)]
    return 'static const roo_u8 %s[%d] = {\n%s\n};\n' % (name, len(data), ',\n'.join(rows))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--cue', required=True, type=Path)
    p.add_argument('--text-dir', type=Path, default=HERE.parent / 'text')
    p.add_argument('--files', nargs='*', help='JSON stems to include (default: OPMES VTKALL TACTEVT EVTTK*)')
    p.add_argument('--out', required=True, type=Path, help='C file to write')
    p.add_argument('--report', type=Path, help='JSON report path')
    p.add_argument('--store', action='store_true', help='uncompressed BPE blocks (debug)')
    p.add_argument('--extra-dir', type=Path, default=HERE.parent / 'text' / 'extra',
                   help='MEM/MM/MES_TLE sections exported by export_extra.py')
    p.add_argument('--gfx-dir', type=Path, default=HERE.parent / 'gfx',
                   help='decoded replacement sections named <FILE>_s<N>.bin (default: ../gfx)')
    a = p.parse_args()
    stems = a.files or sorted(x.stem for x in a.text_dir.glob('*.json')
                              if profile_for(x.stem) is not None)
    hook_h = (HERE.parent / 'runtime' / 'hook.h').resolve()
    out = ['/* Generated by games/wachenroeder/tools/build_sections.py. Do not edit. */',
           '#include "%s"' % hook_h, '']
    table = []
    reports = []
    with Disc(a.cue) as disc:
        files = {n: (f, z) for n, f, z in disc.files()}
        for stem in stems:
            text = json.loads((a.text_dir / (stem + '.json')).read_text(encoding='utf-8'))
            profile = profile_for(text['file'])
            pac = disc.file_bytes(*files[text['file']])
            spans = wachpac.section_spans(pac)
            for section in text['sections']:
                start, end = spans[section['index']]
                original_image = pac[start:end]
                stream_length = int.from_bytes(original_image[:3], 'big')
                stream = original_image[3:3 + stream_length]
                decoded = wachpac.decode_stream(original_image)
                original = wachmsg.parse_section(decoded)
                if len(original['records']) != len(section['records']):
                    raise SystemExit('%s section %d: record count mismatch' % (stem, section['index']))
                report = {'file': text['file'], 'section': section['index'], 'profile': profile,
                          'translated': 0, 'kept': 0, 'pieces': 0, 'from_en': 0, 'from_en_ref': 0,
                          'warnings': []}
                rebuilt = rebuild_section(original, section['records'], profile, report, section)
                report['decoded_original'] = len(decoded)
                report['decoded_new'] = len(rebuilt)
                if profile in UNTRACED_BUFFER and len(rebuilt) > len(decoded):
                    report['warnings'].append('decoded %d > original %d and the destination buffer is '
                                              'not traced; section kept Japanese' % (len(rebuilt), len(decoded)))
                    report['translated'] = 0
                if report['translated'] == 0:
                    reports.append(report)
                    continue
                image = wachpac.encode_stream(rebuilt, store=a.store)
                assert wachpac.decode_stream(image) == rebuilt
                name = 'sec_%s_%d' % (stem.lower(), section['index'])
                out.append(c_bytes(name, image))
                table.append('    {%du, 0x%08xu, %s, %du},' % (stream_length, fnv1a(stream), name, len(image)))
                report['image_bytes'] = len(image)
                reports.append(report)
        for path in sorted(a.extra_dir.glob('*_s*.json')) if a.extra_dir.is_dir() else []:
            add_extra(path, disc, files, out, table, reports, a.store)
        for path in sorted(a.gfx_dir.glob('*_s*.bin')) if a.gfx_dir.is_dir() else []:
            add_replacement(path, disc, files, out, table, reports, a.store)
        sides = add_sides(a.gfx_dir / 'side', disc, files, out, reports, table, a.store)
        add_glyphs(a.gfx_dir / 'font_glyphs.bin', disc, files, out, reports)
        add_raw_backup(a.gfx_dir / 'raw' / 'BACKUP.PAC', disc, files, out, reports)
    out.append('const struct wach_section wach_sections[] = {')
    out.extend(table or ['    {0u, 0u, 0, 0u},'])
    out.append('};')
    out.append('const roo_u32 wach_section_count = %du;' % len(table))
    out.append('const struct wach_side wach_sides[] = {')
    out.extend(sides or ['    {0u, 0u, 0u, 0u, 0u, 0},'])
    out.append('};')
    out.append('const roo_u32 wach_side_count = %du;' % len(sides))
    a.out.write_text('\n'.join(out) + '\n', encoding='ascii')
    summary = {'sections': len(table),
               'translated_records': sum(r['translated'] for r in reports),
               'kept_records': sum(r['kept'] for r in reports),
               'image_bytes': sum(r.get('image_bytes', 0) for r in reports),
               'max_decoded_new': max((r['decoded_new'] for r in reports), default=0),
               'warnings': sum(len(r['warnings']) for r in reports)}
    if a.report:
        a.report.write_text(json.dumps({'summary': summary, 'sections': reports}, indent=1, ensure_ascii=False) + '\n')
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
