#!/usr/bin/env python3
"""Read-only structural inventory of the Black Matrix Japan Saturn disc."""
import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tools.saturn_disc import Disc

EXPECTED_EXECUTABLE_SHA256 = "038136d962e55b85751e64e8e61e348eaafc0b0443a15d6a6f29e74e877f1c37"


def inspect(path):
    with Disc(path) as disc:
        files = []
        for name, fad, size in disc.files():
            if not name.upper().endswith((".DAT", ".BIN", ".TXT")):
                continue
            head = disc.file_bytes(fad, min(size, 4096))
            full_hash = hashlib.sha256()
            for chunk in disc.chunks(fad, size):
                full_hash.update(chunk)
            counts = Counter(head)
            entropy = -sum((n / len(head)) * math.log2(n / len(head)) for n in counts.values()) if head else 0
            row = {
                "name": name, "fad": fad, "size": size,
                "sha256": full_hash.hexdigest(),
                "head_entropy_bits_byte_4096": round(entropy, 3),
            }
            if name.upper().endswith(".DAT") and not name.upper().startswith("PCM"):
                # Observed table hypothesis: big-endian count at +8, then
                # (start sector, sector count) pairs at +16. Keep full table
                # diagnostics so a later decoder can test this against loaders.
                header = disc.file_bytes(fad, min(size, 4096))
                count = int.from_bytes(header[8:10], "big") if len(header) >= 10 else 0
                table_fits = 16 + count * 4 <= len(header)
                extents = []
                if table_fits:
                    for i in range(count):
                        off = 16 + 4 * i
                        start = int.from_bytes(header[off:off + 2], "big")
                        sectors = int.from_bytes(header[off + 2:off + 4], "big")
                        extents.append((start, sectors))
                end_sector = max((start + sectors for start, sectors in extents), default=0)
                row["candidate_archive_directory"] = {
                    "count_be16_at_8": count,
                    "table_fits_first_4096_bytes": table_fits,
                    "pair_format": "be16 start sector, be16 sector count at +16+4*i",
                    "entries_parsed": len(extents),
                    "member_allocation_bytes_sum": sum(sectors * 2048 for start, sectors in extents),
                    "largest_member_allocation_bytes": max((sectors * 2048 for start, sectors in extents), default=0),
                    "first_5_pairs": [list(pair) for pair in extents[:5]],
                    "max_extent_end_sector_exclusive": end_sector,
                    "file_sector_capacity_floor": size // 2048,
                    "all_extents_within_file_floor": table_fits and end_sector <= size // 2048,
                    "overlapping_extents": any(a[0] < b[0] + b[1] and b[0] < a[0] + a[1]
                                                for i, a in enumerate(extents) for b in extents[i + 1:]),
                }
                if name == "SYSTEM.DAT":
                    # Executable analysis identifies member 5 (zero-based) as
                    # the font bank, 24 source bytes per glyph. The renderer
                    # expands each one to 96 bytes in its work buffer.
                    font_index = 5
                    entry = 16 + 4 * font_index
                    start = int.from_bytes(header[entry:entry + 2], "big")
                    sectors = int.from_bytes(header[entry + 2:entry + 4], "big")
                    bank = disc.file_bytes(fad + start, sectors * 2048)
                    font_hash = hashlib.sha256(bank).hexdigest()
                    baseline = Path(__file__).resolve().parents[3] / "build/black-matrix/baseline-stock/lowram.bin"
                    baseline_match = None
                    if baseline.is_file():
                        baseline_bytes = baseline.read_bytes()
                        baseline_font = baseline_bytes[0x14000:0x20000]
                        baseline_match = {
                            "baseline_artifact": "build/black-matrix/baseline-stock/lowram.bin",
                            "baseline_size": len(baseline_bytes),
                            "slice_offset_hex": "0x14000",
                            "slice_size": len(baseline_font),
                            "slice_sha256": hashlib.sha256(baseline_font).hexdigest(),
                            "byte_identical": baseline_font == bank,
                        }
                    row["font_bank_static"] = {
                        "directory_member_index_zero_based": font_index,
                        "start_sector_relative_to_file": start,
                        "sector_count": sectors,
                        "byte_count": len(bank),
                        "sha256": font_hash,
                        "source_bytes_per_glyph_from_executable": 24,
                        "source_glyph_count": len(bank) // 24,
                        "source_remainder_bytes": len(bank) % 24,
                        "renderer_output_bytes_per_glyph_from_executable": 96,
                        "baseline_lowram_comparison": baseline_match,
                    }
            files.append(row)
        product, pvd_crc = disc.identity()
        executable = next((row for row in files if row["name"] == "1ST.BIN"), None)
        if executable is None or executable["sha256"] != EXPECTED_EXECUTABLE_SHA256:
            raise ValueError("Disc executable hash does not match the analyzed Black Matrix revision")
        return {
            "cue": str(Path(path)),
            "product_revision": product.decode("ascii", "replace"),
            "ip_sector_crc32": f"0x{pvd_crc:08x}",
            "guarded_executable": {"name": "1ST.BIN", "sha256": EXPECTED_EXECUTABLE_SHA256},
            "sector_count_track1": disc.sector_count,
            "files": files,
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cue", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()
    result = inspect(args.cue)
    data = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(data, encoding="utf-8")
    else:
        print(data, end="")


if __name__ == "__main__":
    main()
