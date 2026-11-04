# GAME_06 US comparison — unresolved Japanese wording

## Scene match and source identity

The Japanese source is GS-9018 V1.007; the supplied US source is T-12706H V1.000. Both GAME_06 movies are 11.433360 seconds. The setup inventory reports perceptual frame matches with Hamming distance 0 at 1.143, 5.717, and 10.290 seconds. I also inspected source frames at 2 and 5 seconds: both show the same character, red orb, and flame transformation. US and JP frame captures are under build/rayearth-us-comparison/GAME_06/frames/; the Japanese contact sheet is build/rayearth-game06/contact-sheet.jpg.

The two decoded audio tracks differ. At native mono 22,254 Hz, each PCM stream is 508,876 bytes; JP SHA256 is 3708e235bcddb4cf762fc8c53b8ae6f3935c46153de1bee99dc0602b212e2ed3, and US SHA256 is 066bd2179772bef5a8c24f208bdca441cb3448675bd1b8446a2cc43772187a17. The original-rate US WAV, 16 kHz ASR WAV, and decoded PCM are retained in this folder.

## Comparison

The existing Japanese ASR evidence is not reliable enough to translate. The full Japanese pass outputs 我らは 恐れずに 捧げる! but has avg_logprob -2.37 and malformed/collapsed token timestamps. A focused retry produced unrelated gibberish (ハスキング / HONOU meals) with avg_logprob -3.18 and very low word probabilities. Those existing outputs remain in build/rayearth-game06/; Japanese ASR was not repeated.

Local US English transcription with cached faster-whisper medium (CPU int8, two threads, no VAD) produced raw ASR “Fire around! Blast!” at 4.68–8.38 s. One focused retry reproduced it at 4.68–8.40 s. “Blast!” has probability about 0.985–0.988; “Fire” about 0.70–0.73; “around!” is much less certain at about 0.33–0.50. Given the matched fire transformation scene, “Fire Arrow! Blast!” is a plausible contextual normalization of the uncertain word “around,” not an exact or confirmed transcript. Raw outputs and metrics are in us-asr-en.json and us-asr-en-focused.json. This is ASR-assisted US wording, not human-reviewed dialogue.

The US track is distinct in a visually matched transformation scene, but this comparison is inconclusive: the Japanese wording is unavailable from reliable ASR, and the US ASR itself is uncertain. A US attack call is plausible, but missing Japanese wording cannot establish a localization departure or a word-for-word relationship. No Japanese correction or proposed caption row is defensible. Keep GAME_06 production captions empty until Japanese speech can be reviewed directly or supported by reliable Japanese-language evidence. Generic signoff hypotheses are unsupported.

## Status and limits

comparison.json records the source hashes, scene-match evidence, ASR passages, and remaining uncertainty. proposed-jp-rows.json is empty. No production captions, editor, runtime, or pack were changed. No official script was checked, and no human listening or hardware test was performed.
