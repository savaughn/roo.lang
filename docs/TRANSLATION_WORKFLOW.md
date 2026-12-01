# Game translation workflow

This guide covers subtitle translation for supported game movies and the related roo.lang editor. Use the supplied ROM audio as the source of truth. The editor is a review and synchronization surface; it does not automatically translate games or add runtime support.

## Fresh-session checklist

1. Read `AGENTS.md`, this document, the game README, and the relevant runtime/format code. Check `git status` and preserve unrelated user changes.
2. Locate the current source CSV, ROM/disc identity, current editor tab, and newest saved editor project. Do not assume a workspace JSON contains the newest live edits.
3. Ask the lowest-cost capable advertised model to handle routine extraction, ASR, first translation draft, timestamp cleanup, constraints, and artifact assembly. Prefer `gpt-6-luna` if available; otherwise select an advertised fast/affordable model. Do not invent availability or price. Give each agent one bounded clip, avoid duplicating parent/child work, and batch review updates.
4. Keep ASR and media processing local. Reuse cached tools and models after checking they exist; do not download another model or upload game audio to a cloud service by default.
5. Back up the source CSV before authorized edits and use a stable reviewed row set to generate JSON, CSV, SRT, preview, and pack inputs.
6. Review uncertainty and timing, validate constraints, back up the editor project, synchronize reviewed subtitles into the editor, then verify them in the timeline/table and preview. Export and check `.lang` only when the user requested packing or the runtime work requires it.

## Local media import and editor

`tools/game_import.py` accepts a CUE, BIN, ISO, ZIP, or extracted game folder. ZIP extraction is limited to supported disc/media files; game images and media are cached under `build/media-cache/{archives,assets,previews,imports}`. The importer records a source manifest, media names, locations, cache keys, preview status, warnings, and disc identity. A CUE is preferred to keep disc tracks related. Ask the importer to generate previews, but extract ASR audio from the original cached asset rather than the lossy browser preview.

Start the loopback-only editor with a saved project when resuming:

```sh
python3 tools/translation_gui.py --project path/to/project.roo.json --no-browser
```

For a new local import, use `--import path/to/game.cue` and optionally `--cache path/to/cache`. The process prints a tokenized local URL; use that current URL while the process runs. Its port and URL token are session-specific and must not be documented as durable. The editor server binds to `127.0.0.1`; keep it running during use. `--no-browser` suppresses automatic browser launch.

The saved project format is JSON:

```json
{
  "format": "roo-project",
  "version": 1,
  "name": "Project name",
  "source": null,
  "profile": null,
  "media": [],
  "tracks": []
}
```

`source` is either `null` or a base64 `.lang` source pack; `profile` is its editing profile. Media rows include stable IDs, names, durations, and optional cache keys/import metadata. A track references `mediaId`, has its own cue ID, clock rate, enabled flag, and subtitle rows. Track subtitle rows contain `id`, `start`, `end`, `text`, `original`, and `note`; they omit `cue` because the track owns the cue. Cache keys persist, but ephemeral preview URLs do not. Reopening reconnects cached media if the same cache is present.

Use the editor's **Save project** to make a backup before changing it. The download can lag unsaved browser state if it was not saved after the latest edits. When synchronizing subtitles, preserve every existing movie and unrelated clip. Prefer the supported UI: import/open a saved merged project, import a compatible pack, save, and reopen as needed. Do not use browser page evaluation to write state. DOM inspection is read-only; a browser automation workflow must use visible UI controls or the editor's supported file import/download. After import, verify the subtitle table and timeline blocks, including their titles and times. Numeric input values alone do not prove the edited row committed; native input/change events may be required. If the tab is lost, say so, recover the freshest saved project or reconstruct from known backed-up state, and never claim to retain unseen edits.

Do not create per-game presets in the generic editor. A generic editor can display media and subtitle tracks without the game runtime supporting those movies.

## Audio, transcription, and timing

Extract from the original media asset with FFmpeg. Keep an original-rate PCM WAV and make a separate mono 16 kHz recognition WAV. Do not recognize from the AAC browser preview when the original CPK/media is available. Check that the chosen file actually contains audio and record which file the transcription used.

Example extraction commands, after finding the original asset in the matching import manifest:

```sh
CLIP_SOURCE='/path/to/original/GAME_NN.CPK'
CLIP_DIR='build/rayearth-gameNN'
mkdir -p "$CLIP_DIR"
ffmpeg -v error -nostdin -n -i "$CLIP_SOURCE" -map 0:a:0 -vn \
  -c:a pcm_s16le "$CLIP_DIR/original.wav"
ffmpeg -v error -nostdin -n -i "$CLIP_DIR/original.wav" \
  -ac 1 -ar 16000 "$CLIP_DIR/speech.wav"
```

`-n` protects existing output. Reuse an existing extraction only after checking its source; version or back it up when regenerating. Read `build/media-cache/imports/*.json` to resolve the selected movie's cache key and original asset. Do not infer a clip from file order alone.

A local transcription recipe, run with the installed speech environment's Python, is:

```python
import json
from pathlib import Path
from faster_whisper import WhisperModel

clip = Path("build/rayearth-gameNN")
model = WhisperModel("medium", device="cpu", compute_type="int8",
                     cpu_threads=4, download_root="build/speech-models",
                     local_files_only=True)
segments, info = model.transcribe(str(clip / "speech.wav"), language="ja",
                                 task="transcribe", word_timestamps=True,
                                 condition_on_previous_text=False,
                                 vad_filter=False)
raw = []
for segment in segments:
    raw.append({"start": segment.start, "end": segment.end,
                "text": segment.text, "avg_logprob": segment.avg_logprob,
                "no_speech_prob": segment.no_speech_prob,
                "words": [{"start": word.start, "end": word.end,
                           "word": word.word, "probability": word.probability}
                          for word in segment.words or []]})
(clip / "asr-ja.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2),
                                encoding="utf-8")
```

This recipe deliberately fails if the cached model is absent. Check the existing environment first; install an isolated local environment/model only when needed. An independent `task="translate"` pass can supply another draft, with its output kept separate from the Japanese transcript.

The delegated agent model and the local speech-recognition model are separate choices: a lower-cost agent can run the cached medium Whisper model. Use locally available ASR as a draft and timing aid. First check the active environment and cached model directories. Faster-whisper small or medium on CPU/int8 may be available in a workspace cache; reuse it if present. Do not assume `/tmp/roo-speech-venv`, `build/speech-models`, old helper scripts, or any previous session's cache still exist. Never download another model without need. Keep raw ASR outputs and timestamps for review. Cap routine repeat passes; if a phrase still disagrees, stop and escalate one targeted timestamp for direct listening or stronger-model review.

Align Japanese phrases to the original audio. English translation-task timestamps are unreliable; token timestamps can also drift across sung vowels or sustained syllables. For songs, time phrase spans and listen to focused crops only as needed. Distinguish instrumental gaps, unclear vocals, omitted ASR output, and confirmed silence. ASR may hallucinate signoffs, environmental sounds, repeated vowels, or nonsense. Reject output that conflicts with the audio or another focused pass. Do not claim there is no speech merely because VAD or ASR missed it. Ask one targeted timestamp/listening question when a lyric cannot be responsibly resolved; do not run endless model passes.

Keep uncertainty explicit in notes and subtitles. Distinguish exact Japanese words reviewed against the audio from tentative phonetic inference and ASR guesses. Do not say “I listened” unless someone actually listened. A user listening confirmation is useful evidence. Official anime/manga subtitles can cross-check a game scene only when the scene matches; say “official subtitles verified” only after checking an official source for that matching scene. Do not claim that unrelated episodes or versions establish the full game script. Use supplied audio as the transcript and translation source. Do not scrape or copy complete copyrighted web lyrics.

## Translation artifacts and source formats

Keep one stable, reviewed row set per clip and derive each format from it so CSV, JSON, SRT, preview, and pack data cannot silently diverge. A typical per-clip work folder is `build/<game>-gameNN/` and contains:

- original CSV backup, original-rate and recognition WAVs;
- raw ASR JSON/text and any focused-crop results;
- `subtitles.json`, `script-reviewed.csv`, matching `.srt`, and review notes;
- a subtitled preview MP4 for visual timing/placement review;
- `.lang` and audit hashes when packing was requested;
- a merged `.roo.json` review project when editor synchronization was requested.

Treat `build/` as generated output. It is ignored by Git and may be absent in a new session. Keep completed translation CSVs under `games/<game>/subtitles/<movie>.csv`, or the game's existing production source. Store approval/uncertainty notes there too. Build audio, previews, packs, and temporary helper scripts can be regenerated. Never make ignored build files the only copy of completed translation work.

Reviewed JSON source rows use:

```json
{"id":"line_01","cue":1,"start":0,"end":120,"text":"English caption","original":"Japanese source","note":"Review evidence or uncertainty"}
```

Production CSV rows use the columns `id,japanese,english,note,cue,start,end`. The mapping is `original` → `japanese`, `text` → `english`, with `id`, `note`, `cue`, `start`, and `end` preserved. Keep CSV UTF-8. The existing production script for Rayearth is `games/rayearth/script.csv`; update it when authorized by the task, with a backup. Do not add an approval gate to work the user already requested.

The matching SRT stores English caption text with `|` converted to a line break. The runtime expects `|` in its caption field. Notes and source Japanese are authoring metadata, not rendered text.

## Runtime constraints and support

The current `roo-subtitles-v1` layout requires printable ASCII captions, at most two lines separated by `|`, at most 28 characters per line, and at most 63 bytes per caption. The number of subtitle records and movies is not capped by the layout; the pack size is the only bound. Cue IDs must be positive unsigned 32-bit integers; start/end are unsigned 32-bit clock frames, `end > start`, and end is exclusive. Captions for the same cue must not overlap. Clock frames are runtime frames (nominally 60 Hz in the current Rayearth movie runtime), not video FPS. Keep the cue from the runtime configuration; an editor cue number cannot create a movie hook.

Runtime facts for Magic Knight Rayearth are specific to the Japanese 4M disc `GS-9018 V1.007`. Its production movie runtime currently selects `GAME_00.CPK`, uses the game's movie clock, and emits cue 1. The disc contains 42 `GAME_00.CPK` through `GAME_41.CPK` videos. A movie showing in the editor or appearing in the import manifest does not mean the runtime supports it. GAME_01/02 test packs used a distinct filename selector in a source-verified BLOB and reused cue 1, selecting one movie at a time; those are not cumulative movie support. Supporting more movies or cues requires explicit runtime mapping/hook work and validation.

Do not teach blind pointer-offset patching or hardcode a game-specific table in the generic editor. Prefer source-backed runtime configuration and rebuild, or an existing compatible `.lang` with valid editing metadata. `tools/editor/pack.js` exports by preserving opaque pack sections and original runtime bytes, then appending the replacement table. The `EDIT` section is authoring metadata; the loader ignores it. A valid generic layout, imported media, or a parsed pack does not prove that the target game's runtime supports a subtitle table.

Legacy packs without embedded editing metadata need an exact matching runtime profile. `tools/trans edit-profile PACK --pointer-offset OFFSET --clock-hz 60 -o PROFILE.json` records the BLOB CRC and cue IDs for a known compatible pack. Pointer offsets are relative to runtime bytes after the eight-byte BLOB header. Never guess a profile from a similar game or scan arbitrary executable code and call it editable. Preserve unknown sections, code, fonts, and disc identity; verify the original source pack and profile match.

## Pack, checks, and evidence

When packing is authorized, follow the game's documented build or edit an already compatible runtime pack. For `roo-subtitles-v1`, this standalone recipe uses the checked-in pack editor instead of an old `/tmp` helper:

```sh
node - SOURCE.lang ROWS.json OUTPUT.lang PROFILE.json <<'JS'
const fs = require('node:fs');
const E = require('./tools/editor/pack.js');
const [sourcePath, rowsPath, outputPath, profilePath] = process.argv.slice(2);
const source = fs.readFileSync(sourcePath);
const rows = JSON.parse(fs.readFileSync(rowsPath, 'utf8'));
const profile = profilePath ? JSON.parse(fs.readFileSync(profilePath, 'utf8')) : undefined;
const ordered = [...rows].sort((a, b) => a.cue - b.cue || a.start - b.start);
for (let i = 1; i < ordered.length; i++) {
  if (ordered[i].cue === ordered[i - 1].cue && ordered[i].start < ordered[i - 1].end)
    throw new Error('Overlapping subtitles for the same cue');
}
const output = E.exportPack(source, ordered, profile);
E.importPack(output);
fs.writeFileSync(outputPath, output, {flag: 'wx'});
JS
```

Run it from the repository root with real paths. Omit the `PROFILE.json` argument if the pack has supported embedded `EDIT` metadata. `ROWS.json` uses the reviewed source-row schema above. The output path must be new; back up a prior version before a deliberate replacement. This updates subtitle data only: it does not retarget a movie, add cue hooks, or make a single-movie runtime cumulative. For a different movie, obtain/build its compatible runtime first.

Check the exported pack against the matching disc:

```sh
python3 tools/trans check path/to/output.lang path/to/game.cue
```

The check confirms disc identity, checksums, entry bytes, and pack layout. It does not prove on-hardware caption timing or every movie/cue hook. Keep separate evidence labels for ASR-assisted transcript, exact Japanese wording reviewed against audio, tentative phonetic inference, editor preview, pack validation, emulator test, and physical hardware test. Never claim hardware verification based only on ASR, text inference, source inspection, pack parsing/structural checks, or preview rendering. Do not say “I listened” unless someone actually listened; do not say official subtitles were verified unless an official source for the matching scene was actually checked. Name the exact pack and test surface behind any hardware claim.

Run only checks relevant to the change. Useful focused commands include:

```sh
node tests/test_track_editor.js
# Optional: append a saved project path that contains a source pack.
# node tests/test_track_editor.js build/example/review.roo.json
python3 tests/test_translation_editor.py
python3 tests/test_pack_metadata.py
tools/trans check path/to/output.lang path/to/game.cue
git diff --check
```

Do not rerun unrelated suites for a caption-only edit. Run a procedure's command before publishing new instructions that promise it works.

## Rayearth checkpoint

As of 2026-11-01, verify these files before resuming:

| Source or artifact | Role |
|---|---|
| `games/rayearth/script.csv` | GAME_00: 11 phrase-timed captions; two Japanese phrases remain tentative |
| `games/rayearth/subtitles/GAME_01.csv` | GAME_01: two captions; separate single-movie test uses cue 1 |
| `games/rayearth/subtitles/GAME_02.csv` | GAME_02: two user-confirmed English lines; separate single-movie test uses cue 1 |
| `build/rayearth-game00/Rayearth-reviewed.roo.json` | Last known merged project: 42 media items, 15 captions; newer live edits can supersede it |
| `build/rayearth-game00/`, `build/rayearth-game01/`, `build/rayearth-game02/` | Generated review media, packs, and raw recognition if retained |

Per-clip cue 1 is a runtime signal, not a global movie index. The separate test packs must not be combined by concatenating their CSVs. Read `games/rayearth/README.md`, `docs/FORMAT.md`, and the actual runtime before changing movie support. Source-image locations are recorded in the local import manifests; ask for the source path if those manifests and the user's supplied image are unavailable.

At handoff, record the exact source image/revision, movie, source CSV, latest saved project, runtime pack/profile and hashes, enabled tracks, validation result, uncertain rows, and next action. A later session should resume from this record instead of re-running completed transcription.

## Next-clip request template

```text
Review and translate GAME_NN.CPK from my supplied local game image. Use the lowest-cost capable advertised model; keep audio local. Use build/<game>-gameNN/ for generated artifacts and save completed translation sources under games/<game>/. Back up the source CSV, extract audio from the original cached CPK, retain raw ASR, time Japanese phrases against the audio, mark uncertain wording, and produce subtitles.json, script-reviewed.csv, SRT, review notes, and a subtitled preview. Build and validate a compatible .lang, then update the current editor project while preserving other clips. If runtime support blocks packing, finish the translation/review artifacts and state the concrete blocker. Do not invent runtime support or claim hardware verification. Ask one targeted question only if an unresolved phrase materially blocks a usable draft.
```

