# Game translation playbook

Synthesized 2026-11-07 from the Magic Knight Rayearth, Sega Rally
Championship, Black/Matrix, and Neon Genesis Evangelion work, and updated
2026-11-09 with Wachenröder, Sakura Wars 2, and two more days of progress on
Black/Matrix and Evangelion. It is a how-to for the next agent session: the
repeatable method, the per-game shape of each pattern, what each game taught,
and where every game stands. It does not replace the per-game READMEs; it
tells you which one to open and what to believe in it. Several READMEs lag
their own build folders, so section 4 names the stale ones.

Read with [AGENTS.md](../AGENTS.md), [TRANSLATION_WORKFLOW.md](TRANSLATION_WORKFLOW.md)
(movie subtitle and editor workflow), [ADDING_GAME.md](ADDING_GAME.md) and
[../sdk/README.md](../sdk/README.md) (executable packs), and
[FORMAT.md](FORMAT.md) (the `.lang` container), and
[BUILDING_PACKS.md](BUILDING_PACKS.md) (build routes, the `trans build`
manifest, checking and installing).

## 1. The common model

Every pack is the same thing: an SRTR `.lang` on the SD card that firmware
matches to an exact disc (`MTCH`), patches 12 bytes at the game's first-read
entry (`ENTR`), and loads code and data at `0x02800000` (`BLOB`, 8 MiB cap).
Everything game-specific lives in the pack. The builders write `.lang`; the
packs and paths named `.eng` below were built before 2026-11-30, when that was
the extension; rename one to `.lang` for current firmware
([FORMAT.md](FORMAT.md#file-name-and-location)).
Two delivery routes exist:

| Route | Mechanism | Used by |
|---|---|---|
| SD image | Firmware serves replaced sectors (`FILE` v1 or `FMAP` v2, now on any Mode 1 or Mode 2 Form 1 data track), can append sectors to track 1 (`XTND`), and can write movie cue words (`CUES`) | Rayearth text and movies, Sega Rally menu v4-v6, Black/Matrix full packs with movies, Sakura Wars 2 (one pack per disc), Grandia (whole fan patch, `XTND`) |
| Physical disc | No sector replacement, no MCU cue writes. The BLOB must patch pointers or hook code at run time and keep translated assets resident | Sega Rally `build_disc.py` (emulator only), Evangelion (built `--physical-disc`; hardware reports so far are SAROO image runs), Wachenröder decoder hook (hardware photos through draft-23), Rayearth read-hook pack (`games/rayearth/tools/build_disc.py`: message files, fonts and menu graphics as difference runs applied after `GFS_Fread`; one `GS-9018.lang` with `VARS` serves V1.007 and V1.006, and per-pressing packs also exist; emulator only) |

A translation is one or more of six patterns. Pick the pattern first; the tools follow.

| Pattern | Idea | Example |
|---|---|---|
| A. Sector rewrite of text files | Rebuild the game's own message files with English in the game's own glyph scheme, keep every pointer and control byte, replace sectors via FMAP | Rayearth `*MES.BIN` and `STAGE*/*.MSG` |
| B. Sector rewrite of pre-rendered artwork | Decode the compressed tile blocks that hold Japanese artwork, draw English tiles with a host font, re-encode in place at the same stored length | Sega Rally SELECT GAME and save warning |
| C. Custom glyph tiles plus renderer hook | Keep the native text engine and token stream; add new glyph tokens that a small hook routes to tiles in the BLOB | Black/Matrix paired/proportional tiles |
| D. Movie subtitle overlay | Hook the game's movie open/status/destroy routines, take its playback clock, draw captions on a VDP2 layer or by DMA into the frame | Rayearth movie-loop runtime, Evangelion band cache, Black/Matrix physical-disc captions (`translation/disc_movie.c`: paint into the decoder's VDP2 back buffer after each frame, put the pixels back before the next decode) |
| E. Decoder-input substitution | Hook the single routine that expands compressed archive sections, recognise a section by stream length plus a hash of the whole stream, hand the decoder an English section held in the BLOB; loaded files keep their size, only decoded output grows | Wachenröder `.PAC` BPE decoder at `0x060343a0` |
| F. Re-encoded movies | Burn subtitles into re-encoded movie files and replace their sectors, including on a second data track | Black/Matrix `research/fmv_tools.py` (483 of 512 FMAP runs) |

Runtime pointer patching (Sega Rally physical route, Rayearth hook literals)
is the glue for every pattern: find the literal the game loads, check its
original bytes, replace it with a BLOB address.

## 2. The method, step by step

### 2.1 Pin the disc before anything else

1. Fingerprint the exact local image: `python3 tools/trans fingerprint GAME.cue -o target.json`.
   Record product/version from IP `0x20`, IP CRC32, first-read file name, FAD,
   size, hash, and load/entry addresses. Every builder must refuse a mismatch.
2. Treat revisions as different games. Black/Matrix V1.000 and V1.001 differ
   in every code address (`games/black-matrix/research/scenario_vm.py` header
   maps them). Rayearth JP and US have different executables and table
   offsets; US sectors are reference material, never a patch. Sega Rally's
   1M/2M Riglord-style twins must still be hashed, not assumed.
3. Keep original media read-only. Extract source assets into `build/<game>/`
   and hash them (Sega Rally `extraction-check.json`, Black/Matrix
   `rerelease-target.json`). Note that AVI/CD-audio extents outside track 1
   are often not hashed.
4. Multi-disc games get one target file per disc. Sakura Wars 2's three
   discs share one executable hash and one product/version, so the pack
   lookup key is the same and only the boot CRC tells them apart
   (`games/sakura-wars-2/target-disc{1,2,3}.json`). Identical bank bytes can
   carry a different file name on another disc (SK1305 on disc 3 is SK1304).
5. `tools/saturn_disc.py` now reads every track of a CUE. Track files must be
   relative paths inside the CUE folder; a CUE whose tracks are symlinks to
   elsewhere is refused. Build against real copies.

### 2.2 Find the text and prove where it is drawn from

Static inventory first, then runtime proof. Static means scanning files
(`tools/trans strings --scan`, `inventory_text.py`); it finds candidates,
never consumers. Each game needed a different proof:

- Rayearth: paired JP and US message records by index
  (`games/rayearth/tools/rayearth_messages.py`) to learn the record format,
  then traced the text renderer to the hook at `0x0603be34`.
- Sega Rally: dumped VDP2 VRAM in the emulator at the target screen and
  searched the decoded BPE blocks for byte-identical tiles. The result
  (207/207, 203/203, 99/99 tiles) is recorded in `menu-map.json`. The first
  three versions patched the wrong file (`CGDATAAD.DAT`); only VRAM
  comparison exposed it.
- Black/Matrix: wrote a C probe that captures every call to the native
  message initializer into cartridge RAM (`research/trace_messages.c`,
  `collect_trace.py`), then matched the captured records to disc bytes.
- Evangelion: identified movies by their FILM header hash in low RAM at
  `0x00280000`, not by filename, and found the callback literal
  (`0x06043788`) that the hook replaces.

- Wachenröder: found the one BPE decoder every `.PAC` section passes
  through, then discovered text that never passes through it: raw VDP2
  scenes, sprite labels, tall-font name tables, word strings in the shop
  list, and weather names in the executable. VDP1/VDP2 VRAM dumps located
  each one.
- Sakura Wars 2: decoded the bank header statically, then proved the
  renderer by loading a test bank in the emulator and dumping VRAM.

Text that is artwork, sprites, or executable strings is invisible to a
token search. After the main script works, dump VRAM on every screen type and
search raw, cell-based, and executable data.

The common rule: a file name, an editor cue, or an ASCII string sitting in a
binary proves nothing about what the player sees. Sega Rally's 18 English
ASCII prompts in `PRGDATA.DAT` were never shown to trigger.

### 2.3 Decode the format completely before writing a builder

Record for each text store: header, pointer table base, record framing,
glyph indexing, control codes, and what must not change. Known shapes:

| Game | Store | Framing | Glyphs | Hard invariants |
|---|---|---|---|---|
| Rayearth | `*MES.BIN`, `*.MSG` | BE u32 header, pointer table from byte 12, per-file font | 16x16 4bpp, 128 bytes, numbered by first use; `0x21+i`, `1c xx` extension | File byte budget, control bytes, no multiline English in menu rows |
| Sega Rally | `SCRL_SLT.DAT`, `BACKUP.DAT` | 16-byte descriptors, BPE blocks: BE u32 length, pair table, u16 token count | 8bpp 8x8 tiles, 64 bytes | Block offsets and stored lengths fixed (HWRAM table uses file offset + `0x2403e00`); decoder stack 32, encode at depth 16; never write shared blank/shadow tiles |
| Black/Matrix | `SCENARIO.DAT` members, `PARAMETA.DAT`, `1ST.BIN` labels | VM opcodes 20/21/22/32; record = BE16 count then BE16 tokens | Native 16x12 1bpp font, 2,048 glyphs; custom tokens `0x0800..0xEFFF` | Token count and line breaks must equal the original (cursor copied back to VM); 17 columns, 13 px stride, 128 tokens |
| Evangelion | Movie captions only | CSV rows compiled to a time-sorted table in BLOB | Shared `runtime/font_latin.h`, copied into a hot image in work RAM | ASCII, 2 lines of 28, 59 bytes, pixel width <= frame width - 6, end exclusive, no overlap, save footprint within 24 KB |
| Wachenröder | `.PAC` sections | BE u32 offset table; section = BE24 length + BPE stream; message records with lead word, `0000` line, `0001` page, `0006 NNNN` voice cue, terminators `0002`-`0005` | 3,411 glyphs 16x16; half-width letter pairs allocated downward from `0xce7` | Decoded size within the traced buffer; menu English must match the Japanese glyph count; every voice cue kept in order; speaker lines 14 cells |
| Sakura Wars 2 | `SAKURA1/SK*.BIN` banks | Six BE32 header words; message table; BE16 glyph words; `FFFE` line, `FFFF` end, `FFFA`/`FFFB`/`FFFC` each take one argument word, `FFFD` bare | Per-bank font, 16x16 4bpp, numbered by first use; two half-width letters per cell | 1,024 font cells per bank; 3 rows of 14 cells (28 letters); control words and their arguments pass through unchanged |

Round-trip every file through the parser and the builder before translating
anything. Sakura Wars 2 packs v1-v8 carried a latent bug because the exporter
read control-word arguments as glyphs; a byte-exact round trip of all banks
would have caught it on day one. Wachenröder's `wachmsg`, `wachstr`, and
`wachgfx` are byte-exact on every original section and keep that as a test.

Compression deserves its own round trip test: Sega Rally's `tools/bpe.py`
`dec`/`encode_block`/`replace_blocks` is verified by re-encoding untouched
blocks byte-for-byte. Black/Matrix's `CMP ` archive compression is still not
established; the project avoids needing it by keeping token counts fixed.

### 2.4 Choose the rendering approach by what the native engine can do

- Native engine draws from a glyph table you can rebuild (Rayearth):
  pattern A. Add a width-per-glyph footer (`RVW1`) and a word-wrap hook
  (`RVW2`) only after plain replacement works. Scale advances when the game
  enlarges text.
- Text is artwork (Sega Rally): pattern B. Pick a host font that fits the
  cap height (DIN Condensed Bold at `BOX_CAP` 10) and record its hash in
  `audit.json`. Centre or left-align per layout and fail the build when ink
  lands on a shared tile.
- Native engine is fixed-pitch and the glyph table is full (Black/Matrix):
  pattern C. Render English on the host, slice into tiles at the engine's
  real stride (13 px, not the 16 px tile width), and hook the glyph fetch.
  Paired two-letter tiles collide at the seam and are not safe.
- Native engine has a fixed cell grid and a per-file font you can rebuild
  (Sakura Wars 2, Wachenröder): draw two half-width letters into one 16x16
  cell. It doubles line capacity with no renderer hook. Pad a lone blank
  onto a pair boundary, and fail the build at the font cell limit.
- Movies (Rayearth, Evangelion): pattern D. Use the game's own frame counter
  (Rayearth `CPK_VblIn` at `0x060bc9f8`, Evangelion 600 Hz or 30 Hz FILM
  clock). Rayearth draws on VDP2 NBG0 at priority 7 above VDP1 sprites.
  Evangelion paints captions into the decoder's source buffer before the
  native transfer and restores the pixels afterwards, with per-frame code,
  font, and a 64-row time window copied into work RAM at `0x06080000`. It
  issues no SCU DMA and no VDP2 writes of its own. Never read write-only
  VDP2 registers back; keep RAM shadows.
- Movies when a hook is not worth it (Black/Matrix): pattern F. Re-encode
  with burned-in subtitles and check the game's decoder still plays each
  clip. Watch the 512-run FMAP limit.
  Pattern F needs sector replacement, so it gives nothing on a real disc:
  the Black/Matrix physical-disc pack (disc-full-v2, 2026-11-30) uses
  pattern D for the same rows, and text burned into the picture stays
  Japanese there. Check the route before promising movie subtitles.
- Voice-only lines with no text box (Black/Matrix): hook the VM's voice
  opcode and show a caption through the existing message path
  (`translation/sd_voice_entry.c`).

Shared code to reuse: `runtime/subtitle_core.c` (table init and row lookup),
`runtime/font_latin.h`, `sdk/include/roo.h` (`roo_patch_bytes`,
`roo_boot_info`), `tools/eng_fmap.py`, `tools/saturn_disc.py`,
`tools/text_rebuild.py`. Each game still owns its hooks.

### 2.5 Author translations as reviewed rows with provenance

- One reviewed row set generates every artifact (JSON, CSV, SRT, preview,
  pack input). Rows carry the source hash (`source_sha256` in Black/Matrix,
  raw record hex in Rayearth `roo-text`) so a builder fails closed when the
  source moved.
- Keep Japanese, English, note, and a status per row. Statuses used so far:
  `ocr-draft`/`edited` (Rayearth), `UNCERTAIN` notes and `review_status`
  (Black/Matrix), "no human listening" (Evangelion and Rayearth captions).
- Keep a terminology policy (Rayearth
  `reviews/2026-11-06-neutral-english/terminology-policy.json`,
  Black/Matrix `translation/glossary.json`) and a change log. Rayearth's
  review workshop produced 88 findings, a checklist (`REVIEW.md`), and
  snapshot files before each applied batch; copy that structure for the next
  review.
- Draft in bounded batches with a `prep` / `check` / `assemble` loop
  (`games/black-matrix/research/full_batches.py`). `check` encodes with the
  real builder so width and token failures surface before review.
- At full-script scale (Sakura Wars 2, 34,943 rows) the pipeline was:
  export rows, draft in batches of 230-370 rows with a frozen brief
  (`games/sakura-wars-2/tools/briefs/draft.md`), review with a stronger
  model writing changed rows only (`review.md`), `merge_drafts.py`,
  `normalize_rows.py --reuse-from` for names, items, and identical Japanese,
  a resolver pass over UNCERTAIN rows, `clear_notes.py`, then
  `normalize_rows.py --promote`. Statuses: `agent-draft`, `agent-reviewed`,
  `agent-reviewed-unchanged`, `left-original`, `control-only`.
- That pass had the stronger model read every row. AGENTS.md asks for review
  of evidence and uncertain parts instead; sample or target the next pass.
- Freeze the brief per pass and log rule changes. Give concurrent agents a
  per-bank scratch directory.
- Recompute counts from the files before writing them down. Docs said 86 and
  87 Sakura banks; 82 have rows. Wachenröder docs give 2,603 and 2,607
  records for different drafts.
- Speaker and portrait codes are unreliable speaker IDs; judge from content.
- Movie drafts come from local faster-whisper medium on PCM extracted from
  the original asset (`games/evangelion/transcribe.py`). ASR is a draft;
  retries are capped; a gap is not silence.

### 2.6 Build with a fail-closed builder

Every builder in the repo does the same four things and you should too:
assert disc identity and asset hashes, fail on any row that does not fit,
write an `audit.json` with input and output hashes, and run
`tools/trans check OUT.lang GAME.cue` at the end. Current builders:

| Game | Command | Notes |
|---|---|---|
| Rayearth movies | `python3 games/rayearth/movie-runtime/build.py --image JP.cue --out build/rayearth [--script CSV]` | With no `--script` it merges every `games/rayearth/subtitles/GAME_*.csv`; cue is overwritten as movie number + 1. `adapter.toml` still says GAME_00 only |
| Rayearth real disc | `python3 games/rayearth/tools/build_disc.py --image JP.cue [--source-image V1007.cue] --source SD-PACK.lang --out NEWDIR` | `--source` is a finished FMAP text pack with RVW2 fonts; its replaced sectors become difference runs in the BLOB, captions come from `subtitles/`. `--image` may be the V1.007 or the V1.006 disc (then `--source-image` is the V1.007 disc the text pack was built for); addresses per revision are in `movie-runtime/addresses.h`. Writes `GS-9018_<version>.lang` and `audit.json`; host test `tests/test_rayearth_disc.py`; emulator `tools/emu_disc.py`, RAM check `tools/verify_disc_ram.py` |
| Rayearth text | `build_dialogue.py`, `build_spacing.py`, `build_word_wrap.py`, `reflow_dialogue.py` under `games/rayearth/tools/` | Documented in `docs/RAYEARTH_*.md`; `--project` is the editor `.roo.json` |
| Sega Rally image | `CROSS_COMPILE=... python3 games/sega-rally/tools/build_menu.py --image CUE --out build/sega-rally/menu-vN` | Also builds the `BACKUP.DAT` warning; `--font` optional |
| Sega Rally disc | `python3 games/sega-rally/tools/build_disc.py` | Six pointer patches; defaults to `menu-disc-v2`; HANDOFF still describes v1 |
| Black/Matrix | `CROSS_COMPILE=... python3 games/black-matrix/translation/build_full.py --out DIR [--image CUE]` | Runs `build_sd.py` (`--graphics --layout proportional --wrap --reflow-lines --voice-subtitle-rows ...`), then battle cards and the results screen. Movies are merged with `research/fmv_tools.py pack --source-pack ... --out-pack ...` |
| Evangelion | `CROSS_COMPILE=... python3 games/evangelion/build.py --image CUE --subtitles CSV... [--assets build/evangelion/movies/assets] [--telemetry] --out NEWDIR` | `draft_rows.py check` first. Rejects hot-path literals that point into cartridge memory. `--assets` enables the 192x144 clips |
| Wachenröder | `CROSS_COMPILE=... python3 games/wachenroeder/build.py --image CUE --out NEWDIR` | Runs `tools/build_sections.py`, compiles the hook, packs `--physical-disc`, checks. Then `tools/audit_coverage.py CUE BUILD_DIR` |
| Sakura Wars 2 | `CROSS_COMPILE=... python3 games/sakura-wars-2/tools/build_sd.py --image CUE --rows BANK.json ... --out NEWDIR --disc {1,2,3}` | Pools original plus free sectors, places banks largest first, repoints ISO directory records. Disc 3 needs a renamed copy of `SK1304.json` as SK1305. The exact row list for the current packs is not recorded |

Toolchain and emulator live outside this repo at
`/path/to/saroo-macos/toolchain/sh-elf/bin/sh-elf-` and
`/path/to/saroo-macos/emu/mednafen/ssrun`. Check they exist
before promising a build. `/opt/toolchains/dc/sh-elf` is SH-4 and rejects
`-m2`. Every builder refuses an existing `--out`. In zsh, pass repeated
arguments as arrays (`"${REV[@]}"`, `"${t}:a:0.2"`); an unquoted `$P` is not
word-split and `$t:a` is a modifier.

### 2.7 Verify in layers and label each layer

Report these separately and never let one stand in for another:

1. Host tests: `tests/test_black_matrix_text.py` (113 test functions,
   unittest not pytest), `tests/test_wachenroeder_*.py` (README says 84
   pass), `tests/test_sakura_wars_2_bank.py` (6), `tests/test_multitrack_disc.py`
   (6), `tests/test_sega_rally_menu.py`, `tests/test_rayearth_*.py`,
   `tests/test_overlay.py`, `tests/test_pack_metadata.py`. Run only what the
   change touches. Wachenröder disc-data tests skip without `WACH_ORIG`.
2. Structural: `tools/trans check` proves identity, CRCs, entry bytes, and
   layout. Nothing about the screen.
3. Source-equals-VRAM proof: dump VRAM or VDP1 RAM in the emulator and compare
   bytes with the rebuilt asset (`games/sega-rally/tools/prove_save_warning.py`,
   Black/Matrix glyph byte checks). Proves the asset is loaded, not that it
   looks right.
4. Trace equivalence: replay Japanese and translated builds with identical
   scripted inputs and compare call order, style, counts, and cursors
   (Black/Matrix `replay_opening.py`, `verify_stock_pack.py`). Use stock
   checkpoints (`ssrun --checkpoint/--restore`, same CUE, backend, and
   emulator build) to avoid 1,000 second cold runs.
5. Visual: screenshots plus `tools/ocr --expect`. Crop and enlarge the
   caption region; full-frame OCR is unreliable. Screenshots miss
   corruption: a Sakura Wars 2 build looked right in seven shots while VRAM
   cells 1024-1041 were overwritten. Dump VRAM as well.
6. Physical Saturn: only a user report counts. Name the exact pack hash, MCU
   app size, and SD state. Rayearth's audio stutter hunt failed for days
   because the MCU app changed between runs; hold the MCU build fixed and
   run a no-pack baseline on it first. Ask which movies or screens were
   watched; "clean" without that cannot be compared with the next report.
   Keep hardware results in one dated list per game, keyed by draft.

Two emulator backends exist and they are not interchangeable: SAROO (loads
the `.lang` directly, hardware-facing) and stock Mednafen (needs a cooked
image from `materialize_stock_test.py`, supports RAM probes and checkpoints).
Wachenröder's `tools/emu_inject.py` injects a physical-disc runtime into the
stock backend when the SAROO backend stalls.

The emulator does not model three things that broke Evangelion on hardware:
SCU DMA sourced from cartridge memory (hang), per-frame reads over the
cartridge bus (stutter), and the real length of a transfer when code waits
inside an interrupt (milliseconds, not 76 microseconds). Treat any per-frame
cartridge access or interrupt wait as unverified until a hardware run, and
ship a telemetry build (`--telemetry`) that prints counters on screen so a
photo can carry measurements back.

Faster ways to reach a screen: edit a save (`games/wachenroeder/tools/wachsave.py`
moves the field map), pre-seed the emulator's `.bkr` to fake full or
unformatted save memory, test one record against a saved state, or load a
later-disc bank on a disc 1 test image. A stock checkpoint also restores the
old renderer and tiles, so reload the new ones just after restore.

### 2.8 Hand off

End every session with: exact image and revision, pack path and SHA-256,
build command, what each verification layer showed, the uncertain rows, the
editor/project state actually observed, and the single next action. Update
the game README rather than only `build/`. Note when a handoff section has
gone stale (Sega Rally HANDOFF lines 524-555 describe five patches; the code
has six).

## 3. What each game taught

Rayearth
- The cue column in a subtitle CSV is not authoritative; the builder
  rewrites it. Coverage claims (`adapter.toml` GAME_00 only versus a 20-movie
  pack that passed `trans check`) are unreconciled. Confirm which pack was on
  hardware before claiming movie support.
- Palette format follows `RAMCTL`; writing RGB888 into an RGB555 replay gave
  black text with red shadow. Clear renderer state between movies or stale
  bitmap bytes reappear.
- Do not copy a BLOB without its spacing code; a stale jump leaves an
  invalid pack (`spacing-runtime-only.invalid`).
- OCR glyph maps (`glyph-map.json`) are unreviewed Vision votes; known
  misreads include 炎 as 災 and 魔 as 真.
- A pack-dependent audio stutter was isolated to work inside the VBlank tick
  but the root cause was never proven; the production movie-loop runtime
  avoids the VBlank hook entirely.

Sega Rally
- Compressed artwork can be edited in place only if every block keeps its
  stored length; version 1 black-screened by changing lengths. Pad with
  valid empty blocks.
- Tiles are shared across screens. Writing into blank tile 37 or shadow tiles
  111/308 corrupts unrelated text; the builder fails instead.
- Image-route FILE packs do nothing on a physical disc (SELECT GAME stayed
  Japanese). The disc route stores pointers as BLOB address minus a delta
  derived from `add r13,r4`; whether r13 bit 4 is set on a console is still
  untraced, so `--delta 0` is the fallback to try.

Black/Matrix
- Fixed-pitch engines have a stride, not a tile width. Slicing at 16 px
  into a 13 px stride garbled "Little did you" into "Little d d you".
- A VM that copies the text cursor back on completion means translated
  records must keep the original token count; wrap and reflow within it.
- Dynamic placeholders (`F1xx` names) reserve columns; override per row.
- Record-level harnesses (`record_harness.py`) let you test one message in
  seconds against a saved emulator state instead of replaying the game.
- Harness and trace probes default to font base `0x02700000`, which cannot
  hold the 1.3 MB tile table. Pass `--font-base 0x02400000`.
- Pre-rendered text can be hidden by palette. Battle cards draw every stage
  in palette indices 192-255 and reveal a group by rewriting colour RAM, so
  each group must keep only its own text and shared cells must end identical.
- Voice-on and voice-off take different script paths (opcodes 21/56/24
  versus 22/23). Test both; opcode 22 after 55 hangs.
- A garble seen after restoring an old checkpoint onto a new pack came from
  the checkpoint's stale tiles, not from the pack.
- `sd-opening-v16` and `sd-full-v16` are different packs. Name the folder.
- A scripted slice edit truncated the untracked README on 2026-11-09. Copy
  untracked files before any scripted rewrite.

Evangelion
- Identify movies by content hash, not filename, when the archive is an
  interleaved track with hundreds of members.
- Three designs failed on hardware after passing in the emulator: SCU DMA
  from cartridge memory hung at the first caption, waiting inside the
  interrupt stuttered, and 24 KB of cartridge reads per frame stuttered
  immediately. The working design keeps the per-frame path in work RAM.
- Find safe scratch RAM by evidence: the game writes low RAM after Start, so
  the hot image lives at `0x06080000`, zero in 124 dumps.
- An interrupt path the emulator never delivers (vector 0x4B) has never run
  anywhere; hardware used the fast restore every time.
- A quadratic cue-table check at boot did about 780,000 comparisons once the
  table grew to 1,249 rows. Recheck boot-time validation when data scales.
- Whisper invents sign-off phrases over music. Drop them; do not time them.
- Keep the sources of retired diagnostic builds (`research/draft08-sources/`)
  when the build flags that made them are removed.

Wachenröder
- Hardware photos found what the emulator did not: portraits covering the
  ends of speaker lines, text drawn as sprites on the save screen, and
  narration that flashed two or three words per box.
- Width limits belong to the box, not the file: 18 cells for narration, 14
  beside a portrait, exact glyph count in menus.
- Hash the whole compressed stream. Length plus the first 16 bytes collided
  three times.
- Guard every in-place write with an original-byte or hash check so another
  revision fails safe.
- Voice cues inside a record must survive re-wrapping; 127 mid-record cues
  were being dropped before draft-20.
- Record where borrowed English came from and who gave permission. Here it
  is a fan script and nobody was asked, so its text and pack stay out of the
  repository and the release.
- A coverage audit over every archive section (`tools/audit_coverage.py`)
  turns "fully translated" into a count: 293 covered, 27 known non-text, 0
  missing. It still says nothing about what was seen on screen.

Sakura Wars 2
- Control words can carry arguments. Reading them as glyphs corrupted
  rebuilt banks silently for eight pack versions.
- OCR glyph errors surfaced only when a translation made no sense in
  context. Render the cell from the original font when a line reads oddly.
- Sector space is a pool problem. Per-bank placement left two banks
  unmovable; pooling the translated banks' own sectors plus free sectors
  at the end of track 1 fixed it.
- An odd-column blank cell rendered as two box glyphs until it was padded
  to a pair boundary.
- A Start press during dialogue opens the item menu. Stop scripted presses
  after the title. Two-second screenshots are too coarse to time a pause.
- Later discs boot to "insert disc 1" from their own packs, so disc 2 and 3
  text has only been seen by loading a bank on a disc 1 test image.
- A purchase-stage feasibility question needs a lower evidence bar than a
  working pack. Match the bar to the question asked.

## 4. Status board (2026-11-09)

| Game | Identity | Done | Verified to | Open |
|---|---|---|---|---|
| Rayearth | GS-9018 V1.007; real-disc pack also for V1.006 (the user's disc) | 42 movie files; caption rows counted as 173 in the text README and 184 in the review scope; 36,030 of 37,298 text rows authored (pass 27); proportional spacing, reflow, word wrap candidates; review notebook in `apps/rayearth-review/` | Movie-loop pack with clean audio and replay colour on physical Saturn (user report). Spacing pack 112 s in emulator. Real-disc pack `build/rayearth/realdisc/v3/GS-9018_V1.007.lang` (2026-12-03, SHA-256 `61a7dd95...78ea`, BLOB 5.88 of 8 MiB, on the card in `/SAROO/TRANS/`): in the emulator from original sectors, English title menu, load and save screens, first-room dialogue with word wrap, opening and intro captions, Continue from a save resumes play; five of 298 files read in play, the rest rebuilt on the host only; no console run. Second real-disc pack for the Genteiban pressing, `build/rayearth/realdisc/v1006-v2/GS-9018_V1.006.lang` (2026-12-03, SHA-256 `af140cc0...5b61`, on the card beside the V1.007 one): every hook address found again in the V1.006 program, the 298 changed files are byte-identical on both discs so the same text and difference table apply; in the emulator from original V1.006 sectors, captions, English title menu, first-room dialogue, save and load screens, Continue resumes play; no console run (the user's V1.006 disc refused the V1.007 pack for its version, as intended). Later dialogue passes otherwise untested in game. Review: audio, editor sync, pack export, hardware all `false` | Text for the real-disc pack is a fresh export of the 2026-11-06 project; no SD-image pack of that text is installed. Continue black-screen report (console, SD-image pack) still untriaged; ~1,268 unauthored rows; 87 of 88 review items open (R010 and R019 confirmed, not applied); CLEFMES 109 vs 110 alignment; reconcile movie coverage and caption count |
| Sega Rally | GS-9047 V1.000 | SELECT GAME boxes and footer, no-save warning, 80-block capacity notice | v4 worked on physical Saturn from SD image (user report, no per-screen detail); v5/v6 emulator only; disc route emulator only | Unchanged since 2026-11-05. Per-screen hardware pass; v6 hardware; erase-all body text; unreached screens; disc route console test (`--delta 0` fallback); stale HANDOFF disc section |
| Black/Matrix | T-20115G V1.001 (rerelease) | Full-game packs: dialogue, menus, items, names, 369 enemy unit names, battle intro cards, sprite and screen text, results screen (v17), 33 voice-only captions, burned-in movie subtitles. Newest folders `sd-full-v17/` and `sd-full-v18-fmv/` | 113 host test functions (not rerun for this update). `trans check` documented through v14. SAROO cold boot of `sd-full-v16` passed all 61 check words. Stock emulator: v14 battle card fade-in, name-entry labels, voice captions, 18 movie clips played in the game decoder. Record harness 56/56 and 12/12 end cursors | No hardware test ever. v17 and v18 have no boot record; v18 has no build summary or check record. README stops at v14. About 350 UNCERTAIN markers remain although the README says none. Results screen unseen at run time. Folder untracked |
| Evangelion | GS-9051 V1.005 | 1,249 caption rows across 171 movies (30 rows in the original six; 1,219 drafted 2026-11-09, 110 reworded in lead review). Work-RAM paint-and-restore runtime, `english-draft-11` (SHA-256 `af9727ca...b7a3`); `telemetry-11` built and copied to SD | Emulator: `verify_subtitles.py` PASS on 4007 and 4001 with zero bytes changed outside the boxes; `verify_window.py` PASS at rows 64 and 65. Hardware (user reports, SAROO image runs): draft-09 clean on the opening; draft-10 clean with a rare echo after the first battle; draft-11 "not fixed", intro captions partly missing and echo in 5006 near 58-73 s | Run telemetry-11 on hardware with a no-pack control; find the missing 5006 lines; the 192x144 SH-2 path has never run in the emulator; nothing audio-reviewed; 138 catalogued movies without CSVs; no physical-disc run; README lines 5-9 and its build example are stale; `verify_noop.py` cannot run; folder untracked |
| Wachenröder | GS-9183 V1.005 | Physical-disc pack, draft-27: 276 sections, 2,607 records English, 2 empty records kept, BLOB 1,133,584 bytes. Covers narration, dialogue, menus, map text, unit and equipment tables, shop, graphics, command labels, save screens and warnings, weather names. English from a fan script, so the pack and script text are not published | Host tests (README: 84 pass). Coverage audit 293 covered, 27 known non-text, 0 missing. Emulator: hook installs on SAROO backend; story to first battle, status, shop on map 27, save screens, and five later story events seen in English with injected runtime or edited saves. Hardware photos through draft-23 drove the portrait and save-screen fixes | Drafts 24-27 not tested on hardware; draft-19 narration fix not retested. Attack results and galleries are data-audit only. Most graphics seen only as review sheets. Movie audio not reviewed. README has a stale "No hardware test" line. Build CUE lives under `/private/tmp`. Folder untracked |
| Sakura Wars 2 | GS-9169 V1.004 (Rev A, 3 discs) | English for all 34,943 rows with text across the 82 banks that have rows (13 control-only rows, 16 UNCERTAIN), Haiku drafts with Sonnet review. Packs: disc 1 v10, disc 2 v3, disc 3 v3, hashes in the game README. 95 ASR caption rows for 24 disc 1 movies, 74 UNCERTAIN, no runtime hook | 6 host tests; `trans check` OK on all three packs. SAROO backend: SK0101 English on screen; pauses take effect about four cells off position; `{SP}` renders cleanly. Stock backend: disc 2 bank SK0702 rendered on a disc 1 test image. Discs 2-3 boot to "insert disc 1" | No hardware test and no listening. Only SK0101 seen from a real pack. Name prefix/suffix joins and pause placement unconfirmed. BTSFONT/MGFONT path untraced. Choice window and name plate limits unread. Discs 2-3 movies not transcribed. EDMAC unexplained. Physical-disc route needs a loader hook. Folder untracked |
| Grandia | T-4507G V1.002 (disc 1), V1.004 (disc 2) | Whole fan English v1.0.1 patch (user-supplied 2026-11-09) ported file by file onto the JP images: `build_pack.py` places 304/315 changed files, rewrites the directory tree, appends 7,319/3,585 sectors with the new `XTND` section (firmware change in `saroo-macos/firmware/mcu/disc.c`, `trans.c`); disc 1 boots the fan's 486 KB `0` from the BLOB. Packs v1 hashes in the game README | `trans check` OK; `verify_pack.py` every file identical to the fan disc; SAROO backend (rebuilt with XTND): English title, opening movie, first scene dialogue; disc 2 English insert-disc-1 screen. The fan image stalls at the same 390 s point in the emulator | No hardware test; XTND firmware not flashed. Nothing past the first scene seen. Translation not reviewed by the project. SD-image only. Folder untracked |

Publication (2026-12-04): every game folder is meant for the public
repository as a worked example of pack building, not as a finished
translation; the root README frames it that way. Until committed they are
still untracked, so back them up before any destructive git operation (a
full copy is in `roo.lang-local-backup-2026-12-04/` beside the checkout).
Rules for committing them:

- Japanese source lines (`original`, `japanese`, `ja`, `jp`, `asr_ja`, ASR
  text) stay blank in commits. Stage with `tools/release_scrub.py stage`,
  which blanks them in the index and leaves the working copy alone; run
  `tools/release_scrub.py check` (or `check --index`) before pushing. It also
  refuses home, scratch and backup-volume paths and game file extensions.
- Kept local by `.gitignore`: `apps/rayearth-review/` (its own git repo; its
  dataset quotes the script), `games/rayearth/reviews/` except
  `terminology-policy.json`, Black/Matrix's prologue ASR transcript, and the
  Wachenröder `gfx/*.bin` and `gfx/raw/BACKUP.PAC` (edited game data made by
  `gfx/make_*.py`; `make_names.py` cannot run outside its lost scratch folder).
- Black/Matrix's `speaker_line()` falls back to the record's first glyph
  token (`0x0008`, 【) when the row's Japanese is blank.

Example packs for testers: `release/packs.json` lists one pack per disc (the
physical-disc packs that were on the SD card on 2026-12-04, plus Sakura Wars 2
discs 2 and 3); `tools/make_dist.py --zip` copies them from `build/` after a
SHA-256 check into `dist/`, with `release/README.md` and a status table.
Grandia's packs are held back: its fan patch forbids redistribution. Wachenröder's
pack and script text are held back too: the English is a fan translation and
its authors were not asked.
The repository owner reported on 2026-12-04 that every pack in that list was
tested on a Saturn from the real disc and from an SD image; the status board
above predates that.

## 5. Delegation pattern that worked

Give a low-cost agent one bounded unit (one clip, one batch of rows, one
screen) with explicit file ownership and the real builder to run. Reserve a
stronger model for: unresolved Japanese, terminology decisions, runtime and
hook code, anything that touches addresses, and the final review. Have the
worker return evidence (hashes, which file ASR read, failing rows) rather
than a retelling. Batch review findings into a checklist with IDs and a
status per item, as the Rayearth workshop did.

For this playbook itself: one cheap agent per game, read-only, given the
current status row and asked for corrections, lessons, and open work with
file citations. Subagents here cannot write files; they return text. Then
spot-check their headline counts against the files before editing.

## 6. Starting a new game: checklist

1. `trans fingerprint`; record identity and hashes; list the disc.
2. Static inventory of text and media; mark every hit as a candidate.
3. Runtime proof: VRAM dump, call trace, or hash-in-RAM for one target.
4. Decode one record end to end and rebuild it unchanged, byte-identical.
5. Change one word; prove it on screen in the emulator with OCR or a byte
   match; label the result emulator-only.
6. Write the fail-closed builder with `audit.json` and `trans check`.
7. Author rows with source hashes, status, and a glossary.
8. Scale up in versions; keep every version's hash and what it proved.
9. Hardware test only via the user; record pack hash and MCU build.
10. Update the game README and this status board.
