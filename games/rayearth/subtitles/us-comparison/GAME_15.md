# GAME_15 US/JP comparison

## Scene and audio match

The inventory pairs Japanese `CINEPAK/GAME_15.CPK` (`GS-9018 V1.007`) with US `CINEPAK/GAME_15.CPK` (`T-12706H V1.000`). Both are 15.065034 seconds. Sampled frame aHashes at 10%, 50%, and 90% have Hamming distances 0/0/0. I inspected the source frames at 7.533 seconds side by side; they are visually identical and show the same two-character conversation.

The decoded mono 16-bit PCM differs: both are 22,050 Hz with 332,184 samples / 664,368 bytes, but hashes differ (`1992b0…` Japan; `5e0bd7…` US). Only 80 samples match exactly; Pearson correlation is 0.073. US original-rate and separate 16 kHz ASR WAVs are retained in this comparison folder.

## US speech evidence

Local faster-whisper medium, CPU/int8, two threads, English transcription, word timestamps, no VAD:

- Full pass, 6.02–10.22 s: “I'm so sorry. We really did try our best to save you.”
- One focused retry, 6.08–10.20 s: same wording.

The apology, group effort, and “save” clause are stable across both passes. The object pronoun “you” is weaker than the rest of the words (probability 0.276 in the full pass; 0.298 in the retry), so even the US object is not certain. Raw word metrics are in `asr-us-en.json` and `focused-us-en.json`.

## Japanese evidence and object question

I reused the existing Japanese work and did not rerun Japanese ASR. The production row and both Japanese passes say `ごめんね、ジムにお助けられなくて`; the independent Japanese-audio English translate pass says “I'm sorry. I couldn't save Jim.” The apology and inability to help/save are supportable. The object is not: ASR repeats “Jim,” while the following particle/vowel tokens are less stable, and the US dub says “you.”

A possible phonetic candidate for human review is `ごめんね、君を助けられなくて` (`kimi o tasukerarenakute`). The noisy `ジムにお` chunk has only a partial fit: `ジム` itself is high-confidence in both Japanese passes, while `に` and `お` are lower-confidence. This candidate is not confirmed and is not based on the US line alone. The US dub expands the apology (`so`, `we really did try our best`) and explicitly says “you”; whether that object is a localization addition or the intended Japanese `君を` remains unresolved.

No new proposed caption row is supplied, and the production CSV/caption/editor were not modified. A direct targeted Japanese listening review is needed before changing the object. No official script check or human listening occurred in this comparison.
