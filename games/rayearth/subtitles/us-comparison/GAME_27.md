# GAME_27 US/JP comparison

## Scene and audio match

The inventory pairs Japanese `GAME_27.CPK` (`GS-9018 V1.007`) with US `GAME_27.CPK` (`T-12706H V1.000`). Both are 4.998367 seconds. Inventory grayscale frame aHashes at 10%, 50%, and 90% match (Hamming distances 0/0/0). Source frames at 2.5 seconds were checked side by side and are visually identical.

Decoded mono 16-bit PCM differs. Both sources are 22,050 Hz. The US PCM SHA-256 is `c3819047d020c96db431acc7681e1d1bcd28bbaa158cebaf7bfe7cfc9aecf31b`; the Japanese hash is `373c7f7c639b92d3426415c98c28bdc43f0770d36124e66245cff5b3c2dec75f`. US source-rate and 16 kHz ASR WAVs, plus sampled frames, are retained in `build/rayearth-us-comparison/GAME_27/`.

## Name call

The retained Japanese full pass reads `アルシオネ!` at 3.14–4.60 seconds; the focused Japanese pass also identifies the name at 3.86–4.56 seconds. The initial US English pass recognizes `Alcyone!` at 3.98–4.64 seconds (word probability 0.553); a focused US retry on 3.5–4.9 seconds also returns `Alcyone!` (probability 0.494). This supports a pronunciation/name correspondence. The Roman spelling is phonetic ASR evidence, not confirmation of official orthography. US timing is not used for the Japanese caption.

The US pass also emits repeated `Ah...` tokens before the name, with low or moderate confidence. These do not establish a Japanese interjection. The Japanese focused pass's initial `あ` was low-confidence and was omitted from the production caption; this comparison supplies no reason to add it. English-task timings from either language are not used to retime Japanese speech. No additional proposed rows are supplied.

No official dialogue source or human listening check was used. Production captions and editor state were not modified. No Japanese ASR was rerun; no pack or hardware check was performed.
