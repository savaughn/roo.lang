# GAME_41 US localization comparison

US `CINEPAK/GAME_41.CPK` is a sampled high-confidence scene match for JP `GAME_41.CPK`: equal 21.01551 s duration and sampled aHash Hamming 0 at 10/50/90%. This is not exhaustive frame identity. US CPK SHA-256: `1911c7ba5cc1e8f00c5d4ab1387b595040da25b293c58e50de2d5673cc16966e`. Decoded native mono s16le audio at 22,050 Hz differs (JP `41b34c10b06574c7bbd6ccb654fed64568ccbee40bd6671757e38c9d59f2dba0`; US `6b22e94aae1336d5297c1813357ac03f640dae172dfeb7074c1ebc494267614f`).

Japanese primary/focused passes support phonetic `イノーヴァ!その姿は!`; US medium ASR instead says “Oh, my God! What is that thing?” over the overlapping passage. This may be a localized reaction but does not establish the name or a literal rendering of the unfinished “That form...” fragment. Keep Inouva tentative, do not complete the sentence, and do not infer official orthography.

For `行くぞ!マジックナイトども!`, US says “Behold your executioner!” in the corresponding challenge passage. This supports an adversarial challenge function, but not the exact Japanese wording or addressee. Existing “Here I come, Magic Knights!” remains a contextual draft; no back-translation is proposed. The omitted opening English-only “Magic Knight” was not reproduced in either US pass and remains unresolved, not silence.

No replacement rows are proposed. No full JP rerun, listening, official check, or production/editor changes were made. Raw ASR metrics and comparison detail are in `build/rayearth-us-comparison/GAME_41/`.
