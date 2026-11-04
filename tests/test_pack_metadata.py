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
    def test_builder_emits_layout_metadata_and_profile(self):
        build = TRANS['build']
        original = build.__globals__['Disc']
        build.__globals__['Disc'] = FakeDisc
        self.addCleanup(build.__globals__.__setitem__, 'Disc', original)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'runtime.bin').write_bytes(bytes(32))
            (root / 'script.csv').write_text('id,japanese,english,note,cue,start,end\nopening,原文,Caption,keep,1,0,60\n')
            manifest = root / 'pack.toml'
            manifest.write_text('image="test.iso"\nblob="runtime.bin"\nscript="script.csv"\nsubtitle_table_address_offset=4\n')
            pack = root / 'pack.eng'
            build(argparse.Namespace(manifest=manifest, image=None, output=pack))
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


if __name__ == '__main__':
    unittest.main()
