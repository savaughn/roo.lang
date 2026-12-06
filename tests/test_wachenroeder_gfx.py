"""Wachenroeder graphics tests. Disc-data tests need WACH_ORIG=<extracted disc dir>
(default: a local copy outside the repository) and are skipped when it is missing."""
import os
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'games' / 'wachenroeder' / 'tools'))
import wachgfx  # noqa: E402
import wachpac  # noqa: E402

ORIG = Path(os.environ.get('WACH_ORIG', ROOT / 'build' / 'wachenroeder' / 'orig'))  # extracted original disc files
GFX = ROOT / 'games' / 'wachenroeder' / 'gfx'
need = pytest.mark.skipif(not ORIG.is_dir(), reason='extracted disc files not found')


def pac_sec(name, i):
    return wachpac.unpack_ex((ORIG / name).read_bytes())[i][1]


def ps_sec(name):
    return wachpac.decode_stream_ex((ORIG / name).read_bytes())[0]


@need
@pytest.mark.parametrize('n', range(1, 15))
def test_img8_roundtrip(n):
    d = pac_sec('WB_%02d.PAC' % n, 1)
    img, meta = wachgfx.decode_img8(d)
    assert img.size == (208, 32)
    assert wachgfx.encode_img8(meta['indices'], meta) == d


@need
@pytest.mark.parametrize('src', [('RAND00.PAC', 0), ('RAND00.PAC', 1), ('SENG00.PAC', 1),
                                 'OP_02.PS', 'INTR_00.PS'])
def test_scene_roundtrip(src):
    d = ps_sec(src) if isinstance(src, str) else pac_sec(*src)
    img, meta = wachgfx.decode_scene(d)
    assert img.size == (320, 224)
    assert wachgfx.encode_scene(meta) == d
    full, _ = wachgfx.decode_scene(d, visible=False)
    assert full.size == (512, 512)


@need
def test_banners_written_and_valid():
    for n in range(1, 15):
        p = GFX / ('WB_%02d_s1.bin' % n)
        if not p.exists():
            pytest.skip('banners not generated')
        orig = pac_sec('WB_%02d.PAC' % n, 1)
        new = p.read_bytes()
        assert len(new) == len(orig) and new[:520] == orig[:520]
        assert new[520:] != orig[520:]


def test_draw_label_keeps_palette_and_erases():
    pal = [(i, i, i) for i in range(256)]
    base = np.full((32, 100), 40, np.uint8)
    base[10:20, 20:60] = 250  # old "lettering"
    out = wachgfx.draw_label(base, pal, 'Hi', (4, 4, 96, 28),
                             '/System/Library/Fonts/Supplemental/Georgia Bold.ttf', 14, 255, 0,
                             lum_thresh=170, grow=2)
    assert out.shape == base.shape and out.dtype == np.uint8
    assert (out == 255).any() and (out == 0).any()
    # corners far from the text stay untouched
    assert (out[:3] == base[:3]).all()


# ---------------------------------------------------------------- scene editing
def _orig_scene(fname, sec):
    if fname.endswith('.PS'):
        return ps_sec(fname)
    return pac_sec(fname, sec)


def _scene_outputs():
    import re
    outs = []
    for p in sorted(GFX.glob('*_s[0-9].bin')):
        m = re.match(r'(SENG\d+|RAND\d+|OP_\d+|INTR_\d+)_s(\d)\.bin$', p.name)
        if m:
            name, sec = m.group(1), int(m.group(2))
            fname = name + ('.PS' if name.startswith(('OP_', 'INTR_')) else '.PAC')
            outs.append((p, fname, sec))
    return outs


@need
def test_scene_outputs_same_size_header_palette_and_char_limit():
    import struct
    outs = _scene_outputs()
    if not outs:
        pytest.skip('scene outputs not generated')
    assert len(outs) >= 1 + 30 + 30 + 1 + 10
    for p, fname, sec in outs:
        new = p.read_bytes()
        orig = _orig_scene(fname, sec)
        assert len(new) <= len(orig) and len(new) == len(orig), p.name
        h0, h1 = struct.unpack_from('>8I', orig), struct.unpack_from('>8I', new)
        assert h0 == h1, p.name
        pal = h0[2]
        assert new[pal:pal + 512] == orig[pal:pal + 512], p.name  # palette untouched
        img, meta = wachgfx.decode_scene(new)
        assert wachgfx.encode_scene(meta) == new
        # every PN char number must stay inside the original char block
        unit = 1 if meta['bpp'] == 4 else 2
        nslots = h0[3] // (128 * unit)
        assert max(e & 0x3FF for e in meta['pn']) // unit < nslots, p.name
        # 4bpp: every non-transparent pixel resolves inside its own bank (decode never fails)
        assert img.size == (320, 224)


@need
def test_intr_07_and_09_identical():
    a, b = GFX / 'INTR_07_s0.bin', GFX / 'INTR_09_s0.bin'
    if not (a.exists() and b.exists()):
        pytest.skip('not generated')
    assert a.read_bytes() == b.read_bytes()


def test_edit_scene_synthetic_reuses_slots_and_dedupes():
    import struct
    # tiny 4bpp scene: 8 slots, a text cell (slot 1) and blanks
    pal = [(i * 16, i * 16, i * 16) for i in range(16)] + [(0, 0, 0)] * 240
    chars = bytearray(8 * 128)
    for i in range(128):
        chars[128 + i] = 0x11  # slot 1: solid colour 1
    pn = [0] * 1024
    pn[0] = 1
    palraw = b''.join(struct.pack('>H', 0) if i == 0 else struct.pack('>H', ((i & 31) << 10) | ((i & 31) << 5) | (i & 31))
                      for i in range(256))
    hdr = (0x20, 0x20 + len(chars), 0x20 + len(chars) + 0x800, len(chars), 0x800, 0x200, 0x80000000, 0x10000)
    data = struct.pack('>8I', *hdr) + bytes(chars) + struct.pack('>1024H', *pn) + palraw
    # header pnOff points past chars in this layout
    img, meta = wachgfx.decode_scene(data)
    plane = wachgfx.scene_indexed(meta)
    plane[0:16, 0:16] = 0                      # erase cell 0 -> blank (dedupes with slot 0)
    plane[16:32, 16:32] = 5                    # new solid cell
    plane[16:32, 32:48] = 5                    # same cell again: one new char for both
    out, info = wachgfx.edit_scene(meta, plane)
    assert len(out) == len(data)
    assert info['new_chars'] == 1
    _, m2 = wachgfx.decode_scene(out)
    assert m2['abs'][16, 16] == 5 and m2['abs'][0, 0] == 0
    assert (m2['pn'][33] & 0x3FF) == (m2['pn'][34] & 0x3FF)


def test_edit_scene_refuses_to_grow():
    import struct
    pal = [(i * 16, i * 16, i * 16) for i in range(16)] + [(0, 0, 0)] * 240
    chars = bytes(2 * 128)  # 2 slots only
    palraw = bytes(512)
    hdr = (0x20, 0x20 + len(chars), 0x20 + len(chars) + 0x800, len(chars), 0x800, 0x200, 0x80000000, 0x10000)
    data = struct.pack('>8I', *hdr) + chars + struct.pack('>1024H', *([0] * 1024)) + palraw
    _, meta = wachgfx.decode_scene(data)
    plane = wachgfx.scene_indexed(meta)
    rng = np.random.default_rng(0)
    for k in range(4):
        plane[0:16, k * 16:k * 16 + 16] = rng.integers(0, 16, (16, 16))
    with pytest.raises(wachgfx.SceneFitError):
        wachgfx.edit_scene(meta, plane)


# ---------------------------------------------------------------- label sprite sheets
SIDE = GFX / 'side'


@need
@pytest.mark.parametrize('name,fname', [('MEM', 'MEM01.PAC'), ('MM', 'MM01.PS')])
def test_label_sheet_layout_table_palette_and_only_labels_differ(name, fname):
    p = SIDE / ('%s_s1.bin' % name)
    if not p.exists():
        pytest.skip('labels not generated')
    new = p.read_bytes()
    orig = wachpac.unpack_ex((ORIG / fname).read_bytes())[1][1]
    assert len(new) == len(orig)
    a, b = wachgfx.parse_sprite_sheet(orig), wachgfx.parse_sprite_sheet(new)
    assert a['offs'] == b['offs'] and new[:a['offs'][0]] == orig[:a['offs'][0]]
    assert a['slots'][1] == b['slots'][1] and a['slots'][2] == b['slots'][2]  # table, palette bytes
    assert a['table'] == b['table'] and a['palette_raw'] == b['palette_raw']
    assert len(a['pool']) == len(b['pool'])
    allowed = np.zeros(len(a['pool']), bool)
    for i in range(14, 26):
        off, w, h, bpp = wachgfx.sprite_location(a, i)
        assert bpp == 4
        allowed[off:off + w * h // 2] = True
    diff = np.frombuffer(bytes(a['pool']), np.uint8) != np.frombuffer(bytes(b['pool']), np.uint8)
    assert diff.any() and not (diff & ~allowed).any()
    # nibbles stay within the original labels' vocabulary
    for i in range(14, 26):
        used = set(np.unique(wachgfx.get_sprite(b, i)).tolist())
        assert used <= ({0, 1} if i < 24 else {0, 11, 15}), i
    # stream must fit its slot and be followed by zero padding only
    s0 = b['slots'][0]
    out, consumed, n = wachpac.decode_stream_ex(s0)
    assert out == bytes(b['pool']) and not any(s0[n + 3:])
