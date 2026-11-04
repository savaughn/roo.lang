"""Rayearth text decoder and disc-import integration tests."""
import hashlib
from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from game_import import import_game
from text_import import RayearthText, decoder_for


def message_file(records, glyphs):
    """Build a message file whose glyph table follows the supplied records."""
    first = 4 * len(records)
    offsets = []
    cursor = first
    for raw in records:
        offsets.append(cursor)
        cursor += len(raw)
    glyph_off = 12 + cursor
    glyph_end = glyph_off + len(glyphs) * 128
    header = struct.pack('>3I', 12, glyph_off, glyph_end)
    table = struct.pack(f'>{len(offsets)}I', *offsets)
    return header + table + b''.join(records) + b''.join(glyphs)


def glyph(byte):
    return bytes([byte]) * 128


class RayearthTextTests(unittest.TestCase):
    def test_duplicate_glyphs_spaces_controls_raw_and_reading_fallback(self):
        known = glyph(1)
        no_votes = glyph(2)
        weak = glyph(3)
        self.decoder.reference[hashlib.sha256(known).hexdigest()] = {'candidates': [['A', 8]]}
        self.decoder.reference[hashlib.sha256(weak).hexdigest()] = {'candidates': [['B', 2]]}
        raw = bytes([0x21, 0x10, 0x22, 0x0f, 1, 2, 3, 4, 0x23, 0x24])
        data = message_file([raw], [known, known, no_votes, weak])

        self.decoder.add('MESSAGE.BIN', data)

        self.assertEqual(self.decoder.data['glyphs'], [known.hex(), no_votes.hex(), weak.hex()])
        self.assertEqual(self.decoder.data['records'], [
            {'file': 'MESSAGE.BIN', 'record': 0, 'raw': raw.hex()}
        ])
        rows = self.decoder.data['rows']
        self.assertEqual([r['glyphs'] for r in rows], [[0, -1, 0], [1, 2]])
        self.assertEqual([r['original'] for r in rows], ['A A', '□B'])
        self.assertEqual([r['uncertain'] for r in rows], [0, 2])
        self.assertTrue(all(r['readingStatus'] == 'ocr-draft' for r in rows))

    def test_rejects_bad_record_pointer_and_glyph_index_or_order(self):
        bitmap = [glyph(10), glyph(11)]
        valid = message_file([b'!"'], bitmap)
        bad_pointer = bytearray(message_file([b'!', b'"'], bitmap))
        struct.pack_into('>I', bad_pointer, 16, 0)
        with self.assertRaisesRegex(ValueError, 'record offsets'):
            self.decoder.add('BADPTR.BIN', bytes(bad_pointer))

        with self.assertRaisesRegex(ValueError, 'invalid glyph order/index'):
            self.decoder.add('BADORDER.BIN', message_file([b'"!'], bitmap))
        with self.assertRaisesRegex(ValueError, 'invalid glyph order/index'):
            self.decoder.add('BADINDEX.BIN', message_file([b'"'], [bitmap[0]]))

    def test_decoder_is_bound_to_exact_disc_revision(self):
        self.assertIsNotNone(decoder_for('GS-9018 V1.007', 'id'))
        self.assertIsNone(decoder_for('GS-9018 V1.006', 'id'))
        self.assertIsNone(decoder_for('OTHER V1.007', 'id'))

    def test_iso_import_extracts_all_text_and_preserves_source(self):
        from test_game_import import make_iso

        source = self.root / 'game.iso'
        source_bytes = bytearray(make_iso())
        source_bytes[0x20:0x30] = b'GS-9018 V1.007  '
        msg = message_file([bytes([0x21, 0x10, 0x21]), b'"'], [glyph(20), glyph(21)])
        directory = 20 * 2048
        name_at = source_bytes.index(b'SCENE.DAT;1', directory, directory + 2048)
        entry_at = name_at - 33
        struct.pack_into('<I', source_bytes, entry_at + 10, len(msg))
        source_bytes[21 * 2048:21 * 2048 + len(msg)] = msg
        source.write_bytes(source_bytes)
        before = source.read_bytes()

        result = import_game(source, self.cache, convert=False)

        self.assertEqual(result['identity'], 'GS-9018 V1.007')
        self.assertEqual(len(result['textSources']), 1)
        text = result['textSources'][0]
        self.assertEqual([r['raw'] for r in text['records']], [bytes([0x21, 0x10, 0x21]).hex(), b'"'.hex()])
        self.assertEqual([r['original'] for r in text['rows']], ['□ □', '□'])
        self.assertEqual(len(text['rows']), 2)
        self.assertEqual(source.read_bytes(), before)

    def test_unsupported_iso_revision_has_no_decoder(self):
        from test_game_import import make_iso

        source = self.root / 'unsupported.iso'
        data = bytearray(make_iso())
        data[0x20:0x30] = b'GS-9018 V1.006  '
        source.write_bytes(data)
        result = import_game(source, self.cache, convert=False)
        self.assertNotIn('textSources', result)
        self.assertTrue(any('No text decoder' in warning for warning in result['warnings']))

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache = self.root / 'cache'
        self.decoder = decoder_for('GS-9018 V1.007', 'synthetic-source')


if __name__ == '__main__':
    unittest.main()
