# GAME_13 US/JP comparison

## Scene and audio match

Inventory pairs Japanese `CINEPAK/GAME_13.CPK` (`GS-9018 V1.007`) with US `CINEPAK/GAME_13.CPK` (`T-12706H V1.000`). Both are 8.666667 seconds. Sampled frame aHashes at 10%, 50%, and 90% have Hamming distances 0/0/0. The source frames at 4.333 seconds were also inspected side by side and are visually identical.

Decoded mono 16-bit PCM differs: both are 22,254 Hz with 192,868 samples / 385,736 bytes; only 55 samples match exactly and Pearson correlation is -0.040. US original-rate and ASR WAVs are under `build/rayearth-us-comparison/GAME_13/`.

## Speech evidence

Local faster-whisper medium, CPU/int8, two threads, English transcription, word timestamps, no VAD. Both the full pass and one focused retry return `Look at that! I had no idea a Skoodo would be so beautiful!` (focused retry omits `a`). `Beautiful` is high-confidence in both passes (0.994); `Skoodo` is moderate-confidence (0.435/0.525). This is US audio ASR, not an official script transcript.

The retained Japanese transcription says `これが、伝説の鉱物、エスクード!`; the independent Japanese-audio English translate pass instead says “legendary relic of Eskood” and adds a question mark. The Japanese transcript directly says `鉱物`, which unambiguously means “mineral”; the translate pass's “relic” is a weaker translation-model result, not equal-strength lexical evidence. The US line does not explicitly call the object a mineral or relic; it shifts to an admiring reaction and describes it as beautiful, which supplies no contrary noun evidence. Keep “mineral” in the Japanese-based draft. Remaining uncertainty is whether Japanese ASR heard the source word correctly, not the meaning of `鉱物`.

US ASR renders the name as `Skoodo`, while Japanese ASR says `エスクード` and the JP translate pass says `Eskood`. These are phonetic spellings only; none confirms the official US orthography. The translate pass's `relic` does not outweigh the direct transcript `鉱物` (“mineral”); the source word itself remains ASR-assisted and not human-reviewed.

The US opening “Look at that!” has no stable Japanese transcript before 5.08 seconds. The JP translate pass's apparent opening phrase is misaligned, so it cannot establish a matching Japanese line. No Japanese opening is proposed; the ASR gap does not prove silence.

No new proposed rows are supplied. Production captions and editor state were not modified. No Japanese ASR was rerun, no official script was checked, and no human listening occurred.
