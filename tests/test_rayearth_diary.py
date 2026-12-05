"""Diary page codec and layout checks that need no disc image."""
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'games/rayearth/tools'))
import diary_font as font
import diary_pages as dp


class DiaryCodec(unittest.TestCase):
    def test_round_trip(self):
        rng = random.Random(7)
        raw = bytearray(dp.HEADER + bytes(512))
        while len(raw) < dp.RAW_SIZE:
            raw += bytes([rng.randrange(4)]) * rng.randrange(1, 300)
        raw = bytes(raw[:dp.RAW_SIZE])
        packed = dp.compress(raw)
        self.assertEqual(len(packed) % 4, 0)
        self.assertLess(len(packed), len(raw))
        self.assertEqual(dp.decompress(packed), raw)

    def test_entry_table(self):
        items = [b'abcd', b'efghijkl']
        self.assertEqual(dp.entries(dp.pack_entries(items)), items)


class DiaryFont(unittest.TestCase):
    def test_printable_ascii_used_by_the_text(self):
        text_dir = Path(__file__).resolve().parents[1] / 'games/rayearth/diary/text'
        import json
        for path in text_dir.glob('*.json'):
            for row in json.loads(path.read_text())['rows']:
                for ch in row['text']:
                    self.assertTrue(ch == ' ' or ch in font.GLYPHS, f'{row["id"]}: no glyph for {ch!r}')

    def test_bold_is_wider(self):
        self.assertGreater(font.width('Tokyo Tower', True), font.width('Tokyo Tower'))


HOOK_HARNESS = r"""
#include <stdio.h>
#include <string.h>
#define RAYEARTH_ADDRESSES_H
typedef unsigned char u8;
static u8 host_file[1 << 18];
static u8 *host_decompress(u8 *dest, const u8 *src);
#define RAY_DIARY_FILE host_file
#define RAY_DIARY_DECOMP host_decompress
#include "DIARY_C"
/* The game's routine at 0x060a1cee, written out in C. */
static u8 *host_decompress(u8 *dest, const u8 *src)
{
    for (;;) {
        unsigned flag = (src[0] << 8) | src[1], k;
        src += 2;
        for (k = 0; k < 16; k++, src += 2) {
            unsigned word = (src[0] << 8) | src[1];
            if (flag & (0x8000u >> k)) { *dest++ = src[0]; *dest++ = src[1]; continue; }
            if (!word) return dest;
            {
                const u8 *from = dest - (0x400 - (word >> 6)) * 2;
                unsigned n = ((word & 63) + 1) * 2;
                while (n--) *dest++ = *from++;
            }
        }
    }
}
/* harness FILE OUT: every entry of FILE through diary_decompress, concatenated. */
int main(int argc, char **argv)
{
    static u8 page[80000];
    FILE *f = fopen(argv[1], "rb"), *o = fopen(argv[2], "wb");
    unsigned count, i, at;
    fread(host_file, 1, sizeof host_file, f);
    count = be32(host_file);
    at = 4 + 4 * count;
    for (i = 0; i < count; i++) {
        memset(page, 0, sizeof page);
        diary_decompress(page, host_file + at);
        fwrite(page, 1, 72208, o);
        at += be32(host_file + 4 + 4 * i);
    }
    fclose(o);
    return diary_status.errors != 0;
}
"""
HOOK_TABLE = """
    .section __TEXT,__const
    .globl _disc_diary
_disc_diary:
    .incbin "{path}"
"""


@unittest.skipUnless(all(os.environ.get(k) for k in ('RAYEARTH_DIARY_JP', 'RAYEARTH_DIARY_EN', 'RAYEARTH_DIARY_TABLE')),
                     'set RAYEARTH_DIARY_JP, RAYEARTH_DIARY_EN (folders of ENIKKI*.BIN) and RAYEARTH_DIARY_TABLE (diary.bin)')
class DiaryHook(unittest.TestCase):
    """disc-runtime/diary.c compiled for the host: every page of every file
    must come out as the English page."""

    def test_every_page(self):
        root = Path(__file__).resolve().parents[1]
        compiler = shutil.which('cc') or shutil.which('clang') or shutil.which('gcc')
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / 'h.c').write_text(HOOK_HARNESS.replace(
                'DIARY_C', str(root / 'games/rayearth/disc-runtime/diary.c')))
            table = HOOK_TABLE.format(path=os.environ['RAYEARTH_DIARY_TABLE'])
            if sys.platform != 'darwin':
                table = table.replace('__TEXT,__const', '.rodata').replace('_disc_diary', 'disc_diary')
            (folder / 't.S').write_text(table)
            subprocess.run([compiler, '-w', '-O1', '-o', str(folder / 'h'), str(folder / 'h.c'), str(folder / 't.S')],
                           check=True)
            pages = changed = 0
            for jp in sorted(Path(os.environ['RAYEARTH_DIARY_JP']).glob('ENIKKI*.BIN')):
                subprocess.run([str(folder / 'h'), str(jp), str(folder / 'out')], check=True)
                got = (folder / 'out').read_bytes()
                data = (Path(os.environ['RAYEARTH_DIARY_EN']) / jp.name).read_bytes()
                count = int.from_bytes(data[:4], 'big')       # the file is zero padded past its last entry
                sizes = [int.from_bytes(data[4 + 4 * k:8 + 4 * k], 'big') for k in range(count)]
                english, at = [], 4 + 4 * count
                for size in sizes:
                    english.append(data[at:at + size])
                    at += size
                japanese = dp.entries(jp.read_bytes())
                for i, entry in enumerate(english):
                    want = dp.decompress(entry)
                    self.assertEqual(got[i * dp.RAW_SIZE:(i + 1) * dp.RAW_SIZE], want, f'{jp.name}:{i}')
                    pages += 1
                    changed += want != dp.decompress(japanese[i])
            self.assertEqual((pages, changed), (189, 184))


if __name__ == '__main__':
    unittest.main()
