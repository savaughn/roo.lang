# GAME_22 US/JP audio comparison

## Match confirmation

The inventory pairs Japanese `CINEPAK/GAME_22.CPK` (`GS-9018 V1.007`) with US `CINEPAK/GAME_22.CPK` (`T-12706H V1.000`). Both are 28.596644 seconds, and grayscale sampled frame aHashes at 10%, 50%, and 90% have Hamming distances 0, 0, and 0. I also inspected the source frames at 14.298 seconds side by side; they are visually identical. This confirms the matching scene using sampled evidence.

Decoded mono 16-bit PCM differs: both streams are 22,050 Hz with 630,556 samples / 1,261,112 bytes, but their PCM SHA-256 hashes differ (`555a4f…` Japan; `410bb3…` US). Only 42 samples match exactly; Pearson correlation is -0.123. The extracted US original-rate WAV and separate 16 kHz ASR WAV are retained here.

## US speech evidence

Local faster-whisper medium, CPU/int8, two threads, English transcription, word timestamps, no VAD returned only:

- `Gyaaa!`, 11.50–12.90 s; average log probability -1.512, no-speech probability 0.292, word probability 0.090.
- `Ehh?!`, 24.26–25.66 s; average log probability -1.512, no-speech probability 0.292, word probability 0.213.

These are low-confidence vocalizations, not a lexical US line. I did not run another pass because there was no phrase to target.

## Japanese comparison and conclusion

The prior Japanese work was reused without rerunning Japanese ASR. Initial Japanese and English-translate passes produced no segments. One earlier Japanese retry generated a dubious `ウッ!` with an implausibly broad 3.44–25.26-second span and another `うっ!` at 25.80–27.06. Its corresponding English-translate retry suggested `Uwaaah!` at 0.00–1.72 and `Ah!` at 20.54–21.94, with low confidence and different timing.

The matching visual scene and distinct US audio do not yield an identifiable localization departure: US ASR also detects only uncertain cries. No comparison caption row is proposed. ASR gaps are not evidence of silence; direct audio review or a reliable matching script would be needed to resolve possible speech and timing. No official script or human listening check was performed. Production captions and editor state were not modified.
