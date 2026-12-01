# Rayearth subtitle adapter implementation handoff

## Scope and status

The first implementation extracts bounded subtitle parsing, movie lookup, row selection, and one-player lifecycle handling into `runtime/subtitle_core.{h,c}`. Rayearth-specific hooks and clock access stay in `games/rayearth/movie-runtime/movie.c`; VDP2, bitmap, palette, and register restoration stay in `renderer.c`. The implementation is an initial Rayearth migration, not completion of the broader adapter design. A second game adapter is still pending.

The current reviewed artifact is `build/subtitle-adapter-v1/reviewed-spacing-adapter.eng`, SHA-256 `421f60a7936328ddafe6256943ac24236fc1cd63c666761a140395f27feddb0c`. It was upgraded from `build/rayearth-render-fix/spacing-and-movies-fixed.eng`. It preserves the reviewed 94 subtitle rows, 20 movie mappings, and 10,846 replacement sectors; the only sector change is a four-byte dialogue text destination relocation. `tools/trans check` passed against the matching Japanese `GS-9018 V1.007` disc.

There has been no new emulator or hardware test and no editor synchronization for this artifact. The existing emulator observations documented elsewhere are not new validation of this build. The broader authored set has not been reviewed as part of this migration.

## Version and bounded-table contract

Three version domains remain independent:

- Container version 1/2 identifies `.lang` sections and sector replacement (`FILE`/`FMAP`).
- Subtitle layout v1/v2 identifies rows and optional movie index. V1 is a u32 row count followed by 76-byte rows. V2 appends a u32 movie count and 20-byte cue/name entries.
- Subtitle adapter ABI 1 identifies the runtime callbacks, lifecycle, clock, and renderer contract. It does not change the container or subtitle layout version.

The Rayearth build enables `ROO_SUBTITLE_BOUNDED` in `entry.S`; legacy builds omit these new slots. The builder places two big-endian words in BLOB runtime memory, at the exact offsets exported by `entry.S` as `_subtitle_table_length` and `_subtitle_blob_size`:

- `subtitle_table_length`: exact byte length from the table's row-count word through the final row and, for layout v2, through the movie index.
- `subtitle_blob_size`: exact loaded runtime BLOB length, excluding the eight-byte BLOB header.

The existing `_subtitle_table_address` remains the pointer slot. `EDIT` metadata carries `version`, `layout`, `pointer_offset`, `table_length_offset`, and `blob_size_offset` (plus authoring `rows` and clock metadata). The offsets are runtime-relative. A bounded profile must include both bounds offsets; legacy profiles without either field remain legacy and do not establish a runtime read bound. The shared core validates BLOB size, table offset, full extent, row count, and exact index end before accessing table contents.

The C header declares adapter ABI 1. The newer [generic localization compiler](LOCALIZATION_CONTRACT.md) emits package `L10N` capabilities and `EDIT.runtime_contract`; the original standalone builder and the candidate recorded here predate that metadata. Do not infer package support or movie coverage from the ABI constant or the presence of `EDIT` alone.

## Rayearth adapter and renderer behavior

The package is scoped to the Japanese `GS-9018 V1.007` build and its four verified movie-loop call sites. `movie.c` reads the existing movie clock at `0x060bc9f8` and uses the verified register shadow blocks for display state. Do not transfer these addresses or hook locations to another revision.

The supported capability is one active movie player per package. `movie_open` resolves the filename before calling the original streaming open; a missing movie mapping does not begin the renderer. For a supported mapping, renderer `begin` reserves and clears bitmap memory before streaming. `movie_start` calls the original start, then binds the player and clock origin. `movie_status` advances the session once per changed movie clock sample. `movie_destroy` ends the subtitle session before the original destroy. Core abort/end releases renderer state after a rejected core start, player replacement, clock reset, or explicit cancellation, including abort before start. The existing Rayearth start call returns void; additional game-level failure detection is not established by the core tests.

The core's clock arithmetic supports small unsigned wraparound deltas. A delta at least `2^31` is treated as reset/backwards movement and aborts. Paused samples update the clock origin while freezing elapsed caption time. The verified Rayearth hooks do not currently identify pause or seek transitions: `movie_status` passes `paused = 0`. Pause and seek handling therefore remain unverified for this game; if verified hooks are added, pause must pass paused samples and seek/skip must abort/reopen or explicitly rebase the session.

The renderer owns NBG0 state while active, bitmap VRAM `0x25e60000..0x25e7ffff`, palette entries 1–5, and the listed VDP2 registers. It saves/restores borrowed bitmap bytes and uses adapter-provided RAM shadows for write-only display registers. Geometry, font, palette choices, stride, and addresses are Rayearth-specific. The adapter build renames entry's install call to `movie_install`; the old VBlank trampoline remains linked but is not installed, and `vblank_tick` is only a stub for the unused legacy entry path. The old VBlank subtitle implementation remains an experiment, not the Rayearth movie adapter.

## Reproduction

Use the exact matching cached disc image and a reviewed CSV with explicit movie assignments. The CSV currently at `build/subtitle-adapter-v1/reviewed-94.csv` was generated from a source pack and is a temporary build input, not durable translation source. Preserve the source pack and reviewed translation CSVs under `games/` for future rebuilds.

```sh
export CROSS_COMPILE=/path/to/kangaroo/toolchain/sh-elf/bin/sh-elf-

python3 games/rayearth/movie-runtime/build.py \
  --image 'build/media-cache/archives/7cd73fcb18b3989695b1b6eb/Magic Knight Rayearth (Japan) (4M).cue' \
  --out build/subtitle-adapter-v1/reviewed-runtime \
  --script build/subtitle-adapter-v1/reviewed-94.csv

python3 games/rayearth/tools/upgrade_spacing_runtime.py \
  --source build/rayearth-render-fix/spacing-and-movies-fixed.eng \
  --runtime build/subtitle-adapter-v1/reviewed-runtime/rayearth-movie.eng \
  --image 'build/media-cache/archives/7cd73fcb18b3989695b1b6eb/Magic Knight Rayearth (Japan) (4M).cue' \
  --output build/subtitle-adapter-v1/reviewed-spacing-adapter.eng

python3 tools/trans check \
  build/subtitle-adapter-v1/reviewed-spacing-adapter.eng \
  'build/media-cache/archives/7cd73fcb18b3989695b1b6eb/Magic Knight Rayearth (Japan) (4M).cue'
```

The spacing upgrade verifies the original replacement-sector set, confirms the reviewed row/movie assignment, and permits only the four-byte dialogue renderer jump relocation. Do not replace it with the generated pack alone: that would lose the existing spacing runtime and its relocated hook target.

## Focused checks and remaining work

Focused host checks cover shared-core bounds, row/index validation, one-player lifecycle, no-touch unsupported lookup, abort-before-start, pause arithmetic, wrap/reset behavior, renderer state restoration, and builder/editor extent handling:

- `python3 tests/test_subtitle_core.py`
- `python3 tests/test_overlay.py`
- `python3 tests/test_rayearth_text_renderer.py`
- `python3 tests/test_rayearth_spacing.py`
- `python3 tests/test_pack_metadata.py`
- `node tests/test_subtitle_bounds.js`
- `node tests/test_eng_editor.js`

These are host and format checks. They do not prove pause/seek hook behavior, normal-route emulator coverage for every indexed movie, physical-console rendering, or support for a second game. Resume from the exact artifact and source pack above; retain the revision and testing labels when reporting coverage.
