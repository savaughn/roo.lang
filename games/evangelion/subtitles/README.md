# Evangelion movie translation coverage

Movie IDs refer to the matching GS-9051 V1.005 FILM catalog. CSV times use each movie's native clock and an exclusive end. `|` separates two caption lines. The English and Japanese source columns are UTF-8, and the text sent to the renderer is printable ASCII.

| Movie | Paired audio | Evidence and status |
|---|---|---|
| `4007.CPK` | `4006.ADP` | Five ASR-assisted narration drafts. Focused recognition left the opening source ambiguous. The final two promo lines need audio review. The first caption and cleanup were verified headlessly. |
| `4009.CPK` | `4008.ADP` | Twelve ASR-assisted promo drafts. Several Kansai phrases, the band exchange, and names need audio review. |
| `4001.CPK` | `4000.ADP` | Nine opening-song drafts from supplied audio. The garbled span around 67–82 seconds was omitted pending audio review. |
| `4003.CPK` | `4002.ADP` | ASR identifies English singing through 64.42 seconds. A Japanese signoff proposed in a focused tail pass has high hallucination risk and needs audio review. |
| `4005.CPK` | `4004.ADP` | Offline medium produced inconsistent results over this 151.53-second asset. Recognition includes short music fragments and apparent hallucinations. Needs audio review. |
| `3103.CPK` | `3102.ADP` | Offline medium returned zero Japanese segments. Audio needs review. |
| `4011.CPK` | `4010.ADP` | Offline medium returned no segments in either the Japanese or English pass. Audio needs review. |
| `4013.CPK` | `4012.ADP` | Japanese and English passes gave incompatible or impossibly short phrases. The outputs were rejected. Audio needs review. |

## In-game clip drafts (2026-11-09)

`english-draft-10` adds 165 movies to the six above (3601, 3603, 3605, 4001, 4007, 4009), for 171 CSVs and 1,249 rows.

| Movie IDs | CSVs | Rows |
|---|---|---|
| 32xx | 5 | 5 |
| 36xx | 12 | 19 |
| 37xx | 17 | 20 |
| 40xx | 3 | 26 |
| 50xx | 8 | 137 |
| 52xx | 37 | 287 |
| 54xx | 47 | 445 |
| 56xx | 22 | 166 |
| 58xx | 12 | 107 |
| 61xx | 8 | 37 |

Method and evidence labels:

- **Japanese:** ASR-assisted only (cached medium model, `build/evangelion/translation/NNNN/asr-ja.json`). Nobody listened to the audio. ASR errors in names and terms were read through from context (for example シュタ as 使徒, ミスアト as Misato) and each such reading is stated in the row's `note`.
- **English:** first drafts by lower-cost agents in six groups from `skeleton.csv` files written by `games/evangelion/draft_rows.py skeleton`, following `build/evangelion/translation/reports/BRIEF.md`. Their reports, with omitted segments and uncertain rows, are `build/evangelion/translation/reports/group-A.md` to `group-F.md`.
- **Lead review:** one pass over every new row against the ASR text and scene context. 110 rows were reworded; those carry "English revised in lead review ... not audio-reviewed" in `note`. The pre-review CSVs are in `build/evangelion/translation/backup-pre-review/`.
- **Tentative rows:** an id ending in `?` marks a row whose Japanese or meaning is uncertain. Treat these first in any audio review.
- **Timing:** draft, from ASR segment times. Rows shorter than about 0.9 s were extended into following silence where there was room. No timing was checked against picture.
- **Not done:** audio review, comparison with the anime or manga, any preview or hardware viewing of these clips.

Omitted on purpose: segments that are ASR hallucinations over music or silence (for example the "ご視聴ありがとうございました" outputs in 31xx, 33xx, 34xx and 60xx), and two on-screen day counters in 5648. 138 catalog movies have no CSV: 66 have empty ASR and the rest had only rejected or garbled output (including 4003, 4005, 4011, 4013, 3103, 5624, 5626, 5494, 5816, 5828, 5274, 5278). A recognition gap is not confirmed silence.

Check every CSV against the pack rules (two lines, 28 characters, pixel width for the movie's size, glyph cache, save footprint, no overlap, times inside the movie):

```sh
python3 games/evangelion/draft_rows.py check games/evangelion/subtitles/*.csv
```

An empty result leaves speech and song coverage unresolved. The local WAVs, raw ASR, and draft review files are under `build/evangelion/translation/`. The source CSVs here contain actual caption rows. Movie and menu coverage remains incomplete.

To generate local ASR evidence for more movies with the cached medium model and installed `faster-whisper` runtime:

```sh
HF_HUB_OFFLINE=1 build/evangelion/speech-env/bin/python games/evangelion/transcribe.py 4001 4003 4005 \
  --assets build/evangelion/movies/assets --models build/speech-models \
  --out build/evangelion/translation-recheck
```
