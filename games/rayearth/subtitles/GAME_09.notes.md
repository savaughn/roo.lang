# GAME_09 review notes

- Source: `build/media-cache/assets/80e16cc5749a9817b64b8dbb56458a41.cpk`, resolved by import manifest `build/media-cache/imports/7cd73fcb18b3989695b1b6eb.json`, media entry `CINEPAK/GAME_09.CPK` (cache key `80e16cc5749a9817b64b8dbb56458a41`). Manifest identity: `GS-9018   V1.007`; duration 15.463311 s.
- Original asset SHA-256: `7b874f16913f8d282a69e4786ddefe8bedbc1a698f81942e4bf283c4fec3cf54`
- Extracted original-rate audio: `original.wav` (codec_name=pcm_s16le, sample_rate=22050, channels=1), SHA-256 `999354b340cd805569e99b28ed68c978349694a8825f7a7446b8e9151f9c1c23`. ASR copy `speech.wav` is mono 16 kHz PCM, SHA-256 `b94a5db4a825c8fc64c6cd73a6a429bbbcd709015a5c72b83b0a785ac4bc4fbf`.
- Local ASR: faster-whisper 1.2.1, cached `medium`, CPU/int8, 2 threads, local-files-only; one Japanese pass plus independent English translate pass, no VAD, no previous-text conditioning, word timestamps enabled. One focused Japanese retry on 0.00–10.40 s. Raw outputs retained in `asr-ja.json`, `asr-en.json`, and `asr-ja-focused-retry.json`; retry audio retained as `focused-retry.wav`.
- Transcript/translation are ASR-assisted; no direct human listening or official dialogue check. The name at 3.98–4.90 s is unresolved (`フラン` / `FURIO`); `Ferio!` is only a tentative candidate based on the later name-like phrase. The warning at 6.94–7.84 s yielded conflicting nonsensical Japanese output (`上昇撃車` / `上昇撃沙`); the English is a tentative rendering of the independent translate pass.
- Phrase timings are draft, primarily from Japanese word/segment timestamps, rounded to nominal 60 Hz. End frames are exclusive.
- The subtitled preview and midpoint frame were generated from the original CPK. No direct listening, pack, editor synchronization, or hardware check was performed. This work does not establish a GAME_09 runtime hook.

## Proposed captions

| ID | Frames | Japanese ASR | Draft English |
|---|---:|---|---|
| game09_001 | 308–408 | あぶねー! | Watch out! |
| game09_002 | 854–893 | フェリーよ | Ferio... (tentative name) |

Two unresolved spans are omitted from the rendered captions and recorded in `unresolved-spans.json`: a possible called name at 3.98–4.90 s (`フラン!` / `FURIO!`) and a conflicting phrase at 6.94–7.84 s (`上昇撃車!` / `上昇撃沙!`; English ASR guessed “You're under attack!”). The warning caption timing follows focused Japanese ASR 5.14–6.80 s, rounded at 60 Hz; the English pass independently supports the wording but its timestamps are not used for this row. The final `Ferio...` name remains tentative. No direct listening or hardware validation.
