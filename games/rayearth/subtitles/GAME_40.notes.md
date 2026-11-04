# GAME_40 translation review — no reliable dialogue captions

- Source: original cached `CINEPAK/GAME_40.CPK`, cache key `11332b0f028ea26de6ca7dc4a64773ec`; manifest identifies Magic Knight Rayearth (Japan) (4M), revision `GS-9018 V1.007`. Duration 5.000 s.
- Extracted directly from original cached CPK: mono source-rate PCM at 22,050 Hz (`original.wav`) and separate mono 16 kHz ASR input (`speech.wav`).
- Evidence: local faster-whisper medium, CPU/int8, 2 threads, Japanese word-timestamp pass with VAD disabled, plus independent English translation. Raw ASR JSON retains segment `avg_logprob` and `no_speech_prob`; one focused Japanese retry covered 0–5 s and returned no segments. No listening or official-source comparison was performed.
- No caption rows were accepted. The English pass returned only generic “Thank you for watching!” (`avg_logprob=-0.82`, `no_speech_prob=0.71`) with no Japanese counterpart; this was rejected as unsupported boilerplate. This does not confirm silence; see `unresolved-spans.json`.
- `subtitles.json` is an empty row set; production and reviewed CSVs contain headers only and `GAME_40.srt` is empty. The source-based preview therefore carries no subtitle overlay.
- No editor synchronization, runtime/pack changes, pack validation, emulator test, or hardware test was performed.
