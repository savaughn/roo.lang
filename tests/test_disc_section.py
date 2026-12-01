"""DISC section tests: add-disc on v1 FILE and v2 FMAP packs; no game image needed."""
import argparse
import contextlib
import io
import runpy
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'tests'))
import eng_fmap
from test_fmap import FakeDisc, source_pack

TRANS = runpy.run_path(str(ROOT / 'tools/trans'))


def add_disc(src, dst, word='none'):
    TRANS['add_disc'](argparse.Namespace(pack=str(src), output=str(dst), word_offset=word))


class DiscTests(unittest.TestCase):
    def setUp(self):
        self.disc = FakeDisc()
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_add(self, pack, word='none'):
        src, dst = self.dir / 'in.lang', self.dir / 'out.lang'
        src.write_bytes(pack)
        with contextlib.redirect_stdout(io.StringIO()):
            add_disc(src, dst, word)
        return dst.read_bytes()

    def test_v1_file_pack(self):
        pack = source_pack(self.disc, with_file=True)
        out = self.run_add(pack, 0)
        version, before = eng_fmap.parse_pack(pack)
        version2, after = eng_fmap.parse_pack(out)
        self.assertEqual(version2, 1)
        self.assertEqual(struct.unpack('<I', after[b'DISC'])[0], 0)
        self.assertEqual({k: v for k, v in after.items() if k != b'DISC'}, before)
        self.assertEqual(len(out), len(pack) + 12 + 4)

    def test_v2_fmap_pack_keeps_alignment(self):
        base = source_pack(self.disc)
        for extra in range(4):
            # vary section sizes so the 12-byte shift lands on different alignments
            sections = eng_fmap.parse_pack(base)[1]
            sections[b'ZZZZ'] += b'x' * extra * 100
            pack = eng_fmap.serialize_pack(sections)
            v2 = eng_fmap.combine_replacements(pack, {300: b'A' * 2048, 400: b'B' * 2048}, self.disc)
            out = self.run_add(v2)
            version, after, offsets = eng_fmap.parse_pack_with_offsets(out)
            self.assertEqual(version, 2)
            self.assertEqual(struct.unpack('<I', after[b'DISC'])[0], 0xffffffff)
            runs = eng_fmap._decode_fmap_runs(after[b'FMAP'])
            self.assertEqual([(r[0], r[3][:1]) for r in runs], [(300, b'A'), (400, b'B')])
            for i in range(2):
                off = struct.unpack_from('<I', after[b'FMAP'], 4 + i * 20 + 8)[0]
                self.assertEqual((offsets[b'FMAP'] + off) % 512, 0)
            self.assertEqual(after[b'ZZZZ'], eng_fmap.parse_pack(v2)[1][b'ZZZZ'])
            eng_fmap.validate_replacements(after, 2, self.disc, 160)

    def test_rejections(self):
        pack = source_pack(self.disc)
        with self.assertRaisesRegex(ValueError, 'outside BLOB'):
            self.run_add(pack, 1)  # BLOB data is 4 bytes; a word at 1 overruns
        with self.assertRaisesRegex(ValueError, 'outside BLOB'):
            self.run_add(pack, 100)
        with self.assertRaisesRegex(ValueError, 'outside BLOB'):
            self.run_add(pack, -1)
        done = self.run_add(pack, 0)
        with self.assertRaisesRegex(ValueError, 'already has DISC'):
            self.run_add(done)

    def test_build_payload_and_dump(self):
        payload = TRANS['disc_payload']
        self.assertEqual(payload('none', 8), b'\xff\xff\xff\xff')
        self.assertEqual(payload(4, 8), struct.pack('<I', 4))
        self.assertEqual(payload('mode_word', 16, {'mode_word': 12}), struct.pack('<I', 12))
        with self.assertRaises(ValueError):
            payload(5, 8)
        with self.assertRaises(ValueError):
            payload('nosuch', 8, {})
        out = self.run_add(source_pack(self.disc), 0)
        path = self.dir / 'p.lang'
        path.write_bytes(out)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            TRANS['dump'](argparse.Namespace(image=str(path)))
        self.assertIn('DISC: physical-disc pack, mode word 0x0', buf.getvalue())


if __name__ == '__main__':
    unittest.main()
