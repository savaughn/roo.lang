import csv
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.translation_editor import ScriptDocument, build_command


class ScriptDocumentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name, content):
        path = self.root / name
        path.write_text(content, encoding="utf-8", newline="")
        return path

    def test_round_trip_quoted_multiline_unicode_and_unknown_columns(self):
        path = self.write(
            "script.csv",
            'id,japanese,english,note,custom\n'
            'a,"日本語","line one\nline two","note, with quotes ""ok""",保持\n',
        )
        doc = ScriptDocument.load(path)
        self.assertEqual(doc.fields, ["id", "japanese", "english", "note", "custom"])
        self.assertEqual(doc.rows[0]["japanese"], "日本語")
        self.assertEqual(doc.rows[0]["english"], "line one\nline two")
        self.assertEqual(doc.rows[0]["custom"], "保持")
        self.assertFalse(doc.dirty)

        doc.rows[0]["note"] = 'updated, "quoted"'
        self.assertTrue(doc.dirty)
        doc.save()
        self.assertFalse(doc.dirty)
        with path.open(encoding="utf-8", newline="") as fp:
            reader = csv.DictReader(fp)
            self.assertEqual(reader.fieldnames, doc.fields)
            row = next(reader)
        self.assertEqual(row["english"], "line one\nline two")
        self.assertEqual(row["note"], 'updated, "quoted"')
        self.assertEqual(row["custom"], "保持")

    def test_load_rejects_malformed_row_width_and_partial_subtitle_headers(self):
        path = self.write("extra.csv", "id,japanese,english,note\na,,text,note,extra\n")
        with self.assertRaisesRegex(ValueError, "too many cells"):
            ScriptDocument.load(path)
        path = self.write("partial.csv", "id,japanese,english,note,cue,start\n")
        with self.assertRaisesRegex(ValueError, "cue, start, and end"):
            ScriptDocument.load(path)

    def test_validation_subtitle_ranges_bounds_ascii_and_row_identity(self):
        path = self.write(
            "subtitle.csv",
            "id,japanese,english,note,cue,start,end,extra\n"
            "a,,Good|line,ok,1,0,10,x\n"
            "a,,é,duplicate,0,4,4,y\n"
            "c,,text without cue,missing, ,0,1,z\n",
        )
        doc = ScriptDocument.load(path)
        errors = doc.validate()
        joined = "\n".join(errors)
        self.assertIn("id 'a' is duplicated", joined)
        self.assertIn("cue must be greater than zero", joined)
        self.assertIn("end must be greater than start", joined)
        self.assertIn("ASCII characters only", joined)
        self.assertIn("needs a cue ID", joined)

        doc.rows = [{"id": "ok", "japanese": "", "english": "x" * 29,
                     "note": "", "cue": "4294967296", "start": "0",
                     "end": "4294967295", "extra": ""}]
        errors = "\n".join(doc.validate())
        self.assertIn("cue must be at most 4294967295", errors)
        self.assertIn("each English line must be at most 28 characters", errors)

    def test_subtitle_row_count_limit(self):
        path = self.write("many.csv", "id,japanese,english,note,cue,start,end\n")
        doc = ScriptDocument.load(path)
        doc.rows = [dict(id=str(i), japanese="", english="x", note="",
                         cue="1", start="0", end="1") for i in range(129)]
        self.assertTrue(any("maximum is 128" in error for error in doc.validate()))

    def test_subtitle_text_and_numeric_boundaries(self):
        path = self.write("limits.csv", "id,japanese,english,note,cue,start,end\n")
        doc = ScriptDocument.load(path)
        valid = dict(id="a", japanese="", english="x" * 28 + "|" + "y" * 28,
                     note="", cue="1", start="0", end="4294967295")
        doc.rows = [valid.copy()]
        self.assertEqual(doc.validate(), [])
        for field, value, message in [
            ("english", "a|b|c", "at most two lines"),
            ("english", "x" * 64, "at most 63 bytes"),
            ("english", "line\nbreak", "printable ASCII"),
            ("start", "-1", "unsigned 32-bit integer"),
            ("end", "9" * 5000, "at most 4294967295"),
            ("cue", " ", "needs a cue ID"),
        ]:
            with self.subTest(field=field, value=value[:30]):
                doc.rows = [dict(valid, **{field: value})]
                self.assertIn(message, "\n".join(doc.validate()))

    def test_save_detects_external_change_and_save_as_does_not_overwrite(self):
        source = self.write("script.csv", "id,japanese,english,note\na,,draft,n\n")
        doc = ScriptDocument.load(source)
        doc.rows[0]["english"] = "edited"
        source.write_text("id,japanese,english,note\na,,external,n\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "changed outside"):
            doc.save()

        existing = self.write("existing.csv", "do not replace\n")
        with self.assertRaisesRegex(ValueError, "already exists"):
            doc.save(existing)
        self.assertEqual(existing.read_text(encoding="utf-8"), "do not replace\n")

    def test_save_as_and_build_command_keep_paths_with_spaces(self):
        source = self.write("draft.csv", "id,japanese,english,note\na,,draft,n\n")
        doc = ScriptDocument.load(source)
        target = self.root / "saved copy.csv"
        doc.save(target)
        self.assertEqual(doc.path, target)
        self.assertFalse(doc.dirty)
        root = self.root / "repo root"
        image = self.root / "disc image.cue"
        out = self.root / "build output"
        self.assertEqual(build_command(root, image, out), [
            sys.executable,
            str(root / "games/rayearth/movie-runtime/build.py"),
            "--image", str(image), "--out", str(out),
        ])

    def test_prototype_translation_has_no_rayearth_subtitle_constraints(self):
        path = self.write("prototype.csv", "id,japanese,english,note\na,,漢字 text|" + "x" * 80 + ",n\n")
        doc = ScriptDocument.load(path)
        self.assertEqual(doc.validate(), [])


if __name__ == "__main__":
    unittest.main()
