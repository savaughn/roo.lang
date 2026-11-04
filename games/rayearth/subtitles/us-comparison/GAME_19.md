# GAME_19 US comparison — names, invocation, and expanded dialogue

## Scene and track match

The Japanese source is GS-9018 V1.007; the supplied US source is T-12706H V1.000. Both GAME_19 clips are 84.8 seconds. The completed inventory reports exact sampled visual matches (grayscale 32x32 to 8x8 block-average aHash Hamming distance 0) at 8.48, 42.4, and 76.32 seconds. I inspected paired frames at 42.4 and 76.32 seconds; they show the same speaker and action. Source captures are retained under build/rayearth-us-comparison/GAME_19/frames/.

The tracks have different decoded audio. Native mono 22,050 Hz s16le PCM is 3,739,680 bytes per clip; JP SHA256 is 0df951ec231994a969e804d08c3296f9c5bc43de1014b9f3016d2ccbcdd997d0, and US SHA256 is 73f4a4e7e24bc90e1b8637eafff23cd4aacdafeaffe9afb635cb619ae4a01dd2. The source-rate US WAV, 16 kHz ASR copy, and PCM are in this folder.

## ASR-assisted US wording and comparison

The full US-English pass used local faster-whisper medium, CPU int8, two threads, no VAD, with word timestamps. Raw output and metrics are in us-asr-en.json. One focused retry targeted the fire invocation; raw output is in us-asr-en-focused.json. This is ASR evidence, not human-reviewed script text.

- In the opening appeal, US ASR expands “Let's stop, Caldina” to “Caldina, you can join us, if you want.” For 仲良くしよう, “We could become really great friends” broadly supports the source meaning, but rewrites its concise phrasing. A separate proposed row suggests the more direct “Let's get along.”
- For the uncertain game19_007 introduction, Japanese full ASR is garbled (私を新刊…インファン); the existing restoration to “I am Inouva, Lord Zagato's lieutenant” is contextual. US ASR says “I am the right hand of Sage Master Zagat, Inova.” This supports the broad name/role meaning, but does not verify the exact Japanese nouns/title or spelling; the English segment's no_speech_prob is high (0.845).
- In the accusation scene, US ASR gives “Murderer! Why did you have to kill her?” and “Her time had run out. She had become a liability.” This supports the core killing accusation and “no longer useful” idea, while adding an insult, specifying “her” where Japanese is implicit, and expanding/compressing adjacent lines.
- For 炎の!, full US ASR says “Fire of Blast!” but the focused retry says “Borrow Blast!” Both retain “Blast!”; the first word conflicts, so this only suggests an attack call. The exact spell and its Japanese wording remain unresolved.
- The US ASR shares the power-of-the-Magic-Knights topic with the Japanese passage. Its later “Yes, and that's quite unfortunate for you” differs from the Japanese-based “Magic Knights, still inexperienced!” draft. This may be a localization rewrite or an English ASR mistake; it is not evidence to replace Japanese wording.
- US ASR “Asgoth... Caldeena...” broadly echoes the names already supported by the focused Japanese retry (アスコット, カルディナ), but its spelling/timing do not establish official romanization.

## Recommendations and limits

US localization may expand, compress, or rewrite lines. Broad corroboration is kept separate from inferred Japanese restoration. No full Japanese ASR was rerun. Proposed Japanese-source row data is in proposed-jp-rows.json; it contains only the direct Japanese wording improvement for game19_003. No production caption file, editor, runtime, or pack was changed. No official script was checked; no direct human listening or hardware test was performed.
