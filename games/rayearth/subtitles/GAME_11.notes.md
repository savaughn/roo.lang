# GAME_11 draft review: tentative attack phrase

- Disc/import: Magic Knight Rayearth (Japan) (4M), identity `GS-9018   V1.007`.
- Movie: `CINEPAK/GAME_11.CPK`, cache key `cd5e0b45fcb4b92b4d74b236a3cf23b9`, manifest duration 10.233306 s.
- Original source: `build/media-cache/assets/cd5e0b45fcb4b92b4d74b236a3cf23b9.cpk`. Audio extracted to source-rate mono PCM (`original.wav`, 22254 Hz); ASR used separate mono 16000 Hz `speech.wav`.
- Local ASR: faster-whisper medium, CPU/int8, 2 threads, local-only. Initial Japanese pass and one focused Japanese retry used word timestamps, `condition_on_previous_text=False`, no VAD. An independent English translate pass was also retained.
- One caption is proposed at cue 1, frames 258-539 (4.30-8.98 s at nominal 60 Hz): “Healing wind!” / tentative Japanese normalization `癒しの風!`. No human listening was performed.

## Recognition and uncertainty

- Full Japanese ASR returned `イヤシノ カゼン` over 0.00-8.98 s. The initial `イ` token is very low confidence and timestamps drift across the long combined segment.
- The single focused Japanese retry separated a low-confidence 0.00-4.16 s `イエーイ!` candidate from 4.30-7.86 s `癒しの…` and 7.86-8.16 s `風!`. The Japanese phrase and word evidence support a tentative “Healing wind!” caption, but the exact wording and whether it is an attack call remain unconfirmed. The initial cheer is omitted due weak token confidence.
- The independent English pass output “This is the end of the story, thank you for watching!” at 3.80-9.88 s. This generic outro conflicts with the Japanese ASR and is treated as a hallucination, not translated content.
- Next review should compare this exact scene against a supplied US-game script or obtain direct Japanese review; do not treat the call name as confirmed.

## Preview and checks

- `subtitled-preview.mp4` was generated from the original cached CPK, with its short video stream held on the final frame through the longer audio. `preview-frame.png` is a frame from the captioned preview at 6.0 s. These artifacts have not been used to verify caption wording or hardware timing.
- No original `GAME_11.csv` existed before this work, so there was no prior source CSV to back up.
- No official source was checked. No editor synchronization, pack build, or hardware test was performed.
