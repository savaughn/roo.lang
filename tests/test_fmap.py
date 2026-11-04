"""Synthetic FMAP v2 pack tests; no game image is required."""
import struct
import sys
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import eng_fmap


class FakeDisc:
    sector_count = 5000

    def __init__(self):
        self.sectors = {fad: bytes([fad & 255]) * 2048 for fad in range(150, 5150)}
        self.sectors[170] = bytes(range(256)) * 8
        self.ip = b''

    def identity(self):
        return b'TEST PRODUCT    ', 0x12345678

    def first(self):
        return 'FIRST.BIN', 160, 2048

    def file_bytes(self, fad, size):
        return self.read(fad)[:size]

    def read(self, fad):
        return self.sectors[fad]


def source_pack(disc, with_file=False, version=1):
    first = disc.file_bytes(160, 2048)
    mtch = disc.identity()[0] + struct.pack('<IIII', disc.identity()[1], zlib.crc32(first), 160, 2048)
    entr = struct.pack('<IHHI', 160, 0, 0, 0x06004000) + disc.read(160)[:12]
    sections = {b'MTCH': mtch, b'ENTR': entr,
                b'BLOB': struct.pack('<II', 0x02800000, 4) + b'blob',
                b'ZZZZ': b'keep opaque bytes'}
    if with_file:
        fad, fresh = 200, b'F' * 2048
        payload = struct.pack('<I', 1) + struct.pack('<IIII', fad, zlib.crc32(disc.read(fad)),
                                                       zlib.crc32(fresh), 20) + fresh
        sections[b'FILE'] = payload
    return eng_fmap.serialize_pack(sections, version=version)


class FmapTests(unittest.TestCase):
    def setUp(self):
        self.disc = FakeDisc()

    def test_v1_opaque_sections_and_v2_round_trip(self):
        v1 = source_pack(self.disc)
        version, sections = eng_fmap.parse_pack(v1)
        self.assertEqual(version, 1)
        self.assertEqual(sections[b'ZZZZ'], b'keep opaque bytes')
        v2 = eng_fmap.combine_replacements(v1, {300: b'A' * 2048}, self.disc)
        version, sections = eng_fmap.parse_pack(v2)
        self.assertEqual(version, 2)
        self.assertEqual(sections[b'ZZZZ'], b'keep opaque bytes')
        self.assertNotIn(b'FILE', sections)
        self.assertEqual(eng_fmap._decode_fmap_runs(sections[b'FMAP'])[0][0:2], (300, 1))

    def test_existing_file_conversion_override_and_large_run(self):
        v1 = source_pack(self.disc, with_file=True)
        combined = eng_fmap.combine_replacements(v1, {200: b'X' * 2048, **{
            fad: bytes([fad & 127]) * 2048 for fad in range(500, 800)
        }}, self.disc)
        version, sections = eng_fmap.parse_pack(combined)
        self.assertEqual(version, 2)
        self.assertNotIn(b'FILE', sections)
        runs = eng_fmap._decode_fmap_runs(sections[b'FMAP'])
        self.assertEqual([(r[0], r[1]) for r in runs], [(200, 1), (500, 300)])
        self.assertEqual(runs[0][3], b'X' * 2048)
        # Re-export from v2 validates the old run CRC and the new edit overrides it.
        combined = eng_fmap.combine_replacements(combined, {500: b'Y' * 2048}, self.disc)
        _, sections = eng_fmap.parse_pack(combined)
        self.assertEqual(eng_fmap._decode_fmap_runs(sections[b'FMAP'])[1][3][:1], b'Y')
        # Each data span begins at an absolute 512-byte boundary.
        _, _, offsets = eng_fmap.parse_pack_with_offsets(combined)
        payload = sections[b'FMAP']
        for i in range(2):
            off = struct.unpack_from('<I', payload, 4 + i * 20 + 8)[0]
            self.assertEqual((offsets[b'FMAP'] + off) % 512, 0)

    def test_crc_entry_and_replacement_validation(self):
        pack = source_pack(self.disc, with_file=True)
        with self.assertRaisesRegex(ValueError, 'ENTR'):
            eng_fmap.combine_replacements(pack, {160: b'X' * 2048}, self.disc)
        self.disc.sectors[200] = b'Q' * 2048
        with self.assertRaisesRegex(ValueError, 'source CRC'):
            eng_fmap.combine_replacements(pack, {201: b'X' * 2048}, self.disc)
        with self.assertRaisesRegex(ValueError, '2048-byte'):
            eng_fmap.combine_replacements(source_pack(self.disc), {202: b'x'}, self.disc)

    def test_fmap_bad_crc_bounds_and_absolute_alignment_rejected(self):
        pack = eng_fmap.combine_replacements(source_pack(self.disc), {300: b'A' * 2048}, self.disc)
        version, sections, offsets = eng_fmap.parse_pack_with_offsets(pack)
        fmap = bytearray(sections[b'FMAP'])
        data_off = struct.unpack_from('<I', fmap, 12)[0]
        fmap[data_off] ^= 1
        corrupt = dict(sections)
        corrupt[b'FMAP'] = bytes(fmap)
        with self.assertRaisesRegex(ValueError, 'replacement CRC'):
            eng_fmap.serialize_pack(corrupt, version)
        # Serializer/parser enforce absolute file alignment, not just local offset.
        bad = bytearray(sections[b'FMAP'])
        struct.pack_into('<I', bad, 12, data_off + 1)
        # Keep replacement CRC valid at the adjusted location by moving one byte.
        bad[data_off + 1:data_off + 2049] = bad[data_off:data_off + 2048]
        malformed = bytearray(pack)
        malformed[offsets[b'FMAP']:offsets[b'FMAP'] + len(bad)] = bad
        with self.assertRaises(ValueError):
            eng_fmap.parse_pack(bytes(malformed))
        bad_range = bytearray(sections[b'FMAP'])
        struct.pack_into('<I', bad_range, 12, len(bad_range) - 10)
        with self.assertRaisesRegex(ValueError, 'invalid FMAP run'):
            eng_fmap._decode_fmap_runs(bytes(bad_range))

        two_runs = eng_fmap.combine_replacements(source_pack(self.disc), {
            300: b'A' * 2048, 302: b'B' * 2048
        }, self.disc)
        _, sections, offsets = eng_fmap.parse_pack_with_offsets(two_runs)
        fmap = bytearray(sections[b'FMAP'])
        struct.pack_into('<I', fmap, 24, 300)  # second run overlaps the first
        raw = bytearray(two_runs)
        start = offsets[b'FMAP']
        raw[start:start + len(fmap)] = fmap
        with self.assertRaisesRegex(ValueError, 'invalid FMAP run'):
            eng_fmap.parse_pack(bytes(raw))

    def test_section_overlap_and_version_file_rule(self):
        v1 = source_pack(self.disc)
        damaged = bytearray(v1)
        struct.pack_into('<I', damaged, 12 + 12 + 4, 0)  # ENTR offset overlaps directory
        with self.assertRaises(ValueError):
            eng_fmap.parse_pack(bytes(damaged))
        sections = eng_fmap.parse_pack(source_pack(self.disc, with_file=True))[1]
        with self.assertRaisesRegex(ValueError, 'version 2'):
            eng_fmap.serialize_pack(sections, version=2)


if __name__ == '__main__':
    unittest.main()
