#!/usr/bin/env python3
"""English equipment names in the tall 8x16 font (shop list, status, field).

The 38 equipment names (1-3 Limit Motor ... UD-Hexenhaus) are stored three
times in the tall font's code words (code = small-font glyph - 0x80: 0 blank,
1-10 digits, 11-36 A-Z, 0x2f dot, 0x30 dash, katakana from 0x33; no lowercase):
  SHOPDATA.PAC s2 at 0xa8 and STDAT.PAC s1 at 0x30b4: 38 strings, each a
      width word then `width` codes, blank padded (widths 10-13). A pointer
      table after them (SHOPDATA 0x486) addresses the strings, so widths and
      offsets stay as they are. The shop's item list draws these (seen in the
      emulator, draft-25, save point 27's black market).
  MM01-31.PS s7 (byte-identical) at 0x1a40: 39 fixed fields of 13 words, the
      first a dash row, left aligned, blank padded. English is held to 12
      glyphs here (the widest Japanese name in the column) and to the shop
      field's width, so an item has the same English in all three tables
      (items 23-24 say Lqd here and Gel in the shop, as the Japanese does).
The English follows the full-width names already used in MM s10 (text/extra/
MM01_s10.json), in capitals. STDAT s1 also holds the unit-name tables written
by make_names.py; this script patches gfx/STDAT_s1.bin in place and only the
equipment table changes.

usage: python3 -I make_equip.py CUE GFX_DIR
writes GFX_DIR/SHOPDATA_s2.bin and GFX_DIR/MM01_s7.bin, updates GFX_DIR/STDAT_s1.bin.
"""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tools'))
sys.path.insert(0, str(HERE.parents[2] / 'tools'))
import wachpac  # noqa: E402
from saturn_disc import Disc  # noqa: E402

KATA = ('ァアィイゥウェエォオカガキギクグケゲコゴサザシジスズセゼソゾタダチヂッツヅテデトドナニヌネノハバパヒビピフブプヘベペホボポ'
        'マミムメモャヤュユョヨラリルレロヮワヰヱヲンヴ')
# (Japanese as decoded, English candidates longest first)
NAMES = [
    ('1ー3リミットモートア', ['1-3 LIMIT MOTOR', '1-3 LMT MOTOR', '1-3 LMTMOTOR', '1-3 LMT MTR']),
    ('2ー4リミットモートア', ['2-4 LIMIT MOTOR', '2-4 LMT MOTOR', '2-4 LMTMOTOR', '2-4 LMT MTR']),
    ('3ー5リミットモートア', ['3-5 LIMIT MOTOR', '3-5 LMT MOTOR', '3-5 LMTMOTOR', '3-5 LMT MTR']),
    ('アクセルギアクラッヘン', ['AG KRACHEN']),
    ('アクセルギアヴァレン', ['AG WALLEN']),
    ('アクセルギアヘーヒスト', ['AG HOECHST']),
    ('パワーセレクターロー', ['POWERSEL LOW', 'PWRSEL LOW']),
    ('パワーセレクターミッド', ['POWERSEL MID', 'PWRSEL MID']),
    ('パワーセレクターハイ', ['POWERSEL HI', 'PWRSEL HI']),
    ('ジェネレータコケット', ['GEN KOKETT']),
    ('ジェネレータシェーン', ['GEN SCHOEN']),
    ('ジェネレータヴィトヴェ', ['GEN WITWE']),
    ('バイオブースターAT', ['BIOBOOST AT']),
    ('バイオブースターDF', ['BIOBOOST DF']),
    ('バイオブースターATX', ['BIOBOOST ATX']),
    ('バイオブースターDFX', ['BIOBOOST DFX']),
    ('リュフテンラジエーター', ['RAD LUEFTEN']),
    ('ツヴァングラジエーター', ['RAD ZWANG']),
    ('キューレンクーラー', ['COOL KUEHLEN']),
    ('フリーレンクーラー', ['COOL FRIEREN']),
    ('クーゲルフェストボディ', ['KUGELFEST BODY', 'KUGELFEST BD']),
    ('コンプレットボディ', ['KOMPL BODY']),
    ('キューレンリキッド', ['KUEHLEN LQD']),
    ('フリーレンリキッド', ['FRIEREN LQD']),
    ('AーUPコンバーター', ['A-UP CONVERT', 'A-UP CONV']),
    ('MーUPコンバーター', ['M-UP CONVERT', 'M-UP CONV']),
    ('A2ーUPコンバーター', ['A2-UP CONVERT', 'A2-UPCONVERT', 'A2-UP CONV']),
    ('M2ーUPコンバーター', ['M2-UP CONVERT', 'M2-UPCONVERT', 'M2-UP CONV']),
    ('ヴァルネンリアクター', ['WARNEN REACT', 'WARNEN RCT']),
    ('ツヴァイフェルリアクター', ['ZWEIFEL REACT', 'ZWEIFL REACT']),
    ('ラピッドブロウシュネル', ['RAPID BLOW-S', 'RAPIDBLOW-S', 'RPD BLOW-S']),
    ('ラピッドブロウグレル', ['RAPID BLOW-G', 'RAPIDBLOW-G', 'RPD BLOW-G']),
    ('DDークルステ', ['DD-KRUSTE']),
    ('DDークルーメ', ['DD-KRUME']),
    ('DDークローネトルテ', ['DD-KRONTORTE']),
    ('UDーザッハトルテ', ['UD-SACHERTORTE', 'UD-SACHERTOR']),
    ('UDーヴァッフェル', ['UD-WAFFEL']),
    ('UDーヘキセンハウス', ['UD-HEXENHAUS']),
]
# SHOPDATA/STDAT call items 23-24 gels where MM s7/s10 say liquids.
ALT = {'キューレンジェル': ['KUEHLEN GEL'], 'フリーレンジェル': ['FRIEREN GEL']}
WIDTH_TABLES = {'SHOPDATA': (2, 0xa8), 'STDAT': (1, 0x30b4)}
MM_SECTION, MM_START, MM_FIELD, MM_CAP = 7, 0x1a40, 13, 12


def decode(codes):
    out = []
    for c in codes:
        if c == 0:
            out.append(' ')
        elif 1 <= c <= 10:
            out.append(str(c - 1))
        elif 11 <= c <= 36:
            out.append(chr(54 + c))
        elif c == 0x2f:
            out.append('・')
        elif c == 0x30:
            out.append('ー')
        elif 0x33 <= c < 0x33 + len(KATA):
            out.append(KATA[c - 0x33])
        else:
            out.append('<%x>' % c)
    return ''.join(out).rstrip()


def encode(text):
    out = []
    for ch in text:
        if ch == ' ':
            out.append(0)
        elif ch.isdigit():
            out.append(1 + int(ch))
        elif 'A' <= ch <= 'Z':
            out.append(11 + ord(ch) - 65)
        elif ch == '-':
            out.append(0x30)
        else:
            raise ValueError('no tall-font glyph for %r' % ch)
    return out


def fit(candidates, cap):
    for e in candidates:
        if len(e) <= cap:
            return e
    raise SystemExit('no English fits %d: %s' % (cap, candidates))


def patch_width_table(data, start, original):
    """Rewrite the 38 width-prefixed strings; returns (bytes, rows)."""
    d = bytearray(data)
    pos, rows = start, []
    for jp, en in NAMES:
        w = struct.unpack_from('>H', original, pos)[0]
        got = decode(struct.unpack_from('>%dH' % w, original, pos + 2))
        if got in ALT:
            jp, en = got, ALT[got]
        if got != jp:
            raise SystemExit('table at %#x: expected %s, found %s' % (pos, jp, got))
        e = fit(en, w)
        codes = encode(e) + [0] * (w - len(e))
        struct.pack_into('>%dH' % w, d, pos + 2, *codes)
        rows.append((pos + 2, w, jp, e))
        pos += 2 + 2 * w
    return bytes(d), rows


def patch_mm(data, widths):
    """widths: the shop table's width per item, so each name reads the same in both."""
    d = bytearray(data)
    rows = []
    for k, (jp, en) in enumerate(NAMES, start=1):
        pos = MM_START + 2 * MM_FIELD * k
        got = decode(struct.unpack_from('>%dH' % MM_FIELD, data, pos))
        if got != jp:
            raise SystemExit('MM s7 field %d: expected %s, found %s' % (k, jp, got))
        e = fit(en, min(MM_CAP, widths[k - 1]))
        struct.pack_into('>%dH' % MM_FIELD, d, pos, *(encode(e) + [0] * (MM_FIELD - len(e))))
        rows.append((pos, MM_FIELD, jp, e))
    return bytes(d), rows


def section(disc, files, name, index):
    pac = disc.file_bytes(*files[name])
    a, b = wachpac.section_spans(pac)[index]
    return wachpac.classify_section(pac[a:b])[1]


def main(cue, out):
    with Disc(cue) as disc:
        files = {n: (f, z) for n, f, z in disc.files()}
        shop = section(disc, files, 'SHOPDATA.PAC', 2)
        stdat = section(disc, files, 'STDAT.PAC', 1)
        mm = section(disc, files, 'MM01.PS', MM_SECTION)
    new_shop, rows = patch_width_table(shop, WIDTH_TABLES['SHOPDATA'][1], shop)
    current = (out / 'STDAT_s1.bin').read_bytes()  # unit names from make_names.py
    assert len(current) == len(stdat)
    new_stdat, rows2 = patch_width_table(current, WIDTH_TABLES['STDAT'][1], stdat)
    new_mm, rows3 = patch_mm(mm, [w for _, w, _, _ in rows])
    for new, old in ((new_shop, shop), (new_stdat, stdat), (new_mm, mm)):
        assert len(new) == len(old)
    (out / 'SHOPDATA_s2.bin').write_bytes(new_shop)
    (out / 'STDAT_s1.bin').write_bytes(new_stdat)
    (out / 'MM01_s7.bin').write_bytes(new_mm)
    for off, w, jp, e in rows:
        print('%-14s %2d  %s' % (e, w, jp))
    print('MM s7:', ', '.join(e for _, _, _, e in rows3 if e not in [r[3] for r in rows]))


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
