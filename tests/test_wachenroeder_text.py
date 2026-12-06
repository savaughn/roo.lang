"""Glyph table, message serialisation and English layout for Wachenroeder."""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'games/wachenroeder/tools'))
import build_sections  # noqa: E402
import halfwidth  # noqa: E402
import wachfont  # noqa: E402
import wachmsg  # noqa: E402

GFX = ROOT / 'games/wachenroeder/gfx'


def need_gfx(*names):
    """Skip when generated graphics are absent: they are edited game data, not in Git
    (make them with the gfx/make_*.py scripts from your own disc)."""
    import unittest
    missing = [n for n in names if not (GFX / n).exists()]
    if missing:
        raise unittest.SkipTest('generated graphics not present: ' + ', '.join(missing))


def test_glyph_table_anchors():
    assert len(wachfont.TABLE) == wachfont.GLYPH_COUNT
    assert wachfont.TABLE[0] == '　'
    assert wachfont.TABLE[0x6c] == '０' and wachfont.TABLE[0x76] == 'Ａ' and wachfont.TABLE[0x90] == 'ａ'
    assert wachfont.TABLE[0xaa] == 'ぁ' and wachfont.TABLE[0xfd] == 'ァ'
    assert wachfont.TABLE[0x153] == '亜' and wachfont.TABLE[0xce7] == '腕'
    assert wachfont.TABLE[0xce9] == '…' and wachfont.TABLE[0xcec] is None


def test_text_tokens_offset_by_0x20():
    assert wachfont.char_to_code('a') == 0xb0
    assert wachfont.char_to_code('A') == 0x96
    assert wachfont.char_to_code(' ') == 0x20
    assert wachfont.code_to_char(0x25) == '・'
    assert wachfont.decode_tokens(wachfont.encode_text('Hi, "there"...')) == 'Ｈｉ，　“ｔｈｅｒｅ”…'
    assert wachfont.code_to_char(0x0006) is None


def test_section_roundtrip_and_rebuild():
    header = [0x012d, 0x0120, 0x016f] + [0] * 9
    body = [0x0000, 0x0b79, 0x095c, 0x0006, 0x0064, 0x0002, 0x0000, 0x0b79, 0x0001, 0x095c, 0x0004]
    offsets = [4 + 24 + 8, 4 + 24 + 8 + 12]
    data = struct.pack('>I', 28) + struct.pack('>12H', *header) + struct.pack('>2I', *offsets)
    data += struct.pack('>%dH' % len(body), *body)
    obj = wachmsg.parse_section(data)
    assert wachmsg.build_section(obj) == data
    assert obj['records'][0]['tail_cue'] == 0x64
    assert len(obj['records'][1]['pages']) == 2


def test_subtitle_split_divides_cue_and_keeps_terminator():
    rec = {'lead': 0, 'pages': [[[0x0b79]]], 'tail_cue': 101, 'terminator': 0x0004}
    pieces = build_sections.rebuild_subtitle(rec, 'one two three four five six seven eight nine ten')
    assert len(pieces) > 1
    cues = [w[-2] for w in pieces]
    assert sum(cues) == 101
    assert all(w[-1] == 0x0002 for w in pieces[:-1]) and pieces[-1][-1] == 0x0004
    for words in pieces:
        text_words = words[1:-3]  # drop lead, cue pair and terminator
        assert len([t for t in text_words if t >= 0x20]) <= build_sections.LINE_GLYPHS


def test_dialogue_layout_keeps_lead_cue_and_pages():
    rec = {'lead': 0x8009, 'pages': [[[0x0006, 0x007a, 0x0b79]]], 'tail_cue': None, 'terminator': 0x0003}
    words = build_sections.rebuild_dialogue(rec, 'a b c | d / e f')[0]
    assert words[:3] == [0x8009, 0x0006, 0x007a]
    assert words.count(0x0001) == 1 and words.count(0x0000) == 1
    assert words[-1] == 0x0003


def test_wrap_words_cuts_long_words():
    lines = build_sections.wrap_words('x' * 40 + ' y')
    assert all(len(l) <= 18 for l in lines) and lines[-1].endswith(' y') and len(lines) == 3


def test_subtitle_keeps_flag_word_separate_on_first_piece():
    rec = {'lead': 0x8000, 'pages': [[[0x0b79]]], 'tail_cue': None, 'terminator': 0x0004}
    pieces = build_sections.rebuild_subtitle(rec, 'The sunlight blocked by its huge dark wings.')
    first_pair = build_sections.PAIRS.cells[(wachfont.char_to_code('T'), wachfont.char_to_code('h'))]
    assert pieces[0][0] == 0x8000 and pieces[0][1] == first_pair + wachfont.CODE_OFFSET
    assert all(p[0] == 0x0000 for p in pieces[1:])


def test_subtitle_uses_half_width_pairs_and_balances_lines():
    rec = {'lead': 0, 'pages': [[[0x0b79]]], 'tail_cue': 90, 'terminator': 0x0004}
    text = 'Then, as quickly as he appeared, he vanished.'
    pieces = build_sections.rebuild_subtitle(rec, text)
    assert len(pieces) == 2  # 44 letters: two lines of 36, not three of 18
    assert build_sections.balanced_lines(text, 36) == ['Then, as quickly as he', 'appeared, he vanished.']
    for words in pieces:
        cells = words[1:-3]
        assert len(cells) <= build_sections.LINE_GLYPHS
        assert all(halfwidth.TOP_CELL - halfwidth.MAX_PAIRS <= c - wachfont.CODE_OFFSET < halfwidth.TOP_CELL
                   for c in cells)
    assert [w[-2] for w in pieces] == [45, 45]


def test_pair_table_reuses_cells_and_pads_odd_lines():
    table = halfwidth.PairTable()
    a = table.encode('abab')
    assert a[0] == a[1] and len(table.cells) == 1
    b = table.encode('abc')
    assert b[0] == a[0] and len(b) == 2 and (wachfont.char_to_code('c'), halfwidth.SPACE) in table.cells
    assert table.first_cell() == halfwidth.TOP_CELL - 2


def test_pair_glyph_halves_come_from_each_letter():
    font = bytearray(32 * wachfont.GLYPH_COUNT)
    x = wachfont.char_to_code('x') - wachfont.CODE_OFFSET
    font[x * 32:x * 32 + 32] = b'\xff\xff' * 16  # a solid 16x16 block
    glyph = halfwidth.pair_glyph(bytes(font), wachfont.char_to_code('x'), halfwidth.SPACE)
    rows = [int.from_bytes(glyph[2 * r:2 * r + 2], 'big') for r in range(16)]
    assert all(r == 0b0111111100000000 for r in rows)  # squeezed to 7 px, left half only


def test_pair_cells_must_not_clash_with_other_text():
    saved = dict(build_sections.PAIRS.cells), set(build_sections.EMITTED)
    try:
        build_sections.PAIRS.encode('zz')
        build_sections.EMITTED.add(build_sections.PAIRS.first_cell())
        try:
            build_sections.check_pair_cells()
        except SystemExit:
            pass
        else:
            raise AssertionError('clash not detected')
    finally:
        build_sections.PAIRS.cells, build_sections.EMITTED = saved[0], saved[1]


def test_flagged_glyph_marker_in_reference_is_decoded():
    row = {'en': '', 'en_ref': '<80a9>he sunlight | blocked', 'en_ref_status': 'aligned'}
    text, source = build_sections.english_for(row)
    assert source == 'en_ref' and wachfont.decode_tokens(wachfont.encode_text(text)).startswith('Ｔｈｅ')


def test_hyphen_and_dashes_encode():
    assert wachfont.decode_tokens(wachfont.encode_text('non-stop')) == 'ｎｏｎ−ｓｔｏｐ'
    assert wachfont.encode_text('—') == [wachfont.char_to_code('―')]


def test_menu_layout_is_verbatim_with_padding_and_markers():
    rec = {'lead': 0x0000, 'tail_cue': None, 'terminator': 0x0002}
    words = build_sections.rebuild_menu(rec, 'New Save   | <0006 0010>OK / x')[0]
    space = wachfont.char_to_code(' ')
    assert words[0] == 0x0000 and words[-1] == 0x0002
    # ' | ' consumes one space on each side, so 'New Save   ' keeps two pads
    assert words[1:9] == wachfont.encode_text('New Save', smart_quotes=False)
    assert words[9:11] == [space, space]
    assert words[11] == 0x0000 and words[12:14] == [0x0006, 0x0010]
    assert 0x0001 in words


def test_dialogue_pages_hold_two_lines():
    rec = {'lead': 0x8001, 'pages': [[[0x0b79]]], 'tail_cue': None, 'terminator': 0x0003}
    words = build_sections.rebuild_dialogue(rec, ' '.join(['one two three four five six seven eight nine ten'] * 3))[0]
    pages, lines = 1, 1
    for w in words:
        if w == 0x0001:
            pages, lines = pages + 1, 1
        elif w == 0x0000 and words.index(w) > 0:
            lines += 1
            assert lines <= build_sections.DIALOGUE_LINES
    assert pages >= 2


def test_speaker_slots_become_english_and_keep_size():
    sw = 12
    header = [0x0b79] * 4 + [0] * 8 + [0x095c] * 3 + [0] * 9 + [0x095c] + [0] * 11
    original = {'header_words': header, 'slot_words': sw}
    section = {'slots': [{'index': 0, 'jp': 'x', 'en': ''}, {'index': 1, 'jp': 'y', 'en': 'Sis'},
                         {'index': 2, 'jp': 'z', 'en': ''}],
               'en_ref_slots': ['Lucian:', 'Sister:', 'Assassin Squad:']}
    report = {'warnings': []}
    words = build_sections.rebuild_header(original, section, report)
    assert len(words) == len(header)
    assert words[:sw] == wachfont.encode_text('Lucian') + [0] * 6
    assert words[sw:2 * sw] == wachfont.encode_text('Sis') + [0] * 9
    assert words[2 * sw:] == wachfont.encode_text('Assassins') + [0] * 3
    assert not report['warnings']


def test_shop_ignores_placeholder_reference_and_checks_width():
    row = {'en': '', 'en_ref': 'SHOPDATA-0000-3', 'en_ref_status': 'aligned'}
    assert build_sections.english_shop(row) == ('', None)
    rec = {'lead': 0, 'pages': [[[0x0b79] * 5]], 'tail_cue': None, 'terminator': 0x0002}
    words = build_sections.rebuild_shop(rec, 'Trader | Welcome!')[0]
    assert words[0] == 0 and words[-1] == 0x0002 and words.count(0x0000) == 2
    try:
        build_sections.rebuild_shop(rec, 'This line is too long')
    except KeyError:
        pass
    else:
        raise AssertionError('wide shop line accepted')


def test_menu_uses_only_en_and_exact_widths():
    assert build_sections.english_verbatim({'en': '', 'en_ref': 'Cursor determination',
                                            'en_ref_status': 'aligned'}) == ('', None)
    rec = {'lead': 0, 'pages': [[[0x0b79] * 5, [0x0b79] * 3]], 'tail_cue': None, 'terminator': 0x0002}
    words = build_sections.rebuild_menu_fixed(rec, 'Stats | Yes')[0]
    assert build_sections.line_widths(words) == [[5, 3]]
    try:
        build_sections.rebuild_menu_fixed(rec, 'Status | Yes')
    except KeyError:
        pass
    else:
        raise AssertionError('over-wide menu line accepted')


def test_map_dialogue_wraps_at_fourteen():
    rec = {'lead': 0x0001, 'pages': [[[0x0b79]]], 'tail_cue': None, 'terminator': 0x0002}
    text = "That's good. I'm gonna make a fortune off this one, just you wait and see."
    words = build_sections.rebuild_dialogue(rec, text, build_sections.MAP_LETTERS)[0]
    for page in build_sections.line_widths(words):
        assert all(n <= 14 for n in page) and len(page) <= 2  # cells: 28 half-width letters
    assert build_sections.PAIRS.decode(words[1:-1]).replace('\u3000', ' ').startswith('Ｔｈａｔ’ｓ')


def test_two_cell_shop_labels_use_generated_glyphs():
    need_gfx('font_glyphs.bin')
    import json
    gfx = ROOT / 'games/wachenroeder/gfx'
    meta = json.loads((gfx / 'font_glyphs.json').read_text(encoding='utf-8'))
    assert len((gfx / 'font_glyphs.bin').read_bytes()) == 32 * 2 * len(meta['words'])
    assert 0xcec <= meta['first_glyph'] and meta['first_glyph'] + 2 * len(meta['words']) <= wachfont.GLYPH_COUNT
    tokens = {w['jp']: [int(t, 16) for t in w['tokens']] for w in meta['words']}
    shop_path = ROOT / 'games/wachenroeder/text/SHOPDATA.json'
    if not shop_path.exists():
        import unittest
        raise unittest.SkipTest('script files not exported (not in Git)')
    shop = json.loads(shop_path.read_text(encoding='utf-8'))
    en = next(r['en'] for r in shop['sections'][0]['records'] if r['jp'] == '購入\u3000売却')
    rec = {'lead': 0, 'pages': [[[0x0b79] * 5]], 'tail_cue': None, 'terminator': 0x0002}
    words = build_sections.rebuild_shop(rec, en)[0]
    assert words[1:6] == tokens['購入'] + [wachfont.char_to_code(' ')] + tokens['売却']


def test_dialogue_keeps_mid_record_voice_cues_on_new_pages():
    # EVTTK04 s1 #0: lead, voice 012d, two lines, page break, voice 012e, three lines
    jp = [0x0b79] * 4
    rec = {'lead': 0x0016, 'pages': [[[0x0006, 0x012d] + jp, jp], [[0x0006, 0x012e] + jp, jp, jp]],
           'tail_cue': None, 'terminator': 0x0003}
    text = ('Here is a hidden room that my friends and I sometimes use. '
            "It's hard to be discovered here so you can go ahead and rest awhile.")
    words = build_sections.rebuild_dialogue(rec, text)[0]
    assert words[:3] == [0x0016, 0x0006, 0x012d] and words[-1] == 0x0003
    k = words.index(0x012e)
    assert words[k - 2:k] == [0x0001, 0x0006]  # second clip starts its own page
    second = build_sections.PAIRS.decode(words[k + 1:-1])
    assert second.startswith('Ｉｔ’ｓ')


def test_split_for_segments_uses_sentences_and_words():
    assert build_sections.split_for_segments('One. Two three. Four!', [1, 1]) == ['One. Two three.', 'Four!']
    assert build_sections.split_for_segments('just three words', [1, 1, 1]) == ['just', 'three', 'words']
    assert build_sections.split_for_segments('two words', [1, 1, 1]) is None


def test_speaker_lines_leave_room_for_portrait_and_arrow():
    text = ' '.join(['Hey you! Your face is unfamiliar to me. Where ya from?'] * 2)
    speaker = {'lead': 0x8009, 'pages': [[[0x0b79]]], 'tail_cue': None, 'terminator': 0x0003}
    plain = dict(speaker, lead=0x0000)
    for rec, cells in ((speaker, build_sections.SPEAKER_GLYPHS), (plain, build_sections.LINE_GLYPHS)):
        widths = [n for page in build_sections.line_widths(build_sections.rebuild_dialogue(rec, text)[0]) for n in page]
        assert max(widths) <= cells and max(widths) > cells - 3


def test_backup_warning_screens_keep_file_layout():
    need_gfx('raw/BACKUP.PAC')
    import struct
    data = (ROOT / 'games/wachenroeder/gfx/raw/BACKUP.PAC').read_bytes()
    assert len(data) == 49388  # original BACKUP.PAC length
    offsets = struct.unpack('>3I', data[:12])
    assert offsets == (0x0c, 0x42ac, 0x894c)  # the original section table
    for off in offsets:  # each raw scene still starts with its char offset (0x20)
        assert struct.unpack('>I', data[off:off + 4])[0] == 0x20


def test_save_header_cells_fit_their_units():
    need_gfx('BUP_DATA_s3.bin')
    sys.path.insert(0, str(ROOT / 'games/wachenroeder/gfx'))
    import make_bup
    data = (ROOT / 'games/wachenroeder/gfx/BUP_DATA_s3.bin').read_bytes()
    assert len(data) == 32800  # original decoded length of BUP_DATA.PAC section 3
    assert struct.unpack('>I', data[:4])[0] == make_bup.SCENE_CHARS
    small = bytearray(16 * 128)  # a block glyph for every letter checks the width rule
    for c in range(0x20, 0x80):
        small[c * 16:c * 16 + 8] = b'\x7c' * 8  # ink in columns 1-5
    for units, x0, text in make_bup.HEADER:
        width = 16 * len(units) - x0
        bm = make_bup.small_strip(bytes(small), text, width)
        assert not bm[:, -2:].any(), text
    for line in make_bup.REVIEW_LINES:  # every reviewed unit is an even (whole) cell
        assert all(u % 2 == 0 and u * 128 + 256 <= 0x7600 for u in line)


def test_equipment_names_in_tall_font_tables():
    need_gfx('SHOPDATA_s2.bin', 'STDAT_s1.bin', 'MM01_s7.bin')
    sys.path.insert(0, str(ROOT / 'games/wachenroeder/gfx'))
    import make_equip
    gfx = ROOT / 'games/wachenroeder/gfx'
    for name, start, count in (('SHOPDATA_s2.bin', 0xa8, 38), ('STDAT_s1.bin', 0x30b4, 38)):
        data = (gfx / name).read_bytes()
        pos = start
        for _ in range(count):  # width word, then that many codes: English capitals only
            w = struct.unpack_from('>H', data, pos)[0]
            text = make_equip.decode(struct.unpack_from('>%dH' % w, data, pos + 2))
            assert 9 <= w <= 13 and text and all(c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ー' for c in text), (name, text)
            pos += 2 + 2 * w
    mm = (gfx / 'MM01_s7.bin').read_bytes()
    for k in range(1, 39):
        text = make_equip.decode(struct.unpack_from('>13H', mm, make_equip.MM_START + 26 * k))
        assert 0 < len(text) <= make_equip.MM_CAP and not any('ァ' <= c <= 'ヴ' for c in text), text
    for jp, en in make_equip.NAMES:
        assert all(make_equip.encode(e) for e in en)
