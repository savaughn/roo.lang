# GAME_16 — US audio comparison

The USA `GAME_16.CPK` is a high-confidence same-scene candidate for the Japanese `GAME_16.CPK`: both are 25.333333 s, and deterministic grayscale average hashes match at the 10%, 50%, and 90% samples (Hamming 0/0/0). Decoded mono PCM at 22,254 Hz differs (JP SHA-256 `78c04600e45fa3119d08613b15e5f47d25f5e98f5d35ae3ff68c38a451a3223f`; US `d9e756e574c6213cb891f4551c80a43fa2416ba6c1e333df7edfb114bd4b4b30`). This makes the US audio a possible independent localization source but does not by itself prove English dialogue.

The local medium English transcription and its one focused retry found no reliable lexical dialogue. They returned an ellipsis, a scream-like “AHHH!!!”, and a generic video signoff with high no-speech probability; the signoff was rejected. The earlier Japanese fragment `かわい!` remains very low-confidence, and the prior focused Japanese retry produced no segments. The comparison resolves neither Japanese span, so no proposed Japanese rows were added. This is not a finding of silence.

Evidence and raw outputs: `build/rayearth-us-comparison/GAME_16/comparison.json`, `review.md`, `proposed-jp-rows.json`, `asr-en.json`, `focused-en.json`, `original.wav`, and `speech.wav`. No direct listening, official-source check, production translation change, or editor/runtime change was made.
