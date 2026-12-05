"""tools/release_scrub.py blanks Japanese source fields and nothing else."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import release_scrub as rs  # noqa: E402


class Scrub(unittest.TestCase):
    def test_json_blanks_source_keys_and_keeps_shape(self):
        text = json.dumps({'rows': [
            {'id': 'a', 'original': '炎の矢', 'text': 'Flame Arrow', 'note': '炎 = flame'},
            {'id': 'b', 'japanese': ['【看守】', 'まて'], 'english': 'Wait'},
            {'id': 'c', 'original': '{FFFE}0123', 'text': 'kept'},
            {'id': 'd', 'asr': {'text': 'あっ', 'segments': [[0, 1, 'あっ']], 'model': 'medium'}},
        ]}, ensure_ascii=False, indent=2) + '\n'
        out, count = rs.scrub_json(text)
        rows = json.loads(out)['rows']
        self.assertEqual(count, 3)
        self.assertEqual(rows[0]['original'], '')
        self.assertEqual(rows[0]['note'], '炎 = flame')
        self.assertEqual(rows[1]['japanese'], ['', ''])
        self.assertEqual(rows[2]['original'], '{FFFE}0123')
        self.assertEqual(rows[3]['asr'], {'text': '', 'segments': [[0, 1, '']], 'model': 'medium'})
        self.assertTrue(out.endswith('\n'))

    def test_json_without_source_fields_is_unchanged(self):
        text = '{\n  "glyphs": {"0008": "【"}\n}\n'
        self.assertEqual(rs.scrub_json(text), (text, 0))

    def test_csv_blanks_japanese_column_only(self):
        text = 'id,japanese,english,note\nx,癒しの風!,Healing wind!,"癒し = healing, tentative"\n'
        out, count = rs.scrub_csv(text)
        self.assertEqual(count, 1)
        self.assertEqual(out, 'id,japanese,english,note\nx,,Healing wind!,"癒し = healing, tentative"\n')

    def test_problems_flag_paths_and_game_files(self):
        self.assertEqual(rs.problems('games/x/BACKUP.PAC', b'\0'), ['game or pack file'])
        home = '/' + 'Users/someone'  # split so this file passes its own check
        found = rs.problems('games/x/README.md', f'see {home}/disc.cue'.encode())
        self.assertEqual(found, [f'private path {home}'])
        self.assertEqual(rs.problems('games/x/README.md', b'see /path/to/disc.cue'), [])


if __name__ == '__main__':
    unittest.main()
