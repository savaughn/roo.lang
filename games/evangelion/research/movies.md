# Evangelion GS-9051 V1.005: movie and audio evidence

Research date: 2026-11-05. Static addresses apply only to original `0000.PRG` SHA-256 `8ac77dc754c8bda09c1e96472cf5909902243e2376d2c9eb02dfda09137688b2`, loaded at `0x06004000`. No movie subtitle hook or English rendering was installed. No hardware test was performed. Parent conducted stock headless emulator runs; this report analyzes their RAM dumps without taking emulator screenshots.

## Original storage is interleaved

The generic first-track `Disc` reader does not cover this disc's second MODE2 track or its ISO file-unit/gap interleave. Treat its out-of-track errors as unsupported reads, not absent assets. Track 2's first raw sector MSF is 01:05:02 (absolute FAD 4877). Its INDEX 01 starts 225 sectors later at FAD 5102. Reading and concatenating arbitrary 2048-byte sectors would mix audio and video.

The ISO root directory includes explicit unit/gap fields. `3100.ADP` begins FAD 5102, length 6144, unit 1/gap 31. `3101.CPK` begins FAD 5103, length 147456, unit 31/gap 1. The checked probe applies each record's unit/gap, validates every selected sector's BCD MSF against its requested FAD, requires mode 2 and matching duplicate subheaders, and hashes the resulting file. It does not infer interleave solely from suffixes or subheader channels.

All 618 Track 2 entries were deinterleaved successfully: 309 FILM 1.08 Cinepak files and 309 separate FORM/AIFF/APCM audio files. `movies.json` records names, sizes, FAD, unit/gap, SHA-256, stream parameters and exact static-site guard bytes, without payloads. Extracted payloads remain local under ignored `build/evangelion/movies/assets/`.

| Measurement | Result |
| --- | ---: |
| Total encoded movie bytes | 442,015,744 |
| Total allocated ADP bytes | 63,907,840 |
| Total encoded video timeline | 5,548.593 seconds |
| Largest movie allocation | 14,569,472 bytes (`4001.CPK`) |
| Largest FILM header/sample table | 36,656 bytes |
| Largest video sample | 16,096 bytes |
| Movie resolutions | 302 at 192×144; 7 at 320×176 |
| Native FILM timebases | 220 files at 600 ticks/s; 89 at 30 ticks/s |

These are original-media measurements, **not** the resident English runtime requirements. Keeping original movies on the physical disc avoids placing these hundreds of megabytes in cartridge memory.

FILM headers have BE32 header length at +4, FDSC at +16, cvid at +24, height/width at +28/+32, STAB at +48, timebase at +56, sample count at +60, then 16-byte sample records `(offset, size, timestamp, duration)`. The probe validates header length `64 + 16 * count` and all sample extents against the extracted file. Every duration is computed from sample timestamps/durations, not FFprobe's format duration. For example, `3101.CPK` has 21 video samples spanning 1.4 seconds at 600 ticks/s, while this installed FFprobe reports 0.035 seconds. Its frame-count pass does report 21 frames. A GUI preview/import cannot establish correct runtime timing here.

ADP headers report mostly mono 18,900 Hz (301 files), plus 4 stereo 18,900 Hz, 3 mono 22,254 Hz and 1 mono 22,050 Hz. FFprobe recognizes `3100.ADP` as ADPCM CDROM XA. A local decode produced 8,064 mono samples despite the header's declared 6,306 frames; do not assume header declared frames always equal decoded output length or movie length. `4012.ADP` reports stereo 18,900 Hz and 567,000 declared frames / 30 seconds, matching the paired `4013.CPK` timeline. No audio was uploaded, listened to or transcribed in this investigation.

## Static lifecycle and memory candidates

The regular movie service routine at `0x06042aa4` calls service `0x06045e24` through the handle at `0x06078898` (`0x06042afa–0x06042b00`). It checks movie state via `0x0604618c`, then uses separate movie and audio cleanup paths (`0x0605b4b0` plus `0x060499fc`, and `0x06059d30` plus `0x060499fc`). Later branches wait on two completion flags. A subtitle implementation must clear on stop, skip, scene change and both normal/failure cleanup; a frame counter running independently of the player is insufficient.

Constructors at `0x06042824` and `0x06042914` prepare a 24-byte parameter block with work context `0x06079a4c`, work size `0x5190` (20,880 bytes), stream buffer from `0x0606112c` with length `0x40000` (262,144 bytes), and **SCSP sound RAM** `0x25a78000` with length `0x8000` (32,768 bytes). They call `0x0605b334` with a GFS-like stream handle from `0x060726d4`, and store the CPK handle at `0x06078898`. The constructors set image output through `0x060460cc`, with output buffers `0x060a5000` or `0x06089000` and width×4 stride. These are source-derived parameter meanings/candidates; exact cache/buffer ownership across every scene remains unverified.

An alternate blocking path at `0x06043028` saves its r4 movie argument to halfword `0x06061294`, opens doubled-ID-plus-constant `0x169/0x16a` streams, creates audio state, initializes a 0x64000-byte stream buffer, and loops service/status until completion. The observed stock attract/movie context matches the smaller constructors above. The halfword at `0x06061294` was zero in all inspected stock snapshots; it is not established as a universal current-movie identity key. Do not use it without confirming the actual path.

The library helper `0x0604b20c` returns `*(u32*)handle + 0x34`; `0x0604b212` returns the context's +0x140 pointer. `0x06046148` reads the active context's FILM header +56 after state gating, making it a timebase accessor candidate. `0x06045efc` calls `0x0605479c(handle, out1, out2)` and clamps the first result to context +0x11c. Its complete return semantics need confirmation before using it as a clock API.

## Stock emulator observations

`runtime_movie_probe.py` reads high/low RAM dumps produced by the parent's stock headless runs, hashes those dumps, follows the handle/context/header pointers and matches the complete in-RAM FILM header hash against the local extracted asset catalog. `runtime-movie.json` contains only metadata.

| Snapshot | Handle / context | Sample index context +0x40 | Context +0x58 |
| --- | --- | ---: | ---: |
| stock 20 seconds | 0x06079710 / 0x06079a4c | 37 | 1440 |
| stock 30 seconds | same | 187 | 7440 |
| stock 40 seconds | same | 337 | 13440 |
| stock 50 seconds | same | 32 | 1240 |
| stock 80 seconds with supplied Start inputs | same | 30 | 1160 |

The 20→30→40 snapshots advance +150 samples and +6000 ticks per 10 emulated seconds, consistent with 15 fps and 600 Hz media time. At 40 seconds, the complete FILM header at low RAM `0x00280000` matches `4013.CPK` (450 samples, 320×176, 30 seconds); the parent's CD trace also identifies FAD 43526, the paired `4012.ADP` start. At 80 seconds with Start input the header matches `4011.CPK` (63 samples / 4.2 seconds). A changed index/time at 50 seconds demonstrates a reset/change, but no low-RAM dump was available for identifying that clip. These are stock emulator observations, not proof that a pack hook is safe on physical hardware.

One original source-video frame from `3103.CPK` was decoded and inspected to ask whether captions were already baked into that particular frame. None appeared in it. This single frame does not establish that every movie lacks baked titles, signs or dialogue. No emulator screenshot was taken.

## Concrete first subtitle experiment

Use the observed `4013.CPK` attract segment as a bounded test. After revision guards, instrument the regular movie service around `0x06042afa` without changing its original calls or completion logic. Record the FILM identity/hash (or a source-verified stable movie key), native timebase, context sample index and +0x58/+0x11c clocks, including Start skip, replay and transition. Compare records against the unmodified snapshots first. Then show a short independently authored English diagnostic line through a verified spare native text/graphics interface, and prove its appearance and removal using RAM/VRAM assertions; obtain a visual check only if needed to resolve placement. This is a proposed experiment, not an implemented translation or tested renderer.

Keep the original disc's streaming media and sound architecture. Resident authored captions and font could be small, but this investigation has not measured the full English script or all native UI art. Any English table must select each clip's actual 30/600 Hz clock and preserve game controls. No replacement movies, all-media BLOB, expanded cartridge window or new firmware asset service is justified by these original-media file sizes alone.

## Reproduce

From the roo.lang root, using the matching local cached CUE (or another verified copy of this exact revision):

```sh
python3 games/evangelion/research/movie_probe.py '/path/to/Shin Seiki Evangelion (Japan).cue' --output /tmp/evangelion-movies.json --extract build/evangelion/movies/assets
python3 games/evangelion/research/runtime_movie_probe.py build/evangelion/run-stock-20 build/evangelion/run-stock-30 build/evangelion/run-stock-40 build/evangelion/run-stock-50 build/evangelion/run-stock-80-start --assets build/evangelion/movies/assets --output /tmp/evangelion-runtime-movie.json
```

The first command validates original executable SHA-256 from `build/evangelion/files/0000.PRG`; run the parent extraction probe first if absent. The second requires the saved emulator dumps; it does not create them. Regenerate snapshots through the parent-documented headless run procedure if missing. Generated game bytes and RAM dumps must stay outside the tracked research directory.
