"""Host tests for the Black/Matrix paired-tile hook and the build-time text layout."""

import hashlib
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
GAME = ROOT / "games/black-matrix"
SOURCE = GAME / "translation/sd_paired_entry.c"
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(GAME / "translation"))
sys.path.insert(0, str(GAME / "research"))

import build_sd  # noqa: E402
import paired_tiles  # noqa: E402

GLYPHS = {chr(code): 0x100 + code for code in range(0x20, 0x7F)}
BLANK = GLYPHS[" "]
DYNAMIC = 0xF101


class PairedEntryHostTests(unittest.TestCase):
    """Compile the real sd_paired_entry.c for the host with the Saturn pieces stubbed."""

    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("cc")
        if compiler is None:
            raise unittest.SkipTest("no host C compiler")
        cls.temp = tempfile.TemporaryDirectory(prefix="bm-paired-")
        directory = pathlib.Path(cls.temp.name)
        (directory / "roo.h").write_text(
            """#pragma once
#include <stdint.h>
typedef uint32_t roo_u32;
typedef uint16_t roo_u16;
struct roo_boot { roo_u32 user[8]; };
extern struct roo_boot roo_boot_info;
roo_u32 roo_patch_bytes(volatile void *address, const void *expected, const void *replacement, roo_u32 size);
"""
        )
        source = SOURCE.read_text()
        # The real hook calls the game's renderer through a fixed address and patches a
        # fixed literal; substitute only those two host-incompatible expressions.
        assert "((GlyphRenderer)NATIVE_RENDERER)(destination, token);" in source
        source = source.replace("((GlyphRenderer)NATIVE_RENDERER)(destination, token);", "host_native(destination, token);")
        assert "(roo_u32)render_scenario_glyph" in source
        source = source.replace("(roo_u32)render_scenario_glyph", "0x12345678u")
        harness = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "roo.h"
struct roo_boot roo_boot_info;
static int native_calls; static roo_u32 native_token;
static void host_native(volatile roo_u32 *destination, roo_u32 token);
static roo_u32 patch_address, patch_expected, patch_replacement, patch_size;
roo_u32 roo_patch_bytes(volatile void *address, const void *expected, const void *replacement, roo_u32 size) {
  patch_address = (roo_u32)(uintptr_t)address; (void)patch_address;
  memcpy(&patch_expected, expected, 4); memcpy(&patch_replacement, replacement, 4); patch_size = size;
  return 7;
}
''' + source + r'''
const roo_u32 bm_paired_tiles[][24] = {
  {1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24},
  {101,102,103,104,105,106,107,108,109,110,111,112,113,114,115,116,117,118,119,120,121,122,123,124},
  {201,202,203,204,205,206,207,208,209,210,211,212,213,214,215,216,217,218,219,220,221,222,223,224},
};
const roo_u32 bm_paired_count = 3u;
static void host_native(volatile roo_u32 *destination, roo_u32 token) {
  native_calls++; native_token = token; destination[0] = 0x4e000000u | token;
}
int main(int argc, char **argv) {
  if (argc == 2 && !strcmp(argv[1], "main")) {
    roo_main();
    printf("patch %08x %08x %u user0=%u\n", patch_expected, patch_replacement, patch_size, roo_boot_info.user[0]);
    return 0;
  }
  for (int i = 1; i < argc; ++i) {
    volatile roo_u32 destination[24];
    for (int w = 0; w < 24; ++w) destination[w] = 0xdeadbeefu;
    native_calls = 0;
    render_scenario_glyph(destination, (roo_u32)strtoul(argv[i], 0, 0));
    printf("%s native=%d token=%x w0=%x w23=%x\n", argv[i], native_calls, native_token,
           (unsigned)destination[0], (unsigned)destination[23]);
  }
  return 0;
}
'''
        (directory / "harness.c").write_text(harness)
        cls.binary = directory / "harness"
        result = subprocess.run([compiler, "-std=c99", "-Wall", "-I", str(directory), str(directory / "harness.c"),
                                 "-o", str(cls.binary)], capture_output=True, text=True)
        if result.returncode:
            raise AssertionError(result.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def render(self, *tokens):
        result = subprocess.run([str(self.binary), *tokens], capture_output=True, text=True, check=True)
        return [dict(part.split("=") for part in line.split()[1:]) for line in result.stdout.splitlines()]

    def test_paired_tokens_copy_the_tile_without_the_native_renderer(self):
        first, last = self.render("0x0800", "0x0802")
        self.assertEqual((first["native"], first["w0"], first["w23"]), ("0", "1", "18"))
        self.assertEqual((last["native"], last["w0"], last["w23"]), ("0", "c9", "e0"))

    def test_other_tokens_and_out_of_range_indices_use_the_native_renderer(self):
        for token in ("0x0020", "0x07ff", "0x0803", "0xefff", "0xf000", "0xf101"):
            (result,) = self.render(token)
            self.assertEqual(result["native"], "1", token)
            self.assertEqual(int(result["token"], 16), int(token, 16))
            self.assertEqual(int(result["w0"], 16), 0x4E000000 | int(token, 16))

    def test_only_the_low_sixteen_bits_select_a_tile(self):
        (result,) = self.render("0x10801")
        self.assertEqual((result["native"], result["w0"]), ("0", "65"))

    def test_entry_patches_the_scenario_renderer_literal(self):
        result = subprocess.run([str(self.binary), "main"], capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.split(), ["patch", "0603ead2", "12345678", "4", "user0=7"])


def decode_tile_image(tiles, cells):
    """Compose tiles the way the native builder draws them: a 16 px sprite every 13 px (columns 13..15 are blank)."""
    image = paired_tiles.Image.new("L", (cells * 13, 12))
    for cell, tile in enumerate(tiles):
        unpacked = paired_tiles.unpack_tile(tile)
        assert not unpacked.crop((13, 0, 16, 12)).getbbox(), "columns 13..15 of a proportional tile must stay blank"
        image.paste(unpacked.crop((0, 0, 13, 12)), (cell * 13, 0))
    return image


class ProportionalTileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.font = paired_tiles.ProportionalFont()

    def test_widths_follow_the_font_advances(self):
        font = self.font
        self.assertEqual(font.width(""), 0)
        self.assertLess(font.width("i"), font.width("W"))
        self.assertLess(font.width("iii"), font.width("WWW"))
        self.assertEqual(font.width("Hi   "), font.width("Hi"))
        # a space is real pen movement, not zero width
        self.assertGreater(font.width("i i"), font.width("ii"))
        self.assertLess(font.width("Save up to here?"), len("Save up to here?") * 13)

    def test_adjacent_glyph_ink_keeps_a_gap(self):
        for text in ("at", "ta", "ff", "xy", "ray", "WTf"):
            placed, _ = self.font.layout(text)
            for (x1, c1), (x2, c2) in zip(placed, placed[1:]):
                right = x1 + self.font._glyph(c1)[2].width
                left = x2 + self.font._glyph(c2)[1]
                self.assertGreaterEqual(left - right, 1, text)

    def test_slicing_is_continuous_across_tile_boundaries(self):
        text = "Hello there, friend"
        cells = 9
        bitmap = self.font.render(text, cells * 13)
        tiles = self.font.tiles(text, cells)
        self.assertEqual(len(tiles), cells)
        self.assertTrue(all(len(tile) == 96 for tile in tiles))
        self.assertEqual(decode_tile_image(tiles, cells).tobytes(), bitmap.tobytes())
        placed, _ = self.font.layout(text)
        straddling = [c for x, c in placed if x < 13 < x + self.font._glyph(c)[2].width]
        self.assertTrue(straddling, "test text must have a glyph across the first tile boundary")
        # a straddling glyph is split between two non-blank tiles
        self.assertTrue(any(tiles[0]) and any(tiles[1]))

    def test_unused_cells_are_blank_and_text_beyond_capacity_fails(self):
        tiles = self.font.tiles("Hi", 4)
        self.assertEqual(tiles[1:], [bytes(96)] * 3)
        with self.assertRaisesRegex(ValueError, "px"):
            self.font.tiles("Hello there, friend", 2)

    def test_tile_format_matches_pair_tiles(self):
        # An ink-only rendering of 'A' packed as a 16x12 tile uses the render_pairs byte layout.
        image = paired_tiles.Image.new("L", (16, 12))
        image.putpixel((0, 0), 255)
        image.putpixel((3, 1), 255)
        tile = paired_tiles.pack_tile(image)
        self.assertEqual(tile[0], 0x10)
        self.assertEqual(tile[8 + 1], 0x01)
        self.assertEqual(paired_tiles.unpack_tile(tile).tobytes(), image.tobytes())

    def test_encode_deduplicates_by_bitmap_and_blanks_use_the_native_blank(self):
        tokens = {}
        first = build_sd.encode_proportional("Hi there", 6, GLYPHS, tokens, "t")
        count = len(tokens)
        again = build_sd.encode_proportional("Hi there", 6, GLYPHS, tokens, "t")
        self.assertEqual(first, again)
        self.assertEqual(len(tokens), count)
        self.assertEqual(len(first), 6)
        self.assertEqual(first[-1], BLANK)
        self.assertTrue(all(0x0800 <= token < 0xF000 for token in first if token != BLANK))
        self.assertEqual(sorted(tokens.values()), list(range(0x0800, 0x0800 + count)))
        self.assertTrue(all(isinstance(key, bytes) and len(key) == 96 and any(key) for key in tokens))
        # A repeated tile elsewhere reuses its token.
        repeated = build_sd.encode_proportional("i" * 26, 6, GLYPHS, {}, "t")
        self.assertLess(len(set(repeated)), len(repeated))
        self.assertEqual(build_sd.encode_proportional("", 3, GLYPHS, tokens, "t"), [BLANK] * 3)

    def test_capacity_is_pixels_not_characters(self):
        text = "i" * 13  # 13 narrow characters in 3 cells (a pair layout holds 6)
        self.assertLessEqual(self.font.width(text), 39)
        self.assertEqual(len(build_sd.encode_proportional(text, 3, GLYPHS, {}, "t")), 3)
        with self.assertRaisesRegex(ValueError, "needs .* px but 3 native cells hold 39 px"):
            build_sd.encode_proportional("W" * 5, 3, GLYPHS, {}, "t")

    def test_token_table_overflow_fails_clearly(self):
        full = {bytes([1]) + index.to_bytes(95, "big"): 0x0800 + index for index in range(0xF000 - 0x0800)}
        with self.assertRaisesRegex(ValueError, "overlaps native controls"):
            build_sd.encode_proportional("Hi", 1, GLYPHS, full, "t")

    def test_budget_check(self):
        build_sd.check_tile_budget({}, False)
        with self.assertRaisesRegex(ValueError, "tile tokens below 0xf000"):
            build_sd.check_tile_budget(dict.fromkeys(range(0xF000 - 0x0800 + 1)), False)
        report = build_sd.check_tile_budget({"ab": 0x800, b"x" * 96: 0x801}, True)
        self.assertEqual((report["unique_tiles"], report["proportional_tiles"], report["tile_bytes"]), (2, 1, 192))


def make_scenario(records):
    """A one-member CMP archive; `records` are lists of lines, each a list of tokens."""
    body, entries = bytearray(), []
    for lines in records:
        tokens = []
        for index, line in enumerate(lines):
            if index:
                tokens.append(0xF000)
            tokens.extend(line)
        raw = struct.pack(">H", len(tokens)) + struct.pack(f">{len(tokens)}H", *tokens)
        entries.append((16 + len(body), hashlib.sha256(raw).hexdigest()))
        body += raw
    body = bytes(16) + bytes(body)
    body += bytes(-len(body) % 2048)
    header = bytearray(2048)
    header[:4] = b"CMP "
    struct.pack_into(">H", header, 8, 1)
    struct.pack_into(">HH", header, 16, 1, len(body) // 2048)
    return bytes(header) + body, entries


def text_line(cells):
    return [0x0040 + n for n in range(cells)]


def read_lines(scenario, offset):
    count = struct.unpack_from(">H", scenario, 2048 + offset)[0]
    tokens = struct.unpack_from(f">{count}H", scenario, 2048 + offset + 2)
    lines = [[]]
    for token in tokens:
        if token == 0xF000:
            lines.append([])
        else:
            lines[-1].append(token)
    return lines


class Decoder:
    """Turn replaced lines back into text for assertions."""

    def __init__(self, tokens):
        self.pairs = {token: pair for pair, token in tokens.items() if isinstance(pair, str)}
        self.back = {token: char for char, token in GLYPHS.items()}

    def paired(self, line):
        return "".join(self.pairs.get(token, "  " if token == BLANK else "?") for token in line).rstrip()

    def native(self, line):
        return "".join(self.back.get(token, "?") for token in line).rstrip()


def run_rows(scenario, rows, tokens=None, **options):
    rows = [dict(row, member=0) for row in rows]
    return build_sd.replace_messages(scenario, rows, GLYPHS, {} if tokens is None else tokens, **options)


def row(entry, **fields):
    offset, sha = entry
    return dict(offset=offset, source_sha256=sha, **fields)


class WrapTests(unittest.TestCase):
    def wrap(self, records, rows, **options):
        scenario, entries = make_scenario(records)
        tokens = {}
        built = run_rows(scenario, [row(entry, **fields) for entry, fields in zip(entries, rows)], tokens, **options)
        return scenario, built, entries, tokens

    def test_paired_wrap_breaks_at_words_and_keeps_counts(self):
        # Budget wrapping: a line takes up to 16 cells (32 paired characters) whatever its Japanese width;
        # only the record's total token count (36) has to stay.
        record = [text_line(12), text_line(12), text_line(12)]
        words = ["a" * 14, "b" * 14, "c" * 14]
        scenario, built, entries, tokens = self.wrap(
            [record], [dict(english=" ".join(words), pair_glyphs=True, wrap=True)])
        lines = read_lines(built, entries[0][0])
        decoder = Decoder(tokens)
        self.assertEqual([decoder.paired(line) for line in lines], [" ".join(words[:2]), words[2], ""])
        self.assertEqual(sum(map(len, lines)), 36)
        self.assertGreater(len(lines[0]), 12)  # the first line borrowed tokens from the padding of the last
        self.assertEqual(len(built), len(scenario))
        self.assertEqual(built[:2048 + entries[0][0]], scenario[:2048 + entries[0][0]])

    def test_exact_fit_stays_on_one_line_and_next_word_wraps(self):
        record = [text_line(16), text_line(16)]
        fits = "a" * 20 + " " + "b" * 11  # 32 characters: exactly 16 paired cells
        scenario, built, entries, tokens = self.wrap([record], [dict(english=fits, pair_glyphs=True, wrap=True)])
        self.assertEqual([Decoder(tokens).paired(line) for line in read_lines(built, entries[0][0])], [fits, ""])
        scenario, built, entries, tokens = self.wrap(
            [record], [dict(english=fits + "b", pair_glyphs=True, wrap=True)])
        self.assertEqual([Decoder(tokens).paired(line) for line in read_lines(built, entries[0][0])],
                         ["a" * 20, "b" * 12])

    def test_overlong_word_fails_instead_of_splitting(self):
        long_word = "a" * 33
        with self.assertRaisesRegex(ValueError, r"word 'a+' .* exceeds .*line capacities \[32, 32\]"):
            self.wrap([[text_line(3), text_line(3)]], [dict(english="ab " + long_word, pair_glyphs=True, wrap=True)])
        with self.assertRaisesRegex(ValueError, "exceeds line 1"):
            self.wrap([[text_line(3), text_line(3)]], [dict(english=long_word, pair_glyphs=True, wrap=True)])

    def test_text_that_does_not_fit_fails_with_line_widths(self):
        with self.assertRaisesRegex(ValueError, r"does not fit 2 lines.*line capacities \[32, 32\].*wrapped widths"):
            self.wrap([[text_line(3), text_line(3)]],
                      [dict(english=" ".join(["a" * 20, "b" * 20, "c" * 20]), pair_glyphs=True, wrap=True)])
        # the record's total token count is the budget: a text that fits the lines but not the tokens fails
        with self.assertRaisesRegex(ValueError, "more token"):
            self.wrap([[text_line(3), text_line(3)]], [dict(english="a" * 20 + " " + "b" * 10, pair_glyphs=True, wrap=True)])

    def test_hard_breaks_and_paragraph_lists(self):
        record = [text_line(6)] * 4
        _, built, entries, tokens = self.wrap(
            [record, record],
            [dict(english="one two\nthree four five", pair_glyphs=True, wrap=True),
             dict(english=["one two three", "four"], pair_glyphs=True)])
        decoder = Decoder(tokens)
        self.assertEqual([decoder.paired(line) for line in read_lines(built, entries[0][0])],
                         ["one two", "three four five", "", ""])
        self.assertEqual([decoder.paired(line) for line in read_lines(built, entries[1][0])],
                         ["one two three", "four", "", ""])

    def test_null_and_dynamic_lines_stay_in_place_and_split_regions(self):
        record = [text_line(6), [DYNAMIC], text_line(5), text_line(5)]
        scenario, built, entries, tokens = self.wrap(
            [record],
            [dict(english=["aaa bbb ccc", None, "ddd eee"], pair_glyphs=True)])
        lines = read_lines(built, entries[0][0])
        self.assertEqual(lines[1], [DYNAMIC])
        decoder = Decoder(tokens)
        self.assertEqual([decoder.paired(line) for line in (lines[0], lines[2], lines[3])],
                         ["aaa bbb ccc", "ddd eee", ""])
        # Text never flows across the dynamic line: the first region only has one line.
        with self.assertRaisesRegex(ValueError, "does not fit 1 lines"):
            self.wrap([record], [dict(english=["a" * 20 + " " + "b" * 20, None, "x"], pair_glyphs=True)])
        with self.assertRaisesRegex(ValueError, "2 text regions"):
            self.wrap([record], [dict(english="aaa bbb", pair_glyphs=True, wrap=True)])

    def test_english_lines_none_marks_retained_text_lines(self):
        record = [text_line(5), text_line(5), text_line(5)]
        scenario, built, entries, tokens = self.wrap(
            [record], [dict(english=["hello", None, "world"], english_lines=["x", None, "y"], pair_glyphs=True)])
        # english_lines None keeps the native tokens of that line and splits the regions
        lines = read_lines(built, entries[0][0])
        self.assertEqual(lines[1], record[1])

    def test_speaker_label_stays_on_its_own_line(self):
        record = [text_line(6), text_line(6), text_line(6)]
        japanese = ["【x】", "a", "b"]
        _, built, entries, tokens = self.wrap(
            [record], [dict(english="hello brave new world", speaker="Guard", japanese=japanese,
                            pair_glyphs=True, wrap=True)])
        decoder = Decoder(tokens)
        self.assertEqual([decoder.paired(line) for line in read_lines(built, entries[0][0])],
                         ["Guard", "hello brave new world", ""])
        with self.assertRaisesRegex(ValueError, "starts with a speaker label"):
            self.wrap([record], [dict(english=["hello world"], japanese=japanese, pair_glyphs=True)])
        # english_lines[0] can supply the label
        _, built, entries, tokens = self.wrap(
            [record], [dict(english="hello brave new world", english_lines=["Guard", "x", "y"],
                            japanese=japanese, pair_glyphs=True, wrap=True)])
        self.assertEqual(Decoder(tokens).paired(read_lines(built, entries[0][0])[0]), "Guard")
        # a label that is too wide for its own line fails rather than spilling
        with self.assertRaisesRegex(ValueError, "speaker"):
            self.wrap([record], [dict(english="hi", speaker="A very long speaker " * 3, japanese=japanese,
                                      pair_glyphs=True, wrap=True)])
        # legacy "\n" strings take their first segment as the label
        _, built, entries, tokens = self.wrap(
            [record], [dict(english="Guard\nhello brave new world", japanese=japanese, pair_glyphs=True)],
            wrap=True)
        self.assertEqual([Decoder(tokens).paired(line) for line in read_lines(built, entries[0][0])],
                         ["Guard", "hello brave new world", ""])

    def test_records_with_controls_inside_text_lines_use_english_lines(self):
        mixed = [text_line(4) + [0xF200], text_line(4)]
        scenario, entries = make_scenario([mixed])
        source = row(entries[0], english="not used", english_lines=["x", "kept"], pair_glyphs=True)
        with self.assertRaises(build_sd.WrapUnsupported):
            run_rows(scenario, [dict(source, wrap=True)], {})
        # a retained (None) mixed line is a barrier, so the same record wraps around it
        report, tokens = [], {}
        source = row(entries[0], english=["hello"], english_lines=[None, "x"], pair_glyphs=True)
        built = run_rows(scenario, [source], tokens, wrap=True, report=report)
        self.assertEqual(report[0]["wrapped"], True)
        lines = read_lines(built, entries[0][0])
        self.assertEqual(lines[0], mixed[0])
        self.assertEqual(Decoder(tokens).paired(lines[1]), "hello")

    def test_proportional_wrap_uses_pixel_capacity_without_splitting_words(self):
        font = paired_tiles.ProportionalFont()
        text = "Watching the sunset over the quiet town while the old guard keeps his lonely watch"
        record = [text_line(16)] * 3  # 16 columns of 13 px = 208 px per line, 48 tokens
        scenario, built, entries, tokens = self.wrap(
            [record], [dict(english=text, text_layout="proportional", wrap=True)])
        lines = read_lines(built, entries[0][0])
        self.assertEqual(sum(map(len, lines)), 48)
        by_token = {token: tile for tile, token in tokens.items()}

        def line_image(line):
            return decode_tile_image([by_token.get(token, bytes(96)) for token in line], len(line))

        # Re-render the expected greedy lines and compare their bitmaps exactly.
        expected, current = [], ""
        for word in text.split():
            trial = (current + " " + word).strip()
            if font.width(trial) <= 208:
                current = trial
            else:
                expected.append(current)
                current = word
        expected.append(current)
        self.assertGreater(len(expected), 1)
        self.assertEqual(" ".join(expected).split(), text.split())
        for line, words in zip(lines, expected + [""] * 3):
            self.assertEqual(line_image(line).tobytes(), font.render(words, len(line) * 13).tobytes())
        with self.assertRaisesRegex(ValueError, "word 'W+'"):
            self.wrap([[text_line(2)] * 3], [dict(english="W" * 20, text_layout="proportional", wrap=True)])

    def test_budget_wrapping_ignores_the_japanese_line_widths(self):
        # Lines of 3 and 13 cells: the English takes 15 cells on the first line, the budget (16) allows it.
        words = "Hello there friend, welcome"
        scenario, built, entries, tokens = self.wrap(
            [[text_line(3), text_line(13)]], [dict(english=words, text_layout="proportional", wrap=True)])
        lines = read_lines(built, entries[0][0])
        self.assertEqual(sum(map(len, lines)), 16)
        self.assertGreater(len(lines[0]), 3)
        self.assertEqual(len(built), len(scenario))
        # ...but the total stays the budget: three more tokens than the record has fails
        with self.assertRaisesRegex(ValueError, "more token"):
            self.wrap([[text_line(3), text_line(10)]], [dict(english=words, text_layout="proportional", wrap=True)])

    def test_final_punctuation_is_tiles_unless_the_17th_column_is_needed(self):
        font = paired_tiles.ProportionalFont()
        glyphs = dict(GLYPHS, **{".": 0x13, "?": 0x14, "!": 0x15})
        # short lines: no native token, the punctuation is inked in the last tile ("Hello!" has no gap)
        for text in ("Hello.", "Really?", "Stop!", "Wait...", "Hm...?"):
            tokens = build_sd.encode_content(text, 17, glyphs, "proportional", {}, "t")
            self.assertEqual(len(tokens), -(-font.width(text) // 13), text)
            self.assertTrue(all(token >= 0x800 for token in tokens), text)
        # only a final character: "a.b" and "a," stay plain tiles
        for text in ("a.b", "a,"):
            self.assertTrue(all(token >= 0x800 or token == BLANK for token in
                                build_sd.encode_content(text, 17, glyphs, "proportional", {}, "t")), text)
        # text that fills 16 tiles and ends in punctuation either fits as tiles or needs the 17th column
        sixteen = next("H" * count for count in range(10, 30) if -(-font.width("H" * count) // 13) == 16)
        tokens = build_sd.encode_content(sixteen, 17, glyphs, "proportional", {}, "t")
        self.assertEqual(len(tokens), 16)
        for mark, token in (("?", 0x14), ("!", 0x15), (".", 0x13)):
            full = -(-font.width(sixteen + mark) // 13)
            tokens = build_sd.encode_content(sixteen + mark, 17, glyphs, "proportional", {}, "t")
            if full <= 16:
                self.assertTrue(all(t >= 0x800 for t in tokens), mark)
        # a body of 16 tiles whose punctuation does not fit them: native token in the 17th column
        seventeen = "H" * 20 + "a!"  # the body is exactly 16 tiles, the "!" would need a 17th tile
        self.assertEqual((-(-font.width(seventeen[:-1]) // 13), -(-font.width(seventeen) // 13)), (16, 17))
        tokens = build_sd.encode_content(seventeen, 17, glyphs, "proportional", {}, "t")
        self.assertEqual((len(tokens), tokens[-1]), (17, 0x15))
        self.assertIsNone(build_sd.layout_violation(tokens))
        with self.assertRaisesRegex(ValueError, "needs 17 cells"):
            build_sd.encode_content(seventeen, 16, glyphs, "proportional", {}, "t")
        # an ellipsis is never split: it stays in tiles even when that does not fit
        ellipsis = "H" * 20 + "a..."
        self.assertEqual(-(-font.width(ellipsis) // 13), 17)
        tokens = build_sd.encode_content(ellipsis, 17, glyphs, "proportional", {}, "t")
        self.assertTrue(all(token >= 0x800 for token in tokens))  # no native dot: the window then rejects the line
        self.assertIsNotNone(build_sd.layout_violation(tokens))
        self.assertEqual(build_sd.split_punctuation("Wait...", "proportional"), ("Wait...", None))
        self.assertEqual(build_sd.split_punctuation("Wait...?", "proportional"), ("Wait...", "?"))
        # the measure for wrapping: the 17th cell counts only for a line that really needs it
        measure, capacity = build_sd.capacity_measure("proportional", 16, "t")
        self.assertEqual((measure(sixteen), capacity), (16, 16))
        self.assertEqual(measure(seventeen), 17)
        self.assertEqual(measure(ellipsis), 17)
        # wrapping accepts the native 17th cell for '!' but never for an ellipsis
        self.assertEqual(build_sd.wrap_paragraphs([seventeen], [16], "proportional", "t")[0], seventeen)
        with self.assertRaises(ValueError):
            build_sd.wrap_paragraphs([ellipsis], [16], "proportional", "t")

    def test_message_rows_use_the_native_token_only_when_needed(self):
        glyphs = dict(GLYPHS, **{".": 0x13, "?": 0x14, "!": 0x15})
        record = [text_line(17), text_line(17)]
        scenario, entries = make_scenario([record])
        seventeen = "H" * 20 + "a!"
        ellipsis = "H" * 20 + "a..."
        built = build_sd.replace_messages(
            scenario, [dict(row(entries[0], english_lines=["Hello there!", seventeen], text_layout="proportional"),
                            member=0)], glyphs, {})
        lines = read_lines(built, entries[0][0])
        self.assertTrue(all(token not in (0x13, 0x14, 0x15) for token in lines[0]))  # short line: tiles only
        self.assertEqual(lines[1][16], 0x15)  # 16 tiles, then the native '!' in the 17th column
        with self.assertRaises(ValueError):  # an ellipsis that needs the 17th column is not split
            build_sd.replace_messages(
                scenario, [dict(row(entries[0], english_lines=["Hi", ellipsis], text_layout="proportional"),
                                member=0)], glyphs, {})

    PUNCT = dict(GLYPHS, **{".": 0x13, "?": 0x14, "!": 0x15})
    US = "Please trust us and fight with us!!"  # 17 cells at the normal spacing, its body "...us!" 16

    def build_one(self, record, notes=None, **fields):
        scenario, entries = make_scenario([record])
        tokens = {}
        built = build_sd.replace_messages(scenario, [dict(row(entries[0], text_layout="proportional", **fields), member=0)],
                                          self.PUNCT, tokens, layout_notes=notes)
        if notes is not None:
            notes[:] = [note for note in notes if "tail_blanks" not in note]
        return read_lines(built, entries[0][0]), tokens

    def test_wrap_moves_the_last_word_down_instead_of_using_the_17th_column(self):
        font = paired_tiles.ProportionalFont()
        self.assertEqual((-(-font.width(self.US) // 13), -(-font.width(self.US[:-1]) // 13)), (17, 16))
        notes = []
        lines, tokens = self.build_one([text_line(17), text_line(17)], notes, english=self.US, wrap=True)
        self.assertTrue(all(token >= 0x800 or token == BLANK for line in lines for token in line))
        self.assertEqual([len(line) for line in lines], [16, 18])  # 34 tokens: 16 + 16, two trailing blanks wrap below
        self.assertEqual(notes, [])
        by_token = {token: tile for tile, token in tokens.items()}
        first = [token for token in lines[0] if token != BLANK]
        self.assertEqual(decode_tile_image([by_token[t] for t in first], len(first)).tobytes(),
                         font.render("Please trust us and fight with", len(first) * 13).tobytes())

    def test_a_line_over_16_cells_uses_a_tight_spacing_before_the_native_token(self):
        # a fixed line (no wrapping), and a wrapped record with one line (the word cannot move down)
        for record, fields in (([text_line(17), text_line(17)], dict(english_lines=[self.US, "Ok."])),
                               ([text_line(17)], dict(english=self.US, wrap=True))):
            notes = []
            lines, tokens = self.build_one(record, notes, **fields)
            self.assertTrue(all(token not in (0x13, 0x14, 0x15) for token in lines[0]), fields)
            self.assertEqual(sum(token >= 0x800 for token in lines[0]), 16)
            self.assertEqual(notes, [dict(row="member 0 offset 0x10", layout_pass="tight", tight_spacing_lines=1)])
            by_token = {token: tile for tile, token in tokens.items()}
            tight = build_sd.proportional_font(0)
            tiles = [by_token[t] for t in lines[0][:16]]
            self.assertEqual(decode_tile_image(tiles, 16).tobytes(), tight.render(self.US, 16 * 13).tobytes())

    def test_native_token_is_the_last_resort_and_is_reported(self):
        seventeen = "H" * 20 + "a!"  # no spacing to tighten: 17 cells at every spacing
        self.assertEqual(-(-build_sd.proportional_font(1).width(seventeen) // 13), 17)
        notes = []
        lines, _ = self.build_one([text_line(17)], notes, english_lines=[seventeen])
        self.assertEqual((len(lines[0]), lines[0][-1]), (17, 0x15))
        self.assertEqual(notes, [dict(row="member 0 offset 0x10", layout_pass="native", native_punctuation=True,
                                      native_punctuation_lines=1)])
        # direct calls outside replace_messages keep the native level
        self.assertEqual(build_sd._NATIVE, dict(level=build_sd.LEVEL_NATIVE, prefer=False, ellipsis=False))

    def test_retained_name_brackets_are_dropped_on_request(self):
        label = [0x0008, DYNAMIC, 0x001E]
        record = [label, text_line(5)]
        scenario, entries = make_scenario([record, [label, [0x0015, 0x0014]]])
        rows = [dict(row(entries[0], english_lines=[None, "Hi."], text_layout="proportional"), member=0),
                dict(row(entries[1], english_lines=[None, None]), member=0)]
        plain = build_sd.replace_messages(scenario, rows, self.PUNCT, {})
        self.assertEqual(read_lines(plain, entries[0][0])[0], label)
        self.assertEqual(read_lines(plain, entries[1][0]), [label, [0x0015, 0x0014]])
        notes = []
        built = build_sd.replace_messages(scenario, rows, self.PUNCT, {}, unbracket_names=True, layout_notes=notes)
        self.assertEqual(read_lines(built, entries[0][0])[0], [DYNAMIC, BLANK, BLANK])
        self.assertEqual(read_lines(built, entries[1][0]), [[DYNAMIC, BLANK, BLANK], [0x0015, 0x0014]])
        self.assertEqual(len(built), len(scenario))
        self.assertEqual(sum("unbracketed_name_line" in note for note in notes), 2)
        # only the exact 【 F1xx 】 shape changes
        self.assertEqual(build_sd.unbracketed([0x0008, 0xF200, 0x001E]), [0x0008, 0xF200, 0x001E])
        self.assertEqual(build_sd.unbracketed([0x0008, DYNAMIC, 0x001E, 0x0040])[0], 0x0008)

    def test_native_punctuation_does_not_touch_the_previous_tile(self):
        # Sprites are 16 px wide at a 13 px stride; the punctuation ink must start after the blank
        # columns of the preceding tile and end before the next sprite (font columns, checked on the disc font).
        font_path = ROOT / "build/black-matrix/rerelease-font.bin"
        if not font_path.exists():
            self.skipTest("rerelease font not extracted")
        font = font_path.read_bytes()
        for token in (0x13, 0x14, 0x15):
            sprite = paired_tiles.Image.frombytes("1", (16, 12), font[token * 24:token * 24 + 24]).convert("L")
            left, _, right, _ = sprite.getbbox()
            self.assertGreaterEqual(left, 0)
            self.assertLessEqual(right, 13, hex(token))

    def test_punctuation_ending_line_places_its_padding(self):
        # A 17-cell line whose text fills 16 tiles and ends in '?' keeps its native 17 tokens.
        record = [text_line(17), text_line(17), text_line(16)]
        glyphs = dict(GLYPHS, **{".": 0x13, "?": 0x14, "!": 0x15})
        sixteen = next("H" * count for count in range(10, 30)
                       if -(-paired_tiles.ProportionalFont().width("H" * count) // 13) == 16)
        scenario, entries = make_scenario([record])
        tokens = {}
        built = build_sd.replace_messages(
            scenario, [dict(row(entries[0], english_lines=[sixteen + "?", "Ok.", None], text_layout="proportional"), member=0)],
            glyphs, tokens)
        lines = read_lines(built, entries[0][0])
        self.assertEqual((len(lines[0]), lines[0][-1]), (17, 0x14))
        self.assertEqual(sum(map(len, lines)), 50)
        self.assertEqual(lines[2], record[2])

    def test_punctuation_extension_then_trailing_blank_place_two_padding_cells(self):
        # widths [17, 17, 16] = 50 tokens; three short lines leave 2 cells that no ordinary column can take:
        # one goes in front of the final '!' (17th column), the last is a trailing blank (member 334 case).
        record = [text_line(17), text_line(17), text_line(16)]
        glyphs = dict(GLYPHS, **{".": 0x13, "?": 0x14, "!": 0x15})
        scenario, entries = make_scenario([record])
        built = build_sd.replace_messages(
            scenario, [dict(row(entries[0], english_lines=["Hi", "Yo", "Ok!!"], text_layout="proportional"), member=0)],
            glyphs, {})
        lines = read_lines(built, entries[0][0])
        self.assertEqual(sum(map(len, lines)), 50)
        # the line holds 17 tokens ending in the punctuation, then the trailing blank wraps below it
        self.assertEqual((len(lines[2]), lines[2][-2], lines[2][-1]), (18, 0x15, BLANK))
    def test_global_proportional_layout_and_row_override(self):
        record = [text_line(4), text_line(4)]
        scenario, entries = make_scenario([record, record])
        rows = [row(entries[0], english_lines=["Hi there", "ok"], pair_glyphs=True),
                row(entries[1], english_lines=["Hi", "ok"], pair_glyphs=True, text_layout="paired")]
        tokens = {}
        built = run_rows(scenario, rows, tokens, layout="proportional")
        self.assertTrue(any(isinstance(key, bytes) for key in tokens))
        self.assertEqual(Decoder(tokens).paired(read_lines(built, entries[1][0])[0]), "Hi")
        with self.assertRaisesRegex(ValueError, "text_layout"):
            run_rows(scenario, [row(entries[0], english_lines=["a", "b"], text_layout="wide")], {})


class DefaultsOffTests(unittest.TestCase):
    def setUp(self):
        self.record = [text_line(5), [DYNAMIC], text_line(4), text_line(3)]
        self.scenario, self.entries = make_scenario([self.record, [text_line(4), text_line(4)]])
        self.rows = [row(self.entries[0], english_lines=["Hello", None, "ab cd", "x"], pair_glyphs=True),
                     row(self.entries[1], english="Hi\nyo")]

    def test_existing_rows_encode_exactly_as_before(self):
        tokens = {}
        built = run_rows(self.scenario, self.rows, tokens)
        self.assertEqual(tokens, {"He": 0x800, "ll": 0x801, "o ": 0x802, "ab": 0x803, " c": 0x804, "d ": 0x805, "x ": 0x806})
        first, second = (read_lines(built, entry[0]) for entry in self.entries)
        self.assertEqual(first, [[0x800, 0x801, 0x802, BLANK, BLANK], [DYNAMIC], [0x803, 0x804, 0x805, BLANK],
                                 [0x806, BLANK, BLANK]])
        native = [GLYPHS[c] for c in "Hi  "]
        self.assertEqual(second, [native, [GLYPHS[c] for c in "yo  "]])

    def test_explicit_defaults_match_no_options(self):
        plain, with_defaults = {}, {}
        a = run_rows(self.scenario, self.rows, plain)
        b = run_rows(self.scenario, self.rows, with_defaults, layout="rows", wrap=False, reflow=False, report=None)
        self.assertEqual(a, b)
        self.assertEqual(plain, with_defaults)

    def test_wrapping_never_happens_without_opt_in(self):
        scenario, entries = make_scenario([[text_line(6), text_line(6)]])
        source = row(entries[0], english_lines=["aaa", "bbb ccc"], pair_glyphs=True)
        tokens = {}
        built = run_rows(scenario, [source], tokens)
        self.assertEqual(Decoder(tokens).paired(read_lines(built, entries[0][0])[0]), "aaa")
        self.assertEqual(tokens and [k for k in tokens if not isinstance(k, str)], [])
        # opting in reflows the very same row
        tokens = {}
        built = run_rows(scenario, [source], tokens, reflow=True)
        self.assertEqual([Decoder(tokens).paired(line) for line in read_lines(built, entries[0][0])],
                         ["aaa bbb ccc", ""])
        with self.assertRaisesRegex(ValueError, "requires wrapping"):
            run_rows(scenario, [row(entries[0], english=["a"], wrap=False)], {})

    def test_paired_font_source_is_unchanged_for_pair_only_tables(self):
        pairs = {"He": 0x800, "ll": 0x801, "o ": 0x802}
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "font.c"
            build_sd.write_paired_font(path, pairs)
            written = path.read_text()
        _, expected = paired_tiles.render_pairs("Hello ")
        words = [", ".join(f"{value:#010x}u" for value in struct.unpack(">24I", tile)) for tile in expected]
        self.assertEqual(written, '#include "roo.h"\n\nconst roo_u32 bm_paired_tiles[][24] = {\n'
                         + "".join(f"    {{{w}}},\n" for w in words) + "};\nconst roo_u32 bm_paired_count = 3u;\n")

    def test_mixed_font_table_keeps_pair_tiles_and_appends_proportional_tiles(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "mixed.c"
            custom = bytes(range(96))
            build_sd.write_paired_font(path, {"He": 0x800, custom: 0x801})
            text = path.read_text()
        _, pair = paired_tiles.render_pairs("He")
        rows = [line for line in text.splitlines() if line.startswith("    {")]
        self.assertEqual(len(rows), 2)
        self.assertIn(f"{struct.unpack('>24I', pair[0])[2]:#010x}u", rows[0])
        self.assertIn(f"{struct.unpack('>24I', custom)[0]:#010x}u", rows[1])
        self.assertIn("bm_paired_count = 2u;", text)


class NativeWindowTests(unittest.TestCase):
    """The 17-column dialogue window (typewriter consumer 0x0604d174): only columns 0..15 take ordinary tokens."""

    def build(self, widths, lines, **fields):
        scenario, entries = make_scenario([[text_line(width) for width in widths]])
        tokens = {}
        built = run_rows(scenario, [row(entries[0], english_lines=lines, **fields)], tokens)
        return scenario, built, entries, tokens

    def test_column_rule_matches_the_native_consumer(self):
        ok = build_sd.native_column_ok
        self.assertTrue(all(ok(column, 0x20) for column in range(15)))
        self.assertTrue(ok(15, 0x20) and ok(15, 0x10) and not ok(15, 0x0F))  # opening brackets wrap in column 16
        self.assertTrue(ok(16, 0x10) and ok(16, 0x1F))
        self.assertFalse(ok(16, 0x20) or ok(16, 0x0F) or ok(16, 0x0800) or ok(16, 0x84))
        self.assertFalse(ok(17, 0x10))
        self.assertIsNone(build_sd.layout_violation([0x84] * 16 + [0x10]))
        self.assertEqual(build_sd.layout_violation([0x84] * 16 + [0x20]), (16, 0x20))

    def test_a_17_cell_line_gives_its_last_cell_to_a_line_with_room(self):
        scenario, built, entries, tokens = self.build([17, 15], ["Hello", "world"], pair_glyphs=True)
        lines = read_lines(built, entries[0][0])
        self.assertEqual([len(line) for line in lines], [16, 16])  # F000 moved from index 17 to 16
        self.assertEqual(len(built), len(scenario))
        self.assertEqual(sum(map(len, lines)) + 1, 17 + 15 + 1)
        self.assertTrue(all(build_sd.layout_violation(line) is None for line in lines))

    def test_full_lines_keep_the_total_by_trailing_blanks_after_the_last_line(self):
        for widths in ([17], [17, 17], [16, 17]):
            _, built, entries, _ = self.build(widths, ["ab"] * len(widths), pair_glyphs=True)
            lines = read_lines(built, entries[0][0])
            self.assertEqual(sum(map(len, lines)) + len(lines) - 1, sum(widths) + len(widths) - 1, widths)
            self.assertEqual([len(line) for line in lines[:-1]], [16] * (len(widths) - 1))
            self.assertEqual(lines[-1][-1], BLANK)
            self.assertEqual(len(lines[-1]), 16 + sum(widths) - 16 * len(widths))

    def test_tail_padding_that_would_open_an_extra_page_fails_clearly(self):
        with self.assertRaisesRegex(ValueError, "no layout fits: 2 padding cell"):
            self.build([17, 17, 16], ["a", "b", "c"], pair_glyphs=True)
        with self.assertRaisesRegex(ValueError, "no layout fits: 3 padding cell"):
            self.build([17, 17, 17], ["a", "b", "c"], pair_glyphs=True)
        # a retained (dynamic) final line cannot hold trailing blanks
        with self.assertRaisesRegex(ValueError, "no layout fits"):
            scenario, entries = make_scenario([[text_line(17), [DYNAMIC]]])
            run_rows(scenario, [row(entries[0], english_lines=["a", None], pair_glyphs=True)], {})

    def test_text_that_fills_the_17th_cell_needs_a_punctuation_glyph(self):
        glyphs = dict(GLYPHS, **{"?": 0x14, "!": 0x15})
        scenario, entries = make_scenario([[text_line(17)]])
        built = build_sd.replace_messages(scenario, [dict(row(entries[0], english_lines=["Want some juice now?"[:16] + "?"]),
                                                          member=0)], glyphs, {})
        line = read_lines(built, entries[0][0])[0]
        self.assertEqual((len(line), line[-1]), (17, 0x14))
        with self.assertRaisesRegex(ValueError, "fills 17 cells.*shorten"):
            build_sd.replace_messages(scenario, [dict(row(entries[0], english_lines=["x" * 17]), member=0)], glyphs, {})
        with self.assertRaisesRegex(ValueError, "fills 17 cells"):  # a tile is never a punctuation token
            self.build([17], ["y" * 33], pair_glyphs=True)

    def test_wrapped_text_uses_16_cells_per_17_cell_line(self):
        scenario, entries = make_scenario([[text_line(17), text_line(17), text_line(15)]])
        tokens = {}
        built = run_rows(scenario, [row(entries[0], english="a" * 31 + " " + "b" * 31, pair_glyphs=True, wrap=True)], tokens)
        decoded = [Decoder(tokens).paired(line) for line in read_lines(built, entries[0][0])]
        self.assertEqual(decoded[:2], ["a" * 31, "b" * 31])
        with self.assertRaisesRegex(ValueError, "exceeds line"):
            run_rows(scenario, [row(entries[0], english="a" * 33, pair_glyphs=True, wrap=True)], {})

    def test_long_choice_list_lines_keep_their_native_width(self):
        scenario, entries = make_scenario([[text_line(20)]])
        tokens = {}
        built = run_rows(scenario, [row(entries[0], english_lines=["Yes" + " " * 7 + "No"])], tokens)
        line = read_lines(built, entries[0][0])[0]
        self.assertEqual(len(line), 20)
        with self.assertRaisesRegex(ValueError, "at most 20 characters"):
            run_rows(scenario, [row(entries[0], english_lines=["z" * 21])], {})

    def test_record_token_limit_follows_the_native_builder_not_64(self):
        self.assertEqual(build_sd.MAX_RECORD_TOKENS, 128)
        for lines in ([text_line(16)] * 4 + [text_line(2)], [text_line(16)] * 7):  # 70 and 118 tokens
            scenario, entries = make_scenario([lines])
            built = run_rows(scenario, [row(entries[0], english_lines=["ab"] * len(lines), pair_glyphs=True)], {})
            self.assertEqual(len(built), len(scenario))
        scenario, entries = make_scenario([[text_line(16)] * 8])  # 135 tokens
        with self.assertRaisesRegex(ValueError, "invalid token count"):
            run_rows(scenario, [row(entries[0], english_lines=["ab"] * 8, pair_glyphs=True)], {})


class InlineControlTests(unittest.TestCase):
    """{f101}/{name}/{style} placeholders stand for the native controls of the Japanese line."""

    NAME = 0xF101

    def build(self, lines, rows=None, **fields):
        scenario, entries = make_scenario([lines])
        tokens = {}
        options = fields.pop("options", {})
        built = run_rows(scenario, [row(entries[0], pair_glyphs=True, **fields)], tokens, **options)
        return scenario, built, entries, tokens

    def test_placeholder_keeps_the_control_and_the_token_count(self):
        line = [0x41, self.NAME, 0x42] + text_line(4)  # 【 name 】 plus four characters
        scenario, built, entries, tokens = self.build([line], english_lines=["{f101} wrote today"])
        out = read_lines(built, entries[0][0])[0]
        self.assertEqual(len(built), len(scenario))
        self.assertEqual((len(out), out[0]), (7, self.NAME))
        self.assertEqual(Decoder(tokens).paired(out[1:]), " wrote today")
        self.assertIsNone(build_sd.layout_violation(out, build_sd.DynamicColumns()))

    def test_control_stays_between_its_segments_in_order(self):
        line = text_line(3) + [self.NAME] + text_line(3) + [0xF200] + text_line(4)
        _, built, entries, tokens = self.build([line], english_lines=["To {name} and {f200}ok"])
        out = read_lines(built, entries[0][0])[0]
        self.assertEqual([token for token in out if token >= 0xF000], [self.NAME, 0xF200])
        first, second = out.index(self.NAME), out.index(0xF200)
        self.assertEqual(Decoder(tokens).paired(out[:first]), "To")
        self.assertEqual(Decoder(tokens).paired(out[first + 1:second]), " and")
        self.assertEqual(Decoder(tokens).paired(out[second + 1:]), "ok")
        self.assertEqual(len(out), len(line))  # the 2 cells the controls' columns left over are trailing blanks

    def test_wrong_placeholder_count_or_kind_fails(self):
        line = [0x41, self.NAME, 0x42] + text_line(4)
        with self.assertRaisesRegex(ValueError, "must be retained"):
            self.build([line], english_lines=["no placeholder"])
        with self.assertRaisesRegex(ValueError, "2 placeholder.*1 control"):
            self.build([line], english_lines=["{f101} and {f101}"])
        with self.assertRaisesRegex(ValueError, "0 placeholder.*1 control|1 placeholder.*0 control"):
            self.build([text_line(7)], english_lines=["{f101} x"])
        with self.assertRaisesRegex(ValueError, "placeholder \\{f100\\} stands where.*0xf101"):
            self.build([line], english_lines=["{f100} x"])
        with self.assertRaisesRegex(ValueError, "placeholder \\{style\\}"):
            self.build([line], english_lines=["{style} x"])

    def test_the_runtime_name_width_is_reserved(self):
        self.assertEqual(build_sd.DYNAMIC_NAME_COLUMNS, 8)
        line = [self.NAME] + text_line(9)  # 10 tokens
        native = dict(text_layout="native")
        # 8 reserved name columns + 8 characters = 16 columns: fits; the spare token is a trailing blank
        _, built, entries, _ = self.build([line], english_lines=["{f101}12345678"], **native)
        out = read_lines(built, entries[0][0])[0]
        self.assertEqual((len(out), out[0], out[-1]), (10, self.NAME, BLANK))
        # a ninth character would take the 17th column, which only punctuation may use
        with self.assertRaisesRegex(ValueError, "fills 17 cells"):
            self.build([line], english_lines=["{f101}123456789"], **native)
        # a shorter reservation is opt-in per row and per reference
        for reserved in (7, {"f101": 7}, {"default": 7}):
            self.build([line], english_lines=["{f101}123456789"], dynamic_columns=reserved, **native)
        with self.assertRaisesRegex(ValueError, "1..9"):
            self.build([line], english_lines=["{f101}1"], dynamic_columns=10, **native)
        wide = [self.NAME] + text_line(15)
        with self.assertRaisesRegex(ValueError, "name width 8"):
            self.build([wide], english_lines=["{f101}" + "x" * 11], **native)

    def test_style_controls_take_no_column(self):
        line = text_line(2) + [0xF200] + text_line(15)  # 18 tokens, 17 columns
        _, built, entries, tokens = self.build([line], english_lines=["ab{f200}" + "c" * 14])
        out = read_lines(built, entries[0][0])[0]
        self.assertEqual((len(out), out[1]), (18, 0xF200))
        self.assertEqual(Decoder(tokens).paired(out[2:]), "c" * 14)

    def test_text_needing_more_tokens_than_the_line_borrows_padding(self):
        label = [0x41, self.NAME, 0x42]
        body = text_line(14)
        scenario, built, entries, tokens = self.build(
            [label, body], english_lines=["{f101} said hello", "ok"])
        lines = read_lines(built, entries[0][0])
        self.assertEqual(len(built), len(scenario))
        self.assertGreater(len(lines[0]), 3)
        self.assertEqual(sum(map(len, lines)), 3 + 14)
        self.assertEqual(lines[0][0], self.NAME)
        with self.assertRaisesRegex(ValueError, "more token"):
            self.build([label, text_line(1)], english_lines=["{f101} said hello", "ok"])

    def test_speaker_label_placeholder_pads_to_the_native_cells(self):
        label = [0x41, 0xF100, 0x42]
        _, built, entries, tokens = self.build(
            [label, text_line(10), text_line(10)], english="hello there my friend", speaker="{f100}", wrap=True)
        lines = read_lines(built, entries[0][0])
        self.assertEqual(lines[0], [0xF100, BLANK, BLANK])
        # budget wrapping: the whole sentence fits one 16-cell line; the 23 tokens of the record stay
        self.assertEqual([len(line) for line in lines], [3, 11, 9])
        self.assertEqual(Decoder(tokens).paired(lines[1]), "hello there my friend")
        self.assertEqual(Decoder(tokens).paired(lines[2]), "")

    def test_wrapped_text_may_carry_placeholders_across_lines(self):
        first = [self.NAME] + text_line(6)
        _, built, entries, tokens = self.build(
            [first, text_line(10)], english="{name} wrote today and slept", wrap=True)
        lines = read_lines(built, entries[0][0])
        self.assertEqual(sum(map(len, lines)), 7 + 10)
        controls = [token for line in lines for token in line if token >= 0xF000]
        self.assertEqual(controls, [self.NAME])
        self.assertTrue(all(build_sd.layout_violation(line, build_sd.DynamicColumns()) is None for line in lines))
        # the wrap measure reserves the name width: a name plus a long word cannot share a line
        with self.assertRaisesRegex(ValueError, "word|does not fit|more token"):
            self.build([first, text_line(2)], english="{name} unbelievably extraordinary words", wrap=True)

    def test_wrapped_rows_must_keep_every_control(self):
        first = [self.NAME] + text_line(6)
        with self.assertRaisesRegex(ValueError, "no placeholder|1 control"):
            self.build([first, [0xF101] + text_line(3)], english="{name} only one", wrap=True)

    def test_proportional_segments_are_their_own_tile_runs(self):
        line = [0x41, self.NAME, 0x42] + text_line(6)
        _, built, entries, tokens = self.build([line], english_lines=["{f101} wrote today"], text_layout="proportional")
        out = read_lines(built, entries[0][0])[0]
        self.assertEqual(out[0], self.NAME)
        font = paired_tiles.ProportionalFont()
        used = -(-(font.width(" wrote today")) // 16)
        self.assertEqual(len(out), 9)
        tiles = [key for key, token in tokens.items() if isinstance(key, bytes) and token in out]
        self.assertTrue(tiles and used >= 1)

    def test_rows_without_placeholders_are_unchanged(self):
        line = [0x41, self.NAME, 0x42] + text_line(4)
        with self.assertRaisesRegex(ValueError, "must be retained"):
            self.build([line], english_lines=["plain"])
        _, built, entries, _ = self.build([line, text_line(3)], english_lines=[None, "ok"])
        self.assertEqual(read_lines(built, entries[0][0])[0], line)


class MenuColumnTests(unittest.TestCase):
    """Opcode 32 menus: P items of 10 cells; english_columns places options where the Japanese ones start."""

    def menu(self, words, text_layout=None, **fields):
        """`words`: Japanese cell strings per item; text letters map to text_line cells, ' ' to the native blank."""
        line = []
        for item in words:
            line += [BLANK if char == " " else 0x80 + ord(char) for char in item.ljust(10)]
        scenario, entries = make_scenario([[line]])
        if text_layout:
            fields["text_layout"] = text_layout
        built = run_rows(scenario, [row(entries[0], **fields)], {})
        return line, scenario, built, entries

    def native(self, tokens):
        back = {token: char for char, token in GLYPHS.items()}
        return "".join(back[token] for token in tokens)

    def test_options_start_where_the_japanese_options_start(self):
        line, scenario, built, entries = self.menu(["ABCDEF", "GHIJKLMN"], english_columns=[["Continue", "Start"]])
        out = read_lines(built, entries[0][0])[0]
        self.assertEqual(len(out), 20)
        self.assertEqual(self.native(out), "Continue  Start     ")
        self.assertEqual(len(built), len(scenario))

    def test_leading_blanks_of_an_item_are_kept(self):
        line, _, built, entries = self.menu(["  ABCDEF", "G"], english_columns=[["Hi", "Go"]])
        out = read_lines(built, entries[0][0])[0]
        self.assertEqual(self.native(out), "  Hi      Go        ")

    def test_option_longer_than_its_span_fails(self):
        with self.assertRaisesRegex(ValueError, "option 1.*at most 10 characters"):
            self.menu(["ABCDEF", "G"], english_columns=[["Eleven char", "x"]])
        with self.assertRaisesRegex(ValueError, "option 1.*span 8.*at most 8 characters"):
            self.menu(["  ABCDEF", "G"], english_columns=[["123456789", "x"]])

    def test_items_are_cut_on_the_cell_grid_not_on_blanks(self):
        # adjacent full items and an item with an inner blank are single options
        line, _, built, entries = self.menu(
            ["ABCDEFGHIJ", "KLMNOPQRST", "AB CD "], english_columns=[["One", "Two", "Three four"[:10]]])
        out = read_lines(built, entries[0][0])[0]
        self.assertEqual(self.native(out), "One       Two       Three four")
        with self.assertRaisesRegex(ValueError, "needs 3 option.*cells \\[0, 10, 20\\]"):
            self.menu(["ABCDEFGHIJ", "KLMNOPQRST", "AB CD "], english_columns=[["a", "b"]])

    def test_none_keeps_an_option_or_the_whole_line_and_blank_items_stay(self):
        line, _, built, entries = self.menu(["ABC", "", "DEF"], english_columns=[["Yes", None]])
        out = read_lines(built, entries[0][0])[0]
        self.assertEqual(self.native(out[:3]), "Yes")
        self.assertEqual(out[10:20], line[10:20])
        self.assertEqual(out[20:], line[20:])
        _, _, built, entries = self.menu(["ABC", "DEF"], english_columns=[None])
        self.assertEqual(read_lines(built, entries[0][0])[0], self.menu(["ABC", "DEF"], english_columns=[None])[0])

    def test_proportional_options_use_the_pixel_span(self):
        font = paired_tiles.ProportionalFont()
        text = "Return to town"
        self.assertLessEqual(font.width(text), 130)
        _, scenario, built, entries = self.menu(["ABCDEF", "GHIJKL"], text_layout="proportional",
                                                english_columns=[[text, "No"]])
        out = read_lines(built, entries[0][0])[0]
        self.assertEqual(len(out), 20)
        self.assertEqual(len(built), len(scenario))
        with self.assertRaisesRegex(ValueError, "needs 18 cells .* but only 10 are available"):
            self.menu(["ABCDEF", "GHIJKL"], text_layout="proportional",
                      english_columns=[["Return to town and then some more", "No"]])

    def test_misuse_fails_clearly(self):
        with self.assertRaisesRegex(ValueError, "replaces english"):
            self.menu(["AB", "CD"], english_columns=[["a", "b"]], english_lines=["x"])
        with self.assertRaisesRegex(ValueError, "one entry per line"):
            self.menu(["AB", "CD"], english_columns=[["a", "b"], ["c"]])
        with self.assertRaisesRegex(ValueError, "whole number of 10-cell"):
            scenario, entries = make_scenario([[text_line(15)]])
            run_rows(scenario, [row(entries[0], english_columns=[["a", "b"]])], {})
        scenario, entries = make_scenario([[text_line(5) + [0xF101] + text_line(14)]])
        with self.assertRaisesRegex(ValueError, "control tokens"):
            run_rows(scenario, [row(entries[0], english_columns=[["a", "b"]])], {})

    def test_batch_expansion_passes_the_new_fields_through(self):
        import full_batches
        recs = {"h": dict(lines=["x"], locations=[dict(member=3, offset=18, opcode=32)])}
        entries = [dict(source_sha256="h", english_columns=[["A", "B"]], dynamic_columns=6, item_cells=10, notes="n"),
                   dict(source_sha256="h", english="{name} hi", speaker="{f100}")]
        rows = full_batches.expand(entries, recs)
        self.assertEqual(rows[0]["english_columns"], [["A", "B"]])
        self.assertEqual((rows[0]["dynamic_columns"], rows[0]["item_cells"], rows[0]["text_layout"]), (6, 10, "proportional"))
        self.assertNotIn("wrap", rows[0])
        self.assertEqual((rows[1]["speaker"], rows[1]["wrap"]), ("{f100}", True))


def make_archive(bodies, header_sectors=1):
    """A CMP archive whose members are the given byte strings (padded to whole sectors)."""
    header = bytearray(2048 * header_sectors)
    header[:4] = b"CMP "
    struct.pack_into(">HH", header, 8, len(bodies), header_sectors)
    data, sector = bytearray(), header_sectors
    for index, body in enumerate(bodies):
        body = bytes(body) + bytes(-len(body) % 2048 or (2048 if not body else 0))
        struct.pack_into(">HH", header, 16 + 4 * index, sector, len(body) // 2048)
        data += body
        sector += len(body) // 2048
    return bytes(header) + bytes(data)


def counted(tokens):
    return struct.pack(">H", len(tokens)) + struct.pack(f">{len(tokens)}H", *tokens)


def record_sha(raw):
    return hashlib.sha256(raw).hexdigest()


PUNCT = dict(GLYPHS, **{".": 0x13, "?": 0x14, "!": 0x15})


class SystemTextPathTests(unittest.TestCase):
    """PARAMETA items/names, CHAR.DAT battle strings, SYSTEM.DAT member 18, member 6 and retained labels."""

    def test_member_table_may_span_several_header_sectors(self):
        archive = make_archive([b"a" * 10, b"b" * 10], header_sectors=2)
        self.assertEqual(build_sd.read_member(archive, 1), (2048 * 3, 2048 * 4))
        with self.assertRaisesRegex(ValueError, "Invalid member"):
            build_sd.read_member(archive, 2)

    def test_parameter_member_6_uses_the_same_slot_path_as_member_5(self):
        slot = counted(text_line(14))
        member = (slot + bytes(128 - len(slot))) * 2
        archive = make_archive([b"x", b"y", member])
        rows = [dict(member=2, offset=128, source_sha256=record_sha(slot), english_lines=["Hello there"],
                     text_layout="proportional")]
        built = build_sd.replace_messages(archive, rows, GLYPHS, {}, record_stride=128)
        start, _ = build_sd.read_member(archive, 2)
        self.assertEqual(built[start:start + 128], archive[start:start + 128])
        self.assertNotEqual(built[start + 128:start + 256], archive[start + 128:start + 256])
        bad = [dict(rows[0], source_sha256="0" * 64)]
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            build_sd.replace_messages(archive, bad, GLYPHS, {}, record_stride=128)

    def test_name_field_keeps_count_cells_and_blank_padding(self):
        raw = counted(text_line(3))
        field = raw + struct.pack(">5H", *[0x20] * 5)
        member = bytes(16) + field + bytes(40)
        archive = make_archive([member])
        row = dict(member=0, offset=16, source_sha256=record_sha(raw), english_lines=["Abel"], text_layout="proportional")
        tokens = {}
        built = build_sd.replace_name_fields(archive, [row], GLYPHS, tokens)
        start, _ = build_sd.read_member(archive, 0)
        count, *cells = struct.unpack_from(">9H", built, start + 16)
        font = paired_tiles.ProportionalFont()
        used = -(-font.width("Abel") // 13)
        self.assertEqual(count, max(3, used))
        self.assertEqual(len(cells), 8)
        self.assertTrue(all(token == BLANK for token in cells[used:]))
        self.assertEqual(built[:start + 16], archive[:start + 16])
        self.assertEqual(built[start + 16 + 18:], archive[start + 16 + 18:])
        # longer than the original count raises the count; more than 8 cells fails
        row["english_lines"] = ["Wwwwwwwwwwwwwwwwwwww"]
        with self.assertRaisesRegex(ValueError, "needs 9 cells|needs 1[0-9] cells|needs 2[0-9] cells"):
            build_sd.replace_name_fields(archive, [row], GLYPHS, {})
        # null retains, a changed field fails closed, allow-failures records it and rolls tiles back
        row["english_lines"] = [None]
        self.assertEqual(build_sd.replace_name_fields(archive, [row], GLYPHS, {}), archive)
        row["english_lines"] = ["Abel"]
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            build_sd.replace_name_fields(archive, [dict(row, source_sha256="0" * 64)], GLYPHS, {})
        failures, tiles = [], {}
        built = build_sd.replace_name_fields(
            archive, [dict(row, english_lines=["Wwwwwwwwwwwwwwwwwwww"]), dict(row)], GLYPHS, tiles, failures=failures)
        self.assertEqual(len(failures), 1)
        self.assertEqual(sorted(tiles.values()), list(range(0x800, 0x800 + len(tiles))))
        self.assertNotEqual(built, archive)

    def test_eid_names_apply_to_members_8_and_9_with_their_own_hashes(self):
        raw = counted(text_line(2))
        record = bytes(18) + raw + struct.pack(">6H", *[0x20] * 6)
        record += bytes(136 - len(record))
        eight = bytes(16) + record
        nine = bytes(16) + record
        archive = make_archive([eight, nine])
        row = dict(member=0, also_members=[1], record=0, field_offset=18, offset=34,
                   source_sha256=record_sha(raw), english_lines=["Ed"], text_layout="proportional")
        built = build_sd.replace_eid_names(archive, [row], GLYPHS, {})
        for member in (0, 1):
            start, _ = build_sd.read_member(built, member)
            self.assertNotEqual(built[start + 34:start + 54], archive[start + 34:start + 54])
        with self.assertRaisesRegex(ValueError, "name offset"):
            build_sd.replace_eid_names(archive, [dict(row, offset=36)], GLYPHS, {})

    def make_items(self):
        member = bytearray(b"ILD " + struct.pack(">HH", 0x100, build_sd.ITEM_RECORDS))
        member += bytes(build_sd.ITEM_FIRST - len(member))
        name = counted(text_line(4))
        desc_tokens = text_line(7) + [0xF000] + text_line(16) + [0xF000] + text_line(16)
        desc = counted(desc_tokens)
        for item in range(build_sd.ITEM_RECORDS):
            record = bytearray(build_sd.ITEM_STRIDE)
            record[:len(name)] = name
            record[len(name):18] = struct.pack(">4H", *[0x20] * 4)
            record[30:30 + len(desc)] = desc
            record[30 + len(desc):] = struct.pack(f">{(build_sd.ITEM_STRIDE - 30 - len(desc)) // 2}H",
                                                  *[0x20] * ((build_sd.ITEM_STRIDE - 30 - len(desc)) // 2))
            member += record
        return make_archive([b"z", bytes(member)]), name, desc

    def test_item_rows_split_the_18_byte_name_field_from_the_counted_description(self):
        archive, name, desc = self.make_items()
        base = build_sd.ITEM_FIRST + build_sd.ITEM_STRIDE * 5
        rows = [dict(member=1, item=5, field="name", offset=base, source_sha256=record_sha(name),
                     english_lines=["Gladius"], text_layout="proportional"),
                dict(member=1, item=5, field="desc", offset=base + 30, source_sha256=record_sha(desc),
                     english_lines=[None, "* Absorbs spirit energy.", "Base: Gladius"], text_layout="proportional")]
        built = build_sd.replace_item_rows(archive, rows, GLYPHS, {})
        start, _ = build_sd.read_member(archive, 1)
        changed = [i for i in range(len(archive)) if archive[i] != built[i]]
        self.assertTrue(changed)
        low, high = start + base, start + base + build_sd.ITEM_STRIDE
        self.assertTrue(all(low <= i < high for i in changed))
        out = read_lines(built, start - 2048 + base + 30)
        self.assertEqual(out[0], text_line(7))  # the first line is retained
        self.assertEqual(sum(map(len, out)), 7 + 16 + 16)
        # an offset that is not the record's field, or a description that would overrun the record, fails
        with self.assertRaisesRegex(ValueError, "offset"):
            build_sd.replace_item_rows(archive, [dict(rows[0], offset=base + 2)], GLYPHS, {})
        failures = []
        build_sd.replace_item_rows(archive, [dict(rows[1], item=6)], GLYPHS, {}, failures=failures)
        self.assertEqual(len(failures), 1)
        with self.assertRaisesRegex(ValueError, "493-item"):
            build_sd.replace_item_rows(make_archive([b"z", b"q" * 100]), rows, GLYPHS, {})

    def test_battle_rows_are_encoded_per_16_cell_row_with_null_and_blank_rows(self):
        raw = counted(text_line(48))
        member = bytes(16) + raw + counted(text_line(32))
        archive = make_archive([member], header_sectors=2)
        row = dict(member=0, offset=16, source_sha256=record_sha(raw), tokens=48, row_cells=16,
                   english_rows=["Press START to end", None, ""], text_layout="proportional")
        tokens = {}
        built = build_sd.replace_cell_records(archive, [row], PUNCT, tokens)
        start, _ = build_sd.read_member(archive, 0)
        out = struct.unpack_from(">48H", built, start + 18)
        self.assertEqual(len(out), 48)
        self.assertEqual(out[16:32], tuple(text_line(48)[16:32]))  # null keeps the native row
        self.assertEqual(out[32:], (BLANK,) * 16)  # '' is a blank row
        self.assertNotEqual(out[:16], tuple(text_line(48)[:16]))
        # no F000 appears and the count is unchanged
        self.assertNotIn(0xF000, out)
        self.assertEqual(struct.unpack_from(">H", built, start + 16)[0], 48)
        for bad, message in ((dict(row, english_rows=["a", "b"]), "expected 3"), (dict(row, row_cells=10), "whole rows"),
                             (dict(row, english_rows=["W" * 20, None, ""]), "needs"), (dict(row, tokens=40), "expects 40")):
            with self.assertRaisesRegex(ValueError, message):
                build_sd.replace_cell_records(archive, [bad], PUNCT, {})
        # a row without english is simply untranslated
        self.assertEqual(build_sd.replace_cell_records(archive, [dict(row, english_rows=None)], PUNCT, {}), archive)

    def test_segment_rows_keep_digit_placeholders_at_their_exact_cells(self):
        digits = [GLYPHS[c] for c in "0000/0000"]
        row_tokens = [BLANK] + [0x40] * 5 + digits + [BLANK]  # ' ' label(5) 0000/0000 ' '
        tokens = [BLANK] * 16 + row_tokens + [BLANK] * 16
        raw = counted(tokens)
        archive = make_archive([bytes(16) + raw], header_sectors=1)
        parts = [{"text": "Need BP:", "cells": 6}, {"keep": "0000/0000"}, {"text": "", "cells": 1}]
        row = dict(member=0, offset=16, source_sha256=record_sha(raw), tokens=48, row_cells=16,
                   english_rows=["Summon", parts, ""], text_layout="proportional")
        built = build_sd.replace_cell_records(archive, [row], GLYPHS, {}, layout="proportional")
        start, _ = build_sd.read_member(archive, 0)
        out = struct.unpack_from(">48H", built, start + 18)
        self.assertEqual(out[16 + 6:16 + 15], tuple(digits))  # placeholder cells byte for byte
        self.assertEqual(out[16 + 15], BLANK)
        self.assertNotEqual(out[16:16 + 6], tuple(row_tokens[:6]))  # label cells re-rendered
        self.assertEqual(len(out), 48)
        font = paired_tiles.ProportionalFont()
        self.assertLessEqual(font.width("Need BP:"), 6 * 13)
        for bad, message in (
                ([{"text": "Need BP:", "cells": 5}, {"keep": "0000/0000"}, {"text": "", "cells": 1}], "are not"),
                ([{"text": "Need BP:", "cells": 6}, {"keep": "0000/0000"}], "cover 15 cells"),
                ([{"text": "Need BP:", "cells": 6}, {"keep": "0000/0001"}, {"text": "", "cells": 1}], "are not"),
                ([{"text": "Need BP:", "cells": 5}, {"keep": "0000/0000"}, {"text": "", "cells": 2}], "are not"),
                ([{"text": "Need BP: more", "cells": 6}, {"keep": "0000/0000"}, {"text": "", "cells": 1}], "needs"),
                ([{"text": "x", "cells": 6, "keep": "0"}], "or"),
        ):
            with self.assertRaisesRegex(ValueError, message):
                build_sd.replace_cell_records(archive, [dict(row, english_rows=["Summon", bad, ""])], GLYPHS, {},
                                              layout="proportional")

    def test_fixed_strip_rows_hash_check_the_region_and_write_only_named_slots(self):
        slots = [text_line(6) for _ in range(4)]
        region = b"".join(struct.pack(">6H", *slot) for slot in slots)
        executable = bytes(8) + region + bytes(8)
        row = dict(offset=8, slots=4, slot_cells=6, source_sha256=record_sha(region), english_slots=[None, "Focus", None, ""],
                   text_layout="proportional")
        tiles = {}
        built = build_sd.replace_fixed_strips(executable, executable, [row], GLYPHS, tiles, layout="proportional")
        out = [struct.unpack_from(">6H", built, 8 + 12 * k) for k in range(4)]
        self.assertEqual(out[0], tuple(slots[0]))  # null keeps the slot
        self.assertEqual(out[2], tuple(slots[2]))
        self.assertEqual(out[3], (BLANK,) * 6)  # "" blanks it
        self.assertTrue(all(token >= 0x800 or token == BLANK for token in out[1]))
        self.assertEqual(built[:8], executable[:8])
        self.assertEqual(built[8 + 48:], executable[8 + 48:])
        font = paired_tiles.ProportionalFont()
        self.assertLessEqual(font.width("Focus"), 6 * 13)
        # hash mismatch, a wrong slot count and a slot already changed by an earlier row all fail closed
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            build_sd.replace_fixed_strips(executable, executable, [dict(row, source_sha256="0" * 64)], GLYPHS, {})
        with self.assertRaisesRegex(ValueError, "exactly 4"):
            build_sd.replace_fixed_strips(executable, executable, [dict(row, english_slots=["a"])], GLYPHS, {})
        changed = bytearray(executable)
        changed[8 + 12:8 + 14] = b"\x00\x01"
        with self.assertRaisesRegex(ValueError, "already modified"):
            build_sd.replace_fixed_strips(executable, bytes(changed), [row], GLYPHS, {}, layout="proportional")
        with self.assertRaisesRegex(ValueError, "needs"):
            build_sd.replace_fixed_strips(executable, executable, [dict(row, english_slots=[None, "Wwwwwwwwww", None, None])],
                                          GLYPHS, {}, layout="proportional")
        failures = []
        build_sd.replace_fixed_strips(executable, executable, [dict(row, english_slots=[None, "Wwwwwwwwww", None, None])],
                                      GLYPHS, {}, layout="proportional", failures=failures)
        self.assertEqual(len(failures), 1)

    def test_save_rows_start_at_offset_0_and_keep_every_other_member_byte(self):
        first, second = counted(text_line(8)), counted(text_line(17))
        member = first + bytes(44 - len(first)) + second + bytes(44 - len(second))
        font_member = b"F" * 3000
        archive = make_archive([b"a", font_member, member])
        rows = [dict(member=2, offset=0, source_sha256=record_sha(first), english_lines=["Not in use~"], pair_glyphs=True),
                dict(member=2, offset=44, source_sha256=record_sha(second), english_lines=["Ch.1         Lv"],
                     text_layout="proportional")]
        built = build_sd.replace_cell_records(archive, rows, GLYPHS, {}, layout="proportional")
        start, end = build_sd.read_member(archive, 2)
        self.assertFalse(build_sd.changed_outside(archive, built, [(start, end)]))
        self.assertTrue(build_sd.changed_outside(archive, built, [(start, start + 44)]))
        self.assertEqual(struct.unpack_from(">H", built, start + 44)[0], 17)  # count kept, cells padded in place
        self.assertEqual(struct.unpack_from(">H", built, start)[0], 8)

    def test_exec_labels_keep_null_entries_byte_for_byte(self):
        window = text_line(3) + text_line(6)
        raw = counted(window)
        executable = bytes(8) + raw + bytes(8)
        row = dict(offset=8, source_sha256=record_sha(raw), english_labels=["Abel", None], label_cells=[3, 6],
                   text_layout="proportional")
        built = build_sd.replace_executable_labels(executable, [row], GLYPHS, {})
        out = struct.unpack_from(">9H", built, 10)
        self.assertEqual(out[3:], tuple(text_line(6)))
        self.assertNotEqual(out[:3], tuple(text_line(3)))
        self.assertEqual(build_sd.replace_executable_labels(
            executable, [dict(row, english_labels=[None, None])], GLYPHS, {}), executable)
        # an unpackable label can be retained instead of failing
        failures = []
        build_sd.replace_executable_labels(executable, [dict(row, english_labels=["Wwwwwwwwww", None])],
                                           GLYPHS, {}, failures=failures)
        self.assertEqual(len(failures), 1)

    def test_exec_labels_follow_the_builder_layout_at_13_px(self):
        # Under the proportional builder layout a paired row becomes 13 px slices (3 cells = 39 px); a row that
        # asks for "native" keeps one glyph per cell (the Yes/No box is not drawn by the tile renderer).
        raw = counted(text_line(6))
        executable = bytes(8) + raw + bytes(8)
        font = paired_tiles.ProportionalFont()
        row = dict(offset=8, source_sha256=record_sha(raw), english_labels=["Item", "Stats"], label_cells=[3, 3],
                   pair_glyphs=True)
        tiles = {}
        built = build_sd.replace_executable_labels(executable, [row], GLYPHS, tiles, layout="proportional")
        self.assertTrue(all(isinstance(key, bytes) for key in tiles))  # no paired ASCII tiles
        cells = struct.unpack_from(">6H", built, 10)
        self.assertTrue(all(token >= 0x800 or token == BLANK for token in cells))
        for text in ("Item", "Stats"):
            self.assertLessEqual(font.width(text), 3 * 13)
        # too wide for 39 px: fails (builder never overlaps neighbouring labels)
        failures = []
        build_sd.replace_executable_labels(executable, [dict(row, english_labels=["ACTION", "Stats"])], GLYPHS, {},
                                           layout="proportional", failures=failures)
        self.assertEqual(len(failures), 1)
        self.assertIn("39 px", failures[0]["error"])
        # native override keeps glyph tokens
        native = build_sd.replace_executable_labels(
            executable, [dict(row, english_labels=["Yes", "No"], text_layout="native")], GLYPHS, {},
            layout="proportional")
        self.assertEqual(struct.unpack_from(">6H", native, 10), tuple(GLYPHS[c] for c in "Yes") + (GLYPHS["N"], GLYPHS["o"], BLANK))

    def test_default_names_are_native_glyphs_with_blank_padding_and_fail_closed(self):
        stride, base = build_sd.DEFAULT_NAME_STRIDE, build_sd.DEFAULT_NAME_TABLE
        records = [[0xD0, 0x113, 0xFA], [0x10E, 0xF1, 0xE5, 0xD0, 0xD1]]
        table = b"".join(struct.pack(">H8H", len(cells), *cells, *([0x20] * (8 - len(cells)))) for cells in records)
        executable = bytes(base) + table + bytes(8)
        rows = [dict(offset=base + i * stride, source_sha256=record_sha(table[i * stride:i * stride + 2 + 2 * len(cells)]),
                     original_count=len(cells), english=name)
                for i, (cells, name) in enumerate(zip(records, ("Abel", "Michette")))]
        built = build_sd.replace_default_names(executable, rows, GLYPHS)
        self.assertEqual(len(built), len(executable))
        for row, name in zip(rows, ("Abel", "Michette")):
            count, *cells = struct.unpack_from(">9H", built, row["offset"])
            self.assertEqual(count, len(name))
            self.assertEqual(cells, [GLYPHS[c] for c in name] + [BLANK] * (8 - len(name)))
            self.assertTrue(all(token < 0x800 for token in cells))
        self.assertEqual(built[:base], executable[:base])
        self.assertEqual(built[base + 2 * stride:], executable[base + 2 * stride:])
        for bad in (dict(english="Michettes"), dict(english=""), dict(english="Ab\u00e9l"), dict(english="A B"),
                    dict(source_sha256="0" * 64), dict(offset=base + 4), dict(offset=base - stride), dict(original_count=2)):
            with self.assertRaises(ValueError, msg=bad):
                build_sd.replace_default_names(executable, [dict(rows[0], **bad)], GLYPHS)
        with self.assertRaises(ValueError):  # overlapping rows
            build_sd.replace_default_names(executable, [rows[0], rows[0]], GLYPHS)
        failures = []
        self.assertEqual(build_sd.replace_default_names(executable, [dict(rows[0], english="Michettes")], GLYPHS,
                                                        failures=failures), executable)
        self.assertEqual(len(failures), 1)

    def test_scenario_failures_are_skipped_only_with_an_explicit_list(self):
        scenario, entries = make_scenario([[text_line(4)], [text_line(4)]])
        good = row(entries[0], english_lines=["Hi"], text_layout="proportional")
        bad = row(entries[1], english_lines=["W" * 12], text_layout="proportional")
        with self.assertRaisesRegex(ValueError, "needs"):
            run_rows(scenario, [good, bad], {})
        failures, tokens = [], {}
        built = run_rows(scenario, [good, bad], tokens, failures=failures)
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]["offset"], entries[1][0])
        self.assertNotEqual(read_lines(built, entries[0][0]), [text_line(4)])
        self.assertEqual(read_lines(built, entries[1][0]), [text_line(4)])

    def test_build_full_merges_in_priority_order_and_reports_superseded_rows(self):
        import build_full
        import json as json_module
        with tempfile.TemporaryDirectory() as temp:
            first, second = pathlib.Path(temp, "a.json"), pathlib.Path(temp, "b.json")
            first.write_text(json_module.dumps([dict(member=1, offset=4, english="x")]))
            second.write_text(json_module.dumps([dict(member=1, offset=4, english="y"), dict(member=2, offset=4, english="z"),
                                                 dict(member=3, offset=8, english_rows=None)]))
            superseded = []
            merged = build_full.merge([first, second], "scenario", superseded)
        self.assertEqual([row["english"] for row in merged if "english" in row], ["x", "z"])
        self.assertEqual(superseded[0]["kept"], "a.json")
        self.assertEqual(len(merged), 3)  # the untranslated stub stays for the coverage count
        self.assertFalse(build_full.translated_row(merged[-1]))


def synthetic_scr(cells=8, wide=False):
    """Tiny synthetic SEGA SATURN SCR member: 64x64 name map, `cells` 8bpp cells, grey palette (no game art)."""
    name_size = 0x4000 if wide else 0x2000
    cell_size = cells * 64
    sections = [bytes(name_size), bytes(cell_size), b"".join(struct.pack(">H", 0x8000 | (i // 8) * 0x421) for i in range(256)), b"\0" * 16]
    out = bytearray(0x60)
    out[:16] = b"SEGA SATURN SCR\0"
    position = 0x60
    body = bytearray()
    for index, section in enumerate(sections):
        struct.pack_into(">II", out, 0x20 + 16 * index, position, len(section) + 16)
        body += b"\0" * 16 + section
        position += len(section) + 16
    return bytes(out + body)


class GraphicsReplaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(GAME / "translation/graphics"))
        import graphics_replace
        import sprite_text
        cls.gr = graphics_replace
        cls.st = sprite_text

    def test_retile_round_trip_and_capacity_failure(self):
        import numpy
        import graphics_text
        member = synthetic_scr(cells=8)
        _, _, _, image = graphics_text.decode_scr_indexed(member)
        new = image.copy()
        new[0:8, 0:8] = numpy.arange(64, dtype=numpy.uint8).reshape(8, 8)
        out = graphics_text.retile_scr(member, new)
        self.assertEqual(len(out), len(member))
        self.assertTrue((graphics_text.decode_scr_indexed(out)[3] == new).all())
        crowded = image.copy()
        for tile in range(12):  # twelve distinct tiles cannot fit eight cells
            crowded[0:8, tile * 8:tile * 8 + 8] = tile + 1
        with self.assertRaises(ValueError):
            graphics_text.retile_scr(member, crowded)

    def test_scr_member_hash_mismatch_fails_closed(self):
        spec = dict(member=0, source_sha256="0" * 64, clear_rows="all", lines=[])
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            self.gr.render_scr_member(synthetic_scr(), spec)

    def test_pack_unpack_4bpp(self):
        import numpy
        rows = [[1, 2, 3, 4], [15, 0, 7, 8]]
        self.assertEqual(self.st.unpack4(self.st.pack4(rows), 4, 2).tolist(), rows)
        with self.assertRaises(ValueError):
            self.st.pack4(numpy.array([[16, 0]]))

    def test_variant_maps_require_a_function(self):
        import numpy
        base = numpy.array([[0, 1, 2, 2]])
        self.assertEqual(self.st.derive_map(base, numpy.array([[0, 1, 3, 3]])), {0: 0, 1: 1, 2: 3})
        with self.assertRaisesRegex(ValueError, "function"):
            self.st.derive_map(base, numpy.array([[0, 1, 3, 4]]))

    def test_bitmap_fonts_are_rectangular_and_cover_the_spec(self):
        fonts = self.st.bitmap_fonts()
        for name, font in fonts.items():
            for ch, glyph in font["glyphs"].items():
                rows = glyph.split("/")
                self.assertEqual(len(rows), font["height"], (name, ch))
                self.assertEqual(len({len(row) for row in rows}), 1, (name, ch))
        for target in self.st.load_spec()["targets"]:
            for cand in target["candidates"]:
                if "font" in cand:
                    for group in target["groups"]:
                        self.st.bitmap_mask(cand["font"], group["english"])  # raises on a missing glyph

    def test_bitmap_text_is_ascii_and_spec_hashes_cover_every_part(self):
        spec = self.st.load_spec()
        seen = set()
        for target in spec["targets"]:
            for group in target["groups"]:
                group["english"].encode("ascii")
                for member in target["members"]:
                    hashes = target["sha256"][str(member)]
                    self.assertEqual(len(hashes[str(group["parts"][0])]), 64)
                    for part in group["parts"]:
                        self.assertEqual(len(hashes[str(part)]), 64)
                        key = (target["file"], member, target.get("chunk"), part)
                        self.assertNotIn(key, seen)  # no part is replaced twice
                        seen.add(key)
        self.assertEqual(self.st.sprite_files(), ["CHAR.DAT", "EVENT.DAT", "MINIGAME.DAT", "SYSTEM.DAT"])

    def test_sprite_replacement_is_exact_hash_checked_and_derives_states(self):
        import numpy
        archive, ents = synthetic_sprite_archive()
        spec_target = synthetic_sprite_target(archive, ents)
        work = {"CHAR.DAT": archive}
        out, extents, report = self.st.apply_sprites(work, build_sd.read_member, dict(targets=[spec_target]))
        new = out["CHAR.DAT"]
        self.assertEqual(len(new), len(archive))
        base, blob, parts, data_start = self.st.locate(new, 0, None, build_sd.read_member)
        ranges = sorted(extents["CHAR.DAT"])
        self.assertEqual(len(ranges), 2)
        self.assertFalse(build_sd.changed_outside(archive, new, ranges))  # nothing else moved
        start0, end0, width, height = self.st.part_range(base, parts, data_start, 0)
        start1, end1, _, _ = self.st.part_range(base, parts, data_start, 1)
        first = self.st.unpack4(new[start0:end0], width, height)
        second = self.st.unpack4(new[start1:end1], width, height)
        self.assertEqual(set(numpy.unique(first).tolist()) - {0}, {1, 2})  # outline 1, fill 2 only
        # the original variant maps 1->1, 2->3: the English state-1 part is the same pixels through that map
        lut = {0: 0, 1: 1, 2: 3}
        self.assertEqual([[lut[v] for v in row] for row in first.tolist()], second.tolist())
        self.assertTrue(report[0]["english"] == "HI")

    def test_sprite_hash_mismatch_fails_closed(self):
        archive, ents = synthetic_sprite_archive()
        target = synthetic_sprite_target(archive, ents)
        target["sha256"]["0"]["0"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            self.st.apply_sprites({"CHAR.DAT": archive}, build_sd.read_member, dict(targets=[target]))

    def test_sprite_states_that_are_not_a_function_fail(self):
        archive, ents = synthetic_sprite_archive(variant=(0, 0, 0, 0))  # base 2 maps to both 2 and 3
        target = synthetic_sprite_target(archive, ents)
        with self.assertRaisesRegex(ValueError, "function"):
            self.st.apply_sprites({"CHAR.DAT": archive}, build_sd.read_member, dict(targets=[target]))

    def test_sprite_text_must_fit_and_unknown_glyph_fails(self):
        archive, ents = synthetic_sprite_archive()
        target = synthetic_sprite_target(archive, ents)
        target["groups"][0]["english"] = "HIHIHIHIHIHI"
        with self.assertRaisesRegex(ValueError, "fit"):
            self.st.apply_sprites({"CHAR.DAT": archive}, build_sd.read_member, dict(targets=[target]))
        target["groups"][0]["english"] = "a%"
        with self.assertRaisesRegex(ValueError, "no glyph"):
            self.st.apply_sprites({"CHAR.DAT": archive}, build_sd.read_member, dict(targets=[target]))

    def test_sprite_parts_sharing_data_with_a_replaced_part_fail(self):
        archive, ents = synthetic_sprite_archive(shared_third=True)
        target = synthetic_sprite_target(archive, ents)
        with self.assertRaisesRegex(ValueError, "shares data"):
            self.st.apply_sprites({"CHAR.DAT": archive}, build_sd.read_member, dict(targets=[target]))

    def test_scr_extents_are_the_name_table_and_cells_only(self):
        member = synthetic_scr(cells=8)
        extents = self.gr.scr_extents(0x800, member)
        secs = __import__("graphics_text").parse_scr(member)
        self.assertEqual(extents, [(0x800 + secs[0][0] + 16, 0x800 + secs[0][0] + secs[0][1]),
                                   (0x800 + secs[1][0] + 16, 0x800 + secs[1][0] + secs[1][1])])
        self.assertLess(extents[1][1], 0x800 + len(member))  # palette and misc sections stay out

    def test_card_hash_mismatch_and_coloured_art_fail_closed(self):
        spec = dict(member=0, source_sha256="0" * 64, erase="all", variants=[])
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            self.gr.render_card(synthetic_scr(), spec)
        member = synthetic_scr()
        spec = dict(member=0, source_sha256=self.gr.sha(member), erase="all", variants=[])
        import graphics_text
        names, cells, secs, img = graphics_text.decode_scr_indexed(member)
        coloured = bytearray(member)
        pal = secs[2][0] + 16 + 2 * 200
        struct.pack_into(">H", coloured, pal, 0x8000 | 0x1F)  # index 200 red
        cell = secs[1][0] + 16 + 64 * 3
        coloured[cell] = 200
        names_off = secs[0][0] + 16
        struct.pack_into(">H", coloured, names_off + 2 * 5, 3 * 2)  # a visible tile uses cell 3
        spec["source_sha256"] = self.gr.sha(bytes(coloured))
        with self.assertRaisesRegex(ValueError, "coloured art"):
            self.gr.render_card(bytes(coloured), spec)

    def test_card_renders_into_the_same_name_table_and_fails_when_cells_run_out(self):
        try:
            self.gr.sprite_text.load_font("Arial.ttf", 12)
        except ValueError:
            self.skipTest("system font not available")
        import graphics_text
        member = synthetic_scr(cells=64)
        spec = dict(member=0, source_sha256=self.gr.sha(member), erase="all", colour=[255, 255, 255], font="Arial.ttf", english="Hi",
                    variants=[dict(label="full", lines=[dict(text="Hi", x=8, y=40, size=[20, 14])])])
        out, info = self.gr.render_card(member, spec)
        self.assertEqual(len(out), len(member))
        self.assertEqual(out[:0x60], member[:0x60])  # header untouched
        self.assertLessEqual(info["tiles"], 64)
        self.assertTrue((graphics_text.decode_scr_indexed(out)[3] > 0).any())
        tiny = synthetic_scr(cells=3)
        spec["source_sha256"] = self.gr.sha(tiny)
        with self.assertRaisesRegex(ValueError, "no size fits"):
            self.gr.render_card(tiny, spec)

    def test_specs_name_every_target(self):
        members = [spec["member"] for spec in self.gr.scr_specs()]
        self.assertEqual(sorted(members), [0, 1, 2, 27])
        for spec in self.gr.scr_specs():
            self.assertEqual(len(spec["source_sha256"]), 64)
        cards = self.gr.card_specs()
        self.assertEqual(sorted(card["member"] for card in cards),
                         [689, 690, 691, 692, 693, 695, 701, 707, 713, *range(719, 729)])
        for card in cards:
            self.assertEqual(len(card["source_sha256"]), 64)
            for variant in card["variants"]:
                for line in variant["lines"]:
                    line["text"].encode("ascii")
        titles = {card["member"]: [line["text"] for line in card["variants"][0]["lines"]] for card in cards}
        self.assertEqual(titles[720], ["Chapter 2", "Golgotha Prison", "End"])
        self.assertEqual(titles[728][0], "Final Chapter")
        self.assertIn("Canaan, City of Gluttony", titles[723])


def synthetic_scl4(parts, palette_words=None, shared_third=False):
    """SCL4: header 0x20, one 16-colour palette, part table (size words), nibble data. parts: [(w, h, pixel rows)]."""
    palette = palette_words or [0x8000 + i for i in range(16)]
    out = bytearray(0x20)
    out[:4] = b"SCL4"
    struct.pack_into(">H", out, 0x18, 1)
    struct.pack_into(">H", out, 0x1C, 16)
    for word in palette:
        out += struct.pack(">H", word)
    entries, data = [], bytearray()
    for width, height, rows in parts:
        entries.append((len(data), (width // 8) << 8 | height))
        flat = [v for row in rows for v in row]
        data += bytes(a << 4 | b for a, b in zip(flat[0::2], flat[1::2]))
    if shared_third:
        entries.append((entries[0][0], entries[0][1]))  # a third part aliasing part 0's data
    out += struct.pack(">H", len(entries))
    for offset, size in entries:
        out += struct.pack(">HIH", 0, offset, size)
    out += struct.pack(">HIH", 0, 0, 0)  # terminator
    out += b"\0\0" + data
    return bytes(out)


def synthetic_sprite_archive(variant=(1, 1, 2, 3), shared_third=False):
    """A one-member CMP archive: SCL4 with part 0 (24x8 glyph art) and part 1 (same shape, indices 2 -> 3).

    variant != default makes part 1 map base index 2 to both 3 and 2 (not a function of the base)."""
    glyph = [[2 if (x + y) % 3 == 0 else 1 if x % 2 else 0 for x in range(24)] for y in range(8)]
    lut = {0: 0, 1: 1, 2: 3}
    second = [[lut[v] for v in row] for row in glyph]
    if variant != (1, 1, 2, 3):
        second[2] = list(glyph[2])  # row 2 keeps index 2 while the rest maps it to 3
    blob = synthetic_scl4([(24, 8, glyph), (24, 8, second)], shared_third=shared_third)
    archive = bytearray(2048 * 3)
    archive[:4] = b"CMP "
    struct.pack_into(">H", archive, 8, 1)
    struct.pack_into(">H", archive, 10, 1)
    struct.pack_into(">HH", archive, 16, 1, 1)
    archive[2048:2048 + len(blob)] = blob
    return bytes(archive), (glyph, second)


def synthetic_sprite_target(archive, ents):
    import hashlib
    from numpy import array
    st = __import__("sprite_text")
    base, blob, parts, data_start = st.locate(archive, 0, None, build_sd.read_member)
    hashes = {}
    for part in (0, 1):
        start, end, _, _ = st.part_range(base, parts, data_start, part)
        hashes[str(part)] = hashlib.sha256(archive[start:end]).hexdigest()
    return dict(id="synthetic", file="CHAR.DAT", members=[0], chunk=None,
                style=dict(outline=1, fill=[2], anchor_part=True), candidates=[dict(font="3x5")],
                groups=[dict(parts=[0, 1], english="HI")], sha256={"0": hashes})


import json  # noqa: E402  (unit name tests)


def synthetic_eid_archive(names):
    """PARAMETA-like archive: members 8 and 9 are 511-record EID tables with the given {record: tokens} names."""
    table = bytearray(b"EID " + bytes(12) + bytes(136 * build_sd.EID_RECORDS))
    for record, tokens in names.items():
        offset = build_sd.EID_FIRST + build_sd.EID_STRIDE * record + build_sd.EID_NAME_FIELD
        table[offset:offset + 18] = counted(tokens) + struct.pack(f">{8 - len(tokens)}H", *[0x20] * (8 - len(tokens)))
    return make_archive([b"x"] * 8 + [bytes(table), bytes(table)])


def unit_row(record, tokens, english, **fields):
    offset = build_sd.EID_FIRST + build_sd.EID_STRIDE * record + build_sd.EID_NAME_FIELD
    return dict(dict(file="PARAMETA.DAT", member=8, also_members=[9], record=record, field_offset=18, offset=offset,
                     source_sha256=record_sha(counted(tokens)), english_lines=[english], text_layout="proportional"),
                **fields)


class UnitNameTests(unittest.TestCase):
    """Enemy/NPC unit names of the EID tables (--unit-name-rows): hash-guarded, fail closed, completeness check."""

    GUARD = (0x1D2, 0x33A)  # 看守 in the native font; not a Latin glyph of GLYPHS

    def test_unit_names_write_members_8_and_9_and_leave_no_japanese(self):
        zorn = [GLYPHS[c] for c in "Zorn"]
        archive = synthetic_eid_archive({0: zorn, 5: self.GUARD, 6: self.GUARD})
        self.assertEqual([(m, r) for m, r, _ in build_sd.japanese_eid_names(archive, GLYPHS)],
                         [(8, 5), (8, 6), (9, 5), (9, 6)])
        rows = [unit_row(5, self.GUARD, "Guard"), unit_row(6, self.GUARD, "Guard")]
        built = build_sd.replace_unit_names(archive, rows, GLYPHS, {})
        self.assertEqual(build_sd.japanese_eid_names(built, GLYPHS), [])
        for member in (8, 9):
            start, end = build_sd.read_member(archive, member)
            for record in (5, 6):
                field = start + build_sd.EID_FIRST + build_sd.EID_STRIDE * record + 18
                count = struct.unpack_from(">H", built, field)[0]
                self.assertGreaterEqual(count, 2)
                self.assertTrue(all(t >= build_sd.FIRST_TILE_TOKEN
                                    for t in struct.unpack_from(f">{count}H", built, field + 2)))
            changed = [i for i in range(start, end) if built[i] != archive[i]]
            self.assertTrue(all(18 <= (i - start - 0x10) % 136 < 36 for i in changed))
        self.assertEqual(build_sd.read_member(built, 7), build_sd.read_member(archive, 7))
        self.assertEqual(built[:build_sd.read_member(archive, 8)[0]], archive[:build_sd.read_member(archive, 8)[0]])

    def test_unit_rows_fail_closed(self):
        archive = synthetic_eid_archive({5: self.GUARD, 6: self.GUARD})
        good = unit_row(5, self.GUARD, "Guard")
        cases = [(dict(good, also_members=[]), "also_members"), (dict(good, member=9), "member 8"),
                 (dict(good, field_offset=20), "field_offset"), (dict(good, offset=good["offset"] + 2), "name offset"),
                 (dict(good, record=511), "record 0..510"), (dict(good, source_sha256="0" * 64), "hash mismatch")]
        for row, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                build_sd.replace_unit_names(archive, [row], GLYPHS, {})
        with self.assertRaisesRegex(ValueError, "already has a name row"):
            build_sd.replace_unit_names(archive, [good, dict(good)], GLYPHS, {})
        with self.assertRaisesRegex(ValueError, "already has a name row"):
            build_sd.replace_unit_names(archive, [good], GLYPHS, {}, reserved={5})
        with self.assertRaisesRegex(ValueError, "needs 9 cells|needs 1[0-9] cells"):
            build_sd.replace_unit_names(archive, [dict(good, english_lines=["Wwwwwwwwwwwwwwwwwwww"])], GLYPHS, {})
        failures, tiles = [], {}
        built = build_sd.replace_unit_names(archive, [dict(good, source_sha256="0" * 64),
                                                      unit_row(6, self.GUARD, "Guard")], GLYPHS, tiles,
                                            failures=failures)
        self.assertEqual([f["member"] for f in failures], [8, 9])  # one failure per member copy
        self.assertEqual([(m, r) for m, r, _ in build_sd.japanese_eid_names(built, GLYPHS)], [(8, 5), (9, 5)])
        with self.assertRaisesRegex(ValueError, "511-record EID table"):
            build_sd.japanese_eid_names(make_archive([b"x"] * 10), GLYPHS)

    def test_unit_row_file_is_consistent_and_fits(self):
        system = GAME / "translation/system"
        rows = json.loads((system / "names-m8-units.json").read_text())
        named = {row["record"] for row in json.loads((system / "names-m8.json").read_text())}
        glyphs = json.loads((GAME / "translation/latin-glyphs.json").read_text())["glyphs"]
        self.assertEqual(len(rows), 369)
        records = [row["record"] for row in rows]
        self.assertEqual(len(set(records)), len(records))
        self.assertFalse(set(records) & named)
        english = {}
        for row in rows:
            self.assertEqual((row["member"], row["also_members"], row["field_offset"]), (8, [9], 18))
            self.assertEqual(row["offset"], 0x10 + 136 * row["record"] + 18)
            text = row["english_lines"][0]
            self.assertTrue(text.isascii() and text.strip() == text and text)
            self.assertLessEqual(len(build_sd.encode_content(text, 8, glyphs, "proportional", {}, text)), 8)
            if row["japanese"] and row["japanese"][0]:
                english.setdefault(row["japanese"][0], set()).add(text)
        if not english:
            self.skipTest("Japanese names are blank in the published rows")
        self.assertTrue(all(len(texts) == 1 for texts in english.values()))
        self.assertEqual(english["看守"], {"Guard"})
        self.assertEqual(english["警備兵"], {"Guard"})
        self.assertEqual(english["異端審問官"], {"Inquisitor"})

    def test_rerelease_eid_names_have_no_japanese_after_both_row_files(self):
        cue = ROOT / "build/black-matrix/rerelease/Black-Matrix (Japan) (Rerelease).cue"
        if not cue.exists():
            self.skipTest("rerelease image not present")
        from saturn_disc import Disc
        with Disc(cue) as disc:
            files = {name: (fad, size) for name, fad, size in disc.files()}
            archive = disc.file_bytes(*files["PARAMETA.DAT"])
        glyphs = json.loads((GAME / "translation/latin-glyphs.json").read_text())["glyphs"]
        system = GAME / "translation/system"
        names = build_sd.load_rows([system / "names-m8.json"])
        units = build_sd.load_rows([system / "names-m8-units.json"])
        self.assertEqual(len(build_sd.japanese_eid_names(archive, glyphs)), 2 * 493)
        tiles = {}
        built = build_sd.replace_eid_names(archive, names, glyphs, tiles, layout="proportional")
        built = build_sd.replace_unit_names(built, units, glyphs, tiles, layout="proportional",
                                            reserved={row["record"] for row in names})
        self.assertEqual(build_sd.japanese_eid_names(built, glyphs), [])


class BattleCardTests(unittest.TestCase):
    """Pure helpers of translation/graphics/battle_cards.py (GRAPHIC.DAT battle intro cards)."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(GAME / "translation" / "graphics"))
        import battle_cards
        cls.bc = battle_cards

    def test_group_of_covers_the_four_hidden_text_groups(self):
        bc = self.bc
        self.assertIsNone(bc.group_of(0))
        self.assertIsNone(bc.group_of(191))
        self.assertEqual([bc.group_of(i) for i in (192, 207, 208, 223, 224, 239, 240, 255)],
                         ["chapter", "chapter", "title", "title", "text", "text", "label", "label"])

    def test_erase_and_shade_maps_pick_nearest_colours_in_range(self):
        import numpy as np
        bc = self.bc
        rgb = np.zeros((256, 3), int)
        rgb[:192] = [[i, i, i] for i in range(192)]
        rgb[192:] = [[40 + i, 40 + i, 40 + i] for i in range(64)]
        erase = bc.erase_map(rgb)
        self.assertEqual(erase[192], 40)
        self.assertEqual(erase[255], 103)
        self.assertTrue(all(v < 192 for v in erase.values()))
        shade = bc.shade_map(rgb, "title")  # title colours are 56..71
        self.assertEqual(shade[0], 208)
        self.assertEqual(shade[60], 212)
        self.assertEqual(shade[191], 223)

    def test_components_and_brackets(self):
        import numpy as np
        bc = self.bc
        mask = np.zeros((40, 100), bool)
        mask[2:20, 2:5] = True      # left bracket bar
        mask[2:4, 2:10] = True      # and its top arm
        mask[10:20, 40:60] = True   # a glyph
        mask[20:38, 90:93] = True   # right bracket bar
        mask[36:38, 84:93] = True   # and its bottom arm
        comps = bc.components(mask)
        self.assertEqual([c[:4] for c in comps], [(2, 2, 9, 19), (40, 10, 59, 19), (84, 20, 92, 37)])
        left, right = bc.find_brackets(mask)
        self.assertEqual((left[0], right[2]), (2, 92))
        self.assertIsNone(bc.find_brackets(mask[:, :70]))

    def test_text_mask_is_binary_and_squeezes(self):
        bc = self.bc
        try:
            wide, base, _ = bc.text_mask("Times New Roman Bold.ttf", 24, "Battle 2")
        except ValueError as exc:
            self.skipTest(str(exc))
        narrow, _, _ = bc.text_mask("Times New Roman Bold.ttf", 24, "Battle 2", squeeze=0.8)
        self.assertEqual(wide.dtype, bool)
        self.assertLess(narrow.shape[1], wide.shape[1])
        self.assertTrue(0 < base <= wide.shape[0])

    def test_canvas_rejects_overflow_and_overlap(self):
        import numpy as np
        bc = self.bc
        canvas = bc.Canvas(np.zeros((240, 320), np.uint8))
        glyph = np.ones((4, 4), bool)
        canvas.put(glyph, 10, 10, "title", (0, 0, 50, 50))
        with self.assertRaises(ValueError):
            canvas.put(glyph, 12, 12, "text", (0, 0, 50, 50))
        with self.assertRaises(ValueError):
            canvas.put(glyph, 48, 10, "text", (0, 0, 50, 50))



def sound_title_archive():
    """A SYSTEM.DAT-like archive: member 5 is a 2048-glyph font whose title glyphs hold a recognizable pattern."""
    font = bytearray(2048 * build_sd.FONT_GLYPH_BYTES)
    for glyph in range(build_sd.SOUND_TITLE_FIRST, build_sd.SOUND_TITLE_END):
        font[glyph * 24:glyph * 24 + 24] = bytes([glyph & 0xFF, glyph >> 8]) * 12
    return make_archive([b"m%d" % index for index in range(5)] + [bytes(font), b"after"])


def sound_row(archive, track, english, **fields):
    first = build_sd.SOUND_TITLE_FIRST + 10 * track
    start, _ = build_sd.read_member(archive, 5)
    raw = archive[start + first * 24:start + (first + 10) * 24]
    return dict(dict(member=5, offset=first * 24, first_glyph=first, cells=10, source_sha256=record_sha(raw),
                     english=english), **fields)


class SoundTitleTests(unittest.TestCase):
    """SOUND MODE titles are 130 px bitmap strips of font glyphs 1792..2041 (SYSTEM.DAT member 5)."""

    def test_strip_renders_13px_cells_and_changes_only_that_title(self):
        archive = sound_title_archive()
        built = build_sd.replace_sound_titles(archive, [sound_row(archive, 3, "Class Closure")])
        start, _ = build_sd.read_member(archive, 5)
        a = start + (build_sd.SOUND_TITLE_FIRST + 30) * 24
        self.assertFalse(build_sd.changed_outside(archive, built, [(a, a + 240)]))
        self.assertNotEqual(built[a:a + 240], archive[a:a + 240])
        rows = struct.unpack(">120H", built[a:a + 240])
        self.assertTrue(all(row & 0x0007 == 0 for row in rows))  # columns 13..15 stay blank (13 px stride)
        expected = paired_tiles.ProportionalFont().render("Class Closure", 130)
        for cell in range(10):
            for y in range(12):
                for x in range(13):
                    ink = bool(rows[cell * 12 + y] & (0x8000 >> x))
                    self.assertEqual(ink, bool(expected.getpixel((cell * 13 + x, y))))
        extent = build_sd.sound_title_extent(start)
        self.assertEqual(extent[1] - extent[0], 250 * 24)
        self.assertFalse(build_sd.changed_outside(archive, built, [extent]))

    def test_rows_fail_closed(self):
        archive = sound_title_archive()
        good = sound_row(archive, 0, "Zombie Spray")
        cases = [dict(good, source_sha256="0" * 64), dict(good, english="W" * 40), dict(good, cells=12),
                 dict(good, first_glyph=good["first_glyph"] + 1), dict(good, offset=good["offset"] + 24),
                 dict(good, member=18), dict(good, english=" Padded")]
        for case in cases:
            failures = []
            self.assertEqual(build_sd.replace_sound_titles(archive, [case], failures=failures), archive)
            self.assertEqual(len(failures), 1, case)
            with self.assertRaises(ValueError):
                build_sd.replace_sound_titles(archive, [case])
        failures = []
        build_sd.replace_sound_titles(archive, [good, dict(good, english="Again")], failures=failures)
        self.assertIn("duplicate", failures[0]["error"])
        self.assertEqual(build_sd.replace_sound_titles(archive, [dict(good, english=None)]), archive)

    def test_title_rows_match_the_font_geometry(self):
        import json
        rows = json.loads((GAME / "translation/system/system-m5-sound-titles.json").read_text())
        firsts = [row["first_glyph"] for row in rows]
        self.assertEqual(len(firsts), len(set(firsts)))
        font = paired_tiles.ProportionalFont()
        for row in rows:
            self.assertEqual((row["member"], row["cells"], row["offset"]), (5, 10, row["first_glyph"] * 24))
            self.assertEqual((row["first_glyph"] - 1792) % 10, 0)
            self.assertEqual(row["track"], (row["first_glyph"] - 1792) // 10 + 1)
            self.assertLessEqual(font.width(row["english"]), 130, row["english"])
        # tracks whose strip is already English art keep their bitmap: 10 Navy Cosmetic, 12 54,200 yen,
        # 13 Debonair, 17 Chain Smoker, 19 Inner Life, 22 Gold-Dragon:op2, 23 Since 1983, 24 CarlyNight NEWS
        self.assertEqual(sorted(set(range(1, 26)) - {row["track"] for row in rows}), [10, 12, 13, 17, 19, 22, 23, 24])


class VoiceSubtitleTests(unittest.TestCase):
    """Voice-only cues (54; 55; next): rows, side scripts and the hook's fail-closed tables."""

    ROWS = GAME / "translation/system/voice-subtitles.json"

    @classmethod
    def setUpClass(cls):
        import json
        cls.glyphs = json.loads((GAME / "translation/latin-glyphs.json").read_text())["glyphs"]
        cls.rows = json.loads(cls.ROWS.read_text())

    def scenario(self, cues):
        """CMP archive whose member 1 holds the given (offset, voice, next) cues."""
        archive = bytearray(3 * 2048)
        archive[:4] = b"CMP "
        struct.pack_into(">HH", archive, 8, 2, 1)
        struct.pack_into(">HHHH", archive, 16, 1, 1, 2, 1)
        for offset, voice, nxt in cues:
            at = 4096 + offset
            archive[at:at + 11] = bytes([0x36]) + struct.pack(">II", voice, 1) + bytes([0x37, nxt])
        return bytes(archive)

    def executable(self):
        load = 0x06008400
        data = bytearray(0x80000)
        for address, word in build_sd.VOICE_CHECKS:
            struct.pack_into(">I", data, address - load, word)
        return data, load

    def test_rows_cover_the_34_cues_and_all_but_the_non_speech_clip_encode(self):
        self.assertEqual(len(self.rows), 34)
        self.assertEqual(sum(row["member"] == 118 for row in self.rows), 30)
        skipped = [row for row in self.rows if row.get("english") is None]
        self.assertEqual([(row["member"], row["offset"]) for row in skipped], [(324, 532)])
        keys = {(row["voice_index"], row["next_opcode"]) for row in self.rows}
        self.assertEqual(len(keys), 34)
        tiles = {}
        for row in self.rows:
            if row.get("english") is None:
                continue
            record = build_sd.encode_voice_record(row, self.glyphs, tiles, "test", layout="proportional", reflow=True)
            count = struct.unpack_from(">H", record)[0]
            tokens = struct.unpack_from(f">{count}H", record, 2)
            self.assertFalse([t for t in tokens if 0x10 <= t <= 0x1F], row["english"])  # no native column-17 glyph
            lines = [[]]
            for token in tokens:
                lines.append([]) if token == 0xF000 else lines[-1].append(token)
            self.assertLessEqual(len(lines), build_sd.WINDOW_ROWS)
            if row["speaker"] == "{f101}":
                self.assertEqual(lines[0], [0xF101, self.glyphs[" "], self.glyphs[" "]])

    def test_side_script_layout(self):
        record = struct.pack(">HHH", 2, 0x0801, 0x0802)
        script, length = build_sd.voice_script(record)
        self.assertEqual(length, 4 + len(record) + 3)
        self.assertEqual(len(script) % 4, 0)
        self.assertEqual(script[:4], bytes([55, 21, 1, 0]))
        self.assertEqual(script[4:4 + len(record)], record)
        self.assertEqual(script[length - 3:length], bytes([56, 24, 53]))

    def test_builder_checks_the_cue_bytes_and_the_executable(self):
        row = dict(voice_index=72, member=1, offset=16, next_opcode=56, speaker="{f101}", english="I...")
        executable, load = self.executable()
        cues, scripts = build_sd.build_voice_subtitles(self.scenario([(16, 72, 56)]), executable, load, [row],
                                                       self.glyphs, {}, layout="proportional")
        self.assertEqual((cues[0]["voice"], cues[0]["next_opcode"], cues[0]["offset"]), (72, 56, 0))
        self.assertEqual(scripts[:2], bytes([55, 21]))
        for bad in (dict(row, voice_index=73), dict(row, next_opcode=45), dict(row, offset=40)):
            with self.assertRaises(ValueError):
                build_sd.build_voice_subtitles(self.scenario([(16, 72, 56)]), executable, load, [bad], self.glyphs, {},
                                               layout="proportional")
        executable[0x0607b268 - load] ^= 1  # opcode 55 slot no longer the native handler
        with self.assertRaises(ValueError):
            build_sd.build_voice_subtitles(self.scenario([(16, 72, 56)]), executable, load, [row], self.glyphs, {},
                                           layout="proportional")

    def test_generated_source_lists_cues_scripts_and_checks(self):
        with tempfile.TemporaryDirectory() as temp:
            path = pathlib.Path(temp) / "voice-subtitles.c"
            build_sd.write_voice_source(path, [dict(voice=72, next_opcode=56, offset=0, length=11, member=118,
                                                    cue_offset=389)], bytes(range(12)))
            text = path.read_text()
        self.assertIn("{72u, 56u, 0u, 0u, 11u}", text)
        self.assertIn("bm_voice_cue_count = 1u", text)
        self.assertIn("bm_voice_script_bytes = 12u", text)
        self.assertIn("{0x0607b268u, 0x06063b60u}", text)
        self.assertIn("{0x0607b260u, 0x00000000u}", text)
        self.assertIn(f"bm_voice_check_count = {len(build_sd.VOICE_CHECKS)}u", text)

    def test_checks_match_the_v1001_executable_when_present(self):
        exe = ROOT / "build/black-matrix/rerelease-executable.bin"
        if not exe.exists():
            self.skipTest("V1.001 1ST.BIN not extracted")
        build_sd.check_voice_executable(exe.read_bytes(), 0x06008400)

    def test_hook_source_uses_the_checked_addresses(self):
        source = (GAME / "translation/sd_voice_entry.c").read_text()
        for needle in ("0x0607e270u", "0x06097ea4u", "0x0607e264u", "0x06063b60u", "0x2607b260u", "0x2607b268u",
                       '#include "sd_paired_entry.c"', "bm_paired_main();"):
            self.assertIn(needle, source)
        checked = {address for address, _ in build_sd.VOICE_CHECKS}
        self.assertTrue({0x0607b260, 0x0607b268, 0x06062edc, 0x06063bf8, 0x060568e8} <= checked)


if __name__ == "__main__":
    unittest.main()
