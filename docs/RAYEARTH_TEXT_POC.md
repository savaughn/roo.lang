# Rayearth text proof of concept

Goal: translate the stock Japanese game (`GS-9018 V1.007`) with a `.lang` pack.
This note records what has been proved and splits the remaining work between
Kangaroo firmware and roo.lang.

## Proved

| Result | Evidence |
|---|---|
| English menu text shows on the JP game with no new code hooks | `WINMSG.BIN` replacement seen on a physical Saturn and in Mednafen |
| Current firmware format can describe this many replacements | Version 2 `FMAP` supports up to 512 sorted, non-overlapping contiguous-sector runs, with no aggregate sector-count limit; this is format support, not a Rayearth full-pack test |
| Combined export retains the opening movie subtitles and rebuilt game text | UI-generated pack has 11 cue 1 captions and 34 replaced sectors in two FMAP runs; `tools/trans check` passed against the matching cached CUE |
| The game accepts a moved glyph offset and a rebuilt font | Same file size, new offset, new glyphs |
| All message text can be parsed without playing the game | 297 files pass the first-use check below |

Not proved: translated game text appearing on screen in this combined pack,
full-dialogue replacement, or this pack running on hardware. The prior
physical test applies only to its separately described `WINMSG.BIN` test.

New user-reported device result: video subtitles work, but pressing Continue
leaves a black screen for several minutes. This does not establish which
replacement or runtime component causes the failure. Combined-pack gameplay
past Continue remains unverified; see the
[open bug](RAYEARTH_CONTINUE_BLACK_SCREEN.md) for the evidence and next checks.

## Message file format

All values are big-endian. Control-code meanings are inferred from the data,
not from game code.

| Offset | Contents |
|---|---|
| 0 | `0x0000000c` |
| 4 | Glyph data offset |
| 8 | Glyph data end (equals file size in some files; `.MSG` files have more data after it, purpose unknown) |
| 12 | Pointer table; each entry is relative to byte 12, and the first entry also gives the table size |

Glyphs are 128 bytes: 16x16, 4bpp, high nibble first. Each file has its own
font, numbered in order of first use, so **a new code arriving out of order
means the parser misread a control byte**. That check passes on all 297 files.

| Bytes | Meaning |
|---|---|
| `21`-`ff` | Glyph `code - 0x21` |
| `1c xx` | Glyph `223 + xx` |
| `10` | Space |
| `0a` | Newline |
| `00` | End marker |
| `02` | Probably wait for button |
| `0f` + 4 bytes | Unknown |
| `11 op arg`, then bytes up to `00` when `op` is 5 or less | Speaker change and apparent mouth shapes |
| `11 op arg` when `op` is above 5 | Unknown |
| `12 v` | Unknown, possibly a voice cue |
| `13` + 2 bytes | Probably a choice or jump |
| `14 v` + 1 byte | Possibly an item or flag |
| `15 v` + 1 byte | Unknown |
| `17` + 2 bytes | Unknown |

`v` is one byte, or two when its high bit is set.

## Size of the job

| Group | Files | Sectors through glyph data | Distinct text |
|---|---|---|---|
| Menus and system (`WINMSG`, `ITEMMES`, `HINTMES`, `CLEFMES`, `ADV/INITMES`) | 5 | 105 | Included in totals below |
| Dialogue (`STAGE*/*.MSG`) | 292 | 3,188 | Included in totals below |
| Total | 297 | 3,293 | 37,298 lines, 9,669 distinct, 1,244 unique glyph bitmaps |

Line counts may include a few stray fragments, since the control-code grammar
is inferred. Replacing all 3,293 sectors would make a pack of about 6.8 MB
before code and subtitles.

## Firmware status (Kangaroo)

The v1 `FILE` section remains limited to 256 sectors. Current firmware also
supports v2 `FMAP`: each of at most 512 records describes a sorted contiguous
run; there is no aggregate sector limit. Runs cannot overlap or contain the
entry sector, must cover data-track sectors, and each replacement-data file
offset must be 512-byte aligned. Original and replacement data are both fully
CRC-checked before boot. The pack stays open for play, and replacement reads
use a binary search over the run table. See the sibling Kangaroo
`firmware/TRANSLATION.md` for the full format contract.

This removes the v1 sector-count blocker for a 3,293-sector Rayearth pack, but
does not establish that the complete game translation works. Separately, an
earlier firmware build using the run-table approach loaded a 10,805-sector
pack on a physical Saturn in 16.4 seconds with clean voice playback; that build
logged event `ff22`. The current `ff23` build has not been run on hardware. A
rough estimate for 3,293 sectors is about 5 seconds, based on the earlier
measurement, not a Rayearth pack test. The current combined test artifact is
much smaller: 34 sectors in two runs. It passed a pack/disc check, but there
was no new emulator or hardware test. Real-disc translation packs remain
unsupported.

## roo.lang work

1. **Glyph table.** `identify_glyphs.py` votes on each glyph using macOS Vision.
   2,762 of 3,174 sampled lines aligned, 1,216 of 1,244 glyphs got votes, and
   595 got a strong majority. Sampled kana read correctly, but kanji often come
   out as a look-alike (for example 炎 as 災 and 魔 as 真), so kanji need human
   review. 28 glyphs got no votes, affecting 113 of 384,564 glyph uses.
2. **Game text authoring.** The editor imports the supported
   `GS-9018 V1.007` message records, displays source glyphs and tentative OCR,
   and saves editable Japanese, English, and notes with the movie tracks.
   Stable-row `roo-text` JSON import/export and CSV review are supported.
   Other games require a decoder or compatible dataset.
3. **Rebuilder and combined exporter.** The UI rebuilds nonempty authored rows
   for message files that pass source-record, glyph, and byte-budget checks.
   It preserves source controls, untranslated glyphs, and bytes after the
   glyph region, then merges replacements with movie subtitles in v2 FMAP.
   The current test pack contains 216 menu/system rows from `INITMES.BIN` and
   `WINMSG.BIN`, 11 opening captions on cue 1, 34 sectors, and two runs. It
   passed `tools/trans check` against the matching cached CUE. The other
   37,082 extracted rows are untranslated; no full-game rebuild or new
   emulator/hardware test is claimed. Export normalizes punctuation/diacritics
   to the available Latin font and rejects multiline English or files whose
   allocation is exceeded. It reports 36 rows longer than about 17 tiles for
   layout review.
4. **Spacing.** The November 3 proportional renderer and width-aware font
   rebuild fix padding between letter groups across the completed pack.
   The shared path was checked in opening gameplay and the character menu in
   Mednafen. See [the renderer format and validation](RAYEARTH_SPACING.md).
   Physical Saturn validation remains pending.
6. **Line length.** The help box fits about 17 tiles; `winmsg_english.py` lists
   the 12 lines that exceed it.
7. **Remaining menu text.** `WINMSG` records 55 and up are still Japanese.
   `TOPWIN.BIN`, `2NDWIN.BIN`, `STATUS.BIN` and the diary files have not been
   checked for text drawn as graphics.

UJ (`T-12706H`) is not a pack target, because its executable differs. Its text
is useful only as wording for menus that match. Dialogue is translated from the
Japanese. **The current test pack embeds UJ's English, so do not distribute it
until that text is replaced.**

## Reproduce

```sh
python3 games/rayearth/movie-runtime/build.py --image JP.cue --out build/rayearth
python3 games/rayearth/tools/winmsg_english.py --jp JP.cue --us UJ.cue --out build/winmsg
python3 tools/trans import-ips build/rayearth/rayearth-movie.eng JP.cue \
  --file WINMSG.BIN build/winmsg/WINMSG.ips -o build/rayearth/rayearth-menu.eng
python3 tools/trans check build/rayearth/rayearth-menu.eng JP.cue
python3 games/rayearth/tools/extract_text.py --image JP.cue --out build/rayearth-text
python3 games/rayearth/tools/identify_glyphs.py --dir build/rayearth-text
```

Set `CROSS_COMPILE` to the `sh-elf-` tools if they are not on `PATH`.
`rayearth_messages.py` still assumes the glyph offset is relative to byte 12,
so its last record in each file can run 12 bytes long.
