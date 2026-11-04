# GAME_17 US comparison — dialect and recognition gap unresolved

## Scene and audio match

The Japanese clip is GAME_17 from GS-9018 V1.007; the US clip is GAME_17 from T-12706H V1.000. Both are 18.129524 seconds. Inventory reports a high-confidence sampled match with grayscale 32x32 to 8x8 block-average aHash distances [0, 0, 0] at 1.813, 9.065, and 16.317 seconds. Paired frames at 9.065 seconds were inspected and show the same confrontation scene. This is sampled visual evidence, not exhaustive identity.

The audio differs. Both original CPKs decode to mono signed 16-bit PCM at native 22,050 Hz, 799,512 bytes. JP SHA256: `2ac3c58021b8930604b8d00ee27aab13ba965430d03044dfe3561f43139c3123`; US SHA256: `6f6a2ce64a0f4bbb59613da54f5a802fd250fe41c3fd2defb21aaa4259369e6e`. The source-rate US WAV, 16 kHz ASR copy, decoded PCM, and paired frames are retained in `build/rayearth-us-comparison/GAME_17/`.

## Comparison

US English recognition used cached faster-whisper medium, CPU int8, two threads, no VAD, and word timestamps. One focused retry covered 3.2–6.9 seconds. Raw outputs and per-word/segment metrics are `us-asr-en.json` and `us-asr-en-focused.json`. Japanese ASR was not rerun; existing raw evidence is in `build/rayearth-game17/`.

- For 0.38–3.38 seconds, Japanese ASR has `うちが絶対あの三人をやっつけて来たる`; the first word `うち` has low probability (0.213). US ASR says “I think I’ve earned a shot at doing away with those three brats.” Both point to taking on the three, but the US adds its framing and tone. Its first-person wording is only supporting context for the draft’s “I”; it does not settle dialect nuance.
- For 3.80–6.60 seconds, full and focused Japanese passes both recognize `嘘ないやろ`; the focused retry does not resolve it. The independent Japanese-to-English pass says “It won’t be too late,” motivating the existing tentative normalization `遅ないやろ`. US full and focused passes both give the broad sequence “after I return victorious, we can talk about [Asgard/Asuka].” This supports a later-discussion sequence, not the exact Kansai phrase. US ASR disagrees on the name-like word, so it remains unresolved.
- At 7.38–11.52 seconds, US ASR (“end this circus” / “You’re free to try”) differs from the existing Japanese draft (`仲むつまじいことだな` / `よかろう、行け`). This could reflect localization/reordering or recognition error; ASR alone cannot establish either. No Japanese change is proposed.
- At 12.52–13.34 seconds, `任しとき` (“Leave it to me”) is pragmatically close to US ASR “You won’t be disappointed,” but the US line is a rephrasing. US ASR says “Katina!” during the Japanese recognition gap (13.34–16.60). That cannot fill the Japanese gap or establish official spelling. The gap remains unresolved, not silence.

## Recommendation and limits

No supportable Japanese-source correction emerged; `proposed-jp-rows.json` is empty. Keep `遅ないやろ` tentative, preserve the gap, and do not replace Kansai phrasing with English-ASR elaborations. Production captions, editor, runtime, and pack were not changed. No direct human listening, official dialogue check, or hardware test was performed.
