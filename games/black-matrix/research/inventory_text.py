#!/usr/bin/env python3
"""Inventory player-visible non-scenario Japanese text on the T-20115G V1.001 Black/Matrix disc.

Static analysis only. Scans every disc file for (a) counted native token records
(BE16 count + BE16 glyph tokens, 0xf000 = newline), (b) uncounted/terminated token runs,
(c) Shift-JIS strings.  Writes decoded local dumps (game text, kept out of git under
build/) and a metadata-only inventory JSON.

  python3 games/black-matrix/research/inventory_text.py --scan   # candidate scan -> build/.../scan.json
  python3 games/black-matrix/research/inventory_text.py --dump   # decoded dumps + inventory json
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

GAME = Path(__file__).resolve().parents[1]
ROOT = GAME.parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from saturn_disc import Disc

CUE = ROOT / 'build/black-matrix/rerelease/Black-Matrix (Japan) (Rerelease).cue'
OUT = ROOT / 'build/black-matrix/non-scenario-text'
INVENTORY = GAME / 'research/non-scenario-text-inventory.json'
NEWLINE = 0xf000
SKIP_FILES = ('PCM1.DAT', 'PCM2.DAT')  # PCM audio
GRAPHIC_VIDEO = ('.AVI',)


def load_font_map():
    tr = GAME / 'translation'
    fm = json.loads((tr / 'japanese-font-map.json').read_text())['glyphs']
    chars = {int(k): v['char'] for k, v in fm.items() if v.get('char')}
    for name in ('japanese-kana', 'japanese-extra-glyphs'):
        for k, v in json.loads((tr / f'{name}.json').read_text())['glyphs'].items():
            chars[int(k)] = v
    for ch, tok in json.loads((tr / 'latin-glyphs.json').read_text())['glyphs'].items():
        chars.setdefault(tok, ch)
    return chars, {int(k): v['confidence'] for k, v in fm.items()}


CHARS, CONF = load_font_map()


def is_kana(ch):
    return 'ぁ' <= ch <= 'ゟ' or '゠' <= ch <= 'ヿ'


def is_kanji(ch):
    return '一' <= ch <= '鿿'


KANA_TOKENS = {t for t, c in CHARS.items() if is_kana(c) and c not in 'ー'}
KANJI_TOKENS = {t for t, c in CHARS.items() if is_kanji(c)}
TEXT_TOKENS = {t for t, c in CHARS.items() if t >= 16 and t != 32}  # printable, non-bracket


def decode(tokens):
    out = []
    for t in tokens:
        if t == NEWLINE:
            out.append('\n')
        elif t in CHARS:
            out.append(CHARS[t])
        elif t >= 0xf000:
            out.append(f'<{t:04x}>')
        else:
            out.append(f'⟦{t:04x}⟧')
    return ''.join(out)


def sha(b):
    return hashlib.sha256(bytes(b)).hexdigest()


def member_extent(archive, index):
    sector, sectors = struct.unpack_from('>HH', archive, 16 + 4 * index)
    return sector * 2048, (sector + sectors) * 2048


def members(archive):
    count = struct.unpack_from('>H', archive, 8)[0]
    for i in range(count):
        s, e = member_extent(archive, i)
        yield i, s, e


# ---------------------------------------------------------------- scanners

def score_tokens(tokens):
    body = [t for t in tokens if t != NEWLINE]
    if not body:
        return None
    kana = sum(t in KANA_TOKENS for t in body)
    kanji = sum(t in KANJI_TOKENS for t in body)
    known = sum(t in TEXT_TOKENS or t == 32 for t in body)
    return dict(n=len(body), kana=kana, kanji=kanji, known=known, distinct=len(set(body)))


def plausible(tokens, strict=True):
    s = score_tokens(tokens)
    if not s or s['distinct'] < 2:
        return False
    cjk = s['kana'] + s['kanji']
    if cjk < 2 or cjk < 0.5 * s['n']:
        return False
    # Tilemaps and sprite indices also fall below 2048; real prose is kana-rich.
    kana_floor = 0.5 if s['n'] < 8 else 0.3
    if s['kana'] < kana_floor * s['n']:
        return False
    return s['known'] >= (0.85 if strict else 0.7) * s['n']


def valid_token(t):
    return t < 2048 or t == NEWLINE


def scan_counted(data, max_count=126):
    """Counted records at every even offset: BE16 n then n valid tokens."""
    hits = []
    limit = len(data) - 4
    off = 0
    while off < limit:
        n = (data[off] << 8) | data[off + 1]
        if 2 <= n <= max_count and off + 2 + 2 * n <= len(data):
            toks = struct.unpack_from(f'>{n}H', data, off + 2)
            if all(valid_token(t) for t in toks) and plausible(toks):
                hits.append((off, n))
                off += 2 + 2 * n
                continue
        off += 2
    return hits


def scan_runs(data, covered, min_len=4):
    """Uncounted runs of valid glyph tokens ending at a non-token word (0, 0xffff, other)."""
    hits = []
    off, size = 0, len(data) - 1
    while off < size:
        if off in covered:
            off += 2
            continue
        start = off
        toks = []
        while off < size and off not in covered:
            t = (data[off] << 8) | data[off + 1]
            if not (valid_token(t) and t != 0) :
                break
            toks.append(t)
            off += 2
        if len(toks) >= min_len and plausible(toks):
            hits.append((start, len(toks)))
        if off == start:
            off += 2
    return hits


SJIS_CHAR = (b'(?:[\\x81-\\x84\\x88-\\x9f\\xe0-\\xea][\\x40-\\x7e\\x80-\\xfc]|[\\x20-\\x7e]|[\\xa1-\\xdf])')
SJIS_RUN = re.compile(b'(?:' + SJIS_CHAR + b'){5,}')


def scan_sjis(data):
    hits = []
    for m in SJIS_RUN.finditer(data):
        raw = m.group()
        try:
            text = raw.decode('shift_jis')
        except UnicodeDecodeError:
            continue
        cjk = sum(is_kana(c) or is_kanji(c) for c in text)
        kana = sum(is_kana(c) for c in text)
        if kana >= 3 and kana >= 0.5 * len(text) and cjk == len(text):
            hits.append((m.start(), raw, text))
    return hits


def cluster(hits, gap=64):
    """Group counted hits that are close together (tables)."""
    groups = []
    for off, n in hits:
        end = off + 2 + 2 * n
        if groups and off - groups[-1]['end'] <= gap:
            g = groups[-1]
            g['hits'].append((off, n))
            g['end'] = end
        else:
            groups.append(dict(start=off, end=end, hits=[(off, n)]))
    return groups


def sources(disc):
    files = {name: (fad, size) for name, fad, size in disc.files()}
    for name, (fad, size) in files.items():
        if name in SKIP_FILES or name.endswith(GRAPHIC_VIDEO):
            continue
        data = disc.file_bytes(fad, size)
        if name.endswith('.DAT') and data[:4] == b'CMP ':
            for i, s, e in members(data):
                yield name, i, s, data[s:e]
        else:
            yield name, None, 0, data


def scan_all(disc):
    result = []
    for name, member, base, data in sources(disc):
        counted = scan_counted(data)
        covered = set()
        for off, n in counted:
            covered.update(range(off, off + 2 + 2 * n, 2))
        runs = scan_runs(data, covered)
        sj = scan_sjis(data)
        if counted or runs or sj:
            result.append(dict(file=name, member=member, member_file_offset=base, size=len(data),
                               counted=len(counted), runs=len(runs), sjis=len(sj),
                               counted_hits=counted, run_hits=runs,
                               sjis_hits=[(o, t) for o, _, t in sj]))
    return result


LOAD_ADDRESS = 0x06008400


def counted_at(data, off, max_count=126, require_known=True):
    """Counted record at an offset or None: (count, tokens)."""
    if off < 0 or off + 2 > len(data):
        return None
    n = (data[off] << 8) | data[off + 1]
    if not 1 <= n <= max_count or off + 2 + 2 * n > len(data):
        return None
    toks = struct.unpack_from(f'>{n}H', data, off + 2)
    if not all(valid_token(t) for t in toks):
        return None
    if require_known and not all(t == NEWLINE or t in CHARS for t in toks):
        return None
    return n, toks


def lines_of(tokens):
    """Split on 0xf000; returns (cell widths per line, decoded lines)."""
    parts = [[]]
    for t in tokens:
        if t == NEWLINE:
            parts.append([])
        else:
            parts[-1].append(t)
    return [len(p) for p in parts], [decode(p) for p in parts]


def record(rid, loc, data, off, extra=None, **kw):
    r = counted_at(data, off, **kw)
    if r is None:
        return None
    n, toks = r
    widths, ja = lines_of(toks)
    out = dict(id=rid, loc=loc, offset=off, tokens=n, cells=widths, ja=ja,
               sha256=sha(data[off:off + 2 + 2 * n]))
    if extra:
        out.update(extra)
    return out


def split_cells(tokens, width):
    return [decode(tokens[i:i + width]) for i in range(0, len(tokens), width)]


def kana_dense_records(data):
    out, off = [], 0
    while off < len(data) - 3:
        r = counted_at(data, off)
        if r:
            s = score_tokens(r[1])
            if s and s['known'] >= 0.95 * s['n'] and s['kana'] >= max(2, 0.4 * s['n']) and s['distinct'] >= 2:
                out.append(off)
                off += 2 + 2 * r[0]
                continue
        off += 2
    return out


def write_jsonl(path, rows):
    with path.open('w') as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + '\n')
    return len(rows)


def build_dumps(disc):
    files = {name: (fad, size) for name, fad, size in disc.files()}
    blob = {name: disc.file_bytes(*files[name]) for name in
            ('1ST.BIN', 'PARAMETA.DAT', 'SYSTEM.DAT', 'CHAR.DAT')}
    OUT.mkdir(parents=True, exist_ok=True)
    result = {}

    def member(name, index):
        s, e = member_extent(blob[name], index)
        return blob[name][s:e], s, files[name][0]

    # --- 1ST.BIN fixed-cell labels (stride/width inferred from record counts; statically decoded)
    exe = blob['1ST.BIN']
    rows = []
    for off in range(0x70b00, 0x73200, 2):
        pass
    label_offsets = [0x70ec4 + 18 * i for i in range(7)]
    label_offsets += [0x715a2, 0x715c2, 0x715d6, 0x715f0, 0x71608, 0x7164a, 0x7169c, 0x716e6, 0x7172a,
                      0x72748, 0x72750, 0x72758, 0x72766, 0x72774, 0x72794,
                      0x727b6, 0x727d6, 0x727f6, 0x72816, 0x72836, 0x72856,
                      0x72b4c, 0x72b78]
    for off in label_offsets:
        r = record(f'1ST+{off:#x}', f'{LOAD_ADDRESS + off:#010x}', exe, off,
                   extra=dict(file_offset=off, address=f'{LOAD_ADDRESS + off:#010x}'))
        if r:
            n = r['tokens']
            toks = counted_at(exe, off)[1]
            guess = 8 if n == 32 else 3 if n % 3 == 0 and n <= 21 else None
            if off in label_offsets[:7]:
                r['kind'] = 'character name (stride 18, up to 8 cells)'
            if guess and 'kind' not in r:
                r['kind'] = f'fixed-width labels, inferred width {guess}'
                r['label_cells_guess'] = guess
                r['labels_guess'] = split_cells(toks, guess)
            rows.append(r)
    result['1st-bin-labels'] = dict(file='1ST.BIN', records=write_jsonl(OUT / '1st-bin-labels.jsonl', rows),
                                    cells=sum(r['tokens'] for r in rows))
    # --- PARAMETA member 5 message bank (96 x 128-byte slots)
    m5, base5, _ = member('PARAMETA.DAT', 5)
    rows = []
    for slot in range(96):
        r = record(f'M5-{slot:02d}', f'PARAMETA.DAT m5 slot {slot}', m5, slot * 128, max_count=63,
                   extra=dict(slot=slot, slot_bytes=128), require_known=False)
        if r:
            rows.append(r)
    result['parameta-m5-messages'] = dict(file='PARAMETA.DAT', member=5, records=write_jsonl(OUT / 'parameta-m5-messages.jsonl', rows),
                                          cells=sum(r['tokens'] for r in rows))
    # --- PARAMETA member 6 (32 x 128-byte slots, spell/skill descriptions)
    m6, _, _ = member('PARAMETA.DAT', 6)
    rows = [r for slot in range(32) if (r := record(f'M6-{slot:02d}', f'PARAMETA.DAT m6 slot {slot}', m6, slot * 128,
                                                    max_count=63, extra=dict(slot=slot, slot_bytes=128), require_known=False))]
    result['parameta-m6-descriptions'] = dict(file='PARAMETA.DAT', member=6, records=write_jsonl(OUT / 'parameta-m6-descriptions.jsonl', rows),
                                              cells=sum(r['tokens'] for r in rows))
    # --- PARAMETA member 1 'ILD ' item table: 132-byte records from +8; name at +0, description at +0x1e
    m1, _, _ = member('PARAMETA.DAT', 1)
    count1 = struct.unpack_from('>H', m1, 6)[0]
    rows = []
    for i in range(count1):
        base = 8 + 132 * i
        for field, delta, cap in (('name', 0, 63), ('desc', 0x1e, 50)):
            r = record(f'ILD-{i:03d}-{field}', f'PARAMETA.DAT m1 item {i} {field}', m1, base + delta, max_count=cap,
                       extra=dict(item=i, field=field, field_offset=delta), require_known=False)
            if r:
                rows.append(r)
    result['parameta-m1-items'] = dict(file='PARAMETA.DAT', member=1, records=write_jsonl(OUT / 'parameta-m1-items.jsonl', rows),
                                       cells=sum(r['tokens'] for r in rows), items=count1)
    # --- PARAMETA members 8/9 'EID ': 136-byte stride from +0x10; every counted field found at any in-record offset
    for mi in (8, 9):
        mm, _, _ = member('PARAMETA.DAT', mi)
        rows = []
        for off in kana_dense_records(mm):
            rel = off - 0x10
            r = record(f'EID{mi}-{rel // 136:03d}+{rel % 136:#x}', f'PARAMETA.DAT m{mi} rec {rel // 136} +{rel % 136:#x}', mm, off,
                       extra=dict(record=rel // 136, field_offset=rel % 136))
            if r:
                rows.append(r)
        result[f'parameta-m{mi}-names'] = dict(file='PARAMETA.DAT', member=mi,
                                                records=write_jsonl(OUT / f'parameta-m{mi}-names.jsonl', rows),
                                                cells=sum(r['tokens'] for r in rows),
                                                note='kana-dense subset only; kanji-only names need a stride-aware pass')
    # --- CHAR member 3 'BSD ' battle string stream
    m3, _, _ = member('CHAR.DAT', 3)
    words = struct.unpack_from(f'>{(len(m3) - 0x10) // 2}H', m3, 0x10)
    rows = [dict(id='BSD-stream', loc='CHAR.DAT m3 0x10..end', offset=0x10, cells=[len(words)],
                 ja=[decode(words).rstrip(' ')], note='record boundaries unresolved: 0x10 (48), 0x72 (32) counted; '
                 'count words appear inline as small glyph values (0x20/0x30)')]
    result['char-m3-battle-strings'] = dict(file='CHAR.DAT', member=3, records=write_jsonl(OUT / 'char-m3-battle-strings.jsonl', rows),
                                            cells=len(words))
    # --- SYSTEM member 18 (save/load/error text) and member 3/16 grids
    m18, _, _ = member('SYSTEM.DAT', 18)
    rows = [r for off in range(0, len(m18) - 2, 2) if (r := record(f'SYS18+{off:#x}', f'SYSTEM.DAT m18 +{off:#x}', m18, off, max_count=24))
            and (score_tokens(counted_at(m18, off)[1]) or {}).get('kana', 0) + (score_tokens(counted_at(m18, off)[1]) or {}).get('kanji', 0) >= 2]
    result['system-m18-save-screen'] = dict(file='SYSTEM.DAT', member=18, records=write_jsonl(OUT / 'system-m18-save-screen.jsonl', rows),
                                            cells=sum(r['tokens'] for r in rows))
    m3s, _, _ = member('SYSTEM.DAT', 3)
    rows = [dict(id=f'SYS3-row{(o - 0x9c4) // 128}', loc=f'SYSTEM.DAT m3 +{o:#x}', offset=o, cells=[12],
                 ja=[decode(struct.unpack_from('>12H', m3s, o + 2))]) for o in range(0x9c4, 0x1000, 0x80)
            if struct.unpack_from('>H', m3s, o)[0] == 12]
    result['system-m3-input-grid'] = dict(file='SYSTEM.DAT', member=3, records=write_jsonl(OUT / 'system-m3-input-grid.jsonl', rows),
                                          cells=12 * len(rows))
    return result


SOURCES = {
    '1st-bin-labels': dict(
        member=None, range='1ST.BIN 0x70ec4-0x72b90 (file offsets; address = 0x06008400 + offset)',
        format='counted BE16 token records, fixed-width cells inside (3-cell menu labels, 8-cell spell columns, 18-byte name stride)',
        width='fixed per record; 3 cells/label (menus), 8 cells (spell/skill columns, inferred), names <=8',
        consumer='0x0604caa4 initializer (status messages, call 0x0604680c); map menu table 0x0607ab94; others untraced',
        supported='partial: exec-rows covers 0x72814 (SAVE/LOAD, decimal 468884), 0x72bcc/0x72bf8 (town/battle menus, decimal 469836/469880) and drafted status messages 0x727b6.. (research/status-message-table.json); the rest needs exec-rows entries (same builder path, replace_executable_labels, no code change)',
        confidence='high that the text is real and the counts are exact; medium for inferred label widths; low for consumers'),
    'parameta-m5-messages': dict(
        member=5, range='PARAMETA.DAT member 5, 96 x 128-byte slots',
        format='counted token record per slot, up to 63 tokens, 0xf000 newlines',
        width='fixed slot (128 bytes); per-line cell widths in dump', consumer='initializer receives slot at 0x2020e000 (+0x80*slot) from 0x06060de8 (slot 64 proven; others untraced)',
        supported='yes: build_sd.py --parameter-rows (slots 41 and 64 done; save/battle drafts in translation/parameter-*-draft.json)',
        confidence='high'),
    'parameta-m6-descriptions': dict(
        member=6, range='PARAMETA.DAT member 6, 32 x 128-byte slots',
        format='counted token record per slot: 2-3 lines of description + 属性【..】 element line',
        width='fixed slot (128 bytes)', consumer='unknown (spell/skill description pane)',
        supported='no: build_sd.py --parameter-rows asserts member 5; needs member parameter (slot stride 128 already supported by replace_messages record_stride)',
        confidence='high text, low consumer'),
    'parameta-m1-items': dict(
        member=1, range="PARAMETA.DAT member 1 'ILD ' table: 493 items, 132-byte records from +8",
        format='per record: counted name (<=8 cells at +0), counted description at +0x1e (<=50 tokens, 0xf000 line breaks); stat bytes between',
        width='name 8 cells, description 50 cells (3 lines)', consumer='unknown (item/weapon list and description)',
        supported='no: needs a member-1 replacement path with stride 132 and field offsets; hash-checked records',
        confidence='high that all 493 names/descriptions are real; field boundaries verified by count/token validity only'),
    'parameta-m8-names': dict(
        member=8, range="PARAMETA.DAT member 8 'EID ' table (136-byte stride from +0x10)",
        format='counted names (units/classes/titles); kana-dense subset only', width='<=10 observed', consumer='unknown',
        supported='no', confidence='medium: kanji-only names not enumerated; member 9 appears to be a variant copy (same sizes)'),
    'parameta-m9-names': dict(
        member=9, range="PARAMETA.DAT member 9 'EID ' table", format='same as member 8', width='same', consumer='unknown',
        supported='no', confidence='medium'),
    'char-m3-battle-strings': dict(
        member=3, range="CHAR.DAT member 3 'BSD ' (2048 bytes, header 0x10)",
        format='token stream of battle UI messages (placement-mode help, end-placement confirm, summon conditions, item/ability restrictions); first records counted (0x10: 48, 0x72: 32), later boundaries unresolved',
        width='16-cell lines', consumer='unknown', supported='no: needs boundary recovery (trace consumer) then a CHAR.DAT member 3 path',
        confidence='medium: text real, record framing unresolved; 初期位置変更モード not found in this member by font-map search'),
    'system-m18-save-screen': dict(
        member=18, range='SYSTEM.DAT member 18 (4096 bytes)',
        format='counted records: save-slot template (場所/名前N), error messages (容量が足りません etc.)',
        width='per record', consumer='unknown', supported='no', confidence='medium-high'),
    'system-m3-input-grid': dict(
        member=3, range='SYSTEM.DAT member 3 +0x9c4..',
        format='12-token rows at 0x80 stride: font-order kana/kanji tables (glyph sets, not prose)', width='12', consumer='unknown',
        supported='no', confidence='low as translatable text; probably glyph layout tables'),
}


def write_inventory(image, dumps):
    with Disc(image) as disc:
        files = [dict(name=n, fad=f, size=sz) for n, f, sz in disc.files()]
        blob = {n: disc.file_bytes(f, sz) for n, f, sz in disc.files() if n in ('BM_ABS.TXT', 'BM_BIB.TXT', 'BM_CPY.TXT', '1ST.BIN', 'PARAMETA.DAT')}
    entries = []
    for key, meta in SOURCES.items():
        d = dumps.get(key, {})
        fname = '1ST.BIN' if key.startswith('1st') else d.get('file') or meta.get('file') or {'system': 'SYSTEM.DAT', 'char': 'CHAR.DAT'}.get(key.split('-')[0])
        entries.append(dict(source=key, file=fname, dump=f'build/black-matrix/non-scenario-text/{key}.jsonl',
                            records=d.get('records'), total_cells=d.get('cells'), **meta))
    inv = dict(
        target='T-20115G V1.001 (rerelease)', method='static scan; no runtime claims', generator='games/black-matrix/research/inventory_text.py',
        font_map='translation/japanese-font-map.json + japanese-kana + japanese-extra-glyphs + latin-glyphs; kanji confidence varies (aligned-low/shape-low)',
        files=files, sources=entries,
        shift_jis=dict(files={n: dict(size=len(b), sha256=sha(b)) for n, b in blob.items() if n.endswith('.TXT')},
                       note='BM_ABS/BIB/CPY.TXT are disc metadata (abstract/bibliographic/copyright), not player-visible. No Shift-JIS strings found in 1ST.BIN or the DAT archives after filtering; unfiltered hits were binary noise.'),
        hashes=dict(**{'1ST.BIN': sha(blob['1ST.BIN']), 'PARAMETA.DAT': sha(blob['PARAMETA.DAT'])}),
        rejected_noise='SOUND.DAT, MAP.DAT, GRAPHIC.DAT, CHAR.DAT members other than 3, EVENT.DAT, FACE.DAT, MINIGAME.DAT: token-range runs are tilemap/sprite indices, not text (no kana density in context); SYSTEM.DAT 16/25, CHAR.DAT 54, GRAPHIC.DAT 133/150/175 hold copies of the kanji font-order table (glyph layout, not prose).',
        pre_rendered_leads=[
            'OPENING.AVI/OPDEMO.AVI/PROLOGUE.AVI/CHAP02-10.AVI/EPILOGUE.AVI/ENDING_A-F.AVI/STAFF.AVI: FMV; any titles, chapter cards or credits are baked into video frames (STAFF.AVI = credits)',
            'GRAPHIC.DAT: ~100 members of ~88-90 KiB (indices 120-224) plus large image members (3, 7, 11, 15 ...) preceded by 2 KiB header/palette members: likely title/menu/banner art, format unverified',
            'FACE.DAT (portraits), MINIGAME.DAT (minigame art/text, no native token text found), CHAR.DAT member sprite sets: battle banners (PLAYER TURN, command icons) probably sprite/graphic members, no text bytes found',
        ],
        not_found='初期位置変更モード and the end-placement confirm were not located as font tokens by the map-based search (kanji map confidence); キャラクタ配置変更 text is in CHAR.DAT member 3.')
    INVENTORY.write_text(json.dumps(inv, ensure_ascii=False, indent=2) + '\n')
    print('wrote', INVENTORY)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scan', action='store_true')
    parser.add_argument('--dump', action='store_true')
    parser.add_argument('--inventory', action='store_true', help='dump + write metadata-only inventory JSON')
    parser.add_argument('--image', type=Path, default=CUE)
    args = parser.parse_args()
    if args.scan:
        with Disc(args.image) as disc:
            res = scan_all(disc)
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / 'scan.json').write_text(json.dumps(res, ensure_ascii=False))
        for r in res:
            print(r['file'], r['member'], r['size'], 'counted', r['counted'], 'runs', r['runs'], 'sjis', r['sjis'])
    if args.dump or args.inventory:
        with Disc(args.image) as disc:
            res = build_dumps(disc)
        for k, v in res.items():
            print(k, v)
        if args.inventory:
            write_inventory(args.image, res)


if __name__ == '__main__':
    main()
