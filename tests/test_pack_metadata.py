"""Verify real builder metadata using synthetic disc bytes and runtime data."""
import argparse
import json
from pathlib import Path
import runpy
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
TRANS = runpy.run_path(str(ROOT / 'tools/trans'))


class FakeDisc:
    def __init__(self, path):
        self.ip = bytearray(2048)
        struct.pack_into('>I', self.ip, 0xf0, 0x06004000)

    def first(self):
        return '0', 170, 2048

    def file_bytes(self, fad, size):
        return bytes(size)

    def identity(self):
        return b'TEST PRODUCT    ', 1234


class MetadataTests(unittest.TestCase):
    def setUp(self):
        self.original_disc = TRANS['build'].__globals__['Disc']
        TRANS['build'].__globals__['Disc'] = FakeDisc
        self.addCleanup(TRANS['build'].__globals__.__setitem__, 'Disc', self.original_disc)

    def build_fixture(self, root, *, manifest_extra='', script='id,japanese,english,note,cue,start,end\nopening,原文,Caption,keep,1,0,60\n', runtime_size=32):
        (root / 'runtime.bin').write_bytes(bytes(runtime_size))
        (root / 'script.csv').write_text(script)
        manifest = root / 'pack.toml'
        manifest.write_text('image="test.iso"\nblob="runtime.bin"\nscript="script.csv"\nsubtitle_table_address_offset=4\n' + manifest_extra)
        output = root / 'pack.lang'
        TRANS['build'](argparse.Namespace(manifest=manifest, image=None, output=output))
        return output

    def test_builder_emits_layout_metadata_and_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pack = self.build_fixture(root)
            sections = TRANS['sections_from'](pack.read_bytes())
            metadata = json.loads(sections[b'EDIT'])
            self.assertEqual(metadata['pointer_offset'], 4)
            self.assertEqual(metadata['rows'][0]['japanese'], '原文')
            self.assertEqual(metadata['layout'], 'roo-subtitles-v1')
            self.assertEqual(struct.unpack_from('>I', sections[b'BLOB'], 12)[0], 0x02800020)
            profile = root / 'runtime.json'
            TRANS['edit_profile'](argparse.Namespace(pack=pack, pointer_offset=4, clock_hz=60, output=profile))
            self.assertEqual(json.loads(profile.read_text())['cue_ids'], [1])
            with self.assertRaises(FileExistsError):
                TRANS['edit_profile'](argparse.Namespace(pack=pack, pointer_offset=4, clock_hz=60, output=profile))

    def test_builder_emits_bounded_runtime_extent_and_edit_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pack = self.build_fixture(root, manifest_extra='table_length_offset=8\nblob_size_offset=12\n')
            sections = TRANS['sections_from'](pack.read_bytes())
            blob = sections[b'BLOB']
            metadata = json.loads(sections[b'EDIT'])
            runtime_size = len(blob) - 8
            self.assertEqual(metadata['table_length_offset'], 8)
            self.assertEqual(metadata['blob_size_offset'], 12)
            self.assertEqual(struct.unpack_from('>I', blob, 12)[0], 0x02800020)
            self.assertEqual(struct.unpack_from('>I', blob, 16)[0], 80)
            self.assertEqual(struct.unpack_from('>I', blob, 20)[0], runtime_size)

    def test_builder_rejects_bad_bounds_offsets(self):
        for options in ['table_length_offset=8\n',
                        'table_length_offset=8\nblob_size_offset=8\n',
                        'table_length_offset=4\nblob_size_offset=12\n',
                        'table_length_offset=33\nblob_size_offset=12\n',
                        'table_length_offset=40\nblob_size_offset=12\n',
                        'table_length_offset=8\nblob_size_offset=40\n']:
            with self.subTest(options=options), tempfile.TemporaryDirectory() as directory:
                with self.assertRaises(ValueError):
                    self.build_fixture(Path(directory), manifest_extra=options)

    def test_builder_rejects_final_blob_over_limit_and_bad_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, 'final BLOB exceeds'):
                self.build_fixture(Path(directory), runtime_size=0x800000)
        scripts = [
            'id,japanese,english,note,cue,start,end,movie\na,原文,Caption,n,1,0,60,folder/é.CPK\n',
            'id,japanese,english,note,cue,start,end\na,原文,One,n,1,0,60\nb,原文,Two,n,1,30,90\n',
            'id,japanese,english,note,cue,start,end,movie\na,原文,One,n,1,0,60,a/GAME_00.CPK\nb,原文,Two,n,2,0,60,b/game_00.cpk\n',
        ]
        for script in scripts:
            with self.subTest(script=script), tempfile.TemporaryDirectory() as directory:
                with self.assertRaises((ValueError, UnicodeError)):
                    self.build_fixture(Path(directory), script=script)


if __name__ == '__main__':
    unittest.main()
