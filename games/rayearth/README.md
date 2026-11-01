# Magic Knight Rayearth (Japan)

The movie-loop build targets the Japanese 4M revision `GS-9018 V1.007`.
It overlays draft English captions on `GAME_00.CPK`, using the original
Japanese movie and audio. The installed pack was verified on a physical
Saturn with clean audio and correct white text/black shadows on replays.
In-game dialogue and other movies are not translated yet.

## Build and install

With Python 3.11+ and the SH-2 tools configured as described in the root
README, run from the repository root:

```sh
python3 games/rayearth/movie-runtime/build.py \
  --image '/path/to/Magic Knight Rayearth (Japan) (4M).cue' \
  --out build/rayearth
tools/trans check build/rayearth/rayearth-movie.eng \
  '/path/to/Magic Knight Rayearth (Japan) (4M).cue'
```

Copy `build/rayearth/rayearth-movie.eng` to the game folder on the SD card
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

`script.csv` contains estimated frame ranges and an original English
paraphrase of the opening song. It needs an editorial and listening pass
against the Japanese audio. The paraphrase was informed by
[this English translation](https://lyricstranslate.com/en/magic-knight-rayeart-yuzurenai-negai-english).

The game contains 42 `CINEPAK/GAME_*.CPK` files. The production build selects
only `GAME_00.CPK`; supporting others requires a movie-to-script mapping and
timing/graphics tests for each movie.

`games/rayearth/tools/rayearth_messages.py JP.cue US.cue --file WINMSG.BIN`
pairs the Japanese and US message tables by index and emits CSV. Japanese
strings are raw glyph codes because their font mapping is not decoded yet.
`WINMSG.BIN` has 138 entries in both releases; `CLEFMES.BIN` has 109 versus
110 and needs manual alignment. US text is read from a supplied local image
and is not bundled here.

See [RENDERING.md](RENDERING.md) for graphics details and the legacy rendering
path, and [AUDIO_STUTTER_HANDOFF.md](AUDIO_STUTTER_HANDOFF.md) for the
investigation, tested pack hashes, and hardware results.
