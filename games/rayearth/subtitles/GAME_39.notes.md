# GAME_39 — pending audio review

- Source: cached original `CINEPAK/GAME_39.CPK`, manifest `build/media-cache/imports/7cd73fcb18b3989695b1b6eb.json`, cache key `087d003add4048eb405157cee9f4ec5f`; image identity `GS-9018 V1.007`; duration 16.0 s, size 3,272,032 bytes, SHA256 `71a9bf12b0df712cbd976fde72f8c0e76ae8bd3d9dd724d71a631492add5ecb5`.
- Audio: extracted directly from original cached CPK to mono 22,050 Hz PCM `original.wav`; separate mono 16 kHz `speech.wav`.
- Recognition used cached faster-whisper medium, CPU int8, 2 threads, Japanese word timestamps, no VAD, and an independent English translation pass. One targeted Japanese retry covered 12.8–16.0 s. Raw outputs and confidence/timing metrics are retained in `asr-ja.json`, `asr-en.json`, and `asr-ja-targeted-retry.json`.
- Primary Japanese output: `※このビデオをご視聴頂き申し訳ございません。` (13.94–15.98 s), with `avg_logprob` -0.988, `no_speech_prob` 0.793, and degenerate token timestamps. Focused retry instead produces generic `ご視聴ありがとうございました` (13.70–15.98 s) with `no_speech_prob` 0.870. English pass returns no segments. These generic sign-offs conflict and are not reliable evidence of speech.
- No caption rows are rendered pending direct audio review or independent source evidence. `subtitles.json` is empty; CSV has headers only; SRT is empty; preview is source-based and uncaptioned. Recognition gaps are not confirmed silence.
- No direct listening, official script comparison, editor synchronization, pack check, emulator test, or hardware test was performed.
