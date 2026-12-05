"""Host tests for the Sakura Wars 2 bank rebuilder (synthetic bank, no disc needed)."""
import hashlib
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'games/sakura-wars-2/tools'))
import build_bank  # noqa: E402
from extract_text import parse_bank  # noqa: E402


def cell(n):
    return bytes([n]) * 128 if n else bytes(128)


def make_bank(messages, cells):
    script = bytes(range(32))
    index = bytes(0x500)
    stream, offsets = [], []
    for message in messages:
        offsets.append(len(stream))
        stream += message + [0xFFFF]
    if len(stream) % 2:
        stream.append(0xFFFF)
    table_at = 0x18 + len(index) + len(script)
    words_at = table_at + 4 * (len(messages) + 1)
    font_at = words_at + 2 * len(stream)
    font = b''.join(cell(n) for n in range(cells))
    head = struct.pack('>6I', 0x18 + len(index), 0x18, table_at, words_at, font_at, len(font))
    return (head + index + script + struct.pack(f'>{len(offsets) + 1}I', len(offsets) + 1, *offsets)
            + struct.pack(f'>{len(stream)}H', *stream) + font)


def batch(data, texts):
    messages = parse_bank(data)[0]
    rows = []
    for number, message in enumerate(messages):
        glyphs = '/'.join(' '.join(f'{g & 0xFFFF:04x}' for g in line) for line in message['lines'])
        rows.append({'record': number, 'glyphs': glyphs, 'text': texts.get(number, '')})
    return {'file': 'X/T.BIN', 'sourceId': hashlib.sha256(data).hexdigest(), 'rows': rows}


def render(pair):
    return (pair.encode() * 64)[:128]


class BankTest(unittest.TestCase):
    def setUp(self):
        # cells 0 blank, 1 used, 2-4 unused (fixed prefix), 5-8 used by text
        self.data = make_bank([[5, 6, 0xFFFE, 7], [1, 8, 5], [6, 0xFFFD, 7]], 9)

    def test_rebuild_keeps_japanese_and_adds_pairs(self):
        new, audit = build_bank.rebuild_bank(self.data, batch(self.data, {0: 'Hello there, Ogami!'}), render)
        messages, font, _ = parse_bank(new)
        cells = [font[i:i + 128] for i in range(0, len(font), 128)]
        self.assertEqual(audit['translated'], 1)
        self.assertEqual(audit['fixed_prefix_cells'], 5)
        self.assertEqual(cells[:5], [cell(n) for n in range(5)])
        text = ''.join(cells[g][:2].decode() if g else '  ' for g in messages[0]['lines'][0])
        self.assertEqual(text, 'Hello there, Ogami! ')
        # untranslated messages still show the same bitmaps in the same order
        self.assertEqual([cells[g] for g in messages[1]['lines'][0]], [cell(1), cell(8), cell(5)])
        self.assertEqual([g if g < 0 else cells[g] for g in messages[2]['lines'][0]], [cell(6), -3, cell(7)])
        self.assertEqual(new[:16], self.data[:16])
        table = struct.unpack_from('>I', self.data, 8)[0]
        self.assertEqual(new[24:table], self.data[24:table])
        self.assertEqual(struct.unpack_from('>I', new, 16)[0] + struct.unpack_from('>I', new, 20)[0], len(new))

    def test_wrap_limits(self):
        self.assertEqual(build_bank.wrap_english('a' * 28 + ' b'), ['a' * 28, 'b'])
        for bad in ('x' * 29, ' '.join(['word'] * 40), 'café', '', 'keep {FFFX}'):
            with self.assertRaises(build_bank.Unfit):
                build_bank.wrap_english(bad)

    def test_fails_closed(self):
        rows = batch(self.data, {0: ' '.join(['word'] * 40)})
        with self.assertRaises(ValueError):
            build_bank.rebuild_bank(self.data, rows, render)
        new, audit = build_bank.rebuild_bank(self.data, rows, render, skip_unfit=True)
        self.assertEqual([s['record'] for s in audit['skipped_unfit']], [0])
        self.assertEqual(audit['translated'], 0)
        new, audit = build_bank.rebuild_bank(self.data, batch(self.data, {2: 'Hi'}), render)
        messages = parse_bank(new)[0]
        self.assertEqual(audit['translated'], 1)
        self.assertEqual(messages[2]['lines'][0][1:], [-3])  # FFFD between glyphs goes after the text
        wrong = batch(self.data, {0: 'Hi'})
        wrong['rows'][0]['glyphs'] = '0005'
        with self.assertRaises(ValueError):
            build_bank.rebuild_bank(self.data, wrong, render)
        wrong = batch(self.data, {0: 'Hi'})
        wrong['sourceId'] = '0' * 64
        with self.assertRaises(ValueError):
            build_bank.rebuild_bank(self.data, wrong, render)

    def test_control_words_pass_through(self):
        # FFFC 5 leads, FFFB 10 sits between glyphs, FFFA 90 and FFFD trail; 90 is also a glyph number
        data = make_bank([[0xFFFC, 5, 6, 7, 0xFFFB, 10, 8, 0xFFFA, 90, 0xFFFD], [5, 90]], 91)
        rows = batch(data, {0: 'Hello {FFFB:10}world'})
        glyphs = rows['rows'][0]['glyphs']
        self.assertEqual(glyphs, 'fffc 0005 0006 0007 fffb 000a 0008 fffa 005a fffd')
        new, audit = build_bank.rebuild_bank(data, rows, render)
        stream = struct.unpack_from('>%dH' % ((struct.unpack_from('>I', new, 16)[0] - struct.unpack_from('>I', new, 12)[0]) // 2),
                                    new, struct.unpack_from('>I', new, 12)[0])
        first = list(stream[:stream.index(0xFFFF)])
        self.assertEqual(first[:2], [0xFFFC, 5])
        self.assertEqual(first[-3:], [0xFFFA, 90, 0xFFFD])
        body = first[2:-3]
        self.assertIn(0xFFFB, body)
        i = body.index(0xFFFB)
        self.assertEqual(body[i + 1], 10)
        self.assertEqual(i, 3)  # "Hello " = 3 pairs, then the token, then "world"
        self.assertEqual(len(body), 2 + 6)  # 6 pair cells plus the two control words
        # the untranslated message keeps glyph 90 as a glyph (renumbered), while the argument 90 stayed 90
        messages = parse_bank(new)[0]
        self.assertEqual(messages[0]['lines'][0][-3:], [-6, build_bank.ARG_BASE + 90, -3])
        self.assertEqual(len(messages[1]['lines'][0]), 2)
        # a token inside a word lands on the pair boundary at or before its letter
        rows = batch(data, {0: 'se{FFFB:10}cr{FFFB:10}et!'})
        new, _ = build_bank.rebuild_bank(data, rows, render)
        first = parse_bank(new)[0][0]['lines'][0]
        self.assertEqual([w for w in first if w < 0], [-4, build_bank.ARG_BASE + 5, -5, build_bank.ARG_BASE + 10,
                                                        -5, build_bank.ARG_BASE + 10, -6, build_bank.ARG_BASE + 90, -3])
        self.assertEqual([i for i, w in enumerate(first) if w == -5], [3, 6])  # "se" | tok | "cr" | tok | "et" "! "
        # wrap_english ignores tokens for width and rejects a bad one
        self.assertEqual(build_bank.wrap_english('{FFFB:10}' + 'a' * 28), ['a' * 28])
        for bad in ('{FFFB}x', '{FFFD:3}x', '{FFFE}x'):
            with self.assertRaises(build_bank.Unfit):
                build_bank.wrap_with_tokens(bad)

    def test_space_token(self):
        data = make_bank([[5, 6, 7], [5, 6]], 8)
        rows = batch(data, {0: '{SP}too!', 1: 'Sakura{SP}'})
        new, audit = build_bank.rebuild_bank(data, rows, render)
        messages, font, _ = parse_bank(new)
        cells = [font[i:i + 128] for i in range(0, len(font), 128)]
        self.assertEqual(audit['translated'], 2)
        self.assertEqual(messages[0]['lines'][0][0], 0)  # blank cell first
        self.assertEqual(cells[messages[0]['lines'][0][1]][:2], b'to')
        self.assertEqual(messages[1]['lines'][0][-1], 0)  # blank cell last
        self.assertEqual(len(messages[1]['lines'][0]), 4)
        self.assertEqual(build_bank.wrap_english('{SP}' + 'a' * 26), ['\x01\x01' + 'a' * 26])
        self.assertEqual(build_bank.wrap_english('a lie. The {SP}cherry'), ['a lie. The  \x01\x01cherry'])  # odd column padded
        rows = batch(data, {0: 'a lie. The {SP}cherry'})
        new, _ = build_bank.rebuild_bank(data, rows, render)
        line = parse_bank(new)[0][0]['lines'][0]
        self.assertEqual(line[5:7], [0, 0])  # "a ", "li", "e.", " T", "he", "  ", [blank], "ch", "er", "ry"
        self.assertEqual(len(line), 10)
        with self.assertRaises(build_bank.Unfit):
            build_bank.wrap_english('{SP}' + 'a' * 27)

    def test_font_cell_limit(self):
        old = build_bank.FONT_CELL_LIMIT
        build_bank.FONT_CELL_LIMIT = 10
        try:
            with self.assertRaises(ValueError):
                build_bank.rebuild_bank(self.data, batch(self.data, {0: 'abcdefghijklmnop'}), render)
        finally:
            build_bank.FONT_CELL_LIMIT = old


if __name__ == '__main__':
    unittest.main()
