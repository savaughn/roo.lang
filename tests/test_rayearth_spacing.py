"""Width metadata and bitmap continuity for the game-side Rayearth renderer."""
import struct
from pathlib import Path
import tempfile
import unittest

from test_text_rebuild import make_message, text_rebuild


def font(data):
    offset, end = struct.unpack_from('>II', data, 4)
    count = (end - offset) // 128
    assert data[offset - 8:offset - 4] in (b'RVW1', b'RVW2')
    assert struct.unpack_from('>I', data, offset - 4)[0] == count
    return [data[offset + i * 128:offset + (i + 1) * 128] for i in range(count)], data[offset - 8 - count:offset - 8]


def foreground(tiles, widths):
    pixels, pen = set(), 0
    for bitmap, width in zip(tiles, widths):
        for y in range(16):
            for x in range(16):
                byte = bitmap[y * 8 + x // 2]
                nibble = (byte >> 4) if x % 2 == 0 else (byte & 15)
                if nibble == text_rebuild.latin.FG:
                    pixels.add((pen + x, y))
        pen += width & 31
    return pixels, pen


class RayearthSpacingTests(unittest.TestCase):
    def test_word_boundaries_follow_words_and_preserve_exact_pixels(self):
        original, source = make_message()
        text = 'Watching you makes me happy, too.'
        source['rows'][0]['text'] = text
        output, audit = text_rebuild.rebuild(original, source, 'MSG.BIN',
                                             proportional=True, word_wrap=True)
        tiles, widths = font(output)
        codes = []
        for kind, value in text_rebuild.parser.tokens(text_rebuild.parser.records(output)[0]):
            if kind == 'c':
                break
            codes.append(value)
        active, words = None, []
        for code in codes:
            flags = widths[code]
            if flags & 128:
                if active is not None:
                    words.append(active)
                    active = None
                continue
            if active is None:
                active = 0
            self.assertIsNotNone(active)
            active += flags & 31
        if active is not None:
            words.append(active)
        self.assertEqual(words, [sum(map(text_rebuild.latin.advance, word)) for word in text.split()])
        pixels, advance = foreground([tiles[i] for i in codes], [widths[i] for i in codes])
        reference = text_rebuild.latin.draw_line(text)
        expected, _ = foreground(reference, [16] * len(reference))
        self.assertEqual(pixels, expected)
        self.assertEqual(advance, sum(map(text_rebuild.latin.advance, text)))
        self.assertTrue(audit['wordWrap'])

    def test_static_labels_and_choice_layouts_keep_their_line_breaks(self):
        labels = [('t', 'Continue the adventure'), ('c', b'\x0a'),
                  ('t', 'Call it a day'), ('c', b'\0')]
        choices = [('t', 'Yes'), ('c', b'\x0a'), ('t', 'No'),
                   ('c', b'\x13\x00\x01'), ('c', b'\x02')]
        self.assertEqual(text_rebuild.reflow_english(labels), (labels, 0))
        self.assertEqual(text_rebuild.reflow_english(choices), (choices, 0))

    def test_english_reflows_source_lines_but_keeps_scene_controls(self):
        t = lambda text: ('t', text)
        c = lambda value: ('c', bytes.fromhex(value))
        record = [t('Let me'), c('0a'), t('help you!'), c('02'),
                  c('11020000'), t('Those otherworlders'), c('0a'),
                  t('are still children.'), c('0a'), c('0a'), t('Next paragraph'),
                  c('0a'), ('g', b'original bitmap'), c('0a'), t('English'),
                  c('0500'), t('insert boundary')]
        output, removed = text_rebuild.reflow_english(record)
        self.assertEqual(removed, 2)
        self.assertEqual(output, [t('Let me help you!'), c('02'), c('11020000'),
                         t('Those otherworlders are still children.'),
                         c('0a'), c('0a'), t('Next paragraph'), c('0a'),
                         ('g', b'original bitmap'), c('0a'), t('English'),
                         c('0500'), t('insert boundary')])

    def test_rebuild_reflows_only_proportional_translated_runs(self):
        data, source = make_message()
        data = bytearray(data)
        data[16:128] = b'\x21\x0a\x22\x02'.ljust(112, b'\0')
        source['records'][0]['raw'] = text_rebuild.parser.records(data)[0].hex()
        source['rows'][0]['text'] = 'Let me'
        source['rows'][1]['text'] = 'help you!'
        legacy, _ = text_rebuild.rebuild(bytes(data), source, 'MSG.BIN')
        output, audit = text_rebuild.rebuild(bytes(data), source, 'MSG.BIN', proportional=True)
        def controls(value):
            result = []
            for kind, token in text_rebuild.parser.tokens(text_rebuild.parser.records(value)[0]):
                if kind == 'c':
                    result.append(token)
                    if token == b'\x02':
                        break
            return result
        self.assertEqual(controls(legacy)[0], b'\x0a')
        self.assertEqual(controls(output), controls(legacy)[1:])
        self.assertEqual(audit['reflowedBreaks'], 1)
        self.assertEqual(audit['translatedRows'], 2)
        self.assertEqual(audit['renderedRuns'], 1)
        self.assertEqual(output[3200:], data[3200:])
        tiles, widths = font(output)
        # Stop before the last-record font metadata, which is not script text.
        codes = []
        for kind, value in text_rebuild.parser.tokens(text_rebuild.parser.records(output)[0]):
            if kind == 'c':
                break
            codes.append(value)
        pixels, advance = foreground([tiles[i] for i in codes], [widths[i] for i in codes])
        reference = text_rebuild.latin.draw_line('Let me help you!')
        expected, _ = foreground(reference, [16] * len(reference))
        self.assertEqual(pixels, expected)
        self.assertEqual(advance, 105)

    def test_quoted_line_has_exact_font_advances_and_continuous_pixels(self):
        original, source = make_message()
        text = "I'm not from out of town"
        source['rows'][0]['text'] = text
        output, audit = text_rebuild.rebuild(original, source, 'MSG.BIN', proportional=True)
        tiles, widths = font(output)
        codes = []
        for kind, value in text_rebuild.parser.tokens(text_rebuild.parser.records(output)[0]):
            if kind != 'g':
                break
            codes.append(value)
        pixels, pen = foreground([tiles[i] for i in codes], [widths[i] for i in codes])
        reference = text_rebuild.latin.draw_line(text)
        expected_pixels, _ = foreground(reference, [16] * len(reference))
        self.assertEqual(pen, sum(map(text_rebuild.latin.advance, text)))
        self.assertEqual(pixels, expected_pixels)
        self.assertTrue(audit['proportional'])
        self.assertEqual(len(output), len(original))
        end = struct.unpack_from('>I', original, 8)[0]
        self.assertEqual(output[end:], original[end:])
        # The untranslated Japanese glyph retains its original advance and pixels.
        bitmap = bytes.fromhex(source['glyphs'][1])
        self.assertIn((bitmap, 0), list(zip(tiles, widths)))

    def test_editor_export_preserves_the_renderer_width_format(self):
        from test_combined_export import make_message_file, make_iso, matching_pack
        from eng_fmap import parse_pack, serialize_pack, _decode_fmap_runs
        from game_text_export import export_game_text
        from saturn_disc import Disc
        message, source = make_message_file()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'rayearth.iso'
            path.write_bytes(make_iso(message))
            with Disc(path) as disc:
                pack, blob = matching_pack(disc)
            version, sections = parse_pack(pack)
            sections[b'RVWF'] = b'GS-9018 V1.007 RVW1'
            pack = serialize_pack(sections, version)
            output, audit = export_game_text(pack, [source], path, directory)
            _, sections = parse_pack(output)
            sectors = {fad + i: payload[i * 2048:(i + 1) * 2048]
                       for fad, count, _, payload in _decode_fmap_runs(sections[b'FMAP'])
                       for i in range(count)}
            rebuilt = (sectors[172] + sectors[173])[:len(message)]
            _, widths = font(rebuilt)
            self.assertTrue(any(widths))
            self.assertTrue(audit['files'][0]['proportional'])
            self.assertEqual(sections[b'BLOB'], blob)
            self.assertEqual(sections[b'RVWF'], b'GS-9018 V1.007 RVW1')
            self.assertEqual(path.read_bytes(), make_iso(message))

    def test_editor_export_keeps_word_metadata_for_word_aware_runtime(self):
        from test_combined_export import make_message_file, make_iso, matching_pack
        from eng_fmap import parse_pack, serialize_pack, _decode_fmap_runs
        from game_text_export import export_game_text
        from saturn_disc import Disc
        message, source = make_message_file()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'rayearth.iso'
            path.write_bytes(make_iso(message))
            with Disc(path) as disc:
                pack, blob = matching_pack(disc)
            version, sections = parse_pack(pack)
            sections[b'RVWF'] = b'GS-9018 V1.007 RVW2'
            output, audit = export_game_text(serialize_pack(sections, version), [source], path, directory)
            _, result = parse_pack(output)
            sectors = {fad + i: payload[i * 2048:(i + 1) * 2048]
                       for fad, count, _, payload in _decode_fmap_runs(result[b'FMAP'])
                       for i in range(count)}
            rebuilt = (sectors[172] + sectors[173])[:len(message)]
            offset = struct.unpack_from('>I', rebuilt, 4)[0]
            self.assertEqual(rebuilt[offset - 8:offset - 4], b'RVW2')
            self.assertTrue(audit['files'][0]['wordWrap'])
            self.assertEqual(result[b'BLOB'], blob)
            self.assertEqual(result[b'RVWF'], sections[b'RVWF'])

    def test_tiny_already_continuous_file_needs_no_width_footer(self):
        data = bytearray(24 + 3 * 128)
        struct.pack_into('>4I', data, 0, 12, 24, len(data), 4)
        data[16:22] = b'\x21' * 6
        data[24:] = b'\x11' * (3 * 128)
        record = text_rebuild.parser.records(data)[0]
        _, source = make_message()
        source['records'] = [{'file': 'MSG.BIN', 'record': 0, 'raw': record.hex()}]
        source['glyphs'] = [bytes([0x11] * 128).hex()]
        source['rows'] = [{**source['rows'][0], 'glyphs': [0] * 6, 'text': 'Is that'}]
        legacy, old_audit = text_rebuild.rebuild(bytes(data), source, 'MSG.BIN')
        self.assertEqual(old_audit['continuousRows'], 1)
        output, audit = text_rebuild.rebuild(bytes(data), source, 'MSG.BIN', proportional=True)
        self.assertEqual(output, legacy)
        self.assertEqual(audit['spacingMode'], 'existing-continuous')
        self.assertFalse(audit['proportional'])

    def test_identical_bitmaps_with_different_trailing_spaces_keep_distinct_widths(self):
        original, source = make_message()
        source['rows'][0]['text'] = 'A '
        source['rows'][1]['text'] = 'A  '
        output, _ = text_rebuild.rebuild(original, source, 'MSG.BIN', proportional=True)
        tiles, widths = font(output)
        first = text_rebuild.parser.records(output)[0]
        runs, run = [], []
        for kind, value in text_rebuild.parser.tokens(first):
            if kind == 'g':
                run.append(value)
            elif run:
                runs.append(run)
                run = []
            if len(runs) == 2:
                break
        advances = [sum(widths[i] for i in run) for run in runs]
        self.assertEqual(advances, [sum(map(text_rebuild.latin.advance, text))
                                    for text in ('A ', 'A  ')])
        self.assertEqual(foreground([tiles[i] for i in runs[0]], [widths[i] for i in runs[0]])[0],
                         foreground([tiles[i] for i in runs[1]], [widths[i] for i in runs[1]])[0])


if __name__ == '__main__':
    unittest.main()
