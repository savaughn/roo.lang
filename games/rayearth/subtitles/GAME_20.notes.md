# GAME_20 translation review — draft, partially unresolved pending US comparison

- Source: cached original `CINEPAK/GAME_20.CPK`, manifest cache key `267d63379848450f3d8c0c4dc4b93826`; Japanese 4M revision identity `GS-9018 V1.007`. Manifest and extracted audio duration: 90.199964 s.
- Audio extraction: source-rate mono PCM at 22,254 Hz in `original.wav`; separate mono 16 kHz ASR input in `speech.wav`.
- Evidence: local `faster-whisper medium`, CPU/int8, Japanese word-timestamp transcription (`asr-ja.json`), independent English translation draft (`asr-en.json`), and one focused Japanese retry over 49–76 s (`focused-49-76-ja.json`). No listening or official-source comparison was performed.
- 18 caption rows, cue 1, nominal 60 Hz runtime frames; phrase timings are ASR-assisted draft timing. Captions were checked against the 28-character-per-line, 63-byte, two-line and non-overlap limits. Final caption ends at source boundary frame 5412 for readability.
- ASR identified dialogue at 13.42–73.96 s and 83.20–89.92 s. The English ASR generated a generic outro after the final Japanese shout; that output was rejected.
- Unresolved spans are retained without rendered placeholder captions in `unresolved-spans.json`: 45.80–50.12 s (full and focused ASR disagree on a shout) and 52.04–59.10 s (unstable Japanese wording).
- Other tentative wording: Lafarga name at 13.42–17.68; nuance of 仲間か at 18.28–20.96; overlapped shout at 27.56–29.10; idiom normalization at 32.16–33.46; taunting interpretation at 35.96–38.40; ending variance at 61.56–64.52; uncertain 戦乱/戦闘 at 67.30–70.20; and name at 71.70–73.96. Treat the translation as a partial draft pending US-version comparison or direct Japanese audio review.
- Before these parent-review changes, the durable source and notes were backed up to `games/rayearth/subtitles/GAME_20.csv.pre-parent-review` and `games/rayearth/subtitles/GAME_20.notes.md.pre-parent-review`; generated row artifacts have matching `.pre-parent-review` copies.
- No editor synchronization, pack build/check, emulator test, or hardware test was performed.
