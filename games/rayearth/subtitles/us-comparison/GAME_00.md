# GAME_00 song comparison — alignment is ambiguous

## Scene evidence

The Japanese source is GS-9018 V1.007; the US source is T-12706H V1.000. Inventory identifies both as 91.913832-second GAME_00 clips but rates the match low/ambiguous: sampled grayscale 32x32 to 8x8 block-average aHash distances are [0, 32, 64] at 10%, 50%, and 90%. I inspected paired source frames at the first sample and around the flagged song_03/song_04 spans (32.4, 35.0, 37.6, 41.0, 45.0, and 45.96 s). The opening sample matches, while the flagged-span frames show substantially different shot sequences/compositions. Captures are in `build/rayearth-us-comparison/GAME_00/frames/`. This suggests different editing or sequence content; it does not establish audio alignment.

Inventory decoded-audio evidence also shows distinct native mono 22,050 Hz PCM tracks (4,053,400 bytes each). Japanese SHA256: `741814d847603abfd0303d7fb30421bcef83e1cf7349762f9c39a61987226c06`; US SHA256: `95ddd4996ba9c0e8c358a5e64f01b7588e009c71fce3151da3486d5c42b60c3d`.

## Flagged song phrases

- **song_03 (32.38–37.28 s):** the Japanese source draft tentatively describes the sea changing color; its opening noun is uncertain in existing ASR. The corresponding US frames show different images. No English lyric ASR was run because an isolated US transcript would not be meaningfully aligned to this Japanese line. I did not infer a US lyric or translate it back into Japanese.
- **song_04 (37.58–45.03 s):** the Japanese source draft tentatively describes weightlessness and wanting to be carried by the wind; the opening phrase is uncertain, while the existing English keeps the desire aspect. US frames show a different sequence through the span, and inventory similarity falls from 32 at midpoint to 64 at the late sample. There is no defensible line alignment, so no English lyric ASR or semantic comparison was attempted.

The opening frame match and equal clip duration are insufficient to establish same-timestamp lyric correspondence. Different audio may reflect adaptation, editing, or both; this comparison cannot distinguish them.

## Recommendation and limits

No Japanese-source correction is supported; `proposed-jp-rows.json` is empty. Keep both existing phrases tentative as noted in `games/rayearth/script.csv` and `build/rayearth-game00/review-notes.md`. No lyric text was back-translated or copied from an outside source. No production captions, editor, runtime, or pack were changed. No direct audio listening, official lyric check, or hardware test was performed.
