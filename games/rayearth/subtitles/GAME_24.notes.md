# GAME_24 translation review — ASR-assisted draft

- Source: original cached `CINEPAK/GAME_24.CPK`, cache key `5213473b03a07718547fa9042e0f9794`; manifest identifies Magic Knight Rayearth (Japan) (4M), revision `GS-9018 V1.007`. Duration 127.517732 s.
- Extracted directly from the original cached CPK: mono source-rate PCM at 22,050 Hz (`original.wav`), plus separate mono 16 kHz ASR input (`speech.wav`).
- Evidence: local faster-whisper medium, CPU/int8, 2 threads, Japanese word timestamps with VAD disabled, and an independent English translation pass. Raw JSON retains `avg_logprob` and `no_speech_prob`. One focused Japanese retry on 18–35 s clarified timing for `ひかるの剣が` at 28.84–30.50 s. No listening or official-source comparison was performed.
- 20 draft captions, cue 1, nominal 60 Hz runtime clock. Caption timings are ASR-assisted; the focused retry replaces the erroneous full-pass timing for the Hikaru's sword line. `subtitles.json`, `script-reviewed.csv`, `GAME_24.srt`, and the durable CSV derive from the same row set.
- Tentative rendered line: 0.88–4.76 s (Japanese ASR says `役に立とう`, while English pass says “are useless”); exact wording remains uncertain. Unresolved spans: 73.82–110.18 s (Japanese long scream / badly aligned speech conflicts with multiple English-pass apologies) and 120.84–127.52 s (no ASR segment, not confirmed silence). See `unresolved-spans.json`.
- Additional tentative fragments: `ひかるの剣が……` trails off; `頼む、エメロード姫を。` and `お前たちなら。` are incomplete; the latter addresses a group in Japanese. The final `そ、そんな!` is rendered “N-no way!” while the English pass gives “Oh, no!”
- ASCII/renderer limits checked: at most two lines, <=28 characters per line, <=63 bytes per caption, <=128 rows, positive cue, end-exclusive times, and no same-cue overlap.
- No editor synchronization, runtime/pack changes, pack validation, emulator test, or hardware test was performed.
