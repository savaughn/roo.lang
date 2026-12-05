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
unpolished, and most packs have run only in an emulator. Each game's guide says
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
| Wachenröder | `GS-9183` V1.005 | English sections handed to the game's archive decoder in place of the Japanese ones; raw screens and sprite labels found by VRAM dumps | [README](games/wachenroeder/README.md) |
| Sakura Wars 2 | `GS-9169` V1.004, V1.002 | A bank-loader hook that survives program reloads, per-bank fonts, three discs under one product ID | [README](games/sakura-wars-2/README.md) |
| Grandia | `T-4507G` V1.002, V1.004 | An existing fan patch ported file by file, with sectors appended to the image (`XTND`) or served from the pack on a real disc. No packs are distributed: the fan patch does not allow it | [README](games/grandia/README.md) |
| Riglord Saga 2, OutRun, Hissatsu | | Research and early prototypes, no working pack | `games/` |

The [translation playbook](docs/GAME_TRANSLATION_PLAYBOOK.md) compares the
methods across games and is the place to start before adding a new one.

Wachenröder's English is Glenn Rudy III's translation, as transcribed in
Knight0fDragon's v0.49 fan patch, used at the repository owner's request.
Grandia's English is the fan translation "Grandia English v1.0.1"; this
repository holds only the tools that port it.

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
[translation workflow](docs/TRANSLATION_WORKFLOW.md). Routine work defaults to
lower-cost agents; translation and timing uncertainty must remain visible.

## Translation editor

Launch the offline track editor with Python 3.11+:

```sh
python3 tools/translation_gui.py
```

The launcher starts a loopback-only Python host and opens the editor in your
browser. Keep that process running while editing. Files and conversion stay
on your computer. FFmpeg (`ffmpeg` and `ffprobe` on PATH) is required for
automatic game previews. On macOS, `./setup.sh` installs it along with Python
and Tk; Tk also provides file pickers on Windows and Linux.

Choose **Import game** to open a native file picker for a CUE/BIN, ISO, or
Redump ZIP. Use **Choose folder…** for an extracted game folder, or enter a
path manually, then click **Scan and import**. The importer reads the disc filesystem, finds recognizable
movies/audio by signature or extension, and creates a translation track for
each item. It extracts ZIPs into the local cache and converts supported media,
including Saturn Cinepak CPK, into browser-playable previews automatically.
If a folder contains several images, select the game/disc to import. Reimporting
the same source reconnects existing media rather than duplicating tracks.

You can also open a game directly from the command line:

```sh
python3 tools/translation_gui.py --import '/path/to/game.zip'
```

Cache files live under `build/media-cache/` and are excluded from Git. Use
`--cache /path/to/cache` to choose another cache. A saved project reconnects
its imported previews from that cache when reopened. `--project project.roo.json`
opens a saved project at startup. Original game files are read-only.

The importer currently supports ISO9660 files in cooked 2048-byte images and
raw MODE1/MODE2 2352-byte CUE/BIN data tracks, ZIP archives up to 2 GiB, and
extracted folders. It does not yet unpack CHD/7z/custom game archives or import
CD audio tracks. Unsupported media is listed with its conversion error;
other movies remain available. Recognizing assets does not create runtime
hooks or make every game's pack exportable. Message decoding is available only
for documented game formats such as Rayearth `GS-9018 V1.007`.
Discovered cue numbers are editing identifiers until mapped to runtime cues.

### Game text and combined packs

For Magic Knight Rayearth `GS-9018 V1.007`, **Import game** decodes the message
records into a **Game text** workspace with source glyphs, tentative OCR
Japanese, editable transcription, English, notes, search, filters, and paging.
Text rows live in the `.roo.json` project alongside movie tracks. Save/Open,
Undo, `roo-text` JSON import/export, and CSV review are supported. Other games
need a matching decoder or an imported `roo-text` dataset. See
[the game text handoff](docs/TEXT_EDITOR.md) for data format and review status.

When the project retains its matching game image and compatible runtime pack,
**Export .lang** rebuilds the authored message files and combines them with
movie subtitles in one version 2 FMAP pack for the SD-card image. Most of the
game's 37,298 message lines now have draft English; the
[text README](games/rayearth/text/README.md) gives the coverage and review
state. Firmware without v2 FMAP support rejects such a pack and boots the
original game. Source control bytes, untranslated Japanese bitmaps, bytes
after the glyph region, and file allocation are preserved. English is
normalized to the available Latin font at pack export. An exported pack is
also the text source for Rayearth's real-disc pack (below).

Start a **New project**, then **Import videos**. Each movie gets a media item
and translation track. Select a movie, play or scrub its preview, then choose
**Add subtitle**. Edit the text and start/end clock frames, drag blocks to move
them, or drag an edge to resize. Use `|` for a subtitle line break. Add tracks
for alternate translations; the **Preview / export** checkbox controls which
tracks are displayed and exported. Undo restores edits and removed tracks.

**Clock Hz** describes the runtime timing clock, not the video's encoded frame
rate. The current Rayearth runtime counts nominal 60 Hz vertical blanks. Cue
IDs identify movies to the runtime; importing a video does not install new
movie hooks. Browser previews approximate captions, not Saturn font rendering.

**Save project** downloads a `.roo.json` file containing tracks, notes, timing,
and the original imported pack when present. Videos remain separate. Use
**Open project** to reconnect cached game previews. Manually added browser
video files can be reattached with **Attach / replace video**. Browser downloads create output files; the original pack is not
modified. Save your project to retain edits after exporting a pack.

Use **Import game** for automatic CPK conversion. **Add video files** also
accepts ordinary browser-playable videos directly; these manually added files
remain separate from the game cache.

### Import and modify existing .lang packs

Choose **Import .lang**. Packs built by the updated `tools/trans` include an
optional `EDIT` section describing their subtitle layout, original text, and
notes. The editor attaches the runtime and imports its subtitles into tracks while
preserving discovered movies. Use each track's movie selector to connect it
to the matching imported movie, edit the subtitles, then **Export .lang** to download a revised
pack. This preserves the source pack's executable code, hooks, font data,
matching-disc checks, and opaque sections. It appends a new subtitle table and
updates the runtime's table pointer. It does not rebuild game support.

The supported editing layout is `roo-subtitles-v1`: at most 128 captions,
printable ASCII, two lines of at most 28 characters each, at most 63 bytes per
caption. Export requires the runtime's clock rate, supported cue IDs, and no
overlapping enabled captions for a cue. New projects can be edited and saved
without runtime support; `.lang` export requires a compatible imported pack.
A new game supplies its runtime pack independently of the GUI application.

Older packs without editing metadata open for section inspection. To modify
one, load a runtime profile supplied by its author. An author who knows the
**actual original runtime's** `subtitle_table_address` symbol offset can create
an exact-pack profile without changing the pack:

```sh
python3 tools/trans edit-profile old.lang \
  --pointer-offset 0xOFFSET --clock-hz 60 -o old.runtime.json
```

Replace `0xOFFSET` with the byte offset within BLOB's runtime, excluding the
8-byte BLOB section header. Do not guess it or reuse an offset from a different
build. The profile includes a BLOB CRC32 to reject mismatched packs. Import
`old.lang`, then choose **Load runtime profile**. Unsupported runtime layouts
cannot be edited by guessing where strings reside. `.lang` files generally do
not contain the source videos or recoverable original Japanese text; attach
videos separately, and original text is available only if included as metadata.

Validate exported packs against your matching disc image:

```sh
python3 tools/trans check modified.lang '/path/to/matching.cue'
```

Host checks (Node.js is needed only for JavaScript development tests):

```sh
node tests/test_track_editor.js
python3 tests/test_game_import.py
python3 tests/test_pack_metadata.py
python3 tests/test_translation_editor.py
```

The previous Tk CSV editor remains available as
`python3 tools/translation_csv_gui.py`. Its existing Rayearth build workflow
still requires the SH-2 toolchain and a matching local disc image.

### Subtitle overlay to stock Magic Knight Rayearth jp rom
<img width="330" height="240" alt="mkr-sub" src="https://github.com/user-attachments/assets/32db4c08-ef03-4125-9bb2-58856380823b" />

## Build the Rayearth packs

Magic Knight Rayearth (Japan) has three kinds of pack:

| Pack | Runs with | Builder | Tested on |
|---|---|---|---|
| Movie subtitles | SD-card image, `GS-9018 V1.007` | `games/rayearth/movie-runtime/build.py` | Physical Saturn |
| Game text and movie subtitles | SD-card image, `GS-9018 V1.007` | The editor's **Export .lang** | Emulator; an [open console report](docs/RAYEARTH_CONTINUE_BLACK_SCREEN.md) of a black screen after Continue |
| Real disc: text, captions, menu graphics and the illustrated diary | Original disc, `GS-9018 V1.007` and `V1.006` in one file | `games/rayearth/tools/build_disc.py` | Emulator only |

The rest of this section builds the movie subtitle pack. The real-disc pack
and the diary are described in [the Rayearth guide](games/rayearth/README.md)
and [diary/README.md](games/rayearth/diary/README.md).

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
the resulting `build/rayearth/rayearth-movie.lang`. It targets Japanese
`GS-9018 V1.007` and was verified on a physical Saturn, including movie
replays and audio. Wording and subtitle timings remain draft.

To install, copy the result beside the matching `.cue` or `.iso`, with
exactly the same base name and the `.lang` extension. A pack for a physical
disc goes to `/SAROO/TRANS/<product-id>_<version>.lang` instead, or to
`/SAROO/TRANS/<product-id>.lang` when it lists several pressings in a `VARS`
section, like Rayearth's `GS-9018.lang`. A matching version-named file is
tried first and wins ([one pack per game](docs/MULTI_REVISION_PACKS.md)). `.lang` is the
extension for every language. Until 2026-11-30 it was `.eng`: current
Kangaroo finds only `.lang`, and firmware older than that finds only `.eng`,
so rename the file to match the firmware
([file name and location](docs/FORMAT.md#file-name-and-location)). See
[the Rayearth guide](games/rayearth/README.md) for details.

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

Translation contributors edit the CSV script for their game. Rayearth's movie
captions are in `games/rayearth/subtitles/GAME_NN.csv`, one file per movie,
and in `games/rayearth/script.csv`; each row has start/end frames and English
text, and `|` separates two displayed lines. Keep each line within 28 ASCII
characters and each caption within 63 bytes, as enforced by the builder.
Build against your matching local disc image and check the resulting pack.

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
