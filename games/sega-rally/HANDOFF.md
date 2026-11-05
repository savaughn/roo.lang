# Sega Rally menu translation handoff

Updated November 4, 2026. The cumulative **v6** pack translates SELECT GAME,
the no-save startup warning, and its 80-block capacity notice, verified in the
**SAROO emulator only**. No physical Saturn test or installation of v5 or v6
was performed.
v4 has now worked on a physical Saturn from the SD image (user report, 2026-11-04).


## Current candidate: v6 80-block capacity notice (November 4)

Resume from `build/sega-rally/menu-v6/Sega Rally Championship (Japan).eng`.
This cumulative candidate translates the 80-free-block notice reached after
choosing NO on the no-save warning. The source rows are in
`games/sega-rally/save-warning.csv`; the pre-v6 source, map, and docs were backed
up under `build/sega-rally/menu-v6/session-backup/`.

- Pack: **66,248 bytes**, SHA-256
  `6f61e912b989ff53fc4cf4868995dcade6874b5fcf1c5999dd1c61e8f89d7d67`.
- The notice reads: `SAVING RECORDS FOR THIS GAME NEEDS` / `80 FREE BLOCKS.` /
  `USE THE SATURN MEMORY MANAGER TO ERASE` / `OTHER GAMES' RECORDS` /
  `OR COPY THEM TO` / `CARTRIDGE RAM.` The two phrases beginning `OTHER` and `OR` share the fourth
  display row, split around shared shadow tile 308; `CARTRIDGE RAM.` is the fifth row. Shared blank tile 37 was
  excluded from writes.
- `BACKUP.DAT`'s BPE payload begins at `0x800`: stored length 47,161 bytes,
  decoded length 112,128 bytes, loaded at VRAM `+0x40`. The source proof found
  276 new capacity-screen cells using
  `python3 games/sega-rally/tools/prove_save_warning.py --screen capacity`
  with `build/sega-rally/capacity-research/source-proof/vram.bin`.
- Audit: `build/sega-rally/menu-v6/audit.json`. It records unchanged bytes
  outside the BPE block and unchanged nontext tiles. The v5 runtime sections,
  `SCRL_SLT.DAT`, and no-save warning/choice artwork are unchanged.
- Checks passed: matching-disc pack check; nine focused codec tests; prior
  160-cell warning proof; 276-cell capacity proof; unchanged v5 runtime, SELECT
  GAME file, and warning/choice tiles; unchanged maps and bytes outside the BPE
  stream. A second build in `menu-v6/rebuild-check/` is byte-identical.
- **SAROO No branch:** `menu-v6/emulator-no/shot_066.0.png` shows the English
  warning with YES highlighted; `shot_069.0.png` shows NO highlighted; C at 70
  confirms No. `shot_072.0.png` shows all five lines of the English capacity
  notice, with no clipping or Japanese body text. It remains visible at 84.
  Exact command and log are `command.txt` and `run.log` in that folder.
- **SAROO Yes regression:** `menu-v6/emulator-yes/shot_060.0.png` title;
  `shot_066.0.png` English warning with YES highlighted; Start at 68 accepts;
  main menu at 73, SELECT GAME at 80, car select at 83, race intro at 88 and
  gameplay/HUD at 104 and 110. Exact command, log and screenshot notes are
  `run-command.txt`, `run.log` and `observations.md` in that folder.
- Original notice capture and exact source-capture command are under
  `build/sega-rally/capacity-research/source-proof/`. All source-image and
  revision checks remain GS-9047 V1.000, as recorded below.
- A few faint dark shadow pixels remain outside the shortened English text:
  shared tile 308 was preserved. No layout/palette/save logic changed.
- No v6 hardware test or installation, editor synchronization, commit, or push
  has been performed. Preserve the existing user-reported v4 physical-Saturn
  success. Other recovery prompts and unreached menus remain untranslated or
  unverified.


Re-run the capacity source proof with the original source and captured VRAM:

```sh
python3 games/sega-rally/tools/prove_save_warning.py \
  --source build/sega-rally/files/BACKUP.DAT \
  --vram build/sega-rally/capacity-research/source-proof/vram.bin --screen capacity
```

The old v5 section below is historical; its 80-block notice task is now resolved.
Next: hardware-test this exact v6 pack; other recovery/error body text and the
previously unreached screens remain outside this change. No stock-backend test
was performed. The editor remains untouched; the unrelated saved Rayearth
project was not changed. Original media, v4/v5 artifacts and unrelated work
were preserved.

## Previous candidate: v5 save warning (November 4)

Resume from `build/sega-rally/menu-v5/Sega Rally Championship (Japan).eng`.
The v4 sections below are retained as historical evidence; v5 is cumulative.
No commit or push was made. The pre-existing uncommitted handoff explanation
under "Why it was not working, and the fix" was preserved.

- Pack: **51,800 bytes**, SHA-256
  `c4b814538d0fd2666f228d0741d916420f666ed4f01c337d7d6efb765bbb8f0a`.
- Exact disc: **GS-9047 V1.000**, same original cached CUE and Track 01 hash
  listed below. Original media and earlier packs were preserved.
- Audit and build log: `menu-v5/audit.json` and `menu-v5/build.log` under
  `build/sega-rally/`. The audit records both source/edited asset hashes.
- Reviewed source: `games/sega-rally/save-warning.csv` and
  `save-warning-map.json`; no ASR or official localization check was used.
- Displayed English: `IF YOU START NOW, RECORDS` / `CANNOT BE SAVED.` /
  `START GAME ANYWAY?` / `YES` / `NO`.
- `SCRL_SLT.DAT` is byte-identical to the working v4 replacement.
  MTCH, ENTR and BLOB sections are also byte-identical to v4.
  FILE now replaces sectors from **both** SCRL_SLT.DAT and BACKUP.DAT.
- Sources and the prior handoff were backed up in `menu-v5/session-backup/`.
  No Sega Rally editor project was found or changed. The freshest saved
  project found was unrelated `build/rayearth-export-nov03/source.roo.json`;
  live unsaved editor state was not inspected or modified.

### Reproducing and proving the warning

The warning appears after Start when internal backup memory has insufficient
free space. A valid full-memory fixture reproduced the user's exact photo;
this is now emulator evidence, not merely the earlier backup-state inference.
The fixture is local to `prompt-research/source-proof/.mednafen/sav/` and
contains one synthetic `ROO-TEST001` save using blocks 2–511 of a 32 KiB
internal RAM image (64-byte blocks, chained per the Saturn format). No user's
save was edited. Cartridge is `none`. A zero-filled fixture instead reaches
the distinct unformatted-RAM recovery prompt; that flow is not the same screen.

The actual Japanese is artwork in **BACKUP.DAT**, not the English ASCII
warning found earlier at PRGDATA.DAT offset 0xe442. BACKUP.DAT's resource
payload starts at file offset 0x800 with a u32-length BPE stream:

- Compressed stored length: 47,161 bytes; decoded: 112,128 bytes.
- Decoded tile bytes load at VDP2 VRAM **+0x40**. There is no direct original
  file offset = decoded offset mapping through the compression.
- Every one of the **160 character cells** in the warning, question and choices
  matches the decoded source bytes; their character IDs also match the source
  map records. Source row offsets and layouts are in `save-warning-map.json`.
- `prompt-research/source-proof/shot_066.0.png` and `vram.bin` capture the exact
  original warning with Yes selected. `prompt-research/no-proof/shot_070.0.png`
  and `vram.bin` capture No selected. Highlighting changes palette bits while
  keeping the same choice tiles.
- Source proof can be rerun with the checked-in script below. The proof was
  established before the builder was changed.

Only the specified text tiles are redrawn. BACKUP.DAT keeps its size, its u32
stored length and all bytes outside that BPE stream, including maps, unchanged.
All nontext decoded tiles remain identical. Shared blank tile 37 and shared
dark-shadow tile 111 are excluded from writes. The latter leaves a faint dark
mark to the right of the shortened first line; no shared art was erased.
One original untouched BPE sub-block has a measured stack requirement of 33;
`normalize_depth=True` safely re-encodes that block without changing its decoded
bytes. New encoded blocks use the encoder's 16-symbol bound; the full output
stream's measured maximum is 10. Other untouched compressed blocks are retained.

### v5 validation and actual test status

All commands ran successfully:

```sh
python3 games/sega-rally/tools/prove_save_warning.py \
  --source build/sega-rally/files/BACKUP.DAT \
  --vram build/sega-rally/prompt-research/source-proof/vram.bin \
  --alternate-vram build/sega-rally/prompt-research/no-proof/vram.bin
python3 tools/trans check 'build/sega-rally/menu-v5/Sega Rally Championship (Japan).eng' \
  'build/sega-rally/disc/Sega Rally Championship (Japan).cue'
python3 tests/test_sega_rally_menu.py
git diff --check -- games/sega-rally tests/test_sega_rally_menu.py
```

- Source proof: 160 cells match original map character IDs and decoded bytes.
- Disc/pack check: OK. Nine focused tests pass, including normalization of a
  deep original BPE block while preserving decoded data and stored span.
- A second build in `menu-v5/rebuild-check/` reproduced the pack byte for byte
  from the final saved production sources.
- Independent byte checks: SELECT GAME asset and non-FILE pack sections equal
  v4; BACKUP.DAT has no changes outside its BPE stream or outside designated
  text tiles after decoding.
- **SAROO emulator, Yes branch:** `menu-v5/emulator-yes/shot_066.0.png` shows
  English warning and highlighted YES; Start at 68 accepts it. Title is clean
  at 60, main menu at 73, SELECT GAME at 80, car select at 83, race intro at 88,
  race countdown at 104 and active race at 110. `run-command.txt`, `run.log`,
  `observations.md` and `montage.png` record the run. The command runs with
  that directory as CWD (`--out .`). White transition captures at 70, 78 and
  96 are not evidence of text or a failure.
- **SAROO emulator, No branch:** `menu-v5/emulator-no/shot_066.0.png` shows
  English warning with YES highlighted; `shot_069.0.png` shows NO highlighted
  after Right at 68. C at 70 confirms No. `shot_072.0.png` then shows the
  Japanese 80-block capacity notice; it remains at 86. Exact command and log
  are `command.txt` and `run.log` in that folder.
- No physical Saturn test, installation or stock-backend test of v5 occurred.
  No subtitle editor synchronization was requested or performed.

### Remaining Japanese and next action

The No result is still Japanese (`menu-v5/emulator-no/shot_072.0.png`):

> このゲームの記録を保存するためには80の空き容量が必要です。
> セガサターン本体の保存データ管理画面で他のゲームの記録を消すか、
> カートリッジRAMにコピーするかして下さい。

Meaning: Saving records requires 80 free blocks. Use the Saturn's saved-data
manager to erase other games' records or copy them to cartridge RAM. The
matching built-in English text is PRGDATA.DAT offset 0xe4ac, but its displayed
Japanese artwork has not yet been mapped/proven for patching.

The zero-filled fixture also reaches the Japanese erase-all-records recovery
question and its success notice, captured under `prompt-research/unformatted/`.
Only shared YES/NO artwork is translated there by v5; their body text remains
Japanese. Other save/error conditions, the prior unreached menus, race results,
game over and continue remain unverified in v5. Tile reuse can make shared
warning fragments English in other save messages; those complete screens have
not been reviewed. The 80-block notice was subsequently translated and verified
in v6 above. A real Saturn test of v6 remains outstanding. Do not use v1–v3.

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

## Why it was not working, and the fix

**Root cause: v1-v3 edited the wrong file.** The SELECT GAME text is loaded from
`SCRL_SLT.DAT`, but the builder patched `CGDATAAD.DAT` segments 0 and 5. Those
segments were chosen because their destination range overlapped the VRAM
addresses of the Japanese tiles, not because their bytes matched. They hold
unrelated title and attract art. That explains both v3 symptoms: English
garbage over the title, and an unchanged SELECT GAME screen.

Passing checks hid the error. `tools/trans check`, the codec tests, and the
sector comparisons confirm a pack is well formed; none of them can show that it
edits the asset on screen. Only the screenshots could, and they disproved it.

The earlier byte search also could not find the source, because it covered only
the decoded CG/MD assets. `SCRL_SLT.DAT` does not use their descriptor format. It
is a palette followed by separate length-prefixed BPE blocks, so each block has
to be decoded on its own.

**How the source was proven.** Each `SCRL_SLT.DAT` block was decoded and compared
with captured VRAM byte for byte (`build/sega-rally/trace/prove.py`). A
frame-level VRAM watch in a local emulator copy (`trace/ssrun-trace`) then showed
the tiles appearing while the PC was inside the BPE decoder at `0x06015be4`.

**The fix (v4):**

- Retarget `menu-map.json` and `tools/build_menu.py` to the three `SCRL_SLT.DAT`
  blocks listed below. `CGDATAAD.DAT` is no longer in the pack.
- Redraw only the text tiles. Logo and checker art tiles and the maps are unchanged.
- Keep every block at its file offset with its original u32 stored length, since
  the HWRAM script table addresses blocks by offset. Recompressed blocks are padded
  to the exact size with valid empty BPE blocks, and the build fails if one
  does not fit.
- Cap BPE expansion depth at 16, because the decoder keeps pending symbols in a
  32-byte stack.
- Leave shared blank tiles alone and fail the build if English ink would land on
  them. This is why the footer sits higher and has a gap between its phrases.

**Separate earlier failure.** The v1 black screen was a different bug: recompression
shrank a `CGDATAAD.DAT` segment across a sector boundary while the next payload
stayed at its old offset. Empty-block padding fixed that in v2, and v4 uses the
same technique.

**For the next screen:** prove byte correspondence between the on-screen tiles and
a source before changing the builder. A matching destination address is not
evidence, and structural checks cannot replace a screenshot of the target screen.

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

Source work is under `games/sega-rally/`, plus `tests/test_sega_rally_menu.py`,
committed as `08a0459` on branch `sega-rally-menu-and-rayearth-tools` (not pushed,
not merged to `main`). No editor project was changed. The latest saved editor project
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

**Do not install v1, v2, or v3.** v4 has worked on a physical Saturn from the
SD image (user report, 2026-11-04). The report gave no per-screen detail.

| Folder under `build/sega-rally/` | Outcome |
| --- | --- |
| `translated/` | Failed. First link accidentally included a default `.stack` section, producing a 40 MiB BLOB; loader rejected it. The invalid `.eng` and `entry.bin` were deleted. |
| `menu-v1/` | Failed; do not install. Edited the wrong asset (`CGDATAAD.DAT`). Loader accepted it, but the game remained black. Recompression shrank segment 0 across a sector boundary while the next payload stayed at the old offset. |
| `menu-v2/` | Failed; do not install. Edited the wrong asset (`CGDATAAD.DAT`). Added valid empty BPE blocks to keep each segment's sector count; game booted. Input timings did not reach the intended screen during that run. |
| `menu-v3/` | Failed; do not install. Edited the wrong asset (`CGDATAAD.DAT`). Used binary artwork masks so palette indices do not interpolate. Game booted, but English graphics appeared over the title and SELECT GAME remained Japanese. |
| `menu-v4/` | **Current candidate.** Edits `SCRL_SLT.DAT`. SAROO emulator verified. Physical Saturn: worked from the SD image (user report, 2026-11-04). |

Failed-attempt evidence for v3:

- `menu-v3/Sega Rally Championship (Japan).eng`, SHA-256
  `3453ec356140ae2e7a92ceb25e45207d62dce7d523f1ef7c577e5d9337ce9ac1`.
- `menu-v3/emulator/shot_063.0.png`: English text/artifact overlay on the title.
- `menu-v3/emulator/shot_078.0.png`: English main menu reached.
- `menu-v3/emulator/shot_084.0.png`: SELECT GAME still Japanese, Practice highlighted.
- `menu-v1/test-disc/` holds a generated modified test disc with the failed v1
  graphics. It is not the original disc cache.

### Current candidate: v4

- Physical Saturn: v4 worked from the SD image (user report, 2026-11-04). The
  report gave no per-screen detail, so no per-screen results are recorded.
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

- Per-screen physical Saturn check of v4. Booting from the SD image is done.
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

## Physical disc

Firmware (saroo-macos, `firmware/REAL_DISC_PACKS.md`, uncommitted): Kangaroo
can now apply a pack when booting the physical disc. Results on a JP console
with the GS-9047 disc, 2026-11-04: the hook boot logged `stages 0f`, first-read
CRC `087e094f`, `pack 00`; the game reached attract with no noticeable
slowdown. On that path BLOB is copied to `0x02800000` and the entry jump is
written in RAM after the first read. FILE/FMAP sectors and the CUES word do not
apply, so v4's SELECT GAME stays Japanese from a disc.

A pack needs a `DISC` section to be applied to a disc:
`tools/trans add-disc <in> <out> [--word-offset N]`, or the manifest key
`disc_word_offset`. Value 0xffffffff means no mode word.
`build/sega-rally/menu-disc-v1/` is v4 with `DISC` added, and that is what is
now on the user's SD card beside the image, with the old file kept there as
`.eng.nodisc`. Lookup order: `/SAROO/TRANS/<id>_<version>.eng`, then the `.eng`
beside any image.

Route for English from the disc: pointer patch, working in the SAROO emulator,
not tested on hardware. `games/sega-rally/tools/build_disc.py` and `disc_entry.S`
build `build/sega-rally/menu-disc-v1/Sega Rally Championship (Japan).eng`: 11,924
bytes, SHA-1 `ac79e45255a5d946fed2133e58ac18c0b011f21f`, BLOB 11,796 bytes (120
stub, 72 table, 11,604 English blocks from `menu-v4/SCRL_SLT.DAT`), sections
MTCH, ENTR, BLOB, DISC=0xffffffff, no FILE. The stub restores the entry bytes,
checks all five originals, writes the new source pointers only if all match, and
purges the master cache. The originals occur only at the five listed addresses
in `0RALLY.DAT`.

The pointers are rebased at run time. `add r13,r4` at `0x06022f8e`, with
r13=`0xFDE40200`, turns `0x02408608` into `0x00248808`, so the decoder doesn't
read the `0x024xxxxx` window in this run. `SCRL_SLT.DAT` was found in low work
RAM at `0x00244000`. The first build stored plain BLOB addresses and SELECT GAME
went black at 63 s. The table now stores BLOB address minus delta (`--delta`,
default `0xfde40200`), for example `0x049bfec0` reads `0x028000c0`.

Emulator result, original disc image, no sectors replaced
(`menu-disc-v1/emu3/shot_087.0.png`, `shot_090.0.png`, `emu4/montage.png`):
SELECT GAME shows WIN EVERY STAGE / BE WORLD CHAMPION, ANY STAGE / PRACTICE SET
LAPS, and L/R: SELECT / C: CONFIRM; `shot_090` is CAR SELECT; title and a race
counting down were clean. Frame hashes match the v4 FILE pack's run from 63 s to
100 s. `tools/trans check` passes. `0x06022030` holds the new pointers at 100 s
and the BLOB is intact.

Not yet known on a console: r13 is loaded only when bit 4 of byte `0x060aa803` is set (code at `0x06020412`). `0x06004c00` and `0x06004c28` in `0RALLY.DAT` set it with an unconditional `or #16`; which of them runs when wasn't traced. In the SAROO emulator the byte is `0x71` at 88 s with `--cart auto`, `none` and `ram4`, so the emulator's cart setting doesn't change it. If it were clear on a console, the delta would be 0 and these pointers would read the wrong address, likely a black SELECT GAME; `--delta 0` would then be the build to try. This pack doesn't include the v5 save warning, and `BACKUP.DAT` hasn't been traced for this route.

Save warning: `tools/build_save_warning.py` and `menu-v5` exist. An earlier
`build/sega-rally/menu-v5/build.log` showed the build failed in
`replace_blocks` with "symbol expansion exceeds the decoder stack". The current
log records a successful build (pack SHA-256 `c4b81453...`, max stack 10 against
a limit of 32). BACKUP.DAT would need its own disc route too.

## Remaining work

1. Per-screen physical Saturn check of v4: SELECT GAME, title, main menu, confirmation, and race start. Booting from the SD image is done; no per-screen results have been recorded.
2. Stock-backend test of v4.
3. Check the unreached screens listed under "Other screens", plus race results
   and game over.
4. Trigger and check the save and error prompts.
5. Identify the initially reported startup question.
6. Console test of `menu-disc-v1` from the physical disc: SELECT GAME, title, main menu, race.
7. Confirm the v5 build: `menu-v5/build.log` now records a successful build, and the earlier `replace_blocks` decoder-stack failure no longer appears in it.
