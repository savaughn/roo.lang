"""Rebuild supported message files from authored rows without altering the disc.

The adapter preserves source controls, untranslated bitmaps, and all bytes after
the original glyph end. Latin tiles use the existing source-backed font encoder.
"""
from collections import Counter
from functools import lru_cache
import importlib.util
from pathlib import Path
import struct
import unicodedata

ROOT = Path(__file__).resolve().parents[1]


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


parser = module(ROOT / 'games/rayearth/tools/extract_text.py', 'message_tokens')
latin = module(ROOT / 'games/rayearth/tools/winmsg_english.py', 'latin_tiles')
draw_tile = lru_cache(maxsize=10000)(latin.draw_tile)


def latin_text(text):
    replacements = str.maketrans({'【': '[', '】': ']', '［': '[', '］': ']',
                                 '‘': "'", '’': "'", '“': '"', '”': '"',
                                 '–': '-', '—': '-', '…': '...', '\u00a0': ' '})
    text = unicodedata.normalize('NFKD', text.translate(replacements))
    text = ''.join(ch for ch in text if not unicodedata.combining(ch))
    if any(ord(ch) not in latin.font_index or ord(ch) < 32 or ord(ch) > 126 for ch in text):
        raise ValueError('Game text must use the Latin font: printable English text, without newlines. Keep source line controls intact.')
    return text


def tile_line(text, allowed):
    best = [((0, 0), [])] + [None] * len(text)
    for i in range(len(text)):
        if best[i] is None:
            continue
        cost, parts = best[i]
        for word in (text[i:i + n] for n in (1, 2, 3) if i + n <= len(text)):
            if len(word) > 1 and word not in allowed:
                continue
            j = i + len(word)
            # Prefer placing any spare pixels at a word break or line end.
            slack = 16 - sum(map(latin.advance, word))
            if j == len(text) or text[j] == ' ' or word.endswith(' '):
                slack = 0
            candidate = ((cost[0] + 1, cost[1] + slack * slack), parts + [word])
            if best[j] is None or candidate[0] < best[j][0]:
                best[j] = candidate
    return best[-1][1]


def rebuild(data, source, file_name, *, proportional=False):
    """Return same-size replacement bytes and an export audit for one file.

    Proportional fonts require the matching RVW1 game-side renderer hook.
    """
    if not parser.is_message_file(data[:32], len(data)):
        raise ValueError(f'{file_name}: unsupported message header')
    old_off, old_end = struct.unpack_from('>2I', data, 4)
    records = parser.records(data)
    saved_records = {(r['file'], r['record']): r['raw'] for r in source['records']}
    rows = {}
    for row in source['rows']:
        if row['file'] != file_name:
            continue
        key = (row['record'], row['line'])
        if key in rows:
            raise ValueError(f'{file_name}: duplicate source row')
        rows[key] = row
    consumed, parsed, translations, normalized = set(), [], [], []
    branch_rows, conditional_rows = [], []
    for index, raw in enumerate(records):
        if saved_records.get((file_name, index)) != raw.hex():
            raise ValueError(f'{file_name}:{index}: source record differs from the matching disc; reimport the game')
        output, run, number = [], [], 0

        def flush(branch_target=None):
            nonlocal run, number
            if not run:
                return
            key = (index, number)
            row = rows.get(key)
            if row is None or row['id'] != f'{file_name}:{index}:{number}':
                raise ValueError(f'{file_name}:{index}:{number}: missing or changed source row identity')
            expected = [value if kind in ('g', 'b') else -1 for kind, value in run]
            if len(expected) != len(row['glyphs']):
                raise ValueError(f'{row["id"]}: source glyph sequence changed')
            for original, imported in zip(expected, row['glyphs']):
                if original == -1:
                    valid = imported == -1
                else:
                    valid = (isinstance(imported, int) and 0 <= imported < len(source['glyphs']) and
                             data[old_off + original * 128:old_off + (original + 1) * 128].hex() == source['glyphs'][imported])
                if not valid:
                    raise ValueError(f'{row["id"]}: source glyph sequence differs from disc')
            consumed.add(key)
            if run[0][0] == 'b':
                output.append(('c', bytes([run[0][1] + 0x21])))
                conditional_rows.append(row['id'])
                run = run[1:]
            if branch_target is not None:
                output.append(('c', branch_target))
                branch_rows.append(row['id'])
            elif run and row['text'].strip():
                text = latin_text(row['text'])
                output.append(('t', text))
                translations.append((row['id'], text))
                if text != row['text']:
                    normalized.append(row['id'])
            else:
                output.extend(('g', data[old_off + v * 128:old_off + (v + 1) * 128]) if k == 'g' else ('c', b'\x10') for k, v in run)
            run, number = [], number + 1

        tokens = list(parser.tokens(raw))
        # Leading 15 conditions can have a two-byte destination. The legacy
        # tokens include its high byte in the control and its low byte in
        # the next glyph run. Keep the operand while retaining the row ID.
        i = 0
        while i < len(tokens) and tokens[i][0] == 'c' and tokens[i][1].startswith(b'\x15'):
            condition = tokens[i][1]
            if condition[-1] & 0x80:
                if i + 1 == len(tokens) or tokens[i + 1][0] != 'g':
                    break
                glyph = tokens[i + 1][1]
                target = ((condition[-1] & 0x7f) << 8) | (glyph + 0x21)
                if glyph >= parser.ONE_BYTE_GLYPHS or target >= len(records):
                    break
                tokens[i + 1] = ('b', glyph)
                i += 1
            i += 1
        # A terminal 06 can jump to another message record. The legacy
        # extractor exposed its target bytes as glyphs. Validate that legacy
        # row while emitting the original operand verbatim.
        branch_target = None
        if (len(tokens) >= 2 and tokens[-2] == ('c', b'\x06')
                and tokens[-1] == ('g', raw[-1] - 0x21)
                and 0x21 <= raw[-1] < min(len(records), 0x80)
                and (len(raw) == 2 or tokens[-3] == ('c', b'\x0c'))):
            branch_target = raw[-1:]
        elif (len(raw) == 3 and len(tokens) == 3 and tokens[0] == ('c', b'\x06')
              and raw[-2] & 0x80
              and tokens[-2:] == [('g', byte - 0x21) for byte in raw[-2:]]
              and (int.from_bytes(raw[-2:], 'big') & 0x7fff) < len(records)):
            branch_target = raw[-2:]
        # A terminal 13 00 follows the two choices and stores both targets.
        # Only a high-valued second target was exposed as a legacy glyph.
        elif (len(tokens) >= 2 and raw[-4:-2] == b'\x13\x00'
              and tokens[-2] == ('c', raw[-4:-1])
              and tokens[-1] == ('g', raw[-1] - 0x21)
              and 0x21 <= raw[-1] < len(records) and raw[-2] < len(records)):
            branch_target = raw[-1:]
        for kind, value in tokens:
            if kind in ('g', 's', 'b'):
                run.append((kind, value))
            else:
                flush()
                output.append(('c', value))
        flush(branch_target)
        parsed.append(output)
    if set(rows) != consumed:
        raise ValueError(f'{file_name}: source rows do not match disc records')
    first = 12 + len(records) * 4

    texts = dict.fromkeys(text for _, text in translations)
    advances = {text: sum(map(latin.advance, text)) for text in texts}
    continuous = {text: latin.draw_line(text) for text in texts}
    if proportional:
        # Full tiles stay at 16 pixels. The final tile ends at the pen advance.
        continuous = {
            text: tuple((bitmap, min(16, advances[text] - i * 16))
                        for i, bitmap in enumerate(tiles))
            for text, tiles in continuous.items()
        }

    substrings = {
        text: {text[i:i+n] for n in (2, 3) for i in range(len(text) - n + 1)}
        for text in texts
    }

    @lru_cache(maxsize=8192)
    def packed_tiles(text, options):
        return tuple((draw_tile(tile), sum(map(latin.advance, tile))) if proportional
                     else draw_tile(tile) for tile in tile_line(text, options))

    def assemble(allowed, joined):
        glyphs, codes, body, offsets = [], {}, bytearray(), []
        tiled = {
            text: continuous[text] if text in joined else
            packed_tiles(text, frozenset(allowed & substrings[text]))
            for text in texts
        }

        def emit(bitmap):
            if bitmap not in codes:
                codes[bitmap] = len(glyphs)
                glyphs.append(bitmap)
            code = codes[bitmap]
            if code >= 479:
                raise ValueError(f'{file_name}: font exceeds 479 addressable tiles')
            body.extend(bytes([code + 0x21]) if code < 223 else bytes([0x1c, code - 223]))

        for rec in parsed:
            offsets.append(first + len(body) - 12)
            for kind, value in rec:
                if kind == 'c':
                    body.extend(value)
                elif kind == 'g':
                    emit((value, 0) if proportional else value)
                else:
                    for tile in tiled[value]:
                        emit(tile)
        metadata_size = len(glyphs) + 8 if proportional else 0
        return first + len(body) + len(glyphs) * 128 + metadata_size, glyphs, body, offsets, tiled

    allowed = set()
    candidates = Counter()
    for _, text in translations:
        for n in (2, 3):
            candidates.update(text[i:i+n] for i in range(len(text)-n+1)
                              if sum(latin.advance(ch) for ch in text[i:i+n]) <= 16)
    joined = set()
    result = assemble(allowed, joined)
    # Small files can fit a handful of complete lines even when their
    # individual letters would exhaust the glyph allocation.
    if result[0] > old_end:
        try:
            trial = assemble(allowed, set(texts))
        except ValueError:
            pass
        else:
            if trial[0] <= old_end:
                joined = set(texts)
                result = trial
    if len(joined) < len(texts):
        # Reuse common pairs/triples for the remaining lines.
        for word, _ in sorted(candidates.items(), key=lambda pair: (-pair[1] * (len(pair[0])-1), pair[0])):
            try:
                trial = assemble(allowed | {word}, joined)
            except ValueError:
                continue
            if trial[0] <= old_end:
                allowed.add(word)
                result = trial
        # Use leftover space and tiles released by replacing a run. The
        # continuous bitmap cannot add to that run's tile count.
        # Variable advances already join the grouped tiles without padding.
        continuous_candidates = [] if proportional else sorted(texts, key=lambda text: len(continuous[text]))
        for text in continuous_candidates:
            if continuous[text] == result[-1][text]:
                continue
            try:
                trial = assemble(allowed, joined | {text})
            except ValueError:
                continue
            if trial[0] <= old_end:
                joined.add(text)
                result = trial
    total, glyphs, body, offsets, tiled = result
    if proportional and any(sum(width for _, width in tiled[text]) != advances[text]
                            for text in texts):
        raise ValueError(f'{file_name}: proportional glyph advances do not match the English font')
    if total > old_end and proportional:
        # A tiny file can already use continuous line bitmaps with no room for
        # a width table. The renderer keeps that existing layout working.
        legacy, audit = rebuild(data, source, file_name)
        if audit['continuousRows'] == audit['translatedRows']:
            return legacy, {**audit, 'spacingMode': 'existing-continuous'}
    if total > old_end:
        raise ValueError(f'{file_name}: translated font/text needs {total} bytes, but only {old_end} are available; shorten translations')
    new_off = old_end - len(glyphs) * 128
    metadata = (bytes(width for _, width in glyphs) + b'RVW1' + struct.pack('>I', len(glyphs))
                if proportional else b'')
    bitmaps = [bitmap for bitmap, _ in glyphs] if proportional else glyphs
    output = (struct.pack('>3I', 12, new_off, old_end) + struct.pack(f'>{len(offsets)}I', *offsets) +
              body + bytes(new_off - first - len(body) - len(metadata)) + metadata +
              b''.join(bitmaps) + data[old_end:])
    if len(output) != len(data) or output[old_end:] != data[old_end:]:
        raise ValueError('Internal message size/tail preservation error')
    widths = {text: advances[text] if proportional else len(tiled[text]) * 16 for text in texts}
    return output, {'file': file_name, 'translatedRows': len(translations), 'glyphs': len(glyphs),
                    'continuousRows': sum(continuous[text] == tiled[text] for _, text in translations),
                    'usedBytes': total, 'budgetBytes': old_end, 'normalizedRows': normalized,
                    'preservedBranchRows': branch_rows,
                    'preservedConditionalRows': conditional_rows,
                    'proportional': proportional,
                    'longRows': [{'id': key, 'tiles': len(tiled[text]), 'widthPixels': widths[text]}
                                 for key, text in translations if widths[text] > 272]}


def rebuild_sources(disc, sources, *, proportional=False):
    identity = disc.identity()[0].decode('ascii').split()
    if identity != ['GS-9018', 'V1.007']:
        raise ValueError('No game-text rebuilder for this disc revision')
    files = {name.upper(): (fad, size) for name, fad, size in disc.files()}
    patches, audits, seen = {}, [], set()
    for source in sources:
        selected = {r['file'] for r in source['rows'] if isinstance(r.get('text'), str) and r['text'].strip()}
        if not selected:
            continue
        if source['identity'].split() != identity:
            raise ValueError('Text source belongs to another game revision')
        for name in sorted(selected):
            if name in seen or name not in files:
                raise ValueError(f'Duplicate or unknown translated message file: {name}')
            seen.add(name)
            fad, size = files[name]
            original = disc.file_bytes(fad, size)
            replacement, audit = rebuild(original, source, name, proportional=proportional)
            audits.append(audit)
            for offset in range(0, size, 2048):
                old = disc.read(fad + offset // 2048)
                chunk = replacement[offset:offset + 2048]
                new = chunk + old[len(chunk):]
                sector = fad + offset // 2048
                if sector in patches and patches[sector] != new:
                    raise ValueError(f'{name}: translated file extents overlap')
                # Include unchanged sectors of an authored file too: otherwise
                # clearing a row could leave its previous FMAP replacement live.
                patches[sector] = new
    return patches, audits
