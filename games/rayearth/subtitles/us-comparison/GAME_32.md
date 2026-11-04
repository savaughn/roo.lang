# GAME_32 US/JP comparison

## Scene and audio match

Inventory pairs Japanese `GAME_32.CPK` (`GS-9018 V1.007`) and US `GAME_32.CPK` (`T-12706H V1.000`). Both are 25.788753 seconds; sampled grayscale frame aHashes at 10%, 50%, and 90% match (0/0/0). Frames at 12.8 seconds were checked side by side and are pixel-identical. Decoded mono 16-bit PCM differs: Japanese SHA-256 `ecace5e9b3c08ca1b3695d2dbffccd64b368583d140f1d5723c6994fabf9f551`; US SHA-256 `b12e6603390de3d1b75b0f659082f49e7c9cc7e2a7f4fb60442e1f2c05363cb7`. US original-rate and 16 kHz ASR WAVs are retained in `build/rayearth-us-comparison/GAME_32/`.

## Opening disagreement

The Japanese full-pass output is `おうじょうきわが悪いですわ!`, but its word alignment is severely unreliable: the initial tokens run to 8.92 seconds, followed by the remainder through 10.42 seconds. The Japanese notes omit this line pending language/timing review. The US English ASR returns “If you won't accept defeat, we shall crush you completely!” at 8.20–12.92 seconds with much stronger word probabilities, but a high segment no-speech probability (0.688) and the scene timing do not resolve the Japanese drift. Semantically, this English line is compatible with the likely idiomatic sense of `往生際が悪い` (“you won't give up / don't know when to give up”), while expanding it into an explicit threat. It is localization context only: it cannot confirm the exact Japanese transcript or supply its timing. No Japanese ASR was rerun.

## Summon, reply, and calls

The Japanese ASR reads `ましんを出すよ、みんな!` at 10.84–12.56 seconds. The reviewed translation “Everyone, summon your Rune Gods!” renders `ましん` contextually as “Rune Gods”; the US ASR around this passage says “Everyone, do it!” (11.96–13.24 seconds), a broad group-directed imperative that does not state the summoned beings. This is consistent with localization compression, but the timings do not establish exact one-to-one alignment. The US pass did not produce a stable candidate for Japanese `いいわよ!` (“All right!”); an ASR gap is not evidence that the reply is absent in the US audio.

For the following three Japanese calls, the full/focused Japanese passes give `ウィンターン!` / `ウィンター!`, `フェレース!`, and `レイオース!` / `レイアース!`. The US English pass gives “WINDOW!”, “CEREM!”, and “RUNNER!”; one focused retry gives “Celeron!” and “Ryder!” for later calls, with no stable first-call spelling. These noisy phonetic recognitions weakly suggest similar call names but do not settle their Japanese wording or official Roman spellings. No US timing is transferred to Japanese captions; no names are proposed from US ASR alone.

No additional proposed rows are supplied. No official dialogue source or human listening was used. Production captions and editor state were not modified. No pack or hardware check was performed.
