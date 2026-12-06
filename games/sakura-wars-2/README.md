# Sakura Wars 2

**Hardware, 2026-12-04 (reported by the repository owner):** the packs in the example download (`GS-9169_V1.004.lang`, `GS-9169_V1.002.lang`, `sakura-wars-2-disc2/GS-9169_V1.004.lang`, `sakura-wars-2-disc3/GS-9169_V1.004.lang`, listed in [release/packs.json](../../release/packs.json)) were tested on a Saturn from the real disc and from an SD-card image. Statements below that a pack is emulator-only or untested on a console predate this report.

The English here is an AI draft made to exercise the pack format, not a
finished translation. For that, use the complete fan translation by
NoahSteam's and CJ_Iwakura's teams
([SegaXtreme](https://segaxtreme.net/resources/sakura-wars-2-english-translation.412/)).
Nothing in this repository is taken from it.

## Physical-disc packs (2026-11-30)

Packs for the real disc in the Saturn's drive now exist for all three discs.
They have no sector replacement: the English banks are in the BLOB and a hook
on the game's bank loader swaps one in after the game reads the Japanese
file. Emulator only; nothing has run on a console. Method, addresses,
evidence and limits: [research/realdisc](research/realdisc/README.md).

| Disc | Pack (under `build/sakura-wars-2/pack/`) | SHA-256 | Bytes | Banks |
|---|---|---|---|---|
| 1 | `realdisc-d1-v1/sakura-wars-2-disc1-realdisc.eng` | `5c7429eb75aa5290931ca307333c479a7a59281e9b722b9a919dba4d5dab2505` | 3,498,056 | 29 (15,551 English rows, 2 control-only) |
| 2 | `realdisc-d2-v1/sakura-wars-2-disc2-realdisc.eng` | `8292c888cf307c03540ea22ded37b3a0c0a35166ab81be8cca074a16dcacfc9c` | 3,828,896 | 38 (15,584, 10 control-only) |
| 3 | `realdisc-d3-v1/sakura-wars-2-disc3-realdisc.eng` | `c3e42c8176f112956d463ec2a647aeb3ec0eaa68f3d5266352329ce7fada49e0` | 981,772 | 12 (3,401, 3 control-only) |

Sections: `MTCH`, `ENTR`, `BLOB`, `DISC` (mode word at BLOB offset `0x355fa4`
on disc 1). Each passes `tools/trans check` against its Japanese image. The
bank bytes are identical to those in the SD packs v10 / disc2-v3 / disc3-v3
(same rows, same builder); the packs also load on an SD image.

- Install: copy the pack for the disc to be played to the card as
  `/SAROO/TRANS/GS-9169_V1.004.eng`. The disc 1 pack was copied there on
  2026-11-30 (`cmp` identical, SHA-256 `5c7429eb...2505` read back from the
  card; `/SAROO/discpack.off` absent, so disc packs are on). The disc 2 and 3
  packs are only in `build/`.
- One file name, three discs: the MCU picks the file by product and version,
  the menu then requires the disc's IP CRC to equal the one in `MTCH`, and
  the three discs have different IP CRCs. So the installed file serves one
  disc; the other two boot in Japanese. Today that means swapping the file
  per disc. One file for all three needs a firmware change (the menu
  accepting a list of IP CRCs); the pack side is ready, since all 79 banks
  fit one BLOB at 8,305,244 of 8,388,608 bytes (`realdisc-all-fit-test`,
  a size test, not for the card).
- Disc change during play: the next disc is started from the BIOS, not the
  cart, so it gets no hook and plays in Japanese. Save, boot the next disc
  from the cart menu with that disc's pack installed, load the save.
- Seen in the emulator from the unmodified disc 1 image: SK0101 English on
  the SAROO backend with the real pack and on the stock backend (Mednafen's
  CD block) with the BLOB and entry jump injected; SK0103 English (the first
  scene pointed at it); English again after a forced switch to the battle
  program and back, which is the case a boot-only hook would lose. Discs 2
  and 3 boot to the title with the hook installed.
- Not tested: hardware; a battle or mini-game played through normally; any
  other bank on screen; discs 2 and 3 past the title; the MCU's disc-mode
  load of these packs in the STM32 emulator (checked by reading its rules
  against the pack). `SK0000.BIN` (two developer test lines) is left out:
  no program loads it. Battle and mini-game text (`BTSFONT`, `MGFONT`) is
  not covered, as in the SD packs.
- Rebuild (zsh; `R=()` filled with `--rows FILE` for each bank of the disc,
  as listed in that pack's `audit.json`):
  `CROSS_COMPILE=.../sh-elf- python3 games/sakura-wars-2/tools/build_disc.py --image DISC1.cue "${R[@]}" --out NEW_DIR --disc 1`.
  The build stops on a wrong disc or executable, a changed hook site, a
  program that reloads `SAKURA.BIN` without the known copier, a bank over
  the read buffer bound, a bank the game's name table lacks, or a BLOB over
  8 MiB.

## Translation status (2026-11-09)

Translation source work has started and SD-image packs exist. Physical-disc
packs were added on 2026-11-30 (above). There is no hardware result and no
editor project for this game.

- Dialogue: the scenario bank format is decoded statically and all 34,945
  messages from the three Rev A discs are exported as Japanese rows in
  [text/](text/README.md) (OCR of the game font plus a bitmap review of 682
  doubtful glyph cells). English: all 87 banks carry English, every row that has text; see
  "Full-script pass" and "Control-word pass" below for totals. First passes: chapter 1 (SK0101-SK0104, 3,079 rows), chapter 2
  (SK0201-SK0203, SK0205-SK0208, 3,611 rows; 17 control-code rows left
  Japanese) and chapter 3 (SK0301-SK0304, SK0306, 2,091 rows; 21
  control-code rows left Japanese). Method: drafts by Claude Haiku in bounded batches of about 230 rows
  (`tools/briefs/draft.md`), merged with `tools/merge_drafts.py`, then
  Claude Sonnet reading every row against the Japanese
  (`tools/briefs/review.md`, about 480-600 rows each); drafts, fix-up and
  review files stay in `text/drafts/`. Chapter 2 review (2026-11-09):
  8 reviewers changed 293 of 3,611 rows (12 / 124 / 27 / 10 / 63 / 52 / 5
  per bank), the parent spot-checked 24 changes, applied canonical item
  texts and reused the chapter 1 English for identical lines (221 rows).
  Review pass (2026-11-09): six Sonnet reviewers read every row of the
  four banks against the Japanese (`tools/briefs/review.md`) and changed
  147 / 316 / 330 / 13 rows (`text/drafts/*_review_*.json`, with a
  one-line reason each): meaning errors (about 60), speaker fixes, unified
  English for repeated branch lines, honorifics, terms and wording. The
  parent spot-checked 30 of those changes against the Japanese, fixed
  series proper nouns across all four banks (Majinki, Arataka,
  Shirahatori, Koutou Mukei, Shintou Mekkyaku, Kiou, Eisenkleid, Kohran)
  and normalized speakers to short names and honorifics to one rule
  (大神さん = "Ogami-san", nothing else; お兄ちゃん = "Big Brother").
  `translationStatus` is `agent-reviewed` (changed by a reviewer) or
  `agent-reviewed-unchanged` (read, left as drafted). Nobody listened to
  the voiced lines. UNCERTAIN notes left: 218 / 81 / 225 / 17 per bank,
  mostly Sakura-vs-Orihime speaker calls on unvoiced guide lines, choice
  rows and a few readings. Record SK0101:815 (a punctuation sample) is
  left as is; the matching rows in the other banks carry placeholder
  punctuation. Two of the three OCR doubts in SK0102 were glyph-map errors
  found by rendering the cells: the 129-use cell read as 菜 is 茶 and the
  12-use cell read as 挿 is 揮 (`text/glyph-review.json` corrected, all
  86 banks re-exported, English kept). 610 早 was correct (early-arrival
  branch).
  Speaker codes in `scriptHint.op102` (from content, not traced): 9 Yoneda,
  57 Ogami, 1 Sakura, 2 Sumire, 3 Maria, 4 Kanna, 5 Iris, 6 Kohran,
  7 Orihime, 11 Kasumi, 12 Yuri, 13 Tsubaki (self-introductions in
  SK0102); 0 is Ogami's unvoiced narration. The first code is not a clean
  speaker id: codes 1, 2, 5, 7 and 41 also sit on Ogami lines, and high
  values (31, 56, 86, 108, 138, 159, 283 ...) look like cue prefixes.
  Agents assigned speakers from content where the code disagreed.
- Movies: disc 1's 24 `SK2MV` movies have ASR-assisted caption drafts in
  [subtitles/](subtitles/README.md). Nobody listened to them. Timing is
  provisional 30 Hz frames and cue numbers are provisional.
- Renderer: traced in the emulator ([research/renderer](research/renderer/README.md)).
  The dialogue box is a fixed grid of 3 lines x 14 cells of 16 x 16 sprites;
  altered message words written to RAM showed on screen.
- English on screen (emulator only, 2026-11-09): a test copy of SK0101 with
  two letters per font cell showed the first three drafted lines in the
  native box at 28 characters x 3 lines, by replacing disc sectors in a test
  image. No pack, no physical-disc delivery, no hardware. Draft to 28 x 3.
- Not started: disc 2/3 movies (31 more), event voice banks, graphics text
  (`.MES`, `.CG`), an English font, any hook. The gates in "Next implementation evidence gates" below still apply.

- Bank builder (2026-11-09): `tools/build_bank.py` rebuilds one bank from its
  rows file (English as letter-pair cells, untranslated rows stay Japanese),
  fails closed on source hash, row glyphs, 28 x 3 fit and a 1,024-cell font
  limit, and writes `audit.json`. SK0101 with 180 English rows (20 skipped as
  too long) and a 994-cell font showed English and the remaining Japanese
  correctly in the emulator from an emulator-only test image. Host tests:
  `python3 tests/test_sakura_wars_2_bank.py` (4 pass).
- First `.lang` (2026-11-09, SD-image route only): `tools/build_sd.py` wraps
  the SDK boot smoke test (no hooks) in a FMAP v2 pack that replaces the
  SK0101 sectors. The grown bank (96 sectors) is moved into the 300 free,
  all-zero sectors at the end of track 1 (FAD 278572 on) and the SAKURA1
  directory record is repointed; 97 sectors replaced. `tools/trans check`
  passes against disc 1. In the emulator's SAROO backend with
  `--pack`, the game booted and showed the same English and Japanese lines
  as the test image, with all 994 font cells intact in VRAM
  (`research/renderer/pack-proof-run7.png`). Pack
  `build/sakura-wars-2/pack/v1/sakura-wars-2-disc1.eng`, SHA-256
  `5c269a4e22a9376671a9d8a0dc1135eb9dfebe50daefa94c33a4777394bd4716`
  (regenerable; `audit.json` beside it). Not tested on hardware.
- Pack v2 (2026-11-09): same route, SK0101 fully English (815 rows): the
  bank needs only 674 font cells (663 letter pairs) and 154,592 bytes, 76
  sectors against the original 71, so a fully English bank grows by about
  5 sectors, not hundreds; 300 free sectors should cover disc 1 at that
  rate. SAROO-backend emulator run through the first 16 messages: all
  English, 674 cells intact (`research/renderer/pack-v2-run8.png`). Pack
  `build/sakura-wars-2/pack/v2/sakura-wars-2-disc1.eng`, SHA-256
  `1c518a95fabb125fdbcb07ad5d2c3affb7701a4294c150231b6a1bcddd4f3777`.
  Not tested on hardware.
- Pack v3 (2026-11-09): SK0101-SK0104 fully English in one pack
  (3,079 rows). `build_sd.py` now processes banks largest first and lets a
  grown bank take the sectors another moved bank vacated: SK0103 (1,231
  rows, 765 cells, 208,224 bytes) fits in place; SK0102 (84 sectors) took
  the free run at FAD 278572; SK0101 moved into SK0102's old 82 sectors at
  FAD 44763 and SK0104 (30 sectors) into SK0101's old 71 at FAD 44692;
  293 sectors replaced, one directory sector (FAD 175) rewritten; 216 of
  the 300 free sectors remain. `trans check` passes. SAROO-backend
  emulator run (`build/sakura-wars-2/renderer/run9`): the relocated SK0101
  showed English through the first messages, its 674 font cells and the
  script/text copy at `0x00210000` are byte-identical to the built bank
  (`research/renderer/pack-v3-run9.png`). SK0102-SK0104 were not reached
  on screen (they need play past the first scene); they are built by the
  same code path and pass the same checks. A regression build with only
  SK0101 reproduces pack v2 byte for byte. Pack
  `build/sakura-wars-2/pack/v3/sakura-wars-2-disc1.eng`, SHA-256
  `ee6ad3307a179bd83bd2aa0263c88d1d93ee89efab6c2af7ed2fe57af141cd64`
  (601,088 bytes). Not tested on hardware.
- Pack v4 (2026-11-09): the reviewed SK0101-SK0104 rows, same layout as
  v3 (SK0103 768 cells in place; SK0102 706 cells at FAD 278572; SK0101
  669 cells at FAD 44763; SK0104 416 cells at FAD 44692; 294 sectors
  replaced). `trans check` passes; SAROO-backend run `renderer/run10`
  showed the reviewed English from the relocated SK0101 with font and
  low-RAM copies byte-identical (`research/renderer/pack-v4-run10.png`).
  Pack `build/sakura-wars-2/pack/v4/sakura-wars-2-disc1.eng`, SHA-256
  `94aa7668961f056c9d59e112d58367008ddecb894a670b6ec2914601eb7b0865`.
  Not tested on hardware; SK0102-SK0104 not reached on screen.
- Pack v5 (2026-11-09): chapters 1 and 2, eleven banks, 6,690 English
  rows. Layout: SK0202 (757 cells) and SK0103 in place; SK0206 (894 cells,
  the closest to the 1,024 limit so far) at FAD 278572, SK0203 at 278677,
  SK0201 at 278721; SK0102, SK0101, SK0207, SK0205, SK0104, SK0208 in the
  slots other banks vacated; 710 sectors replaced, directory sector FAD
  175 rewritten; about 107 sectors of the free run remain plus the
  vacated slots of SK0201/SK0203/SK0205/SK0208. Small banks grow 30-40%
  (the letter-pair font is a fixed overhead), large ones 0-5%. `trans
  check` passes; SAROO-backend run `renderer/run11` showed English from
  the relocated SK0101 with font and low-RAM copies byte-identical
  (`research/renderer/pack-v5-run11.png`). Pack
  `build/sakura-wars-2/pack/v5/sakura-wars-2-disc1.eng`, SHA-256
  `ad85b16001e78bf9fb7650b1d55f45de712f565dde435b879bb080d3577e2ba8`
  (1,455,104 bytes). Not tested on hardware; chapter 2 banks not reached
  on screen.
- Glyph map (2026-11-09, second round): two more bitmap-review errors
  found by rendering cells flagged by drafters: 襲 (17 uses, read as 裝)
  and 奮 (5 uses, read as 蛮). Four wrong cells so far out of 682
  reviewed; expect more in later banks.
- Pack v6 (2026-11-09): chapters 1-3, sixteen banks, 8,760 English rows
  (chapter 3: 11 Haiku drafters, 7 Sonnet reviewers reading every row,
  193 of 2,091 rows changed; parent spot-checked 21 changes, all held).
  Normalization is now the durable `tools/normalize_rows.py` (short
  speaker names, canonical item text, reuse of reviewed English for
  identical Japanese in draft rows, proper-noun spellings, the
  "Ogami-san"-only honorific rule, which now also covers Kohran's
  大神はん: 33 chapter 1-2 rows changed). Layout: SK0202 and SK0103 in
  place; SK0302 (885 cells), SK0206 and SK0102 fill the end-of-track run
  (FAD 278572-278866); the other eleven banks sit in vacated slots; 989
  sectors replaced. Free space after the build is recorded in
  `audit.json` (`free_runs_after`): 217 sectors in 6+ runs, the largest
  104 sectors at FAD 45372. `trans check` passes; SAROO-backend run
  `renderer/run12` showed the reviewed English from the relocated SK0101
  with font and low-RAM copies byte-identical
  (`research/renderer/pack-v6-run12.png`). Pack
  `build/sakura-wars-2/pack/v6/sakura-wars-2-disc1.eng`, SHA-256
  `658d4f4a1eb81404ae8f6bedb03bb40594323fcfdc51749668522f8fad093245`
  (2,026,496 bytes). Not tested on hardware; chapters 2-3 not reached
  on screen.
- Pack v7 (2026-11-09): same sixteen banks and rows as v6, new
  allocator. `tools/build_sd.py` now builds every bank first, pools the
  translated banks' original sectors with the zero-free runs (adjacent
  pieces merged; all SK banks on disc 1 are contiguous, FAD 44689-46334,
  plus the 300-sector run at 278572), and places banks largest first,
  best fit, keeping a bank at its original FAD when the pool has room
  there. The directory record is rewritten whenever the extent or size
  changed (in-place banks now carry their exact new size). Result:
  SK0202, SK0302, SK0206, SK0103 and SK0101 stay in place (SK0101 grows
  76 > 71 sectors into SK0102's vacated space), eleven banks move, 989
  sectors replaced, pool 1,209 sectors, 221 free afterwards with the
  end-of-track run back to 151. `trans check` passes; SAROO-backend run
  `renderer/run13` showed the reviewed English from the in-place,
  extended SK0101 with font and low-RAM copies byte-identical
  (`research/renderer/pack-v7-run13.png`), which also exercises the
  directory size rewrite. Pack
  `build/sakura-wars-2/pack/v7/sakura-wars-2-disc1.eng`, SHA-256
  `a960ff0c5e34e73c27504bb1799be0360a03b4ec40df88ac39233513531d2931`
  (2,026,496 bytes). Not tested on hardware.
- Sector budget after v7: the sixteen banks need 988 sectors against 909
  original (+8.7%). The sixteen untranslated SK banks of disc 1 hold 736
  sectors; at the same growth the whole disc needs about 1,815 of the
  1,945 pooled sectors, so option A should fit disc 1 once every bank is
  in the pool. The font-cell limit remains: SK0302 uses 885 of 1,024 and
  SK0402 (1,664 rows) will probably exceed it, so option B or a
  per-bank fallback (skip-unfit / fewer pair cells) is still needed
  before chapter 4.
- Glyph map (2026-11-09, third round): SK0302 row 97 這 (1 use) had been
  bitmap-reviewed as a "thin duplicate of 違"; the rendered cell is 這
  (まるで這って). Five wrong cells so far out of 682 reviewed. A reviewer's
  懸/賢 doubt (SK0302:1022) was checked the same way and the cell is 懸.
- Chapter 3 speaker notes: Saki (portrait code 15) is Yoneda's secretary
  and is the speaker in the SK0301 hospital scene (the drafter guessed
  Kaede/Kayama); code 29/30 sit on Ogami lines; code 14 = Kaede
  (voiced, SK0306); SK0304 villains Kiou (17), Kongou (18), Suiko (19),
  Tsuchigumo (20), Elder (21); Kanzaki household: Tadayoshi (28),
  Father (31), Mother (32), Miyata (39, also on the guard captain),
  Makibishi (43), Yoichiro (44). Unnamed speakers now get role labels
  (Radio, Guard, Elder) instead of "unknown".
- Unresolved names: the woman addressed as サキくん (portrait code 15 in
  SK0202, SK0203, SK0206) is "Saki"; the SK0202 "Visitor" rows 146-184
  are probably her too. ポンパドゥール近松 = "Pompadour Chikamatsu"
  (fortune teller). Radio rows use speakers "Announcer" / "Witness".

- Full-script pass (2026-11-09, one session, `/goal fully translated to
  english`): every remaining bank was drafted by Haiku in bounded batches
  of about 250-370 rows and read row by row against the Japanese by Sonnet
  reviewers (chapters 4-13, SKCM02/04/05, plus BTSFONT, MGFONT, PCM,
  SK0000). Totals over the 86 bank files: 34,945 rows, 34,181 English,
  764 `left-original` (rows with FFFA-FFFD control words), 1,454 UNCERTAIN
  notes left. `translationStatus`: 30,565 `agent-reviewed-unchanged`,
  3,062 `agent-reviewed`, 554 `agent-draft` (the four non-scenario banks
  BTSFONT 179, MGFONT 336, PCM 37 and SK0000 2: drafted, not reviewed),
  764 `left-original`. Nobody listened to any voiced line; no official
  source was consulted; every English line is agent-written and
  agent-reviewed only. Normalization (`tools/normalize_rows.py`) reused
  reviewed English for identical Japanese across banks and applied the
  speaker/honorific/proper-noun rules; `tools/clear_notes.py` dropped the
  boilerplate menu-choice/speaker-inferred notes before promotion.
  Reviewer findings folded into the briefs during the pass: always "Reni"
  (never Ren/Rei); third-person story narration (kamishibai, radio drama,
  the Christmas play) is "Storyteller"/"Radio"/"Announcer", not Ogami;
  runtime-inserted names (dog name, heroine name) are prefix/suffix row
  pairs whose suffix must continue the prefix grammatically, never a
  placeholder; when `op102` starts with a number that is not a known
  portrait code it is a camera/pose code and the speaker code follows
  (e.g. [35,7] Orihime, [44,29] Ogata, [60,n] = flashback/monologue of n);
  "X や Y" is "X and Y"; しかたない = "it can't be helped"; ブロマイド =
  "photos"; quiz distractors that differ only in kanji get a short gloss so
  the options stay distinguishable. Portrait codes that held: 8 Reni,
  10 Kayama, 14 Kaede, 15 Saki, 18 Kongou, 23 Tsubomi, 24 Serihiko,
  25 Kotone, 26 Kikunosuke, 28 Tadayoshi, 29 Ogata, 30 Wakana, 33 Robert,
  34 Marguerite, 35 Howard, 36 Carino, 47 the dog; 0/1/2/4 also sit on
  Ogami lines, so content decides. Remaining doubt is concentrated in
  SK1303 (quiz bank: romanised attack names 五行相克, 十軌, 風塵流, 黄童子,
  エル特, 鷲牌五段, 竜光; possible OCR 嫋/霶 in 桜花嫋漫/桜花霶翔) and in
  speaker calls on unvoiced "..." rows; see each bank's `note` fields.
- Disc inventory corrections: SK0204, SK0305, SK0707 and SK1103 are
  banks with zero messages. Disc 3 has no `SK1304.BIN`; its `SK1305.BIN`
  is byte-identical to disc 1's SK1304 (the exporter deduplicated it), so
  the disc 3 pack uses a copy of `text/SK1304.json` with the file name
  changed (`build/sakura-wars-2/disc3-rows/SK1305.json`, regenerable).
  `SK1306.BIN` (disc 3, 12 messages, the Flower Division's "thank you for
  playing" screen after the ending) does not parse as a bank because
  `FFFA` takes an argument word (120/90/180, a frame delay) that the
  parser reads as an out-of-range glyph; every message there ends with
  `FFFA n`, so under the current builder (control-word rows stay Japanese)
  nothing in it could be translated anyway. Translating the 764
  `left-original` rows and SK1306 needs FFFA-FFFD passthrough in
  `build_bank.py` (copy the control word and, for FFFA, its argument after
  the English), which is untested runtime behaviour and was not done.
- Packs (2026-11-09, SD-image route, smoke-test runtime, no hooks):
  - disc 1 `build/sakura-wars-2/pack/v8/sakura-wars-2-disc1.eng`, SHA-256
    `476472c424ccc136ae009732d69ea22f6b6dc6653ea2141d628f785495aa2f68`
    (3,666,944 bytes): 30 banks (SK0000, chapters 1-5, SK1304, SKCM02/04/05),
    15,364 English rows, 191 Japanese; 1,790 sectors replaced, pool 1,943,
    155 free after; largest font 894 cells (SK0206), SK0402 833, SK0501 829,
    so the 1,024-cell limit held without option B. `trans check` OK.
    SAROO-backend emulator run `renderer/run14-disc1` showed the reviewed
    SK0101 English (`research/renderer/pack-v8-run14.png`). Later banks
    not reached on screen.
  - disc 1 experimental `pack/v8x/...disc1.eng`, SHA-256
    `e9a8ee55e4a3d52bc9231c4f1855b405aace12f8972b90d495d70d679afc44e8`:
    v8 plus BTSFONT (battle lines) and MGFONT (mini-game lines). Those two
    banks render through code paths that were never traced (battle and
    mini-game screens, probably not the 3 x 14 dialogue grid), so the
    letter-pair cells may draw in the wrong box; emulator-untested. PCM
    (demo script) did not fit the remaining free run and is excluded.
  - disc 2 `pack/disc2-v1/sakura-wars-2-disc2.eng`, SHA-256
    `6bb202a74969ad57e3fa761173446e709db8a61da9981b686743ddafa957249f`
    (4,035,584 bytes): 38 banks (chapters 6-10, SK1302, SK1303), 15,206
    English rows, 388 Japanese; 1,970 sectors replaced, pool 2,071, 103
    free; largest font 979 cells (SK0702), SK0602 961. `trans check` OK.
  - disc 3 `pack/disc3-v1/sakura-wars-2-disc3.eng`, SHA-256
    `6088d78c243101c30b68e6e8dae4dcd751ca2c5b6182d1f0d5e5370fd1c81ba5`
    (1,035,264 bytes): 11 banks (chapters 11-12, SK1301, SK1305), 3,193
    English rows, 200 Japanese; 505 sectors replaced, 221 free; largest
    font 904 cells (SK1301). `trans check` OK.
  - Discs 2 and 3 with their packs loaded boot in the SAROO-backend
    emulator to the game's own "insert disc 1" caution screen
    (`renderer/run14-disc2`, `run14-disc3`), so the packs load and do not
    break boot, but no disc 2/3 English has been seen on screen: that
    needs a save at a disc boundary or the disc-swap flow. Nothing tested
    on hardware. Host tests `python3 tests/test_sakura_wars_2_bank.py`:
    4 pass.

- Control-word pass (2026-11-09, same session): the 764 rows that were left
  Japanese because of FFFA-FFFD control words, plus the 11 rows of the
  newly parsed SK1306, are translated and reviewed. Finding: `FFFA`,
  `FFFB` and `FFFC` each take one argument word (frame delays 1-180, pause
  lengths 10-30, text modes 2-14); `FFFD` is a bare end flag. The exporter
  had read the argument as a glyph (so SK1306, whose arguments exceed its
  cell count, did not parse) and the bank builder had renumbered arguments
  along with glyph cells in untranslated rows (a latent bug in packs v1-v8;
  no row that reached the screen had one). Both are fixed:
  `extract_text.parse_bank` consumes the argument, rows show `{FFFA:90}`,
  and `build_bank.rebuild_bank` copies leading controls (FFFC n), trailing
  controls (FFFB/FFFA n, FFFD) and keeps mid-text controls where the
  English carries the same `{FFFB:10}` token (also inside a word, for
  ひ・み・つ-style pauses), placing them on pair-cell boundaries. A `{SP}`
  token gives one blank cell, used at the start of the eleven suffix rows
  that follow a runtime-inserted name (dog/heroine name) so the name and
  the suffix do not touch; how the game joins prefix, name and suffix is
  still unverified on screen. All 87 banks were re-exported from the discs
  (glyph table byte-identical, every English row kept). Totals now:
  34,956 rows, 34,949 English, 7 `control-only` rows (SK1303 615-625,
  a bare `{FFFC:2}` with no text), 1,464 UNCERTAIN notes;
  `translationStatus`: 31,709 `agent-reviewed-unchanged`, 3,240
  `agent-reviewed`. The four non-scenario banks (BTSFONT, MGFONT, PCM,
  SK0000) were reviewed too (MGFONT block 84-124 is Maria, not three
  speakers; BTSFONT 162-175 read as Aoi Satan). The control rows are
  mostly the 15 runtime-inserted name strings per bank (Shiro, Hanamaru,
  Dai, Torte, Ron, Altair, Hund; Sakura ... Reni), the Shonen Red radio
  drama (SK0206, SK0302, SK0602, SK0702, SK0902, SKCM02, SKCM04, SKCM05,
  one English for identical Japanese), the eight letters to Ogami in
  SK1301 484-579, SK0906 narration and SK1306. SK0101:815 (punctuation
  glyph table) now carries the ASCII equivalents used in the other banks.
  Still a guess: SK1007 大いなる菌 (low-confidence cell; not the 器 cell
  used elsewhere) rendered "great spore".
- Packs (2026-11-09, after the control-word pass; smoke-test runtime, SD
  image, no hooks). Font cells per bank dropped (max 798 on disc 1 against
  894 before) because arguments are no longer kept as cells.
  - disc 1 `build/sakura-wars-2/pack/v9/sakura-wars-2-disc1.eng`, SHA-256
    `3796ee97321d70066d1ffd768a7d0e71cf8de1636581de2935d94ebc3d927301`
    (3,539,968 bytes): 30 banks, 15,555 English rows, 0 Japanese; 1,728
    sectors replaced, 217 free. `trans check` OK. SAROO-backend run
    `renderer/run15-disc1` shows the SK0101 English as before
    (`research/renderer/pack-v9-run15.png`); no control-word row is in the
    opening, so the passthrough itself has not been seen on screen (host
    tests cover it: `tests/test_sakura_wars_2_bank.py`, 6 pass).
  - disc 1 experimental `pack/v9x` (plus BTSFONT, MGFONT; render path
    untraced), SHA-256
    `427e94d3bea2abada1f42446a86e1e42021cc7f9abb9a90c89621d2ff9b33a6c`.
  - disc 2 `pack/disc2-v2/sakura-wars-2-disc2.eng`, SHA-256
    `a0fd0e5ffc9e443061210e4b8f2d8a076bd294ffa3967ad2a10a644eadaf5f51`
    (3,869,696 bytes): 38 banks, 15,587 English, 7 control-only; 1,889
    sectors replaced, 184 free; largest font 813 cells (SK0702).
    `trans check` OK; emulator boots to the "insert disc 1" screen only.
  - disc 3 `pack/disc3-v2/sakura-wars-2-disc3.eng`, SHA-256
    `c721eaf66dbbcfdd4106e921f519a867b77791f36b16c141857a564e31526cc4`
    (996,352 bytes): 12 banks (SK1305 = renamed SK1304 rows, SK1306),
    3,404 English, 0 Japanese; 486 sectors replaced, 249 free. `trans
    check` OK; emulator boots to the "insert disc 1" screen only.
  Nothing tested on hardware; no voiced line listened to.

- UNCERTAIN pass and on-screen control test (2026-11-09, same session):
  `tools/clear_notes.py` now also clears boilerplate notes on rows a
  reviewer read and kept (872 cleared: menu-choice, speaker-inferred,
  no-script-hint, item-description notes). Six Sonnet resolvers then read
  the remaining 592 UNCERTAIN rows with their neighbours and settled all but
  24: 568 confirmed or fixed (about 110 text/speaker changes: Saki for the
  SK0202 "Visitor" rows; Burai-gumi codes 24/25/26 in SK0602, SK0605,
  SK1105, SK1202, SK1203; code 17 = Kiou and 21 = the Elder across SK0403
  and SK0701 (the drafter had Kyogoku/Kiou swapped); the photo-shop clerk
  line is "Clerk" in all 34 banks; over-compressed "cut to fit" rows in
  SK0101, SK0103 and SK0403 re-fitted with their clauses restored; voice id
  19 is a shared ensemble clip, speaker "Everyone"). The 24 left name the
  evidence that would settle them (audio, the running game or a glyph
  bitmap): MGFONT:226 メ〜トロ, SK0103:272, SK0206:1095, SK0401:148,
  SK0404:4 和豊 reading, SK0602:1452, SK0605:525, SK0702:279 (a developer
  string), SK1004:550, SK1006:365, SK1007:40/43 菌, SK1101:199/279,
  SK1303:99/382/383/437/566-568/893, SK1304:81, SKCM05:28 Kurogane.
  Game typos confirmed from the cells: だれど (SK0402, SK0501, SK0602,
  SK0702), 懸命 for 賢明 (fortune slips), だす (SK0000). Six rows whose
  original has no visible glyph (empty or `{FFFA:1}`) are `control-only`
  now (13 in all). Totals: 34,956 rows, 34,943 English, 13 control-only,
  24 UNCERTAIN; `translationStatus` 31,395 `agent-reviewed-unchanged`,
  3,548 `agent-reviewed`.
  On-screen test of the control passthrough: an emulator-only test pack
  (`build/sakura-wars-2/pack/test-ctrl`, SK0101 record 0 rewritten as
  "Yesterday's storm {FFFB:90}feels like a lie. The {SP}cherry trees
  {FFFB:90}held on.") typed and displayed cleanly in the SAROO-backend
  emulator (`research/renderer/ctrl-test-run18-074.png` mid-typing,
  `-076.png` complete): the two FFFB pauses did not disturb the text and
  the `{SP}` cell shows as a gap. The first attempt showed the blank cell
  as two box glyphs because it fell on an odd column; `wrap_english` now
  pads a blank cell onto a pair boundary (test added). The pause lengths
  themselves were not measured (2-second screenshots).
  Packs rebuilt: disc 1 `pack/v10/sakura-wars-2-disc1.eng` SHA-256
  `001480b0ac84b3ec79c058404b126f07132e5693beeeef58113454ba4d692a05`
  (3,537,920 bytes; 30 banks, 15,553 English, 2 control-only, 1,727
  sectors, 218 free, max 799 cells; `trans check` OK; SAROO run
  `renderer/run19-disc1`, `research/renderer/pack-v10-run19.png`);
  experimental `pack/v10x` (plus BTSFONT/MGFONT) SHA-256
  `a3d7dc484f1f9867566b2594f2208544e1932a545b1c880fab494a02b7562623`;
  disc 2 `pack/disc2-v3/sakura-wars-2-disc2.eng` SHA-256
  `144db8f143945c84646c58832a6543f0fc2896e6fca0620674e342e98742f489`
  (3,869,696 bytes; 38 banks, 15,584 English, 10 control-only, 1,889
  sectors, 184 free, max 813 cells; `trans check` OK); disc 3
  `pack/disc3-v3/sakura-wars-2-disc3.eng` SHA-256
  `1a5688dc606ebccdb045ba37194059f9446e5b764e385c385a69df158c39e0e5`
  (996,352 bytes; 12 banks, 3,401 English, 3 control-only, 486 sectors,
  249 free; `trans check` OK). Host tests: 6 pass. Discs 2-3 still boot
  only to the "insert disc 1" screen in the emulator; nothing on hardware.

- Last verification steps (2026-11-09): (1) Pause timing: quarter-second
  screenshots of the test line (`renderer/run20-pause`,
  `research/renderer/ctrl-test-run20-pause-sheet.png`) show the typewriter
  stalling about 1.3 s (consistent with a 90-frame FFFB pause) but about
  four cells after the token's position in the stream, and the second
  pause's stall is shorter and less clear; so FFFB pauses do take effect
  from a rebuilt English row, while their exact on-screen placement is
  not understood (the renderer may run a few cells behind the stream).
  (2) A disc 2 bank on screen: the rebuilt SK0702 (813 font cells, the
  largest on disc 2) was written over SK0101's directory entry on an
  emulator-only disc 1 test image (`renderer/disc2bank-test`, stock
  backend, `run21`); the game loaded it and rendered its English through
  the dialogue box with all pair cells intact
  (`research/renderer/disc2bank-sk0702-run21.png`; the background is wrong
  because disc 1 lacks the scene art). This shows the disc 2/3 banks go
  through the same renderer and the 813-cell font fits; it does not show
  disc 2 played from its own pack, which still needs a save at the disc
  boundary. (3) Glyph bitmaps rendered for six OCR-type doubts: 維震
  (SK1303:99, a deliberate quiz distractor), 口頭部 (SK1101:279) and 懸命
  (SK0206:1095, game typo for 賢明) are confirmed and their notes cleared;
  鷲 (SK1303:437, low confidence), 豊 (SK0404:4, reading) and 藤
  (SK0602:1452, meaning) are confirmed as glyphs but stay UNCERTAIN. 21
  UNCERTAIN rows remain, each needing audio or the running game.
  Packs v10 / disc2-v3 / disc3-v3 were rebuilt after the note edits and
  are byte-identical (same SHA-256s as above). Five SK1303 attack-name
  options were then downgraded from UNCERTAIN to plain notes (standard
  on-yomi romanisations, distinct options, no furigana available locally):
  16 UNCERTAIN rows remain.

Next actions, in order: test the disc 1 physical-disc pack (on the card since
2026-11-30) on a console with the real disc (record pack hash, MCU build, and
whether text is still English after the first battle); hardware test of pack
v10 (disc 1) by the user
(SAROO SD image route; record pack hash and MCU build); reach disc 2/3
banks and a control-word row on screen (save at the disc-1 ending or
drive the disc-swap flow in the emulator) to confirm the FFFA/FFFB
passthrough and the prefix/name/suffix join; decide whether
BTSFONT/MGFONT render through the dialogue grid before shipping v10x; the
16 UNCERTAIN rows (each names the evidence it needs); listening confirmation on the voiced lines; find the
choice/LIPS window and name plate limits; run `transcribe_movies.py` for
discs 2 and 3.
Tools: `tools/extract_text.py`, `identify_glyphs.py`, `glyph_sheets.py`,
`export_rows.py`, `merge_drafts.py`, agent briefs in `tools/briefs/`, `build_bank.py`, `build_sd.py` (needs `CROSS_COMPILE`), `build_disc.py` with `runtime/disc.c` (physical-disc packs, needs `CROSS_COMPILE`), `transcribe_movies.py`. Speech environment used:
`build/evangelion/speech-env` with `build/speech-models` (medium).

# Purchase feasibility checkpoint (2026-11-05)

2026-11-05. User narrowed the investigation to whether buying a physical copy
for a native physical-disc + SD English translation pack is justified.

**Purchase assessment: GO as a translation-development project**, using the
same reasonable-engineering-feasibility standard as Evangelion GS-9051.
Confidence is lower than Evangelion: Sakura Wars 2 has static native load and
text/font leads, but no live movie clock observations or proven English path.
This is not a working translation, delivery commitment, or physical hardware
compatibility certification. The earlier hold recommendation incorrectly
required an implementation milestone for a feasibility purchase decision.

The affirmative judgment is an engineering inference from native filename-load
boundaries, indexed scenario text/font resources, organized original-disc
media, and an identical main executable across the selected three Rev A discs.
Those provide a credible route to game-specific SD-resident English data while
original audio/video remain on disc. No demonstrated dependency on full-disc
replacement or expanded cartridge RAM was found. A final English memory budget
and safe renderer interface are still unmeasured. GS-9169 V1.002 compatibility
cannot be inferred from the V1.004 code investigation.

## Disc changes: follow-up research

I accept manually changing the active SD translation file per disc.
That makes save, power down, install the next exact-disc pack, and fresh
cartridge boot the initial design. Native disc/chapter checks and controlled
emulator lid tests support a restart-based approach. Tests observed work RAM
being cleared and the next disc identity being loaded, for both 1→2 and 2→3.
Automatic BIOS-relaunch pack installation is not supplied by the current menu
boot path. The shared product/version filename also needs the correct per-disc
checksum, so manual selection is meaningful. No complete boundary save/load or
English pack continuation has been tested. See the [disc-change research](research/swap/README.md).

## Verified local media

Original ZIPs are under `/path/to/redump/`.
All 14 Sakura Taisen 2 archives were streamed completely, computing member
SHA-256 and validating ZIP CRCs. These include one demo, five Rev A pressing
archives spanning three discs, and eight initial-release pressing archives
spanning three discs. See `research/archive-identities.json` for exact paths,
track sizes, hashes, IP identity and boot CRCs. ZIP labels are retained as local
archive labels, not independently authenticated physical ring codes.

Retail initial-release images identify as GS-9169 V1.002; Rev A images identify
as GS-9169 V1.004. The demo is 6106864 V1.001. The product number alone cannot
select hook offsets or establish what pressing a seller will ship. The supplied
eBay URL could not be fetched; listing contents/pressing were not verified.

The extracted analysis set is in `build/sakura-wars-2/disc1` through `disc3`:
Rev A disc 1, Rev A disc 2 (10M, 11M archive label), Rev A disc 3 (12M label).
All three IP headers date 19980324 and declare CD-1/3, CD-2/3, CD-3/3 respectively.
Their boot CRC32 values are 0480f70d, 624c361f, f6d88b2e.
Their 549,968-byte SAKURA.BIN is byte-identical, SHA-256
`d99677c92a7f757f7f07a8168ce18ca2e3512c7e5a633ddea52879fa81343b0f`.

The selected discs have 1,627 / 1,753 / 1,666 ISO entries. Of these, 1,042
same-path resources (108,397,410 bytes) are identical across all three.
The three same-path differing resources are SAKURA1/OPCPK.BG,
SAKURA1/TTL2CGB.BIN and SAKURA5.INF. Other paths are shared by only two discs
or specific to one disc. Each disc's ISO includes a CDDA-track alias outside
the data-track extent; it was recorded, not incorrectly hashed as data.
`research/disc-inventory.json` holds file FADs, sizes, hashes, and comparisons.

## What makes the decision conditional

The native loader and custom text/font resources are substantive reverse-
engineering leads. They do not yet establish a safe text rendering hook,
English glyph mapping, translated bank layout, or preservation through code
reloads. The runtime investigation found overlay/code reload behavior that
must be accounted for. Movie resources and voice banks are organized enough
to probe, but a filename or debug string does not establish a movie clock or
timed-choice contract. See the bounded reports in `research/runtime`,
`research/formats`, and `research/lifecycle` for evidence and uncertainty.

There is no measured final English resident/active-bank budget yet. Original
movie, voice, archive and reconstructed-file sizes do not measure that budget.
No storage-capacity impossibility has been established.

Current platform contract remains BLOB 0x02800000, maximum 8 MiB. Physical-disc
reads cannot use FILE/FMAP replacement or MCU cue writes. Source inspection in
saroo-macos confirms physical-disc trans_open copies the BLOB then resets its
pack session; an on-demand asset service would require new generic firmware
work. Neither larger RAM nor such a service was implemented or tested here.
Unverified AA24 board support cannot be assumed. Do not raise PACK_MAX as a
shortcut. All game-specific code belongs here, not in generic firmware.

## Next implementation evidence gates

The purchase recommendation does not require an already working English pack.
Before claiming runtime support, prove one independently authored English message using the game's native
text/font interface on the exact local revision in an emulator. Record source
bytes and guard every installed code site. Then verify that the hook survives
scene/overlay reload, preserves voice/input/choice timing, and rejects the wrong
revision. Before promising full multi-disc coverage, trace and test the actual
disc-swap/reload lifecycle and memory ownership. Hardware testing is a further
separate requirement for claiming physical Saturn support.

No English runtime or .lang was produced. The initial investigation was static;
the follow-up ran stock emulator boots and controlled lid/relaunch tests, not
full chapter-boundary gameplay. No editor changes, screenshots, listening, or
hardware tests were performed. Existing editor
projects are unrelated Rayearth work and were untouched. No source media was
modified or distributed. Other games' untracked directories were preserved.

## Reproduce the identity and shared-resource checks

From the repository root, with the local media still available:

```sh
python3 games/sakura-wars-2/research/inventory.py archives '/path/to/redump' /tmp/sakura-archives.json
python3 games/sakura-wars-2/research/inventory.py selected build/sakura-wars-2 /tmp/sakura-selected.json
```

Both commands were run successfully during this investigation. The probes are
read-only and emit metadata/hashes; extracted media in build/ is regenerable.
