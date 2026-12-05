# Grandia (T-4507G) English packs

Status 2026-11-09: both discs have an SD-image pack that carries the
fan English v1.0.1 files onto the original Japanese images (disc 1 v3 drops the
fan splash program, keeps the Japanese boot program, and sets the flag the fan tamper check needs). Seen in the
emulator only; no hardware test. The packs need SAROO firmware with `XTND`
support (added 2026-11-09 in `saroo-macos/firmware/mcu`, not yet flashed).

Status 2026-11-30: both discs also have a **physical-disc pack** (real disc in
the drive, no sector replaced) that puts everything except the re-encoded
movies in English. Emulator only; no hardware test. Both are on the SD card in
`/SAROO/TRANS/` since 2026-11-30. See "Physical-disc packs" below.

**Decision (user, 2026-11-09):** use the fan English, but audit each fan
change for gameplay risk instead of trusting it byte for byte. Audit so far:

- Disc 1 `0` (done, v2): the fan program is only a "SegaXtreme" splash. Its
  handoff (`0x060260B0`) clears VDP2 and `0x0600A000`, copies the embedded
  Japanese `0` (byte-identical, at file offset `0x73D50`) there, sets byte
  `0x06000D70` to 1 (nothing else on the disc reads it), restores SP and jumps
  to `0x0600A000`. The user asked for the splash to go, so the pack keeps the
  Japanese `0`; the builder fails if the fan `0` stops embedding it intact.
  The splash text says the patch is "not authorized for distribution by any
  third-party groups": personal use only, do not distribute these packs.
- **Fan tamper check (disc 1, found after v2):** the fan `FIELD.BIN` replaces
  the argument setup before the map-load call at `0x0604B51A` with
  `jsr 0x0020FC80`, code that the fan `BIN/FDATA.BIN` carries at file offset
  `0xFC80` (FDATA loads at `0x00200000`). That hook first checks byte
  `0x06000D70` == 1 and otherwise sets SP `0x06100000` and jumps to BIOS
  `0x186C` (console reset). Then, for maps `2000`, `3C00`, `6800` and `7400`,
  it reads story bytes near `0x06021DC4` and rewrites ASCII digits in the map
  file name (near `0x06029A43`) to pick the fan's new variant scripts (`2001`,
  `3C02`, `6801`, `6802`, `7401`). Addresses are built with `shll8`/`add`, so a
  literal search cannot rule out other checks. Proof (stock backend,
  state `mr1`, world map to Port Town of Parm): with the byte forced to 0 the
  console resets to the BIOS CD player; with 1, Town of Parm loads
  (`build/grandia/steps/hk0`, `hk1`). **disc1-v2 would reset on entering Parm;
  do not use it.** disc1-v3 adds `runtime/boot_flag.c`, which sets the byte
  at the game's entry, where the splash did (seen = 1 at 40 s on the SAROO
  backend). A normal Japanese boot leaves it 0, and no Japanese file references it.
- Other `FIELD.BIN` bytes: disc 1 `0x26053` `0x2000`->`0x2001` (a map ID in a
  table, the Parm variant); disc 1 `0x46815` and disc 2 `0x46859`, an LWRAM
  table entry `0x002F0000`->`0x002ED1E0`. That table (`0x060727D4`) is the
  field memory map; entry 16 receives `FIELD/WDATA.DAT` (code at
  `0x0603FA50`), which the fan grew from 59,904 to 71,712 bytes, past the
  original 65,536. The move gives it 77,344 and shrinks entry 15 (`0x2E0000`)
  from 65,536 to 53,728 bytes. Entry 15 receives one section of the current
  map's MDT (table at MDT `0x190`: sector offset, byte size; code at
  `0x06050A12`). The Japanese game already loads sections larger than 64 KB
  there (`2000.MDT` 0x10800, disc 2 `BA3C.MDT` 0x18800), spilling into the
  WDATA region, so WDATA is evidently reloaded when the world map opens rather
  than kept resident (GUESS from that). After the move, only disc 2
  `A200.MDT` section 1 (55,296) newly reaches into WDATA, and `2000`/`2001`
  spill further. Low risk by the same reasoning; not proven by a test.
- `BATLE.BIN` (both discs, 30 bytes): 13 pointers to the `TEXT2.BIN` buffer
  move from `0x00239000` to `0x00268800` (MGDAT.BIN's 13 references move too),
  because the fan `TEXT2.BIN` (38,020 bytes) no longer fits the 28,672 bytes
  between `0x239000` and `0x240000`. The new spot has 79,872 bytes before
  the next region at `0x27C000`. The character overlays linked at `0x240000` end
  by `0x260800`; whether entries of the `M_DAT`/`P_DAT` archives can reach
  `0x268800` is **not settled**. Two draw arguments change (`0x88`->`0x72`,
  `116`->`0x8C`, layout only). The new `0x008C` literal shares a word with
  the literal loaded at `0x160D4`, but that value is stored with `mov.w`, so
  only the unchanged low half is used (harmless).
- `FIELD/AREAM.BIN` (area map): disc 1 also calls the fan code, building
  `jsr 0x0020FC68` at file `0x26F0`. That entry branches to `0x0020FC92`,
  into the same flag check, so the area map would reset without
  `boot_flag.c` too; v3 covers it. Both discs change one more byte
  (`0x1467`: `mov #1,r6` to `mov #3,r6`, the third argument of one call to
  the resident service `*(0x06010034)` during area-map setup; a display
  setting, GUESS). Disc 2 has no fan code: its FDATA.BIN is the Japanese
  length, and its 2,002 changed bytes are data.
- Data-file survey (Haiku, `build/grandia/notes/data-files-survey.md`):
  disc 1 FDATA.BIN's only code is the appended 400-byte block
  (`0xFC60`-`0xFDEF`); the FDATA BE16 table stays sorted and in range; only
  FIELD.BIN and AREAM.BIN on disc 1 call into it. `TEXT2.BIN` is text-only
  (disc 2 identical to JP); `SYS_T.STB` unchanged; MES1B/MES1C identical
  across discs, binary, no code found; TTL1/TTL2 small data changes; disc 2
  `END.DAT` grows by 136,830 bytes with no code markers (unclear). Heuristic
  scan: code detection and call search only cover the literal patterns.
- Still to review: the BBG string tables beyond the size growth, END.DAT
  content, re-encoded MOVs (only MOV00 watched).
- **No battle reached yet.** Debug page 16 (BATTLE MODE CONTROLL; fields at
  `*(0x060822BC)`: +0 mode, +1 background, +3 party, +4 effect, +6 group
  count, then 20-byte groups at +16: DIR, DIS, GRP, 8 enemy IDs, 8 counts)
  goes black on the **untouched Japanese disc too** (`build/grandia/jpb2`), so
  it is not the fan patch. The CD log shows the game starting the
  `BATLE.BIN` read into partition `0x0B`, never fetching it, and returning
  to field streaming; both CPUs keep running (`SSRUN_PC` now samples the slave
  SH-2 too, `ssrun` rebuilt 2026-11-10). Random walks on debug-warped Sult
  Ruins (`2404`, `2406`), Leck Mines and Room of Illusion met no monsters
  (the warp probably skips the map-entry setup); `2402`/`240A` warps did not
  take. Marna Road (`m2410`, reached by play, not a warp) and two Leck Mines
  walks (90 s each, 2026-11-10) met no battle either; those walks did go
  Leck Mines -> world map -> Leck Mines, so world-map loads keep working
  after field maps (`build/grandia/steps/rx_*`). No dungeon map preloaded a
  `B0xx.BBG`. Debug pages 25-28 (PARTY STATUS 1-3, MONSTER PARTY STATUS)
  on warped B1 (`2404`) list monsters 0-2 (FLAG `$03`/`$0B`, MODE `$20`,
  monster 0 at X -904, Z -264) but an all-zero MONSTER PARTY GROUP table,
  also after normal room transitions. The PUSH X/Z and MAP STATUS X/Z
  fields are spawn points, not live positions. Monster 0's coordinates are
  at HWRAM `0x06083B56` (BE16 X, Z, XTMP, ZTMP) and LWRAM `0x0029B46C`
  (16.16 X, Z); the party's likely live position is `0x0600F514`/`0x06085724`
  (16.16 X, Y, Z). Poking monster 0 onto the party produced nothing visible
  (`steps/enc1`; MODE `$20` may mean dormant). A real save at a dungeon
  with monsters (or playing in from `s3`) is the remaining route to a battle. The `jpdlg` dumps (`build/grandia/jpdlg/`,
  Japanese dialogue on screen) are there for comparing the original renderer.

### Emulator evidence for the v1 packs (stock backend, cooked images)

`tools/cook_stock_image.py` writes a pack's effect into a test CUE/BIN for
stock Mednafen (disc 1's English `0` is appended and repointed there only).
`ssrun` gained `--state-in`/`--state-out` (Mednafen save states) on 2026-11-09.
Seen in English: disc 1 title, opening movie, airship scene, Parm town
dialogue and choices, camp menu, area map, world map, save screen, Sult Ruins
B1/B2, Room of Illusion, Ancient Passageway, Marna Road, Leck Mines; disc 2
insert-disc-1 screen, load screen, Virgin Forest, Zil Padon dialogue. Not seen:
any battle, movies other than MOV00. The SAROO backend stalls at 390 s on the
untouched Japanese disc too (emulator gap).

Developer debug in `FIELD.BIN` (present in the original Japanese release:
every debug literal below is identical in the JP and fan `FIELD.BIN`) (disc 1 addresses; disc 2 BSS +0x44): page
selector byte `0x0608FE44`, input gate word `0x060730E0` bit `0x4000`, enable
flag `*(0x06072880)+0x614` bit `0x80`, hold Z. Page 9 warps to the map at
`0x0608FE54` with Z+C; page 16 forces a battle, which hangs on the fan image
too; page 24 SAVE writes a real save. Saves (`GRANDIA_00n`, 3,040 bytes) have
no checksum: map at `0x74`, disc number at `0xA9`; setting `0xA9`=2 and a disc 2
map lets disc 2 load a disc 1 save.

## Physical-disc packs (disc1-v1, disc2-v1, 2026-11-30)

For the real Japanese discs in the Saturn's drive. The firmware loads only the
pack's `BLOB` into cartridge RAM (8 MiB at `0x02800000`) and patches the
12-byte entry; every sector still comes from the disc. The pack runtime hooks
the game's CD kernel and rebuilds each changed file in RAM as it is read.

| Pack | Size | SHA-256 | Cart RAM used |
|---|---|---|---|
| `build/grandia/disc-pack/disc1-v1/T-4507G_V1.002.eng` | 4,965,344 | `ae1ccf863a1e10ae8a77a6b45616757b9899944936c39c2903065f8b5b4ee283` | 4,965,216 of 8,388,608 |
| `build/grandia/disc-pack/disc2-v1/T-4507G_V1.004.eng` | 4,724,536 | `aed7f5c34ee006c2e38747b361de9b080d2ce348ecc53b4f52fcc1ab46930343` | 4,724,408 of 8,388,608 |

Sections `MTCH`, `ENTR`, `BLOB`, `DISC`; no `FMAP`/`XTND`. Install target:
`/SAROO/TRANS/T-4507G_V1.002.eng` and `/SAROO/TRANS/T-4507G_V1.004.eng`.
**Installed 2026-11-30:** both copied to `<SD card>/SAROO/TRANS/` under
those names, `cmp` identical to the builds, SHA-256 re-read from the card; no
file of either name was there before and nothing else on the card was touched.
Personal use only, as for the SD packs.

**What stays Japanese:** the nine re-encoded movies (disc 1 `FIELD/MOV00`,
`01`, `03`, `06`, `20.MOV`; disc 2 `MOV12`-`15.MOV`), so the opening credits
and movie subtitles are the original ones. Everything else the fan patch
changed is covered: 294 files plus the 5 fan-only map variants on disc 1, 311
files on disc 2. The fan splash stays out (the Japanese `0` runs from the disc).

### Step 1: measured before designing

Whole files, English against Japanese (`diff-disc*.json`, both extractions):

| | Disc 1 | Disc 2 |
|---|---|---|
| Files changed in content | 300 of 467, plus 5 new | 315 of 506 |
| Unchanged files that only moved | 167 (all of them) | 187 |
| Bytes of changed files, English (Japanese) | 209.9 MB (199.9 MB) | 179.9 MB (172.4 MB) |
| Files that grew (none shrank) | 166 | 141 |
| Movies `FIELD/*.MOV` | 5 files, 88.9 MB | 4 files, 56.9 MB |
| Maps `FIELD/*.MDT` | 223 changed + 5 new, 63.1 MB together (105 grew) | 209 files, 54.1 MB |
| Battle programs/data `BATLE/*.BIN` | 4 files, 38.2 MB | 4 files, 38.2 MB |
| Battle backgrounds `BATLE/*.BBG` | 42 files, 16.6 MB (each +12,120) | 72 files, 27.6 MB |
| Rest (`FIELD/*.ADD`, `*.BIN`, `*.DAT`, `BIN/*`, `BATLE/*.DAT`, disc 1 `0`) | 26 files | 26 files (`BIN/END.DAT` +136,830) |

Whole files do not fit in 8 MiB on either disc, by a factor of 20 or more. As
byte differences against the Japanese file they do, except the movies
(`tools/delta.c`, greedy copy/insert):

| New bytes not found in the Japanese file | Disc 1 | Disc 2 |
|---|---|---|
| All changed files | 78.4 MB | 50.3 MB |
| Movies only | 70.7 MB | 44.8 MB |
| Everything else (without `0`) | 7.27 MB | 5.5 MB |
| Everything else as resident tables (sector plan, repeated literals stored once) | 2,552,748 bytes | 2,311,940 bytes |

**Fit, stated plainly:** on each disc the content that must change, other than
the movies, fits in 8 MiB uncompressed, with room left (tables about 2.5 MB;
with 1.31 MB of sector windows and a 1 MiB load scratch the whole runtime is
under 5 MB). The movies do not fit: their new data is already-compressed video,
8 and 5 times the whole cartridge RAM, and no compression changes that.

### How it works

- The game's CD kernel is the disc's IP, resident at `0x06002000`-`0x0600A000`,
  the same on both discs except 4 header bytes. It keeps 20 file handles
  (FAD `0x06006E50[h]`, size `0x06006EA0[h]`, next sector `0x06006EF0[h]`) and
  a service table at `0x06002EA0`. First-read `0` (file manager, call table
  `0x0600A010`) and `MUSIC/GRSND.BIN` (stream manager) sit on top of it. The
  kernel is never reloaded from disc, so hooks placed once stay.
- `runtime/boot_disc.c` runs once before `0`. It patches nothing unless the
  table image is valid, a checksum over the kernel code
  (`0x06003000`-`0x06006D60`, `0x06009010`-`0x06009F00`) matches, and every
  hook site holds the Japanese bytes. Then each site gets
  `mov.l @(4,pc),r0; jmp @r0; nop` to a stub in cartridge RAM, and byte
  `0x06000D70` is set to 1 as `boot_flag.c` does. Any failed check leaves the
  untouched Japanese game (counter `refused` says which: 1 checksum, 2 site
  bytes, 3 tables). Stubs save `pr`, `mach`, `macl` (the kernel is Hitachi C).
- Hooked kernel entries (`tools/build_disc.py` `SITES`; trampolines are
  generated from the IP's own displaced instructions):

  | Address | Kernel function | Hook does |
  |---|---|---|
  | `0x0600399C` | open by name (open by index jumps into it) | recognises a changed file by Japanese FAD and size, reports the English size; maps a fan-only map name onto its base map |
  | `0x06004C0C` | directory lookup | answers "exists" for the fan-only map names |
  | `0x06003BB6` | request sectors | asks the drive for the Japanese sectors the English range needs |
  | `0x060048EE` | sectors available | counts English sectors that can be built so far |
  | `0x060044D4` | fetch | unchanged sectors straight from the drive; others composed from a 32-sector window of Japanese sectors plus stored literals |
  | `0x0600431E` | partition flush (close) | drops the pending virtual request |
  | `0x06003640` | whole-file loader | loads the Japanese file, then rewrites it in place (files up to 1 MiB) |
  | `0x060045F4`, `0x0600479E` | peek, direct/movie path | pass through; count an error if used on a changed file |

- `runtime/disc.c` is the portable core; `tools/disc_tables.py` plans and
  serialises the tables (`GRDT` v1: per file, runs of English sectors that are
  either one Japanese sector unchanged or a list of copy/literal operations).
- Fan-only maps (disc 1 `FIELD/2001`, `3C02`, `6801`, `6802`, `7401.MDT`): the
  fan hook in `FDATA.BIN` raises the map ID; the game then asks the directory
  whether `2001.MDT` exists and opens it by name. Both steps are answered from
  the base map (`2000`, `3C00`, `6800`, `6800`, `7400`) with that variant's
  table. (The digit-rewriting code at FDATA `0x20FD20` is dead code; the live
  paths add 1 or 2 to the map ID.)

### Build and test

```sh
CROSS_COMPILE=/path/to/saroo-macos/toolchain/sh-elf/bin/sh-elf- \
  python3 games/grandia/tools/build_disc.py --disc 1 \
  --image "build/grandia/disc1/Grandia (Japan) (Disc 1) (4M).cue" --out build/grandia/disc-pack/NEW
python3 games/grandia/tools/emu_disc.py --pack build/grandia/disc-pack/NEW/T-4507G_V1.002.lang \
  --cue "build/grandia/disc1/Grandia (Japan) (Disc 1) (4M).cue" --out DIR --seconds 120 --save DIR/st -- --shot-every 5 --press 15:start
```

The builder needs `build/grandia/jp-discN` and `en-discN` (extractions) and the
SD-pack audit for the English hashes. It refuses an existing `--out`, rebuilds
every changed file with a Python model of the reader, compiles `disc.c` for the
host and runs `tools/host_test.c` against a mock kernel, then `trans compile`,
`pack`, `add-disc`, `check`, and writes `audit.json`. The build is
deterministic (two builds of each disc were byte-identical). `emu_disc.py`
runs `ssrun --backend stock --cart saroo`, loads the pack's own `BLOB` at
`0x02800000` and writes the entry literal at `0x0600A008` at 10 s, which is the
firmware's part; Mednafen's CD block returns the Japanese sectors. It prints
the runtime counters (`struct grandia_stats`). A state is saved and resumed
together with a dump of the cartridge window (`NAME.mcs` + `NAME.cart`).
Test aids kept in `build/grandia/disc-pack/aids/`: `replay.sh` (boot to free
walking in Parm), `warp.sh`/`warp2.sh` (debug page 9 map warp, disc 1/disc 2),
`mkbkr.py` (put an edited save into a backup RAM image).

### Checked

| Layer | Result |
|---|---|
| Tables | Python reader model rebuilds all 299 + 311 English files byte for byte |
| Host test | real `disc.c` on a mock kernel (trickled arrival, partial and queued requests, whole-file loader, lookup): disc 1 299 files, disc 2 311 files, 0 failures, 0 errors |
| Structural | `tools/trans check` OK for both packs against the Japanese images |
| Emulator, disc 1, stock CD block (`t4`, same bytes as disc1-v1) | Title screen, airship scene dialogue (English), GRANDIA logo, English Parm intro dialogue and NPC lines, English Options screen and area map "Town of Parm" ; a debug warp to the variant map `2001` loads and draws (`alias_lookups` 2). 1,034 s from boot plus the warp, `errors` 0. On the build before the lookup hook (`t3`, otherwise the same code): the same scenes, an NPC choice menu, and warps to `2404` and `2000`, `errors` 0; `2001` did not load there, which is what the lookup hook fixed. Opening movie plays with its Japanese credits |
| Emulator, disc 2, stock CD block (`u4`, same bytes as disc2-v1) | English "This is DISC 2 ... Please insert DISC 1." without a save. With a disc 1 save edited to map `A200`, disc byte 2: English Load Game title and load screen, `A200` scene dialogue, warps to `9400` and `BA3C` (English line) load and draw; `errors` 0 |
| Emulator, SAROO firmware backend (`--pack`, image mode, 0 replaced sectors) | both final packs: `trans: entry patched`, hooks installed (`GRDS`); disc 1 English title menu (New Game/Load Game) then the opening movie, disc 2 the English insert-disc-1 screen |
| Hardware | None |

### Not tested, and limits

1. No console run. The 8 MiB window at `0x02800000` in real-disc mode is read
   from `SSMaster.v` only; these packs use 4.7-5.0 MB of it, more than any
   pack run on hardware so far.
2. No battle was reached (as with the SD packs). `BATLE/*.BIN`, `*.BBG` go
   through the same hooks and pass the host test, but which kernel calls the
   battle code uses was not observed. The `peek` and direct paths are not
   virtualised: a changed file read through them would arrive Japanese and
   raise `errors` (never seen in the runs above).
3. A changed file larger than 1 MiB loaded through the whole-file loader
   (`0x06003640`) is left Japanese with error 9. The game streams its large
   files; this was not seen.
4. One handle is assumed not to be used from interrupt and main code at the
   same time (the hooks keep per-handle state without masking interrupts).
5. Disc change without a reset: a pack is tied to one disc, so after swapping
   discs in a running game the other disc's files are not recognised and play
   Japanese. Boot disc 2 from power-on (its English "insert DISC 1" check
   only appears when there is no disc 2 save).
6. Movies stay Japanese. English movies from a real disc need the firmware to
   serve pack sectors during play (the `MC_PACK_SECT` idea in
   `saroo-macos/firmware/REAL_DISC_PACKS.md`, phase 3): 34,500 and 21,900
   sectors of new data read from SD at movie rate through the direct path
   (`0x0600479E`/`0x06004846`). Not designed or sized here; no firmware was
   changed.

## Source of the English

The English is the fan translation "Grandia English v1.0.1 Final", supplied
by the user on 2026-11-09 as pre-patched images ("here's localization work
that's already been done"):
`/path/to/translations/grandia-english-v-1.0.1-final-disc-1/`
(both discs; one `.bin` per disc holds data and audio). This project did not
write or review the English; it ports the patched files byte for byte. The
builder refuses an English image whose SHA-256 differs from:

| Disc | English `.bin` SHA-256 |
|---|---|
| 1 | `b0891bde7871cbe819c00d5ca1e961a02476f74ea0f65b4e62cce49bb43f0197` |
| 2 | `7a0907382d766370804abc5c608e224570c8fd609894024cfe19744d2f552822` |

## Target discs

Redump `Grandia (Japan)`, on `/path/to/redump/`.
The 1M/2M/4M ring-code dumps of each disc have identical data tracks (CRC
`8ff62b58` disc 1, `af818605` disc 2); only the audio track 2 differs. Any of
them matches the targets. Extracted 4M copies: `build/grandia/disc{1,2}/` (read-only).

| Disc | Product/version | IP CRC32 | First read | Target |
|---|---|---|---|---|
| 1 | `T-4507G   V1.002` | `4690906e` | `0`, FAD 184, 12,224 bytes | `target-disc1.json` |
| 2 | `T-4507G   V1.004` | `0709ef25` | `0`, FAD 185, 12,268 bytes | `target-disc2.json` |

JP track 1 SHA-256: disc 1 `da5719d2...dcd`, disc 2 `586f4433...780`.

## What the fan patch changes (from file-by-file diffs)

`tools/extract_disc.py` + `tools/diff_manifests.py` (outputs in `build/grandia/`):

- Disc 1: 300 of 467 files changed, 5 new map files (`FIELD/2001`, `3C02`,
  `6801`, `6802`, `7401.MDT`, mostly copies of their base maps). Disc 2: 315 of
  506 changed, none added. Growth about 4,950 (disc 1) and 3,500 (disc 2) sectors.
- Map scripts (`FIELD/*.MDT`): same bytecode, English inline ASCII (`0x01`
  line break), header offset pairs re-pointed (`build/grandia/notes/mdt-survey.md`).
- Battle files (`BATLE/*.BBG`): each +12,120 bytes, an ASCII name/skill string
  table; `BATLE.BIN` re-points LWRAM buffer addresses (`0x00239000` to
  `0x00268800`) for the larger `TEXT2.BIN` (`notes/exe-bbg-survey.md`).
- Movies (`FIELD/MOV*.MOV`): QuickTime-headed Cinepak 320x240 with a
  Saturn-specific chunk table, no audio track; 5 re-encoded on disc 1
  (MOV00/01/03/06/20), 4 on disc 2 (MOV12-15). ffmpeg cannot decode them
  (`notes/mov-survey.md`, `tools/qtmov.py`).
- Disc 1 `0`: the fan's splash program (486,736 bytes, entry sets SP
  `0x060FFC00` and jumps to `0x0600A030`) with the untouched JP `0` embedded at
  `0x73D50`; dropped since v2 (see Decision). Disc 2 `0` is unchanged.
- IP sectors 150/151 are changed to region U; the packs keep the JP IP
  (identity), so the firmware's own region handling applies.
- No file holds a FAD table: files are opened by ISO name, so moving them is safe.

## Why XTND

The JP data tracks are full (150 free sectors). Even with every moved file's
old sectors pooled, disc 1 is about 4,700 and disc 2 about 3,500 sectors short,
and the firmware only replaced sectors that exist in the data track. The new
`XTND` pack section (see `docs/FORMAT.md` and `saroo-macos/firmware/TRANSLATION.md`)
appends sectors to track 1 and moves the audio track and leadout, as the fan
discs themselves do. The first-read sector (FAD 184) cannot be replaced; since
v2 neither disc needs it, because both keep the JP `0`.

## Build

```sh
E="/path/to/translations/grandia-english-v-1.0.1-final-disc-1"
CROSS_COMPILE=/path/to/saroo-macos/toolchain/sh-elf/bin/sh-elf- \
  python3 games/grandia/tools/build_pack.py --disc 1 \
  --image "build/grandia/disc1/Grandia (Japan) (Disc 1) (4M).cue" \
  --english "$E/Grandia (English v1.0.1-Final) (Disc 1).cue" --out build/grandia/pack/disc1-vN
python3 games/grandia/tools/verify_pack.py build/grandia/pack/disc1-vN/grandia-disc1.lang \
  --image "build/grandia/disc1/Grandia (Japan) (Disc 1) (4M).cue" \
  --english "$E/Grandia (English v1.0.1-Final) (Disc 1).cue"
```

Disc 2 is the same with `2`. The builder refuses an existing `--out`, checks
the target and English hashes, places files (unchanged ones keep their JP
sectors; changed ones go home, best fit in the free pool, else appended),
rewrites the English directory tree with repointed extents, moves `CDDA1`
with the shifted audio track, grows the PVD volume size, runs `trans check`,
and writes `audit.json` (placement per file).

## Packs (v1, 2026-11-09)

| Pack | Size | SHA-256 | XTND | Runs | Replaced sectors |
|---|---|---|---|---|---|
| `build/grandia/pack/disc1-v3/grandia-disc1.eng` (no splash, JP `0`, `boot_flag.c`) | 209,509,892 | `22978c8af9ad8c8496ab822ebedfd4a31d2043184c64a5758850ff1150050ac1` | 7,319 | 36 | 102,299 |
| `build/grandia/pack/disc1-v2/grandia-disc1.eng` (**broken**: resets on entering Parm) | 209,509,892 | `cebe64d95318f056926e79112a352ac368f7b9b54ab6ae156a6e8eb958b11c04` | 7,319 | 36 | 102,299 |
| `build/grandia/pack/disc1-v1/grandia-disc1.eng` (superseded: fan splash via BLOB) | 209,996,804 | `aca8025bf672562ec5a0fae1e1319d22a8dee437b4bea98836a0987e429205ec` | 7,319 | 36 | 102,299 |
| `build/grandia/pack/disc2-v1/grandia-disc2.eng` | 180,049,924 | `e30aaa3b3c225765f2aba8b31e6d473d58570091cf66baa3da02ef5a6d8b0bde` | 3,585 | 58 | 87,914 |

BLOB: disc1-v3 436 bytes (`runtime/boot_flag.c`); disc 2 500 bytes (SDK
smoke-test runtime, no hooks). v1 disc 1 carried the fan splash program in a 487,232-byte BLOB.

## Verification

| Layer | Result |
|---|---|
| Structural | `tools/trans check` OK on both packs (validates the XTND layout) |
| Data | `verify_pack.py`: disc 1, 470 files identical to the English disc and the English `0` in the BLOB; disc 2, 505 identical; 0 problems |
| Host tests | `tests/test_xtnd.py` (4), `tests/test_multitrack_disc.py`, `tests/test_sakura_wars_2_bank.py` pass |
| Emulator, disc 1 | `ssrun --backend saroo` with the XTND firmware build: SegaXtreme splash, English title (PRESS START BUTTON, New Game/Load Game), opening movie MOV00 with English credits, first scene with English dialogue (Baal, Leen, Mullen) and English ETA text, then the GRANDIA logo. Black from about 390 s with scripted C presses; the fan English image does the same at the same time in the same emulator (control run), so this is not the pack |
| Emulator, disc 2 | Boots to the English "This is DISC 2. There is no Save Data present for this disc. Please insert DISC 1." |
| Emulator, disc1-v2 (boot path same as v3) | `ssrun --backend saroo`: Sega license, Game Arts, CRI, intro, English title (PRESS START BUTTON, New Game/Load Game), opening movie with English credits, first scene English dialogue (Mullen, ETA text); no SegaXtreme splash (`build/grandia/v2boot`, `v2run`) |
| Hardware | None |

Emulator command (zsh): `P=(--press 15:start --press 25:start --press 50:start); for t in $(seq 60 3 600); do P+=(--press "${t}:c:0.2"); done; ssrun --backend saroo --bios-jp /path/to/bios/sega_101.bin --cue "build/grandia/disc1/Grandia (Japan) (Disc 1) (4M).cue" --pack build/grandia/pack/disc1-v1/grandia-disc1.eng --out DIR --seconds 600 --fast --shot-every 15 "${P[@]}"`.
The SAROO backend links the firmware sources, so it was rebuilt with
`saroo-macos/emu/mednafen/build.sh` after the XTND change (the previous
binary is backed up in the session scratchpad only).

## Open

1. Hardware: flash an MCU build with XTND (`make -C saroo-macos/firmware/mcu`;
   the session built it to a scratch directory, it compiles with only the
   existing warnings), copy both packs, boot each disc. First load verifies
   about 100k sectors: expect about 2.5 minutes on disc 1, then the cache.
   Report the pack hash, MCU build, and which screens were seen.
2. Nothing after the first scene of disc 1 has been seen, in either the pack
   or the fan image; a save (or `ssrun --load`) would reach later maps,
   battles and the disc swap. Data equality with the fan disc is the evidence
   for the rest.
3. Movies other than MOV00 not watched; their bytes match the fan disc.
4. The translation is the fan team's; no project review of wording.
5. Physical-disc packs exist since 2026-11-30 (section above; the earlier
   estimate here, 9 MB of overflow that cannot fit, counted whole files, not
   differences). On the card since 2026-11-30. Open there: first console run,
   battles, movies.
