# Optional adapter workflow (historical)

The primary contributor route is the [executable SDK](../sdk/README.md).
It accepts arbitrary compatible compiled game code and assets with no adapter
schema. The workflow below is retained as an optional specialized helper; it
is not required for new games.

The adapter **interface** is game agnostic: every game implements the same
versioned schema and callback contracts. A contributor can author a new game's
adapter, including its C/assembly integration, with AI assistance. There is no
built-in registry of game names in the compiler, and no firmware changes are
needed for a game that fits the existing loader contract. Rayearth and Sega
Rally are reference implementations of that contract.

A package separates game integration facts from reviewed localization inputs.
Those are responsibilities, not separate required people: the same contributor
can own both files. AI can help inspect the original game, discover and verify
hooks, write adapter code, and run the tools. The deterministic SH-2 compiler,
linker, and validators produce and check the binary. They cannot establish that
an AI-proposed hook or rendering assumption is correct without game evidence.

See [Adding a game with AI assistance](ADDING_GAME.md) and the
[generic starter](../templates/game-adapter/adapter.toml). When using an
already implemented adapter, contributors can focus entirely on translation
data and timing; `tools/trans` handles its shared firmware connection.

## Check a game's requirements

Start by asking the adapter what inputs it accepts:

```sh
tools/trans requirements games/rayearth/adapter.toml
tools/trans requirements games/sega-rally/adapter.toml --json
```

The report describes required contributor inputs and supported media without
exposing addresses. A contributor should supply the exact supported game
revision, translations, subtitle timing where applicable, and localized asset
references. When reusing an implemented adapter, language-only contributions
need no cue, hook, or relocation knowledge. Authors of new adapters supply the
verified game integration through the same public contract. Stable contributor
IDs are mapped to runtime IDs by the adapter/compiler.

## Subtitle track input

A version 1 input is strict: unknown fields and unsupported versions are
errors. The JSON Schema for parsed contributor TOML values is
[`localization-v1.schema.json`](../schemas/localization-v1.schema.json). A
track names its movie and CSV; that exact movie must be in the adapter's
whitelist. The CSV needs `id`, `english`, `start`, and `end`; `japanese` and
`note` are optional. Times are integer frames at the adapter's declared clock
(60 frames per second for Rayearth), with exclusive end times. IDs are stable
within a track; the compiler scopes them internally. Track input and a
combined `subtitles = "reviewed.csv"` input are mutually exclusive.
Requirements also specify printable ASCII captions, at most two lines of 28
characters, `|` as the line separator, and non-overlapping rows.

```toml
# games/rayearth/contributor.toml
format = "roo-localization"
version = 1
adapter = "adapter.toml"

[[track]]
id = "opening"
movie = "GAME_00.CPK"
path = "opening.csv"
```

```csv
id,japanese,english,start,end,note
line_01,止まらない未来を目指して,Chase the endless future,0,660,phrase timing reviewed
```

The adapter selects integration behavior for the exact game and whitelisted
movie. A caption cue or visible media alone cannot create a movie hook. Rayearth's
maintained adapter currently supports subtitles for `GS-9018 V1.007` and
`GAME_00.CPK` only.

## Localized asset input

For asset-based work, reference adapter-declared IDs rather than offsets or
hook locations. The example below shows the supported Sega Rally asset IDs;
the adapter owns where and how each supplied file is used.

```toml
# games/sega-rally/contributor.toml
format = "roo-localization"
version = 1
adapter = "adapter.toml"

[[asset]]
id = "menu_title"
path = "assets/SCRL_SLT.DAT"

[[asset]]
id = "menu_mode"
path = "assets/SCRL_SLT.DAT"

[[asset]]
id = "menu_controls"
path = "assets/SCRL_SLT.DAT"

[[asset]]
id = "save_warning"
path = "assets/BACKUP.DAT"
```

Asset and replacement inputs both reference declared IDs with a local `path`;
they do not accept offsets or firmware details. The JSON Schema for the
game adapter is
[`game-adapter-v1.schema.json`](../schemas/game-adapter-v1.schema.json).
These schemas describe structural constraints. The compiler also performs
procedural checks that JSON Schema does not express, including duplicate IDs,
file hashes and sizes, asset alignment, exact movie assignments, hook bytes,
and replacement identity. A schema-valid file can still fail those checks.

Build and check a package against the exact matching disc image:

```sh
export CROSS_COMPILE=/path/to/configured-sibling/toolchain/sh-elf/bin/sh-elf-
tools/trans package games/rayearth/contributor.toml \
  --image '/path/to/Magic Knight Rayearth (Japan) (4M).cue' \
  -o build/localization-contract/rayearth-opening-v1.eng
```

For a combined reviewed subtitle CSV, add `--script reviewed.csv`. For an
adapter-declared asset override, add `--asset ID=PATH` (repeat the option for
more assets). For example:

```sh
tools/trans package games/sega-rally/contributor.toml \
  --image '/path/to/Sega Rally Championship (Japan).cue' \
  --asset menu_title=assets/SCRL_SLT.DAT \
  -o build/localization-contract/sega-rally-assets-v1.eng
```

The package command compiles, relocates, emits the SRTR container, and runs the
disc check. It also writes an audit JSON alongside the pack. A configured
SH-2 toolchain must be on `PATH` or selected with `CROSS_COMPILE`; the shared
bridge performs that toolchain work, so contributors do not need a firmware
checkout.

## Supported boundary and status

Version 1 currently has two exact adapter targets: Rayearth `GS-9018 V1.007`
for the `GAME_00.CPK` opening subtitle track, and Sega Rally `GS-9047 V1.000`
for its declared localized assets. The adapter declarations include
physical-disc target assumptions where applicable; those declarations are
not hardware-test evidence.

The generated artifacts `build/localization-contract/rayearth-opening-v1.eng`
and `build/localization-contract/sega-rally-assets-v1.eng` passed cross-build
and disc checks. Their SHA-256 hashes are respectively
`4cd9298b9ee48a71b6df00349f36967c3691bf5c17cab9604c0276548d96c4ef` and
`17b841f80e466efae83c0fe295f001005c379fc12689a71de4b1886df1f22493`. Runtime
evidence from an existing host firmware binary shows both packs loaded; the
entry execution marker changed from `0` to `STRT`, with `patch_applied=4` for
Rayearth and `patch_applied=6` for Sega Rally. Rayearth screenshot 25 shows the
opening caption. The exact final v1 files were also loaded through that host
firmware binary: both entry markers changed and all four/six expected hooks
applied with zero skipped. Logs, dumps, screenshots, the binary fingerprint,
and exact pack hashes are recorded in
`build/localization-contract/verification.json`. The firmware binary was
reused, not rebuilt from the sibling firmware source during this task.
No physical hardware test or editor synchronization is claimed. The examples
document host-runtime evidence. Contributors can own adapter source and
localization inputs while the firmware implementation stays shared.

This contract does not add a universal way to attach captions to arbitrary
movies or create hooks automatically. The pack's `L10N` section is diagnostic
metadata that firmware ignores. Executable hooks and `MTCH`/`ENTR` identity
checks remain authoritative. A newly generated pack must not overwrite or be
assumed to combine with an existing pack whose other runtime sections are
unknown. In particular, an existing spacing-reviewed pack needs a
relocation-aware upgrade path; do not replace it with an opening-only pack
and describe that as a combined translation.

Preserve the existing editor project and other user work when a later task
requests editor or pack integration.

## Validation and handoff

Run `python3 tests/test_localization.py` for contributor/adapter schema checks,
requirements visibility, asset relocation, exact-revision rejection, and the
synthetic-disc path through the real builder/checker (only cross-compilation
and linker symbol output are mocked). The same test covers FMAP file inputs.
`node tests/test_subtitle_bounds.js` covers bounded editor exports and rejection
of movies outside `EDIT.runtime_contract.movies`. Legacy profiles without that
contract keep their existing behavior.

Both checked-in example inputs have been cross-compiled against their cached
matching discs, and an independent rebuild produced identical pack bytes.
`build/localization-contract/verification.json` records the exact final
firmware-host runs. These outputs are fresh example packages; the existing
94-row reviewed combined pack and saved editor project were not replaced.
The earlier subtitle-core handoff remains in
[SUBTITLE_ADAPTER_IMPLEMENTATION.md](SUBTITLE_ADAPTER_IMPLEMENTATION.md).
