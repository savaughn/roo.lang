# roo.lang

Example translation packs, and the tools that build them, for
[Kangaroo](https://github.com/savaughn/kangaroo), the firmware for the SAROO
Sega Saturn cartridge. Kangaroo loads `.lang` packs; this repository builds
them.

The games here are worked examples of how packs are made, not finished
translations. Each one needed a different technique: rebuilding the game's own
message files, repainting compressed artwork, adding glyphs to a fixed-pitch
font, captioning movies, swapping text in at a decompressor. The English was
drafted by AI models with some review by a person, so it is incomplete and
unpolished. The distributed packs have all run on a Saturn, from the original
disc and from an SD-card image. Each game's guide says
what is done, what is guessed and what is missing.

## Try the packs

Built packs are published as a release download: a `SAROO/TRANS` folder to copy
to the SD card, a README with each pack's disc and test status, and
`SHA256SUMS`. They work with the original Japanese disc in the Saturn's drive,
or beside a matching image on the card. The list is
[release/packs.json](release/packs.json); `python3 tools/make_dist.py --zip`
gathers it from local builds, and [release/README.md](release/README.md) is
the text that goes with it.

Reports from a real Saturn are the most useful thing a tester can send: game,
disc version, pack SHA-256, what you did and what you saw.

## The examples

| Game | Disc | What it shows | Guide |
|---|---|---|---|
| Magic Knight Rayearth | `GS-9018` V1.007, V1.006 | Message files rebuilt in the game's own glyph scheme, proportional spacing and word wrap, movie subtitles, diary pages repainted at the decompressor, a real-disc read hook, one pack for two pressings (`VARS`) | [README](games/rayearth/README.md) |
| Sega Rally Championship | `GS-9047` V1.000 | Compressed menu artwork re-encoded in place; on a real disc, runtime pointer patches to English blocks in the pack | [README](games/sega-rally/README.md) |
| Black/Matrix (rerelease) | `T-20115G` V1.001 | English glyph tiles behind a fixed-pitch font hook, captions painted into the movie decoder's frame buffer; the SD-image version also re-encodes the movies | [README](games/black-matrix/README.md) |
| Neon Genesis Evangelion | `GS-9051` V1.005 | Movie captions only, painted into each frame and restored before the next | [README](games/evangelion/README.md) |
| Wachenröder | `GS-9183` V1.005 | English sections handed to the game's archive decoder in place of the Japanese ones; raw screens and sprite labels found by VRAM dumps. No pack or script text is published: the English is a fan translation | [README](games/wachenroeder/README.md) |
| Sakura Wars 2 | `GS-9169` V1.004, V1.002 | A bank-loader hook that survives program reloads, per-bank fonts, three discs under one product ID | [README](games/sakura-wars-2/README.md) |
| Grandia | `T-4507G` V1.002, V1.004 | An existing fan patch ported file by file, with sectors appended to the image (`XTND`) or served from the pack on a real disc. No packs are distributed: the fan patch does not allow it | [README](games/grandia/README.md) |
| Riglord Saga 2, OutRun, Hissatsu | | Research and early prototypes, no working pack | `games/` |

The [translation playbook](docs/GAME_TRANSLATION_PLAYBOOK.md) compares the
methods across games and is the place to start before adding a new one.

Two games use other people's English, and this repository holds only the
tools for them. Wachenröder's is Glenn Rudy III's translation, as transcribed
in Knight0fDragon's v0.49 fan patch. Grandia's is the fan translation
"Grandia English v1.0.1". Neither is mine, so neither is published here.

If you want to play these games in English, use the finished translations,
not the packs here. Sakura Wars 2 has a complete fan translation by NoahSteam's
and CJ_Iwakura's teams
([SegaXtreme](https://segaxtreme.net/resources/sakura-wars-2-english-translation.412/)).
Magic Knight Rayearth had an official English release by Working Designs.

## Make your own

The [executable translation SDK](sdk/README.md) compiles your own
game-specific C/assembly and translated assets into a `.lang` program.
Firmware loads that program through the existing loader; it needs no new game
registration or per-game update. The SDK offers optional startup/helpers and
accepts fully linked executables from other build systems. No adapter,
renderer, or translation-data schema is required.

Start with `tools/trans sdk-init games/my-game --image GAME.cue`, or package
your own executable with `tools/trans pack --elf PROGRAM.elf --image GAME.cue
-o OUTPUT.lang`. See [adding a game](docs/ADDING_GAME.md) and the
[custom-startup Sega Rally example](sdk/examples/sega-rally/README.md).
[Building a pack](docs/BUILDING_PACKS.md) lists every build route, the
`trans build` manifest, and how to check, name and install the result.
[Physical-disc translation](docs/PHYSICAL_DISC_TRANSLATION.md) shows how a
pack runs from a real disc and divides generic firmware from game-specific
packs. Earlier design research on shared subtitle helpers is in
[Subtitle engine and game adapters](docs/SUBTITLE_ADAPTER_DESIGN.md).

For translation work in an agent session, read [AGENTS.md](AGENTS.md) and the
[translation workflow](docs/TRANSLATION_WORKFLOW.md). Translation and timing
uncertainty must remain visible.

## Translation editor

`python3 tools/translation_gui.py` opens an offline editor for movie
subtitles and game text. It was built for Magic Knight Rayearth and its text
and pack export work only with that game's formats; see
[the Rayearth guide](games/rayearth/README.md#translation-editor). The other
games were translated with their own scripts, described in each guide.

## Toolchain

Builders that compile Saturn code need SH-2 tools. On macOS,
`toolchain/build.sh` builds GCC 3.4.3, binutils 2.15, and newlib 1.12.0
locally; it uses Xcode command-line tools and Homebrew automake. Alternatively,
put compatible `sh-elf-*` tools on PATH or set
`CROSS_COMPILE=/absolute/path/to/bin/sh-elf-`. Each game's guide has its build
command, and [Building a pack](docs/BUILDING_PACKS.md) covers checking, naming
and installing the result.

## Repository layout

| Path | Contents |
|---|---|
| `games/` | Game-specific source code, manifests, translation scripts, and research |
| `sdk/` | Executable translation SDK: headers, start-up code, linker script, examples |
| `runtime/` | Saturn entry stub, patch applier, bitmap renderer, and Latin font |
| `tools/` | `trans` pack builder and checker, the editor and its host, disc reader, OCR helper, release tools |
| `release/` | The list of distributed packs and the README that ships with them |
| `schemas/`, `templates/` | Schemas and a starter for the older game-adapter workflow |
| `tests/` | Host regression tests |
| `toolchain/` | macOS SH-2 compiler build script and compatibility patches |
| `docs/` | Pack format, build guide, translation playbook and workflow, design notes, research history |

The bitmap renderer in `runtime/` assumes Rayearth's movie graphics layout.
Its font and timing machinery can be reused, but each new game needs its
own verified hooks and graphics setup.

## Contributing

Translation contributors edit their game's rows: each guide says where they
live and what limits the builder enforces. Build against your matching local
disc image and check the resulting pack with `tools/trans check`.

Adding support for a game also requires its memory hooks, original-byte
checks, and hardware validation. Include the supported product/version and
test results in that game's README. Pack compilation does not prove a new
game's hooks are safe or its graphics layout is compatible.

Commit source and translation data. Disc images, extracted game data,
compiler output, and generated `.lang` files are excluded from Git; built
packs can be distributed as release assets.

Translation rows keep each row's id, English and notes. Their Japanese source
line (`original`, `japanese`, `ja` or `jp`) is left empty in this repository:
the games' scripts are not ours to publish, and the tools read the Japanese
from your own disc. Working copies may hold it; stage with
`python3 tools/release_scrub.py stage PATH...` so commits do not, and run
`python3 tools/release_scrub.py check` before pushing. The check also refuses
home and scratch paths and game files.

## Relationship to Kangaroo

Kangaroo owns the MCU loader and format compatibility contract. This repo
owns the code and data that run from a pack. Ordinary translation changes
do not require a firmware release. Format changes must be coordinated with
Kangaroo; see [FORMAT.md](docs/FORMAT.md).

Imported from Kangaroo commit `8f4b602`. Earlier development history remains
in [Kangaroo](https://github.com/savaughn/kangaroo/commit/8f4b602).
`docs/ORIGINAL_DESIGN.md`, `docs/PROGRESS.md`, and the Rayearth handoff retain
historical proposals and temporary artifact paths; use the current build
instructions and format reference for implemented behavior.

## License

roo.lang is licensed under the GNU General Public License, version 3.0 only
(GPL-3.0-only), the same license as
[Kangaroo](https://github.com/savaughn/kangaroo) and
[SAROO](https://github.com/tpunix/SAROO), whose Latin font it ships in
`runtime/font_latin.h`. See [`LICENSE`](LICENSE) for the full text and
[`NOTICE`](NOTICE) for third-party components. The games these packs target
belong to their respective owners and are not covered by the GPL.
