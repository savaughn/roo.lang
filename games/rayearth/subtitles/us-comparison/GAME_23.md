# GAME_23 US/JP comparison

## Scene and audio match

Inventory pairs Japanese `CINEPAK/GAME_23.CPK` (`GS-9018 V1.007`) with US `CINEPAK/GAME_23.CPK` (`T-12706H V1.000`). Both run 14.233306 seconds. Sampled frame aHashes at 10%, 50%, and 90% have Hamming distances 0/0/0; the source frames at 7.117 seconds were also inspected side by side and are visually identical.

Decoded mono 16-bit PCM differs: both are 22,254 Hz with 316,748 samples / 633,496 bytes; Pearson correlation is 0.002. US original-rate and 16 kHz ASR WAVs are under `build/rayearth-us-comparison/GAME_23/`.

## Threat phrase

The retained Japanese ASR reads `消えてもらうわ!`; the independent Japanese-audio translate pass renders “I'll make you disappear!” despite unreliable word timestamps. US English ASR says “Time to say goodbye, the Father!” The `Time to say goodbye` portion is strongly recognized; `the Father` has very low token confidence (0.043/0.089) and is rejected. The threat function is similar, but the US dub rephrases the Japanese direct threat. No official script or human listening check was performed.

## Clipped ending

Japanese ASR gives `こんな……` at 12.90–14.20 seconds, with low confidence and the utterance clipped at the source boundary. The independent Japanese-to-English pass suggests “T-this...” with unreliable timing. US ASR initially returned “B-Bullseye!” at 8.00–10.64 seconds; one focused retry on 7.0–11.5 seconds returned no segments. The US candidate is not a translation of the Japanese ending and must not be back-translated into it. Keep the Japanese fragment uncertain; the retry also does not prove silence.

No proposed rows are supplied. Production captions and editor state were not modified. No Japanese ASR was rerun, no official source was checked, and no human listening occurred.
