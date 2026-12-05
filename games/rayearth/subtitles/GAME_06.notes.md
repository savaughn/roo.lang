# GAME_06 review notes

Status: **deferred_user_requested_us_comparison**. The user does not speak Japanese and requested comparison with the US version. Keep captions empty until that comparison is available. This does not mean the clip is silent.

Source: `CINEPAK/GAME_06.CPK` from the imported Magic Knight Rayearth Japan 4M image (`GS-9018 V1.007`), cache key `b55b8aab4b5091473783fb9254a3ba7b`. The manifest’s original image path was on an external volume; the cached CPK was used as source. Original audio was extracted to `original.wav` at 22,254 Hz mono; `speech.wav` is a separate mono 16 kHz ASR copy. The cached lossy MP4 is retained as `source-preview-cache.mp4`. `subtitled-preview.mp4` is re-encoded directly from the original cached CPK (H.264 video, AAC audio) and has no caption overlay because the reviewed row set is empty. `preview-frame.png` and `contact-sheet.jpg` are frames extracted directly from the original CPK.

Local ASR evidence (medium, CPU/int8, local model, no VAD, previous-text conditioning disabled):

- Full Japanese pass: one segment 0.00–8.56, `我らは 恐れずに 捧げる!`; avg log probability -2.37. Token timestamps are severely malformed (first 0–0.02, then a 6.48-second token and several zero-duration words); phrase cannot be trusted.
- Independent translate pass: `I hope you enjoyed it!` 0.00–7.12 and `Thanks for watching!` 7.80–10.52, with similarly collapsed token timings. These look like generic signoff hallucinations and are not treated as translation evidence.
- One focused Japanese retry on 2.4–8.8 seconds returned `ハスキング .` and `HONOU meals`, avg log probability -3.18, with invalid timestamps and low token confidence. No usable wording emerged.
- A deterministic silence detector found initial low-level audio from 0.00–2.43 seconds at the selected -32 dB threshold. This is only a signal-level observation; it does not establish silence or exclude speech elsewhere.

`subtitles.json` and `GAME_06.srt` are empty; `script-reviewed.csv` contains only its header. Next step: compare this movie with the US version and use that evidence to resolve whether and how to caption the speech/chant around roughly 2.4–8.8 seconds. Contact sheet: `contact-sheet.jpg` (frames at 2, 5, and 8 seconds). No English has been invented.

No pack, runtime, editor, or hardware work was done.
