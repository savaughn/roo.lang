# Sakura Taisen 2 media and timing lifecycle probes

Scope: original Japanese Rev A discs 1–3 extracted in `build/sakura-wars-2/disc1..3`. ISO inventory used the read-only `tools.saturn_disc.Disc` API. Movie metadata was read by passing the extracted ISO file bytes through stdin to local `ffprobe`; no audio was uploaded, recognized, or listened to. The game README was not present in the checkout at probe time.

Reproduce the inventory and per-movie stream metadata from the repository root:

```sh
python3 games/sakura-wars-2/research/lifecycle/probe_media.py
```

This writes `build/sakura-wars-2/lifecycle/media-inventory.json`. It opens each disc CUE, enumerates ISO files, and probes each `SAKURA1/SK2MV_*.CAK` in memory. It does not modify disc images or extract movie files.

## Confirmed static media facts

| Disc | ISO entries | `SAKURA1/SK2MV_*.CAK` entries | Event voice bank |
|---|---:|---:|---|
| 1 | 1,627 | 24 | `SAKURA2/VCESEVT1.ADX` (27,107,328 bytes) |
| 2 | 1,753 | 15 | `SAKURA2/VCESEVT2.ADX` (23,216,128 bytes) |
| 3 | 1,666 | 18 | `SAKURA2/VCESEVT3.ADX` (24,121,344 bytes) |

There are 55 unique numbered `SK2MV_00.CAK` through `SK2MV_54.CAK` files. The numbered set is complete, with two repeated assets: IDs 33 and 34 occur on both discs 1 and 2. Disc 3 also has a second copy of ID 19 under `SAKURA2/`; the `SAKURA1/` movie inventory has one numbered occurrence per ID. The complete path and duration list is in the generated JSON.

All 55 unique numbered movies probe as the `film_cpk` format with Cinepak video at 288×144, 30 fps, and embedded stereo ADX audio at 44.1 kHz. Durations range from 9.667 s (ID 32) to 95.968 s (IDs 00, 01, 02). Total unique movie duration is about 2,142.06 s (35 min 42 s). Thus video playback has a stable file-level time base candidate (30 frames/s), but this alone does not establish the game's subtitle clock, movie-start callback, or an in-game filename-to-hook mapping.

The event voice bank names and codec headers give direct evidence of voiced event assets. `VCESEVT1/2/3.ADX` each probe as mono 22.05 kHz ADX audio. Each disc also contains a 6,556-byte `SAKURA2/VCETBL.BIN`; the initial bytes are the same across the three discs. Disc 1's `SAKURA2` tree contains 135 `.SE` files, Disc 2 has 151, and Disc 3 has 140. Event-like `EVnnnnn.SE` banks plus the large per-disc VCE event banks are strong voiced-dialogue candidates; no clip-to-line mapping was decoded or audio-reviewed here.

Static names in `SAKURA.BIN` include `SK2MV_` / `.CAK`, `VCESEVT3.ADX`, and debug/menu strings `LIPS SYNC TOOL`, `MACRO SELECT`, `LIPS T=`, `DBLIPS IS ALIVE.`, and `DBLIPS IS NOT ALIVE.`. These establish that the program has LIPS-related code/data paths and movie filename references, but not the semantics of their clocks or control flow. `SAKURA.BIN` is 549,968 bytes on each disc; disassembly and call-site tracing remain needed to establish hook points.

## Timed choice / LIPS behavior: evidence boundary

**Confirmed:** the executable contains LIPS-named strings, and each disc has `LIPS_*.CG`/related graphic assets and separate event/script-like resources. `SAKURA.BIN` has movie filename references. The image trees contain `.MES`, `.SE`, `.ADX`, `.BIN`, and character assets.

**Not established:** which story choices have a countdown; the duration units or source of a timer; whether time pressure is part of generic ADV/LIPS, only some event scripts, or a minigame; what the game does on timeout; whether subtitle time pauses during LIPS waits; how voice index records map to Japanese lines; or which movie files are actually selected at runtime. Names such as `LIPS` or `T=` are candidate leads, not proof of a user-visible timing rule. Do not treat a movie's whole duration or voice-bank sample duration as a subtitle cue.

Next deterministic reverse-engineering steps, if needed: disassemble the same `SAKURA.BIN` revision and follow the literal references at the movie-name table and LIPS debug-string call sites; inspect the actual event data/`.MES` indices around a known LIPS sequence; decode `VCETBL.BIN` and the VCE event-bank record format; then confirm runtime timing behavior in an emulator or on hardware. Keep movie playback timing and interactive dialogue/choice timing as separate pathways unless code proves a shared clock.

## Movie/subtitle lifecycle implications

**Confirmed static:** movie assets are already split over three discs; the 55 numbered files have embedded audio and repeat IDs 33/34 on discs 1 and 2. The game is not a one-movie media set. The presence of an asset on disc does not prove that the runtime exposes a subtitle callback or stable per-movie cue.

**Inference / implementation candidate:** subtitles should be keyed by a verified movie identity (or its runtime catalog index) plus a movie-local timestamp, and loaded with the disc that owns that asset. A 30 fps file-local timestamp could be converted as `frame = floor(seconds * 30)` after a game playback origin is verified. A renderer must be validated for 288×144 footage and the game's actual overlay region/palette. Avoid applying one clock policy to spoken LIPS dialogue and pre-rendered movies without tracing their independent playback code.

## Multi-disc and memory strategy

**Confirmed static:** every disc has a 549,968-byte `SAKURA.BIN`, shared-looking `SAKURA1` resources, a `SAKURA2` tree with per-disc VCE event bank and movie allocation, and disc-specific data. This shows substantial common runtime/media plus disc-local chapters, while not itself proving byte-for-byte identity or which resources are loaded concurrently.

**Candidate design only:** keep shared code/data resident if disc comparison and runtime tracing confirm identity; keep subtitle index/data compact and keyed by disc plus movie; load the active movie's cues at playback start and release them when playback ends. If a pack has to be present on all physical discs, construct/validate per-disc variants against their exact disc identities. Do not assume an external SD/USB overlay, cross-disc persistence, or cumulative title support. The loader, RAM budget, available disc-swap state, and pack source must be traced before selecting an implementation.

## Evidence labels / limits

- Static ISO inventory and file sizes: confirmed through `Disc.files()` on the extracted Rev A images.
- Codec, dimensions, sample rate, frame rate, and durations: confirmed from local `ffprobe` metadata.
- Speech identity, exact Japanese wording, voice cue alignment, dialogue timing, UI overlap, movie caption placement, and runtime selection: not audio-reviewed or emulator/hardware-tested in this probe.
- No firmware changes, patch architecture, pack offsets, or hook addresses are proposed here.
