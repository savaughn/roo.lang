# Sakura Wars 2 disc 1 movie drafts (SK2MV_NN)

ASR-assisted first drafts. Not listened to by a person, not checked against the game.
A stronger-model text review on 2026-11-08 (no listening) rewrote 41 rows where the ASR was plainly garbled
(series tagline, episode titles, opening-song refrain, names) and removed 9 rows that were ASR noise
(SK2MV_03 "1分" x4, SK2MV_34 sound-effect tag, SK2MV_38 four noise rows); the raw ASR stays in `build/`.
Those rewrites are inferences and are marked in each row's note. The row counts in the table below are
from before that review; run `transcribe_movies.py --validate` for current counts.
Timing is provisional (floor(seconds x 30) from the movie start, 30 Hz) and cue numbers are provisional
(movie number + 1). There is no runtime support for these movies, and no movie hook has been verified.

Source: Sakura Taisen 2 - Kimi, Shinitamou Koto Nakare (Japan) (Disc 1) (Rev A), disc 1 movies
`SAKURA1/SK2MV_NN.CAK` (24 movies, Sega FILM/Cinepak, ADX stereo 44.1 kHz audio).
Recognition: faster-whisper medium, CPU int8, `language="ja"`, `word_timestamps=True`,
`condition_on_previous_text=False`, local files only. Outputs are in
`build/sakura-wars-2/movies/SK2MV_NN/` (`asr-ja.json`, and `asr-ja-vad.json` where a retry ran).

## Per-movie summary

| id | duration (s) | ASR segments (first pass) | VAD retry | caption rows | UNCERTAIN rows | content (from ASR only) |
|---|---|---|---|---|---|---|
| SK2MV_00 | 95.97 | 8 | yes, no text | 8 | 8 | sung passage (ASR reads as lyrics, not identified); two ASR segments dropped |
| SK2MV_03 | 94.64 | 6 | yes, 1 segment | 6 | 6 | four repeated "1分" segments; "めざめよ"; "one drink?" line |
| SK2MV_04 | 15.23 | 6 | yes, one hallucination only (not used) | 3 | 3 | grunts and humming only |
| SK2MV_05 | 28.13 | 9 | yes, 1 segment | 9 | 9 | grunts and short angry lines |
| SK2MV_06 | 31.43 | 2 | yes, no text | 2 | 2 | scream and "thank you", both low confidence |
| SK2MV_07 | 13.00 | 3 | no | 3 | 2 | short lines about the sea and a backdrop; name |
| SK2MV_08 | 22.54 | 0 | yes, no text | 0 | 0 | no speech recognized (header-only CSV) |
| SK2MV_09 | 19.73 | 3 | no | 3 | 2 | "You are...", name, self-introduction |
| SK2MV_10 | 32.77 | 6 | yes, 2 segments | 5 | 3 | short shouted lines; "Ogami-san" calls; one segment dropped |
| SK2MV_11 | 37.04 | 10 | yes, no text | 8 | 3 | exclamations; a device-name line; "the sea" |
| SK2MV_30 | 27.80 | 0 | yes, no text | 0 | 0 | no speech recognized (header-only CSV) |
| SK2MV_31 | 19.10 | 0 | yes, no text | 0 | 0 | no speech recognized (header-only CSV) |
| SK2MV_33 | 11.34 | 1 | no | 1 | 1 | "Stay tuned for next time!" |
| SK2MV_34 | 17.13 | 1 | yes, no text | 1 | 1 | ASR sound-effect tag only; likely not speech |
| SK2MV_35 | 18.00 | 0 | yes, no text | 0 | 0 | no speech recognized (header-only CSV) |
| SK2MV_36 | 18.00 | 0 | yes, no text | 0 | 0 | no speech recognized (header-only CSV) |
| SK2MV_38 | 44.00 | 8 | yes, one hallucination only (not used) | 6 | 6 | mostly low-confidence noise; "Stay tuned for next time!" |
| SK2MV_39 | 38.00 | 5 | yes, 1 segment (corroborates) | 4 | 2 | emergency announcement (evacuate, fall back, victory) |
| SK2MV_43 | 25.00 | 7 | no | 7 | 4 | theater lobby announcement; next-time preview |
| SK2MV_44 | 25.00 | 3 | no | 3 | 2 | next-time preview (Iris letter); short narration |
| SK2MV_45 | 25.00 | 5 | no | 5 | 4 | next-time preview; "arranged meeting" line |
| SK2MV_46 | 25.00 | 8 | no | 8 | 6 | greeting in dialect; next-time preview |
| SK2MV_47 | 25.00 | 3 | no | 7 | 5 | narration on summer break; next-time preview |
| SK2MV_48 | 25.00 | 3 | no | 6 | 5 | narration; next-time preview; closing question |

Totals: 24 movies, 97 first-pass ASR segments (lowest avg_logprob -2.51, SK2MV_38), one VAD retry pass
over 15 movies, 95 caption rows, 74 UNCERTAIN rows (78%). Five movies (08, 30, 31, 35, 36) have no
recognized speech in either pass and get header-only CSVs. That is "no speech recognized", not confirmed silence.

Movies 43-48 are each 25.0 s per ffprobe; this was not checked against the disc.

## Retry decisions

One VAD retry pass (`vad_filter=True`, `asr-ja-vad.json`) was run for 15 movies: 00, 03, 04, 05, 06, 08,
10, 11, 30, 31, 34, 35, 36, 38, 39. Each was chosen because the first pass was empty or looked like
hallucination (repeated text, a closing "ご視聴ありがとうございました", avg_logprob below -1.0, or high
no_speech_prob). No second retry was run. The VAD pass only corroborated first-pass lines (SK2MV_03 at 90.03 and SK2MV_10 "貴様!" and "待て!",
and SK2MV_39 "緊急事態") and produced one hallucinated closing phrase in 04 and 38 that was not used.
It recovered no new speech in any movie, and SK2MV_05 "ああっ" (0.30-0.92) was not added as a row.

## Dropped ASR segments (not in the CSVs)

- SK2MV_00 29.38-29.52 (Korean/English logo text, no_speech_prob 0.90) and 93.14-95.94
  ("ご視聴ありがとうございました", no_speech_prob 0.84).
- SK2MV_10 30.04-32.74 ("ご視聴ありがとうございました", no_speech_prob 0.88).
- SK2MV_39 35.18-37.98 ("ご視聴ありがとうございました", no_speech_prob 0.88).

These are common Whisper closing or logo hallucinations. The original segments are still in `asr-ja.json`.
Kept as rows but marked UNCERTAIN: SK2MV_34 "【効果音】" (a sound-effect tag), and the four
repeated "1分" segments in SK2MV_03.

## Notes for review

- Hand-split rows: SK2MV_00 (58.22-72.06), SK2MV_47 (3.72-13.38), SK2MV_48 (3.96-20.66). These split one
  ASR segment into several rows, so the start/end times are guesses, not measured.
- Name and term choices: known names are used as listed (Fujieda Kaede, Ogami, Iris, Sakura Wars 2 title,
  Imperial Assault Force, Taisho). Names not on the list (Ayame, Honjo, Deniyakko, Sakura Yakko, Hinotama)
  are ASR-only and marked UNCERTAIN.
- The title "さくら大戦2/対戦2" appears in ASR as both 大戦 and 対戦; this is unresolved and marked UNCERTAIN.
- Vowels in sung passages and repeated kana loops (SK2MV_38 "いいい") have no lexical meaning and are marked UNCERTAIN.

## Commands run

Repository root: `/path/to/roo.lang`. Python: `build/evangelion/speech-env/bin/python`.
CUE: `build/sakura-wars-2/disc1/Sakura Taisen 2 - Kimi, Shinitamou Koto Nakare (Japan) (Disc 1) (Rev A).cue`

```sh
# 1. test on one movie
build/evangelion/speech-env/bin/python games/sakura-wars-2/tools/transcribe_movies.py 00 \
  --image "build/sakura-wars-2/disc1/Sakura Taisen 2 - Kimi, Shinitamou Koto Nakare (Japan) (Disc 1) (Rev A).cue" \
  --models build/speech-models --out build/sakura-wars-2/movies

# 2. full pass over all 24 disc 1 movies (00 skipped as already done)
build/evangelion/speech-env/bin/python games/sakura-wars-2/tools/transcribe_movies.py \
  --image "build/sakura-wars-2/disc1/Sakura Taisen 2 - Kimi, Shinitamou Koto Nakare (Japan) (Disc 1) (Rev A).cue" \
  --models build/speech-models --out build/sakura-wars-2/movies

# 3. one VAD retry pass (15 movies)
build/evangelion/speech-env/bin/python games/sakura-wars-2/tools/transcribe_movies.py --vad \
  00 03 04 05 06 08 10 11 30 31 34 35 36 38 39 \
  --image "build/sakura-wars-2/disc1/Sakura Taisen 2 - Kimi, Shinitamou Koto Nakare (Japan) (Disc 1) (Rev A).cue" \
  --models build/speech-models --out build/sakura-wars-2/movies

# 4. CSV rows were written from one reviewed row set (kept outside the repo, in the session scratchpad),
#    then validated:
python3 games/sakura-wars-2/tools/transcribe_movies.py --validate
```

Validator result: `checked 24 file(s), problems=0`. It checks the header, ASCII English, at most 2
lines of 28 characters, 63 bytes, cue number, the "ASR-draft; no human listening" note prefix, id format,
end > start, overlaps within each movie, and end frames within the movie duration.

Files: `games/sakura-wars-2/tools/transcribe_movies.py` (extract, ASR, `--vad`, `--validate`);
`games/sakura-wars-2/subtitles/SK2MV_NN.csv` (24 files); this README.

## Status

ASR-assisted drafts only. Nobody has listened to the audio; no reviewer has checked the text; timing is
30 Hz provisional; cue numbers are provisional; no runtime, pack, or hardware check has been done.
