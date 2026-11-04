# GAME_03 review notes

## Source and extraction

- Source image: local import `Magic Knight Rayearth (Japan) (4M)`, identity `GS-9018 V1.007`; import manifest `build/media-cache/imports/7cd73fcb18b3989695b1b6eb.json`.
- Movie: `CINEPAK/GAME_03.CPK`, FAD 112751, size 3,661,096 bytes; cache key `6750276a3a57bf1119a8760c5fc37779`.
- Original cached asset: `build/media-cache/assets/6750276a3a57bf1119a8760c5fc37779.cpk`.
- CPK SHA-256: `c5e2b75ebecd75878c78be3f7bd5d00db4563d9a44e53fdd1b86525e48c285cb`.
- Audio was extracted from that original CPK with FFmpeg to 22,050 Hz mono PCM `original.wav`; ASR copy `speech.wav` is mono 16 kHz. Hashes: original WAV `7cfae18ae18b96fccae64693c7ae8b92e3040135b9532211dfaa82c4007fbfe8`; speech WAV `d525db807f27fe18b5668d8e79f4711c3597c2feefef33f78235cafd157f41d`.

## Transcript and review evidence

- ASR: cached faster-whisper medium, CPU/int8, local files only. `asr-ja.json` and independent `asr-translate.json` preserve the unedited raw outputs.
- Japanese words/timings are ASR-assisted, not confirmed by listening. Japanese names and readings were reviewed by the parent agent and cross-checked against the TMS official character cast page only; they are not user-confirmed. Source phrases remain ASR-assisted. Reference: https://www.tms-e.co.jp/alltitles/1990s/080101.html. This cross-check does not verify the game script or audio.
- English draft rows were approved with these phrasings: “I'm Fuu Hououji.” / “I'm 14, in eighth grade.”; “I'm Umi Ryuuzaki.” / “Eighth grade too. I'm 14.”; “Hikaru Shidou.” / “Fourteen. Eighth grade.” “Eighth grade” localizes Japanese second-year junior high school.
- Word-level ASR spans were converted to nominal 60 Hz game frames. Name-row ends are extended for readability (Fuu 60–167, Umi 346–436, Hikaru 659–749); remaining spans are 173–324, 442–622, and 755–898. Timing is draft; no audio listening or runtime/hardware test was performed.
- `subtitled-preview.mp4` was generated from the original cached CPK with captions burned in from `GAME_03.srt`. The still `preview-frame-1.7s.png`, rendered directly from the source with the same SRT subtitle filter, was inspected: text is visible at the bottom center. This is a preview placement check, not an in-game check.
- Cue 1 is used as the pack signal. Production runtime currently selects GAME_00.CPK; this draft does not establish GAME_03 runtime/movie-hook support.

## Editor handoff

- Latest live project saved and verified at `build/rayearth-game03/Rayearth-reviewed.roo.json`; all 42 media and 42 enabled tracks preserved, including the previous 15 captions. Six GAME_03 captions added to existing `translation_4`, editor cue 4, 60 Hz. Runtime source/profile are unchanged. Editor cue 4 is authoring state, not verified runtime support.
- Fresh live-project backup before merge: `build/session-backups/before-game03.roo.json`; GAME_00 CSV backup `build/session-backups/script-before-game03.csv`. GAME_03 had no existing CSV or captions.
- Durable translation: `games/rayearth/subtitles/GAME_03.csv`. JSON, CSV and SRT in `build/rayearth-game03/` derive from the same six rows.
- Verified live timeline block titles and table spans: 60–167, 173–324, 346–436, 442–622, 659–749, 755–898. Editor preview showed Fuu caption at frame 60; screenshot `build/rayearth-game03/editor-game03.png`. Saved live project was compared against merged rows and prior unrelated tracks.
- Checks passed: ASCII, <=28 characters per line, <=2 lines, <=63 bytes per caption, positive frames within movie duration, no overlap, six CSV/JSON rows, SRT/preview generated from the same rows; preview placement inspected.
- No GAME_03 .eng exported or checked. No runtime/code changes. Existing attached runtime remains its original movie selector; neither cue 4 nor imported media establishes a GAME_03 hook. No listening, emulator or hardware validation of this translation.
- Next action: review dialogue/timing by listening; build a source-backed GAME_03 test runtime only if a pack is requested. No retranscription needed unless review finds a specific disagreement.
