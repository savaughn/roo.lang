# US/JP comparison report

**Status:** All individual reports are present. This comparison is for review only; no source caption, editor, runtime, or pack changes were applied.

## Scope and source

The queue contains 35 flagged GAME clips: 30 have distinct decoded audio and individual comparison reports; 5 have byte-identical Japanese/US audio. All 30 reports are present. The inventory maps Japanese GS-9018 V1.007 to US T-12706H V1.000. US disc/archive inventory is `build/rayearth-us-comparison/inventory.json`; extracted CPKs are under `build/rayearth-us-comparison/media/`. Japanese import/source manifests are `build/media-cache/imports/7cd73fcb18b3989695b1b6eb.json` and `build/rayearth-game21-41/source-audit.json`.

Validation records 42 US CPK hash checks, all 42 production source CSV hashes unchanged against the saved baseline, and the saved editor project unchanged from its initial backup (`build/rayearth-us-comparison/validation.json`). Among the 30 distinct-audio cases, 29 have ASR-assisted English comparisons; GAME_00 is intentionally untranscribed because its flagged song spans are not meaningfully aligned. Detailed raw ASR, metrics, frames, and separate proposals remain in the linked report folders.

## High-priority review

- **GAME_33:** withhold `game33_001` (“I am Emeraude.”) pending Japanese-language review. Scene/context and US addressee wording conflict with the self-identification reading; no replacement is proposed.
- **GAME_37:** review or withhold `game37_008`; Japanese word timings collapse the clause, and the nearby US passage does not establish the same proposition. Do not substitute US text.
- **GAME_05 / GAME_24 / GAME_41:** possible departure examples are conditional on the Japanese phrase and matched passage being reviewed. The child-threat interpretation, explicit destiny concept, and executioner challenge remain ASR-assisted passage evidence, not verified scripts or source corrections.

## Separate wording proposals

`build/rayearth-us-comparison/GAME_19/proposed-jp-rows.json` contains an optional direct English improvement (“Let’s get along.”) based on 仲良くしよう and broad US semantic support. `GAME_20/proposed-jp-rows.json` contains a tentative “I don’t like this approach.” rendering. Both remain separate comparison candidates and have not been applied.

## Evidence limits

US wording is ASR-assisted, not human-listened or official-script verified. A same-model retry is not independent confirmation. ASR spellings are phonetic hypotheses, not canonical name proof. US timing is not transferred to Japanese captions; gaps are not confirmed silence. GAME_00 is explicitly ambiguous and its flagged song spans are not line-aligned; the five byte-identical clips add no independent localization evidence.

## Clip index

| Clip | Flagged source rows | Report status | Short finding |
|---|---|---|---|
| [GAME_00](GAME_00.md) | song_03, song_04 | complete individual comparison | There is no reliable visual alignment for a line-by-line lyric comparison. The US opening may be ad… |
| [GAME_01](GAME_01.md) | game01_002 | complete individual comparison | The US localization preserves a world-threat/protection theme but substantially rephrases it; it do… |
| [GAME_05](GAME_05.md) | game05_001, game05_003, game05_004 | complete individual comparison | The opening response aligns broadly: the name call is followed by assent, and the US pass expands t… |
| [GAME_06](GAME_06.md) | — | complete individual comparison | Inconclusive. The US audio is distinct and the scene matches, but the Japanese wording is unavailab… |
| [GAME_07](GAME_07.md) | game07_003 | complete individual comparison | Meaning agreement on a greeting, with the US version expanding it to mention duty. This is not a wo… |
| [GAME_09](GAME_09.md) | game09_002 | complete individual comparison | Inconclusive name correspondence. The US version gives a warning where Japanese recognition hears a… |
| [GAME_10](GAME_10.md) | — | complete individual comparison | US audio differs substantially from Japanese audio and provides independent evidence of an English… |
| [GAME_11](GAME_11.md) | game11_001 | complete individual comparison | The Japanese cheer candidate remains weak. US dialogue beginning with `Summon` neither confirms nor… |
| [GAME_13](GAME_13.md) | game13_001 | complete individual comparison | The direct Japanese ASR says 鉱物, which unambiguously means “mineral”; the independent English trans… |
| [GAME_15](GAME_15.md) | game15_001 | complete individual comparison | The US dub explicitly directs the save/help clause to `you` and expands the apology with `so`, `we… |
| [GAME_16](GAME_16.md) | — | complete individual comparison | The US audio does not corroborate or clarify the uncertain Japanese fragment. The US dub candidate… |
| [GAME_17](GAME_17.md) | game17_002, game17_006 | complete individual comparison | Broad intent to take on/defeat the three is semantically consistent. US wording adds “earned a shot… |
| [GAME_18](GAME_18.md) | game18_002 | complete individual comparison | The scene's question is broadly aligned: both ask about the people present. The US line turns the d… |
| [GAME_19](GAME_19.md) | game19_001, game19_006, game19_007, game19_011, game19_013, game19_015, game19_017, game19_018, game19_019 | complete individual comparison | The US wording expands/reframes the invitation. “We could become really great friends” corroborates… |
| [GAME_20](GAME_20.md) | game20_001, game20_002, game20_007, game20_009, game20_015 | complete individual comparison | The US version supports an identity challenge, a call sounding like Lafarga, and an adversarial rea… |
| [GAME_21](GAME_21.md) | game21_001, game21_002, game21_003, game21_004 | complete individual comparison | The English hypotheses conflict with each other and the Japanese retry is nonlexical/uncertain. No… |
| [GAME_22](GAME_22.md) | — | complete individual comparison | The clips are a high-confidence visual scene match with different decoded audio, but US ASR provide… |
| [GAME_23](GAME_23.md) | game23_002 | complete individual comparison | Both versions carry a threatening dismissal/departure sense, but the US wording rephrases the direc… |
| [GAME_24](GAME_24.md) | game24_001, game24_010, game24_016, game24_017 | complete individual comparison | The US line is a substantial semantic departure from the JP-side candidate: it replaces the insult… |
| GAME_25 | — | inventory-only: exact decoded PCM match | Decoded PCM identical; no independent localization evidence. |
| GAME_26 | — | inventory-only: exact decoded PCM match | Decoded PCM identical; no independent localization evidence. |
| [GAME_27](GAME_27.md) | game27_001 | complete individual comparison | US audio independently supports the name pronunciation corresponding to Japanese アルシオネ. This phonet… |
| [GAME_28](GAME_28.md) | — | complete individual comparison | The US and Japanese decoded audio differ in an exact sampled scene match, but the US transcription… |
| [GAME_29](GAME_29.md) | game29_001, game29_005, game29_007, game29_008, game29_009, game29_011 | complete individual comparison | US localization independently supports the contextual negative consequence, but cannot prove the Ja… |
| [GAME_30](GAME_30.md) | game30_001, game30_002, game30_003 | complete individual comparison | Both tracks provide similar Wind- sound/name-call evidence, but the differing vowel and consonant s… |
| [GAME_31](GAME_31.md) | — | complete individual comparison | Unreliable English recognition, semantically unrelated to the Japanese evidence; cannot establish a… |
| [GAME_32](GAME_32.md) | game32_001, game32_003, game32_004 | complete individual comparison | The localization is semantically compatible with the likely idiomatic sense 往生際が悪い (“you won't give… |
| [GAME_33](GAME_33.md) | game33_001 | complete individual comparison | The US line addresses Emerald/Emeraude as an addressee and is inconsistent with the current JP capt… |
| [GAME_34](GAME_34.md) | game34_006 | complete individual comparison | US supports deep love for Zagato and the world-at-risk consequence, but omits the explicit comparat… |
| [GAME_36](GAME_36.md) | game36_001, game36_002, game36_003, game36_012 | complete individual comparison | US supports broad themes but combines/rephrases nearby JP lines; exact segmentation unresolved. |
| [GAME_37](GAME_37.md) | game37_002, game37_005, game37_007, game37_008, game37_010, game37_011, game37_012, game37_014 | complete individual comparison | US independently names Clef in direct address and supports the plural address to the Magic Knights.… |
| GAME_38 | — | inventory-only: exact decoded PCM match | Decoded PCM identical; no independent localization evidence. |
| GAME_39 | — | inventory-only: exact decoded PCM match | Decoded PCM identical; no independent localization evidence. |
| GAME_40 | — | inventory-only: exact decoded PCM match | Decoded PCM identical; no independent localization evidence. |
| [GAME_41](GAME_41.md) | game41_001, game41_002 | complete individual comparison | The US pass does not corroborate the name. JP phonetics remain the primary evidence; English spelli… |

## No-change record

No source captions were changed in this comparison assembly. The saved editor, runtime, and pack were not modified. This work did not claim human listening, official script verification, or hardware testing. Machine-readable details: [`comparison-index.json`](../../../../build/rayearth-us-comparison/comparison-index.json), [`recommendations.json`](../../../../build/rayearth-us-comparison/recommendations.json), and [`assemble-report.py`](../../../../build/rayearth-us-comparison/assemble-report.py).
