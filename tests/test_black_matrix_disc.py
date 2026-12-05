"""Host tests for the Black/Matrix physical-disc builder: byte runs, the overlay tables and their model, and the
movie caption tables (movie_captions.py)."""

import pathlib
import struct
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
GAME = ROOT / "games/black-matrix"
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(GAME / "translation"))

import numpy as np  # noqa: E402

import build_disc  # noqa: E402
import movie_captions  # noqa: E402

SECTOR = build_disc.SECTOR


def archive(sectors):
    """A synthetic file of numbered sectors (every sector differs from every other)."""
    return b"".join(struct.pack(">I", n) * (SECTOR // 4) for n in range(sectors))


class ByteRuns(unittest.TestCase):
    def test_joins_close_runs_and_splits_distant_ones(self):
        old = bytes(64)
        new = bytearray(old)
        new[3] = new[5] = 1          # one unchanged byte between: joined
        new[20] = 2                  # 14 unchanged bytes before: its own run
        self.assertEqual(build_disc.byte_runs(old, bytes(new)), [(3, b"\x01\x00\x01"), (20, b"\x02")])

    def test_identical_data_has_no_runs(self):
        self.assertEqual(build_disc.byte_runs(b"abc", b"abc"), [])


class Overlay(unittest.TestCase):
    def setUp(self):
        self.old = archive(12)
        new = bytearray(self.old)
        new[2 * SECTOR + 7] ^= 0xFF                      # sector 2
        new[5 * SECTOR:5 * SECTOR + 3] = b"abc"          # sector 5, odd-length run
        new[6 * SECTOR - 1] ^= 0x55                      # last byte of sector 5
        new[9 * SECTOR + 100:9 * SECTOR + 300] = bytes(200)
        self.new = bytes(new)
        self.index = build_disc.ARCHIVES.index("SCENARIO.DAT")
        self.blob, self.rows = build_disc.build_overlay(
            {self.index: [2, 5, 9]}, {"SCENARIO.DAT": self.old}, {"SCENARIO.DAT": self.new})

    def member(self, data, first, count):
        return bytearray(data[first * SECTOR:(first + count) * SECTOR])

    def test_member_reads_become_the_localized_bytes(self):
        self.assertEqual(self.rows, 3)
        for first, count, written in ((0, 12, 3), (2, 1, 1), (3, 2, 0), (4, 6, 2), (9, 3, 1)):
            buffer = self.member(self.old, first, count)
            self.assertEqual(build_disc.apply_overlay(self.blob, self.index, first, count, buffer), (written, 0))
            self.assertEqual(bytes(buffer), self.new[first * SECTOR:(first + count) * SECTOR])

    def test_other_archives_are_untouched(self):
        buffer = self.member(self.old, 0, 12)
        self.assertEqual(build_disc.apply_overlay(self.blob, self.index + 1, 0, 12, buffer), (0, 0))
        self.assertEqual(bytes(buffer), self.old)

    def test_a_sector_that_is_not_the_original_is_left_alone(self):
        buffer = self.member(self.old, 0, 12)
        buffer[5 * SECTOR + 1000] ^= 1                   # not the disc's bytes: skip sector 5 only
        expected = bytearray(self.new)
        expected[5 * SECTOR:6 * SECTOR] = buffer[5 * SECTOR:6 * SECTOR]
        self.assertEqual(build_disc.apply_overlay(self.blob, self.index, 0, 12, buffer), (2, 1))
        self.assertEqual(bytes(buffer), bytes(expected))

    def test_a_second_pass_writes_nothing(self):
        buffer = self.member(self.old, 0, 12)
        build_disc.apply_overlay(self.blob, self.index, 0, 12, buffer)
        self.assertEqual(build_disc.apply_overlay(self.blob, self.index, 0, 12, buffer), (0, 3))
        self.assertEqual(bytes(buffer), self.new)

    def test_checksum_depends_on_word_order(self):
        a = struct.pack(">II", 1, 2) + bytes(SECTOR - 8)
        b = struct.pack(">II", 2, 1) + bytes(SECTOR - 8)
        self.assertNotEqual(build_disc.sector_sum(a), build_disc.sector_sum(b))


class ExecutableRanges(unittest.TestCase):
    def test_ranges_carry_original_and_new_bytes(self):
        old = bytes(range(64))
        new = bytearray(old)
        new[10:13] = b"xyz"
        blob, ranges = build_disc.build_exec(old, bytes(new), 0x06008400, [])
        self.assertEqual(ranges, [(10, b"xyz")])
        self.assertEqual(struct.unpack_from(">IIII", blob), (build_disc.EXEC_MAGIC, 1, 0x0600840A, 3))
        self.assertEqual(blob[16:24], bytes([10, 11, 12, 0]) + b"xyz\0")

    def test_a_range_on_a_hook_word_is_refused(self):
        old = bytes(64)
        new = bytearray(old)
        new[10] = 1
        with self.assertRaises(ValueError):
            build_disc.build_exec(old, bytes(new), 0x06008400, [(0x06008408, 4)])


class MovieCaptions(unittest.TestCase):
    def test_caption_spans_round_trip(self):
        index_map = np.full((160, movie_captions.WIDTH), 0xFF, np.uint8)
        index_map[150, 10:13] = (33, 0, 31)       # odd-length span
        index_map[150, 20:22] = (34, 35)
        index_map[159, 286:288] = (31, 1)         # last pixels of the frame
        data, pixels = movie_captions.encode(index_map)
        self.assertEqual((pixels, struct.unpack_from(">HH", data)), (7, (7, 3)))
        self.assertTrue((movie_captions.decode(b"\0" * 8 + data, 8, 160) == index_map).all())

    def test_paint_keeps_bit_15_and_darkens_by_quarters(self):
        frame = np.full((1, movie_captions.WIDTH), 0x8000 | (31 << 10) | (16 << 5) | 8, np.uint16)
        index_map = np.full((1, movie_captions.WIDTH), 0xFF, np.uint8)
        index_map[0, :5] = (31, 0, 33, 34, 35)
        out = movie_captions.paint(frame, index_map)
        self.assertEqual([int(v) for v in out[0, :6]],
                         [0xFFFF, 0x8000, 0x8000 | (24 << 10) | (12 << 5) | 6, 0x8000 | (15 << 10) | (8 << 5) | 4,
                          0x8000 | (7 << 10) | (4 << 5) | 2, int(frame[0, 5])])

    def test_rows_active_together_become_one_caption(self):
        rows = [(10, 40, ("subtitle",), ("bottom",), "subtitle"), (20, 30, ("card",), ("bottom",), "card"),
                (25, 50, ("credit",), ("at", 44, "l"), "credit")]
        merged = movie_captions.merge(rows, 160)
        self.assertEqual([(first, end) for first, end, _, _ in merged],
                         [(10, 20), (20, 25), (25, 30), (30, 40), (40, 50)])
        self.assertEqual(merged[1][2], [(["card", "subtitle"], ("bottom",))])     # the card above the subtitle
        self.assertEqual(merged[2][2], [(["credit"], ("at", 44, "l")), (["card", "subtitle"], ("bottom",))])
        self.assertEqual(merged[4][2], [(["credit"], ("at", 44, "l"))])

    def test_lookup_uses_the_movie_slot_and_an_exclusive_end(self):
        blob = struct.pack(">4I", movie_captions.MAGIC, 1, 1, 0) + struct.pack(">HHHHI", 20, 160, 2, 0, 28)
        blob += struct.pack(">HHI", 5, 9, 100) + struct.pack(">HHI", 9, 12, 200)
        self.assertEqual([movie_captions.lookup(blob, 20, frame) for frame in (4, 5, 8, 9, 11, 12)],
                         [0, 100, 100, 200, 200, 0])
        self.assertEqual(movie_captions.lookup(blob, 2, 5), 0)

    def test_frame_numbers_round_up_to_the_first_frame_inside_the_cue(self):
        spf = 66667 / 1e6
        self.assertEqual([movie_captions.frame_of(t, spf) for t in (0, 1.6, 5.6, 12.3)], [0, 24, 84, 185])

    def test_movie_slots_come_from_the_name_table(self):
        load = 0x06008400
        image = bytearray(movie_captions.MOVIE_NAMES + 16 * 4 - load)
        for slot, name in ((1, b"OPDEMO.AVI"), (2, b"OPENING.AVI")):
            at = movie_captions.MOVIE_NAMES + 16 * slot - load
            image[at:at + len(name)] = name
        self.assertEqual(movie_captions.movie_indices(bytes(image), load), {"OPDEMO": 1, "OPENING": 2})

    def test_the_reviewed_rows_render_inside_the_frame(self):
        font = movie_captions._font()
        lines = movie_captions.wrap("their black-winged priests told the following tale.", font)
        index_map = movie_captions.quantize(*movie_captions.render([(lines, ("bottom",))], 160))
        rows = np.nonzero((index_map != 0xFF).any(1))[0]
        self.assertTrue(140 <= rows[0] and rows[-1] <= 159)
        self.assertTrue((index_map[index_map < 32] == 31).any())                  # full white inside the letters
        with self.assertRaises(ValueError):
            movie_captions.wrap("word " * 40, font)


if __name__ == "__main__":
    unittest.main()
