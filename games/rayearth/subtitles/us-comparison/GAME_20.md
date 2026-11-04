# GAME_20 — US audio comparison

The US `GAME_20.CPK` is a high-confidence same-scene candidate for the Japanese clip: both run 90.199964 seconds and the grayscale frame hashes match at 10%, 50%, and 90%. Their decoded mono PCM at 22,254 Hz differs (JP SHA-256 `18b46b658041f5f39af894e9044d23f8baaf2c4e8b46456552019c3031c3f34d`; US `431efbaa40dfa74c21fd94b120f02e2b28f5e2834a5fe91bca4822052b9e5f29`). The US audio may provide independent localization evidence, but cannot alone establish Japanese wording.

The US pass broadly supports the child-return / Escudo weapon demand, the insults and challenge, and the fair-fight meaning. US ASR segment confidence is uneven and names/line boundaries are noisy. A focused pass confirms “That's more like it” and “I don't like your manner, witch.” It returns no words for most of the unresolved 45.80–50.12 second Japanese span, so the full-vs-focused Japanese `アタッ!` / `あったー!` conflict remains open. The manner line supports a tentative “I don't like this approach” proposal for the timed Japanese phrase, but does not prove the first word `掴んな` or add the US-only `witch` to Japanese.

The US transcription does not settle `戦乱` vs `戦闘` in the Zagato accusation; it conflicts with the prior English translation hypothesis. Lafarga-like gratitude is heard, but spelling/extra wording remains tentative. The separate proposal and raw evidence are in `build/rayearth-us-comparison/GAME_20/`.

No production CSV, user timing, editor state, or runtime was changed. The existing 18 GAME_20 timing rows remain authoritative. No direct listening or official script verification was performed.
