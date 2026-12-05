# Rayearth game-text translation sources

Current user-approved terminology (6 November 2026): **Rafaga, Lairy,
Caldina, Ceres, Windam, Shidou, Jimny**, and **Mashin**. Keep **elevator**
and US spelling forms. This instruction supersedes the older Windom
preference and spelling recommendations recorded below. See the
[terminology policy](../reviews/2026-11-06-neutral-english/terminology-policy.json)
and the review (`reviews/2026-11-06-neutral-english/REVIEW.md`, kept local because it quotes the Japanese script).

Preserve the Japanese release's tone, quirks and occasional awkward English.
For names, prefer source-supported official English spellings (licensed
English anime/manga or the matching USA game record) over an invented phonetic
romanization. Record the exact release/source; different localizations can
disagree. USA-only renamed characters/items are separate localization changes,
not automatic spelling corrections. Any USA-sourced overwrite
of these translations requires explicit user approval; keep proposed changes
separate until approved. See [the release comparison](ENGLISH_COMPARISON.md).

The user approved the current-anime spellings **Hikaru Shidou**, **Ceres**,
and **Windom** for `WINMSG.BIN` rows 9:0, 9:1, 48:0, and 49:0. The official
[current anime character page](https://rayearth-anime.com/character/) uses
these spellings. USA records 9 and 48 also use Shidou and Ceres; USA record 49
uses Windham, so Windom follows the user's stated current-anime preference.
No other USA-derived wording changes are approved.

These are our English drafts translated from the Japanese 4M disc
`GS-9018 V1.007`, not copied from the US release. Stable row IDs correspond to
message file, record and extracted text line; record/line numbers start at 0.

- `INITMES.json`: all 68 extracted setup, save-system and location lines in
  `ADV/INITMES.BIN`.
- `WINMSG.json`: all 148 extracted menu/help, item and location lines in
  `WINMSG.BIN`.

Low-cost agents prepared the drafts and viewed the local source glyph contact
sheets. Parent review corrected uncertain kanji, continuation wording and
repeated names. The first solid-mask preview merged strokes and shadows;
review used contrasting low/high palette indices to separate them. Those
colors are illustrative, not a verified game palette. Original bitmap and
record bytes are unchanged. Other English names remain provisional; the approved exceptions above have
recorded English-source evidence. `glyph-reviewed` describes Japanese
source review, not in-game layout or hardware validation; see each row’s notes.

These two files cover 216 of 37,298 extracted lines. Other message files are
still untranslated. A combined UI export now rebuilds these rows into
`INITMES.BIN` and `WINMSG.BIN` replacements and includes the existing opening
movie subtitles in one v2 FMAP pack:
[`Rayearth-approved-names.eng`](../../../build/combined-export/Rayearth-approved-names.eng).
It replaces 34 sectors in two runs and passed `tools/trans check` against the
matching cached CUE. Thirty-six translated rows exceed the approximate
17-tile layout width and need visual review. No agent reproduction, hardware,
or new emulator test was performed. The user later reported a black screen
after pressing Continue and waiting several minutes; the installed pack and
device details are not confirmed. See the
[Continue black-screen report](../../../docs/RAYEARTH_CONTINUE_BLACK_SCREEN.md).
These menu/system drafts are not a full-game translation.

See [the editor workflow](../../../docs/TEXT_EDITOR.md) for the deterministic
batch assembly command, JSON import semantics, combined pack behavior, and
artifact status. The assembler reads a saved project, preserves raw source
identity, and produces an import containing only the selected batch rows.
**Import text JSON** applies these rows; **Save project** keeps the merged
result. No game audio was uploaded or newly transcribed for this text batch.

## November 2 menu pass

[Rayearth-menu-pass.eng](../../../build/rayearth-menu-pass/Rayearth-menu-pass.eng)
combines the opening captions, 263 authored message rows, and three menu
graphics files. The new [ITEMMES batch](ITEMMES.json) adds 47 shop lines
covering prices, purchases, and inventory messages. Its notes mark tentative
Japanese readings. Eleven setup, save, and settings lines were shortened to
reduce clipping risk.

[Menu graphics source](../tools/menu_graphics.py) redraws Continue, New Game,
and Mokona Theater in `ADV/INITIAL.BIN`. It also redraws the RAM choices,
empty slot, unavailable slot, and location names in `ADV/LOADETC.BIN`, plus
settings and control labels in `2NDWIN.BIN`. The graphics use the original
Japanese file layouts and palettes. Narrow sprites required abbreviated or
condensed labels. Several small composite sprites in `2NDWIN.BIN` still need
their placement confirmed in-game.

The text rebuild prefers tile breaks at word boundaries and draws continuous
lines where their bitmaps fit the source allocation. The export audit counts
five continuous message rows and 30 runs wider than the approximate 17-tile
threshold. The menu sprites have continuous spacing within each label.

The [saved review project](../../../build/rayearth-menu-pass/Rayearth-menu-pass.roo.json)
merges the message text into the previous project. To regenerate the pack,
export the saved project through the editor, then run the graphics overlay
from the repo root with the matching CUE and a new output path.

```sh
PYTHONPATH=.:tools python3 games/rayearth/tools/menu_graphics.py \
  JP.cue text-and-movie.eng -o Rayearth-menu-pass.eng
PYTHONPATH=.:tools python3 tools/trans check Rayearth-menu-pass.eng JP.cue
```

The [graphics-only diagnostic pack](../../../build/rayearth-menu-pass/Rayearth-menu-graphics-only.eng)
combines those menu sprites with the same opening captions. Both packs passed
the matching-disc check. The live editor and Continue transition were not
tested in this pass.

## First dialogue pass

The [dialogue pack](../../../build/rayearth-dialogue/stage01/Rayearth-dialogue-pass.eng)
adds 350 authored rows in eight files from `STAGE01` through `STAGE03` to
the menu pass. This includes all 205 extracted rows in the Tokyo Tower
area file `STAGE01/ST010.MSG`. Other scenes cover Hikaru's dog, the trio's
arrival and introduction to Clef, and several early scenes with Zagato.
The dialogue batches live in the `STAGE01`, `STAGE02`, and `STAGE03`
subdirectories. Notes record provisional OCR readings. Six standalone
heart glyphs stay in their original form, and isolated repeated fragments
still need runtime context. `STAGE01/EV910.MSG` and `EV911.MSG` contain
event-test messages and were set aside pending evidence of player access.

The [saved dialogue project](../../../build/rayearth-dialogue/stage01/Rayearth-dialogue-pass.roo.json)
uses the cached Japanese 4M CUE and retains the previous media, tracks and
runtime profile. The [rebuild audit](../../../build/rayearth-dialogue/stage01/dialogue-audit.json)
records each dialogue file's glyph budget, approximate line width and pack
hash. The project was merged on disk. No live editor or emulator session
was available for verification, and the hardware Continue report remains
open.

To resume, use the saved dialogue project or the newest editor backup and
import the stage batches with `tools/assemble_text_translations.py`. The
local `build/rayearth-dialogue/stage01/build-dialogue-pass.py` assembles
the stage batches against the menu checkpoint and overlays their sectors
onto the validated menu pack. The next story file in the Stage 02 group
is `STAGE02/EV006.MSG` (151 extracted rows).

## Second dialogue pass

Use the [pass 02 checkpoint](../../../build/rayearth-dialogue/pass02/final/Rayearth-dialogue.roo.json)
and its [pack](../../../build/rayearth-dialogue/pass02/final/Rayearth-dialogue.eng).
The saved project keeps the latest dialogue and menu edits, plus the 173
caption rows and review metadata from the saved movie review. The pack
keeps the prior opening runtime and its 11 enabled captions.

[The checkpoint builder](../tools/build_dialogue.py) reads the stage
batches and reuses them across files only when the extracted raw records,
row indices and source glyph sequences match. It rebuilds each file against
the matching CUE and rejects conflicting English already present in the
input editor project. The [audit](../../../build/rayearth-dialogue/pass02/final/audit.json)
lists the reused files, remaining extracted rows by file, byte budgets and
layout warnings. Remaining row counts include source symbols and uncertain
fragments. They are a workload inventory rather than a count of confirmed
player-visible untranslated lines.

Run from the repo root with the latest saved project, the matching menu
pack, and a new output directory. Reconcile any reported editor conflicts
before retrying.

```sh
PYTHONPATH=.:tools python3 games/rayearth/tools/build_dialogue.py \
  --project CURRENT.roo.json --pack MENU.lang --image JP.cue --out CHECKPOINT
PYTHONPATH=.:tools python3 tools/trans check CHECKPOINT/Rayearth-dialogue.eng JP.cue
```

For the next area pass, `STAGE05/ST050.MSG` and `STAGE05/ST051.MSG` each
have 121 extracted rows. Their OCR strings agree at 116 positions, but the
files are outside the exact-match reuse group. Compare the glyph sequences
and scene context, and author the differing rows separately.

## Third dialogue pass

The [pass 03 pack](../../../build/rayearth-dialogue/pass03/final/Rayearth-dialogue.eng)
and [saved project](../../../build/rayearth-dialogue/pass03/final/Rayearth-dialogue.roo.json)
add both versions of Presea's workshop, Rafaga's training scenes, and
Ferio's introduction and early forest dialogue. The workshop variants
use shared English where their source wording agrees. Each rebuild uses
its own original records and control bytes. See the
[coverage audit](../../../build/rayearth-dialogue/pass03/final/audit.json)
for the remaining extracted rows and file budgets.

The [Rafaga area draft](drafts/STAGE06/ST060.json) contains 100 additional
rows. The partial rebuild needs 67,631 bytes and has 63,308 bytes available.
Keep translating the remainder to free unused Japanese glyph tiles, then
retry the rebuild before moving the batch into `STAGE06`. All six area
variants have the same glyph sequence at each record and line. The builder
has an explicit mapping for these files and preserves each one's own
control stream when it rebuilds them.

## Fourth dialogue pass

The [pass 04 pack](../../../build/rayearth-dialogue/pass04/final/Rayearth-dialogue.eng)
and [saved project](../../../build/rayearth-dialogue/pass04/final/Rayearth-dialogue.roo.json)
add the Rosen area, Ferio's remaining early forest scenes, Spring Eterna's
entrance and several Stage 09 events. The Rosen area batch has 462
translated rows, applied to all six variants. Ten extracted entries per
variant remain in their original form. Four are shared opening fragments
or symbols. Six are isolated glyphs in records 166–168 whose role is unclear.
The draft slices remain under `drafts/STAGE06` for their source-reading notes.
The production batch is `STAGE06/ST060.json`.

The [coverage audit](../../../build/rayearth-dialogue/pass04/final/audit.json)
tracks authored rows, matching variants and byte budgets. It counts reused
rows in each file where they are packed. The game still needs runtime
verification, including the Continue transition and the flagged dialogue
fragments. Stage 09's area scripts are a large remaining group. Compare their
records and glyph sequences before drafting duplicate variants.

`STAGE09/ST090.MSG` has 710 extracted rows. The other six Stage 09 area
files share 702–707 of its glyph sequences at the same record and line
positions. Draft the canonical area text first, then verify the context of
the matches and translate the differing rows separately. The Stage 06
whole-file mapping requires complete glyph agreement and cannot be used
for these Stage 09 variants as-is.

## Fifth dialogue pass

The [pass 05 pack](../../../build/rayearth-dialogue/pass05/final/Rayearth-dialogue.eng)
and [saved project](../../../build/rayearth-dialogue/pass05/final/Rayearth-dialogue.roo.json)
add the seven Stage 09 area files, Rukino's encounters, Fuu's escape,
and the swimming tutorial. Stage 09 has one canonical batch and six small
variant batches. The builder checks the source glyphs at the corresponding
record and line before sharing English. The variants supply their own
translations for differing runs, including lines split at different places.
Each rebuilt file keeps its own control stream. Four opening symbols or
fragments per variant retain their source glyphs. The
[coverage audit](../../../build/rayearth-dialogue/pass05/final/audit.json)
counts reused rows per file and lists any width warnings.

The three Stage 13 drafts under `drafts/STAGE13` cover 455 story rows.
A trial with the shared title added and two inline heart symbols removed
used 59,071 of 59,104 bytes. It flagged 57 runs above 17 tiles. Review
the layout and rebuild both `ST130.MSG` and `ST133.MSG` before packing
that area. Their source glyph sequences agree at all 460 positions, and
the builder already has a mapping to keep their respective control streams.

## Sixth dialogue pass

The [pass 06 pack](../../../build/rayearth-dialogue/pass06/final/Rayearth-dialogue.eng)
and [saved project](../../../build/rayearth-dialogue/pass06/final/Rayearth-dialogue.roo.json)
add the Stage 11 manor, Stage 13's coastal area and the Stage 15 return
to Rosen. The Stage 11 alternate supplies two changed lines. Stage 15
reuses English for complete records with matching Rosen glyph sequences
and has separate English for its changed dialogue. The builder keeps the
original control stream in each version. Two Stage 09 lines were shortened
after checking all variants. See the [coverage audit](../../../build/rayearth-dialogue/pass06/final/audit.json)
for source hashes, remaining rows and width warnings.

The [Stage 18 Rosen draft](drafts/STAGE18/ST180-rosen-matches.json)
records 316 lines with matching source records and consistent English from
the earlier Rosen visits. Review the remaining records and test the two
Stage 18 area variants before packing. Stage 16 drafts are being prepared
separately.

## Seventh dialogue pass

The [pass 07 pack](../../../build/rayearth-dialogue/pass07/final/Rayearth-dialogue.eng)
and [saved project](../../../build/rayearth-dialogue/pass07/final/Rayearth-dialogue.roo.json)
add the Requide and Stage 18 Rosen area scripts, the floating island
sequence, Clef's Azure Tornado lesson, and the Stage 20 fire scene.
The spell name follows the existing menu translation and was checked
against the Japanese glyphs. The [coverage audit](../../../build/rayearth-dialogue/pass07/final/audit.json)
lists file budgets, width warnings and remaining extracted rows.

The [Riley opening draft](drafts/STAGE26/ST260-riley-opening.json)
covers the first 95 story rows in Stage 26. The 684-row canonical area
has four other variants with matching glyph sequences. Check their
control streams and byte budgets after completing the canonical batch.

## Eighth dialogue pass

The [pass 08 pack](../../../build/rayearth-dialogue/pass08/final/Rayearth-dialogue.eng)
and [saved project](../../../build/rayearth-dialogue/pass08/final/Rayearth-dialogue.roo.json)
add 680 Riley Village translations across five area versions. They also
add the Riley story events, the Burst Sprint tutorial, key notices and
several Tree of Life scenes. The area versions share the same extracted
glyph sequences. The rebuild uses each file's original control stream.
The [coverage audit](../../../build/rayearth-dialogue/pass08/final/audit.json)
tracks remaining rows and any layout warnings.

The remaining [Tree of Life event draft](drafts/STAGE27/EV04C-layout.json)
passed its file budget and width check. It is ready to include in the next
combined build. Stage 70 has nine area versions.
Six match the canonical records exactly. One has the same glyph sequences
with different controls. The other two have three differing text runs
between them. Their drafts are under `drafts/STAGE70`.

## Ninth dialogue pass

The [pass 09 pack](../../../build/rayearth-dialogue/pass09/final/Rayearth-dialogue.eng)
and [saved project](../../../build/rayearth-dialogue/pass09/final/Rayearth-dialogue.roo.json)
add Stage 70's Presea workshop and Stage 73's return to Taflon. Matching
records reuse English from the earlier visits. Stage 70 has two variant
batches for the changed glyph runs, while all six Stage 73 versions share
the same extracted records and glyph sequences. This pass also adds the
last Tree of Life event, the Rakataku Falls scenes and Ice Arrow. See the
[coverage audit](../../../build/rayearth-dialogue/pass09/final/audit.json)
for file budgets, layout warnings and remaining rows.

Stage 76 revisits Taflon again. Its drafts are under `drafts/STAGE76`.
Review the changed story dialogue and reuse matching records from the
earlier Taflon sources before rebuilding its variants.

## Tenth dialogue pass

The [pass 10 pack](../../../build/rayearth-dialogue/pass10/final/Rayearth-dialogue.eng)
and [saved project](../../../build/rayearth-dialogue/pass10/final/Rayearth-dialogue.roo.json)
add the third visit to Taflon across all three Stage 76 versions,
treasury and waterfall signs, and the Water Wall and garden scenes.
The [coverage audit](../../../build/rayearth-dialogue/pass10/final/audit.json)
tracks remaining text and width warnings.

The [Stage 33 Requide draft](drafts/STAGE33/ST330-requide-matches.json)
reuses 306 lines from whole records with matching glyph sequences in
the earlier Requide visit. All four Stage 33 variants share the same
glyph sequences. Two have different control data, which the builder
preserves when it rebuilds them. Stage 35 draft slices are under
`drafts/STAGE35` and require a combined layout and disc check.

## Dialogue passes 11 and 12

Pass 11 adds the return to Requide in Stage 33 and the lakeside hermit's
dialogue in Stage 39. The builder reuses English across 13 files with
matching glyph sequences and preserves each file's original controls.
Pass 12 adds the amulet collector in Stage 43 and the volcanic aftermath
in both Stage 50 area versions.

- [Pass 12 pack](../../../build/rayearth-dialogue/pass12/final/Rayearth-dialogue.eng)
- [Saved editor project](../../../build/rayearth-dialogue/pass12/final/Rayearth-dialogue.roo.json)
- [Coverage and layout audit](../../../build/rayearth-dialogue/pass12/final/audit.json)

Pass 12 contains 30,499 English rows out of 37,298 extracted rows. The
matching-disc and original message control checks passed, with zero
estimated line-width warnings across 204 rebuilt dialogue files. The
saved project was updated on disk. The pass 12 pack has no gameplay test
yet. The earlier menu-only pack reached the English New Game menu and
Tokyo Tower gameplay in the emulator, with Continue still unverified.
Gameplay testing is left to the user.

Use the full checkpoint builder above to regenerate from the durable
batches and matching menu pack. The main remaining batches are the
Stage 35 floating village, `CLEFMES.BIN`, and `HINTMES.BIN`. Stage 35's
third slice is in progress. Its ST358 override draft records a split
line about the Mist Maze key. Later event drafts under `drafts/` still
need review and rebuild checks.

## Dialogue passes 13 and 14

The [pass 14 pack](../../../build/rayearth-dialogue/pass14/final/Rayearth-dialogue.eng)
and [saved project](../../../build/rayearth-dialogue/pass14/final/Rayearth-dialogue.roo.json)
add the Stage 51 and 60 events, both Stage 65 hermit-area versions, the
Stage 45 farewell, and the Stage 48 fire aftermath. The
[coverage audit](../../../build/rayearth-dialogue/pass14/final/audit.json)
records 31,009 authored rows out of 37,298 extracted and zero estimated
width warnings. Disc identity and original message-control checks passed.
The project was updated on disk. Gameplay testing is left to the user.

The fortune-teller and Clef drafts live directly under `drafts/`.
The 78 terminal `2` glyphs in `HINTMES.BIN` are preserved pending
runtime context. They occur after dialogue and immediately before a
repeated trailing control sequence. Review file-wide width and tile
budgets before including either guidance batch in the pack.

## Dialogue passes 15 and 16

The [pass 16 pack](../../../build/rayearth-dialogue/pass16/final/Rayearth-dialogue.eng)
and [saved project](../../../build/rayearth-dialogue/pass16/final/Rayearth-dialogue.roo.json)
add Presea's cage scene and 373 fortune-teller lines, including the
two paid readings and the decline choice. The
[coverage audit](../../../build/rayearth-dialogue/pass16/final/audit.json)
records 31,441 authored rows of 37,298 extracted and zero estimated
line-width warnings across 212 rebuilt files. The disc and message-control
checks passed. A bitmap check verified that the rebuild preserved all 79
unresolved terminal glyphs in `HINTMES.BIN`. Some hint wording remains
tentative where the Japanese OCR is ambiguous. The saved project was
updated on disk. Gameplay testing is left to the user.

The Stage 35 village and Clef guidance remain the largest open batches.
Use the new `CLEFMES-*.json` draft slices under `drafts/` when assembling
Clef's file. The full builder now also includes the durable
`HINTMES.json` batch.

## Dialogue passes 17 through 19

The [pass 19 pack](../../../build/rayearth-dialogue/pass19/final/Rayearth-dialogue.eng)
and [saved project](../../../build/rayearth-dialogue/pass19/final/Rayearth-dialogue.roo.json)
add Aeria's three Stage 35 area versions, all 691 extracted Clef guidance
rows, and events in Stages 56, 66, and 81. Stage 35's split Mist Maze key
line has its own override. Original control bytes and the previous English
were preserved. The matching-disc check passed and the
[coverage audit](../../../build/rayearth-dialogue/pass19/final/audit.json)
has zero estimated width warnings across 219 rebuilt files. The saved
project was updated on disk. Gameplay testing is left to the user.

Of 37,298 extracted rows, 35,003 have English. The remaining 2,295 include
repeated opening fragments, terminal glyphs, and unreviewed dialogue.
Start with the `STAGE56/EV03B.MSG` draft and the larger uncovered files in
the audit. Some reconstructed readings in Stage 35 and Clef's guidance
remain tentative where the OCR fragments words.

## Dialogue passes 20 and 21

The [pass 21 pack](../../../build/rayearth-dialogue/pass21/final/Rayearth-dialogue.eng)
and [saved project](../../../build/rayearth-dialogue/pass21/final/Rayearth-dialogue.roo.json)
add 486 English rows, including three versions of the Stage 36 area, the
Rainbow Uncle's reveal, and story events involving Zagato, Emeraude, Jimny,
and Alcyone. The [coverage audit](../../../build/rayearth-dialogue/pass21/final/audit.json)
records 35,489 of 37,298 extracted rows with English and zero estimated width
warnings across 233 rebuilt files. Matching-disc and message-control checks
passed. The project was updated on disk. Gameplay testing is left to the user.

## Dialogue passes 22 and 23

The [pass 23 pack](../../../build/rayearth-dialogue/pass23/final/Rayearth-dialogue.eng)
and [saved project](../../../build/rayearth-dialogue/pass23/final/Rayearth-dialogue.roo.json)
add 332 English rows, including the Stage 41 ending dialogue, the Flash
spell scene, and the Stage 63 Rafaga and Ferio events. Disc identity and
message-control checks passed, with zero estimated line-width warnings
across 252 rebuilt files. The editor project was updated on disk.
Gameplay testing is left to the user.

The [audit](../../../build/rayearth-dialogue/pass23/final/audit.json)
counts 35,821 English rows of 37,298 extracted. Of the remaining 1,477,
924 match the exact repeated opening glyph patterns, 129 belong to the
two event-test scripts, 79 are fortune-teller terminals, and 12 are
blank. The other 333 still need review. The categories track file and
glyph evidence. Player visibility for the opening and test material
still needs confirmation.

## Dialogue passes 24 and 25

The [pass 25 pack](../../../build/rayearth-dialogue/pass25/final/Rayearth-dialogue.eng)
and [saved editor project](../../../build/rayearth-dialogue/pass25/final/Rayearth-dialogue.roo.json)
add 150 authored rows across 23 late event files. The
[coverage audit](../../../build/rayearth-dialogue/pass25/final/audit.json)
tracks 35,971 authored rows out of 37,298 extracted, with zero estimated
width warnings across 275 rebuilt files. Authored counts describe the
saved project, including earlier drafts attached to legacy control rows.

The rebuilder preserves terminal message branch operands exposed as glyphs
by the legacy extractor. In `HINTMES.BIN`, 78 records end in `06 52`;
record `0x52` is the fortune-teller's follow-up. The disc comparison
verified the exact terminal bytes at all 266 identified sites, including
the two-byte target form in area scripts. The original disc bytes took
precedence at those sites, and the legacy editor rows are retained for
compatibility. Previously packed sectors outside the affected files were
byte-identical. The matching-disc check, message-control comparison,
and text unit tests passed. Gameplay testing is left to the user.

## Dialogue passes 26 and 27

The [pass 27 pack](../../../build/rayearth-dialogue/pass27/final/Rayearth-dialogue.eng)
and [saved editor project](../../../build/rayearth-dialogue/pass27/final/Rayearth-dialogue.roo.json)
add 59 authored rows, including previously Japanese inline Magic Knight
titles in two events. The [audit](../../../build/rayearth-dialogue/pass27/final/audit.json)
records 36,030 authored rows and zero estimated line-width warnings across
292 rebuilt message files. The disc check and 14 text tests passed.
Comparison to the disc verified 297 conditional prefixes, 266 terminal
branches, and seven repaired choice destinations. Gameplay testing is left
to the user.

The shared glyph bitmaps include a sweat drop, a heart, and punctuation.
The old OCR labels for these glyphs are misleading. Separately,
`ENDING/STAFF.BIN` contains 209 packed 4-bit sprites with 16-pixel-high
credit rows. The Japanese original SHA-256 is
`7333d231666636036d80bc84b4b20ef416746cd04c77a88422dfa1a431d2e43d`.
The existing menu sprite parser reads the dimensions and pixel offsets.
The [first 40 credit rows](drafts/staff-000.tsv) are drafted, with
provisional name readings marked. The credit draft is outside this pack.

## Dialogue line reflow

The [dialogue reflow correction](../../../docs/RAYEARTH_DIALOGUE_REFLOW.md)
addresses English inheriting short Japanese physical lines, including Fuu's
"Let me / help you!" and Zagato's opening speech. RVW1 exports now join soft
line breaks within dialogue and let the game wrap to its live window width.
Static labels, choice records, waits and speaker changes retain their layout
controls. The full candidate pack passes the matching-disc and focused checks;
its gameplay rendering and scrolling still need verification. The linked
handoff records the exact candidate, source pack, hashes and reproduction.

The follow-up [word-wrap correction](../../../docs/RAYEARTH_WORD_WRAP.md)
addresses words being split after that reflow (for example, "Watchin / g").
It adds word-aware RVW2 font metadata and a matching game renderer without
changing the English wording. Use its full candidate for further runtime
testing and as the source for subsequent editor exports.

Presea's location uses **Master Smith's workshop** throughout named place
references. The explicit R011 sentence is also applied. See the
workshop change log (`reviews/2026-11-06-neutral-english/workshop-change-log.json`, local).
