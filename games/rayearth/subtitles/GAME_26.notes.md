# GAME_26 — pending audio review

- Source: cached original `CINEPAK/GAME_26.CPK`, manifest `build/media-cache/imports/7cd73fcb18b3989695b1b6eb.json`, cache key `fef53cc558ab7c01b872681a3439eb49`; image identity `GS-9018 V1.007`; duration 5.933333 s.
- Audio was extracted from the original CPK to `original.wav` at 22,050 Hz mono and converted to `speech.wav` at 16 kHz mono. Local cached faster-whisper medium (CPU int8, 2 threads, no VAD) produced Japanese and English passes; one targeted Japanese retry is retained in this folder.
- Japanese outputs proposed `ご視聴ありがとうございました`; the English pass proposed a thank-you sign-off. Both Japanese outputs have high no-speech probability (~0.78–0.85) and compressed/poor word alignment. Repeating the same model does not independently establish speech; a generic sign-off is plausible language-model hallucination in this short cutscene.
- No caption rows are rendered pending direct audio review or other independent source evidence. `subtitles.json` is empty; CSV has headers only; SRT is empty. The generated preview is uncaptioned.
- No direct listening, official script comparison, editor synchronization, pack check, emulator test, or hardware test was performed.
