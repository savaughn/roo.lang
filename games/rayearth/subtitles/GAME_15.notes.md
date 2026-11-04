# GAME_15 draft review: object unresolved

- Disc/import: Magic Knight Rayearth (Japan) (4M), identity `GS-9018   V1.007`.
- Movie: `CINEPAK/GAME_15.CPK`, cache key `116f3cba3b8c5eb485a3eb2da8137fa6`, manifest duration 15.065034 s.
- Original source: `build/media-cache/assets/116f3cba3b8c5eb485a3eb2da8137fa6.cpk`. Audio extracted as source-rate mono PCM (`original.wav`, 22050 Hz); ASR used separate mono 16000 Hz `speech.wav`.
- Local ASR: faster-whisper medium, CPU/int8, 2 threads, local-only. Full Japanese recognition and independent English translation used word timestamps, no VAD, and `condition_on_previous_text=False`. One focused Japanese retry used a 5.50-11.30 s crop, beam size 1.
- One tentative caption: “I'm sorry I couldn't help.”, cue 1, frames 380-610 (6.33-10.17 s at nominal 60 Hz). The English omits the object because it is unresolved.

## Recognition evidence and uncertainty

- Full Japanese pass: `ごめんね、ジムにお助けられなくて`, 6.34-10.16 s, average log probability -0.516.
- Independent English translation: “I'm sorry. I couldn't save Jim.”, 5.50-9.24 s.
- Focused Japanese retry: `ごめんね、ジムにお助けられなくて`, 6.30-10.08 s, average log probability -0.510. Both Japanese passes repeat `ジム` and the English pass also hears “Jim”; there is no reliable basis here to replace that object with “you.” The caption keeps the apology and inability while omitting the disputed object. The raw Japanese ASR text is preserved in the authoring row.
- The focused pass also emitted a weak `えっ!?` candidate at 10.08-11.22 s (first token probability 0.012); it is omitted. This does not establish silence.
- Next review: compare this exact scene and object wording with the matching supplied US-game script. No human listening or official source check has occurred.

## Preview and checks

- The original CPK has 0.377 s of video and 15.065 s of audio. The preview holds the final video frame through the audio; `preview-frame.png` is extracted from the subtitled preview at 8.0 s inside the caption interval.
- No original `GAME_15.csv` existed before this work; it was created as the durable reviewed source.
- No editor synchronization, pack build, or hardware test was performed.
