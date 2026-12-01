# Magic Knight Rayearth (Japan)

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

With Python 3.11+ and the SH-2 tools configured as described in the root
README, run from the repository root:

```sh
python3 games/rayearth/movie-runtime/build.py \
  --image '/path/to/Magic Knight Rayearth (Japan) (4M).cue' \
  --out build/rayearth
tools/trans check build/rayearth/rayearth-movie.lang \
  '/path/to/Magic Knight Rayearth (Japan) (4M).cue'
```

Copy `build/rayearth/rayearth-movie.lang` to the game folder on the SD card
and rename it to match the disc image's base name:

```text
Magic Knight Rayearth (Japan) (4M).cue
Magic Knight Rayearth (Japan) (4M).eng
```

Keep a backup of an existing pack and safely eject the card after copying.
The loader verifies the game identity and checksums before activating a pack.

The production build hooks the movie open, start, status, and destroy calls.
It uses the game's existing clock and draws at most once per frame, without
an added VBlank hook or MCU cue polling. It also follows the active palette
format across title-screen replays. Do not use the legacy `manifest.toml`
as the production build: it is retained for the earlier VBlank/cue experiment
that caused audio stutter on hardware.

## Translation and research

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
