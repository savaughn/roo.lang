# GAME_19 translation notes

Source: `CINEPAK/GAME_19.CPK` from the local Magic Knight Rayearth (Japan) 4M import, disc identity `GS-9018 V1.007`; selected by cache key `6bab91a4eb1ea39f258940457316f4ee`. Manifest duration is 84.8 s. The original cached CPK was copied to `build/rayearth-game19/source.GAME_19.CPK`; extracted mono source-rate PCM is 22050 Hz and the separate ASR input is mono 16 kHz.

The Japanese draft is local faster-whisper medium, CPU int8, two threads, `condition_on_previous_text=False`, `vad_filter=False`, with word timestamps. Both raw passes are preserved in `build/rayearth-game19/asr-transcribe.json` and `asr-translate.json`. One focused retry was run on 70–80 s, preserved as `asr-focus-70-80.json`. The independent translation pass supports broad meanings but its timestamps are not used because they drift from Japanese speech. Caption timing follows Japanese ASR phrase spans, rounded to the nominal 60 Hz clock; these are draft timings, not human audio verification.

The reviewed set has 19 rows, cue 1, lowercase IDs `game19_001`–`game19_019`. It retains pauses in the ASR output (for example 13–29 s and 56–61 s) as gaps; a missing ASR segment is not treated as proven silence. The brief 12–13 s “あ……” is omitted from captions. Output strings use ASCII, at most two lines, 28 characters per line, and 63 bytes total. No same-cue overlaps; end frames are exclusive.

## Uncertainty

- 32.7–35.7 s: `あそこよ` is retained as “over there”; the final `誰?` is rendered “Who?” because the subject/addressee is unclear.
- 38.6–42.0 s: Raw ASR is garbled (`私を新刊…インファン`). `私は神官ザガート様の副官…イノーバ` and “I am Inouva, Lord Zagato's lieutenant” are tentative correction/normalization, not audio-confirmed wording.
- 50.1–51.4 s: ASR gives `不福か`; likely `不服か` (“Do you object?”), corrected by inference.
- 61.3–62.0 s: `炎の!` (“Flame!”) is a short, uncertain invocation and did not receive a focused retry.
- 73.1–75.5 s: Focused retry supports `未熟` (“inexperienced/immature”) after a noisy phonetic name. “Magic Knights... still inexperienced” is tentative; no missing verb was supplied.
- 76.7–77.62 s: Focused retry supports `アスコット`, normalized as Ascot; first pass had the noisy `アスゴッド`.
- 78.28–79.1 s: Focused retry supports `カルディナ`, normalized as Caldina.

Compare uncertain proper names and phrasing with the US version before treating this draft as final. No direct human listening, official dialogue check, editor synchronization, pack build/check, or hardware test was performed. The project backup `build/rayearth-game11-20/before-batch.roo.json` was inspected read-only and contains the 42-media import; no editor changes were made. No prior `GAME_19.csv` existed to back up.

Artifacts: `build/rayearth-game19/subtitles.json`, `script-reviewed.csv`, `GAME_19.srt`, raw ASR JSONs, `original.wav`, `speech.wav`, `subtitled-preview.mp4`, and `preview-frame.png`. Durable production source: this directory's `GAME_19.csv`.
