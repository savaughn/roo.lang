# GAME_11 US/JP comparison

## Scene and audio match

Inventory matches Japanese `CINEPAK/GAME_11.CPK` (`GS-9018 V1.007`) with US `CINEPAK/GAME_11.CPK` (`T-12706H V1.000`). Both run 10.233306 seconds. Sampled frame aHashes at 10%, 50%, and 90% have Hamming distances 0/0/0; source frames at 5.117 seconds were also visually inspected and are identical.

Decoded mono 16-bit PCM is different: 22,254 Hz, 227,732 samples / 455,464 bytes, only 55 exact sample matches, and Pearson correlation -0.014. US original-rate and 16 kHz ASR WAVs are under `build/rayearth-us-comparison/GAME_11/`.

## US speech evidence

Local faster-whisper medium, CPU/int8, two threads, English transcription, word timestamps, no VAD. Both full pass and one focused 0.0–4.5 second retry return `Summon Healing Wind!` from about 0.0–3.3 seconds. `Summon` is high-confidence across passes (0.927–0.936); `Healing` is moderate (0.574–0.701); `Wind` is high (0.997). The English attack spelling comes from ASR, not an official script.

## Japanese comparison

Existing Japanese ASR was reused, not repeated. The focused Japanese pass tentatively separates `癒しの…` at 4.30–7.86 seconds and `風!` at 7.86–8.16, supporting the current tentative `癒しの風!` / “Healing wind!” caption. The US dub independently supports the semantic phrase “Healing Wind,” but its stable imperative “Summon” has no clear lexical match in the retained Japanese phrase; it may be a localization addition or correspond to material the Japanese pass did not recover.

The focused Japanese pass also suggested `イエーイ!` at 0.00–4.16 seconds, but the leading tokens are very low confidence and the full Japanese pass starts with a similarly weak `イ`. The US ASR does not separately identify a cheer. This opening remains omitted; neither the US command nor the JP recognition gap settles it. The independent Japanese-to-English pass's “thank you for watching” output is a generic hallucination and was rejected.

No new proposed row is supplied. Production subtitles and editor state were not modified. No official spelling/source verification or human audio listening occurred.
