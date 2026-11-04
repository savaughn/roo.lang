# GAME_18 draft review: name romanization tentative

- Disc/import: Magic Knight Rayearth (Japan) (4M), identity `GS-9018   V1.007`.
- Movie: `CINEPAK/GAME_18.CPK`, cache key `25f6272847a0930ca65f04f9d40accb8`, manifest duration 7.365170 s.
- Original source: `build/media-cache/assets/25f6272847a0930ca65f04f9d40accb8.cpk`. Audio extracted as source-rate mono PCM (`original.wav`, 22050 Hz); ASR used separate mono 16000 Hz `speech.wav`.
- Local ASR: faster-whisper medium, CPU/int8, 2 threads, local-only. Full Japanese recognition and independent English translation used word timestamps, no VAD, and `condition_on_previous_text=False`. One focused Japanese retry used a 4.10-7.30 s crop with beam size 1.
- Three captions are proposed at cue 1: frames 149-246 “Who are you?”, 266-382 “My name is Lafarga.”, and 382-440 “What do you want?” (nominal 60 Hz). The romanization “Lafarga” is tentative and should be checked against the matching US-game script.

## Recognition evidence and uncertainty

- Full Japanese pass, 2.48-7.32 s: `何だお前たちは 私の名はラファーが何か用か` (average log probability -0.460). The output joined the clauses and missegmented the name ending. Most words were high confidence; the opening 何 and final name syllable が were weaker.
- Independent English pass, 2.28-7.20 s: “What are you? My name is Lafargue. What do you want?” The final name spelling is not settled by these outputs.
- Focused Japanese retry on 4.10-7.30 s: `私の名はラファー何か用か` (average log probability -0.393). It supports the name's phonetics and final question but omits a clearly separated name-ending syllable.
- Row 1 renders the first question naturally as “Who are you?” while the translate pass was more literal (“What are you?”). The phrase meaning is draft-level; no human listening or official source review was done.
- Next review: compare this scene and the name spelling with the matching supplied US-game script. Do not treat Lafarga/Lafargue spelling as confirmed.

## Preview and checks

- The original CPK has 3.700 s of video and 7.365 s of audio. The preview holds the final video frame through the audio tail. `preview-frame.png` is extracted from the subtitled preview at 5.2 s inside caption 2.
- No original `GAME_18.csv` existed before this work, so there was no prior source CSV to back up.
- No editor synchronization, pack build, or hardware test was performed.
