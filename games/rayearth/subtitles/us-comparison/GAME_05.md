# GAME_05 US comparison — threat homophone and tentative names

## Scene and audio match

The Japanese source is GS-9018 V1.007; the US source is T-12706H V1.000. Both GAME_05 clips are 13.198367 seconds. The completed inventory reports a high-confidence sampled visual match: grayscale 32x32 to 8x8 block-average aHash Hamming distances [0, 0, 0] at 1.3198, 6.599, and 11.8785 seconds. I inspected paired frames at 6.599 seconds; both show the same armored speaker. Source captures are retained under build/rayearth-us-comparison/GAME_05/frames/.

The decoded mono 22,050 Hz s16le audio tracks differ. Each PCM stream is 582,048 bytes; JP SHA256 is 43f8c8f56c7e2c12d0c1e4653dbaccb4558a48401ae3a870722f15d2fbc0a359 and US SHA256 is 4493bbc32f1a0e1bf107a4958b8b96ade31247b6a79584cb732642d60e7427e1. The source-rate US WAV, mono 16 kHz ASR WAV, and decoded PCM are retained here.

## Comparison

Local US-English transcription used cached faster-whisper medium, CPU int8, two threads, no VAD, and word timestamps. One focused retry covered 5.4–9.2 seconds. Raw results and confidence/timing metrics are in us-asr-en.json and us-asr-en-focused.json.

- Opening: Japanese ASR has アルシオン, while the independent translate pass says “Arsion.” US ASR hears “Alcyone. Yes, Master Zegat.” This broadly corroborates a name call followed by assent, with the US line adding a master/title. The US ASR spelling is not official name evidence.
- Threat: The Japanese full pass reads 邪魔な目は早めにつむがよかろう; the parent-reviewed source favors the homophone correction 邪魔な芽は早めに摘むがよかろう (“Best to nip it in the bud”), which remains contextual inference. The US full and focused passes both say “The time has come for a little child abuse.” This supports a threat in the matching scene and explicitly targets a child, but is a substantial localization rewrite/embellishment. It cannot prove the Japanese characters 目/芽 or verb つむ/摘む. Do not treat US wording as a Japanese correction.
- Response at the end: Japanese 仰せのままに supports “As you command.” US ASR says “My pleasure, Zegat,” broadly compliant but more pleased and with a name added. Keep the Japanese-source rendering; the US spelling “Zegat” is not authoritative.

## Recommendation and limits

No new proposed Japanese-source rows are defensible; proposed-jp-rows.json is empty. Preserve the existing tentative Alcyone and homophone notes. No production captions, editor, runtime, or pack were changed. No official source was checked; no direct human listening or hardware test occurred.
