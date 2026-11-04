# GAME_09 US comparison — called name and attack cry unresolved

## Scene and audio match

The Japanese source is GS-9018 V1.007; the US source is T-12706H V1.000. Both GAME_09 clips are 15.463311 seconds. The completed inventory reports a high-confidence sampled match: grayscale 32x32 to 8x8 block-average aHash Hamming distances [0, 0, 0] at 1.546, 7.732, and 13.917 seconds. I inspected paired source frames at 7.732 and 13.917 seconds; both show the same ice-dagger attack and closing character shot. Source captures are retained under build/rayearth-us-comparison/GAME_09/frames/.

The decoded audio tracks differ. Native mono 22,050 Hz s16le PCM is 681,932 bytes per clip; JP SHA256 is 20acce9660df28cc7332458a385612e4fc1aaed464ab0b0a24b18ec4913d3d43 and US SHA256 is 7455d1be8700b73d331b43d2800135cd6b1b2f3a3cac5056bc5c3910da61a96f. The source-rate US WAV, mono 16 kHz recognition copy, and decoded PCM are retained in this folder.

## Comparison

Existing Japanese evidence is preserved in build/rayearth-game09/; Japanese ASR was not rerun. One focused US-English retry covered 3.5–8.6 seconds. The raw full and focused US ASR files, with word metrics, are us-asr-en.json and us-asr-en-focused.json.

- At the omitted 3.98–4.90 s span, Japanese recognition conflicts on a name-like utterance (フラン! / FURIO!), while both US passes say “Look out!” at about 4.1–5.2 s. This may be a localization rewrite or Japanese recognition error; it does not confirm the name Ferio.
- For the supported Japanese warning あぶねー! (“Watch out!”), US ASR hypothesizes “Boo, get down!” at about 5.4–6.2 s. This may be an apparent expansion, but “Boo” could be a misrecognition (including an addressed name such as Fuu); the US target/action is not confirmed dialogue.
- At the omitted Japanese battle cry, raw Japanese recognition conflicts (上昇撃車! / 上昇撃沙!), and the Japanese-to-English pass guessed “You're under attack!” US full and focused ASR hypothesize “Seven ice daggers!” in the matched attack scene. Unfamiliar attack calls can be systematically misrecognized, so repeated ASR is not confirmation of an actual move name or exact US line.
- At the ending, Japanese ASR suggests a tentative name-like フェリーよ / FURIO. US ASR says “You saved my life!” during the matching closing shot. This may be a localized response, but it cannot establish Japanese wording or official name spelling.

## Recommendation and limits

Keep both unresolved Japanese spans unresolved. The existing Japanese-source “Watch out!” remains supportable from Japanese evidence. Do not add “Boo,” “Seven ice daggers,” “Look out,” or “You saved my life” to Japanese captions based on US ASR alone; US audio review is still needed to confirm those hypotheses. Proposed Japanese-source rows are empty. US speech is ASR-assisted, not human-reviewed or checked against an official script. Production captions, editor, runtime, and pack were not changed; no hardware test was performed.
