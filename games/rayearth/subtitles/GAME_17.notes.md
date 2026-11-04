# GAME_17 translation notes

## Source and method

This clip is `CINEPAK/GAME_17.CPK` from the local Magic Knight Rayearth (Japan) 4M import, disc identity `GS-9018 V1.007`, cache key `f29fbc74553787799ff5ee52bedd862d`. The manifest lists an 18.13-second movie. The original cached CPK was copied to `build/rayearth-game17/source.GAME_17.CPK`.

Audio was extracted locally from that CPK as mono 22050 Hz PCM. A separate mono 16 kHz WAV was used for local faster-whisper medium ASR (CPU int8, two threads, Japanese, word timestamps, no previous-text conditioning, no VAD). Raw Japanese and translation passes are in `build/rayearth-game17/asr-transcribe.json` and `asr-translate.json`. One focused retry of 5.35–6.90 s is saved as `asr-focus-5.35-6.9.json`.

## Draft rows

Six rows use cue 1 and IDs `game17_001`–`game17_006`. Phrase spans follow Japanese ASR word times, rounded to the nominal 60 Hz runtime clock. Captions meet the ASCII, two-line, 28-character-per-line, 63-byte total limits; end frames are exclusive and rows do not overlap.

## Uncertainty

The first phrase uses Kansai dialect. `うち` had low word confidence, and the next clause is also dialectal. The initial transcript and focused retry both returned `嘘ないやろ`; the independent English pass suggests “it won't be too late.” I tentatively normalized the intended phrase to `遅ないやろ` and translated the complete thought as “We can decide what to do about Ascot after that, right?” This wording needs US-version comparison. The rest is ASR-assisted and not reviewed by direct human listening.

A missing transcript span around 13.34–16.60 s was left as a gap; that does not establish silence. No further focused retry was used. No official dialogue check, editor sync, pack validation, or hardware test was performed. The latest saved project inspected in the preceding batch was `build/rayearth-game11-20/before-batch.roo.json`; no editor changes were made. No prior GAME_17 CSV existed to back up.

## Artifacts

Durable source: `games/rayearth/subtitles/GAME_17.csv`.

Generated review files: `build/rayearth-game17/subtitles.json`, `script-reviewed.csv`, `GAME_17.srt`, raw and focused ASR JSONs, `original.wav`, `speech.wav`, `subtitled-preview.mp4`, and `preview-frame.png`.
