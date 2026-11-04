# Sega Rally menu translation handoff

Updated November 3, 2026. SELECT GAME English is verified in the **SAROO
emulator only**. It has not been tested on a physical Saturn. No Japanese was
seen on the other menu screens reached, but a few screens were not reached and
the save/error prompts have not been triggered.

## Verified source and screen

The supplied ZIP is:

```text
Sega Rally Championship (Japan).zip
```

Its data-track Saturn IP header identifies **GS-9047 V1.000**, dated
`19951128`, with title `SEGA RALLY CHAMPIONSHIP`. `identity.json` records the
identity, CRCs, and Track 01 hash.

- Track 01 SHA-256: `55bf88fcdd495560ea2d576b4213da9aaed23b0c08444249548fa9f9bd6b684a`.
- IP CRC32, FAD 150–165: `3e145450`.
- First read: `0RALLY.DAT`, FAD 178, 240,208 bytes, load address `0x06004000`.
- First-read CRC32: `087e094f`.
- Mounted physical disc executable `/Volumes/SEGARALLY_CHAMPIONSHIP/0RALLY.DAT`
  matched the ZIP executable byte for byte, SHA-256
  `795a792c3ca194226bad1e90a9de00b580be32d2c7a5c88991eeb5d0fae1a656`.
  The physical disc's raw header could not be read because device access was
  denied. The volume was no longer mounted at a later comparison attempt.
  Other physical-disc assets were not compared.

All 17 tracks and the CUE are cached under `build/sega-rally/disc/`. Lengths
and CRC32s of all 18 extracted files matched the ZIP directory; results are
in `build/sega-rally/extraction-check.json`. ISO inventory is in
`build/sega-rally/inventory.json`; data-track assets are in
`build/sega-rally/files/`. Original media was not modified.

The user identified Japanese **inside the Championship/Practice boxes and
along the bottom of SELECT GAME**, after entering Arcade. The supplied photo
is `IMG_1061.HEIC`; its converted local copy is
`build/sega-rally/user-screen.png`. The exact screen was reproduced in the
stock emulator at `build/sega-rally/arcade-select/shot_050.0.png`.

The earlier conclusion that the game did not need translation was wrong.
English title/main/options screens did not cover the next selection screen.
Japanese BIOS language was also tested; changing that setting does not
translate the SELECT GAME screen. The Japanese is in the game, not SAROO's UI.

## Source asset for SELECT GAME (verified)

The displayed Japanese tiles come from:

```text
build/sega-rally/files/SCRL_SLT.DAT
94,496 bytes
SHA-256 afd0b8df9b08fa2fac75e69a409cc4270de6e018a1814b11c05dd26daa1bf499
```

It is not `CGDATAAD.DAT`. Earlier work associated the tiles with `CGDATAAD.DAT`
segments 0 and 5; that association is disproved.

File format: the first `0xa0` bytes are the palette. The rest is a series of
blocks, each a big-endian u32 stored length followed by a BPE stream. Blocks
must stay at their file offsets, because a HWRAM script table references them
(source = file offset + `0x2403e00`).

| Block | File offset | Stored bytes | VRAM base | Content |
| --- | --- | --- | --- | --- |
| Championship | `0x4808` | 5025 | `0x900` | box text |
| Practice | `0x5ff4` | 4613 | `0x3cc0` | box text |
| Footer | `0xac6c` | 1946 | `0x21b80` | control instruction |

Decoded tile bytes equal captured VRAM bytes with no transform. Reproduce with
`build/sega-rally/trace/prove.py` (generated, under the ignored `build/` folder):
207 of 207 Championship tiles, 203 of 203 Practice tiles, and 99 of 99 footer
tiles match at the listed VRAM bases.

The highlight state changes the tile maps, not the tile bytes. Palette
behaviour during highlight was not captured.

`SCRL_SLT.DAT` also contains English box-text blocks at `0x7644` and `0x8d3c`.
They use different layout records and there is no English footer. What selects
them is unknown, so they are not used.

## Reviewed text

`menu.csv` contains the three source strings and compact English artwork text.

| Location | Japanese | Meaning | Current compact draft |
| --- | --- | --- | --- |
| Championship | 全ステージを勝ち抜いて / めざせワールドチャンピオン | Race through every stage and become world champion. | WIN EVERY STAGE / BE WORLD CHAMPION |
| Practice | 好きなステージを選択 / して規定回数を練習走行 | Choose a stage and practice for a set number of laps. | ANY STAGE / PRACTICE SET LAPS |
| Footer | 左右で選択→Ｃボタンで決定 | Left/Right: Select; C: Confirm. | L/R: SELECT / C: CONFIRM |

Japanese was read from the photo and matching emulator image. These are
manually reviewed drafts, not official English localization verification.

`save-prompts.json` records 18 English strings found in `PRGDATA.DAT` with
source offsets. Their presence does not establish which prompt is selected
at runtime. Those error conditions were not triggered. The initially reported
startup question was not independently identified.

## Source and tooling

All new source work is uncommitted under `games/sega-rally/`, plus
`tests/test_sega_rally_menu.py`. Pre-existing unrelated repository changes
were preserved. No editor project was changed. The latest saved editor project
found initially was the unrelated `build/rayearth-export-nov03/source.roo.json`;
live unsaved state was not read.

- `identity.json`: source identity and hashes.
- `menu.csv`: reviewed Japanese and compact English drafts.
- `menu-map.json`: verified SELECT GAME tile map for `SCRL_SLT.DAT` (block
  offsets, VRAM bases, tile layouts, and shared blank cells). Replaces the
  earlier `CGDATAAD.DAT` association. `CGDATAAD.DAT` is not edited.
- `tools/bpe.py`: decodes the game's byte-pair compression format, based on
  SH-2 routines at `0x0600f918` and `0x06015be4`. Includes a deterministic
  encoder and preservation of untouched compressed blocks.
- `tools/build_menu.py`: builds the pack. It edits `SCRL_SLT.DAT` blocks in
  place, renders the English artwork in DIN Condensed Bold with a bevel fill, and
  verifies disc identity and the source hash. Build needs
  `CROSS_COMPILE=/path/to/kangaroo/toolchain/sh-elf/bin/sh-elf-`.
- `entry.S`: a 72-byte mandatory pack entry trampoline. Restores the original
  12 bytes, purges the master SH-2 cache, and resumes. No subtitle or interrupt
  hooks.
- `tests/test_sega_rally_menu.py`: 8 tests, all passing. They cover the codec
  and the block-preservation logic. They do not prove that the correct asset is
  selected at runtime; the emulator screenshots do that.

Available local tools were verified:

```text
/path/to/kangaroo/toolchain/sh-elf/bin/sh-elf-*
/path/to/kangaroo/emu/mednafen/ssrun
/System/Library/Fonts/Supplemental/Arial Narrow Bold.ttf
/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf
```

A local copy of the headless emulator driver, modified only to select Japanese
BIOS language, is under `build/sega-rally/emulator/`. It links the existing
local Mednafen/SAROO objects. The external emulator source was not edited.
Generated files under `build/` are ignored and must be checked for existence
before resuming. No ASR or audio tools were needed.

## Pack history

**Do not install v1, v2, or v3.** v4 is the candidate to use for the first
physical Saturn test; it has not had one yet.

| Folder under `build/sega-rally/` | Outcome |
| --- | --- |
| `translated/` | Failed. First link accidentally included a default `.stack` section, producing a 40 MiB BLOB; loader rejected it. The invalid `.eng` and `entry.bin` were deleted. |
| `menu-v1/` | Failed; do not install. Edited the wrong asset (`CGDATAAD.DAT`). Loader accepted it, but the game remained black. Recompression shrank segment 0 across a sector boundary while the next payload stayed at the old offset. |
| `menu-v2/` | Failed; do not install. Edited the wrong asset (`CGDATAAD.DAT`). Added valid empty BPE blocks to keep each segment's sector count; game booted. Input timings did not reach the intended screen during that run. |
| `menu-v3/` | Failed; do not install. Edited the wrong asset (`CGDATAAD.DAT`). Used binary artwork masks so palette indices do not interpolate. Game booted, but English graphics appeared over the title and SELECT GAME remained Japanese. |
| `menu-v4/` | **Current candidate.** Edits `SCRL_SLT.DAT`. SAROO emulator verified; not hardware tested. Not installed. |

Failed-attempt evidence for v3:

- `menu-v3/Sega Rally Championship (Japan).eng`, SHA-256
  `3453ec356140ae2e7a92ceb25e45207d62dce7d523f1ef7c577e5d9337ce9ac1`.
- `menu-v3/emulator/shot_063.0.png`: English text/artifact overlay on the title.
- `menu-v3/emulator/shot_078.0.png`: English main menu reached.
- `menu-v3/emulator/shot_084.0.png`: SELECT GAME still Japanese, Practice highlighted.
- `menu-v1/test-disc/` holds a generated modified test disc with the failed v1
  graphics. It is not the original disc cache.

### Current candidate: v4

- Pack: `build/sega-rally/menu-v4/Sega Rally Championship (Japan).eng`,
  16,712 bytes, SHA-256
  `8c45b456493dd8cc3fff58448aeead372fe8800dec1092794626cca8431011c7`.
  It is generated; rebuild with `games/sega-rally/tools/build_menu.py` if
  missing.
- Edited `SCRL_SLT.DAT` SHA-256:
  `c14b2e950669ba7d2190d697ed9cde2f09ceb69083ddac8a3d91db75559a3305`.
  The file has the same size. A byte diff against the original shows 0 changed
  bytes outside the three block spans, and each block's u32 stored length is
  unchanged. 8 sectors are replaced.
- Audit: `build/sega-rally/menu-v4/audit.json`.
- Emulator, SAROO backend:
  - `menu-v4/emulator-confirm/shot_087.0.png`: Championship highlighted, WIN
    EVERY STAGE / BE WORLD CHAMPION.
  - `menu-v4/emulator-confirm/shot_090.0.png`: Practice highlighted, ANY STAGE /
    PRACTICE SET LAPS.
  - Footer reads L/R: SELECT / C: CONFIRM.
  - `menu-v4/emulator/shot_063.0.png`: title clean.
  - `menu-v4/emulator/shot_078.0.png`: main menu clean.
  - `menu-v4/emulator-race/shot_144.0.png`: race running.
  - Logs: `menu-v4/emulator.log`, `emulator-confirm.log`, `emulator-race.log`.
  - The exact command was not recorded in the logs.
- Visual limits: the English is drawn in DIN Condensed Bold with a bevel fill.
  The footer sits about 4 pixels higher than the Japanese did, and there is a
  gap between phrases. Shared blank tiles cannot be drawn on, which causes both.

## Checks performed

```sh
python3 tools/trans check 'build/sega-rally/menu-v4/Sega Rally Championship (Japan).eng' \
  'build/sega-rally/disc/Sega Rally Championship (Japan).cue'
python3 tests/test_sega_rally_menu.py
git diff --check -- games/sega-rally tests/test_sega_rally_menu.py
```

- `tools/trans check`: OK against the matching cue.
- `tests/test_sega_rally_menu.py`: 8 tests pass.
- `git diff --check`: clean.
- Byte diff of the edited `SCRL_SLT.DAT` against the original: same size, 0
  changed bytes outside the three block spans, unchanged block length fields.

## Not done

- Physical Saturn test of v4.
- Stock-backend test of v4.
- The unreached screens listed under "Other screens".
- Save and error prompts: not triggered.
- The initially reported startup question: not identified.

## Other screens

SAROO emulator sweep with the v4 pack; screenshots are under
`build/sega-rally/menu-inventory/`. No Japanese was seen on any screen reached:
main menu, Time Attack car select, AT/MT and course select, Car Settings,
Records (Championship 1 LAP and Time Attack tabs), Options with its Sound and
Key Config pages, and the Arcade Practice route through car select, course
select, and race start.

Not reached, so unknown:

- 2 Player Battle. The cursor skips it in both directions in these runs, possibly
  because only one controller is connected (inference, not tested).
- Car Settings sub-screens (entering NEW CAR or CAR A-D).
- Records tabs Arcade, Practice, and 3 LAPS.
- The Time Attack race itself, and Options > Exit.

The sweep covers menus only. Race results, game over, and continue screens were
not checked.

## Resolved research

The earlier search for the displayed tile bytes in decoded `CGDATAAD.DAT`
segments found no exact match at the assumed offsets. That search is superseded.
The captured VRAM tiles match `SCRL_SLT.DAT` exactly, as described above.
Some `CGDATAAD.DAT` segments (4, 7, 11, and most of 9) match captured VRAM
exactly. That is not evidence for SELECT GAME; the verified source is
`SCRL_SLT.DAT`.

Captured memory, for further tracing:

```text
build/sega-rally/select-vram.bin   VDP2 range dump
build/sega-rally/select-vdp1.bin   fast-map dump; do not assume a faithful VDP1 command dump
build/sega-rally/select-hiram.bin  high work RAM
build/sega-rally/select-loram.bin  low work RAM
build/sega-rally/0RALLY.dis        SH-2 disassembly at load address 0x06004000
```

The SELECT GAME boxes reconstruct from the captured VDP2 map at `0x28000` using
32-bit cells, 64 columns, character-byte address = lower 16-bit character ID
times 32, 8-bit 8×8 tile pixels. The footer reconstructs from `0x3c000` using
16-bit cells. Diagnostic renders are `map-28000.png` and `map-3c000-16.png`.
Screen coordinates have an 8-pixel vertical border offset relative to these maps.

The resource format has 16-byte big-endian descriptors at file start:
(destination, stored size, mode, reserved). Payloads start at `0x800`, each
rounded to a 2048-byte sector boundary. Mode high word 2 means BPE compression.
Decoded resources are under `build/sega-rally/cg-research/`, with
`segments.json`. Some inventory entries store destinations as integers rather
than strings. Do not blindly use `int(value, 16)` on every row.

## Remaining work

1. Physical Saturn test of v4: SELECT GAME, title, main menu, confirmation, and race start.
2. Stock-backend test of v4.
3. Check the unreached screens listed under "Other screens", plus race results
   and game over.
4. Trigger and check the save and error prompts.
5. Identify the initially reported startup question.
