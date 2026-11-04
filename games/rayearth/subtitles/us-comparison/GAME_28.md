# GAME_28 US comparison — inconclusive

## Scene match and source identity

The Japanese source is GS-9018 V1.007; the supplied US source is T-12706H V1.000. Both clips run 26.852608 seconds. The completed setup inventory reports a high-confidence sampled scene match: grayscale 32x32 to 8x8 block-average aHash Hamming distances are 0 at 10%, 50%, and 90% of each clip (2.685, 13.4263, and 24.167 seconds). I inspected the paired source frames at 13.4263 seconds; both show the same gold-armored figure in the same shot. The matched source frames are retained under build/rayearth-us-comparison/GAME_28/frames/.

The decoded mono 22,050 Hz audio differs. Each PCM stream is 1,184,200 bytes; JP SHA256 is 982a7f68ee69f92e68893fbe3c4423bebfebb7d397d7415f1120fdbab2290e45 and US SHA256 is 5effff7486ca70bbc287d89fc553d01486e0618fb9abb0b7073f037bc6ced04e. The original-rate US WAV, 16 kHz ASR WAV, and decoded PCM are retained in this folder.

## Comparison

The existing Japanese recognition remains unusable for translation. The full pass produced repeated gibberish, including →※フレーズアフォーランド, and the focused Japanese retry returned - エンディング-. A separate Japanese translate pass invented the generic “This is the end of this video.” Those outputs have high no-speech probabilities and badly collapsed timestamps. Their raw files remain in build/rayearth-game28/; Japanese recognition was not repeated.

The local US English transcription pass returned no segments. One focused English retry returned “Thanks for watching!” over 0–4.68 s, but no_speech_prob is 0.450, the “Thanks” word probability is 0.0007, and its word timings collapse across the span. This looks like another generic signoff hypothesis, not reliable US dialogue.

The audio tracks differ in the visually matched scene, but ASR provides no reliable wording from either language. The result is inconclusive: it does not establish a US dialogue line or a localization departure. The differing US PCM alone cannot correct or replace Japanese source wording. No Japanese correction or proposed source row is defensible; keep production captions empty pending direct listening or reliable script evidence.

## Status and limits

comparison.json records the scene/audio evidence, ASR metrics, and unresolved question. proposed-jp-rows.json is empty. Production captions, editor, runtime, and pack were not changed. No official source was checked, and no human listening or hardware test was performed.
