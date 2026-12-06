# Sakura Wars 2 dialogue text sources

Japanese source rows for GS-9169 V1.004 (Rev A discs 1-3), exported
2026-11-08, with agent-written English in `text` for all 86 banks
(2026-11-09: 34,943 of 34,956 rows; 13 rows have no visible text;
16 UNCERTAIN notes left after a resolver pass and bitmap checks). Only SK0101 has been seen on screen (emulator);
nothing on hardware. See the game README for totals, packs and doubts.

## Bank format (static, from the files; interpreter not traced)

Found by structure in 87 distinct files: 83 `SAKURA1/SK*.BIN` scenario banks
plus `SAKURA1/BTSFONT.BIN`, `MGFONT.BIN`, `PCM.BIN`, `EDMAC.BIN` (identical
on all three discs). Disc 3's `SK1305.BIN` is byte-identical to `SK1304.BIN`
(deduplicated into SK1304.json; disc 3 has no SK1304). `SK1306.BIN`
(disc 3, 11 messages, the post-ending thank-you screen) was added on
2026-11-09 once the parser understood control arguments. SK0204, SK0305,
SK0707 and SK1103 have zero messages.

- Header: six BE32 words: script offset, `0x18` (index table), message table
  offset, message words offset, font offset, font byte size. The file ends
  after the font.
- Message table: BE32 word count N, then N-1 BE32 offsets in BE16 words from
  the message section.
- Message words: per-bank glyph numbers. `FFFE` line break, `FFFF` end.
  Control words (976 uses, meaning inferred from position, not traced):
  `FFFC n` at the start of a message (n = 3, 5, 6 ...; a text mode or
  speed), `FFFB n` inside or after the text (n = 10, 30; a pause),
  `FFFA n` at the end (n = 1-180, a frame delay before auto-advance) and
  `FFFD` as a bare end flag (auto-advance, on the 15 runtime-inserted name
  strings per bank). FFFA/FFFB/FFFC take one argument word; the exporter
  shows them as `{FFFA:90}`, `{FFFD}`. Until 2026-11-09 the argument was
  read as a glyph, which left those rows Japanese and would have renumbered
  the argument in rebuilt banks; both fixed (`extract_text.parse_bank`,
  `build_bank`).
- Font: 16x16 4bpp cells, 128 bytes, numbered by first use in the bank.
  Palette entries 1-3 are the fill, 6-7 the inner edge, the rest outline.
- Script section: statements end with `7FFE`, `Cnnn` pushes a constant.
  Operation `0103` takes (message number from 1, voice number or 0) and
  `0102` before it carries what look like speaker/portrait arguments
  (first argument 9 on Yoneda's voiced lines, 57 on Ogami's unvoiced lines in
  SK0101). Rows carry these as `scriptHint`; they are leads. The hints on the
  four non-SK banks are probably meaningless. `0FFC` looks like choice lists.

Totals: 34,956 messages, 687,459 glyph uses (control arguments no longer
counted), 1,726 unique glyph cells.
Disc 1 only: 31 banks / 15,406 messages; disc 2 only: 39 / 15,594; disc 3
only: 11 / 3,244; shared: 5 / 701.

## Files

- `<BANK>.json`: `roo-translation-batch`, one row per message. `original` is
  Japanese with `\n` between lines, `glyphs` the bank's glyph numbers (hex,
  `/` between lines) for a future fail-closed rebuild, `sourceId` the bank
  SHA-256, `uncertainGlyphs` the count of characters from a weak reading.
  `text` is empty until translated; re-export keeps `text`, `note`, `speaker`
  when the glyph sequence is unchanged.
- `glyph-map.json`: one entry per unique cell, keyed by SHA-1 of the cell.
- `glyph-review.json`: a Sonnet agent's visual reading of 682 doubtful cells
  from contact sheets (158 changed, 524 confirmed; 2 low confidence: cell
  1668 菌? and 1702 鷲?). Not checked against the running game.
- `drafts/`: English draft batches (`<BANK>_<start>-<end>.json`) from
  Haiku drafters and review files (`<BANK>_review_<start>-<end>.json`, one
  entry per changed row with a one-line `reason`) from Sonnet reviewers,
  both merged into the bank files with `tools/merge_drafts.py` (reviews
  with `--replace --status agent-reviewed`), then `tools/clear_notes.py`
  and `tools/normalize_rows.py --promote`.

## Reading status

Characters come from Apple Vision OCR line votes (1,043 cells, 85% of uses,
`ocr-strong`, not individually looked at) plus the bitmap review above (680
cells). Known risk left: dakuten/handakuten and rare-kanji lookalikes among
the `ocr-strong` cells; letters are exported as ASCII though the cells are
full-width. The SK0101 opening reads cleanly.

## Regenerate

```sh
python3 games/sakura-wars-2/tools/extract_text.py --image DISC1.cue --image DISC2.cue --image DISC3.cue --out build/sakura-wars-2/text
python3 games/sakura-wars-2/tools/identify_glyphs.py --dir build/sakura-wars-2/text --per-glyph 10   # about 7 minutes
python3 games/sakura-wars-2/tools/glyph_sheets.py                                                    # review sheets
python3 games/sakura-wars-2/tools/export_rows.py --dir build/sakura-wars-2/text --out games/sakura-wars-2/text
```

`glyphs.bin` SHA-256 `02966d7332d33025cc1d83a2757b5a084137098135c9813e4ec51394755832b6`.

## Glyph-map corrections (2026-11-09)

Two bitmap-review readings were wrong and were found when a translation
made no sense in context; the parent rendered the cells from the original
font and corrected `glyph-review.json`, then re-exported all banks:

- cell SHA-1 `0ea79d64...` (129 uses): 茶, not 菜 (お茶, 紅茶, 麦茶, 無茶, 茶わん).
- cell SHA-1 `ea490e77...` (12 uses): 揮, not 挿 (指揮官, 発揮).
- cell SHA-1 `718a196c...` (17 uses): 襲, not 裝 (襲撃, 襲ってきた).
- cell SHA-1 `5309f257...` (5 uses): 奮, not 蛮 (興奮).
- cell SHA-1 `445e9c1d...` (1 use, SK0302:97): 這, not 違 (まるで這って); an
  earlier bitmap review had called it a thin duplicate of 違.

The "3 messages with a weak character" count is unchanged. Other
bitmap-reviewed cells may hide the same kind of error; a translator who
meets a character that makes no sense should render the cell (see the
`glyphs` field and the bank font) rather than guess.

After merging drafts or reviews, run `tools/normalize_rows.py` (see its
docstring) so speaker names, item text, proper nouns and the honorific
rule stay consistent across banks.

English text may carry `{FFFB:10}`-style tokens where a control word sits
in the middle of the original (leading/trailing ones are copied by the
builder) and `{SP}` for one blank cell, used at the start of the suffix row
after a runtime-inserted name so the name and the suffix do not touch.

English status per bank is in `translationStatus`: `agent-draft` (drafting
model, unreviewed), `agent-reviewed` (changed by a reviewer),
`agent-reviewed-unchanged` (read by a reviewer, kept), `left-original`.
