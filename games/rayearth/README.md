# Magic Knight Rayearth (Japan)

**Hardware, 2026-12-04 (reported by the repository owner):** the pack in the example download (`GS-9018.lang`, listed in [release/packs.json](../../release/packs.json)) was tested on a Saturn from the real disc and from an SD-card image. Statements below that a pack is emulator-only or untested on a console predate this report.

The English here is a proof of concept, not a finished translation. The game
had an official English release by Working Designs; nothing in this repository
is taken from it. Cutscene subtitles are made this way: speech recognition
transcribes the Japanese audio, I check the transcript, the lines are
translated with the game's context in the [translation editor](#translation-editor),
and the editor's export is put into the pack by Claude. Clips where the
transcript could not be trusted are left without captions and listed in
[subtitles/](subtitles/).

The illustrated diary (Travel Memories) has English as of 2026-12-03, in an
SD-image pack and in a newer real-disc pack for both pressings
(`build/rayearth/diary/disc-multi-v1/GS-9018.lang`, emulator only, on the card
as `/SAROO/TRANS/GS-9018.lang` since 2026-12-03): see [diary/README.md](diary/README.md). The real-disc sections below
describe the packs without it; the newer pack adds one hook site, the diary
decompressor's call literal.

## Real-disc packs (2026-12-03)

One pack with a `VARS` section for both pressings (next subsection), and two
older per-pressing packs, for a Japanese disc in the Saturn's own drive:
`GS-9018 V1.007` (Redump "(4M)") and `GS-9018 V1.006` (Redump "(Genteiban)
(1M)" and "(Genteiban) (2M, 3M)", which share one data track). My own
disc is V1.006: it was read in the Mac's drive on 2026-12-03 and all 246,379
sectors of its data track equal the Redump V1.006 image. Emulator evidence
only: neither pack has been reported working on a console. I tried the
V1.007 pack with the V1.006 disc and the firmware reported a version mismatch,
which is the identity check doing its job. The V1.006 pack is described in
[its own part](#the-v1006-pack) below; the rest of this section was written
for V1.007 and its addresses are that revision's.

| | |
|---|---|
| Pack | `build/rayearth/realdisc/v3/GS-9018_V1.007.lang`, 5,930,516 bytes |
| SHA-256 | `61a7dd9524b6d8687f9288beb8cd4a9dc921250e1bd82aef762c8182ae4078ea` |
| Sections | `MTCH`, `ENTR`, `BLOB` (5,876,980 of 8,388,608 bytes), `DISC`, `EDIT`. No `FMAP` |
| On the SD card | `/SAROO/TRANS/GS-9018_V1.007.lang`, copied 2026-12-03, `cmp` identical |
| Text source | `build/rayearth/realdisc/sd-export-nov06/Rayearth-nov06.lang` (SHA-256 `98b55731…476ce4`): the editor's own export of the 2026-11-06 project `Rayearth-master-smith-workshop.roo.json`, which holds the approved terminology. It differs from the newest pack on the card's image folder (`… (4M) (3).lang`, 2026-11-05) in 666 sectors of 51 files |
| Captions | 173 rows for 31 movies, merged from `subtitles/` and `script.csv` by the movie builder |

Build, check and test (toolchain as in the root README):

```sh
python3 games/rayearth/tools/build_disc.py --image JP.cue \
  --source SD-PACK.lang --out build/rayearth/realdisc/NEW
python3 tests/test_rayearth_disc.py
python3 games/rayearth/tools/emu_disc.py --pack build/rayearth/realdisc/NEW/GS-9018_V1.007.lang \
  --cue SCRATCH/JP.cue --out build/rayearth/realdisc/NEW/emu/boot --seconds 60 -- --shot-every 5
```

`--source` is any finished SD-image text pack with the RVW2 fonts. The builder
runs `tools/trans check` and writes `audit.json` beside the pack.

### One pack for both pressings

`build/rayearth/realdisc/multi-v1/GS-9018.lang` serves V1.007 and V1.006
(2026-12-03). Emulator only; no console run has been reported for it.

| | |
|---|---|
| Pack | `build/rayearth/realdisc/multi-v1/GS-9018.lang`, 5,931,316 bytes |
| SHA-256 | `2969944812fef4c56bedd1f6c727127d5891631ab3e2c9a17a7f3c0fc29ab004` |
| Sections | `MTCH`, `ENTR`, `BLOB` (5,877,648 of 8,388,608 bytes), `DISC` (mode word 0x1970), `VARS` (2 variants, variant word 0x1974), `EDIT` |
| Variant 0 | GS-9018 V1.007: IP CRC `552e82ae`, first-read CRC `1b49ec6a` |
| Variant 1 | GS-9018 V1.006: IP CRC `ca1d3afc`, first-read CRC `a88655a6` |
| `trans check` | Accepted against Redump "(4M)" (Variant 0 of 2) and "(Genteiban) (1M)" (Variant 1 of 2). "(Genteiban) (2M, 3M)" shares the V1.006 data track but was not rechecked with this pack |

Build (the first image is variant 0):

```sh
python3 games/rayearth/tools/build_disc.py --image V1007.cue --image V1006.cue \
  --source build/rayearth/realdisc/sd-export-nov06/Rayearth-nov06.lang --out NEWDIR
```

Per image the builder checks every hook site and that each of the 298 changed
files is byte-identical to the source disc's, then reads the finished pack back
and checks the linked address table rows and the `VARS` records.

How the runtime selects: the firmware compares the disc's product, version and
IP CRC with each `VARS` record and writes the matching index to the variant
word (`disc_variant`, in `disc_hook.S`). The runtime is built with
`-DRAYEARTH_MULTI`. The builder generates `ray_multi.h` and `ray_table.c` in the
out folder from the two blocks of `movie-runtime/addresses.h`, which is still
the only place addresses are written: one row of 30 addresses per pressing.
`disc_install()` in `disc-runtime/disc.c` refuses an index outside the table,
points `ray_rev` at the row, runs the same fail-closed site checks against that
row, fills the four literals of the two assembly wrappers (`text_entry.S`,
`disc_hook.S`), then writes the hooks. `text.c` is compiled from a generated
copy (`text-multi.c`). `emu_disc.py` selects the variant from `--cue` the way
the firmware does and takes `--variant N` to force one.

A single-image build still works and has no `VARS`, but it is no longer
byte-identical to `v3`: `build/rayearth/realdisc/single-regress/GS-9018_V1.007.lang`
is 5,930,776 bytes (the site table in `disc.c` changed shape, +252 BLOB bytes)
and boots with hooks installed in the emulator. The two packs on the card were
not rebuilt.

Emulator evidence (`ssrun --backend stock`, original sectors; runs under
`build/rayearth/realdisc/multi-v1/emu/`), the same on both images:

- 62 s boot: state 1, errors 0, variant 0 on the V1.007 image and 1 on the
  V1.006 image. English captions in the opening movie and the English "New
  Game" title menu were seen in screenshots.
- 152 s new game: first dialogue box in English, diary and save screens in
  English, 128 reads, 7 matched, 4 files patched, errors 0.
- `verify_disc_ram.py`: 3 files whole English in RAM (`2NDWIN.BIN`,
  `WINMSG.BIN`, `STAGE01/ST010.MSG`), 0 Japanese; `ADV/INITIAL.BIN` not found,
  as in earlier runs.
- Wrong variant forced: state 2, refused at the first hook site (`0602d0e0` on
  the V1.007 image, `0602d1a0` on the V1.006 image), all sites left as
  original, the game keeps booting without captions. Variant 2: refused at the
  variant word (`02801974`).
- `tests/test_rayearth_disc.py` with `RAYEARTH_DISC_BUILD`: 7 tests OK on each
  image.

One room and one dialogue box only; no later stage was run.

SD card (2026-12-03): `/SAROO/TRANS/GS-9018.lang` was copied and is `cmp`
identical. `GS-9018_V1.006.lang` and `GS-9018_V1.007.lang` were left in place
unchanged. While those two files are on the card the firmware tries them
first, so `GS-9018.lang` is used only after they are renamed or removed (for
example to `.lang.off`). The card also holds firmware with `VARS` support:
`mcuapp.bin` (64,888 bytes, SHA-256
`ff52fe4efecf63fa7d0e24f017a2d42c083eb902fe5ae59a5be5d97d444eb2bf`) and
`ssfirm.bin` (SHA-256
`bd5a766d66f27bba80ea1be6335d606d0e15a8cc1cf3cb2c5b5c50467d4f0e92`), copied and
compared; the previous files are `mcuapp_before_vars.bin` and
`ssfirm_before_vars.bin`. The user's own disc is V1.006. No console run has
been reported for the new firmware or the pack. See
[MULTI_REVISION_PACKS.md](../../docs/MULTI_REVISION_PACKS.md).

### The V1.006 pack

| | |
|---|---|
| Pack | `build/rayearth/realdisc/v1006-v2/GS-9018_V1.006.lang`, 5,930,516 bytes |
| SHA-256 | `af140cc0b29a2693cd954fd5def3e5f8854c4464d35717a7c95bca126a915b61` |
| Sections | as V1.007: `MTCH`, `ENTR`, `BLOB` (5,876,980 bytes), `DISC`, `EDIT`. No `FMAP` |
| On the SD card | `/SAROO/TRANS/GS-9018_V1.006.lang`, copied 2026-12-03, `cmp` identical; `GS-9018_V1.007.lang` left beside it |
| Image used | Redump "(Genteiban) (1M)", IP header `GS-9018 V1.006`; `tools/trans check` passes on it and on "(Genteiban) (2M, 3M)", and refuses the 4M image |

```sh
python3 games/rayearth/tools/build_disc.py --image V1006.cue \
  --source-image V1007.cue --source SD-PACK.lang --out build/rayearth/realdisc/NEW
```

`--source-image` is the V1.007 disc the SD text pack was built for. The
builder compiles the runtime with `-DRAYEARTH_V1006`, checks every hook site
in the V1.006 program, and stops if any changed file is not byte-identical on
the two discs.

What differs between the pressings:

- The file table is the same: every name, first FAD and size. 17 files differ:
  the first-read program `0` (519,380 bytes differ; it is the same code at
  shifted addresses) and the overlays `OL00.BIN` to `OL15.BIN`. One byte of
  the IP header differs, the version digit.
- All 298 files the pack changes (295 message files, `2NDWIN.BIN`,
  `ADV/INITIAL.BIN`, `ADV/LOADETC.BIN`) are byte-identical on the two discs.
  The builder compares each one, so the difference table is made against the
  V1.006 files and comes out the same as V1.007's, and the English text build
  applies unchanged: same fonts, same message bytes, same 44,828 runs.
- No address is shared. Each one was found again in the V1.006 program by
  matching code (`build/rayearth/realdisc/research/map_rev.py`), then each
  routine was compared word for word with its V1.007 twin (`cmp_rev.py`);
  only literals that moved with the code differ. Game code near the movie loop
  sits 192 bytes lower, the message renderer 104, the SGL/SBL libraries and
  their data 108, the game's buffered file layer 16. Both sets of addresses
  are in `movie-runtime/addresses.h`. `text.c` keeps its V1.007 literals for
  the host test, and the builder compiles a copy with the seven V1.006
  addresses exchanged (`text-V1.006.c` in the output folder).
- The 16 checked sites hold the same original bytes in both programs, apart
  from the four movie literals, which name each revision's own routines. In
  V1.006 the six written ones are the movie literals at `0x0602d0e0`,
  `0x0602d218`, `0x0602d230`, `0x0602d23c`, the renderer entry at
  `0x0603bdcc`, and `GFS_Fread` at `0x060accb4`.

Seen in the emulator with the V1.006 image (stock CD block, original sectors,
runs under `build/rayearth/realdisc/v1006-v1/emu/`; that build's pack is
byte-identical to `v1006-v2`):

- Opening movie with English captions, English title menu (`New Game`), the
  intro movie caption after New Game.
- First room: door dialogue, in-game menu help and the Save Data screens in
  English; a save written to cartridge memory. In RAM, `2NDWIN.BIN`,
  `WINMSG.BIN` and `STAGE01/ST010.MSG` are byte-identical to the English files.
- Continue from that save on a fresh boot: English `Continue`/`New Game`,
  English Load Data screen, about 16 s of black after choosing the journal,
  then play resumes and stays live for the 66 s watched afterwards. 127 reads,
  8 on changed files, 5 distinct files, error count 0, all six hooks in place
  at the end.
- Firmware backend (`fw-backend/boot45`): the emulated firmware loads the
  pack and patches the entry at FAD 313; the stub installs.

Fewer scenes were run than for V1.007: one dialogue box, one room.

### What had to change, and whether it fits

The SD pack replaces 10,846 sectors in 299 files: 295 message files,
`2NDWIN.BIN`, `ADV/INITIAL.BIN`, `ADV/LOADETC.BIN`, and 12 bytes of the
first-read program. No English file is larger than its original; the builder
stops if one ever is, or if the source pack carries `XTND`.

| Measure | Bytes |
|---|---|
| Whole changed files | 22,369,660 |
| The same, zlib level 9 per file (measured on the 5 November pack) | 11,270,813 |
| Bytes that differ from the Japanese files | 4,226,341 |
| As difference runs, gaps under 8 bytes merged: 44,828 runs | 5,344,923 |
| Difference table in the BLOB (runs, 8-byte run headers, file index) | 5,710,708 |

About five sixths of the differing bytes are in the per-file fonts. Stored as
plain difference runs the set fits the 8 MiB BLOB with 2.5 MB to spare, so
nothing is compressed and the runtime needs no work buffer.

### How it works

- The disc has one copy of the SBL file library. Both blocking load paths end
  in `GFS_Fread` at `0x060acd20`: `GFS_Load` (the game's `load(name, dest)` at
  `0x06005e0c`) and the game's buffered reader (`0x06005e2c` open,
  `0x06005f54` read). The pack replaces the first six instructions of
  `GFS_Fread` with a jump to `disc-runtime/disc_hook.S`, which calls
  `GFS_Tell`, runs the original and then calls `disc_after_read()` in
  `disc-runtime/disc.c`. That function finds the file by its first FAD and
  size in the library's handle and writes the English bytes for the range
  just read. Reads of any size and offset work; a file not in the table is
  left alone.
- The dialogue renderer is the same `movie-runtime/text.c`. The SD packs
  reach it through a replaced sector of the program; here the stub writes that
  12-byte jump at `0x0603be34` in RAM.
- Movie captions use the existing four call-literal hooks in
  `movie-runtime/movie.c` and the game's own clock.
- Before writing anything the stub compares 16 sites (the six it writes, the
  code it returns into, `GFS_Tell`, `GFS_Load`'s call, and the two message
  interpreter callers the renderer recognises). One mismatch and nothing is
  written: the game runs in Japanese with no captions, and `disc_status`
  records the address.
- The program is not reloaded as far as was found: the `OLxx.BIN` overlays
  load at `0x060d0000`, the first byte after the first-read program, and the
  hook sites still held the pack's jumps after New Game into play and after
  Continue into play. Later stages were not run.
- `GFS_NwFread` (`0x060ace50`) has two other callers, a one-sector stream read
  and the movie library. They are not hooked and read no changed file.
- The `DISC` mode word is `disc_mode`; the runtime behaves the same for 0 and 1,
  so the pack also runs from an SD image (with no sectors replaced).

### Seen in the emulator (pack v3, Mednafen through `ssrun`)

Stock CD block, original sectors, BLOB and entry jump injected by
`tools/emu_disc.py` (runs under `build/rayearth/realdisc/v3/emu/`):

- Opening movie with English captions; the intro movie after New Game with
  captions.
- Title menu in English (`Continue`, `New Game`); the same boot without the
  pack shows the Japanese labels.
- New Game into Tokyo Tower; six different dialogue and sign boxes across the
  first room, the main deck and the elevator hall, all English, two-line ones
  wrapped at a word boundary, none with Japanese or broken glyphs (runs `J1`,
  `K4`, `K8`, `K14`, `K17`); the in-game menu help text and the Save Data
  screens in English.
- Continue with a save in cartridge memory: about 2 s of black, the English
  Load Data screen, then about 18 s of black after choosing the journal, then
  the game resumes in the room and stays live for the 120 s watched. The same
  sequence without the pack is black for about 16 s at that point. With no
  save at all the title menu offers only New Game.
- RAM compared with the SD pack's files (`tools/verify_disc_ram.py`):
  `ADV/LOADETC.BIN` at the load screen, and `2NDWIN.BIN`, `WINMSG.BIN` and
  `STAGE01/ST010.MSG` in play, are byte-identical to the English files.
  Runtime error count 0 in every run.

Firmware backend (`ssrun --backend saroo --pack`): the emulated firmware
accepts the pack, patches the entry, and the stub installs its hooks. No
sectors are replaced there either.

Host: `tests/test_rayearth_disc.py` compiles `disc.c` for the host and rebuilds
every one of the 298 files from the Japanese one with the shipped table, as one
read and as 4-sector reads.

### Not tested, and what stays Japanese

- No console run of either pack has been reported as working. I own
  the V1.006 disc; the V1.007 pack was tried with it and refused for the
  version, as it should be. An earlier line here wrongly said I did not own this disc.
- Only five of the 298 files were read in play (the four above and
  `ADV/INITIAL.BIN`); the rest are covered by the host rebuild only. No stage
  after the first room, no battle, no shop, no ending.
- The Continue black-screen report in
  [the open bug](../../docs/RAYEARTH_CONTINUE_BLACK_SCREEN.md) was made on a
  console with an SD-image pack. It was not reproduced or explained here; the
  observation above is for this pack in the emulator only.
- Japanese by design of the text build, not of this route: the title logo,
  text drawn into movie frames, the 11 movies with no caption rows, the
  credits in `ENDING/STAFF.BIN`, about 1,268 unauthored message rows, and part
  of the in-game Save Data target label (`本体RAM` beside `Cartridge RAM`).

Current combined-pack device report: video subtitles work, but pressing
**Continue** leads to a black screen that persisted for several minutes.
This is user-reported evidence, not an agent reproduction or a confirmed root
cause. The combined game-text pack is not verified playable past Continue.
See [the open bug and reproduction handoff](../../docs/RAYEARTH_CONTINUE_BLACK_SCREEN.md).

The movie-loop build targets the Japanese 4M revision `GS-9018 V1.007`.
It overlays draft English captions on `GAME_00.CPK`, using the original
Japanese movie and audio. The installed pack was verified on a physical
Saturn with clean audio and correct white text/black shadows on replays.
The separate [game-text checkpoints](text/README.md) combine the opening
subtitles with translated menus and dialogue. Movie runtime coverage is
currently limited to `GAME_00.CPK`.

## Build and install

The game has three kinds of pack:

| Pack | Runs with | Builder | Tested on |
|---|---|---|---|
| Movie subtitles | SD-card image, `GS-9018 V1.007` | `games/rayearth/movie-runtime/build.py` | Physical Saturn |
| Game text and movie subtitles | SD-card image, `GS-9018 V1.007` | The editor's **Export .lang** | Emulator; an [open console report](../../docs/RAYEARTH_CONTINUE_BLACK_SCREEN.md) of a black screen after Continue |
| Real disc: text, captions, menu graphics and the illustrated diary | Original disc, `GS-9018 V1.007` and `V1.006` in one file | `games/rayearth/tools/build_disc.py` | Emulator only |

This section builds the movie subtitle pack. The real-disc pack is described
above and the diary in [diary/README.md](diary/README.md).

Requires Python 3.11 or newer and the SH-2 toolchain
([root README](../../README.md#toolchain)). No firmware checkout is needed.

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
section, like this game's `GS-9018.lang`. A matching version-named file is
tried first and wins ([one pack per game](../../docs/MULTI_REVISION_PACKS.md)). `.lang` is the
extension for every language. Until 2026-11-30 it was `.eng`: current
Kangaroo finds only `.lang`, and firmware older than that finds only `.eng`,
so rename the file to match the firmware
([file name and location](../../docs/FORMAT.md#file-name-and-location)).

The production build hooks the movie open, start, status, and destroy calls.
It uses the game's existing clock and draws at most once per frame, without
an added VBlank hook or MCU cue polling. It also follows the active palette
format across title-screen replays. Do not use the legacy `manifest.toml`
as the production build: it is retained for the earlier VBlank/cue experiment
that caused audio stutter on hardware.

Subtitle overlay on the stock Japanese game:
<img width="330" height="240" alt="mkr-sub" src="https://github.com/user-attachments/assets/32db4c08-ef03-4125-9bb2-58856380823b" />

## Translation editor

The offline editor in `tools/` was built for this game and has only been used
on it. Its disc importer reads any ISO9660 Saturn image, but decoding and
rebuilding game text works only for `GS-9018 V1.007`, and **Export .lang**
needs a subtitle pack built on the shared `runtime/`, whose renderer assumes
this game's movie layout. Other games in this repository were translated
with their own scripts instead.

Launch it from the repository root with Python 3.11+:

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
for this game's `GS-9018 V1.007` format.
Discovered cue numbers are editing identifiers until mapped to runtime cues.

### Game text and combined packs

For `GS-9018 V1.007`, **Import game** decodes the message
records into a **Game text** workspace with source glyphs, tentative OCR
Japanese, editable transcription, English, notes, search, filters, and paging.
Text rows live in the `.roo.json` project alongside movie tracks. Save/Open,
Undo, `roo-text` JSON import/export, and CSV review are supported. Other games
need a matching decoder or an imported `roo-text` dataset. See
[the game text handoff](../../docs/TEXT_EDITOR.md) for data format and review status.

When the project retains its matching game image and compatible runtime pack,
**Export .lang** rebuilds the authored message files and combines them with
movie subtitles in one version 2 FMAP pack for the SD-card image. Most of the
game's 37,298 message lines now have draft English; the
[text README](text/README.md) gives the coverage and review
state. Firmware without v2 FMAP support rejects such a pack and boots the
original game. Source control bytes, untranslated Japanese bitmaps, bytes
after the glyph region, and file allocation are preserved. English is
normalized to the available Latin font at pack export. An exported pack is
also the text source for the real-disc pack (above).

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
`python3 tools/translation_csv_gui.py`. Its build workflow still requires the SH-2 toolchain and a matching local disc image.

## Translation and research

Movie captions are in `subtitles/GAME_NN.csv`, one file per movie, and in
`script.csv`. Each row has start/end frames at the 60 Hz game clock and
English text; `|` separates two displayed lines. Keep each line within 28
ASCII characters and each caption within 63 bytes, as the builder enforces.
Game text rows are in `text/`; see [text/README.md](text/README.md).

`script.csv` now contains 11 reviewed opening-song captions with Japanese
source text, revised English, and phrase timing at the nominal 60 Hz game
clock. Two source phrases remain tentative and are marked in the notes. This
review used local speech recognition against the supplied game audio; it is
not an official lyric transcript or a hardware validation of the new timings.

Follow [the translation workflow](../../docs/TRANSLATION_WORKFLOW.md) for new
sessions. Generated review audio, raw recognition, previews, packs, and
projects belong under `build/`; back up prior reviewed sources before changes.

The game contains 42 `CINEPAK/GAME_*.CPK` files. The production build selects
only `GAME_00.CPK`; supporting others requires a movie-to-script mapping and
timing/graphics tests for each movie.

`games/rayearth/tools/rayearth_messages.py JP.cue US.cue --file WINMSG.BIN`
pairs the Japanese and US message tables by index and emits CSV. Japanese
strings are raw glyph codes. `WINMSG.BIN` has 138 entries in both releases;
`CLEFMES.BIN` has 109 versus 110 and needs manual alignment. US text is read
from a supplied local image and is not bundled here.

Each Japanese message file carries its own font. A big-endian u32 at offset 4
gives the glyph offset, and glyphs are 128 bytes each (16x16, 4bpp). Code
`0x21+i` selects glyph `i`, and `1c xx` selects glyph `223+xx`.

`games/rayearth/tools/winmsg_english.py --jp JP.cue --us US.cue --out DIR`
rebuilds `WINMSG.BIN` with English in records 0-54 and writes an IPS for
`tools/trans import-ips`. Records 55 and up stay Japanese. The in-game help box
showed this English in Mednafen; it has not been tested on hardware. The tool
lists lines longer than the box's roughly 17 tiles.

See [RENDERING.md](RENDERING.md) for graphics details and the legacy rendering
path, and [AUDIO_STUTTER_HANDOFF.md](AUDIO_STUTTER_HANDOFF.md) for the
investigation, tested pack hashes, and hardware results.
