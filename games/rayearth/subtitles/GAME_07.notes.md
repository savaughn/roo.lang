# GAME_07 review notes

- Source: `build/media-cache/assets/75a067550f3914630b274d3ddf9d5b08.cpk`, resolved by import manifest `build/media-cache/imports/7cd73fcb18b3989695b1b6eb.json`, media entry `CINEPAK/GAME_07.CPK` (cache key `75a067550f3914630b274d3ddf9d5b08`). Manifest identity: `GS-9018   V1.007`; reported duration 9.566640 s.
- Original asset SHA-256: `46f07fc4459d05d8560673c9dc97424748070d591c473414d2246b3eedf0017f`
- Original-rate extracted audio: `original.wav` (codec_name=pcm_s16le, sample_rate=22254, channels=1), SHA-256 `121a186cb9591317a1a4917593fa6b7cb09a93a75784045d0ce1095daac69e85`. ASR copy `speech.wav` is mono 16 kHz PCM, SHA-256 `126e7f801019199bd3d4d238aacc4aa3d3656147ac2fb406675bc092237401ba`.
- Local ASR: faster-whisper 1.2.1, cached `medium`, CPU/int8, 2 threads, local-files-only; one Japanese pass plus one independent English translate pass, no VAD, no previous-text conditioning, word timestamps enabled. One focused Japanese retry on 4.20–9.56 s. Raw outputs retained in `asr-ja.json`, `asr-en.json`, and `asr-ja-focused-retry.json`; retry audio retained as `focused-retry.wav`.
- Japanese and English are ASR-assisted drafts, not human-listened or checked against an official script. The word at 9.14–9.36 s varied between ASR outputs (`相手` vs `奏子`); `創師` is a tentative inferred correction. Official character material identifies Presea as a `創師` (weaponsmith), which supports the role only and does not verify this game dialogue: https://rayearth-anime.com/character/.
- Timings are draft phrase boundaries from Japanese ASR, rounded to the nominal 60 Hz movie clock. Frame end is exclusive.
- The subtitled preview and caption-midpoint frame were generated from the original CPK. No direct listening, pack, editor synchronization, or hardware check was performed. The English was reviewed by the parent agent, not user-confirmed. This translation work does not establish a GAME_07 runtime hook.

## Proposed captions

| ID | Frames | Japanese | Draft English |
|---|---:|---|---|
| game07_001 | 38–244 | ようこそ、伝説のマジックナイトたち。 | Welcome, legendary / Magic Knights! |
| game07_002 | 270–335 | 歓迎するわ。 | I'm glad you're here. |
| game07_003 | 335–572 | 私はプレセア。このセフィーロで最高位の創師よ。 | I'm Presea, Cephiro's / finest weaponsmith. |

Uncertainty: game07_003's job title wording is a tentative correction informed by character material; direct listening or a user-confirmed Japanese reading would resolve the game line. ASR gaps are not treated as confirmed silence.
