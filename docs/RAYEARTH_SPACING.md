# Rayearth proportional message spacing

The November 3 build applies proportional spacing to the completed Japanese
4M translation pack for `GS-9018 V1.007`.

The old builder groups letters into reusable 16-pixel bitmaps. The game moves
its cursor 16 pixels after every bitmap, leaving padding inside words. The
new font format records the advance of each group. A shared game-side renderer
uses that advance for cursor movement and wrapping while retaining the original
16-pixel texture dimensions, glyph palette, animation bounds, and wait behavior.

The hook replaces the first 12 bytes at `0x0603be34`. The builder checks those
bytes against the matching executable before installing the jump. The original
routine uses the font at window offset 116, horizontal cursor at offset 20,
advance at offset 32, and glyph allocation state at `0x0609ef7c`. The replacement
calls the original scrolling and wait helpers at `0x0603bde0`, `0x0603bdb2`, and
`0x0603bc5e`, plus texture upload at `0x060a79fa`.

## Width format

Each message keeps its original total size and bytes after the original font
end. Immediately before the glyph data is a width byte per glyph, then an
eight-byte footer containing `RVW1` and the big-endian glyph count. Widths 1
through 16 override the cursor advance. Zero preserves the existing behavior
for untranslated glyphs. Fonts without the marker use the original behavior.
The renderer checks the footer count against the font extent and rejects
out-of-range indices and widths.

Font deduplication includes both bitmap and advance. This matters when the
same visible letters have different trailing spaces. Tile counts, font bytes,
and width metadata all count against the original file budget. Fully continuous
legacy lines can be retained when their tiny allocation cannot hold a footer.

The pack's `RVWF` section contains `GS-9018 V1.007 RVW1`. Combined text export
recognizes it and rebuilds widths when editing a pack containing the renderer.
The corrected pack must be the editor's pack source for subsequent exports.

## Build

Run from the repository root with the SH-2 tools on PATH or `CROSS_COMPILE`
pointing to the installed toolchain prefix.

```sh
python3 games/rayearth/tools/build_spacing.py \
  --image 'build/media-cache/archives/7cd73fcb18b3989695b1b6eb/Magic Knight Rayearth (Japan) (4M).cue' \
  --base 'build/rayearth-export-nov03/Rayearth-pass27-with-movies/Magic Knight Rayearth (Japan) (4M).eng' \
  --project build/rayearth-dialogue/pass27/final/Rayearth-dialogue.roo.json \
  --out build/rayearth-spacing-rebuild
```

The builder checks every selected file against the completed pack before
rebuilding it, preserves other FMAP sectors and pack sections, appends the
renderer, verifies the candidate against the disc, and emits an audit. Choose
a fresh output directory for each build.

## November 3 validation

The output is under `build/rayearth-spacing-nov03/`. All 295 authored message
files matched the saved pass 27 project and completed pack byte for byte.
294 files received width metadata. `STAGE66/EV076.MSG` retained its three
already-continuous lines because its original allocation has only three spare
bytes. Original file tails and final-sector bytes outside each file were
verified. The completed pack's 94 movie subtitle rows and 20 movie mappings
were retained.

The candidate passed the matching-disc check. Synthetic tests cover bitmap
continuity, trailing-space widths, the tiny-file fallback, and subsequent
combined export. All 41 Python tests passed. Pack import into the editor
also passed. The audit retains 12 estimated width warnings for existing
WINMSG help rows. A compatibility run using the new renderer with legacy fonts
produced identical per-second frame hashes to the original through boot,
movies, gameplay, and the opening tourist dialogue.

The final full pack ran for 112 emulated seconds in the SAROO-backed Mednafen
harness. It reached the tourist dialogue and character menu. The three quoted
lines displayed with continuous spacing and fit their textbox. Screenshots
and run logs are in the SAROO checkout's
`emu/mednafen/runs/rayearth-vwf-final/`. This checks the shared rendering path
in opening gameplay. Later scenes and physical Saturn behavior remain
unverified. The live editor was not changed during this work.

## Enlarged dialogue correction — November 4, 2026

The user supplied `IMG_1056.HEIC`, showing enlarged, overlapping English in
Rayearth's dialogue box. The RVW1 renderer stretched each 16×16 source texture
to the game's requested dimensions, but used the unscaled English advance for
wrapping and cursor movement. A host harness executing the actual C renderer
reproduced this: an eight-pixel advance still moved eight pixels at 2× size,
where it should move 16. This is a pack-side game-code defect.

`games/rayearth/movie-runtime/text.c` now scales nonzero RVW1 advances by the
destination width divided by 16, rounds to the nearest pixel, and retains at
least one pixel of advance. Height-only scaling leaves horizontal spacing
alone. Texture uploads, destination bounds, zero-width metadata, and fonts
without RVW1 retain their existing behavior. No firmware or format change is
required.

Candidate:
`build/rayearth-text-scale-fix/Magic Knight Rayearth (Japan) (4M).eng`.
SHA-256: `5e1023f5ad64f5991c750af585def7517c0a903e2ad4ddab776c429d9eba8ca1`.
Source: `build/rayearth-render-fix/spacing-and-movies-fixed.eng`, SHA-256
`81a5657a12bac80d7c0b54c3930c2bbd07d79f0c7c067233a89077b4e70eb42f`.
The source pack and original renderer are backed up under
`build/rayearth-text-scale-fix/source-before/`.

Rebuild with the configured SH-2 toolchain and a fresh output path:

```sh
python3 games/rayearth/tools/upgrade_spacing_runtime.py \
  --source build/rayearth-render-fix/spacing-and-movies-fixed.eng \
  --runtime build/rayearth-render-fix/rayearth-movie.eng \
  --image 'build/media-cache/archives/7cd73fcb18b3989695b1b6eb/Magic Knight Rayearth (Japan) (4M).cue' \
  --output 'build/rayearth-text-scale-fix/Magic Knight Rayearth (Japan) (4M).eng'
```

The matching-disc check passed for GS-9018 V1.007. Assembly retained all 94 movie
subtitle rows, 20 movie mappings, and 10,846 replacement sectors. The adjacent
`.audit.json` records hashes and renderer details. The hook address stayed the
same; the replacement code grew by 28 bytes.

Focused checks are `python3 tests/test_rayearth_text_renderer.py` (actual C
renderer against host hardware stubs) and `python3 tests/test_rayearth_spacing.py`
(width encoding, bitmap continuity, and export compatibility). The photographed
scene has not been reproduced in the emulator, and this candidate has not been
installed or tested on a physical Saturn. The live editor and saved projects
were not changed. Next: test this exact pack at the photographed dialogue,
including normal dialogue and the enlarged effect.
