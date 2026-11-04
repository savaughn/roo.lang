# GAME_21 translation review — ASR-assisted draft

- Source: cached original `CINEPAK/GAME_21.CPK`, manifest `build/media-cache/imports/7cd73fcb18b3989695b1b6eb.json`, asset cache key `e71d64bbb226d4ca0ab8007dce6d6e52`; image identity `GS-9018 V1.007`. Manifest duration: 25.0 s.
- Audio evidence: source-rate mono PCM extracted from the original CPK to `original.wav` (22,254 Hz); separate mono 16 kHz `speech.wav` used for recognition.
- Local ASR: cached faster-whisper medium, CPU int8, 2 threads, Japanese word timestamps, no VAD; independent English translation pass retained. One targeted Japanese retry on 0–6.2 s. Raw outputs and metrics are retained as `asr-ja.json`, `asr-en.json`, and `asr-ja-opening-retry.json`.
- The opening retry hears nonlexical/impact-like material (`バシャーン`, `うっ`, groaning), while the independent English pass hallucinated “It's coming!”; no caption is assigned there. This is a transcript disagreement, not a claim of confirmed silence.
- Rows 1 and 5 are ASR-assisted phrase renderings. The Japanese opening `頭が` is fragmentary; “My head!” is supported by the English pass but phrase completion is inferred.
- Rows 2–4 normalize the name-call to `Lafarga`, following the consistent spelling used in the nearby GAME_18/20 drafts; Japanese recognition and English recognition are phonetic and do not confirm official romanization. The three call intervals are an editorial split of a prolonged Japanese ASR segment, supported by three separate English-pass detections.
- Row 6 translates `口ほどにもない` idiomatically as “All talk.”; the independent English ASR literalized the mouth idiom and is not followed.
- All timing is a draft on cue 1 at nominal 60 Hz. No direct listening, official script comparison, editor synchronization, pack check, emulator test, or hardware test was performed. Subtitle captions are printable ASCII, at most 28 characters per line, under 63 bytes, with no same-cue overlap; source phrase boundaries remain ASR-derived.
