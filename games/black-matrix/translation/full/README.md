# Full-game scenario translation batches

These files are the English source for every scenario dialogue record that the static VM walker finds. They exclude the records covered by the older reviewed row files in `translation/`. They are first drafts made from shape-matched transcriptions. Nothing here has been reviewed against audio or checked on hardware.

## Workflow

1. `python3 games/black-matrix/research/full_batches.py prep` writes the Japanese inputs to `build/black-matrix/full-batches/batch-NNN.json`. These are local only and must never be committed.
2. A translator writes `games/black-matrix/translation/full/batch-NNN.json`. It has the same file name and covers every record in its input batch.
3. `python3 games/black-matrix/research/full_batches.py check games/black-matrix/translation/full/batch-NNN.json` encodes each record with proportional layout and word wrap against the original disc. It must report 0 failures and 0 untranslated records.
4. `python3 games/black-matrix/research/full_batches.py assemble` expands every record to all of its walker locations and writes `build/black-matrix/full-rows/full-rows.json` for `build_sd.py --rows`.

## Output entry format

Write one entry per input record. Copy `source_sha256` exactly.

- `{"source_sha256": "...", "english": "One string of dialogue."}` is the usual form. The builder word-wraps it across the record's text lines by pixel width. Use `\n` only for a deliberate hard break.
- Add `"speaker": "Guard"` when the first Japanese line is a 【…】 speaker label. Take the name from `glossary.json`.
- When the record has more than one separate text region (text lines separated by a control-only line), use `"english": ["first region", null, "second region"]`, with `null` where the control line sits.
- `"english_lines": [...]` gives one entry per Japanese line, exactly as many lines as the input. Use `null` for a line to keep it byte for byte. Use it for:
  - any line that mixes text with a dynamic name, such as `【【f100 dynamic name】】`. Use `null` to keep it byte for byte, or write `{f100}` placeholders (see "Inline dynamic tokens");
  - opcode 32 records with `"english_lines"` only when `english_columns` does not fit (see "Opcode 32 menus"). Keep every option starting where its Japanese option starts and in the original order.
- Empty Japanese lines stay empty automatically. Don't include them in `english`.
- `"notes"` is optional. Put `UNCERTAIN: ...` there for any doubtful reading, guessed kanji or unclear meaning.

## Reading the Japanese

- `⟦hex:字?⟧` marks a low-confidence glyph guess from shape matching. Use the context to choose the intended character, and note it if you're unsure.
- `【f100 dynamic name】` is the player's name, inserted at runtime. `【f2xx dynamic value】` is a runtime value. Never translate or move either.
- Leading full-width spaces are the game's indent convention. Ignore them.

## Style

Follow `games/black-matrix/translation/glossary.json`. Write natural, compact English, use printable ASCII only, and keep each speaker's register consistent. If English doesn't fit, shorten the wording. Never drop meaning silently; note it instead.

## Inline dynamic tokens

A line that holds native controls can now be translated instead of kept. Write a placeholder where each control sits. The placeholders are opt-in by content: a row with none behaves exactly as before.

- `{f101}`, `{f100}`, `{f200}` (any `{fNNN}` with a first digit 1 or 2) stand for exactly that control token.
- `{name}` stands for whichever `F1xx` dynamic reference is at that position, `{style}` for any `F2xx`, `{ctrl}` for either.
- The count and order must match the Japanese: the number of placeholders must equal the number of controls on the line (`english_lines`) or in the lines being rewritten (wrapped `english`, where words move between lines, so the k-th placeholder takes the k-th control). The builder keeps the original control tokens in order and fails on any mismatch or on a placeholder whose kind differs from the control.
- Each text segment between placeholders is encoded on its own: a proportional tile run, or pairs, or native cells. Spaces next to a placeholder count, so write `"{f101} wrote today"` and `"Hello, {name}!"`. The segment before a control ends on a tile boundary, which can leave up to 15 px of slack before a name.
- Fit is counted in columns. The consumer draws an `F1xx` reference as one cell per character of the runtime string (the string's count word, 0x0604d174 with the table at 0x0608c048), one 13 px column each, and an `F2xx` as nothing. The builder reserves 8 columns for every `F1xx` (the player name buffer; a string slot holds at most 9). A line with a reference therefore holds fewer tokens: name + text must stay within 16 columns (the 17th column takes punctuation glyphs only). Override per row with `"dynamic_columns": 5` or `{"default": 8, "f101": 5}` (1 to 9) when a shorter name is certain.
- The native line widths are only a total. Text that needs more tokens than its Japanese line had takes the tokens back from padding on other lines; if no line has padding to give the build fails with the count. Padding that cannot fit goes after the last line as before.
- Speaker label `【{f100}】`: when the Japanese label line is `【`, `F100`, `】` the English label can be `"speaker": "{f100}"`. The brackets are dropped and the line is padded with native blanks to the original 3 tokens. Write `"[{f100}]"` only if the brackets are wanted; they must be mappable ASCII.

## Opcode 32 menus

An opcode 32 record is a menu of P items. The scenario handler stores 10 as the cells per item and the record has exactly P x 10 tokens on one line (menus on the disc: 2 to 7 items). The menu draw routine (0x0604e77c) starts a new item every 10 cells, draws cell n of an item 13 px x n from the item's left and stacks the items 12 px apart, so each item is its own 10-cell row. The 17-column dialogue rule does not apply, and controls (`>= 0xF000`) are not drawn. Menus have no wrapping.

`"english_columns": [["Option 1", "Option 2"]]` has one entry per record line (always one for menus). The entry lists one option per Japanese option, in order, or is `null` to keep the whole line. An option starts where its Japanese option starts: the first non-blank token of its 10-cell item. It is encoded inside the span from that cell to the end of the item (proportional: `span x 16` px, native or paired: its characters) and padded with native blanks. An option that does not fit the span fails and names it. `null` for one option keeps that item byte for byte. Items that are all blank stay blank and take no entry.

Items are cut on the 10-cell grid, not by blank runs. The disc has items with no blank between them (`...努力する` then `彼らに殺される?`) and an item with an inner blank (`神々達の歴史 上巻`), which a blank-run scan would split or merge. `"item_cells"` overrides the 10 for a record whose width is not a whole number of 10-cell items.

The `full_batches.py` `check` and `assemble` pass `english_columns`, `dynamic_columns` and `item_cells` through to the builder.
