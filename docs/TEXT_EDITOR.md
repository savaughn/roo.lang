# Game text editor handoff

The **Game text** workspace authors Japanese transcriptions, English
translations, and notes beside the original game glyphs. It stores text
separately from timed movie subtitles and runtime pack data. For the supported
Rayearth revision, `.lang` export rebuilds authored message files and combines
their sectors with the movie subtitle table in one FMAP version 2 pack.

## Supported import

Importing an image extracts message records only when the disc identity is
exactly `GS-9018 V1.007` (Magic Knight Rayearth, Japan, 4M). Other revisions
and games need a matching decoder or an imported `roo-text` JSON dataset. The
current Rayearth extraction produced 297 message files, 13,045 records,
37,298 text lines, and 1,244 unique glyph bitmaps.

Japanese OCR is a tentative macOS Vision draft. Each row displays the source
glyph pixels for review. `uncertain` counts glyphs with missing or weak OCR
votes; zero uncertain glyphs does not certify the reading. `readingStatus` is
`ocr-draft` initially and changes to `edited` when the Japanese field is
edited. Edited wording is still not independently verified. Original record
bytes remain available as hex, including control codes whose meanings are
partly inferred.

## `roo-text` JSON version 1

The import/export file contains one source object or an array of source
objects. This small example is structurally valid; it has no glyphs or rows:

```json
{
  "format": "roo-text",
  "version": 1,
  "id": "source-id",
  "name": "Rayearth Japanese messages",
  "identity": "GS-9018 V1.007",
  "glyphs": [],
  "records": [
    {"file": "WINMSG.BIN", "record": 0, "raw": "00"}
  ],
  "rows": []
}
```

Each `records` item stores the source file, zero-based record number, and raw
record bytes as lowercase hex. Each `rows` item stores a line with `id`,
`file`, zero-based `record` and `line`, `glyphs`, `original`, `text`, `note`,
`uncertain`, and `readingStatus`. Row IDs are formed as
`<file>:<record>:<line>`. `glyphs` contains indices into the source's
deduplicated glyph table; `-1` represents a space. Each glyph-table item, when
present, is exactly 256 lowercase hex characters: 128 bytes encoding a 16×16
4bpp bitmap, high nibble first. Control bytes are not placed in translated
rows; the matching raw record preserves them.

The source `id` is derived from the imported disc image signature and track
layout, so an unchanged source at the same path can be recognized on
reimport. Different source IDs are kept as separate datasets.

## Reimport and project behavior

`roo-project` version 1 accepts an optional `textSources` array. Older
projects without that property still open and are treated as having no text
sources. Save Project stores text sources alongside media and movie tracks;
Undo covers text import and text edits as well as movie edits.

Reimporting a matching source discovered from a game image preserves authored
Japanese, English, notes, and reading status for matching row IDs while
refreshing source glyph and record data. If a matching file/record's raw bytes
changed, import is refused. It is also refused if rediscovery would drop an
existing row.

Importing a `.roo-text.json` export uses edit-import mode. For a matching
source ID, it applies the incoming Japanese, English, notes, and reading status
to matching stable row IDs. It verifies that the glyph table, each row's file,
record, line and glyph sequence, and any overlapping raw record bytes still
match the current source. A mismatch is refused. Rows and records omitted from
the file remain in the project, and other text datasets are left intact. This
lets a translated export be brought back without replacing unrelated project
data. A new source ID is added as a separate dataset; use a new ID when source
material has changed.

CSV export is for review, not round-trip editing. It includes source, file,
record, line, Japanese, English, note, reading status, and uncertain-glyph
count. Use the `.roo-text.json` export or full `.roo.json` project to retain
glyphs, raw records, and all editable data.

Source glyph previews use contrasting colors for palette indices 1–7 versus
8–15. This keeps dark outlines from filling kanji strokes; these diagnostic
colors are not verified game RGB values. Source bitmap bytes remain unchanged.
`glyph-reviewed` means the Japanese was checked against source glyphs and the
English is a translation draft; `tentative` rows identify remaining uncertainty
in their notes. These are separate from the original OCR vote counts.

For agent-translated batches, keep the durable sources under
`games/rayearth/text/`. Assemble only those rows into an importable dataset:

```sh
python3 tools/assemble_text_translations.py \
  --project build/combined-export/Rayearth-device-test.roo.json \
  --batch games/rayearth/text/INITMES.json \
  --batch games/rayearth/text/WINMSG.json \
  --out build/text-editor/menu-translations-reviewed.text.json
```

The assembler refuses an existing output and never writes to its input
project. Import its output with **Import text JSON**, then **Save project**.
The subset contains original glyphs/raw bytes for identity checks, while rows
outside the batch keep their current edits.

## Rebuild and combined `.lang` export

The editor's **Export .lang** includes nonempty English text rows when all of
these are true: the project retains its original imported game source, a
compatible runtime `.lang` pack is loaded, and the disc is exactly
`GS-9018 V1.007`. The exporter verifies source identity, raw records, source
glyph sequences, and message-file allocation against that disc. It rebuilds
only message files with authored English, preserves control bytes, untranslated
glyphs, and bytes after the original glyph end, then merges replacement sectors
with the runtime pack's existing movie subtitles as version 2 `FMAP`. Existing
subtitle BLOB code and opaque pack sections are retained. `EDIT` remains editor
metadata; the firmware does not interpret game dialogue.

Game text follows the game's existing scene controls. For RVW1 proportional
packs, a single newline directly between translated runs becomes a space, so
English paragraphs wrap at the live dialogue window's width. Waits, speaker
changes, inserts, untranslated runs and consecutive newlines remain boundaries.
Legacy fixed-width exports retain the source line breaks. Newlines in the
English field are rejected. The pack rebuild normalizes Unicode punctuation to
available Latin-font glyphs and removes combining accents; the authoring text
in the project is unchanged. A translation that exceeds the original file's
allocation fails export. Rows whose layout requires more than about 17 tiles
are reported for visual review; a successful pack check does not prove that
those lines fit the game's text box.

RVW2 packs additionally keep each encoded tile inside a word and mark spaces
in the advance table. The matching renderer measures the remaining word using
the live window and text scale, then wraps before it when necessary. Exporting
from an RVW2 source pack preserves this metadata and its renderer; RVW1 packs
retain their earlier glyph-level wrapping. See the
[word-wrap correction](RAYEARTH_WORD_WRAP.md) for the tested candidate and
runtime compatibility details.

The current combined test artifact is
[`build/combined-export/Rayearth-approved-names.eng`](../build/combined-export/Rayearth-approved-names.eng),
SHA-256 `3fdc1187c3bdaf56fc1a15ca6e3c6928c0f2e07f58ee07cc909f5757c09ab1d6`.
This revision applies the user-approved Shidou, Ceres and Windom spellings;
only four English name rows and their provenance notes changed in authoring.
It was rebuilt with the local combined exporter, retaining byte-identical
movie BLOB, EDIT and other sections from the initial combined export.
`build/combined-export/approved-names-audit.json` records its checks.
It contains 216 translated rows from `INITMES.BIN` and `WINMSG.BIN`, 11
opening movie captions on cue 1, and 34 replaced sectors in two FMAP runs. It
passed `tools/trans check` against the matching cached CUE. Its 36 long-row
layout warnings remain for review. These are menu/system text drafts; the other
37,082 extracted lines remain untranslated.

The editor Save Project artifact is
[`build/combined-export/Rayearth-approved-names.roo.json`](../build/combined-export/Rayearth-approved-names.roo.json).
It retains all 42 movie items and 84 caption rows. Unsupported movie cues are
disabled for this pack because the imported runtime only declares cue 1; the
test project does not add movie hooks or claim cumulative movie support. The
freshest pre-export editor backup is
[`build/combined-export/before-approved-names-live.roo.json`](../build/combined-export/before-approved-names-live.roo.json).
The project's source pack remains the original runtime pack; the combined `.lang`
is separate. `build/combined-export/approved-names.jpg` shows the four approved
rows in the current editor. The original browser UI export is recorded in
`build/combined-export/combined-export.jpg`.

The pack was structurally and disc-identity checked. No agent reproduction,
emulator test, or hardware test was performed. The user later reported a black
screen after pressing Continue and waiting several minutes; the installed pack
and device details are not confirmed. See the
[Continue black-screen report](RAYEARTH_CONTINUE_BLACK_SCREEN.md). Install this
v2 FMAP pack only with firmware that supports version 2. Older firmware rejects
it and boots the original game.
This artifact does not mean the full game text or all 42 movies are translated
or supported. Durable translation sources and provenance remain under
`games/rayearth/text/`.
