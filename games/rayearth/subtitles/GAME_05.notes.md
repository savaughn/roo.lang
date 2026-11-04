# GAME_05 draft translation review

- Disc/import: Magic Knight Rayearth (Japan) (4M), identity `GS-9018   V1.007`.
- Manifest: `build/media-cache/imports/7cd73fcb18b3989695b1b6eb.json`.
- Movie: `CINEPAK/GAME_05.CPK`, cache key `ce4ed02c2af583e4e1db0f3fa6f562e5`, duration 13.198367 s.
- Audio source: original cached CPK at `build/media-cache/assets/ce4ed02c2af583e4e1db0f3fa6f562e5.cpk`; extracted source-rate mono PCM 22050 Hz to `original.wav`; separate mono 16000 Hz ASR WAV `speech.wav`.
- Local ASR: faster-whisper medium, CPU/int8, 2 threads, local-only cache. One Japanese transcription pass (`asr-ja.json`) and one independent English translate pass (`asr-en-translate.json`); no VAD and no retry. All dialogue is ASR-assisted; audio was not directly listened to for this draft.
- Phrase timing uses Japanese transcription boundaries converted to the nominal 60 Hz game clock. Frame end is exclusive. English translation-pass timestamps were not used.

## Uncertainty for parent review

- `game05_001`: transcription says アルシオン. Rendering as `Alcyone!` is contextual/phonetic inference; exact name ending needs confirmation.
- `game05_003`: transcription returned 邪魔な目は早めにつむがよかろう. Interpreting homophones as 邪魔な芽は早めに摘むがよかろう yields the idiomatic threat `Best to nip it in the bud.` This is tentative; independent translation pass instead produced a literal “die before you get in our way” reading.
- `game05_002`: short はっ! could be assent or an exclamation; used `Yes, sir!` following the independent translation pass.
- `game05_004`: normalized おうせ to likely 仰せ; `As you command.` is a natural rendering.

No official dialogue source was checked. No preview, pack, editor synchronization, or hardware test was performed. This draft is for parent review before any preview/finalization.

## SHA-256

- Original CPK: `b8f5c2381b5c95e307d717b90a527f745bb1608d357c5dfd9f1bc2e852adff4a`
- `original.wav`: `7b8e87e9f00a4988b98c9a036b03484ce97fbbf9d91a8e7228ab2c4f59952f03`
- `speech.wav`: `937a093af0b61cc5963767b76116d92daba58e335d8f3e4aa0ea604887fe05f0`

## Parent-reviewed draft and preview update

The parent reviewed the proposed captions and requested the following normalization: `邪魔な芽は早めに摘むがよかろう` and `仰せのままに`. The name is normalized to `アルシオーネ` / `Alcyone` from the ASR phonetics and prior cast-name knowledge; this remains an inference, not confirmation from the exact game audio. The idiom reading is explicitly a contextual homophone correction inferred from ASR, not listening-confirmed. All rows remain ASR-assisted, and the parent review is not user confirmation.

`subtitles.json`, `script-reviewed.csv`, and `GAME_05.srt` were regenerated from the same row set. `subtitled-preview.mp4` was rendered from the original cached CPK with those SRT captions; `preview-frame.png` is a frame at 7.50 seconds, during row 3. Preview checked visually for caption presence/placement. Frame and preview checks establish rendering only, not final translation accuracy or runtime timing. No pack, editor synchronization, or hardware test was performed.

- Preview SHA-256: `0893a8508d54e9a5651e1da89546d30758a5098b07433605d7338546041fc114`
- Preview frame SHA-256: `bb68459ac5c0654d27e560b547193bc8658f56418336581c58bb9559534aef20`
