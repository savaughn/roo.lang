# Subtitle adapters for additional games

This document concerns an optional shared movie-subtitle implementation.
Contributors can instead build arbitrary game-specific executables with the
[SDK](../sdk/README.md); an adapter is not required by firmware or the packager.

## Purpose and current state

The first Rayearth extraction is now implemented in `runtime/subtitle_core.c`
and `games/rayearth/movie-runtime/renderer.c`. See the
[implementation checkpoint](SUBTITLE_ADAPTER_IMPLEMENTATION.md) for the ABI,
bounds metadata, candidate pack, validation, and remaining work. The baseline
below describes the implementation from which that extraction started; it is
not a claim that the complete multi-game design has shipped.

roo.lang packages subtitle rows and runtime code in a disc-matched `.lang` file. The editor can import media, edit rows, preview captions, and preserve compatible pack metadata. It cannot create a movie hook: seeing a movie in the editor, assigning a cue, or exporting rows does not make the game's player call the runtime.

The current movie implementation has two layers in code, but only a partial abstraction in practice:

- `runtime/vblank.c` contains row lookup, glyph drawing, and VDP2 overlay state management. Despite its filename, this implementation is currently called from the movie loop; it is not a generic graphics backend. It hardcodes VDP2 NBG0, VRAM at `0x25e60000`, palette slots, a 512-byte row stride, origin `(56,190)`, a 28-character-per-line pack constraint, and a 128 KiB saved bitmap. Its font and pixel representation are also specific to this renderer.
- `games/rayearth/movie-runtime/movie.c` is explicitly for Japanese Rayearth `GS-9018 V1.007`. It hooks movie open/start/status/destroy, reads the game's movie clock and display-register RAM shadows, and maps a movie filename to a subtitle cue. Its callback addresses, clock address, filename behavior, and register-shadow mapping are revision-specific.
- `games/rayearth/movie-runtime/build.py` compiles that runtime, verifies expected original call-target literals, and creates a manifest for `tools/trans build`. `tools/trans` checks the disc identity and bytes, applies hooks and serializes rows. With a `movie` CSV column it emits a name-to-cue index using uppercase ASCII filenames of at most 15 bytes.

The pack has a table of cue/time/text rows and, in subtitle layout v2, a movie index that can be empty. Runtime lookup currently scans rows by cue and frame. The Rayearth movie adapter uses the game's existing clock and draws at most once per changed clock frame; it does not need VBlank cue polling. The current adapter and renderer support one active movie player. They do not establish support for multiple simultaneous players, overlays, or archived player state.

Current Rayearth evidence must remain scoped. The known latest user pack contains 94 rows for 20 movies. Combining the saved translation CSVs produces 173 rows for 31 movie files; that is a broader authored set, not a replacement for the reviewed user pack. The exact disc contains 42 movies, `GAME_00.CPK` through `GAME_41.CPK`. `GAME_16.CPK` exists on disc but is absent from the latest pack's subtitle index, so it gets no overlay. A targeted emulator run showed GAME_02 after temporary filename substitution; that is not the normal story route. Emulator screenshots also cover GAME_00 and GAME_01; confirmation of the reported Saturn blackout fix remains pending. Record these states separately as authored, hookable, emulator-tested, and hardware-tested. Do not let a pack's movie index suggest that every disc movie is supported.

## Proposed boundary

```mermaid
flowchart LR
    A[Game revision: hooks, clock, display parameters and adapter functions] --> B[Shared subtitle interface]
    C[Reviewed subtitles and movie assignments] --> B
    B --> D[Builder: compile, link, verify and preserve pack components]
    D --> E[game.lang]
```

This is the target build path. The first Rayearth extraction implements bounded parsing, a single-player session, and a renderer callback contract; the generic localization build now emits package capability metadata, while a second verified movie adapter/backend remains future work. See the [contributor interface](LOCALIZATION_CONTRACT.md).

Keep game discovery and player lifecycle in a **game adapter**, shared row validation/clock handling in a **subtitle core**, and graphics state/drawing in a **renderer backend**. Keep media decoding and the `.lang` container serializer separate from those runtime components. Cinepak describes compressed video; it does not define a game's player hooks or graphics ownership. The shared core should not include Saturn register addresses, VDP2 assumptions, game hook locations, or font pixel operations.

The adapter owns only information that differs by game revision: verified hook locations and expected original bytes, player identity/lifecycle callbacks, movie-name extraction or other movie identity mapping, clock access and reset semantics, pause/skip/end detection, display-state accessors, and any game-specific cleanup. Prefer callbacks where a fact requires runtime observation or action. For example, `get_movie_identity`, `get_playback_clock`, `is_paused`, and `get_display_state` are callbacks. A fixed clock rate, supported filename pattern, maximum player count, and display geometry are parameters when they can be validated as static data. Do not turn callable game behavior into an opaque collection of numeric parameters.

The subtitle core owns bounded table parsing, cue/movie selection, row validation, clock-to-row lookup, and lifecycle bookkeeping. Define and version an adapter ABI independently from file formats. At minimum, lifecycle entry points must make these transitions explicit:

1. `open`: resolve the movie against the pack index. An absent/unsupported track returns immediately and must not read graphics state, reserve or clear VRAM, alter registers, or invoke renderer callbacks.
2. `start`: bind the selected track to a player and establish a playback-clock origin.
3. `tick`: sample the adapter clock, apply pause/reset/skip policy, select the active row, and ask the backend to update only when needed.
4. `end` and `abort`: remove the overlay and release/restore resources on normal completion, failed start, cancellation, or replacement by another movie.

The clock contract must be monotonic for one playback session. A game counter that resets at start can be converted to elapsed time using a captured origin; wraparound must be defined. Pause must freeze displayed time, and resume must not create a jump. Skip, seek, restart, and player replacement must reset or rebase the session deliberately. A backwards clock sample cannot silently select stale captions. Initially declare one active player per package. Supporting multiple players, overlays, or archived states requires an explicit capability and defined per-player ownership; otherwise the build/runtime must reject or report that the game is unsupported.

The backend owns graphics resources and rendering. It receives a bounded caption and an explicit begin/update/end contract, plus the display state required by that backend. Migration must move the current Rayearth constants listed above behind a backend contract/configuration. Calling code must not assume that the shared renderer's present NBG0, VRAM layout, palette, stride, font, or saved-bitmap strategy applies to another game. The backend must document resource ownership, what memory it borrows, which registers it writes, and how it restores the prior display. Most VDP2 display registers are write-only: a Saturn backend must restore those registers from verified RAM shadows or another authoritative source. Readable registers such as RAMCTL can still be sampled directly. A backend may use a different graphics API or no graphics hardware at all in host tests.

## Pack and build contract

Keep three versions independent:

- Container version 1/2 describes `.lang` sections and sector replacement (`FILE`/`FMAP`).
- Subtitle layout v1/v2 describes rows, with v2 adding the movie-name index.
- The proposed adapter ABI version describes callbacks, lifecycle, clock, and renderer contract.

Changing one does not imply a change to the others. `EDIT` remains authoring metadata; it cannot create hooks or assert runtime support by itself. Capability metadata should identify supported movie-index behavior, adapter ABI, renderer/backend contract, and exact matching disc identity/revision. Tooling and diagnostics should distinguish authored, hookable, emulator-tested, and hardware-tested movies. Unknown movies should be visibly unsupported, not silently presented as covered because another movie uses the same cue scheme.

Before any runtime table read, validate the table pointer and complete length against the loaded BLOB, integer overflow, and the current 8 MiB BLOB limit. Validate row count and index extent before iterating; a row count is not a safe substitute for a byte bound. The existing table format has no explicit total-length field, so the proposed builder/metadata contract should carry a validated table extent or adopt a length-bearing layout version. Never scan beyond the pack's runtime region, even if a count in the table claims more entries.

A future declarative build manifest can collect source inputs and checked hook facts while selecting game-specific callbacks. This TOML is illustrative only; it is not an existing CLI or schema:

```toml
[game]
id = "example-game"
revision = "JP-rev-A"
expected_disc_id = "..."
expected_disc_crc = "..."

[adapter]
abi = 1
sources = ["runtime/subtitle_core.c", "games/example/adapter.c"]
hook_source = "games/example/hooks.c"
clock = "game_movie_clock"
display_backend = "example_vdp_backend"
max_active_players = 1

[[hooks]]
name = "movie_open"
address = 0x06012340
expected_bytes = "..."
replacement = "adapter_movie_open"

[display]
backend_config = "games/example/display.toml"
```

A real build must verify every declared hook's bytes against the selected disc revision, check identity and checksums, validate callback/source symbols, and reject mismatches before writing a pack. Initially produce one supported game revision per package. Do not infer compatibility from a regional sibling, a similar executable, or an editor profile.

Movie IDs should be stable source IDs mapped to verified in-game names or identities. Avoid basename collisions: two source paths that normalize to the same 15-byte ASCII pack name must fail validation, not merge. Keep source paths and stable IDs in authoring metadata, while serializing the exact runtime identity the adapter can observe. The pack's movie index makes coverage independent of fixed numbering: cue IDs are identifiers within the pack, not movie ordinals or global hooks.

## Preservation and validation

Build from the latest reviewed pack/project and source rows. Preserve unknown container sections, unrelated runtime modules, font data, identity checks, and existing translation edits. Treat every code-address dependency as a relocation that must survive the rebuild. When runtime code grows or moves, rebuild all dependent pointers and verify the relocation rather than copying opaque bytes whose addresses may now be stale. The Rayearth spacing example demonstrates the risk: RVWF proportional dialogue code was appended to BLOB, so replacing movie code without relocating the text-hook destination would discard spacing behavior or leave a stale jump. Preserve row counts and assignments from the selected reviewed pack; do not substitute the larger discovery set without review.

Tests have distinct claims. Host tests cover bounded parsing, lifecycle transitions, absent-track no-touch behavior, clock reset/pause/wrap policy, callback contracts, and renderer state ownership with fakes. Emulator tests cover the exact built runtime and normal game path where available; a controlled movie substitution is labeled as such. Hardware tests record the exact disc, pack hash, movie route, and observed result. Passing host tests does not establish hookability, emulator success does not establish hardware success, and pack identity validation does not establish visual correctness. Test each advertised movie hook and lifecycle route, plus unsupported cases.

## Migration and support criteria

Migrate Rayearth first without changing its verified hooks or current reviewed pack semantics. Extract row/time logic behind the core, define the renderer contract, then move the present NBG0/VRAM/palette/geometry assumptions into a clearly named Rayearth backend. Preserve the exact `GS-9018 V1.007` checks and compare output movie index and reviewed rows to the 94-row user pack. Exercise normal open/start/tick/end and abort/replay paths; keep GAME_02 substitution labeled as a targeted emulator test. Then implement a second game's adapter and backend. That second game is the abstraction test: if game-specific conditionals leak into the core or the backend contract cannot describe its graphics ownership, revise the boundary before declaring it supported.

A game revision is supported only when its exact disc identity and hook bytes are verified; its adapter ABI and renderer capabilities are declared; pack parsing is bounded; authored source IDs have collision-free runtime names; and every advertised movie is classified as hookable and tested at the stated level. Publish coverage counts as separate numbers: movies on disc, movies with authored rows, movies with verified hooks, movies tested in emulator, and movies tested on hardware. List unsupported movies and the reason. A supported revision may begin with a documented subset, but the package must state that subset plainly.

Non-goals are universal playback of every codec (including universal Cinepak hooks), automatic hook discovery, automatic translation, and per-game runtime presets in the generic editor. The editor remains a review/authoring surface; game support comes from revision-verified adapters and runtime packs.

Implementation references: [Rayearth hooks](../games/rayearth/movie-runtime/movie.c),
[current renderer](../runtime/vblank.c), [Rayearth builder](../games/rayearth/movie-runtime/build.py),
[pack format](FORMAT.md), and [rendering evidence and replacement artifacts](RAYEARTH_MOVIE_RENDERING.md).
