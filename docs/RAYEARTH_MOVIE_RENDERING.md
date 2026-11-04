# Rayearth multi-movie rendering investigation — 2026-11-03

## Report and source

The user reports GAME_00 subtitles work on Saturn, while GAME_01 and GAME_02
become black during subtitle rendering, with neither movie nor captions visible.
The user identified this exact installed candidate:
`build/rayearth-export-nov03/Rayearth-pass27-with-movies/Magic Knight Rayearth (Japan) (4M).eng`.
SHA-256: `21a2de6553eb21d6c348897d5dbca66eebc24f1c6ee443eff2e08be392207417`.
It has 94 captions and 63 FMAP runs covering 10,845 replacement sectors.
The source disc is Japanese 4M `GS-9018 V1.007`.

## Evidence and limits

The old renderer has a process-wide `initialized` flag. It clears its bitmap
once and never invalidates that flag when movies end. Gameplay or the title
screen can reuse that memory before the next movie. It also inherits NBG0
scroll, scale, palette offset, windows, and color-offset settings, while
forcing display enables and priorities without restoring the game state.

These are reproducible renderer defects, but are not yet a confirmed complete
explanation of the physical Saturn report. Direct New Game in the headless
emulator displays GAME_01 captions with the old installed candidate. Keep this
contradicting evidence; do not claim the hardware failure reproduced there.

The debug driver under `build/rayearth-render-debug/` captures full VDP2 state
with `VDP2::MakeDump` beside screenshots. It is built locally against the
existing sibling Mednafen objects; no sibling source files were edited.

## Fix implementation

The renderer reserves and clears its bitmap for each subtitled movie and
restores the borrowed VRAM on movie destruction. Caption gaps restore the
palette and modified display registers. The caption setup explicitly establishes
NBG0 scroll, zoom, palette, window, special priority, color calculation, and
color-offset state, while preserving unrelated layer fields. Both split and
unsplit VRAM-B cycle tables are configured and restored.

VDP2 display registers are write-only. Restoration uses this exact game's
RAM register shadows, not hardware reads. Disassembly of the original first
read (SHA-256 `f470ea859de03d396e607f6233d373f2574a2c8718d14c96c5d1e6ad9fbe5442`)
shows copy routines at `060a4a18` and `060a4b70`, using `060a4af0`:

- `060ba8d0` maps VDP2 offsets `000..0df`.
- `060bb7cc` maps offsets `0e0..0fd`.
- `060bb7ea` maps offsets `100..11f` (offset `0fe` is reserved).
- Pointer constants at `060bd784..060bd798` confirm the extension destinations.

`movie.c` supplies the register source to the shared renderer. A movie absent
from the pack index does not prepare, draw, or restore an overlay. Movie
selection continues to use the pack's name index, without per-movie patches.

## Artifacts and validation

Builds use `CROSS_COMPILE=/path/to/kangaroo/toolchain/sh-elf/bin/sh-elf-`.
The standalone rebuild is `build/rayearth-render-fix/rayearth-movie.eng`.
The final combined candidate must retain the installed source's 94 subtitle
rows (including user edits) and every non-runtime section byte-for-byte,
including its 63-run FMAP. Do not replace it with the 173-row CSV rebuild.

Host regression, pack checks, emulator comparisons, hashes, and final artifact
paths are recorded in the generated build audit after validation.
Hardware confirmation remains pending. The editor has not been synchronized.

## Latest spacing-fixed base and replacement

The user subsequently supplied the newer base
`build/rayearth-spacing-nov03/Magic Knight Rayearth (Japan) (4M).eng`,
SHA-256 `ab483346221cc96a4c83499ab603a41be786f711367e3eca61c61c18e597ea4f`.
It includes the RVWF proportional dialogue renderer, executable code appended
to BLOB, and 10,846 replacement sectors. Merely copying RVWF and FMAP while
replacing BLOB would discard the spacing code and leave a stale jump address.
The runtime-only intermediate `spacing-runtime-only.invalid` is NOT usable.

Use `games/rayearth/tools/upgrade_spacing_runtime.py` to rebuild the movie code
and recompile the spacing renderer at its new address. It verifies every
replacement sector is unchanged except the four-byte text-hook destination,
and preserves all 94 edited subtitle rows and the 20-movie assignment.
The text and font data (including spacing advances) are byte-identical.

The replacement is `build/rayearth-render-fix/spacing-and-movies-fixed.eng`.
SHA-256 `81a5657a12bac80d7c0b54c3930c2bbd07d79f0c7c067233a89077b4e70eb42f`.
Its adjacent `.audit.json` records source/output hashes and the hook relocation.
`tools/trans check` passes against the matching cached CUE.

A targeted GAME_02 emulator test temporarily substitutes its filename for the
first New Game movie using `--load` in emulator RAM only (no ROM or pack edits).
This exercises the actual movie player and both GAME_02 caption windows, but
is not the unmodified storyline route. The unmodified New Game route in the
current run plays GAME_01 and reaches the initial gameplay room.

## Completed validation

- The old renderer retains 131,072 stale nontransparent bitmap bytes after a
  simulated game reuse and the next prepare call (controlled host repro).
- `python3 tests/test_overlay.py` passes reused-VRAM, three palette modes,
  inherited scroll/zoom/fade, display/palette restoration, and absent-cue cases.
- The final spacing-aware candidate passes the editor parser and exact row /
  movie-index comparisons against the supplied latest source.
- Emulator screenshots of the FINAL candidate show GAME_00, GAME_01, and both
  GAME_02 caption windows; GAME_02 uses the controlled substitution noted above.
- `latest-dialogue/shot_124.0.png` shows the proportional dialogue still working
  after the movies: “We're on a school trip. I shouldn't sneak outside on my own.”
- The same file, named to match the disc, is ready at
  `build/rayearth-render-fix/ready-for-saturn/Magic Knight Rayearth (Japan) (4M).eng`.
- No physical console test or editor synchronization was performed.

Full-workspace `git diff --check` reports pre-existing CRLF whitespace in
`games/rayearth/script.csv`; that source was not changed in this investigation.
Checks on the runtime/test changes pass.
