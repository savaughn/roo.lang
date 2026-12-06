"""VMAP tests: one SD-image pack with a run table (and XTND count) per pressing."""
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
import eng_fmap

TRANS = runpy.run_path(str(ROOT / 'tools/trans'))
S = 2048
NEW = b''.join(bytes([0xA0 + i]) * S for i in range(4))     # the shared translated file
ONLY_A = bytes([0x51]) * S
ONLY_B = bytes([0x52]) * S
APPENDED = bytes([0x77]) * (2 * S)


class MapDisc:
    """Synthetic data track: a first-read sector at FAD 160, 300 sectors, content by FAD and seed."""
    registry = {}
    sector_count = 300

    def __init__(self, version, ip_crc, seed, entry=b'\x01' * 12):
        self.ident = b'TEST ' + version.encode().ljust(11)[:11]
        self.ip_crc = ip_crc
        self.seed = seed
        self.entry = entry
        self.ip = bytearray(S)
        struct.pack_into('>I', self.ip, 0xf0, 0x06004000)

    def identity(self):
        return self.ident, self.ip_crc

    def first(self):
        return 'FIRST.BIN', 160, S

    def file_bytes(self, fad, size):
        return self.read(fad)[:size]

    def read(self, fad):
        if fad == 160:
            return (self.entry + bytes([self.seed]) * S)[:S]
        return bytes([(fad * 7 + self.seed) & 255]) * S

    def contains(self, fad):
        return 150 <= fad < 150 + self.sector_count

    def is_form1(self, fad):
        return True

    def close(self):
        pass


def source_pack(disc, blob=None, version=2):
    first = disc.read(160)
    mtch = disc.ident + struct.pack('<IIII', disc.ip_crc, zlib.crc32(first), 160, S)
    entr = struct.pack('<IHHI', 160, 0, 0, 0x06004000) + first[:12]
    blob = blob if blob is not None else struct.pack('<II', 0x02800000, 16) + bytes(16)
    return eng_fmap.serialize_pack({b'MTCH': mtch, b'ENTR': entr, b'BLOB': blob}, version=version)


def make_pack(disc, replacements, extra=0, blob=None):
    """Single-pressing v2 pack replacing {fad: data} (any number of sectors per fad)."""
    sectors = {}
    for fad, data in replacements.items():
        for i in range(len(data) // S):
            sectors[fad + i] = data[i * S:(i + 1) * S]
    view = eng_fmap.ExtendedDisc(disc, extra) if extra else disc
    pack = eng_fmap.combine_replacements(source_pack(disc, blob), sectors, view)
    if extra:
        version, parts = eng_fmap.parse_pack(pack)
        parts[b'XTND'] = struct.pack('<I', extra)
        pack = eng_fmap.serialize_pack(parts, version=2)
    return pack


def raw_pack(sections):
    """Serialize without realigning FMAP: for building malformed packs."""
    data = bytearray(eng_fmap.serialize_pack(sections, version=1))
    struct.pack_into('<H', data, 4, 2)
    return bytes(data)


def run(func, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        func(*args)
    return out.getvalue()


def records(sections, variant):
    off, runs, _ = eng_fmap._vmap_tables(sections)[variant]
    return eng_fmap._table_records(sections[b'FMAP'], off, runs)


class VmapBase(unittest.TestCase):
    def setUp(self):
        self.a = MapDisc('V1.000', 0x11111111, 1)
        self.b = MapDisc('V1.001', 0x22222222, 2)
        self.c = MapDisc('V1.002', 0x33333333, 3)
        # A: the file at 200, a run of its own at 230, two appended sectors (XTND 2)
        self.pa = make_pack(self.a, {200: NEW, 230: ONLY_A, 450: APPENDED}, extra=2)
        # B: the same translated file at 210, a different run of its own
        self.pb = make_pack(self.b, {210: NEW, 240: ONLY_B})
        self.merged = eng_fmap.merge_variants([self.pa, self.pb], 4)
        self.version, self.sections = eng_fmap.parse_pack(self.merged)

    def with_sections(self, **over):
        s = dict(self.sections)
        for key, value in over.items():
            if value is None:
                s.pop(key.encode())
            else:
                s[key.encode()] = value
        return s


class MergeTests(VmapBase):
    def test_layout_and_sections(self):
        self.assertEqual(self.version, 2)
        self.assertEqual(list(self.sections), [b'MTCH', b'ENTR', b'BLOB', b'VARS', b'FMAP', b'VMAP', b'XTND'])
        self.assertEqual(self.sections[b'MTCH'], eng_fmap.parse_pack(self.pa)[1][b'MTCH'])
        self.assertEqual(eng_fmap.parse_vars(self.sections)[0], 4)
        tables = eng_fmap._vmap_tables(self.sections)
        self.assertEqual(tables, [(4, 3, 2), (4 + 3 * 20, 2, 0)])
        # FMAP read alone is variant 0's table
        self.assertEqual(struct.unpack_from('<I', self.sections[b'FMAP'])[0], 3)
        self.assertEqual(eng_fmap._decode_fmap_runs(self.sections[b'FMAP']),
                         eng_fmap.variant_runs(self.sections, 0)[0])
        self.assertEqual(self.sections[b'XTND'], struct.pack('<I', 2))

    def test_shared_data_stored_once(self):
        r0, r1 = records(self.sections, 0), records(self.sections, 1)
        self.assertEqual([(r[0], r[1]) for r in r0], [(200, 4), (230, 1), (450, 2)])
        self.assertEqual([(r[0], r[1]) for r in r1], [(210, 4), (240, 1)])
        self.assertEqual(r0[0][2], r1[0][2])                      # same stored bytes
        self.assertEqual(r0[0][4], r1[0][4])
        fmap = self.sections[b'FMAP']
        first = min(r[2] for r in r0 + r1)
        # 4 shared + 1 + 1 + 2 appended sectors, nothing else
        self.assertEqual(len(fmap) - first, (4 + 1 + 1 + 2) * S)
        self.assertEqual(fmap.count(NEW), 1)
        # data starts on a 512-byte boundary of the file; tables are in front
        table_end = 4 + 5 * 20
        self.assertGreaterEqual(first, table_end)
        self.assertLess(first, table_end + 512)

    def test_each_variant_validates_against_its_own_disc_only(self):
        for index, own, other in ((0, self.a, self.b), (1, self.b, self.a)):
            extra = eng_fmap.variant_runs(self.sections, index)[1]
            view = eng_fmap.ExtendedDisc(own, extra) if extra else own
            eng_fmap.validate_replacements(self.sections, 2, view, 160, index)
            with self.assertRaisesRegex(ValueError, 'source CRC mismatch'):
                eng_fmap.validate_replacements(self.sections, 2, other, 160, index)
        # without a variant argument the plain FMAP (variant 0) is checked, as before
        eng_fmap.validate_replacements(self.sections, 2, eng_fmap.ExtendedDisc(self.a, 2), 160)

    def test_variant_specific_runs_and_replacement_bytes(self):
        runs0, x0 = eng_fmap.variant_runs(self.sections, 0)
        runs1, x1 = eng_fmap.variant_runs(self.sections, 1)
        self.assertEqual((x0, x1), (2, 0))
        self.assertEqual([r[3] for r in runs0], [NEW, ONLY_A, APPENDED])
        self.assertEqual([r[3] for r in runs1], [NEW, ONLY_B])
        with self.assertRaisesRegex(ValueError, 'variant 2'):
            eng_fmap.variant_runs(self.sections, 2)

    def test_per_variant_xtnd(self):
        # variant 0 (XTND 2) validated on the plain disc must fail: FAD 450 is not there
        with self.assertRaises(ValueError):
            eng_fmap.validate_replacements(self.sections, 2, self.a, 160, 0)
        # and the other way round: variant 1 needs no extension
        eng_fmap.validate_replacements(self.sections, 2, self.b, 160, 1)
        # variant 1 with XTND, variant 0 without
        merged = eng_fmap.merge_variants([make_pack(self.b, {210: NEW}),
                                          make_pack(self.a, {200: NEW, 450: APPENDED}, extra=2)])
        _, s = eng_fmap.parse_pack(merged)
        self.assertNotIn(b'XTND', s)
        self.assertEqual([t[2] for t in eng_fmap._vmap_tables(s)], [0, 2])

    def test_subrange_of_longer_run_is_shared(self):
        tail = NEW[2 * S:]
        pc = make_pack(self.c, {220: tail})
        merged = eng_fmap.merge_variants([self.pa, self.pb, pc])
        _, s = eng_fmap.parse_pack(merged)
        r0, r2 = records(s, 0), records(s, 2)
        self.assertEqual(r2[0][2], r0[0][2] + 2 * S)
        self.assertEqual(len(s[b'FMAP']) - min(r[2] for r in r0), (4 + 1 + 1 + 2) * S)
        self.assertEqual(eng_fmap.variant_runs(s, 2)[0][0][3], tail)

    def test_single_pack_merge(self):
        merged = eng_fmap.merge_variants([self.pb])
        _, s = eng_fmap.parse_pack(merged)
        self.assertEqual(eng_fmap.parse_vars(s)[0], 0xffffffff)
        self.assertEqual(eng_fmap.variant_runs(s, 0)[0], eng_fmap.variant_runs(eng_fmap.parse_pack(self.pb)[1], 0)[0])

    def test_merge_without_fmap_makes_plain_vars_pack(self):
        merged = eng_fmap.merge_variants([source_pack(self.a), source_pack(self.b)])
        _, s = eng_fmap.parse_pack(merged)
        self.assertEqual(sorted(s), [b'BLOB', b'ENTR', b'MTCH', b'VARS'])
        self.assertEqual(len(eng_fmap.parse_vars(s)[1]), 2)
        self.assertEqual(eng_fmap.variant_runs(s, 1), ([], 0))

    def test_refusals(self):
        def sections_of(pack, **over):
            version, s = eng_fmap.parse_pack(pack)
            for key, value in over.items():
                s[key.encode()] = value
            return eng_fmap.serialize_pack(s, version=version)

        pb2 = make_pack(self.b, {210: NEW})
        with self.assertRaisesRegex(ValueError, 'section BLOB'):
            eng_fmap.merge_variants([self.pa, sections_of(pb2, BLOB=struct.pack('<II', 0x02800000, 4) + bytes(4))])
        with self.assertRaisesRegex(ValueError, 'section PTCH'):
            eng_fmap.merge_variants([self.pa, sections_of(pb2, PTCH=b'\0\0\0\0')])
        with self.assertRaisesRegex(ValueError, 'already has VARS'):
            eng_fmap.merge_variants([self.merged, pb2])
        with self.assertRaisesRegex(ValueError, 'already has VARS'):
            eng_fmap.merge_variants([self.pa, self.merged])
        odd = MapDisc('V1.003', 0x44444444, 4, entry=b'\x02' * 12)
        with self.assertRaisesRegex(ValueError, 'original entry bytes differ'):
            eng_fmap.merge_variants([self.pa, make_pack(odd, {210: NEW})])
        entr = bytearray(eng_fmap.parse_pack(pb2)[1][b'ENTR'])
        entr[8:12] = struct.pack('<I', 0x06004002)
        with self.assertRaisesRegex(ValueError, 'entry address'):
            eng_fmap.merge_variants([self.pa, sections_of(pb2, ENTR=bytes(entr))])
        with self.assertRaisesRegex(ValueError, 'share a product'):
            eng_fmap.merge_variants([self.pa, make_pack(self.a, {210: NEW})])
        many = [make_pack(MapDisc('V1.%03d' % i, 0x1000 + i, i % 200), {210: NEW}) for i in range(17)]
        eng_fmap.merge_variants(many[:16])
        with self.assertRaisesRegex(ValueError, 'variant count'):
            eng_fmap.merge_variants(many)
        with self.assertRaisesRegex(ValueError, 'variant count'):
            eng_fmap.merge_variants([])
        with self.assertRaisesRegex(ValueError, 'variant word offset outside BLOB'):
            eng_fmap.merge_variants([self.pa, pb2], 13)
        with self.assertRaisesRegex(ValueError, 'variant word offset outside BLOB'):
            eng_fmap.merge_variants([self.pa, pb2], 0xfffffffe)
        dirty = struct.pack('<II', 0x02800000, 16) + b'\0\0\0\0' + b'\1\0\0\0' + bytes(8)
        pa_d = make_pack(self.a, {200: NEW}, blob=dirty)
        pb_d = make_pack(self.b, {210: NEW}, blob=dirty)
        eng_fmap.merge_variants([pa_d, pb_d], 0)
        with self.assertRaisesRegex(ValueError, 'not 0 in BLOB'):
            eng_fmap.merge_variants([pa_d, pb_d], 4)
        eng_fmap.merge_variants([pa_d, pb_d], 12)
        with self.assertRaisesRegex(ValueError, 'some packs have FMAP'):
            eng_fmap.merge_variants([self.pa, source_pack(self.b)])
        with self.assertRaisesRegex(ValueError, 'some packs have FMAP'):
            eng_fmap.merge_variants([source_pack(self.a), pb2])
        with self.assertRaisesRegex(ValueError, 'not version 2'):
            eng_fmap.merge_variants([source_pack(self.a), source_pack(self.b, version=1)])


class RoundTripTests(VmapBase):
    def test_parse_serialize_is_identical(self):
        self.assertEqual(eng_fmap.serialize_pack(self.sections, version=2), self.merged)

    def test_alignment_at_every_file_offset(self):
        for pad in range(0, 600, 37):
            sections = {b'MTCH': self.sections[b'MTCH'], b'ENTR': self.sections[b'ENTR'],
                        b'BLOB': self.sections[b'BLOB'], b'ZZZZ': b'z' * (pad + 1)}
            sections.update({t: self.sections[t] for t in (b'VARS', b'FMAP', b'VMAP', b'XTND')})
            pack = eng_fmap.serialize_pack(sections, version=2)
            version, parsed, offsets = eng_fmap.parse_pack_with_offsets(pack)     # checks alignment
            for index in (0, 1):
                self.assertEqual(eng_fmap.variant_runs(parsed, index), eng_fmap.variant_runs(self.sections, index))
                for _, _, data_off, _, _ in records(parsed, index):
                    self.assertEqual((offsets[b'FMAP'] + data_off) % 512, 0)
            self.assertEqual(eng_fmap.serialize_pack(parsed, version=2), pack)
            self.assertEqual(parsed[b'VMAP'], self.sections[b'VMAP'])

    def test_unaligned_input_is_realigned(self):
        # data moved 100 bytes later: serialize_pack puts it back on the boundary and keeps sharing
        fmap = bytearray(self.sections[b'FMAP'])
        first = min(r[2] for v in (0, 1) for r in records(self.sections, v))
        moved = bytearray(fmap[:first] + bytes(100) + fmap[first:])
        for off, runs, _ in eng_fmap._vmap_tables(self.sections):
            for i in range(runs):
                at = off + i * 20 + 8
                struct.pack_into('<I', moved, at, struct.unpack_from('<I', moved, at)[0] + 100)
        pack = eng_fmap.serialize_pack(self.with_sections(FMAP=bytes(moved)), version=2)
        _, parsed = eng_fmap.parse_pack(pack)
        for index in (0, 1):
            self.assertEqual(eng_fmap.variant_runs(parsed, index), eng_fmap.variant_runs(self.sections, index))
        self.assertEqual(records(parsed, 0)[0][2], records(parsed, 1)[0][2])


class MalformedTests(VmapBase):
    def fmap_edit(self, variant, run, field, value):
        fmap = bytearray(self.sections[b'FMAP'])
        off = eng_fmap._vmap_tables(self.sections)[variant][0] + run * 20 + field * 4
        struct.pack_into('<I', fmap, off, value)
        return bytes(fmap)

    def parse_with(self, **over):
        return eng_fmap.parse_pack(raw_pack(self.with_sections(**over)))

    def test_raw_baseline_parses(self):
        self.assertEqual(self.parse_with()[1], self.sections)

    def test_wrong_length(self):
        vmap = self.sections[b'VMAP']
        for bad in (vmap + bytes(12), vmap[:-4], vmap + b'x'):
            with self.assertRaisesRegex(ValueError, 'VMAP layout mismatch'):
                self.parse_with(VMAP=bad)

    def test_counts(self):
        v = bytearray(self.sections[b'VMAP'])
        for runs in (0, 513):
            struct.pack_into('<I', v, 4, runs)
            with self.assertRaisesRegex(ValueError, 'run count'):
                self.parse_with(VMAP=bytes(v))
        struct.pack_into('<I', v, 4, 3)
        struct.pack_into('<I', v, 8, 262145)
        with self.assertRaisesRegex(ValueError, 'XTND count'):
            self.parse_with(VMAP=bytes(v))

    def test_table_outside_fmap(self):
        v = bytearray(self.sections[b'VMAP'])
        struct.pack_into('<I', v, 12, len(self.sections[b'FMAP']) - 10)
        with self.assertRaisesRegex(ValueError, 'outside FMAP'):
            self.parse_with(VMAP=bytes(v))

    def test_data_inside_table(self):
        with self.assertRaisesRegex(ValueError, 'invalid FMAP run'):
            self.parse_with(FMAP=self.fmap_edit(1, 0, 2, 4))
        with self.assertRaisesRegex(ValueError, 'invalid FMAP run'):      # inside variant 1's own table
            self.parse_with(FMAP=self.fmap_edit(1, 1, 2, 4 + 3 * 20))

    def test_data_outside_fmap(self):
        with self.assertRaisesRegex(ValueError, 'invalid FMAP run'):
            self.parse_with(FMAP=self.fmap_edit(1, 1, 2, len(self.sections[b'FMAP'])))

    def test_misaligned_data(self):
        # move the whole data area 4 bytes later in FMAP, keeping every record consistent
        fmap = self.sections[b'FMAP']
        first = min(r[2] for v in (0, 1) for r in records(self.sections, v))
        moved = bytearray(fmap[:first] + bytes(4) + fmap[first:])
        for off, runs, _ in eng_fmap._vmap_tables(self.sections):
            for i in range(runs):
                at = off + i * 20 + 8
                struct.pack_into('<I', moved, at, struct.unpack_from('<I', moved, at)[0] + 4)
        with self.assertRaisesRegex(ValueError, 'not 512-byte aligned'):
            self.parse_with(FMAP=bytes(moved))

    def test_replacement_crc(self):
        fmap = bytearray(self.sections[b'FMAP'])
        fmap[-1] ^= 1
        with self.assertRaisesRegex(ValueError, 'CRC mismatch'):
            self.parse_with(FMAP=bytes(fmap))

    def test_order_and_overlap(self):
        with self.assertRaisesRegex(ValueError, 'invalid FMAP run'):      # variant 0 run 1 starts inside run 0
            self.parse_with(FMAP=self.fmap_edit(0, 1, 0, 201))

    def test_missing_vars_or_fmap(self):
        with self.assertRaisesRegex(ValueError, 'VMAP needs VARS and FMAP'):
            self.parse_with(VARS=None)
        with self.assertRaisesRegex(ValueError, 'VMAP needs VARS and FMAP'):
            self.parse_with(FMAP=None)

    def test_entry_sector(self):
        with self.assertRaisesRegex(ValueError, 'variant 1 replaces the ENTR sector'):
            self.parse_with(FMAP=self.fmap_edit(1, 0, 0, 159))     # run 159..162 covers FAD 160

    def test_xtnd_must_match_variant_zero(self):
        with self.assertRaisesRegex(ValueError, 'XTND'):
            self.parse_with(XTND=struct.pack('<I', 3))
        # variant 0 without XTND and a stray section
        _, s = eng_fmap.parse_pack(eng_fmap.merge_variants([make_pack(self.b, {210: NEW}), self.pa]))
        s[b'XTND'] = struct.pack('<I', 2)
        with self.assertRaisesRegex(ValueError, 'XTND'):
            eng_fmap.parse_pack(eng_fmap.serialize_pack(s, version=2))

    def test_vmap_in_version_1_is_opaque(self):
        data = bytearray(raw_pack(self.with_sections(VMAP=b'xyz')))
        struct.pack_into('<H', data, 4, 1)
        self.assertIn(b'VMAP', eng_fmap.parse_pack(bytes(data))[1])


class PlainPackTests(VmapBase):
    def test_vars_without_disc_parses(self):
        s = dict(eng_fmap.parse_pack(self.pb)[1])
        s[b'VARS'] = eng_fmap.vars_payload(4, [(s[b'MTCH'], s[b'ENTR'])])
        self.assertNotIn(b'DISC', s)
        _, parsed = eng_fmap.parse_pack(eng_fmap.serialize_pack(s, version=2))
        self.assertEqual(eng_fmap.parse_vars(parsed)[0], 4)
        # VARS without VMAP: every variant uses the plain FMAP
        runs = eng_fmap.variant_runs(parsed, 0)[0]
        self.assertEqual([(r[0], r[1]) for r in runs], [(210, 4), (240, 1)])

    def test_plain_pack_unchanged(self):
        version, s = eng_fmap.parse_pack(self.pb)
        self.assertNotIn(b'VMAP', s)
        self.assertEqual(eng_fmap.serialize_pack(s, version=version), self.pb)
        runs, extra = eng_fmap.variant_runs(s)
        self.assertEqual(extra, 0)
        self.assertEqual(runs, eng_fmap._decode_fmap_runs(s[b'FMAP']))
        eng_fmap.validate_replacements(s, 2, self.b, 160)
        eng_fmap.validate_replacements(s, 2, self.b, 160, 0)        # variant without VMAP: plain FMAP
        with self.assertRaises(ValueError):
            eng_fmap.validate_replacements(s, 2, self.a, 160)
        self.assertEqual(eng_fmap.variant_runs(eng_fmap.parse_pack(self.pa)[1])[1], 2)
        self.assertEqual(eng_fmap.variant_runs({}, 0, 1), ([], 0))


class CliTests(VmapBase):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def check(self, pack, disc):
        path = self.dir / 'p.lang'
        path.write_bytes(pack)
        return run(TRANS['check'], argparse.Namespace(pack=str(path), image=None, disc=disc))

    def test_check_uses_each_variants_runs_and_xtnd(self):
        self.assertIn('Variant 0 of 2', self.check(self.merged, self.a))
        self.assertIn('Variant 1 of 2', self.check(self.merged, self.b))
        # variant 1's runs are checked on their own: break only its source CRC
        fmap = bytearray(self.sections[b'FMAP'])
        at = eng_fmap._vmap_tables(self.sections)[1][0] + 12
        struct.pack_into('<I', fmap, at, struct.unpack_from('<I', fmap, at)[0] ^ 1)
        bad = eng_fmap.serialize_pack(self.with_sections(FMAP=bytes(fmap)), version=2)
        self.assertIn('Variant 0 of 2', self.check(bad, self.a))
        with self.assertRaisesRegex(ValueError, 'FMAP source CRC mismatch'):
            self.check(bad, self.b)

    def test_dump_reports_sharing(self):
        out = run(TRANS['dump_pack'], self.merged)
        self.assertIn('VMAP: per-variant replacement runs', out)
        self.assertIn('  0: 3 runs, 7 sectors, XTND 2', out)
        self.assertIn('  1: 2 runs, 5 sectors, XTND 0', out)
        self.assertIn(f'stored replacement data {8 * S} bytes; sum over variants {12 * S} bytes ({4 * S} shared)', out)
        self.assertNotIn('VMAP', run(TRANS['dump_pack'], self.pb))

    def test_merge_command(self):
        g = TRANS['check'].__globals__
        original = g['Disc']
        MapDisc.registry = {'a.iso': self.a, 'b.iso': self.b}
        g['Disc'] = lambda path: MapDisc.registry[Path(path).name]
        self.addCleanup(g.__setitem__, 'Disc', original)
        (self.dir / 'a.lang').write_bytes(self.pa)
        (self.dir / 'b.lang').write_bytes(self.pb)
        out = self.dir / 'm.lang'
        args = argparse.Namespace(output=str(out), variant_word='4',
                                  pack=[[str(self.dir / 'a.lang'), 'a.iso'], [str(self.dir / 'b.lang'), 'b.iso']])
        text = run(TRANS['merge'], args)
        self.assertEqual(out.read_bytes(), self.merged)
        self.assertIn('2 variants', text)
        args.variant_word = 'none'
        run(TRANS['merge'], args)
        self.assertEqual(eng_fmap.parse_vars(eng_fmap.parse_pack(out.read_bytes())[1])[0], 0xffffffff)
        # a pack is checked against its own image first
        args.pack[1][1] = 'a.iso'
        with self.assertRaises(ValueError):
            run(TRANS['merge'], args)


if __name__ == '__main__':
    unittest.main()
