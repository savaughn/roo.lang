"""Tests for the contributor-owned executable SDK and pack boundary."""
import argparse
import hashlib
import ctypes
import subprocess
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'tests'))
import eng_fmap
import executable_sdk as sdk
import runpy
from saturn_disc import Disc
from test_combined_export import make_iso

TRANS = runpy.run_path(str(ROOT / 'tools/trans'))


def elf32(segments=None, *, entry=sdk.BASE, flags=2, kind=2, machine=42,
          phoff=52, phentsize=32, phnum=None, shoff=0, shentsize=0,
          shnum=0, shstr=0):
    segments = segments or [(sdk.BASE, b'EXEC', 8, 5, 1)]
    phnum = len(segments) if phnum is None else phnum
    headers = bytearray(max(52, phoff + max(0, phnum) * 32, 256))
    headers[:16] = b'\x7fELF\x01\x02\x01' + bytes(9)
    struct.pack_into('>HHIIIIIHHHHHH', headers, 16, kind, machine, 1, entry,
                     phoff, shoff, flags, 52, phentsize, phnum, shentsize,
                     shnum, shstr)
    filedata = bytearray(headers)
    for i, (address, content, memsz, perms, align) in enumerate(segments):
        offset = len(filedata)
        filedata.extend(content)
        struct.pack_into('>IIIIIIII', filedata, phoff + i * 32, 1, offset,
                         address, address, len(content), memsz, perms, align)
    return bytes(filedata)


def elf_with_bootinfo(*, magic=sdk.BOOT_MAGIC, size=sdk.BOOT_SIZE,
                      symbol_value=sdk.BASE + 16, reloc=False):
    payload = bytearray(64)
    struct.pack_into('>II', payload, 16, magic, size)
    raw = bytearray(elf32([(sdk.BASE, payload, 64, 5, 1)]))
    segment_offset = 256
    # Rebuild cleanly: elf32 starts segment data after a fixed 256-byte header.
    strings = b'\0_roo_boot_info\0'
    str_off = len(raw)
    raw.extend(strings)
    sym_off = len(raw)
    raw.extend(bytes(16))
    raw.extend(struct.pack('>IIIBBH', 1, symbol_value, sdk.BOOT_SIZE,
                           0x10, 0, 3))
    # Existing section 3 is the allocated boot-info payload.
    raw.extend(bytes(40))
    alloc_section = 3
    reloc_off = None
    shnum = 4
    if reloc:
        reloc_off = len(raw)
        raw.extend(bytes(8))
        shnum = 5
    shoff = len(raw)
    raw.extend(bytes(40 * shnum))
    # NULL, string table, symbol table, allocated payload, optional relocation.
    struct.pack_into('>IIIIIIIIII', raw, shoff + 40, 0, 3, 0, 0,
                     str_off, len(strings), 0, 0, 1, 0)
    struct.pack_into('>IIIIIIIIII', raw, shoff + 80, 0, 2, 0, 0,
                     sym_off, 32, 1, 0, 4, 16)
    struct.pack_into('>IIIIIIIIII', raw, shoff + 120, 0, 1, 2,
                     sdk.BASE + 16, segment_offset + 16, sdk.BOOT_SIZE,
                     0, 0, 4, 0)
    if reloc:
        struct.pack_into('>IIIIIIIIII', raw, shoff + 160, 0, 9, 0, 0,
                         reloc_off, 8, 2, alloc_section, 4, 8)
    struct.pack_into('>I', raw, 32, shoff)
    struct.pack_into('>HHH', raw, 46, 40, shnum, 0)
    return bytes(raw)


class ExecutableElfTests(unittest.TestCase):
    def test_loads_file_bytes_bss_and_sparse_segments_without_sections(self):
        raw = elf32([(sdk.BASE, b'ABCD', 8, 5, 1),
                     (sdk.BASE + 16, b'xy', 3, 4, 1)])
        blob, symbols = sdk.read_elf(raw)
        self.assertEqual(blob, b'ABCD' + bytes(4) + bytes(8) + b'xy' + bytes(1))
        self.assertEqual(symbols, {})

    def test_rejects_malformed_target_and_segments(self):
        bad = [
            b'not elf', elf32(kind=3), elf32(machine=3), elf32(flags=4),
            elf32(entry=sdk.BASE + 2),
            elf32(phentsize=31), elf32(phnum=0),
            elf32([(sdk.BASE, b'abc', 2, 5, 1)]),
            elf32([(sdk.BASE, b'abc', 4, 5, 1),
                   (sdk.BASE + 2, b'z', 1, 4, 1)]),
            elf32([(sdk.BASE + sdk.LIMIT, b'x', 2, 5, 1)]),
            elf32([(sdk.BASE, b'EXEC', 4, 4, 1)]),
            elf32([(sdk.BASE, b'EXEC', 4, 5, 3)]),
        ]
        dynamic = bytearray(elf32())
        struct.pack_into('>I', dynamic, 52, 2)
        bad.append(bytes(dynamic))
        for raw in bad:
            with self.subTest(raw=raw[:20]), self.assertRaises(ValueError):
                sdk.read_elf(raw)
        outside = bytearray(elf32())
        struct.pack_into('>I', outside, 28, 0xfffffff0)
        with self.assertRaises(ValueError):
            sdk.read_elf(bytes(outside))

    def test_accepts_sh1_instruction_subset_as_saturn_compatible(self):
        blob, _ = sdk.read_elf(elf32(flags=1))
        self.assertEqual(blob[:4], b'EXEC')

    def test_rejects_bad_section_tables_symbols_and_allocated_relocations(self):
        bad = bytearray(elf_with_bootinfo())
        struct.pack_into('>I', bad, 32, 0xfffffff0)
        with self.assertRaises(ValueError):
            sdk.read_elf(bytes(bad))
        bad = bytearray(elf_with_bootinfo())
        shoff = struct.unpack_from('>I', bad, 32)[0]
        struct.pack_into('>I', bad, shoff + 80 + 36, 8)  # malformed symbol entsize
        with self.assertRaises(ValueError):
            sdk.read_elf(bytes(bad))
        with self.assertRaisesRegex(ValueError, 'relocations'):
            sdk.read_elf(elf_with_bootinfo(reloc=True))


class ExecutablePackTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.image = self.root / 'fixture.iso'
        boot = bytearray(2048)
        boot[:16] = b'ENTRY ORIGINAL!!'
        self.original = make_iso(bytes(3300))
        # The ISO helper puts BOOT.BIN at sector 21; replace its contents.
        image = bytearray(self.original)
        image[21 * 2048:22 * 2048] = boot
        struct.pack_into('>I', image, 0xF0, 0x06000000)
        self.original = bytes(image)
        self.image.write_bytes(self.original)
        self.elf = self.root / 'program.elf'
        self.elf.write_bytes(elf32())
        self.out = self.root / 'translation.lang'

    def args(self, **kw):
        values = dict(output=str(self.out), elf=str(self.elf), image=str(self.image),
                      target=None, entry_offset=0, physical_disc=False,
                      section=[], file=[])
        values.update(kw)
        return argparse.Namespace(**values)

    def pack(self, **kw):
        return sdk.pack_program(self.args(**kw), TRANS['check'])

    def test_pack_through_real_checker_preserves_unknown_sections_and_disc(self):
        opaque = self.root / 'opaque.bin'
        opaque.write_bytes(b'custom')
        self.pack(section=[f'ZZZZ={opaque}'])
        version, parts = eng_fmap.parse_pack(self.out.read_bytes())
        self.assertEqual(version, 1)
        self.assertEqual(parts[b'ZZZZ'], b'custom')
        self.assertEqual(parts[b'BLOB'][:4], struct.pack('<I', sdk.BASE))
        self.assertEqual(self.image.read_bytes(), self.original)

    def test_rejects_wrong_fingerprint_and_bad_replacement_without_output(self):
        target = self.root / 'target.json'
        target.write_text('{}')
        with self.assertRaises(ValueError):
            self.pack(target=str(target))
        self.assertFalse(self.out.exists())
        replacement = self.root / 'small.bin'
        replacement.write_bytes(b'x')
        with self.assertRaises(ValueError):
            self.pack(file=[f'BOOT.BIN={replacement}'])
        self.assertFalse(self.out.exists())
        self.assertEqual(hashlib.sha256(self.image.read_bytes()).digest(),
                         hashlib.sha256(self.original).digest())

    def test_physical_disc_rejects_file_and_cue_sections(self):
        cue = self.root / 'cues'
        cue.write_bytes(b'')
        replacement = self.root / 'boot.bin'
        replacement.write_bytes(bytes(2048))
        for kw in ({'file': [f'BOOT.BIN={replacement}']},
                   {'section': [f'CUES={cue}']}):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                self.pack(physical_disc=True, **kw)
            self.assertFalse(self.out.exists())

    def test_file_replacement_emits_v2_fmap(self):
        disc = Disc(self.image)
        self.addCleanup(disc.close)
        fad, size = next((fad, size) for name, fad, size in disc.files()
                         if name == 'MSG.BIN')
        replacement = self.root / 'boot.bin'
        replacement.write_bytes(b'R' * size)
        self.pack(file=[f'MSG.BIN={replacement}'])
        version, parts = eng_fmap.parse_pack(self.out.read_bytes())
        self.assertEqual(version, 2)
        self.assertIn(b'FMAP', parts)
        self.assertNotIn(b'FILE', parts)
        eng_fmap.validate_replacements(parts, version, disc, 171)

    def test_boot_info_is_patched_and_physical_mode_offset_is_reported(self):
        self.elf.write_bytes(elf_with_bootinfo())
        audit = self.pack(physical_disc=True, entry_offset=2)
        _, parts = eng_fmap.parse_pack(self.out.read_bytes())
        blob = bytearray(parts[b'BLOB'][8:])
        self.assertEqual(audit['sdk_boot_info_offset'], 16)
        self.assertEqual(struct.unpack_from('>II', blob, 16), (sdk.BOOT_MAGIC, sdk.BOOT_SIZE))
        self.assertEqual(struct.unpack_from('>II', blob, 24), (0x06000002, len(blob)))
        self.assertEqual(blob[32:44], self.original[(171 - 150) * 2048 + 2:(171 - 150) * 2048 + 14])
        self.assertEqual(struct.unpack_from('>I', blob, 44)[0], 0)
        self.assertEqual(blob[48:64], bytes(16))
        self.assertEqual(struct.unpack_from('<I', parts[b'DISC'])[0], 44)

    def test_physical_disc_without_sdk_symbol_uses_no_mode_offset(self):
        self.pack(physical_disc=True)
        _, parts = eng_fmap.parse_pack(self.out.read_bytes())
        self.assertEqual(struct.unpack_from('<I', parts[b'DISC'])[0], 0xffffffff)

    def test_cues_section_validates_bounds_and_roundtrips(self):
        bad_payloads = [
            b'bad', struct.pack('<II', 0, 65),
            struct.pack('<II', 0, 1),  # declared cue row missing
            struct.pack('<II', 1, 0),  # cue offset exceeds the eight-byte BLOB
            struct.pack('<IIIII', 0, 1, 5, 5, 0x1234),
            struct.pack('<IIIII', 0, 1, 4, 5, 0),
        ]
        for index, payload in enumerate(bad_payloads):
            cue_file = self.root / f'bad-cues-{index}.bin'
            cue_file.write_bytes(payload)
            self.out = self.root / f'bad-{index}.lang'
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                self.pack(section=[f'CUES={cue_file}'])
            self.assertFalse(self.out.exists())
        cue_file = self.root / 'good-cues.bin'
        payload = struct.pack('<IIIII', 0, 1, 5, 9, 0x1234)
        cue_file.write_bytes(payload)
        self.out = self.root / 'good-cues.lang'
        self.pack(section=[f'CUES={cue_file}'])
        _, parts = eng_fmap.parse_pack(self.out.read_bytes())
        self.assertEqual(parts[b'CUES'], payload)

    def test_bad_boot_info_does_not_create_output_and_existing_output_is_kept(self):
        for raw in (elf_with_bootinfo(magic=0),
                    elf_with_bootinfo(size=16),
                    elf_with_bootinfo(symbol_value=sdk.BASE + 0x100)):
            self.elf.write_bytes(raw)
            with self.assertRaises(ValueError):
                self.pack()
            self.assertFalse(self.out.exists())
        self.elf.write_bytes(elf32())
        self.pack()
        prior = self.out.read_bytes()
        with self.assertRaises(FileExistsError):
            self.pack()
        self.assertEqual(self.out.read_bytes(), prior)


class SdkHelperHostTests(unittest.TestCase):
    def test_patch_bytes_is_compare_before_write_and_memory_helpers_work(self):
        with tempfile.TemporaryDirectory() as td:
            library = Path(td) / 'helpers.so'
            subprocess.run(['cc', '-shared', '-fPIC', '-I', str(ROOT / 'sdk/include'),
                            str(ROOT / 'sdk/src/helpers.c'), '-o', str(library)],
                           check=True, capture_output=True)
            lib = ctypes.CDLL(str(library))
            lib.roo_patch_bytes.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                            ctypes.c_void_p, ctypes.c_size_t]
            lib.roo_patch_bytes.restype = ctypes.c_int
            target = (ctypes.c_ubyte * 4)(1, 2, 9, 4)
            expected = (ctypes.c_ubyte * 4)(1, 2, 3, 4)
            replacement = (ctypes.c_ubyte * 4)(5, 6, 7, 8)
            self.assertEqual(lib.roo_patch_bytes(target, expected, replacement, 4), 0)
            self.assertEqual(bytes(target), bytes((1, 2, 9, 4)))
            expected[2] = 9
            self.assertEqual(lib.roo_patch_bytes(target, expected, replacement, 4), 1)
            self.assertEqual(bytes(target), bytes((5, 6, 7, 8)))

            buf = (ctypes.c_ubyte * 8)(0, 1, 2, 3, 4, 5, 6, 7)
            lib.memmove.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
            lib.memmove(buf, ctypes.byref(buf, 0), 6)
            self.assertEqual(bytes(buf), bytes((0, 1, 2, 3, 4, 5, 6, 7)))
            lib.memmove(buf, ctypes.byref(buf, 0), 6)
            # Exercise overlap in the backward direction (destination > source).
            lib.memmove(ctypes.byref(buf, 2), ctypes.byref(buf, 0), 6)
            self.assertEqual(bytes(buf), bytes((0, 1, 0, 1, 2, 3, 4, 5)))


if __name__ == '__main__':
    unittest.main()
