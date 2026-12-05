# Illustrated diary (Travel Memories)

Status 2026-12-03: all 182 written pages have English, in an SD-image pack
for `GS-9018 V1.007` and in a real-disc pack for both pressings. The
real-disc pack is on the SD card. Emulator evidence only: no console run has
been reported. The editor project was not touched.

## What the diary is

`DIARY/ENIKKI00.BIN` to `ENIKKI29.BIN` hold six pages each: diary numbers
`2n` and `2n+1`, written by Hikaru, Umi and Fuu in that order. `ENIKKIXX.BIN`
is a seven-page diary by one of Zagato's followers (titled くろの日記; from its
content the writer is Inouva), plus two copies of its first page. Entries
`ENIKKI00:1`, `:2` and `ENIKKI29:3` to `:5` are unused placeholder pages and
are left alone. `PRESEA00` to `03` are pictures with no text.

The text is not message data. Each page is one 320x224 8bpp picture with its
own palette, and the writing is drawn into it. The file format and the
compression are described at the top of
[diary_pages.py](../tools/diary_pages.py); its encoder reproduces the disc's
own entry sizes on the pages tried.

## Sources

- `text/ENIKKI*.json`: one row per page, id `DIARY/ENIKKInn.BIN:entry`.
  `original` is blank in the repository, as for the other Rayearth text. The
  drafts with the Japanese transcription are in the ignored
  `build/rayearth/diary/drafts/`.
- How the text was made: lower-cost agents read enlarged page images,
  transcribed the Japanese and drafted the English under a length limit per
  writer. The Japanese was read from the pictures only; nothing was checked
  against another source. Parent review covered the rows marked uncertain,
  name spellings against the existing game text (Rukino, Poliz, Artina,
  Avenir, Spirit Bird statue) and three awkward sentences. It was not a
  line-by-line second translation.
- Every doubtful reading, unconfirmed name and wording choice is listed in
  [UNCERTAIN.md](UNCERTAIN.md).
- Still marked uncertain: `ENIKKI19:4` (精鳥の像) and five of the seven
  handwritten `ENIKKIXX` pages (single characters; see each row's note).
- Fuu's `-san` is written Miss/Mr. (`Miss Hikaru`, `Mr. Ferio`), which the
  existing text also does for Ferio. Avenir is treated as male.

## Build

```sh
python3 games/rayearth/tools/diary_pages.py JP_DIARY_DIR --out PAGES   # optional: PNG of every Japanese page
python3 games/rayearth/tools/diary_english.py --jp JP_DIARY_DIR \
  --text games/rayearth/diary/text --out OUT
PYTHONPATH=.:tools python3 games/rayearth/tools/diary_pack.py JP.cue SOURCE.lang \
  --diary OUT/DIARY -o NEW.lang
PYTHONPATH=.:tools python3 tools/trans check NEW.lang JP.cue
python3 tests/test_rayearth_diary.py
```

`JP_DIARY_DIR` is the `DIARY` folder copied from the V1.007 disc.
`diary_english.py` removes the Japanese writing, restores the paper under it
(per writer: Hikaru's paper from the pattern all her pages share, Umi's bands,
Fuu's ribbons, the grey 16x16 paper tile), wraps the English into the page's
lines in [diary_font.py](../tools/diary_font.py), and recompresses. Only
changed pixels get new palette indexes; palettes and pictures are untouched.
It writes previews and `report.json` (font used, overflow, sizes) and stops if
a file would be larger than the original. The page title graphics
(光の絵日記 and so on) and the entry numbers stay as drawn.

## Current artifacts

| | |
|---|---|
| English files, previews, report | `build/rayearth/diary/en-v6/` (184 pages drawn, all in the bold font, 0 overflow, 0 palette mismatches) |
| SD-image pack | `build/rayearth/diary/sd-v3/Rayearth-diary.lang`, 27,178,147 bytes, SHA-256 `2116665ac83aa413386e733fba07a6f679064cae722d4e0c25a32b796c6962de`; `Rayearth-nov06.lang` plus 2,334 diary sectors; `trans check` passes against Redump "(4M)" |
| Real-disc pack, both pressings | `build/rayearth/diary/disc-multi-v1/GS-9018.lang`, 7,330,820 bytes, SHA-256 `5c9b676ba93822cf8535a59430841ddc67930220eb562a88aaeb14fa63f5b184`; BLOB 7,277,152 of 8,388,608 bytes, of which the diary page table is 1,398,816; `trans check` selects variant 0 on "(4M)" and variant 1 on "(Genteiban) (1M)" |
| Real-disc pack, V1.007 only | `build/rayearth/diary/disc-v1-1007/GS-9018_V1.007.lang`, SHA-256 `54cac24d…bcafbde6` (first build of the hook; kept for its emulator run) |

`sd-v2-superseded-no-terminator/` is an earlier SD pack whose compressed
pages could lack the zero word the game's decompressor stops on. Do not use
it. The compressor now always writes that word, and with it reproduces 159 of
the disc's 189 entries byte for byte.

## Real-disc packs

A real-disc pack stores file differences in an 8 MiB BLOB. The English diary
files are recompressed pictures and differ from the Japanese ones almost
everywhere, which took the difference table from 5.71 MB to 10.36 MB. So the
diary does not go through the difference table. Instead
([disc-runtime/diary.c](../disc-runtime/diary.c)):

- The Japanese ENIKKI files are left alone. The game loads a whole file to
  `0x002c321c` and decompresses one entry through a jump literal
  (`0x0603aee4` in V1.007, `0x0603ae7c` in V1.006) that names the
  decompressor (`0x060a1cee` / `0x060a1c82`). `disc_install()` checks that
  literal, the size-table literal beside it and the decompressor's first
  twelve bytes with the other sites, then points the literal at
  `diary_decompress`.
- That function calls the original, finds which entry of the loaded file was
  asked for, recognises the file by its entry count and first two entry
  sizes, and writes the English pixels of that page over the result from a
  page table in the BLOB (skip, copy and fill tokens; format at the top of
  `diary.c`). Palettes and headers are never written.
- `build_disc.py --diary OUT/DIARY` makes the table from the disc's own
  files and the English ones, replays every page the way the runtime does,
  and stops if the source text pack already replaces a diary file or if a
  diary file differs between the pressings given. Give it the text pack
  without the diary (`Rayearth-nov06.lang`), not the SD diary pack.

```sh
CROSS_COMPILE=/path/to/sh-elf/bin/sh-elf- python3 games/rayearth/tools/build_disc.py \
  --image V1007.cue --image V1006.cue \
  --source build/rayearth/realdisc/sd-export-nov06/Rayearth-nov06.lang \
  --diary OUT/DIARY --out NEWDIR
```

The compiler must accept `-m2`; a Dreamcast `sh-elf-gcc` does not.

## Checks

- Every page preview was looked at by lower-cost agents on contact sheets;
  their findings (signature overlaps, leftovers on the two picture-less Hikaru
  pages, stray marks) were fixed and a sample of the affected pages looked at
  again by the parent. Two Umi pages still run their last line over her
  signature because the text does not fit otherwise.
- `tests/test_rayearth_diary.py` with `RAYEARTH_DIARY_JP`, `RAYEARTH_DIARY_EN`
  and `RAYEARTH_DIARY_TABLE` set: `diary.c` compiled for the host turns all
  189 entries of the 31 files into the expected pages (184 changed).
  `tests/test_rayearth_disc.py` with `RAYEARTH_DISC_BUILD`: 7 tests OK on
  each image.
- Emulator, SD pack `sd-v3` (`ssrun --backend saroo --pack`, V1.007 image):
  New Game, menu, Travel Memories shows Hikaru's entry No. 0 in English.
- Emulator, real-disc packs (`emu_disc.py`, stock CD block, original
  sectors; runs under `build/rayearth/diary/emu/`): the same path on the
  V1.007 image with the single-pressing pack, and on both images with
  `GS-9018.lang`. Each run: state 1, errors 0, the right variant, diary hook
  1 call, 1 page, 8,432 bytes, 0 errors, and a screenshot identical to the
  SD pack's.
- A new game unlocks only entry No. 0, so that is the only page seen in the
  game. The other pages are covered by the host test, not by play.
- SD card (2026-12-03, with the user's go-ahead): `/SAROO/TRANS/GS-9018.lang`
  is `disc-multi-v1/GS-9018.lang`, compared byte for byte after the copy. The
  build without the diary (SHA-256 `29699448…fc29ab004`) is beside it as
  `GS-9018.lang.before-diary`. `GS-9018_V1.006.lang.off` and
  `GS-9018_V1.007.lang.off` were already renamed and were left as found, so
  nothing shadows the new pack. Firmware files were not touched.
- No console run has been reported.
