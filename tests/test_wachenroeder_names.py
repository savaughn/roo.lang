"""Wachenroeder unit-name tables (PSEL s6, STDAT s1, MM*.PS s8). Disc-data tests need WACH_ORIG=<extracted
disc dir> (default: a local copy outside the repository) and are skipped when it is missing."""
import hashlib
import os
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'games' / 'wachenroeder' / 'tools'))
import wachpac  # noqa: E402

ORIG = Path(os.environ.get('WACH_ORIG', ROOT / 'build' / 'wachenroeder' / 'orig'))  # extracted original disc files
GFX = ROOT / 'games' / 'wachenroeder' / 'gfx'
need = pytest.mark.skipif(not ORIG.is_dir(), reason='extracted disc files not found')

# blank, digits 0-9, A-Z, dot, dash, ?, !
ALLOWED = set(range(0, 37)) | {0x2f, 0x30, 0x31, 0x32}
PSEL_HEADERS = [0x4fa, 0x848, 0xb90, 0xed8, 0x1220, 0x1570, 0x18c8, 0x1c0c, 0x1f58, 0x22b0, 0x2600, 0x2944,
                0x2c90, 0x2fe0]
MM_SHORT, MM_NSHORT, MM_REC0, MM_STRIDE, MM_NREC = 11, 46, 0x1fa, 55, 46
MM_FIELDS = [('name', 0, 16, 14), ('weapon', 16, 13, 12), ('attack1', 29, 13, 13), ('attack2', 42, 13, 13)]


def section(name, i):
    return wachpac.unpack_ex((ORIG / name).read_bytes())[i][1]


def psel_strings(d, base):
    """[(header_pos, len, first_code_pos)] for the 14 x 4 strings."""
    out = []
    for p in PSEL_HEADERS:
        pos = p + base
        for _ in range(4):
            ln = struct.unpack_from('>H', d, pos)[0]
            out.append((pos, ln, pos + 6))
            pos += 6 + 2 * ln
    return out


def mm_fields(d):
    """[(offset, width, kind, max_chars)] of every text field that actually holds a string."""
    spans = [(i * MM_SHORT, MM_SHORT, 'short', MM_SHORT) for i in range(MM_NSHORT)]
    for r in range(MM_NREC):
        for kind, off, w, cap in MM_FIELDS:
            spans.append((MM_REC0 + r * MM_STRIDE + off, w, kind, cap))
    keep = []
    for off, w, kind, cap in spans:
        s = d[off:off + w].strip(b'\0')
        if s and set(s) != {0x30}:        # blank and dash-filler fields are not strings
            keep.append((off, w, kind, cap))
    return keep


def diff_positions(a, b):
    return {i for i in range(len(a)) if a[i] != b[i]}


@need
@pytest.mark.parametrize('pac,idx,out,base', [('PSEL.PAC', 6, 'PSEL_s6.bin', 0), ('STDAT.PAC', 1, 'STDAT_s1.bin', -0x4e8)])
def test_psel_stdat(pac, idx, out, base):
    p = GFX / out
    if not p.exists():
        pytest.skip('names not generated')
    orig, new = section(pac, idx), p.read_bytes()
    assert len(new) == len(orig)
    strings = psel_strings(orig, base)
    assert len(strings) == 56
    allowed_pos = set()
    for hdr, ln, first in strings:
        assert new[hdr:hdr + 6] == orig[hdr:hdr + 6]                      # header and length unchanged
        words = struct.unpack_from('>%dH' % ln, new, first)
        assert all(w in ALLOWED for w in words), (hex(first), words)
        assert len(words) == ln and words[0] != 0                        # left-aligned, non-empty
        allowed_pos.update(range(first, first + 2 * ln))
    if pac == 'STDAT.PAC':  # the equipment-name table (gfx/make_equip.py): code words only
        pos = 0x30b4
        for _ in range(38):
            w = struct.unpack_from('>H', orig, pos)[0]
            assert struct.unpack_from('>H', new, pos)[0] == w
            allowed_pos.update(range(pos + 2, pos + 2 + 2 * w))
            pos += 2 + 2 * w
    changed = diff_positions(orig, new)
    assert changed and changed <= allowed_pos                            # nothing outside string code words
    # high bytes of every string word stay zero
    for hdr, ln, first in strings:
        assert all(new[first + 2 * i] == 0 for i in range(ln))


@need
def test_psel_stdat_same_english():
    a, b = GFX / 'PSEL_s6.bin', GFX / 'STDAT_s1.bin'
    if not (a.exists() and b.exists()):
        pytest.skip('names not generated')
    pa, sa = a.read_bytes(), b.read_bytes()
    for (_, ln, f1), (_, ln2, f2) in zip(psel_strings(pa, 0), psel_strings(sa, -0x4e8)):
        assert ln == ln2 and pa[f1:f1 + 2 * ln] == sa[f2:f2 + 2 * ln]


@need
def test_mm_s8_identical_across_files_and_translated():
    p = GFX / 'MM01_s8.bin'
    if not p.exists():
        pytest.skip('names not generated')
    secs = {hashlib.md5(section('MM%02d.PS' % n, 8)).hexdigest() for n in range(1, 32)}
    assert len(secs) == 1                                                # one output covers all 31 files
    orig, new = section('MM01.PS', 8), p.read_bytes()
    assert len(new) == len(orig) == 5268
    fields = mm_fields(orig)
    assert len(fields) == 170
    allowed_pos = set()
    for off, w, kind, cap in fields:
        f = new[off:off + w]
        assert set(f) <= ALLOWED, (hex(off), f.hex())
        s = f.strip(b'\0')
        assert s and len(s) <= cap, (hex(off), len(s))
        if kind == 'short':                                              # right aligned in the 11 byte slot
            assert f[-1] != 0 and f.lstrip(b'\0') == f[w - len(s):]
        else:                                                            # left aligned, blank padded
            assert f[0] != 0 and f.rstrip(b'\0') == f[:len(s)]
        allowed_pos.update(range(off, off + w))
    changed = diff_positions(orig, new)
    assert changed and changed <= allowed_pos                            # fillers, blanks, image data untouched
    assert new[0xbdc:] == orig[0xbdc:]


@need
@pytest.mark.parametrize('name', ['PSEL_s6.bin', 'STDAT_s1.bin', 'MM01_s8.bin'])
def test_outputs_reencode(name):
    p = GFX / name
    if not p.exists():
        pytest.skip('names not generated')
    d = p.read_bytes()
    assert wachpac.decode_stream(wachpac.encode_stream(d)) == d
