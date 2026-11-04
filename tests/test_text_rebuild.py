"""Synthetic format tests for the Rayearth message rebuilder."""
import struct
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("text_rebuild", ROOT / "tools/text_rebuild.py")
text_rebuild = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(text_rebuild)


def make_message():
    # Line 0, a variable-length control with its argument bytes, then line 1.
    record = b"\x21\x15\x80\x02\xcc\x22"
    glyphs = [bytes([0x11]) * 128, bytes([0x22]) * 128]
    first = 16
    glyph_off = 128
    old_end = 3200
    total_size = 3300
    data = bytearray(total_size)
    struct.pack_into(">3I", data, 0, 12, glyph_off, old_end)
    struct.pack_into(">I", data, 12, first - 12)
    data[first:first + len(record)] = record
    data[glyph_off:glyph_off + len(glyphs) * 128] = b"".join(glyphs)
    data[old_end:] = bytes((i * 13) % 256 for i in range(total_size - old_end))
    record_raw = text_rebuild.parser.records(data)[0]
    rows = []
    line = []
    line_number = 0
    for kind, value in text_rebuild.parser.tokens(record_raw):
        if kind == "g":
            bitmap = data[glyph_off + value * 128:glyph_off + (value + 1) * 128]
            line.append(glyphs.index(bitmap))
        elif kind == "s":
            line.append(-1)
        elif line:
            rows.append({"id": f"MSG.BIN:0:{line_number}", "file": "MSG.BIN", "record": 0,
                         "line": line_number, "glyphs": line, "original": "source reading",
                         "text": "", "note": "", "uncertain": 0, "readingStatus": "ocr-draft"})
            line, line_number = [], line_number + 1
    if line:
        rows.append({"id": f"MSG.BIN:0:{line_number}", "file": "MSG.BIN", "record": 0,
                     "line": line_number, "glyphs": line, "original": "source reading",
                     "text": "", "note": "", "uncertain": 0, "readingStatus": "ocr-draft"})
    rows[0]["text"] = "Hello"
    source = {
        "format": "roo-text", "version": 1, "id": "disc-test", "name": "test", "identity": "GS-9018 V1.007",
        "glyphs": [g.hex() for g in glyphs],
        "records": [{"file": "MSG.BIN", "record": 0, "raw": record_raw.hex()}],
        "rows": rows,
    }
    return bytes(data), source


class FakeDisc:
    def __init__(self, file_data, identity=b"GS-9018 V1.007"):
        self.data = file_data
        self.identity_value = identity

    def identity(self):
        return self.identity_value, b"signature"

    def files(self):
        return [("MSG.BIN", 200, len(self.data))]

    def file_bytes(self, fad, size):
        assert fad == 200
        return self.data[:size]

    def read(self, fad):
        start = (fad - 200) * 2048
        return self.data[start:start + 2048].ljust(2048, b"\xaa")


class TextRebuildTests(unittest.TestCase):
    def setUp(self):
        self.data, self.source = make_message()

    def test_conditional_and_terminal_branches_preserve_legacy_glyph_operands(self):
        count = 129
        first = 12 + count * 4
        messages = [b"\x15\x01\x80\x80\x21\x0c\x06\x22", b"\x13\x00\x22\x23"]
        messages += [b"\x00"] * (count - len(messages))
        glyph_off = first + sum(map(len, messages))
        data = bytearray(glyph_off + 96 * 128)
        struct.pack_into(">3I", data, 0, 12, glyph_off, len(data))
        offset = first
        for index, message in enumerate(messages):
            struct.pack_into(">I", data, 12 + index * 4, offset - 12)
            data[offset:offset + len(message)] = message
            offset += len(message)
        data[glyph_off:glyph_off + 256] = b"\x11" * 128 + b"\x22" * 128
        data[glyph_off + 256:glyph_off + 384] = b"\x11" * 128
        data[glyph_off + 95 * 128:] = b"\x22" * 128
        source = {
            **self.source,
            "records": [{"file": "MSG.BIN", "record": index, "raw": message.hex()}
                        for index, message in enumerate(messages)],
            "rows": [{**self.source["rows"][0], "glyphs": [1, 0]},
                     {**self.source["rows"][1], "text": "Old draft"},
                     {**self.source["rows"][0], "id": "MSG.BIN:1:0", "record": 1}],
        }

        output, audit = text_rebuild.rebuild(data, source, "MSG.BIN")

        records = text_rebuild.parser.records(output)
        record = records[0]
        self.assertTrue(record.startswith(b"\x15\x01\x80\x80"))
        self.assertTrue(record.endswith(b"\x06\x22"))
        self.assertEqual(records[1], b"\x13\x00\x22\x23")
        self.assertEqual(audit["translatedRows"], 1)
        self.assertEqual(audit["preservedBranchRows"], ["MSG.BIN:0:1", "MSG.BIN:1:0"])
        self.assertEqual(audit["preservedConditionalRows"], ["MSG.BIN:0:0"])

    def test_controls_untranslated_bitmap_and_tail_are_preserved(self):
        output, _ = text_rebuild.rebuild(self.data, self.source, "MSG.BIN")
        old_end = struct.unpack_from(">I", self.data, 8)[0]
        old_records = text_rebuild.parser.records(self.data)
        new_records = text_rebuild.parser.records(output)
        self.assertIn(b"\x15\x80\x02\xcc", new_records[0])
        self.assertEqual(len(output), len(self.data))
        self.assertEqual(output[old_end:], self.data[old_end:])

        # Translation consumes newly allocated glyphs first, so source glyph 1
        # moves to another code. Its exact bitmap must survive that remapping.
        old_glyph_off = struct.unpack_from(">I", self.data, 4)[0]
        new_glyph_off = struct.unpack_from(">I", output, 4)[0]
        new_glyph_count = (struct.unpack_from(">I", output, 8)[0] - new_glyph_off) // 128
        old_bitmap = self.data[old_glyph_off + 128:old_glyph_off + 256]
        decoded = text_rebuild.parser.tokens(new_records[0])
        codes = [value if kind == "g" else text_rebuild.parser.ONE_BYTE_GLYPHS + value
                 for kind, value in decoded if kind == "g"]
        mapped = [output[new_glyph_off + code * 128:new_glyph_off + (code + 1) * 128]
                  for code in codes if code < new_glyph_count]
        self.assertIn(old_bitmap, mapped)
        self.assertEqual(old_records[0][1:5], b"\x15\x80\x02\xcc")

    def test_refuses_raw_or_row_glyph_mismatch_and_newlines(self):
        changed_raw = {**self.source, "records": [{**self.source["records"][0], "raw": "21"}]}
        with self.assertRaisesRegex(ValueError, "source record differs"):
            text_rebuild.rebuild(self.data, changed_raw, "MSG.BIN")
        changed_glyph = {**self.source, "rows": [dict(row) for row in self.source["rows"]]}
        changed_glyph["rows"][0]["glyphs"] = [1]
        with self.assertRaisesRegex(ValueError, "glyph sequence differs"):
            text_rebuild.rebuild(self.data, changed_glyph, "MSG.BIN")
        newline = {**self.source, "rows": [dict(row) for row in self.source["rows"]]}
        newline["rows"][0]["text"] = "Hello\nworld"
        with self.assertRaisesRegex(ValueError, "without newlines"):
            text_rebuild.rebuild(self.data, newline, "MSG.BIN")

    def test_translation_bitmap_changes_with_english(self):
        one = text_rebuild.rebuild(self.data, self.source, "MSG.BIN")[0]
        other_source = {**self.source, "rows": [dict(row) for row in self.source["rows"]]}
        other_source["rows"][0]["text"] = "World"
        other = text_rebuild.rebuild(self.data, other_source, "MSG.BIN")[0]

        def first_tile_bitmap(blob):
            glyph_off = struct.unpack_from(">I", blob, 4)[0]
            rec = text_rebuild.parser.records(blob)[0]
            code = next(value if kind == "g" else 223 + value
                        for kind, value in text_rebuild.parser.tokens(rec) if kind == "g")
            return blob[glyph_off + code * 128:glyph_off + (code + 1) * 128]

        self.assertNotEqual(first_tile_bitmap(one), first_tile_bitmap(other))

    def test_fits_continuous_line_when_separate_letters_exceed_budget(self):
        data = bytearray(self.data[:768])
        struct.pack_into(">I", data, 8, len(data))
        self.source["rows"][0]["text"] = "Flash!"
        output, audit = text_rebuild.rebuild(bytes(data), self.source, "MSG.BIN")
        self.assertEqual(len(output), len(data))
        self.assertEqual(audit["continuousRows"], 1)
        self.assertLessEqual(audit["usedBytes"], len(data))

    def test_rebuild_sources_gate_and_sector_remainder(self):
        disc = FakeDisc(self.data)
        patches, audits = text_rebuild.rebuild_sources(disc, [self.source])
        self.assertTrue(audits)
        self.assertIn(200, patches)
        self.assertIn(201, patches)
        original_last = disc.read(201)
        self.assertEqual(patches[201][1252:], original_last[1252:])

        unsupported = FakeDisc(self.data, b"GS-9018 V1.008")
        with self.assertRaisesRegex(ValueError, "No game-text rebuilder"):
            text_rebuild.rebuild_sources(unsupported, [self.source])


if __name__ == "__main__":
    unittest.main()
