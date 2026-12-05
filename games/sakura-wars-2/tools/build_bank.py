#!/usr/bin/env python3
"""Rebuild a Sakura Wars 2 text bank with English rows as letter-pair cells.

The native dialogue box is 3 rows x 14 cells of 16 x 16 sprites
(research/renderer/README.md). English is wrapped to 28 characters x 3 lines
and stored two half-width letters per cell. For each translated message the
words are replaced; untranslated messages keep their Japanese text. The new
font is: cell 0 (blank) and the low-numbered original cells up to the last
one no message uses (kept at their numbers in case code refers to them), then the Japanese cells the remaining
untranslated messages still need (renumbered), then the pair cells. The font
may not exceed 1,024 cells: that is the VRAM region the game gives it.
Index table and script section are copied unchanged; only the font offset
and font size header words change.

Fails closed: the bank must hash to the rows' sourceId and each translated
row's `glyphs` must equal the bank's message. A row that does not fit 28 x 3 or
is not printable ASCII is an error unless --skip-unfit, which leaves it
Japanese and lists it in the audit. Control words FFFA-FFFD (FFFA/FFFB/FFFC
carry one argument word) are copied around the English: the ones before the
first glyph and after the last glyph keep their place; ones between glyphs
are placed where the English text has the same {FFFB:10}-style token, or
after the text when it has none.

--test-image writes an emulator-only cooked copy of track 1 with the rebuilt
bank appended after the last sector and the ISO directory record repointed.
That is a test image, not a pack; no .lang is produced here.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import textwrap

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract_text import parse_bank, WITH_ARGUMENT, ARG_BASE  # noqa: E402

CELL, COLUMNS, LINES = 128, 28, 3
FILL, EDGE = 1, 0xD  # palette entries the original cells use for fill and outer outline
BUFFER_LIMIT = 0x40000  # the game reads a bank to 0x060C0000, which ends with high work RAM
FONT_CELL_LIMIT = 1024  # VDP1 VRAM 0x25C0D000-0x25C2D000; cells past it were overwritten in the emulator
DEFAULT_FONT = '/System/Library/Fonts/Monaco.ttf'


class Unfit(ValueError):
    pass


def wrap_english(text):
    """Return the lines for one message or raise Unfit."""
    if not text.isascii() or any(not (32 <= ord(c) < 127) for c in text.replace('\n', ' ').replace(SPACE_TOKEN, '')):
        raise Unfit('not printable ASCII')
    plain = TOKEN.sub('', text).replace(SPACE_TOKEN, SPACE_CELL)
    if '{' in plain or '}' in plain:
        raise Unfit('unknown {...} placeholder in English')
    lines = textwrap.wrap(' '.join(plain.split()), COLUMNS, break_long_words=False)
    if not lines:
        raise Unfit('empty')
    if any(len(line) > COLUMNS for line in lines):
        raise Unfit(f'a word is longer than {COLUMNS} characters')
    if len(lines) > LINES:
        raise Unfit(f'{len(lines)} lines at {COLUMNS} columns (limit {LINES})')
    # a blank cell must start on a pair boundary: pad with one space when it falls on an odd column
    for i, line in enumerate(lines):
        at = line.find(SPACE_CELL)
        while at >= 0:
            if at % 2:
                line = line[:at] + ' ' + line[at:]
                at += 1
            at = line.find(SPACE_CELL, at + 2)
        if len(line) > COLUMNS:
            raise Unfit(f'line {i + 1} exceeds {COLUMNS} columns after aligning a blank cell')
        lines[i] = line
    return lines


TOKEN = re.compile(r'\{(FFF[A-D])(?::(\d+))?\}')
SPACE_TOKEN = '{SP}'  # one blank cell that survives word wrapping, e.g. "{SP}too!" after an inserted name
SPACE_CELL = '\x01\x01'  # internal stand-in for the blank cell (one pair wide)


def control_words(token):
    """Stream words for one {FFFx} or {FFFx:n} token."""
    code = int(token.group(1), 16)
    if token.group(2) is None:
        if code in WITH_ARGUMENT:
            raise Unfit(f'{token.group(0)} needs an argument')
        return [code]
    if code not in WITH_ARGUMENT:
        raise Unfit(f'{token.group(0)} takes no argument')
    return [code, int(token.group(2))]


def wrap_with_tokens(text):
    """(lines, inline) where inline maps (line index, even column) -> stream words for the
    {FFFx:n} tokens inside the text; tokens sit at pair boundaries, before the word they
    precede (rounded down to the previous pair when needed)."""
    lines = wrap_english(text)
    inline = {}
    pending = []
    words = text.replace(SPACE_TOKEN, SPACE_CELL).split()
    line_words = [line.split(' ') for line in lines]
    flat = [(i, w) for i, line in enumerate(line_words) for w in line]
    k = 0
    for word in words:
        bare = TOKEN.sub('', word)
        # (offset in the bare word, stream words) for each token; tokens of a word with no
        # letters wait for the next word
        here, cut = [], 0
        for m in TOKEN.finditer(word):
            here.append((m.start() - cut, control_words(m)))
            cut += len(m.group(0))
        if not bare:
            pending += [c for _, cs in here for c in cs]
            continue
        line, _ = flat[k]
        # column of this word in its line: sum of earlier words + spaces
        idx = sum(1 for j in range(k) if flat[j][0] == line)
        col = sum(len(w) + 1 for w in line_words[line][:idx])
        if pending:
            inline.setdefault((line, col - col % 2), []).extend(pending)
            pending = []
        for offset, cs in here:  # inside a word: the pair boundary at or before the letter
            at = col + offset
            inline.setdefault((line, at - at % 2), []).extend(cs)
        k += 1
    if pending:  # tokens after the last word
        inline.setdefault((len(lines) - 1, len(lines[-1]) + len(lines[-1]) % 2), []).extend(pending)
    return lines, inline


def make_renderer(font_path=DEFAULT_FONT, size=10, dy=2):
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(font_path, size)

    def render(pair):
        im = Image.new('1', (16, 16), 0)
        draw = ImageDraw.Draw(im)
        for i, ch in enumerate(pair):
            box = draw.textbbox((0, 0), ch, font=font)
            draw.text((i * 8 + max(0, (7 - (box[2] - box[0])) // 2) - box[0], dy), ch, font=font, fill=1)
        ink = [[im.getpixel((x, y)) for x in range(16)] for y in range(16)]
        out = bytearray()
        for y in range(16):
            row = []
            for x in range(16):
                near = any(0 <= y + b < 16 and 0 <= x + a < 16 and ink[y + b][x + a]
                           for a in (-1, 0, 1) for b in (-1, 0, 1))
                row.append(FILL if ink[y][x] else EDGE if near else 0)
            out += bytes(row[i] << 4 | row[i + 1] for i in range(0, 16, 2))
        return bytes(out)
    return render


def rebuild_bank(data, batch, render, skip_unfit=False):
    """Return (new bank bytes, audit dict)."""
    digest = hashlib.sha256(data).hexdigest()
    if batch.get('sourceId') != digest:
        raise ValueError(f'bank SHA-256 {digest} does not match rows sourceId {batch.get("sourceId")}')
    if not parse_bank(data):
        raise ValueError('not a text bank')
    script, index, table, words, font_at, font_size = struct.unpack_from('>6I', data)
    count = struct.unpack_from('>I', data, table)[0]
    offsets = struct.unpack_from(f'>{count - 1}I', data, table + 4)
    stream = struct.unpack_from(f'>{(font_at - words) // 2}H', data, words)
    original = []
    for start in offsets:
        end = stream.index(0xFFFF, start)
        original.append(list(stream[start:end + 1]))
    rows = {row['record']: row for row in batch['rows']}
    source_cells = font_size // CELL
    used = {w for message in original for i, w in enumerate(message) if w < 0xFFF0 and not _is_argument(message, i)}
    if any(data[font_at:font_at + CELL]):
        raise ValueError('cell 0 is not blank')
    # Cells 0..prefix-1 stay at their numbers: cell 0 is the blank, and low cells that no message
    # uses (2-10 in SK0101) may be referenced by code, which has not been traced.
    low_unused = [g for g in range(1, min(16, source_cells)) if g not in used]
    prefix = max(low_unused) + 1 if low_unused else 1
    stray = sorted(g for g in range(prefix, source_cells) if g not in used)
    font = [data[font_at + g * CELL:font_at + (g + 1) * CELL] for g in range(prefix)]
    kept, pairs, out, new_offsets = {}, {}, [], []
    translated, skipped = [], []

    def cell(key, make):
        table_ = pairs if isinstance(key, str) else kept
        if key not in table_:
            table_[key] = len(font)
            font.append(make())
        return table_[key]

    def japanese(message):
        out_ = []
        for i, w in enumerate(message):
            if w >= 0xFFF0 or w < prefix or _is_argument(message, i):
                out_.append(w)  # control words and their arguments pass through unchanged
            else:
                out_.append(cell(w, lambda: data[font_at + w * CELL:font_at + (w + 1) * CELL]))
        return out_

    for number, message in enumerate(original):
        new_offsets.append(len(out))
        row = rows.get(number)
        text = (row or {}).get('text')
        if not text:
            out += japanese(message)
            continue
        expect = '/'.join(' '.join(f'{w:04x}' for w in line) for line in split_lines(message))
        if row.get('glyphs') != expect:
            raise ValueError(f'record {number}: row glyphs do not match the bank')
        try:
            lines, inline = wrap_with_tokens(text)
        except Unfit as problem:
            if not skip_unfit:
                raise ValueError(f'record {number}: {problem}') from None
            skipped.append({'record': number, 'reason': str(problem)})
            out += japanese(message)
            continue
        # control words before the first glyph and after the last one are copied from the
        # original (FFFC n mode/speed at the start; FFFB n, FFFA n delays and FFFD at the end);
        # controls between glyphs that the English does not place itself go after the text
        lead, trail, middle = control_groups(message)
        out += lead
        for i, line in enumerate(lines):
            if i:
                out.append(0xFFFE)
            line += ' ' * (len(line) % 2)
            for col, pair in enumerate(re.findall('..', line)):
                out += inline.get((i, 2 * col), [])
                if pair in ('  ', SPACE_CELL):
                    out.append(0)
                    continue
                out.append(cell(pair, lambda: render(pair)))
            out += inline.get((i, len(line)), [])
        if not inline:
            out += middle
        out += trail
        out.append(0xFFFF)
        translated.append(number)
    if len(font) > FONT_CELL_LIMIT:
        raise ValueError(f'font needs {len(font)} cells ({prefix} fixed, {len(kept)} Japanese, {len(pairs)} pairs); '
                         f'the limit is {FONT_CELL_LIMIT}')
    if len(out) % 2:
        out.append(0xFFFF)  # keep the font offset long-aligned like the original
    new = bytearray(data[:table])
    new += struct.pack(f'>I{count - 1}I', count, *new_offsets)
    assert len(new) == words
    new += struct.pack(f'>{len(out)}H', *out)
    new_font_at = len(new)
    new += b''.join(font)
    struct.pack_into('>2I', new, 16, new_font_at, CELL * len(font))
    if len(new) > BUFFER_LIMIT:
        raise ValueError(f'rebuilt bank is {len(new)} bytes; the load buffer holds {BUFFER_LIMIT}')
    if new[:16] != data[:16] or new[24:table] != data[24:table]:
        raise AssertionError('header/script bytes changed')
    check = parse_bank(bytes(new))
    if not check or len(check[0]) != count - 1:
        raise AssertionError('rebuilt bank does not parse')
    audit = {'file': batch.get('file'), 'source_sha256': digest, 'output_sha256': hashlib.sha256(new).hexdigest(),
             'source_size': len(data), 'output_size': len(new), 'messages': count - 1,
             'translated': len(translated), 'left_japanese': count - 1 - len(translated),
             'skipped_unfit': skipped, 'original_cells': source_cells, 'fixed_prefix_cells': prefix,
             'unused_original_cells_dropped': len(stray), 'japanese_cells_kept': len(kept),
             'pair_cells': len(pairs), 'font_cells': len(font), 'font_cell_limit': FONT_CELL_LIMIT,
             'columns': COLUMNS, 'lines': LINES}
    return bytes(new), audit


def control_groups(message):
    """(lead, trail, middle) stream words of a raw message (ending in FFFF): the control
    sequences before the first glyph, after the last glyph (FFFE included) and in between."""
    body = message[:-1]
    glyph_at = [i for i, w in enumerate(body) if w < 0xFFF0 and not _is_argument(body, i)]
    if not glyph_at:
        return list(body), [], []
    first, last = glyph_at[0], glyph_at[-1]
    middle = []
    i = first
    while i <= last:
        w = body[i]
        if 0xFFF0 <= w < 0xFFFE:
            middle.append(w)
            if w in WITH_ARGUMENT:
                middle.append(body[i + 1])
                i += 1
        i += 1
    return list(body[:first]), list(body[last + 1:]), middle


def _is_argument(body, i):
    return i > 0 and body[i - 1] in WITH_ARGUMENT and not _is_argument(body, i - 1)


def split_lines(message):
    lines = [[]]
    for word in message[:-1]:
        if word == 0xFFFE:
            lines.append([])
        else:
            lines[-1].append(word)
    return lines


def write_test_image(disc, cue_path, path, new, out_dir):
    """Cooked track 1 with the bank appended and its directory record repointed."""
    fad, size = next((f, s) for p, f, s in disc.files() if p == path)
    name = path.split('/')[-1].encode() + b';1'
    old = struct.pack('<I', fad - 150) + struct.pack('>I', fad - 150) + struct.pack('<I', size) + struct.pack('>I', size)
    new_lba = disc.sector_count
    record = struct.pack('<I', new_lba) + struct.pack('>I', new_lba) + struct.pack('<I', len(new)) + struct.pack('>I', len(new))
    out_dir.mkdir(parents=True, exist_ok=False)
    patched = 0
    with (out_dir / 'Track01.iso').open('xb') as out:
        for f in range(150, 150 + disc.sector_count):
            sector = disc.read(f)
            at = sector.find(old)
            while at >= 0:
                # directory record: length byte, ext attr, extent (8), size (8), ..., name at +33
                if at >= 2 and sector[at - 2 + 33:at - 2 + 33 + len(name)] == name:
                    sector = sector[:at] + record + sector[at + 16:]
                    patched += 1
                at = sector.find(old, at + 1)
            out.write(sector)
        out.write(new.ljust((len(new) + 2047) // 2048 * 2048, b'\0'))
    if patched != 1:
        raise ValueError(f'expected one directory record for {path}, patched {patched}')
    cue = cue_path.read_text(encoding='utf-8-sig')
    names = re.findall(r'^FILE "([^"\n]+)" BINARY$', cue, re.MULTILINE)
    cue = cue.replace(names[0], 'Track01.iso', 1).replace('TRACK 01 MODE1/2352', 'TRACK 01 MODE1/2048', 1)
    for other in names[1:]:
        (out_dir / other).symlink_to((cue_path.parent / other).resolve(strict=True))
    (out_dir / 'test.cue').write_text(cue)


def main():
    from saturn_disc import Disc
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--image', type=Path, required=True, help='disc CUE holding the bank')
    ap.add_argument('--rows', type=Path, required=True, help='roo-translation-batch JSON for one bank')
    ap.add_argument('--out', type=Path, required=True, help='new output directory')
    ap.add_argument('--skip-unfit', action='store_true')
    ap.add_argument('--font', default=DEFAULT_FONT)
    ap.add_argument('--font-size', type=int, default=10)
    ap.add_argument('--test-image', action='store_true', help='also write an emulator-only test image')
    args = ap.parse_args()
    batch = json.loads(args.rows.read_text())
    with Disc(args.image) as disc:
        product = disc.identity()[0].decode('ascii', 'replace')
        if not product.startswith('GS-9169   V1.004'):
            raise SystemExit(f'unsupported disc {product!r}; only GS-9169 V1.004 was examined')
        fad, size = next((f, s) for p, f, s in disc.files() if p == batch['file'])
        data = disc.file_bytes(fad, size)
        new, audit = rebuild_bank(data, batch, make_renderer(args.font, args.font_size), args.skip_unfit)
        args.out.mkdir(parents=True, exist_ok=False)
        if args.test_image:
            write_test_image(disc, args.image, batch['file'], new, args.out / 'test-image')
    audit['font'] = {'path': args.font, 'size': args.font_size, 'sha256': hashlib.sha256(Path(args.font).read_bytes()).hexdigest()}
    audit['rows_sha256'] = hashlib.sha256(args.rows.read_bytes()).hexdigest()
    audit['disc'] = product
    (args.out / batch['file'].split('/')[-1]).write_bytes(new)
    (args.out / 'audit.json').write_text(json.dumps(audit, indent=1) + '\n')
    print(json.dumps({k: v for k, v in audit.items() if k != 'skipped_unfit'}, indent=1))
    print(f'{len(audit["skipped_unfit"])} rows left Japanese because they do not fit')


if __name__ == '__main__':
    main()
