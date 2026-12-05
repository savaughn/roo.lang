# Sega Rally Championship (Japan)

**Hardware, 2026-12-04 (reported by the repository owner):** the pack in the example download (`GS-9047_V1.000.lang`, listed in [release/packs.json](../../release/packs.json)) was tested on a Saturn from the real disc and from an SD-card image. Statements below that a pack is emulator-only or untested on a console predate this report.

Target: **GS-9047 V1.000**, IP date `19951128`.

## Status

- SELECT GAME, the no-save startup warning, and its 80-block capacity notice
  are translated in cumulative v6,
  verified in the **SAROO emulator only**, not on hardware.
  The Championship and Practice box text and the bottom control footer all show
  English on the correct screen. Title and main menu stay clean in the same run.
- The displayed Japanese tiles come from `files/SCRL_SLT.DAT`, not
  `CGDATAAD.DAT`. The current pack edits that file and the verified warning
  artwork in `BACKUP.DAT`.
- The English is a reviewed compact draft in `menu.csv` and `save-warning.csv`,
  not an official localization.
- No Japanese was seen on the other menu screens reached in the emulator. A few
  screens were not reached (see HANDOFF.md), and other save/error prompts remain
  Japanese or unverified. The No branch now shows the 80-free-block notice
  in English; see the handoff.
- Current candidate: `build/sega-rally/menu-v6/Sega Rally Championship (Japan).eng`
  (generated; rebuild with `tools/build_menu.py`). It has not been tested on a
  physical Saturn.
- **Do not install the v1, v2, or v3 packs under `build/sega-rally/`.** They
  edited the wrong asset and failed the visual check.

Read [HANDOFF.md](HANDOFF.md) for verified disc identity, the source-asset
evidence, artifact locations, the pack history, checks run, and remaining work.
The original ROM/media and unrelated repository changes were preserved.
