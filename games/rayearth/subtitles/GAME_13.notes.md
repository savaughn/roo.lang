# GAME_13 translation notes

## Source and method

Source is `CINEPAK/GAME_13.CPK` from the local Magic Knight Rayearth (Japan) 4M import, disc identity `GS-9018 V1.007`, cache key `d0c92facf7ea38c0761c866f56d540c4`. The manifest lists an 8.667-second movie. The original cached CPK was copied to `build/rayearth-game13/source.GAME_13.CPK`.

Audio was extracted locally from that CPK as mono 22254 Hz PCM, with a separate mono 16 kHz ASR WAV. Local faster-whisper medium ran on CPU/int8 with two threads, Japanese language, word timestamps, no previous-text conditioning, and no VAD. Raw Japanese and independent translation outputs are preserved in `build/rayearth-game13/asr-transcribe.json` and `asr-translate.json`.

## Draft caption

The single phrase is timed from Japanese word timestamps at 5.08–8.38 s and converted to nominal 60 Hz frames. The Japanese ASR says `これが、伝説の鉱物、エスクード!`; the English draft is “This is the legendary mineral, Escudo!” The independent translation pass instead rendered “relic” and proposed a question mark, but its timestamps are not used. The Japanese ASR explicitly recognizes `鉱物` (mineral), and the phrase ends emphatically in `!`; this remains ASR-assisted, not audio-reviewed.

The source CSV did not exist before this task, so there was no prior GAME_13 CSV to back up. One row, cue 1, ID `game13_001`. ASCII caption, two lines, each within 28 characters and total within 63 bytes; timing has exclusive end and no overlap.

No focused retry was needed. No human listening, official dialogue check, editor sync, pack validation, or hardware test was performed. The editor project backup `build/rayearth-game11-20/before-batch.roo.json` is the latest saved project inspected in the preceding session and includes the imported media; no editor changes were made.

## Artifacts

Durable source: `games/rayearth/subtitles/GAME_13.csv`.

Generated review files: `build/rayearth-game13/subtitles.json`, `script-reviewed.csv`, `GAME_13.srt`, `asr-transcribe.json`, `asr-translate.json`, `original.wav`, `speech.wav`, `subtitled-preview.mp4`, and `preview-frame.png`.
