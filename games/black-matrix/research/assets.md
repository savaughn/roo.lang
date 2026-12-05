# Black Matrix asset structure (static probe)

## Source identity and scope

- Source: `build/black-matrix/media/Black-Matrix (Japan).cue`, first data track.
- Saturn IP product/revision: `T-20113G  V1.000`.
- CRC32 of the 16 IP sectors: `9f1e292d`; track 1 contains 148,725 sectors.
- The probe enforces the analyzed `1ST.BIN` SHA-256 (`038136d962e55b85751e64e8e61e348eaafc0b0443a15d6a6f29e74e877f1c37`) before it emits findings, so its executable observations cannot silently be applied to another revision.
- Data file extents, full-file SHA-256 hashes, allocation sizes and deterministic header-table diagnostics are in [asset-findings.json](asset-findings.json). Re-run with `python3 games/black-matrix/research/asset_probe.py 'build/black-matrix/media/Black-Matrix (Japan).cue' -o games/black-matrix/research/asset-findings.json`.

## Findings from the disc bytes

The ISO contains the small `BM_ABS.TXT`, `BM_BIB.TXT`, and `BM_CPY.TXT` metadata files and large game resources including `SCENARIO.DAT` (1,222,656 bytes), `SYSTEM.DAT` (1,044,480), `PARAMETA.DAT` (362,496), `CHAR.DAT` (5,443,584), `FACE.DAT` (2,220,032), `GRAPHIC.DAT` (14,319,616), `MAP.DAT` (36,184,064), and `EVENT.DAT` (23,822,336). These names and sizes are observed ISO metadata, not semantic proof of each file's contents.

The listed non-PCM `.DAT` files begin with `CMP ` followed by a stable header shape. A big-endian 16-bit record count at byte offset 8 and `count` pairs of big-endian 16-bit `(start sector, sector count)` at offset 16 match the executable's loader. Counts range from 18 (`MINIGAME.DAT`) to 732 (`MAP.DAT`). For all ten files, the table fits the first 4096 bytes, all ranges end exactly at the file's sector capacity (floor), and the ranges do not overlap. These are sector-directory records; they do not establish the compression method inside each member. `PCM1.DAT` and `PCM2.DAT` instead begin `PCMP` and need separate treatment.

The three small `.TXT` resources decode as strict Shift-JIS. The static probe records their hashes and metadata only; it does not reproduce their text. The executable establishes the native font glyph geometry; the character-to-glyph mapping still needs a direct trace.

## Runtime evidence and limits

A separate static executable analysis (reported by the executable research task) found a loader at `0x0603e330` that reads fixed header sectors into low RAM: `SYSTEM` (one sector), `SCENARIO` (one), `PARAMETA` (one), `SOUND` (one), `MAP` (two), `FACE` (one), `GRAPHIC` (one), `CHAR` (two), `EVENT` (one), and `MINIGAME` (one). Its lookup routine at `0x0603e75e` reads the count at header `+8` and each big-endian sector pair at `+16+4*i`. This independently corroborates the directory and explains why `CHAR` and `MAP` headers span two sectors. The executable's font load is reported at `0x060088ba`: `SYSTEM.DAT` directory member index 5 (zero-based), relative sector 92, 24 sectors. The bank is 49,152 source bytes. The renderer at `0x0603eaee` reads 24 source bytes per glyph as twelve 16-bit rows and expands 1bpp pixels to 4bpp, or 96 bytes per rendered glyph. Therefore the source bank contains exactly 2,048 complete glyphs. Its SHA-256 matches byte-for-byte the slice `[0x14000:0x20000]` of both available 256 KiB low-RAM dumps (`baseline-stock/lowram.bin` and `newgame-stock/lowram.bin`). The probe records this baseline check when that local artifact exists; no game bytes or font-bank bytes are copied into these deliverables.

## Next experiment

Next, trace the scenario-selected message member through the VM initializer and validate the reported big-endian token count and 16-bit glyph/control tokens (`F000` newline, `F1xx` dynamic values, `F2xx` style) against bounded records. Then map representative IDs in the 2,048-glyph `SYSTEM` font bank before proposing text replacement. Do not infer a safe rewrite path from the font's size alone. No disc bytes are copied into these deliverables.
