# GAME_12 draft review

- Disc/import: Magic Knight Rayearth (Japan) (4M), identity `GS-9018   V1.007`.
- Movie: `CINEPAK/GAME_12.CPK`, cache key `28ff09e59e5851aada5e3397fe1ebed4`, manifest duration 7.433360 s.
- Original source: `build/media-cache/assets/28ff09e59e5851aada5e3397fe1ebed4.cpk`. Audio extracted as source-rate mono PCM (`original.wav`, 22254 Hz); separate mono 16000 Hz ASR WAV is `speech.wav`.
- Local ASR: faster-whisper medium, CPU/int8, 2 threads, local-only. Japanese recognition and independent English translation used word timestamps, `condition_on_previous_text=False`, no VAD. One focused Japanese retry used the 4.5-7.4 s crop, beam size 1.
- One strong ASR-assisted draft: “Thank you.” (`ありがとう`), cue 1, frames 318-396 (5.30-6.60 s at nominal 60 Hz). The Japanese wording is machine-supported, not human-reviewed.

## Recognition evidence

- Full Japanese pass: `ありがと`, 5.30-6.60 s, average log probability -1.123. Its first token was low confidence; `が` and `と` were stronger.
- Independent English translation pass: “Thank you.”, 5.42-6.50 s.
- Focused Japanese retry on 4.50-7.40 s: `ありがとう`, 4.50-6.30 s, word confidence 0.938. The broader segment start matches the crop boundary, so the row uses the full-pass onset at 5.30 s and holds through the full-pass end at 6.60 s.
- The passes agree on the short thanks phrase; no unresolved wording is proposed. No human listening or official source check was performed.

## Preview and checks

- The original CPK has 3.733 s of video and 7.433 s of audio. The subtitled preview holds the final video frame through the audio tail and overlays the caption at its timed interval. `preview-frame.png` is extracted from the subtitled preview at 5.8 s, inside the caption.
- No original `GAME_12.csv` existed before this work, so there was no prior source CSV to back up.
- No editor synchronization, pack build, or hardware test was performed.
