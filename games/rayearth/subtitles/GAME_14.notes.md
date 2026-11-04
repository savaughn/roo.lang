# GAME_14 draft review

- Disc/import: Magic Knight Rayearth (Japan) (4M), identity `GS-9018   V1.007`.
- Movie: `CINEPAK/GAME_14.CPK`, cache key `2d9c5f7ac4a65b15e3a3db2e3a3f39ee`, manifest duration 4.666667 s.
- Original source: `build/media-cache/assets/2d9c5f7ac4a65b15e3a3db2e3a3f39ee.cpk`. Audio extracted as source-rate mono PCM (`original.wav`, 22254 Hz); ASR used separate mono 16000 Hz `speech.wav`.
- Local ASR: faster-whisper medium, CPU/int8, 2 threads, local-only. Full Japanese recognition and independent English translation used word timestamps, no VAD, and `condition_on_previous_text=False`. One focused Japanese retry used the 2.30-4.65 s crop with beam size 1.
- One ASR-assisted draft: “I'm off!” (`行ってきます`), cue 1, frames 175-262 (2.92-4.37 s at nominal 60 Hz). This is a natural English rendering of the departure phrase, not human-reviewed.

## Recognition evidence

- Full Japanese pass: `行ってきます`, 2.92-4.36 s, average log probability -0.999. The first token confidence was 0.583; the remaining tokens were higher.
- Independent English translation pass: “I'm going.”, 2.80-4.16 s.
- Focused Japanese retry: `行ってきます`, segment 2.30-4.34 s, average log probability -0.476. Its start coincides with the crop boundary, so the caption uses the full-pass onset (2.92 s).
- The passes support the Japanese phrase and basic meaning; “I'm off!” is an idiomatic draft. No unresolved wording is proposed. No human listening or official US-game script comparison was performed.

## Preview and checks

- The original CPK has 2.333 s of video and 4.667 s of audio. The preview holds the final video frame to cover the audio tail. `preview-frame.png` is extracted from the subtitled preview at 3.5 s, inside the caption interval.
- No original `GAME_14.csv` existed before this work, so there was no prior source CSV to back up.
- No editor synchronization, pack build, or hardware test was performed.
