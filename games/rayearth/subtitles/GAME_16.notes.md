# GAME_16 translation review

- Source: cached original `CINEPAK/GAME_16.CPK`, manifest cache key `aad1d40c91a0dcc32772914b78f5ff60`; Japanese 4M revision identity `GS-9018 V1.007`. Manifest and extracted duration: 25.333333 s.
- Audio extraction: source-rate mono PCM at 22,254 Hz in `original.wav`; separate mono 16 kHz recognition input in `speech.wav`.
- Evidence: local `faster-whisper medium`, CPU/int8, Japanese word-timestamp pass (`asr-ja.json`), independent English translation pass (`asr-en.json`), and one focused Japanese retry over 5.2–25.33 s (`focused-5-25-ja.json`). The retry returned no segments. Japanese full-pass only proposed `かわい!` at 0–1.28 s with very low word probabilities (0.001–0.128); wording and meaning are unresolved. English output was garbled and very low confidence; its later guessed lines were rejected.
- Result: 0 caption rows. This means no English caption is supported by current ASR evidence; it does not establish that the clip contains no speech or confirm silence. The 0–1.28 s fragment and the 5.2–25.33 s recognition gap need direct audio review or comparison against the US version.
- JSON/CSV/SRT reflect the same empty reviewed set. The preview is rendered from the original cached CPK with no subtitle text. No listening, official-source comparison, editor synchronization, pack build/check, emulator test, or hardware test was performed.
- No pre-existing GAME_16 source CSV or notes file existed to back up.
