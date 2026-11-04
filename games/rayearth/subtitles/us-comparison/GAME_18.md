# GAME_18 US/JP comparison

## Scene and audio match

Inventory pairs Japanese `CINEPAK/GAME_18.CPK` (`GS-9018 V1.007`) with US `CINEPAK/GAME_18.CPK` (`T-12706H V1.000`). Both are 7.36517 seconds. Sampled frame aHashes at 10%, 50%, and 90% have Hamming distances 0/0/0; frames at 3.683 seconds were visually inspected and are identical.

Decoded mono PCM differs: both are 22,050 Hz with 162,402 samples / 324,804 bytes; only 18 samples match and Pearson correlation is -0.011. US original-rate and 16 kHz ASR WAVs are under `build/rayearth-us-comparison/GAME_18/`.

## US speech evidence

Local faster-whisper medium, CPU/int8, two threads, English transcription, word timestamps, no VAD. Full pass: “Wow! Well, what do we have here? My name is Refarga. Is there something I can do for you?” One focused retry on the name/introduction: “My name is Rafarca. Is there something I can do for you?” The name candidate varies and is only moderately confident (0.588 / 0.536). The US phonetics support a Lafarga-like name but do not establish its official spelling.

## Japanese comparison

Existing Japanese ASR was reused without rerunning. Both Japanese passes recognize the self-introduction and phonetic sequence `ラファー`; the full pass adds a low-confidence `が`, while the focused retry omits it. The Japanese-audio English translate pass gives “Lafargue.” Existing GAME_21 captions use “Lafarga” for `ラファーガ`, which is useful local context but is not official spelling verification.

The opening question is broadly consistent across versions: Japanese `何だお前たちは` / draft “Who are you?” versus US “Well, what do we have here?” The US line sounds more curious/idiomatic; the leading “Wow!” is low confidence. The Japanese closing `何か用か` / “What do you want?” becomes the more courteous US offer “Is there something I can do for you?” This changes tone while keeping the broad question/offer function.

No proposed rows are supplied. Production captions and editor state were not modified. No official script or human listening check was performed.
