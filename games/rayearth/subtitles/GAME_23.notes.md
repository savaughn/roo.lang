# GAME_23 translation notes

- Source: original cached `CINEPAK/GAME_23.CPK`, cache key `73fc796ccb4a57f12f8a1bab0b72f540`; manifest identifies Magic Knight Rayearth (Japan) (4M), revision `GS-9018 V1.007`. Duration 14.233306 s.
- Extracted from the original CPK: mono source-rate PCM at 22,254 Hz (`original.wav`) and a separate mono 16 kHz ASR input (`speech.wav`).
- Evidence: local faster-whisper medium, CPU/int8, 2 threads, Japanese word-timestamp transcription with VAD disabled and an independent English translation pass. Raw outputs are `build/rayearth-game23/asr-ja.json` and `asr-en.json`. No listening or official-source comparison was performed.
- Two captions, cue 1, nominal 60 Hz runtime clock. Timings are ASR-assisted draft timings. The final caption ends at the source duration boundary (frame 854).
- Line 1 Japanese ASR: `消えてもらうわ!`; English pass supports “I'll make you disappear!”
- Line 2 Japanese ASR: `こんな……`, low confidence (0.24), cut off at the clip boundary. English pass weakly suggests “T-this...”; rendered “This...” is a tentative incomplete rendering. Review against audio or a following scene if available.
- ASCII and renderer constraints checked: at most two lines, <=28 characters per line, <=63 bytes per caption, <=128 rows, and no same-cue overlap. JSON, source CSV, reviewed CSV, and SRT derive from the same rows.
- No editor synchronization, runtime/pack changes, pack validation, emulator test, or hardware test was performed.
