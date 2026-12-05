"""Host tests for the Rayearth real-disc pack: the difference table written by
games/rayearth/tools/build_disc.py and the patcher in
games/rayearth/disc-runtime/disc.c, compiled for the host and run on reads of
several sizes. The hook installer and the SH-2 wrapper are not covered here.

Set RAYEARTH_DISC_BUILD to a build_disc.py output folder and RAYEARTH_CUE to
the Japanese 4M image to also run the shipped table over every changed file.
Run this file directly; tests/ is not a package.
"""
import json
import os
import pathlib
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
GAME = ROOT / 'games/rayearth'
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(GAME / 'tools'))

import build_disc  # noqa: E402

HARNESS = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned char u8;
struct disc_status { unsigned magic, state, refused_at, reads, matched, runs, bytes, errors, last_fad, files; };
extern struct disc_status disc_status;
void disc_after_read(const u8 *gfs, u8 *buffer, int position, int result);
void movie_install(void) {}
unsigned movie_open(const char *n) { (void)n; return 0; }
void movie_start(void *h) { (void)h; }
unsigned movie_status(void *h) { (void)h; return 0; }
void movie_destroy(void *h) { (void)h; }
void text_glyph(void) {}
void fread_hook(void) {}
void diary_decompress(void) {}
static void put(u8 *p, unsigned v) { p[0] = v >> 24; p[1] = v >> 16; p[2] = v >> 8; p[3] = v; }
/* harness IN OUT fad handle_size step_sectors [byte_limited] */
int main(int argc, char **argv)
{
    FILE *f = fopen(argv[1], "rb");
    unsigned fad = strtoul(argv[3], 0, 0), size = strtoul(argv[4], 0, 0), step = strtoul(argv[5], 0, 0);
    int limited = argc > 6;
    u8 gfs[64] = {0}, *data;
    long length, at;
    if (!f) return 2;
    fseek(f, 0, SEEK_END); length = ftell(f); fseek(f, 0, SEEK_SET);
    data = malloc(length);
    if (fread(data, 1, length, f) != (size_t)length) return 2;
    fclose(f);
    put(gfs + 16, fad); put(gfs + 20, size);
    for (at = 0; at < length; at += step * 2048L) {
        long n = length - at < step * 2048L ? length - at : step * 2048L;
        if (limited && at + n > (long)size) n = (long)size - at;
        if (n > 0) disc_after_read(gfs, data + at, (int)(at / 2048), (int)n);
    }
    f = fopen(argv[2], "wb");
    fwrite(data, 1, length, f);
    fclose(f);
    printf("%u %u %u %u %u %u\n", disc_status.reads, disc_status.matched, disc_status.runs,
           disc_status.bytes, disc_status.errors, disc_status.files);
    return 0;
}
'''

TABLE_ASM = '''
    .data
    .globl _disc_diff
    .globl disc_diff
    .p2align 2
_disc_diff:
disc_diff:
    .incbin "{path}"
'''


def compiler():
    return shutil.which('cc') or shutil.which('clang') or shutil.which('gcc')


class Patcher:
    """disc.c linked with one difference table."""

    def __init__(self, table, folder):
        self.folder = pathlib.Path(folder)
        (self.folder / 'table.bin').write_bytes(table)
        (self.folder / 'table.S').write_text(TABLE_ASM.format(path=self.folder / 'table.bin'))
        (self.folder / 'harness.c').write_text(HARNESS)
        self.binary = self.folder / 'harness'
        subprocess.run([compiler(), '-w', '-O1', '-o', str(self.binary), str(self.folder / 'harness.c'),
                        str(GAME / 'disc-runtime/disc.c'), str(self.folder / 'table.S')], check=True)
        self.count = 0

    def read(self, data, fad, size, step, limited=False):
        self.count += 1
        source, out = self.folder / f'in{self.count}', self.folder / f'out{self.count}'
        source.write_bytes(data)
        argv = [str(self.binary), str(source), str(out), str(fad), str(size), str(step)] + (['x'] if limited else [])
        counters = [int(x) for x in subprocess.run(argv, check=True, capture_output=True, text=True).stdout.split()]
        result = out.read_bytes()
        source.unlink()
        out.unlink()
        return result, dict(zip(('reads', 'matched', 'runs', 'bytes', 'errors', 'files'), counters))


def padded(data):
    return data + b'\xee' * (-len(data) % 2048)


def synthetic():
    rng = random.Random(9018)
    changed = {}
    for name, fad, size in (('A.MSG', 900, 5000), ('B.MSG', 300, 2048 * 3), ('C.BIN', 5000, 70001), ('D.BIN', 20, 17)):
        japanese = bytes(rng.randrange(256) for _ in range(size))
        english = bytearray(japanese)
        spots = [0, size - 1, min(2040, size - 1), min(2047, size - 1), min(2048, size - 1), size // 2]
        spots += [rng.randrange(size) for _ in range(size // 200)]
        for spot in spots:
            for i in range(spot, min(size, spot + rng.choice((1, 2, 9, 40)))):
                english[i] ^= rng.randrange(1, 256)
        changed[name] = (fad, size, japanese, bytes(english))
    return changed


@unittest.skipUnless(compiler(), 'no host C compiler')
class SyntheticTable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.changed = synthetic()
        cls.table, cls.report = build_disc.build_table(cls.changed)
        cls.patcher = Patcher(cls.table, cls.temp.name)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_python_model_rebuilds_every_file(self):
        build_disc.verify_table(self.table, self.changed)

    def test_files_are_in_fad_order_with_sentinels(self):
        count = struct.unpack_from('>I', self.table, 4)[0]
        fads = [struct.unpack_from('>I', self.table, 8 + 16 * i)[0] for i in range(count)]
        self.assertEqual(fads, sorted(fads))
        for i in range(count):
            _, size, runs, n = struct.unpack_from('>IIII', self.table, 8 + 16 * i)
            self.assertEqual(struct.unpack_from('>I', self.table, runs + 8 * n)[0], size)

    def test_runs_cover_exactly_the_differences(self):
        for name, (_, _, japanese, english) in self.changed.items():
            rebuilt = bytearray(japanese)
            previous_end = -build_disc.GAP
            for offset, chunk in build_disc.difference_runs(japanese, english):
                self.assertGreaterEqual(offset - previous_end, build_disc.GAP, name)
                self.assertNotEqual(chunk[0], japanese[offset], name)
                self.assertNotEqual(chunk[-1], japanese[offset + len(chunk) - 1], name)
                rebuilt[offset:offset + len(chunk)] = chunk
                previous_end = offset + len(chunk)
            self.assertEqual(bytes(rebuilt), english, name)

    def test_c_patcher_rebuilds_every_file_at_every_read_size(self):
        for name, (fad, size, japanese, english) in self.changed.items():
            sectors = (size + 2047) // 2048
            for step in (sectors, 4, 3, 1):
                got, counters = self.patcher.read(padded(japanese), fad, size, step)
                self.assertEqual(got[:size], english, f'{name} step {step}')
                self.assertEqual(got[size:], padded(japanese)[size:], f'{name} step {step} padding')
                self.assertEqual(counters['errors'], 0)
                self.assertEqual(counters['bytes'], sum(len(c) for _, c in build_disc.difference_runs(japanese, english)))
            got, _ = self.patcher.read(japanese, fad, size, sectors, limited=True)
            self.assertEqual(got, english, f'{name} byte-limited')

    def test_other_files_are_left_alone(self):
        data = bytes(range(256)) * 16
        got, counters = self.patcher.read(data, 901, len(data), 1)
        self.assertEqual(got, data)
        self.assertEqual((counters['matched'], counters['errors']), (0, 0))

    def test_size_mismatch_is_counted_and_not_patched(self):
        fad, size, japanese, _ = self.changed['A.MSG']
        got, counters = self.patcher.read(padded(japanese), fad, size + 1, 1)
        self.assertEqual(got, padded(japanese))
        self.assertEqual(counters['matched'], 0)
        self.assertGreater(counters['errors'], 0)


@unittest.skipUnless(compiler() and os.environ.get('RAYEARTH_DISC_BUILD') and os.environ.get('RAYEARTH_CUE'),
                     'set RAYEARTH_DISC_BUILD and RAYEARTH_CUE to run against the built pack')
class ShippedTable(unittest.TestCase):
    def test_c_patcher_rebuilds_the_source_pack_files(self):
        from eng_fmap import parse_pack
        from saturn_disc import Disc
        build = pathlib.Path(os.environ['RAYEARTH_DISC_BUILD'])
        audit = json.loads((build / 'audit.json').read_text())
        pack = parse_pack(pathlib.Path(audit['pack']).read_bytes())[1]
        at = int(audit['symbols']['disc_diff'], 16) - 0x02800000
        table = pack[b'BLOB'][8 + at:8 + at + audit['differenceTableBytes']]
        source = parse_pack(pathlib.Path(audit['source']).read_bytes())[1]
        with Disc(os.environ['RAYEARTH_CUE']) as disc, tempfile.TemporaryDirectory() as temp:
            changed, first = build_disc.english_files(disc, source)
            changed.pop(first, None)
            self.assertEqual(len(changed), audit['files'])
            patcher = Patcher(table, temp)
            for name, (fad, size, japanese, english) in changed.items():
                for step in ((size + 2047) // 2048, 4):
                    got, counters = patcher.read(padded(japanese), fad, size, step)
                    self.assertEqual(got[:size], english, f'{name} step {step}')
                    self.assertEqual(counters['errors'], 0, name)


if __name__ == '__main__':
    unittest.main()
