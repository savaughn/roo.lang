# GAME_35 translation review — ASR-assisted draft

- Source: original cached `CINEPAK/GAME_35.CPK`, cache key `cb2335a522d1a94eb84bfd79ac6d7294`; manifest identifies Magic Knight Rayearth (Japan) (4M), revision `GS-9018 V1.007`. Duration 9.463311 s.
- Extracted directly from original cached CPK: mono source-rate PCM at 22,050 Hz (`original.wav`) and separate mono 16 kHz recognition copy (`speech.wav`).
- Evidence: local faster-whisper medium, CPU/int8, 2 threads, Japanese word-timestamp pass with VAD disabled, plus an independent English translation pass. Both passes support the line `私の愛する人を奪った者たち 許しはしない` / “I will not forgive those who stole my beloved.” Raw JSON includes `avg_logprob` and `no_speech_prob`. No focused retry was needed. No listening or official-source comparison was performed.
- One caption, cue 1, nominal 60 Hz runtime clock, draft timing 0–304 frames. The English pass starts at 1.90 s while Japanese word timing starts at 0.00; caption start follows the Japanese pass.
- The remaining 5.06–9.46 s has no recognized words from either pass; this is a recognition gap, not confirmed silence. See `unresolved-spans.json`.
- Format checks: printable ASCII caption, <=2 lines, <=28 characters per line, <=63 bytes, <=128 rows, positive cue, end-exclusive timing, and no same-cue overlap. JSON, reviewed CSV, source CSV, and SRT derive from the same row set. SRT represents `|` as a line break.
- No editor synchronization, runtime/pack changes, pack validation, emulator test, or hardware test was performed.
