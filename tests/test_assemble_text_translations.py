#!/usr/bin/env python3
"""Safety and round-trip checks for translation batch assembly."""
import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "assemble_text_translations.py"


def sample_source():
    glyph = "01" * 128
    return {
        "format": "roo-text", "version": 1, "id": "disc-a", "name": "Rayearth", "identity": "GS-9018 V1.007",
        "glyphs": [glyph],
        "records": [
            {"file": "A.BIN", "record": 0, "raw": "2122"},
            {"file": "B.BIN", "record": 1, "raw": "2324"},
        ],
        "rows": [
            {"id": "A.BIN:0:0", "file": "A.BIN", "record": 0, "line": 0, "glyphs": [0],
             "original": "日本語", "text": "", "note": "old", "uncertain": 0, "readingStatus": "ocr-draft"},
            {"id": "B.BIN:1:0", "file": "B.BIN", "record": 1, "line": 0, "glyphs": [0],
             "original": "別", "text": "", "note": "", "uncertain": 1, "readingStatus": "ocr-draft"},
        ],
    }


def batch(row_id="A.BIN:0:0", file="A.BIN", **edits):
    row = {"id": row_id, "original": "日本語", "text": "English", "note": "reviewed", "readingStatus": "edited"}
    row.update(edits)
    return {"format": "roo-translation-batch", "version": 1, "sourceId": "disc-a", "file": file, "rows": [row]}


class AssembleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.project_path = self.work / "project.json"
        self.batch_path = self.work / "batch.json"
        self.output_path = self.work / "edits.text.json"
        self.source = sample_source()
        self.project = {"format": "roo-project", "version": 1, "name": "Test", "media": [], "tracks": [],
                        "textSources": [self.source]}

    def write_inputs(self, batches=None):
        self.project_path.write_text(json.dumps(self.project), encoding="utf-8")
        values = batches if batches is not None else [batch()]
        paths = []
        for index, value in enumerate(values):
            path = self.work / f"batch-{index}.json"
            path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
            paths.append(path)
        return paths

    def run_cli(self, batch_paths):
        command = ["python3", str(SCRIPT), "--project", str(self.project_path)]
        for path in batch_paths:
            command.extend(["--batch", str(path)])
        command.extend(["--out", str(self.output_path)])
        return subprocess.run(command, text=True, capture_output=True)

    def test_emits_only_supplied_rows_and_needed_raw_records_without_mutating_inputs(self):
        source_before = copy.deepcopy(self.source)
        result = self.run_cli(self.write_inputs())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.source, source_before)
        output = json.loads(self.output_path.read_text(encoding="utf-8"))
        self.assertEqual(len(output), 1)
        edit_source = output[0]
        self.assertEqual(edit_source["format"], "roo-text")
        self.assertEqual(edit_source["id"], "disc-a")
        self.assertEqual(edit_source["glyphs"], self.source["glyphs"])
        self.assertEqual(edit_source["records"], [self.source["records"][0]])
        self.assertEqual(len(edit_source["rows"]), 1)
        self.assertEqual(edit_source["rows"][0]["text"], "English")
        # The output is directly accepted by the editor's explicit edit-import mode.
        script = "const fs=require('fs');const T=require(process.argv[1]);const p=JSON.parse(fs.readFileSync(process.argv[2]));const e=JSON.parse(fs.readFileSync(process.argv[3]));const m=T.merge(p.textSources,e,{mode:'import-edits'});if(m[0].rows.length!==2||m[0].rows[0].text!=='English'||m[0].rows[1].text!=='')process.exit(3);"
        check = subprocess.run(["node", "-e", script, str(ROOT / "tools/editor/text-data.js"),
                                str(self.project_path), str(self.output_path)], text=True, capture_output=True)
        self.assertEqual(check.returncode, 0, check.stderr)

    def test_refuses_invalid_membership_duplicate_ids_and_empty_english(self):
        cases = [
            [batch(row_id="unknown")],
            [batch(row_id="B.BIN:1:0")],
            [batch(text="  ")],
            [batch(), batch()],
            [batch(), batch(row_id="A.BIN:0:0", file="A.BIN")],
        ]
        for batches in cases:
            with self.subTest(batches=batches):
                result = self.run_cli(self.write_inputs(batches))
                self.assertEqual(result.returncode, 2)
                self.assertFalse(self.output_path.exists())

    def test_refuses_wrong_source_and_existing_output(self):
        bad = batch()
        bad["sourceId"] = "other"
        result = self.run_cli(self.write_inputs([bad]))
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.output_path.exists())

        result = self.run_cli(self.write_inputs())
        self.assertEqual(result.returncode, 0, result.stderr)
        before = self.output_path.read_bytes()
        result = self.run_cli(self.write_inputs())
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.output_path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
