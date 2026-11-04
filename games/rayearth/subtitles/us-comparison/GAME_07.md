# GAME_07 US comparison — title wording remains unresolved

## Scene and audio match

The Japanese source is GS-9018 V1.007; the US source is T-12706H V1.000. Both GAME_07 clips are 9.566640 seconds. The completed inventory reports high-confidence sampled visual matches: grayscale 32x32 to 8x8 block-average aHash Hamming distances [0, 0, 0] at 0.9567, 4.7833, and 8.61 seconds. I inspected paired source frames at 8.61 seconds; both show the same woman speaking in the same interior scene. Source captures are retained under build/rayearth-us-comparison/GAME_07/frames/.

The decoded audio differs. Native mono 22,254 Hz s16le PCM is 425,792 bytes per clip; JP SHA256 is 3a13ebf4696bfc45266d145ff63203b852598cc5af742227293ec2a106db7f75 and US SHA256 is f5adabc66f38e768a7fc74bd437a77709d9e9292ec6fd98079efb7f21aede083. The source-rate US WAV, mono 16 kHz ASR WAV, and decoded PCM are retained in this folder.

## Comparison

Local US-English transcription used cached faster-whisper medium, CPU int8, two threads, no VAD, and word timestamps. One focused retry covered the title segment from 6.7–9.56 seconds. Raw outputs and metrics are in us-asr-en.json and us-asr-en-focused.json.

The first Japanese line and US line both welcome the Magic Knights. The US ASR adds “it is my duty,” a wording expansion.

The following Japanese draft has 歓迎するわ and a later self-introduction: 私はプレセア. Raw ASR for the job title varies (相手 / 奏子), and 創師 is an inferred correction. The US ASR rearranges the introduction: it says “Oh, and by the way, my name is Precia,” then “I'm the Senior Commander here on Sephiroth.” One focused retry repeats “Senior Commander” (Senior word probability about 0.61; Commander about 0.99). This is evidence for the US-language rendering in this track, not proof that the Japanese game line says 創師 or that “weaponsmith” is correct. It may be a localization rewrite or an English ASR error. I did not use an official character bio or outside source to settle the game dialogue.

Precia/Presea and Sephiroth/Cephiro are ASR spelling variants, not official name-spelling evidence.

## Recommendation and limits

Keep the Japanese title wording/correction tentative. No proposed Japanese-source row is available. Production captions, editor, runtime, and pack were not changed. No Japanese ASR was rerun, no official dialogue source was checked, and no direct human listening or hardware test was performed.
