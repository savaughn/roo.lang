# Sega Rally Championship (Japan)

Target: **GS-9047 V1.000**, IP date `19951128`.

## Status

- SELECT GAME English is verified in the **SAROO emulator only**, not on hardware.
  The Championship and Practice box text and the bottom control footer all show
  English on the correct screen. Title and main menu stay clean in the same run.
- The displayed Japanese tiles come from `files/SCRL_SLT.DAT`, not
  `CGDATAAD.DAT`. The current pack edits only that file.
- The English is a reviewed compact draft in `menu.csv`, not an official
  localization.
- No Japanese was seen on the other menu screens reached in the emulator. A few
  screens were not reached (see HANDOFF.md), and save/error prompts were not
  triggered.
- Current candidate: `build/sega-rally/menu-v4/Sega Rally Championship (Japan).eng`
  (generated; rebuild with `tools/build_menu.py`). It has not been tested on a
  physical Saturn.
- **Do not install the v1, v2, or v3 packs under `build/sega-rally/`.** They
  edited the wrong asset and failed the visual check.

Read [HANDOFF.md](HANDOFF.md) for verified disc identity, the source-asset
evidence, artifact locations, the pack history, checks run, and remaining work.
The original ROM/media and unrelated repository changes were preserved.
