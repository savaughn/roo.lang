# Sakura Taisen 2 selected-disc swap metadata

Probe target: three extracted Rev A discs selected for investigation (disc 1 unqualified Rev A, disc 2 10M/11M, disc 3 12M). Read-only via `tools/saturn_disc.py` `Disc`; no image modification or payload export.

Run from repository root:

```sh
python3 games/sakura-wars-2/research/formats/disc_swap_probe.py > build/sakura-wars-2/formats/disc-swap-summary.json
```

## Verified

- All three Saturn IP headers identify as `GS-9169 V1.004`; their IP/boot CRC32 values differ: D1 `0480f70d`, D2 `624c361f`, D3 `f6d88b2e`.
- Each disc has a 107-byte root `SAKURA5.INF`. Its first line changes by disc: `SAKURA21`, `SAKURA22`, `SAKURA23`. Remaining config options are byte-identical: TAIKEN, KRNDEB, ADVDEB, SLGDEB, MINIDB disabled, ADXDRV enabled. The first-line markers distinguish the discs at the data-file level.
- `SAKURA.BIN` has the same 549,968-byte SHA-256 on all three discs (`d99677c9…f81343b0`). Its bytes include strings `SAKURA5.INF` twice, `INIT ERR`, and `SAKURA21/` once. This is consistent with code referring to the INF filename and includes an initialization-error string; static string presence does not prove comparison or disc-eject behavior.
- Event-named `SAKURA2/EV*.SE` counts are 35/51/54 for discs 1/2/3. Numeric IDs are distributed differently by disc; see generated summary. Movie assets `SAKURA1/SK2MV_*.CAK` counts are 24/15/18 with overlapping ID ranges. This supports disc-specific content organization, not a verified chapter-to-disc transition map.
- Root files `SKRA_ABS.TXT`, `SKRA_CPY.TXT`, `SKRA_BIB.TXT` have identical names and sizes across discs. The accompanying script reports exact hashes for the identity files and per-disc asset ID summaries without saving payload.

## What this does not establish

The matching IP identity is shared across all discs and is not a unique disc selector. The `SAKURA2x` line is strong evidence of a per-disc marker, while executable string presence alone does not prove the check routine, prompt, retry/eject behavior, or accepted sequence. No save-state schema, chapter/save-slot mapping, game-emulator disc-swap test, or physical Saturn test was performed. Do not promise hot-swap behavior or use these markers to alter an image without locating the executable's reader/comparison logic and observing the game transition.

Current hardware-buying implication for subtitle SD-pack use: these metadata checks show a multi-disc organization, but provide no evidence of a subtitle runtime hook or SD pack loading. Disc-swap support and subtitle-overlay support are separate questions.

## Static chapter-to-disc check found in the common executable

The runtime agent traced the disc verifier in `SAKURA.BIN` and provided these code facts, which are cross-checked against the table bytes by the updated probe:

- Runtime load base is `0x06005000`; the 100-entry BE16 disc map at runtime `0x0607ABA0` is file offset `0x75BA0`.
- The verifier reads a BE16 chapter value at `0x00200006`, indexes `map[chapter]` directly, and compares that value with the detected disc digit from `SAKURA5.INF`.
- The table's 100 entries map chapter indices as follows: `0–35 → disc 1`, `36–75 → disc 2`, `76–92 → disc 3`, `93–94 → disc 2`, `95 → disc 1`, `96–99 → disc 3`. Eight `0xFFFF` words follow the 100 entries. The probe checks the address, run lengths, and trailing sentinel words.
- Runtime analysis says the initial-state code selects special chapters 95, 93, and 96 for discs 1, 2, and 3 respectively. Another branch substitutes 0/36/76 when a flag is set and the chapter is 0; that matches each disc's normal chapter-range start. Treat these as runtime observations, not user-visible chapter titles.
- A wrong-disc path sets task state `0x1B` and dispatches an external task; its exit sets the main state to title. The reviewer did not find an immediate remount reread in the traced path, so the exact recovery flow still needs a game or console check.
- The lookup has no explicit bounds guard in the traced routine before table indexing. Valid gameplay chapter values are expected to be 0–99; do not feed arbitrary values into it.

This establishes a real static disc/chapter validation scheme. It does not prove physical drive recovery after swapping, successful mid-session swapping at every transition, save-card compatibility, or subtitle overlay support. Those need runtime/console testing. The hardware-buying assessment for subtitles remains separate: this game's native disc check says nothing about an external subtitle SD pack or overlay hook.
