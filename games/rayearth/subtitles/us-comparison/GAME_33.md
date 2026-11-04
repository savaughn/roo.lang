# GAME_33 US localization comparison — caption hold

**High priority: withhold existing caption `game33_001`, “I am Emeraude.”** Japanese primary/retry raw ASR says `私はエヴェロード`, but semantic interpretation as a self-identification is high-risk. Parent inspection of `build/rayearth-game33/source-frame-5s.png` reports a black-haired male armored character in a Zagato scene, and US English ASR hears “You must forgive me, dear Emerald,” addressing Emerald rather than self-identifying. These cues conflict with the current caption. Preserve raw JP ASR evidence; do not promote it to confirmed meaning.

No replacement is proposed. `私のエメロード` (“my Emeraude”) or an omitted verb are hypotheses only. Targeted Japanese listening/review is needed to resolve syntax; ASR spelling alone cannot establish official name spelling.

The tail phrase “I’m not a robot” appears only in the full English ASR at 12.38–13.50 s; targeted retry on 10.00–13.598 s returned no segments. Keep it omitted and unresolved, not silent. The US/JP scene match remains sampled (equal 13.598367 s and Hamming 0 at three sample frames); decoded audio differs. Full details/raw metrics remain in `build/rayearth-us-comparison/GAME_33/`. This is comparison-only; production/editor files were not changed, and no direct listening or official-source check was performed here.
