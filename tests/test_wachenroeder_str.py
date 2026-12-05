"""Offset-table string sections (wachstr) and the extra-section exporter."""
import json
import os
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'games/wachenroeder/tools'))
import export_extra  # noqa: E402
import wachfont  # noqa: E402
import wachstr  # noqa: E402

_SCRATCH = str(ROOT / 'build' / 'wachenroeder')  # extracted original and patched disc files
ORIG = Path(os.environ.get('WACH_ORIG_DIR', _SCRATCH + '/orig'))
PATCHED = Path(os.environ.get('WACH_PATCHED_DIR', _SCRATCH + '/patched'))
needs_disc = pytest.mark.skipif(not (ORIG / 'MES_TLE.PS').exists(), reason='original disc files not extracted')


def _build(strings):
    return wachstr.build_strings({'strings': strings})


def test_build_parse_synthetic():
    strings = [[0, 0x20, 0x21, 4], [0, 0x22, 6, 0x0004, 4], [0, 4]]
    data = _build(strings)
    assert struct.unpack_from('>3I', data) == (12, 20, 30)
    assert wachstr.parse_strings(data)['strings'] == strings
    assert _build(wachstr.parse_strings(data)['strings']) == data


def test_single_string_table_is_one_entry():
    data = _build([[0, 0x20, 0x20, 4]])
    assert data[:4] == b'\x00\x00\x00\x04'
    assert len(wachstr.parse_strings(data)['strings']) == 1


@pytest.mark.parametrize('data', [
    b'', b'\x00\x00\x00\x08\x00\x00\x00\x04\x00\x00\x00\x04',   # offsets not increasing
    b'\x00\x00\x00\x06\x00\x00\x00\x04',                          # first offset not a multiple of 4
    b'\x00\x00\x00\x04\x00\x00\x00',                              # odd length
    b'\x00\x00\x00\x00\x00\x00\x00\x00',                          # first offset 0
])
def test_rejects_non_string_sections(data):
    with pytest.raises(wachstr.StrFormatError):
        wachstr.parse_strings(data)


def test_terminator_check():
    assert wachstr.check_terminated([0, 0x20, 4])
    assert wachstr.check_terminated([0, 6, 4, 4])        # 0004 is a cue parameter
    assert not wachstr.check_terminated([0, 0x20, 2])
    assert not wachstr.check_terminated([0, 4, 0x20, 4])  # inner terminator
    assert not wachstr.is_strings_section(b'\x00' * 8)


def test_render_original_and_patched():
    toks = wachfont.encode_text('Ab') + [0, 0x43, 1, 6, 0x64]
    assert export_extra.render(toks, True) == 'Ab | ... / <0006 0064>'
    assert export_extra.render([0x0b79, 0x20]) == wachfont.code_to_char(0x0b79) + '　'
    assert export_extra.render([0x011e], True) == '<011e>'   # katakana stays a marker in patch text


@needs_disc
def test_original_sections_roundtrip_exactly():
    counts, failures = wachstr.roundtrip([str(ORIG)])
    assert failures == []
    assert counts['message'] == 48        # MEM s5 x16, MM s5 x31, MES_TLE
    assert counts['strings'] == 157       # s2/s9/s10 x47 + MEM s11 x16
    assert counts['binary'] == 31         # MM s11 is map data, not strings


@needs_disc
def test_every_string_is_terminated_by_0004():
    n = 0
    for name, sec, kind, data in wachstr.iter_sections([str(ORIG)]):
        if kind != 'strings':
            continue
        obj = wachstr.parse_strings(data)
        assert obj['strings'][0][0] == 0, (name, sec)
        assert all(wachstr.check_terminated(s) for s in obj['strings']), (name, sec)
        n += len(obj['strings'])
    assert n > 0


@needs_disc
@pytest.mark.skipif(not (PATCHED / 'MES_TLE.PS').exists(), reason='patched files not available')
def test_export_unique_sections(tmp_path):
    assert export_extra.main(['--orig-dir', str(ORIG), '--patched-dir', str(PATCHED), '--out', str(tmp_path)]) == 0
    index = json.loads((tmp_path / 'INDEX.json').read_text(encoding='utf-8'))
    tot = index['totals']
    assert tot['unique_sections'] == len(index['sections']) == len(list(tmp_path.glob('*_s*.json')))
    assert tot['message'] + tot['strings'] == tot['unique_sections']
    seen = set()
    for s in index['sections']:
        doc = json.loads((tmp_path / s['json']).read_text(encoding='utf-8'))
        assert doc['format'] in ('message', 'strings')
        assert doc['files'][0] == {'file': doc['file'], 'section': doc['section']}
        for f in doc['files']:
            key = (f['file'], f['section'])
            assert key not in seen        # each (file, section) belongs to one unique export
            seen.add(key)
        for i, r in enumerate(doc['records']):
            assert r['index'] == i and r['en'] == ''
            words = [int(t, 16) for t in r['tokens']]
            assert r['lead'] == '%04x' % words[0] and r['terminator'] == '%04x' % words[-1]
        assert len(doc['records']) == s['strings']
        if doc['en_ref_status'] == 'unaligned':
            assert 'en_ref_strings' in doc
    # 16 MEM + 31 MM files carry s2, s9, s10, s5 each, MEM s11, MES_TLE; 31 MM s11 are skipped
    assert len(seen) == 48 + 157
    assert len(index['skipped_binary']) == 31
