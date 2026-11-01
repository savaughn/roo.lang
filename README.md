# roo.lang

Translation pack sources and build tools for
[Kangaroo](https://github.com/savaughn/kangaroo), the firmware for the SAROO
Sega Saturn cartridge. Kangaroo loads `.eng` packs; this repository builds
them. Game-specific code, scripts, timing, fonts, and tests belong here.

The current tools run from the command line. A planned GUI will let
contributors edit translations and subtitle timing and build packs using
the same build tools. The GUI is not implemented yet.

### Subtitle overlay to stock jp rom
<img width="330" height="240" alt="mkr-sub" src="https://github.com/user-attachments/assets/32db4c08-ef03-4125-9bb2-58856380823b" />

## Build the tested Rayearth pack

Requires Python 3.11 or newer and the SH-2 toolchain. On macOS,
`toolchain/build.sh` builds GCC 3.4.3, binutils 2.15, and newlib 1.12.0
locally; it uses Xcode command-line tools and Homebrew automake. Alternatively,
put compatible `sh-elf-*` tools on PATH or set
`CROSS_COMPILE=/absolute/path/to/bin/sh-elf-`. No firmware checkout is needed.

From this repository's root:

```sh
python3 tests/test_overlay.py
python3 games/rayearth/movie-runtime/build.py \
  --image '/path/to/Magic Knight Rayearth (Japan) (4M).cue' \
  --out build/rayearth
```

The builder compiles the Saturn C and assembly, packages the font and subtitle
script, checks the four hook targets against the disc image, and validates
the resulting `build/rayearth/rayearth-movie.eng`. It targets Japanese
`GS-9018 V1.007` and was verified on a physical Saturn, including movie
replays and audio. Wording and subtitle timings remain draft.

To install, copy the result beside the matching `.cue` or `.iso`, with
exactly the same base name and the `.eng` extension. See
[the Rayearth guide](games/rayearth/README.md) for details.

## Repository layout

| Path | Contents |
|---|---|
| `games/` | Game-specific source code, manifests, translation scripts, and research |
| `runtime/` | Saturn entry stub, patch applier, bitmap renderer, and Latin font |
| `tools/` | Pack builder, validator, and screenshot OCR helper |
| `tests/` | Host regression tests |
| `toolchain/` | macOS SH-2 compiler build script and compatibility patches |
| `docs/` | Pack format, original design notes, and research history |

The bitmap renderer currently assumes Rayearth's movie graphics layout.
Its font and timing machinery can be reused, but each new game needs its
own verified hooks and graphics setup. OutRun and Hissatsu are research
prototypes, not finished translations.

## Contributing

Translation contributors edit the CSV script for their game. Rayearth's
`games/rayearth/script.csv` includes subtitle start/end frames and English
text; `|` separates two displayed lines. Keep each line within 28 ASCII
characters and each caption within 63 bytes, as enforced by the builder.
Build against your matching local disc image and check the resulting pack.

Adding support for a game also requires its memory hooks, original-byte
checks, and hardware validation. Include the supported product/version and
test results in that game's README. Pack compilation does not prove a new
game's hooks are safe or its graphics layout is compatible.

Commit source and translation data. Disc images, extracted game data,
compiler output, and generated `.eng` files are excluded from Git; built
packs can be distributed as release assets.

## Relationship to Kangaroo

Kangaroo owns the MCU loader and format compatibility contract. This repo
owns the code and data that run from a pack. Ordinary translation changes
do not require a firmware release. Format changes must be coordinated with
Kangaroo; see [FORMAT.md](docs/FORMAT.md).

Imported from Kangaroo commit `6488038`. Earlier development history remains
in [Kangaroo](https://github.com/savaughn/kangaroo/commit/6488038).
`docs/ORIGINAL_DESIGN.md`, `docs/PROGRESS.md`, and the Rayearth handoff retain
historical proposals and temporary artifact paths; use the current build
instructions and format reference for implemented behavior.
