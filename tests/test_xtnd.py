"""XTND (sectors appended to track 1) support in eng_fmap and `trans check`."""
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'tests'))
import eng_fmap
from saturn_disc import Disc
from test_multitrack_disc import T1_SECTORS, make_disc, source_pack

END = 150 + T1_SECTORS        # first FAD after track 1


class XtndTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        make_disc(root, third_track=False)
        # Track 2 audio, as on Grandia: nothing after track 1 is a data sector.
        (root / 'a2.bin').write_bytes(bytes(2352 * 40))
        self.cue = root / 'audio.cue'
        self.cue.write_text('FILE "t1.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
                            'FILE "a2.bin" BINARY\n  TRACK 02 AUDIO\n    INDEX 00 00:00:00\n    INDEX 01 00:00:30\n')
        self.disc = Disc(self.cue)

    def tearDown(self):
        self.disc.close()
        self.tmp.cleanup()

    def pack_with(self, extra, fads):
        x = eng_fmap.ExtendedDisc(self.disc, extra)
        pack = eng_fmap.combine_replacements(source_pack(self.disc), {f: bytes([7]) * 2048 for f in fads}, x)
        version, sections = eng_fmap.parse_pack(pack)
        sections[b'XTND'] = struct.pack('<I', extra)
        return eng_fmap.serialize_pack(sections, version=2)

    def test_extended_disc_reads_zero_appended_sectors(self):
        x = eng_fmap.ExtendedDisc(self.disc, 10)
        self.assertEqual(x.extra_start, END)
        self.assertTrue(x.contains(END) and x.contains(END + 9))
        self.assertFalse(x.contains(END + 10))          # the shifted audio track
        with self.assertRaises(ValueError):             # audio, as Disc.read(END) is
            x.read(END + 10)
        self.assertEqual(x.read(END), bytes(2048))
        self.assertEqual(x.read(170), self.disc.read(170))
        self.assertEqual(x.identity(), self.disc.identity())

    def test_runs_in_appended_sectors_need_xtnd(self):
        with self.assertRaises(ValueError):
            eng_fmap.combine_replacements(source_pack(self.disc), {END: bytes(2048)}, self.disc)
        pack = self.pack_with(4, [170, END, END + 1])
        version, sections = eng_fmap.parse_pack(pack)
        self.assertEqual(eng_fmap.xtnd_count(sections, version), 4)

    def test_trans_check_accepts_xtnd_and_rejects_missing_section(self):
        out = Path(self.tmp.name) / 'x.lang'
        out.write_bytes(self.pack_with(4, [END + 3]))
        ok = subprocess.run([sys.executable, str(ROOT / 'tools/trans'), 'check', str(out), str(self.cue)],
                            capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        version, sections = eng_fmap.parse_pack(out.read_bytes())
        del sections[b'XTND']
        out.write_bytes(eng_fmap.serialize_pack(sections, version=2))
        bad = subprocess.run([sys.executable, str(ROOT / 'tools/trans'), 'check', str(out), str(self.cue)],
                             capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)

    def test_xtnd_count_bounds(self):
        with self.assertRaises(ValueError):
            eng_fmap.xtnd_count({b'XTND': struct.pack('<I', 0)}, 2)
        with self.assertRaises(ValueError):
            eng_fmap.xtnd_count({b'XTND': struct.pack('<I', 5)}, 1)
        with self.assertRaises(ValueError):
            eng_fmap.ExtendedDisc(self.disc, eng_fmap.XTND_LIMIT + 1)


if __name__ == '__main__':
    unittest.main()
