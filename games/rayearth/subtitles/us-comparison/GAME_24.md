# GAME_24 US/JP comparison

## Match confirmation and audio

The inventory pairs Japanese `CINEPAK/GAME_24.CPK` (`GS-9018 V1.007`) with US `CINEPAK/GAME_24.CPK` (`T-12706H V1.000`). Both are 127.517732 seconds. Grayscale sampled frame aHashes at 10%, 50%, and 90% have Hamming distances 0/0/0. Source frames at 63.759 seconds were also inspected side by side and are visually identical.

Decoded mono 16-bit PCM is different: both are 22,050 Hz with 2,811,766 samples / 5,623,532 bytes, but PCM hashes differ (`1c86c2…` Japan; `43fcd0…` US). Only 566 samples match; Pearson correlation is 0.0022. US original-rate and separate 16 kHz ASR WAVs are retained under `build/rayearth-us-comparison/GAME_24/`.

## US ASR

Local faster-whisper medium, CPU/int8, two threads, English transcription, word timestamps, no VAD. Full raw output is `asr-us-en.json`; a single focused retry on 73.5–110.3 seconds is `focused-us-en.json`.

The opening US line is `Hmph. I have grown tired of this charade. Say goodbye.` (0.00–4.54 s). It departs from the Japanese-side candidate “All of you are useless!” and likely reflects localization rather than literal translation. Japanese ASR's `役に立とう` ending is odd; however, the independent Japanese-audio translate pass gives “are useless,” so `役に立たぬ` / `役に立たない` is a plausible Japanese transcript correction. Exact Japanese inflection remains unconfirmed.

US ASR renders the incomplete Japanese request/conditional around 68–74 seconds as `You must save, dear Princess Emerald. It's your destiny.` The JP audio transcript only gives `頼む、エメロード姫を。お前たちなら。` and the JP translate pass keeps both fragments incomplete. Supplying “save” may be a legitimate contextual completion of the elliptical `頼む、エメロード姫を` request. The stronger apparent addition is “It's your destiny” versus `お前たちなら` / “If it's you...” in the Japanese evidence. “Princess Emerald” is an ASR spelling, not verified official orthography. Do not use the US line to fill the Japanese omissions.

In the omitted Japanese span 73.82–110.18 seconds, the US full pass detects “No!” twice and “Master Zekat!”; the focused retry partly confirms “No!” and returns “Master Zaykot!” with variant spelling; these ASR spellings are not official orthographic confirmation. The Japanese full transcript instead has a long scream followed by a broad, badly aligned `ザ・ガート様!`, while its translate pass emits two “I'm sorry” lines that are unsupported by the JP transcript and may be hallucinations. This span remains unresolved; no US words are used to fill it.

At 110.18–120.84 seconds, JP ASR/CSV has “What are you talking about?”, “Ah!”, and “N-no way!” US ASR instead reports a monologue about life running away and another love, followed by “Farewell, my love.” At the passage level, the US ending reads as a romantic farewell, while the Japanese transcript/CSV later contains a startled exclamation. Although US ASR timing overlaps that JP ASR span, Japanese segment timing and speaker alignment are too unreliable to claim a direct one-to-one replacement; treat this as an apparent passage-level localization departure. The US ASR also broadly agrees with the Japanese CSV's apology, Lafarga, and don't-die sequence around 55–68 seconds.

No new proposed rows are supplied. Production captions, editor state, and Japanese ASR outputs were not modified or rerun. ASR gaps and uncertain cries are not evidence of silence. No official script or human listening check was performed.
