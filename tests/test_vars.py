"""VARS section tests: one pack serving several disc pressings (parse, check, dump, build)."""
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


class VarDisc:
    """Synthetic disc: 16 identity bytes, a chosen IP CRC, and a first-read file at FAD 160."""
    registry = {}

    def __init__(self, version='V1.000', ip_crc=0x11111111, tail=b'A', entry=b'\x01' * 12):
        self.ident = b'TEST ' + version.encode().ljust(11)[:11]
        assert len(self.ident) == 16
        self.ip_crc = ip_crc
        self.entry = entry
        self.first_sector = entry + bytes([0x55]) * 2036 + tail * 0 + b''
        self.first_sector = (entry + tail * 2036).ljust(2048, b'\0')[:2048]
        self.ip = bytearray(2048)
        struct.pack_into('>I', self.ip, 0xf0, 0x06004000)

    def identity(self):
        return self.ident, self.ip_crc

    def first(self):
        return 'FIRST.BIN', 160, 2048

    def file_bytes(self, fad, size):
        return self.read(fad)[:size]

    def read(self, fad):
        return self.first_sector if fad == 160 else bytes([fad & 255]) * 2048

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def fake_disc_factory(path):
    return VarDisc.registry[Path(path).name]


def blob(size=8):
    return struct.pack('<II', 0x02800000, size) + bytes(size)


def pack_with_vars(discs, word=4, with_disc=True, version=1, extra=None, variant_discs=None):
    """A pack built for discs[0] whose VARS lists every disc in `discs`."""
    records = [TRANS['identity_sections'](d, 0) for d in discs]
    sections = {b'MTCH': records[0][0], b'ENTR': records[0][1], b'BLOB': blob()}
    if with_disc:
        sections[b'DISC'] = struct.pack('<I', 0)
    sections[b'VARS'] = eng_fmap.vars_payload(word, records)
    sections.update(extra or {})
    return eng_fmap.serialize_pack(sections, version=version)


def run(func, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        func(*args)
    return out.getvalue()


class VarsPayloadTests(unittest.TestCase):
    def setUp(self):
        self.a = VarDisc('V1.000', 0x11111111)
        self.b = VarDisc('V1.001', 0x22222222, tail=b'B')
        self.ra = TRANS['identity_sections'](self.a, 0)
        self.rb = TRANS['identity_sections'](self.b, 0)

    def sections(self, **over):
        s = {b'MTCH': self.ra[0], b'ENTR': self.ra[1], b'BLOB': blob(), b'DISC': struct.pack('<I', 0)}
        s.update({k.encode(): v for k, v in over.items()})
        return s

    def test_none_without_vars(self):
        self.assertIsNone(eng_fmap.parse_vars(self.sections()))

    def test_round_trip(self):
        payload = eng_fmap.vars_payload(4, [self.ra, self.rb])
        self.assertEqual(len(payload), 8 + 2 * 56)
        self.assertEqual(struct.unpack_from('<II', payload), (4, 2))
        self.assertEqual(eng_fmap.parse_vars(self.sections(VARS=payload)), (4, [self.ra, self.rb]))
        none = eng_fmap.vars_payload(0xffffffff, [self.ra])
        self.assertEqual(eng_fmap.parse_vars(self.sections(VARS=none)), (0xffffffff, [self.ra]))

    def test_vars_payload_rules(self):
        with self.assertRaisesRegex(ValueError, 'count'):
            eng_fmap.vars_payload(4, [])
        with self.assertRaisesRegex(ValueError, 'count'):
            eng_fmap.vars_payload(4, [(bytes([i]) + self.ra[0][1:], self.ra[1]) for i in range(17)])
        eng_fmap.vars_payload(4, [(bytes([i]) + self.ra[0][1:], self.ra[1]) for i in range(16)])
        with self.assertRaisesRegex(ValueError, '32-byte MTCH'):
            eng_fmap.vars_payload(4, [(self.ra[0][:31], self.ra[1])])
        with self.assertRaisesRegex(ValueError, '32-byte MTCH'):
            eng_fmap.vars_payload(4, [(self.ra[0], self.ra[1] + b'x')])
        dup = (self.ra[0][:20] + bytes(12), self.rb[1])
        with self.assertRaisesRegex(ValueError, 'share a product'):
            eng_fmap.vars_payload(4, [self.ra, dup])

    def test_parse_rules(self):
        good = eng_fmap.vars_payload(4, [self.ra, self.rb])
        # record 0 differs from the pack's MTCH / ENTR
        with self.assertRaisesRegex(ValueError, 'record 0'):
            eng_fmap.parse_vars(self.sections(VARS=eng_fmap.vars_payload(4, [self.rb, self.ra])))
        with self.assertRaisesRegex(ValueError, 'record 0'):
            eng_fmap.parse_vars(self.sections(VARS=eng_fmap.vars_payload(4, [(self.ra[0], self.ra[1][:12] + bytes(12))])))
        with self.assertRaisesRegex(ValueError, 'record 0'):
            eng_fmap.parse_vars(self.sections(MTCH=self.rb[0], VARS=good))
        # duplicate 20-byte keys, built by hand because vars_payload refuses them
        dup = (self.ra[0][:20] + bytes(12), self.rb[1])
        raw = struct.pack('<II', 4, 2) + b''.join(m + e for m, e in [self.ra, dup])
        with self.assertRaisesRegex(ValueError, 'share a product'):
            eng_fmap.parse_vars(self.sections(VARS=raw))
        # no DISC: VARS also serves SD images, so it parses
        s = self.sections(VARS=good)
        del s[b'DISC']
        self.assertEqual(eng_fmap.parse_vars(s), (4, [self.ra, self.rb]))
        # word outside BLOB (data is 8 bytes) and non-zero word
        for word in (5, 8, 100):
            with self.assertRaisesRegex(ValueError, 'outside BLOB'):
                eng_fmap.parse_vars(self.sections(VARS=eng_fmap.vars_payload(word, [self.ra])))
        dirty = struct.pack('<II', 0x02800000, 8) + b'\0\0\0\0' + b'\1\0\0\0'
        with self.assertRaisesRegex(ValueError, 'not 0 in BLOB'):
            eng_fmap.parse_vars(self.sections(BLOB=dirty, VARS=good))
        # layout: count 0 / 17, wrong length, truncated, too short for a header
        for bad in (struct.pack('<II', 4, 0), struct.pack('<II', 4, 17) + bytes(17 * 56),
                    good + b'x', good[:-1], good[:8 + 56], good[:7], b''):
            with self.assertRaisesRegex(ValueError, 'layout mismatch'):
                eng_fmap.parse_vars(self.sections(VARS=bad))


class VarsPackTests(unittest.TestCase):
    def setUp(self):
        self.a = VarDisc('V1.000', 0x11111111)
        self.b = VarDisc('V1.001', 0x22222222, tail=b'B')
        self.c = VarDisc('V1.002', 0x33333333, tail=b'C')
        # same 16 identity bytes as `a`, different IP CRC and first-read file
        self.a2 = VarDisc('V1.000', 0x44444444, tail=b'D')
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, pack, name='p.lang'):
        path = self.dir / name
        path.write_bytes(pack)
        return path

    def check(self, pack, disc):
        return run(TRANS['check'], argparse.Namespace(pack=str(self.write(pack)), image=None, disc=disc))

    def test_serialize_parse_keeps_vars_bytes(self):
        pack = pack_with_vars([self.a, self.b, self.c])
        version, sections = eng_fmap.parse_pack(pack)
        want = eng_fmap.vars_payload(4, [TRANS['identity_sections'](d, 0) for d in (self.a, self.b, self.c)])
        self.assertEqual(sections[b'VARS'], want)
        self.assertEqual(eng_fmap.serialize_pack(sections, version=version), pack)
        # odd-sized neighbours so section padding lands on every alignment
        for extra in range(5):
            pack = pack_with_vars([self.a, self.b], extra={b'ZZZZ': b'x' * (extra * 37 + 1)})
            _, sections = eng_fmap.parse_pack(pack)
            self.assertEqual(sections[b'VARS'], eng_fmap.vars_payload(
                4, [TRANS['identity_sections'](d, 0) for d in (self.a, self.b)]))
            self.assertEqual(eng_fmap.serialize_pack(sections, version=1), pack)

    def test_check_picks_variant(self):
        pack = pack_with_vars([self.a, self.b])
        out_a = self.check(pack, self.a)
        self.assertIn('OK:', out_a)
        self.assertIn('Variant 0 of 2', out_a)
        self.assertLess(out_a.index('OK:'), out_a.index('Variant 0'))
        self.assertIn('Variant 1 of 2', self.check(pack, self.b))
        with self.assertRaisesRegex(ValueError, 'no variant matches'):
            self.check(pack, self.c)

    def test_check_same_identity_picks_by_crc(self):
        pack = pack_with_vars([self.a, self.a2, self.b])
        self.assertIn('Variant 0 of 3', self.check(pack, self.a))
        self.assertIn('Variant 1 of 3', self.check(pack, self.a2))
        # same identity bytes but an unknown IP CRC matches nothing
        stranger = VarDisc('V1.000', 0x99999999)
        with self.assertRaisesRegex(ValueError, 'no variant matches'):
            self.check(pack, stranger)

    def rebuild(self, pack, mutate):
        version, s = eng_fmap.parse_pack(pack)
        word, records = eng_fmap.parse_vars(s)
        records = [list(r) for r in records]
        mutate(records)
        s[b'VARS'] = eng_fmap.vars_payload(word, [tuple(r) for r in records])
        return eng_fmap.serialize_pack(s, version=version)

    def test_selected_record_is_what_gets_checked(self):
        pack = pack_with_vars([self.a, self.b])
        self.assertIn('Variant 1 of 2', self.check(pack, self.b))

        def bad_crc(records):  # wrong first-read CRC in record 1 only
            m = bytearray(records[1][0])
            struct.pack_into('<I', m, 20, struct.unpack_from('<I', m, 20)[0] ^ 1)
            records[1][0] = bytes(m)
        bad = self.rebuild(pack, bad_crc)
        with self.assertRaisesRegex(ValueError, 'disc CRC mismatch'):
            self.check(bad, self.b)
        self.assertIn('Variant 0 of 2', self.check(bad, self.a))  # record 0 is still fine

        def bad_entry(records):  # wrong original entry bytes in record 1 only
            records[1][1] = records[1][1][:12] + bytes(12)
        bad = self.rebuild(pack, bad_entry)
        with self.assertRaisesRegex(ValueError, 'entry original bytes mismatch'):
            self.check(bad, self.b)
        self.assertIn('Variant 0 of 2', self.check(bad, self.a))

        def bad_ip(records):  # record 1 claims a different IP CRC than its key
            m = bytearray(records[1][0])
            struct.pack_into('<I', m, 16, 0x1234)
            records[1][0] = bytes(m)
        with self.assertRaisesRegex(ValueError, 'no variant matches'):
            self.check(self.rebuild(pack, bad_ip), self.b)

    def test_no_vars_unchanged(self):
        m, e = TRANS['identity_sections'](self.a, 0)
        pack = eng_fmap.serialize_pack({b'MTCH': m, b'ENTR': e, b'BLOB': blob(),
                                        b'DISC': struct.pack('<I', 0)}, version=1)
        out = self.check(pack, self.a)
        self.assertIn('OK:', out)
        self.assertNotIn('Variant', out)
        dumped = run(TRANS['dump_pack'], pack)
        self.assertNotIn('VARS', dumped)
        self.assertIn('DISC: physical-disc pack', dumped)

    def test_dump_lists_variants(self):
        dumped = run(TRANS['dump_pack'], pack_with_vars([self.a, self.b]))
        self.assertIn('VARS: 2 variants, variant word 0x4 (BLOB data offset)', dumped)
        self.assertIn('VARS (120)', dumped)
        self.assertIn('  0: TEST V1.000, IP CRC 11111111', dumped)
        self.assertIn('  1: TEST V1.001, IP CRC 22222222', dumped)
        self.assertEqual(dumped.count('first read FAD 160 size 2048'), 2)
        none = run(TRANS['dump_pack'], pack_with_vars([self.a], word=0xffffffff))
        self.assertIn('VARS: 1 variants, variant word none', none)


class VarsBuildTests(unittest.TestCase):
    """build() with synthetic discs: Disc is replaced in the script's globals."""

    def setUp(self):
        g = TRANS['build'].__globals__
        original = g['Disc']
        g['Disc'] = fake_disc_factory
        self.addCleanup(g.__setitem__, 'Disc', original)
        VarDisc.registry = {
            'a.iso': VarDisc('V1.000', 0x11111111),
            'b.iso': VarDisc('V1.001', 0x22222222, tail=b'B'),
            'c.iso': VarDisc('V1.002', 0x33333333, tail=b'C'),
            'odd.iso': VarDisc('V1.003', 0x44444444, tail=b'E', entry=b'\x02' * 12),
        }
        self.addCleanup(VarDisc.registry.clear)
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        (self.dir / 'runtime.bin').write_bytes(bytes(32))

    def build(self, extra='', disc_word=True, variant_image=None):
        manifest = self.dir / 'pack.toml'
        manifest.write_text('image="a.iso"\nblob="runtime.bin"\n'
                            + ('disc_word_offset=0\n' if disc_word else '') + extra)
        output = self.dir / 'out.lang'
        output.unlink(missing_ok=True)
        run(TRANS['build'], argparse.Namespace(manifest=manifest, image=None, output=output,
                                               variant_image=variant_image))
        return eng_fmap.parse_pack(output.read_bytes())[1]

    def test_single_image_has_no_vars(self):
        self.assertNotIn(b'VARS', self.build())
        self.assertNotIn(b'VARS', self.build('variant_word_offset=4\n'))

    def test_variant_images_adds_vars(self):
        s = self.build('variant_images=["b.iso","c.iso"]\nvariant_word_offset=4\n')
        word, records = eng_fmap.parse_vars(s)
        self.assertEqual(word, 4)
        self.assertEqual(len(records), 3)
        self.assertEqual(records[0], (s[b'MTCH'], s[b'ENTR']))
        self.assertEqual([r[0][:16] for r in records], [VarDisc.registry[n].ident for n in ('a.iso', 'b.iso', 'c.iso')])
        self.assertEqual(records[1][1][8:], records[0][1][8:])

    def test_variant_word_none_by_default_and_cli_images(self):
        s = self.build(variant_image=['b.iso'])
        word, records = eng_fmap.parse_vars(s)
        self.assertEqual((word, len(records)), (0xffffffff, 2))
        s = self.build('variant_images=["b.iso"]\n', variant_image=['c.iso'])
        self.assertEqual(len(eng_fmap.parse_vars(s)[1]), 3)

    def test_built_pack_passes_check(self):
        s = self.build('variant_images=["b.iso"]\nvariant_word_offset=4\n')
        pack = self.dir / 'out.lang'
        out = run(TRANS['check'], argparse.Namespace(pack=str(pack), image=None, disc=VarDisc.registry['b.iso']))
        self.assertIn('Variant 1 of 2', out)

    def test_variants_without_disc_section(self):
        # SD-image packs take variants too: no DISC section is needed
        for s in (self.build('variant_images=["b.iso"]\n', disc_word=False),
                  self.build(disc_word=False, variant_image=['b.iso'])):
            self.assertNotIn(b'DISC', s)
            self.assertEqual(len(eng_fmap.parse_vars(s)[1]), 2)

    def test_rejections(self):
        with self.assertRaisesRegex(ValueError, 'entry address or original entry bytes differ'):
            self.build('variant_images=["odd.iso"]\n')
        with self.assertRaisesRegex(ValueError, 'outside BLOB'):
            self.build('variant_images=["b.iso"]\nvariant_word_offset=32\n')
        with self.assertRaisesRegex(ValueError, 'share a product'):
            VarDisc.registry['dup.iso'] = VarDisc('V1.000', 0x11111111, tail=b'Z')
            self.build('variant_images=["dup.iso"]\n')


if __name__ == '__main__':
    unittest.main()
