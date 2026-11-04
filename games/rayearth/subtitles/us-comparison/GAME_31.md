# GAME_31 US localization comparison

The original US `CINEPAK/GAME_31.CPK` is a high-confidence sampled scene match for JP `GAME_31.CPK`: equal duration (78.316735 s) and identical sampled grayscale aHashes at 10%, 50%, and 90%. This is three-frame evidence, not exhaustive identity. The US source CPK SHA-256 is `1aa998cca6fadbdb68ed641e7178b3d6a8028aa9a8892ef323741ec74680edc3`; the JP CPK is a different source.

Native decoded mono s16le audio is 22,050 Hz and 3,453,768 bytes for each clip. Hashes differ (JP `5f24a4513e6393b128e90d0a7052360c6e88ec2efd365d6321a2d84c6bacd211`; US `9cf154b3b20069dd69beae84ac427621a9f6050f162f0aee884f68592985e1e2`), so the US track provides independent audio evidence. Cached local English medium ASR produced only an implausible isolated `["The Star-Spangled Banner"]` at 4.60–5.58 s (avg_logprob -1.2014, no_speech_prob 0.5573). Existing Japanese recognition remains unstable and generic; no dependable dialogue translation can be inferred from this comparison.

No Japanese rows are proposed. This does not mean the clip is silent: ASR gaps and rejected outputs do not establish silence. No direct listening or official-source comparison was performed. Details and raw metrics: `build/rayearth-us-comparison/GAME_31/comparison.json` and `asr-en.json`; empty proposal: `build/rayearth-us-comparison/GAME_31/proposed-jp-rows.json`.
