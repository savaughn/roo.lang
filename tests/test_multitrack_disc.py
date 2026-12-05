"""Synthetic multi-track CUE/BIN tests for saturn_disc.Disc and FMAP Track 2 replacements."""
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import eng_fmap
from saturn_disc import Disc

T1_SECTORS = 200
PREGAP = 225


def raw_sector(mode, payload, form2=False, last=False):
    sync = b'\x00' + b'\xff' * 10 + b'\x00'
    if mode == 1:
        return sync + b'\0\0\0\x01' + payload + bytes(288)
    sub = bytes([0, 0, 0x20 if form2 else 0x88 if last else 0x08, 0])
    return sync + b'\0\0\0\x02' + sub + sub + payload + bytes(280)


def make_disc(root: Path, third_track=True, form2_at=None):
    t1 = bytearray()
    for i in range(T1_SECTORS):
        payload = bytes([i & 255]) * 2048
        if i == 0:
            payload = b'SEGA SEGASATURN ' + b'TEST PRODUCT    '[:16] + payload[32:]
        t1 += raw_sector(1, payload)
    t2 = bytearray()
    for i in range(PREGAP):
        t2 += raw_sector(2, bytes(2048))
    for i in range(30):
        t2 += raw_sector(2, bytes([0x80 + i]) * 2048, form2=(i == form2_at), last=(i == 29))
    (root / 't1.bin').write_bytes(t1)
    (root / 't2.bin').write_bytes(t2)
    cue = ('FILE "t1.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
           'FILE "t2.bin" BINARY\n  TRACK 02 MODE2/2352\n    INDEX 00 00:00:00\n    INDEX 01 00:03:00\n')
    if third_track:
        (root / 't3.bin').write_bytes(bytes(2352 * 40))
        cue += 'FILE "t3.bin" BINARY\n  TRACK 03 AUDIO\n    INDEX 00 00:00:00\n    INDEX 01 00:00:30\n'
    (root / 'disc.cue').write_text(cue)
    return root / 'disc.cue'


def source_pack(disc):
    first_fad = 160
    first = disc.file_bytes(first_fad, 2048)
    ident, ip_crc = disc.identity()
    mtch = ident + struct.pack('<IIII', ip_crc, zlib.crc32(first), first_fad, 2048)
    entr = struct.pack('<IHHI', first_fad, 0, 0, 0x06004000) + disc.read(first_fad)[:12]
    return eng_fmap.serialize_pack({b'MTCH': mtch, b'ENTR': entr,
                                    b'BLOB': struct.pack('<II', 0x02800000, 4) + b'blob'}, version=1)


class MultiTrackDiscTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cue = make_disc(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_track_map_and_legacy_sector_count(self):
        with Disc(self.cue) as disc:
            self.assertEqual(disc.sector_count, T1_SECTORS)
            self.assertEqual([t.number for t in disc.tracks], [1, 2, 3])
            t2 = disc.tracks[1]
            self.assertEqual(t2.fad_start, 150 + T1_SECTORS)
            # INDEX 01 of Track 2 (00:03:00 = 225 sectors) sits 225 sectors after its file start
            self.assertEqual(t2.fad_start + PREGAP, 150 + T1_SECTORS + PREGAP)
            self.assertEqual(disc.read(150 + T1_SECTORS + PREGAP)[:3], b'\x80\x80\x80')
            self.assertEqual(disc.read(150 + T1_SECTORS + PREGAP + 7)[0], 0x87)
            self.assertEqual(disc.read(160)[0], 10)
            self.assertTrue(disc.contains(150 + T1_SECTORS + PREGAP + 29))
            self.assertFalse(disc.contains(150 + T1_SECTORS + PREGAP + 30))  # audio track
            self.assertFalse(disc.contains(149))
            with self.assertRaises(ValueError):
                disc.read(150 + T1_SECTORS + PREGAP + 30)

    def test_missing_audio_file_is_tolerated(self):
        (self.root / 't3.bin').unlink()
        with Disc(self.cue) as disc:
            self.assertEqual(len(disc.tracks), 3)
            self.assertEqual(disc.tracks[2].sectors, 0)
            self.assertTrue(disc.contains(150 + T1_SECTORS + PREGAP))

    def test_track2_replacement_pack_and_bounds(self):
        with Disc(self.cue) as disc:
            fad = 150 + T1_SECTORS + PREGAP + 4
            new = bytes([0x55]) * 2048
            pack = eng_fmap.combine_replacements(source_pack(disc), {fad: new, fad + 1: new}, disc)
            version, sections = eng_fmap.parse_pack(pack)
            self.assertEqual(version, 2)
            (start, count, old_crc, data), = eng_fmap._decode_fmap_runs(sections[b'FMAP'])
            self.assertEqual((start, count), (fad, 2))
            self.assertEqual(old_crc, zlib.crc32(disc.read(fad) + disc.read(fad + 1)))
            self.assertEqual(data, new * 2)
            sections_b = {tag: sections[tag] for tag in sections}
            eng_fmap.validate_replacements(sections_b, 2, disc, 160)
            # stale old-CRC against a different Track 2 is rejected
            with Disc(self.cue) as other:
                raw = bytearray((self.root / 't2.bin').read_bytes())
                raw[(PREGAP + 4) * 2352 + 30] ^= 1
                (self.root / 't2.bin').write_bytes(raw)
            with Disc(self.cue) as changed:
                with self.assertRaises(ValueError):
                    eng_fmap.validate_replacements(sections_b, 2, changed, 160)
            for bad in (fad + 100, 149, 150 + T1_SECTORS + PREGAP + 30):
                with self.assertRaises(ValueError):
                    eng_fmap.combine_replacements(source_pack(disc), {bad: new}, disc)

    def test_form2_sector_rejected(self):
        make_disc(self.root, form2_at=4)
        with Disc(self.cue) as disc:
            fad = 150 + T1_SECTORS + PREGAP + 4
            self.assertFalse(disc.is_form1(fad))
            with self.assertRaises(ValueError):
                eng_fmap.combine_replacements(source_pack(disc), {fad: bytes(2048)}, disc)

    def test_single_bin_multi_track(self):
        t1 = (self.root / 't1.bin').read_bytes()
        t2 = (self.root / 't2.bin').read_bytes()
        (self.root / 'one.bin').write_bytes(t1 + t2)
        (self.root / 'one.cue').write_text(
            'FILE "one.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
            '  TRACK 02 MODE2/2352\n    INDEX 00 00:02:50\n    INDEX 01 00:05:50\n')
        # T1 = 200 sectors = 00:02:50; Track 2 INDEX 00 follows immediately
        with Disc(self.root / 'one.cue') as disc:
            self.assertEqual(disc.tracks[1].fad_start, 150 + T1_SECTORS)
            self.assertEqual(disc.read(150 + T1_SECTORS + PREGAP)[0], 0x80)


if __name__ == '__main__':
    unittest.main()


class Mode2SectorTests(unittest.TestCase):
    def test_rebuild_is_deterministic_and_keeps_headers(self):
        from saturn_disc import mode2_form1_sector
        raw = raw_sector(2, bytes(range(256)) * 8)
        new = mode2_form1_sector(raw, b'\x5a' * 2048)
        self.assertEqual(new[:24], raw[:24])
        self.assertEqual(new[24:2072], b'\x5a' * 2048)
        self.assertEqual(mode2_form1_sector(new, b'\x5a' * 2048), new)
        self.assertNotEqual(new[2072:], raw[2072:])
        with self.assertRaises(ValueError):
            mode2_form1_sector(raw_sector(2, bytes(2048), form2=True), bytes(2048))
