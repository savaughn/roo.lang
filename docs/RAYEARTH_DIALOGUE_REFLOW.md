# Rayearth dialogue reflow handoff

The user subsequently reported "Watchin / g" splitting in the reflowed text.
The original renderer still wrapped per glyph, so this candidate does not
provide word-aware wrapping. The [RVW2 follow-up](RAYEARTH_WORD_WRAP.md)
supersedes it for further testing; English wording remains unchanged.

## Reported symptom and scope

The user reported a dialogue wrapping problem in the opening confrontation with
Zagato, `STAGE03/EV005.MSG`. Separately, Fuu's “Let me” / “help you!” example
comes from the earlier Tokyo Tower dog scene, `STAGE01/EV000.MSG`. The latter is
the bounded data reproduction documented below; it is not the Zagato scene.
The working hypothesis is that Japanese source line controls were preserved as
hard English paragraph breaks, even when the English translation forms one
sentence.

This handoff records the data-level reproduction and the generic reflow rule.
It does not establish that source newline timing, frame timing, or the rendered
result has been reproduced in an emulator or on hardware. No translation wording
or line-specific patch is part of this work.

## Data evidence

The saved project is
`build/rayearth-dialogue/pass27/final/Rayearth-dialogue.roo.json`. The bounded
parser evidence is in
`build/rayearth-dialogue-reflow/ev000-evidence.json` and concerns only
`STAGE01/EV000.MSG`, record 0:

- `STAGE01/EV000.MSG:0:7` is “Let me”.
- `STAGE01/EV000.MSG:0:8` is “help you!”.
- The parser sees exactly one `0a` control between the translated runs. There
  is no wait or speaker-change token between them.
- Joining the existing text as “Let me help you!” has a source-font advance of
  105 pixels.

This confirms the candidate soft break in the saved source/project data. It is
not evidence of the exact on-screen geometry or of frame timing in a running
game.

## General transformation

`tools/text_rebuild.py` provides `reflow_english` for proportional RVW1 builds.
It first applies a conservative record-level gate: records containing a choice
control `13` are left unchanged, as are records with neither wait control `02`
or `04` nor an ordinary speaker-change control `11` (operation at most 5).
This protects static help, labels, and options, including `WINMSG` records such
as 31. Within eligible dialogue records, it converts only a single `c 0a`
directly between consecutive translated `t` runs into one separating space.
The existing Rayearth runtime uses the actual scaled dialogue-window width to
wrap text, so no guessed authoring-time line width is introduced.

Wait controls, speaker changes, inserts, other controls, repeated newlines, and
boundaries involving blank or untranslated runs remain intact. A choice record
is preserved in full. The behavior is format-level and does not change
translation wording or add message-specific rules. It applies only to the
proportional RVW1 path; legacy fixed-width packs retain their existing layout.

## Experiment ledger

| Step | Artifact or command | Status and claim |
|---|---|---|
| Inspect saved project | `build/rayearth-dialogue/pass27/final/Rayearth-dialogue.roo.json` | Source-data pattern identified for the two Fuu runs in the Tokyo Tower dog scene, separate from Zagato's `STAGE03/EV005.MSG`. |
| Record bounded parser evidence | `build/rayearth-dialogue-reflow/ev000-evidence.json` | Records run IDs, intervening token, and 105 px joined advance. The value is the actual glyph-pixel advance of the merged string. JSON validation passed. |
| Initial rule review | Static label and choice cases, including `WINMSG` records 31 | Disproved the baseline rule: treating every isolated newline between translated runs as soft could merge fields/options. The final rule now requires dialogue evidence and excludes any choice-control record. |
| Generalize reflow | `tools/text_rebuild.py` (`reflow_english`) | Dialogue gate plus the same single-`c 0a` conversion; other boundaries and ineligible records are preserved. |
| Focused checks | spacing 7 (includes static/choice safety), renderer 1, text rebuild 6, combined export 3 | All passed, including the final combined-export rerun after the conservative gate safeguards. |
| Candidate build | `games/rayearth/tools/reflow_dialogue.py --image 'build/media-cache/archives/7cd73fcb18b3989695b1b6eb/Magic Knight Rayearth (Japan) (4M).cue' --base build/subtitle-adapter-v1/reviewed-spacing-adapter.eng --project build/rayearth-dialogue/pass27/final/Rayearth-dialogue.roo.json --out build/rayearth-dialogue-reflow/candidate` | Completed. Output: `build/rayearth-dialogue-reflow/candidate/Rayearth-dialogue-reflow.eng`; audit: `build/rayearth-dialogue-reflow/candidate/audit.json`; SHA256 `e7d46800fe0d8bc319a5a4f9bccb2cfa77b891dd2b6aefba3d1cd660e8e5ced0`. |
| Full-pack comparison | Candidate audit | 295 files verified against the baseline; 281 changed; 17,873 source breaks replaced. `STAGE01/EV000.MSG` reports 5 and `STAGE03/EV005.MSG` 11 reflowed breaks. |
| Preservation audit | Candidate audit | `MTCH`, `ENTR`, `BLOB`, `EDIT`, `PTCH`, and `RVWF` sections are byte-identical; untouched replacement sectors were verified. Movie import rows and profile comparison are identical (94 rows, 20 movies). |
| Disc identity check | `tools/trans check` against matching cached GS-9018 V1.007 image | Passed. |

The source-before backups are
`build/rayearth-dialogue-reflow/source-before/latest-adapter.eng` (base pack)
and `build/rayearth-dialogue-reflow/source-before/project.roo.json` (saved
project). The exact base pack SHA256 is
`421f60a7936328ddafe6256943ac24236fc1cd63c666761a140395f27feddb0c`.

No live editor or project was changed. No emulator run, hardware install, or
hardware test was performed. The `0a` changes preserve source wait/speaker
controls and therefore do not alter authored speech timing commands, but
readability and timing in the running game remain unverified. Next, test this
exact full candidate with Fuu's Tokyo Tower dog scene and Zagato's opening at
normal and enlarged text sizes, then check menu choices and scrolling. Record
the tested artifact hash and surface with those results.
