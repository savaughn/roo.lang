# roo.lang

Translation pack sources and build tools for
[Kangaroo](https://github.com/savaughn/kangaroo), the firmware for the SAROO
Sega Saturn cartridge. Kangaroo loads `.lang` packs; this repository builds
them. Game-specific code, scripts, timing, fonts, and tests belong here.

Contributors can edit video translation tracks in an offline editor, modify
compatible `.lang` packs, or build Rayearth packs using the command-line tools.

For translation work in a new session, read [AGENTS.md](AGENTS.md) and the
[translation workflow](docs/TRANSLATION_WORKFLOW.md). Routine work defaults to
lower-cost agents; translation and timing uncertainty must remain visible.

The [executable translation SDK](sdk/README.md) lets contributors compile their
own game-specific C/assembly and translated assets into a `.lang` program.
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

For optional shared subtitle helpers and earlier design research, see
[Subtitle engine and game adapters](docs/SUBTITLE_ADAPTER_DESIGN.md).

For the running-state diagram and the division between generic firmware and
game-specific packs, see [Physical-disc translation](docs/PHYSICAL_DISC_TRANSLATION.md).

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
**Export .lang** can rebuild authored message files and combine them with movie
subtitles in one version 2 FMAP pack. The current reviewed artifact contains
216 translated menu/system rows across `INITMES.BIN` and `WINMSG.BIN`, plus 11
opening movie captions on cue 1; it replaces 34 sectors in two FMAP runs. It
was checked against its matching cached disc image. This is a bounded test
pack, not a full game translation: the other 37,082 extracted lines remain
untranslated, and the runtime still supports only its existing opening movie
cue. Older firmware that lacks v2 FMAP support will reject this pack and boot
the original game. Source control bytes, untranslated Japanese bitmaps, bytes
after the glyph region, and file allocation are preserved. English is
normalized to the available Latin font at pack export; multiline game text is
rejected.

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
the resulting `build/rayearth/rayearth-movie.lang`. It targets Japanese
`GS-9018 V1.007` and was verified on a physical Saturn, including movie
replays and audio. Wording and subtitle timings remain draft.

To install, copy the result beside the matching `.cue` or `.iso`, with
exactly the same base name and the `.lang` extension. A pack for a physical
disc goes to `/SAROO/TRANS/<product-id>_<version>.lang` instead. `.lang` is the
extension for every language; packs named `.eng`, the extension used until
2026-11-30, still load, and firmware older than that finds only `.eng`
([file name and location](docs/FORMAT.md#file-name-and-location)). See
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
compiler output, and generated `.lang` files are excluded from Git; built
packs can be distributed as release assets.

Rayearth's text batches under `games/rayearth/text/` keep each row's id,
English and notes. Their `original` field, the Japanese source line, is left
empty in this repository; import your own disc in the editor to see it.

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
