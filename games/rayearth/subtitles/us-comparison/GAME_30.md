# GAME_30 US comparison — names are phonetic hypotheses

## Scene and audio match

The Japanese clip is GAME_30 from GS-9018 V1.007; the US clip is GAME_30 from T-12706H V1.000. Both are 20.995737 seconds. Inventory reports a high-confidence sampled match: grayscale 32x32 to 8x8 block-average aHash Hamming distances [0, 0, 0] at 2.0996, 10.4979, and 18.8962 seconds. I inspected the paired source frames at 10.5 seconds; they show the same character in the same scene. This is sampled visual evidence, not exhaustive identity.

The audio differs. Both originals decode to mono signed 16-bit PCM at native 22,050 Hz, 925,912 bytes each. JP SHA256: `533714f054aef0a73937fd5d4850348a4ee26a93613b7018ac852fae8a6584c2`; US SHA256: `4a16f90b145e19a57022fd40e27d06d18aa4890e8389ba36cabafe23226913de`. Source-rate US WAV, 16 kHz ASR copy, decoded PCM, and frames are retained in `build/rayearth-us-comparison/GAME_30/`.

## Comparison

US recognition used cached faster-whisper medium, CPU int8, two threads, no VAD, and word timestamps. One focused retry covered 6.8–9.6 seconds. Raw outputs and metrics are `us-asr-en.json` and `us-asr-en-focused.json`. Existing Japanese source recognition is under `build/rayearth-game30/`; it was not rerun.

- **Opening call:** Japanese full pass has `ウィンダー!`; Japanese-to-English gives “Winder!” US ASR hypothesizes “Windom!” with low word probability (0.40). The tracks support a similar-sounding call, not canonical spelling. Current Windam normalization remains a tentative draft.
- **Middle call:** Japanese full ASR reads `セレッ!`, while its focused retry reads `テレー!`. Both US passes hypothesize “Ceres!”, but the focused retry has low word probability (0.46) and a broad/shifted timestamp. This does not resolve the Japanese raw disagreement or establish exact spelling. Keep current Celes normalization tentative; do not transfer US timing.
- **Later call:** Japanese full ASR reads `レイアース!`; Japanese translation pass says “Racer!” US ASR instead hypothesizes “Freya!” with low word probability (0.40). These disagree; US ASR cannot correct the Japanese line or establish the official spelling. Retain Rayearth only as the current tentative draft normalization.

All US spellings above are raw ASR phonetic hypotheses, not official orthography. No outside character reference was used to settle dialogue.

## Recommendation and limits

No Japanese-source correction is supported; `proposed-jp-rows.json` is empty. Keep the raw readings and tentative draft spellings distinct. Production captions, editor, runtime, and pack were not changed. No direct human listening, official script comparison, or hardware test was performed.
