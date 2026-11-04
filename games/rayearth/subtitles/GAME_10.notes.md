# GAME_10 draft review: pending US script comparison

- Disc/import: Magic Knight Rayearth (Japan) (4M), identity `GS-9018   V1.007`.
- Manifest: `build/media-cache/imports/7cd73fcb18b3989695b1b6eb.json`.
- Movie: `CINEPAK/GAME_10.CPK`, cache key `8c5fa9d9b5d2ee0c08673ebb66718f3a`, manifest duration 6.398639 s.
- Audio source: original cached CPK at `build/media-cache/assets/8c5fa9d9b5d2ee0c08673ebb66718f3a.cpk`; extracted source-rate mono PCM 22050 Hz to `original.wav`; separate mono 16000 Hz ASR WAV `speech.wav`.
- Local ASR: faster-whisper medium, CPU/int8, 2 threads, local-only. Initial Japanese pass used word timestamps, no VAD, and `condition_on_previous_text=False`. A first combined script stalled during the independent translate iterator after writing Japanese JSON, was interrupted, and its failed/partial status is preserved here. A standalone English translate pass completed. One targeted Japanese crop of 2.0-4.0 seconds used word timestamps, no VAD, `condition_on_previous_text=False`, `beam_size=1`, and `max_new_tokens=64`.
- No dialogue is confirmed by these machine outputs; no human listening was performed. No subtitle row is proposed. The clip is pending US script comparison. The focused ASR returned no segments, which does **not** establish silence.

## Raw candidates and uncertainty

- Full Japanese pass: 0.00-3.60 s, `みずな~~~ видел~~!!!!`, average log probability `-2.9535`. This is unreliable mixed Japanese/Cyrillic output with very low token confidence; it is retained verbatim in `asr-ja.json` and not translated as a confirmed phrase.
- Independent English translate pass: 0.00-0.50 s, `water!`. Its short timestamp does not align with the initial Japanese span and it does not establish the spoken line. Raw output is retained in `asr-en-translate.json`.
- Focused Japanese pass: 2.0-4.0 s produced no segments, retained in `asr-ja-focused.json`; this is a recognition gap, not confirmed silence.
- Captions are intentionally empty in `subtitles.json` (`[]`), `script-reviewed.csv` (header only), and `GAME_10.srt` (empty). Parent requested an empty row set pending US script comparison; do not infer a water attack/name from the picture.

## Preview and checks

`subtitled-preview.mp4` was encoded from the original cached CPK without captions because there is no reviewed line. The source has one 0.16-second video stream and a 6.398639-second audio stream; the output is 6.4 seconds. `preview-frame.png` is the 3.20-second frame, visually checked for the source image. This confirms frame extraction only, not caption accuracy or whether the whole original clip is silent.

## SHA-256

- Original CPK: `01df61f71332ca32b1ca7ca2efad4deb9d274a9db0a52ad2a36dbc97b06f203d`
- `original.wav`: `471eadc876e60aaae11ef2922494d145b0c46a91909ac1bd14064ee5488a7e18`
- `speech.wav`: `4dc15f35615e5a0be0ce2583efe277e94964927d6733c5679589524b8cf5e0b1`
- Focused 2-4 s crop: `e4331f8fddc89c04a4f2aadadea3f72973c43b97d6095814b685d00bfce5432c`
- Preview: `c4dfaab3b6a40ddb981c97689c34ccc6d18c73c60b476ce9f6090457c0a04aa7`
- Preview frame: `7e704d0c4dfe2f0b82b1b0d1fb39c0c072f8e431b98ff4782f8906a3853aed0c`

No official script/source was checked. No pack, editor synchronization, or hardware test was performed. Next action: compare this movie against the supplied US disc's corresponding script before proposing captions.
