# GAME_10 US/JP audio comparison

## Match confirmation

The Japanese `CINEPAK/GAME_10.CPK` from disc `GS-9018 V1.007` and US `CINEPAK/GAME_10.CPK` from `T-12706H V1.000` are a visual scene match. Both run 6.398639 seconds. Grayscale frame perceptual hashes at 0.640, 3.199, and 5.759 seconds have Hamming distances 0, 0, and 0. I also inspected the 3.199-second source frames side by side; they are visually identical and show the same water-effect scene. Source frames are retained in this directory.

The decoded mono PCM is not identical: both are 22,050 Hz, 141,090 samples / 282,180 bytes, but SHA-256 differs (`5e1527…` Japan; `02202c…` US), only 43 sample values match exactly, and Pearson correlation is -0.00843. This is independent US audio, not a duplicate that can be skipped.

## US speech evidence

Local faster-whisper medium, CPU/int8, two threads, English transcription, word timestamps, no VAD:

- Full clip: `WATER DRAGON!`, 1.84–4.24 s; average log probability -0.586, no-speech probability 0.041; word probabilities 0.572 / 0.900.
- One focused retry on 1.0–5.0 s: `Red Dragon!`, 1.00–3.98 s; average log probability -1.041, no-speech probability 0.217; word probabilities 0.067 / 0.745. The retry weakly disagrees on the first word; “Dragon” is common to both outputs.

Raw records and the US original-rate and ASR WAVs are retained under this folder. US transcription gives moderate support to “Water Dragon!” but does not settle the first word beyond doubt.

## Japanese comparison and conclusion

The existing Japanese evidence was not repeated. Its full medium pass produced low-confidence mixed-script `みずな~~~ видел~~!!!!` (average log probability -2.953). The independent English translate pass returned only `water!` at 0.0–0.5 s with very low word probability (0.027). The existing focused Japanese crop returned no segments. None is a confirmed Japanese transcript.

The US audio provides evidence for an English call ending in “Dragon.” The Japanese ASR's initial `みず` and translate fragment `water!` are compatible with a water-related phrase, but both are too unreliable to establish `水竜` / “Water Dragon” as the Japanese line. The US localization may have rendered or expanded the phrase; the available evidence cannot determine that. The matching scene adds context but cannot establish the words. No subtitle row is proposed, and the production CSV/captions remain untouched. A direct targeted Japanese listening/review or reliable Japanese script source is needed before translating this line.

No audio was uploaded, no official script was checked, and no editor, pack, or hardware validation was performed. See `comparison.json` for source identities, hashes, ASR metrics, and the structured finding.
