# GAME_08 draft translation review

- Disc/import: Magic Knight Rayearth (Japan) (4M), identity `GS-9018   V1.007`.
- Manifest: `build/media-cache/imports/7cd73fcb18b3989695b1b6eb.json`.
- Movie: `CINEPAK/GAME_08.CPK`, cache key `734929def0fd4c88c564be974271f812`, duration 4.435737 s.
- Audio source: original cached CPK at `build/media-cache/assets/734929def0fd4c88c564be974271f812.cpk`; extracted source-rate mono PCM 22050 Hz to `original.wav`; separate mono 16000 Hz ASR WAV `speech.wav`.
- Local ASR: faster-whisper medium, CPU/int8, 2 threads, local-only cache. One Japanese transcription pass (`asr-ja.json`) and one independent English translate pass (`asr-en-translate.json`); no VAD and no retry. All dialogue is ASR-assisted; audio was not directly listened to for this draft.
- Phrase timing uses Japanese transcription boundaries converted to nominal 60 Hz game-clock frames; end is exclusive. Translation-task timestamps were not used.

## Proposed row for parent review

`game08_001`, cue 1, frames 140-262: `Who are you people?` / `何者だお前たち`. The independent translation pass says “Who are you guys?”; the proposed English is a natural rendering of the same plural question. No material Japanese uncertainty surfaced in the two passes.

## SHA-256

- Original CPK: `ed0cca7cd0bf6135e69e4815b6425259f97bc4b172a9298c178a9995bbdf877f`
- `original.wav`: `a4d7e7ba53c02f739eb89e015f769559324b520d0944366004c08156a1242015`
- `speech.wav`: `740d28612edb76f0bac8b93b100f10efc537ec0bc48cc4509a43b4087a686fa3`

No preview, pack, editor synchronization, or hardware test has been performed. Draft held for parent review before preview creation.

## Parent-reviewed preview

Parent accepted `Who are you people?` as the natural rendering. `subtitled-preview.mp4` was rendered from the original cached CPK and SRT; `preview-frame.png` was extracted at 3.20 seconds and visually checked for caption presence and placement. This is a draft preview check only, not a runtime, editor, or hardware test.

- Preview SHA-256: `01478559769c8402a7333181bbc305b4deea02ee45934632bca5c1262ab17a89`
- Preview frame SHA-256: `72093963117146144c0705e2b24eef17dca38bdf7baaf7127b4841685bc34bdd`
