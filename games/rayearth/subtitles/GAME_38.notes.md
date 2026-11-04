# GAME_38 — pending audio review

- Source: cached original `CINEPAK/GAME_38.CPK`, manifest `build/media-cache/imports/7cd73fcb18b3989695b1b6eb.json`, cache key `f36639c84050cdf26dd4a3cca73d1225`; image identity `GS-9018 V1.007`; duration 19.6 s, size 4,395,792 bytes, source SHA256 `a2258620b224f8af74bba8d8d1cf2e8ff160b0d7004fbe6f4631255efa613975`.
- Audio: extracted directly from original cached CPK to mono 22,050 Hz PCM `original.wav`; separate mono 16 kHz `speech.wav`.
- Recognition used cached faster-whisper medium, CPU int8, 2 threads, Japanese word timestamps, no VAD, plus independent English translation pass. One targeted Japanese retry covered 12.8–19.6 s. Raw outputs and confidence/timing metrics are in `asr-ja.json`, `asr-en.json`, and `asr-ja-targeted-retry.json`.
- Primary Japanese pass returned no segments. English pass returned a generic “Thank you for your viewing. Please subscribe to the channel if you like.” with `no_speech_prob` 0.811 and degenerate timings; the focused Japanese retry returned generic `ご視聴ありがとうございました` but also had `no_speech_prob` 0.837. Same-model retry does not independently establish speech, and the subscribe phrase has no Japanese support.
- No rendered captions pending direct audio review or independent source evidence. `subtitles.json` is empty; CSV has headers only; SRT is empty; preview is source-based and uncaptioned. The ASR recognition gaps are not confirmation of silence.
- No direct listening, official script comparison, editor synchronization, pack check, emulator test, or hardware test was performed.
