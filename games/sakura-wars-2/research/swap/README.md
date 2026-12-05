# Disc change feasibility — 2026-11-05

**Conclusion: disc changes are feasible for a native physical-disc + SD pack
design. Use saved progress and a fresh cartridge boot for each disc as the
initial supported workflow.** The user explicitly accepts manually replacing
the active `.eng` file on SD for each disc. This avoids depending on transparent
BIOS relaunch hooks, automatic pack switching, or mid-session SD reads.

This is a development feasibility conclusion. It is not a tested English pack
or physical Saturn compatibility claim. A complete story-boundary save/load
was not executed. Do not power down during saving; the proposed workflow starts
only after the boundary save has completed.

## How the game distinguishes discs

The original GS-9169 V1.004 executable is identical on all three selected discs.
Its startup reads eight bytes of `SAKURA5.INF` to `0x06003bc0`; the values are
SAKURA21 / SAKURA22 / SAKURA23. The getter at `0x060053d4` returns the final digit.
This buffer was independently observed with the right value in 40-second
stock-emulator checkpoints for every disc.

The restored-progress check at `0x0601f62c` reads a chapter field at
`0x00200006`, looks up the required disc in the BE16 table at `0x0607aba0`, and
compares it with the actual disc. Ordinary table indexes 0–35 map to disc 1,
36–75 to disc 2, and 76–92 to disc 3; these are internal indexes, not verified
user-visible chapter numbers. Special entries 93–99 have separate mappings.
Mismatch sets main task 0x1b, which loads ETCPRG.BIN and runs a wrong-disc
handler. Its exit sets the main task back to title state 9. A live remount loop
was not established. Guard-byte assertions passed on all three original discs.
See [static control flow](../runtime/disc-swap-findings.md) and
[probe](../runtime/disc-swap-probe.py).

The game's self-reload copier also clears high work RAM and copies 0xc0000
bytes before restarting. Hooks in reloaded game code require reinstallation;
leaving translation source data in cartridge RAM does not preserve those hooks.

## Controlled emulator lid tests

No screenshots were requested or taken. A local copy of the headless driver
was compiled under ignored build/, leaving saroo-macos source and its ssrun
binary unchanged. Stock Mednafen CD behavior was used with its existing SAROO
cartridge RAM model. The tests start at startup/title, not at a completed story
boundary; they test lid-open/restart behavior and memory effects only.

| Test | Before lid open | After lid open | After BIOS relaunch |
| --- | --- | --- | --- |
| Disc 1 to 2 | 39s: INF SAKURA21, original entry present | 44s: INF and original-entry locations zero | 65s and later: SAKURA22, original entry present |
| Disc 2 to 3 | 39s: INF SAKURA22, original entry present | 44s: INF and original-entry locations zero | 65s and later: SAKURA23, original entry present |

Lid open was scheduled at 40 seconds, disc insertion at 45 seconds; Start
inputs at 55/65/75 seconds. A 16-byte SW2-RAM-SENTINEL marker written to
0x0287f000 at 18 seconds remained present at every sampled time. This is evidence
of cartridge-memory persistence in this emulator model, not real-board RAM
retention, a running English hook, or a firmware pack reload.

Logs, commands, frame CRCs and RAM dumps are in
`build/sakura-wars-2/swap-research/boot-disc1..3`,
`lid-open-disc1-to2`, and `lid-open-disc2-to3`.
`checked-media-events.json` records the assertions without game payload.

## Why a fresh cartridge boot is the useful fallback

The current firmware loads a physical-disc pack from the cartridge menu boot
path: `firmware/saturn/menu.c:disc_pack/drive_boot`, then
`firmware/saturn/savemem.c:hook_boot/read_1st/pack_apply`. It is not a resident
watcher that automatically runs the menu's pack lookup whenever the BIOS CD
player starts another application. A BIOS disc relaunch can therefore leave
cartridge payload bytes resident while removing the code hooks needed to use
them. Automatic continuation through that path is additional engineering.

The current lookup key is product plus version. All three discs map to
`/SAROO/TRANS/GS-9169_V1.004.eng`, but their boot CRC32 values differ:
0480f70d / 624c361f / f6d88b2e. `menu.c:disc_pack` checks that CRC against one
MTCH record after the MCU selects a candidate by product/version. A wrong-disc
candidate is refused; the current path does not retry other candidates after
that Saturn-side CRC failure. Do not treat three adjacent packs as an already
working automatic multi-disc selector, and do not disable checksum checks.

User-accepted initial workflow:

1. Complete and retain the game's boundary save.
2. Power down the Saturn.
3. On the computer, replace the active expected-name `.eng` with the pack built
   for the next disc's exact identity; safely eject SD and reinstall it.
4. Insert that original disc and boot through the cartridge again. The normal
   loader gets a fresh opportunity to validate/copy its BLOB and install hooks.
5. Continue the saved game. Keep the same save destination across discs.

This does not require all three discs' English assets in one BLOB. Each pack
must still fit the existing 8 MiB limit unless a separately validated platform
capability is added. Authored per-disc asset requirements remain unmeasured.
With console internal saves, the same physical backup memory is naturally
available to every disc. The optional SD-backed save path also keys its slot by
trimmed product ID (`main.c:disc_save`, `savemem.c:sv_open_slot`), which is
GS-9169 for this set; source inspection supports a shared slot. Neither save
mode's complete chapter-boundary continuation was tested here.

If a future runtime needs additional SD reads *while running*, the current
physical-disc pack session closes after copying BLOB. That would require the
new bounded generic asset-read service discussed previously, not FILE/FMAP.
The manual fresh-boot workflow avoids that requirement at disc boundaries.

## External corroboration and limits

Sega's original [Software Development Standards, appendix 3, printed pages
59–66](https://antime.kapsi.fi/sega/files/ST-151-R4-020197.pdf) prescribes saved
progress between discs, returning through the boot-ROM CD-player screen and
launching the next application. It also discusses temporary transition saves.
This establishes the platform design, not this game's exact checkpoint code.

In a [Sakura Wars 2 disc-change support exchange](https://segaxtreme.net/threads/issue-with-disc-change-in-sakura-wars-2-eng.37963/),
translation developer TrekkiesUnite118 describes independently launching disc 2
with the prior save, and the requester confirms success. The context is the
English patched game in an emulator, not original discs with our native pack;
it corroborates restart-based continuation but does not certify our runtime.

Remaining test: reach an authentic boundary save in the original game, boot the
next original revision with the same backup memory and verify continuation.
Then repeat with independently authored English runtime markers and on physical
hardware. No additional multi-disc purchase is necessary to continue emulator
research. A physical multi-disc set will eventually be needed for that hardware
validation, but there is no need to buy another title just for this investigation.

## Reproduce

With the selected local CUE/BINs in build/sakura-wars-2/disc1..3 and the existing
local Mednafen build:

```sh
python3 games/sakura-wars-2/research/runtime/disc-swap-probe.py
python3 games/sakura-wars-2/research/swap/build_driver.py
python3 games/sakura-wars-2/research/swap/run_probe.py --run
```

`run_probe.py` alone rechecks existing logs. Both schedules were executed
successfully and their assertions passed. The driver builder uses the local
emulator's compiled object list; it changes no shared emulator or firmware
source. Source media is read-only and all game payload outputs remain local
under ignored build/.
