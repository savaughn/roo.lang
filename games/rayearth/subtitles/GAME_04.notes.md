# GAME_04 review notes

- Source: `build/media-cache/assets/0d06e64f13b1b1adb5943cfd24470e13.cpk`, resolved by import manifest `build/media-cache/imports/7cd73fcb18b3989695b1b6eb.json`, media entry `CINEPAK/GAME_04.CPK` (cache key `0d06e64f13b1b1adb5943cfd24470e13`). Manifest identity: `GS-9018   V1.007`; reported duration 8.131610 s.
- Original asset SHA-256: `d217f9523e4067cae78aff15bccf5ad65c93c8f78d764669cd8ad6a434560d14`
- Extracted original-rate audio: `original.wav` (codec_name=pcm_s16le, sample_rate=22050, channels=1), SHA-256 `45a5de5f31cb56b3d5773a0e0c0f5f999becd369b5f6f8294eb17e3ec6524ebb`. ASR copy `speech.wav` is mono 16 kHz PCM, SHA-256 `6eebd7ddc3759c1c8b8cc66207e033a6905ce4dca51a67ab5c09401ad880141c`.
- Local ASR: faster-whisper 1.2.1, cached `medium`, CPU/int8, 2 threads, local-files-only; Japanese transcription and independent English translate pass; no VAD, no previous-text conditioning, word timestamps enabled. Raw outputs retained in `asr-ja.json` and `asr-en.json`.
- Japanese transcript is ASR-assisted and has not been human-listened or checked against an official script. English wording is a draft from the Japanese transcript, informed by the separate English ASR pass. No official source was checked.
- Timing is a draft based on Japanese ASR phrase boundaries, rounded to the nominal 60 Hz movie clock. Frame end is exclusive.
- Subtitled preview and midpoint frame were generated from the original CPK. No direct listening, pack, editor synchronization, or hardware check was performed. The English draft was reviewed by the parent agent, not user-confirmed. GAME_04 is not established as a production runtime movie hook by this translation work.

## Proposed captions

| ID | Frames | Japanese ASR | Draft English |
|---|---:|---|---|
| game04_001 | 37–358 | エメロード姫が呼び寄せた、伝説のマジックナイトとは、お前たちか。 | Emeraude summoned you... / the legendary Magic Knights? |
| game04_002 | 395–486 | なんと、まだ子供ではないか。 | What? You're still children! |

Uncertainty: names and exact connective phrasing are ASR-assisted; translation has not been reviewed against audio by a human. ASR gaps are not treated as confirmed silence.
