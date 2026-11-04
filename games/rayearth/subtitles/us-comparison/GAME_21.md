# GAME_21 US comparison — repeated calls and opening remain uncertain

## Scene and audio match

The Japanese source is GAME_21 from GS-9018 V1.007; US is GAME_21 from T-12706H V1.000. Both clips are 25 seconds. Inventory reports a high-confidence sampled scene match, with grayscale 32x32 to 8x8 block-average aHash Hamming distances [0, 0, 0] at 2.5, 12.5, and 22.5 seconds. I inspected paired frames at 12.5 seconds; they show the same character and cliff scene. This is sampled evidence, not exhaustive identity.

The audio differs. Both originals decode to mono signed 16-bit PCM at native 22,254 Hz, 1,112,700 bytes each. JP SHA256: `1315579c7d91414e09cb46407493eb206bcc4e5a469c6c2934194a837d4b2cbd`; US SHA256: `77c1fcd33ab5a49f774dd912f9d387b22acd1a11017c3b61ae2a2ec2ebf783f8`. Source-rate US WAV, 16 kHz ASR copy, PCM, and frame captures are in `build/rayearth-us-comparison/GAME_21/`.

## Comparison

US ASR used cached faster-whisper medium, CPU int8, two threads, no VAD, and word timestamps. One focused retry covered 0–6.2 seconds. Raw outputs and metrics are `us-asr-en.json` and `us-asr-en-focused.json`. Existing Japanese raw material is under `build/rayearth-game21/`; Japanese ASR was not rerun.

- **Opening, 0–6.18 s:** the Japanese focused retry produced uncertain impact/groan-like material (`バシャーン`, `うっ`, `うおお…`). The Japanese-to-English pass guessed “It’s coming!”; the focused US retry instead guesses “Tickle!” with low word probability (0.40). These outputs do not establish a lexical phrase. The opening remains uncaptioned; this is unresolved speech/noise, not confirmed silence.
- **Head fragment, 6.42–7.64 s:** Japanese ASR gives `頭が`, but the `頭` word probability is only 0.013. US ASR says “What’s wrong with my head?” and the Japanese-to-English pass says “My head!” This supports the head-related context, not the full sentence. Keep the existing fragment rendering cautious; do not import the English completion.
- **Repeated name calls:** Japanese ASR has a stretched `ラファーガー` segment from 7.64–11.64 s and another from 12.78–19.36 s, with unreliable internal word boundaries. The Japanese-to-English pass separates three detections. US ASR says “Ruffarga?” at 7.86–8.54 and “Ruffarga!” at 17.44–18.18, but does not identify a corresponding middle call in its primary transcript; it also hypothesizes “Bye-bye, Ruffarga” near 23.52–24.76. This phonetic evidence does not establish the Japanese call count or boundaries. US timings are not transferred. “Ruffarga” is ASR spelling, and draft Lafarga remains tentative rather than official spelling.
- **口ほどにもない, 23.12–24.54 s:** the Japanese idiom is rendered directly as “All talk.” US ASR instead hypothesizes “Bye-bye, Ruffarga”; the independent Japanese-to-English pass literalizes the mouth idiom. Neither English ASR result supports changing the direct Japanese meaning. Keep “All talk.”

## Recommendation and limits

No Japanese-source correction is proposed; `proposed-jp-rows.json` is empty. Preserve the tentative repeated-call segmentation, omit the uncertain opening phrase, keep the head line fragmentary, and retain “All talk.” Production captions, editor, runtime, and pack were not changed. No human listening, official script comparison, or hardware test was performed.
