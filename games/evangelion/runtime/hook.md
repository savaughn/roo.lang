# GS-9051 V1.005 movie callback

The installer writes one pointer at `0x06043788`, which `0x060436d8` passes to callback registration at `0x06015460` (a second pointer at `0x0604326c` covers the 192×144 callback when a small clip is authored). It requires the original pointer `0x06042480` and exact bytes at the registration call, callback entry, fresh-frame branch, DMA loop and DMA configuration literals. The pack build also checks the disc identity and executable hash. SDK startup purges the master SH-2 cache after installation. The trampoline in `movie_hook.S` forwards the original arguments, preserves PR and the original return value, and calls the native callback once per invocation.

## Interrupt context

`0x06015460` stores the registered pointer at `gbr+20`. The system VBlank-in handler at `0x06017354` calls it (`jsr @r0`) right after it starts an SCU DMA at `0x25fe0040` and resets its per-frame `gbr` counters. The hook therefore runs inside an interrupt, once per VBlank. The native work for a fresh frame (15 per second) is large already: 176 row transfers on SCU level 0, and anything the hook adds delays the rest of that handler, which includes the ADP stream feed.

## Banned: SCU DMA from cartridge memory, CPU writes to VDP2 VRAM

Two earlier designs are ruled out and the runtime must not return to either.

- **CPU-writing VDP2 VRAM** (`english-draft-01`, SHA-256 `52ab869b...`): every caption pixel was a 32-bit CPU store into VRAM from the interrupt. VDP2 VRAM CPU access is throttled during active display, so the handler overran. User report on SAROO: audio stutter/echo and subtitle flicker.
- **SCU level-0 indirect DMA whose table and pixel cache live in cartridge memory at `0x028xxxxx`** (`english-draft-02`, `english-draft-03`): on 2026-11-07 a real Saturn with SAROO hard-hung at the first caption of `4007.CPK`. The screen stayed on the title frame, one second of audio looped, and the reset button was dead (consistent with a bus lock). The headless emulator does not model this, and all its checks passed. Do not program SCU DMA with a cartridge-memory source or table.

The hook now writes no SCU register and no VDP2 address. The only SCU access is a read of the status register `0x25fe007c`.

## Mechanism: paint into the source buffer, restore after the native transfer

The native service at `0x06043294` sets the byte at `0x06079924` when a frame is ready; the decoded 32-bit frame is then complete in work RAM at `0x06089000` (320x176, row stride `0x500`) or `0x060a5000` (192x144, stride `0x300`). The native callback clears the flag and SCU-DMAs it row by row to VDP2 `0x25e00000` (destination stride `0x800`). The Cinepak decoder runs in the main loop after the callback, and delta frames keep unchanged 4x4 blocks, so any pixel left modified in the source buffer persists on screen until a keyframe (up to about 10 s apart). A restore is therefore mandatory.

`eva_frame_before` (every call): restore any outstanding save (guard, counted in `eva_orphan_restores`); one byte read of the fresh flag, return if clear. For a fresh frame: ten word reads (identity), one tick read, a linear `subtitle_row` scan. If a caption covers the tick:

1. **Layout once per text change.** If the row's text pointer (or width) differs from the prepared one, `eva_prepare_caption` looks up the glyph pointers, measures each line and records the boxed regions in the static `cap` struct (`eva_render_count` counts these). The diagnostic builds its single 160x20 region by hand.
2. **Save.** `eva_saved = 1`, then `eva_save_regions` copies the original source words under each box (16 rows each, `count` words per row, regions in order, row-major) into the save window in high work RAM at `0x06080000` (`EVA_SAVE_BASE`, `EVA_SAVE_WORDS` 8,192 words = 32 KB). The footprint of a caption is the sum over its lines of 16 rows x (line pixel width + 4) words; one over 8,192 is not painted (`eva_budget_skip`) and `build.py` rejects such a CSV row.
3. **Paint into work RAM.** `eva_paint_caption` fills each box with `0x80000000` and sets glyph pixels `0x80ffffff`, decoding glyph bytes straight from the font. Glyph pixels are clipped to the box so the saved rectangle covers every write. The `4013` diagnostic paints through `eva_caption_frame`. `eva_saved = 2`, return token 1.

The native callback then DMAs the composited frame to VRAM unchanged, so the caption rides along.

`eva_frame_after` (only when `eva_saved` is set):

4. **Do not wait for the transfer.** If the game cleared the fresh flag, `frame_after` sets `restore_pending = 1` first, then tries a short poll (`eva_idle_polls`, 8 reads of `0x25fe007c`, mask `0x00010030`, the busy mask the game's helper at `0x06010650` uses). If level 0 is already idle it restores at once (`eva_fast_restores`); if the poll runs out, `eva_dma_timeouts` counts a deferred frame and `frame_after` returns. If the flag is still set the game consumed nothing and the restore runs at once (`eva_orphan_restores`).
5. **Restore** (`eva_saved = 3`, `eva_restore_regions`, zero the window words used, `eva_saved = 0`, `eva_restore_count++`), by whichever of these takes the restore lock first: the fast path, the SCU DMA0-end handler (next section), or, as a last resort, `frame_before` of the next VBlank (`eva_orphan_restores`).

Movie identity is cached per callback (`cache_large`, `cache_small`). The cached words are the ones `movie_cue()` validates and that can differ between clips: the handle, its context pointer, context `+0x38`, `+0x0c`, `+0x10`, `+0x140`, and FILM header words 1, 14, 15 and 17. A mismatch, or a native tick lower than the previous fresh frame's, runs the full `movie_cue()` once (including the 192-wide FNV hash). `eva_identity_checks` counts those.

The save, fill and glyph loops use sequential 32-bit loads and stores; reads of the font are cartridge-memory reads but no 320-wide pre-rendered cache is read per frame.

### Why `frame_after` no longer waits (hardware result, 2026-11-08)

`english-draft-06` waited in `frame_after` until SCU level 0 went idle (up to 4,096 reads). On a real Saturn with SAROO the captions were visible and clean and the hang was gone, but in the movie after name entry the audio stuttered and echoed and the picture finished about 10 s after the audio (fine for roughly the first minute, before captions load). The diagnosis taken as the design basis: in the headless emulator the whole 176-row transfer is over in about 76 microseconds, so the wait is free there, but on hardware it takes milliseconds, and the hook sat inside the VBlank-in interrupt for all of it on every movie frame, starving the sound driver service and the main-loop decoder. That the captions were clean shows the condition "level 0 idle means the caption rows have been read" is right; only the waiting was wrong. This diagnosis is the coordinator's reading of the code and hardware result; it has not been measured on hardware.

### Interrupt-driven restore (SCU DMA0-end, vector 0x4B)

Static facts from `0000.PRG` (disassembly at vma `0x06004000`):
- DMA0-end is SCU IMS/IST bit 11 (`0x0800`), SH-2 vector `0x4B` (75). The game leaves bit 11 unmasked: IMS changes only through the BIOS call `0x06000344` at `0x06004624` (r4 `0x0080`, r5 0, every VBlank), `0x060464f4` (`0xf7ff`, 0) and `0x0605c97a` (`0xf17c`, 0), all of which only clear bits. The hook never writes IMS or IST.
- VBR is never set by the game. Handlers are installed through the BIOS function pointer at `0x06000300` (r4 vector, r5 handler) inside `0x06017548` (called once from `0x0605c96c`). Vector `0x4B` is installed twice, a game bug: `0x06017248` (pool word `0x06017944`, call at `0x06017590`), then `0x0601725a` (pool word `0x06017948`, call at `0x06017598`). The second wins. `0x0601725a` saves r0 and gbr, does `or.b #6` on `0x060ffcbc`, restores, and ends in `rts` (the BIOS wrapper does the `rte`).
- It fires for every level-0 transfer end: up to 176 times per movie frame, and for non-movie users (`0x06010650`, `0x0601082c`). The movie callback runs with SR I-mask 0, so the interrupt can nest inside the native row loop and inside `frame_after`.

Install method: `eva_install` patches the pool word `0x06017948` (expected `0x0601725a`) with `eva_dma0_end_hook` through `roo_patch_bytes`, after checking the two BIOS register calls (`0x06017590`, `0x06017598`) and the first nine instructions of `0x0601725a`. `roo_main` runs from the game's entry trampoline (`sdk/src/start.S` restores the entry, calls `roo_main`, purges the cache and jumps to the game), so it executes before `0x0605c96c` registers anything and the pool word is still unread; the existing callback-pointer patches rely on the same ordering. No BIOS table was dumped or written and `0x06000300` is not called by the hook.

Handler (`movie_hook.S`, `_eva_dma0_end_hook`): saves pr, mach, macl and r0-r7, calls C `eva_dma0_irq`, calls the original `0x0601725a` (so `0x060ffcbc |= 6` still happens), restores and returns with `rts`. The C part counts `eva_irq_calls`, exits at once if `restore_pending` is 0, counts `eva_irq_idle_misses` if DSTA still shows level 0 busy, and otherwise takes the lock and restores (`eva_irq_restores`; `eva_last_frt_irq`, `eva_max_frt_irq` time it).

Protocol: `frame_after` sets `restore_pending = 1` before its poll, so an end interrupt that lands between the native callback's last kick and the poll still finds work. Any restorer takes `restore_lock`, a flag tested and set with interrupts masked inside one asm block (not `tas.b`, which would issue locked bus cycles to cartridge-memory `.bss` after the 2026-11-07 hang; an `ldc` to SR also reloads T, so the whole test-and-set stays inside the asm). The restore only runs when `eva_saved == 2`, so it is idempotent. `frame_before` sees an outstanding save only if nothing restored it; it restores (counted in `eva_orphan_restores`) and skips the frame if a restore is in progress. If that last-resort path ever runs on hardware, the decoder may already have decoded over the caption pixels.

Why vector 0x4B never ran in the emulator (investigated 2026-11-08, draft-07 build, 4007 at 52 s and the 4013 diagnostic):
- (b) The install took. The BIOS function behind the pointer at `0x06000300` is `0x06000794`: it shifts r4 left by 2 and stores r5 at `0x06000900 + 4 * r4`. The slot for vector `0x4B` is `0x06000a2c`. In a no-pack control dump it holds `0x0601725a`; in the draft-07 pack dump it holds `0x02800d34`, our `eva_dma0_end_hook`, and the pool word `0x06017948` holds the same. The hardware vector `0x4B` entry (`0x0600012c`) points at the RAM stub `0x0600087c`, which pushes r0, loads 75 and branches to the common dispatcher at `0x060008f4`; the dispatcher saves r0-r7, pr and gbr, writes IMS from the shadow word at `0x06000348` ORed with a per-vector mask from the table at `0x06000980`, loads SR from the same table, and calls the slot with `jsr`.
- (a) The emulator never entered any handler for this vector. The original handler `0x0601725a` does `or.b #6` on `0x060ffcbc`. In every no-pack control dump (20, 50, 80, 95, 150 and 180 s and the 4007 and 4001 checkpoints) that byte reads `0x08`, never `0x0e` or any value with bits 1 or 2 set, and the same holds in the pack dumps; the neighbouring bytes read `0x04` (`0x060ffcbb`) and `0x04` (`0x060ffcbd`), and `0x060ffcbb` reads `0x10` in the 150 s and 180 s states. The byte is channel 1's state flag (`0x0601082c` indexes `0x060ffcbb` by channel), which the movie does not otherwise write, so a set bit would show the handler ran. Our own handler counted entries before the pending check in draft-07: `eva_irq_calls` stayed 0 across about 200 level-0 transfer ends per run. So this is not a broken install; the emulator, as driven here, does not deliver the level-0 DMA-end interrupt to the CPU.
- Why not, partly. In the 4013 diagnostic at `frame_after` the CPU read IMS `0x0` and IST `0x2807` (bit 11, the DMA0 end, pending; bits 0, 1, 2 and 13 also set) with SR I-mask 0, so the end is flagged and nothing masks it. The emulator's SCU (`scu.inc` in saroo-macos mednafen) selects one pending interrupt at a time only when its `ILevel` is 0 and clears `ILevel` at the CPU's vector fetch; the bit staying pending suggests an earlier selected level was never fetched. That was not traced further. The interrupt is also inside the BIOS dispatcher's window for the VBlank-in handler (table entry for `0x40`: SR `0xf0`, IMS mask `0xffff`) until the game lowers them, which it does before the callback (SR I-mask 0, IMS 0 as read), so the nesting premise held when read.

Emulator limits: in the headless backend the level-0 transfer is idle at the first poll, so the normal build restores through the fast path (`eva_fast_restores` equals draws) and `eva_irq_calls` stays 0. The `--irq-only` build (`eva_idle_polls = 0`) restores only through `frame_before` (`eva_orphan_restores`), and with the fallback below it paints twice and then latches the movie off (`eva_irq_absent` 1). So the interrupt path has not been exercised by any test here; its entry, register save, chaining and lock are untested code.

Graceful fallback (draft-08): in `frame_before`'s orphan path, `movie_orphans` counts orphan restores in the current movie (reset at each identity change). On the second one, if `eva_irq_restores` is still 0, captions are latched off for that movie (`window_off`, counted in `eva_irq_absent`), so the hook never keeps restoring over frames the decoder may already have updated. The handler's fast exit (the 176-per-frame entries) now reads `restore_pending` and returns without any store; `eva_irq_calls` counts entries while a restore is pending.

### Save window: high work RAM 0x06080000..0x06088000

History. The save buffer first lived in BLOB `.bss` (cartridge memory, `english-draft-04`): in the emulator those stores made the movie play 9 to 13 samples behind the no-pack control while a caption showed (isolated by experiment builds: no save, no lag; save without paint, lag; restore reads only, no lag; buffer in work RAM, no lag). It then moved to low RAM `0x002e0000` with canaries (`english-draft-05`), which was rejected: after Start/A presses to get past the opening, the game fills low RAM `0x002b0000-0x002fefff` (dumps in `build/evangelion/verify/lowram/`, controls at 150 s and 180 s; the 20 to 95 s dumps were zero there), and it also wrote bytes into the SGL tail `0x060ef518-0x060ff757`. Canaries cannot make that safe.

Choice. `0x06080000..0x06088000` (8,192 words): no literal-pool or data-word reference to `0x0607d000-0x06087fff` exists anywhere in `0000.PRG`, and the window was all zero in all 124 earlier high-RAM dumps and in the 150 s and 180 s pressed-run dumps. `0x06088000` is a movie-owned 4 KB buffer passed to `0x0605695c` (at `0x060427e8`, `0x06043150`, `0x060436bc`) and is never touched; the Cinepak source buffers start at `0x06089000`. This is static evidence plus dumps, not proof the game never uses the window.

Lifetime. The save lives only inside one callback: `before` saves and paints, the native callback DMAs, `after` restores. No persistence is needed.

Zero invariant. The window reads all zero whenever the hook is not inside a callback. Enforcement:
- After every restore the hook zeroes exactly the words it used (`saved.words`).
- Before saving on a fresh frame it reads a sparse sample of the words it will use (first, last, every 256th). A non-zero word skips this frame, counts `eva_window_busy`, and latches the window off for the current movie. The latch clears on the next identity change.
- At each identity change (new movie, or tick regression) it scans all 8,192 words once; any non-zero word latches the movie off and counts `eva_window_busy`.
- There are no canaries. If the game writes into the window between callbacks the hook stops painting for that movie rather than trusting it; a game write the sparse sample misses would still be overwritten, and the restore zeroing would erase that game data.

### Hardware result: cartridge-bus traffic is the stutter (2026-11-08, user-observed)

Unpatched game clean, `english-noop-01` clean, `exp-cartread-01` (24 KB of uncached cartridge reads per fresh frame, no writes, nothing painted) made the opening stutter and echo immediately. So per-frame cartridge-bus traffic (SAROO contention, which the emulator does not model) is the cause, not the hook's CPU cost (0.7 %) and not the painting itself. Draft-09 moves everything on the per-frame path out of cartridge memory.

## Hot image (draft-09): nothing on the movie path touches cartridge memory

Layout of the 32 KB of high work RAM the game never writes (`0x06080000..0x06088000`, `subtitles.h`):

| Range | Size | Contents |
|---|---|---|
| `0x06080000..0x06082000` HOT | 8 KB | hot code + literal pools + trampolines (`hot.elf` text+rodata), then the zeroed hot .bss: counters, `eva_cfg`, `cap`/`saved`/identity caches, the 16-row window of the current movie's cue rows (16 x 68 B), glyph cache (1024 B), telemetry buffer |
| `0x06082000..0x06088000` SAVE | 24 KB, 6144 words | packed original pixels, all zero outside a callback |

`build.py` compiles `hook.c`, `subtitles.c`, `movie_hook.S` (plus `caption.c` for the diagnostic, `telemetry.c` for the readout) into `hot.elf` with `runtime/hot.ld` (text, rodata, data and bss all inside HOT, `ASSERT` on the end), extracts `hot.bin` with objcopy, and writes `hot_symbols.h` / `hot_image.c`: the image as a const byte array in the cartridge BLOB plus the entry points and the addresses of `eva_cfg`, `eva_frt_tcr`, `eva_hot_sum`. `eva_install` (cartridge, runs once at boot) validates the game's code exactly as before, zeroes the whole 32 KB, copies the image, reads it back, fills `eva_cfg` (pointers to the cartridge font, movie list and cue table, `idle_polls`), stores the checksum of text+rodata, reads TCR, purges the cache, and only then patches the game's callback literals and the DMA0-end pool word to the WRAM entry points. The game never enters cartridge code on the movie path.

The hot code contains no cartridge address. `build.py` rejects a hot image whose disassembly loads any literal in `0x02000000..0x03ffffff` or `0x22000000..0x23ffffff`, whose symbols lie there, or that has an undefined symbol. The cartridge inputs are read through the pointers in `eva_cfg`.

Residual cartridge reads, all data, none per frame:
- install, once at boot: validation, image copy, `eva_cfg`.
- `movie_cue` (identity change, once per movie): the `eva_movies` list through `eva_cfg.movies`.
- `load_window` (rolling row window, draft-10): copies up to 16 rows of the current movie's cue-table rows into HOT. It runs when the movie is identified (including a rewind, which is a tick regression and so an identity change) and again, at most once per 16 captions, when the tick passes the end of the last row of a full window and the movie has more rows (`eva_window_reloads` counts these mid-movie reloads). It binary-searches the movie's row range (`first_row`, `row_count` from the `eva_movies` entry, about log2(rows) one-word probes) for the first row whose end is after the tick, then copies the next 16 rows (68 bytes each). It never scans the whole table. The table is grouped per movie and sorted by start; `build.py` emits `first_row` and `row_count` per movie. A range outside the table, or a row whose cue differs from the movie's, shows no captions and counts in `eva_row_overflow`.
- `glyph` / `prepare_line` (once per caption change, a few seconds apart): binary search of the font index (about 10 probes per glyph) and a copy of each glyph bitmap (about 17 bytes average) into the HOT glyph cache. Painting then reads only work RAM. A caption of 36 glyphs touches a few KB of cartridge, an upper bound of about 7 KB counting whole cache lines.

`hot.cart-readers.txt` (written by `build.py` next to `hot.elf`) lists the hot functions that load the address of `eva_cfg`: `timed_before` (with `movie_cue` and `load_rows` inlined: the movie list and the cue table), `prepare_line` (with `glyph` inlined: the font) and `timed_after` (which reads only `eva_cfg.idle_polls`, a work-RAM value).

Integrity: the "window all zero" checks now cover the SAVE region only (full scan at identity change, sparse check before each save, per-restore zeroing). The HOT code is checksummed (rotate-xor over text+rodata) at install and re-verified at every identity change; a mismatch increments `eva_hot_corrupt` and latches captions off for that movie (it cannot undo a corrupted instruction already executing). The checksum cannot detect the game zeroing the region while the hot code is running, which would be fatal because the callback literals point into it; the headless runs compare the dumped HOT region with `hot.bin` at every checkpoint.

Per-caption budgets are checked by `build.py`: every row's save footprint at most 6144 words, text at most 59 bytes, any number of rows per movie (rolling 16-row window), glyph bytes per caption at most 1024, and the worst-case telemetry templates (below).

### Telemetry readout (draft-09 layout)

Fields are clamped so the widest text fits 6144 words: T/C second 99; B, A, MB, MA, S, F, I, O 9999; Q, MQ, W, X, K 999; H 99999. Layout C gained `K<hot checksum failures>`.

## Timing counters

The hook reads the master SH-2 free-running timer (FRC, `0xFFFFFE12` high byte then `0xFFFFFE13` low byte) at entry and exit of `before` (fresh frames only) and of `after` (only when a save is outstanding), and stores 16-bit wrap-safe deltas in `eva_last_frt_before` and `eva_last_frt_after`; `eva_max_frt` is the largest single delta. It never writes FRT registers. `eva_frt_tcr` holds TCR (`0xFFFFFE16`) read once at install. The count rate is phi divided by 8, 32 or 128 for TCR CKS 0, 1, 2 (`phi/8` at CKS 0, which is the Saturn default and what the headless run reports). The master clock is 26.8741 MHz in the 320-wide modes and 28.6364 MHz in the 352-wide modes (NTSC), so `phi/8` is 0.298 or 0.279 microseconds per tick. If the game changes TCR after install the conversion is invalid. The delta excludes the trampoline and the native callback. In the emulator it measures emulated SH-2 cycles; it is not a hardware measurement.

### Telemetry build (`build.py --subtitles ... --telemetry`)

`runtime/telemetry.c` is compiled only with `--telemetry`; without it `eva_telemetry_buffer` and `eva_telemetry_refresh` are weak undefined symbols, `frame_caption` falls through to the CSV row and the generated code is behaviourally the normal hook (the verifiers' counters match, see README). With it, the caption box shows live counters in place of lyrics: once per 600 movie ticks (about 1 s) `eva_telemetry_refresh()` formats a new ASCII string and bumps `eva_telemetry_gen`, and `frame_before` re-prepares the caption when that generation changes.

Formatting runs at the top of `timed_before`, before the FRC start stamp, so it is excluded from `eva_last_frt_before` and `eva_max_frt_before`; the re-prepare (glyph layout) and the paint do fall inside the timed region, which is the real cost of a caption change and is included.

Per-movie counters (reset in `cached_cue` when a movie is identified, so a second movie starts from zero): `eva_max_frt_before`, `eva_max_frt_after`, `eva_max_frt_irq` (separate maxima; `eva_max_frt` stays the overall maximum for the session), `eva_frt_total` (32-bit sum of all before, after and irq deltas in this movie; the nested DMA0-end handler adds to it without a lock, so a simultaneous update can lose one delta) and `eva_hook_calls_movie`. Deltas are `(now - start) & 0xffff`.

FRC caveat: the game's VBlank handler contains an FRT delay loop, so the game may reset or rewrite FRC. A delta taken inside the hook is valid unless such a reset lands between its two reads (it then shows up as a large wrapped value, clamped on screen at 65535). The maxima are therefore upper bounds that can contain such an outlier, not proof of hook cost.

### Hardware telemetry result (2026-11-08, from user photos of `telemetry-01`, 4001; not listened to)

On a real Saturn: B about 1320-1340 ticks, A about 511-527, Q 0, MB 2458, MA 766, MQ 0. S was 569 at T26 and 2142 at T88, linear (about 0.7 % CPU), with no change around 37 s. Layout C: every restore was a fast restore (F231 at C3 up to F730 at C45), I0 O0 W0 X0, H2693 at C45. So the hook's runtime cost is not the cause of the stutter, and on hardware the restore always lands on the fast path (the DMA0-end interrupt path never ran). The emulator baseline was B1055-1073, A432, MB2075, MA663 (hardware is about 25 % higher on B, 20 % on A, 18 % on MB and 15 % on MA). Numbers were read from photographs by the user, not logged by a tool.

### No-op build (`build.py ... --noop`; draft-08 era, option removed with draft-09)

`--noop` writes `eva_idle_polls = 0xffffffff` (the data layout is unchanged); `EVA_NOOP` in hook.c tests it. `eva_install` patches exactly as in a normal build. `eva_frame_before`/`eva_small_before` do `++eva_hook_calls` and return 0; `eva_frame_after`/`eva_small_after` and `eva_dma0_irq` return at once, so there are no FRT reads, window accesses or SCU status reads. Verified headless with `runtime/verify_noop.py`.

### Cartridge-read experiment (`build.py ... --cartread KB`; draft-08 era, option removed with draft-09)

Hardware: unpatched game clean at 37 s, `english-noop-01` clean, draft-08 stutters (user, 2026-11-08). `--cartread KB` is the no-op build plus one thing: in `eva_frame_before`/`eva_small_before`, when the fresh-frame flag is 1, `cart_read()` reads KB kilobytes as 32-bit loads through the uncached mirror `0x22800000` (wrapping inside the first 16 KB of the BLOB image), discards the values, and stores their sum once to `eva_cartread_sum`. `eva_idle_polls` is `0xc0000000 | words` (plain `--noop` stays `0xffffffff`, no reads). The gate is the fresh flag only, so every movie, not only the pack's, takes the reads. `exp-cartread-01` is 24 KB per fresh frame, `exp-cartread-02` is 96 KB. Verified with `runtime/verify_noop.py --cartread-words N` (the dumped sum equals the host sum of the dumped image).

## Verification fields

BLOB symbols: `eva_hook_calls`, `eva_fresh_frames`, `eva_matching_frames`, `eva_drawn_frames` (frames painted), `eva_dma_timeouts`, `eva_last_tick`, `eva_last_draw_tick`, `eva_last_pixel_addr` (source buffer painted), `eva_render_count` (caption prepares), `eva_box_rows` (rows saved/painted by the last draw), `eva_identity_checks`, `eva_saved` (0 idle, 1 saving or painting, 2 painted, 3 restoring), `eva_restore_count`, `eva_orphan_restores`, `eva_last_frt_before`, `eva_last_frt_after`, `eva_max_frt`, `eva_frt_tcr`, `eva_window_busy`, `eva_budget_skip`, `eva_irq_calls` (entries while pending), `eva_irq_absent`, `eva_irq_restores`, `eva_irq_idle_misses`, `eva_fast_restores`, `eva_last_frt_irq` and `eva_max_frt_irq`; the save window is read from high RAM at `0x06080000`. A dump is a clean sample only when `eva_saved == 0` and `eva_last_tick == eva_last_draw_tick`; a dump with `eva_saved == 2` is inside the callback and shows the caption in the source buffer, which is the one case where the save buffer can be compared with a control (a clean dump may already hold the next decoded frame). `verify_subtitles.py` requires one of each kind per checkpoint and skips the rest.

## Original diagnostic

Only `4013.CPK` matches the checked CPK context, buffer configuration and FILM header signature in the diagnostic build. It is enabled for native media ticks `[1200, 3000)` at 600 Hz and shows a 160 × 20 rectangle at `(80,148)`. Cadence is 40 ticks per sample, 45 samples in the window. The hook intentionally selects the registered callbacks and movie signatures; other clips can use different destinations and timebases. A physical-disc test must still check display timing and DMA behaviour, and Start, reset and movie transitions during a caption.

## Rolling window and scaling to about 240 movies / 1,300 rows (draft-10)

Hot budget: draft-10 hot image is 4,896 bytes of text+rodata and 2,820 bytes of bss, ends `0x06081e24`: **476 bytes free** of the 8 KB HOT region (draft-09: 800). The `hot.ld` ASSERT and `build.py`'s cartridge-literal check both pass.

Per-movie cost and fixed limits, reviewed for 240 movies / 1,300 rows:
- `eva_movies` entries are 28 bytes (`samples, clock, cue, width, header_key, first_row, row_count`); 240 entries are 6.7 KB of cartridge data. `movie_cue` scans them linearly (up to twice for a 192x144 clip: once to see if a candidate exists, once to match the header key), at most once per identity change (movie start, rewind, tick regression), never per frame. Per-frame identity is the ten-word cheap check, unchanged. Worst case roughly 240 x 3 compares, a few thousand cartridge reads, once per movie. A sorted index could make it logarithmic if hardware testing shows a stall at movie start; not done.
- The row table is 76 bytes per row, 1,300 rows = 99 KB; the BLOB limit is 8 MB. The row table is no longer scanned at load time.
- `eva_install` (boot, once): the cue table is validated in `install.c` itself in one linear pass. `build.py` writes each movie's rows as one contiguous block sorted by start, so the check requires the blocks to tile the table exactly (`first_row` equals the running row total, the total equals the row count) and each row to carry its movie's cue, `end > start`, `start >=` the previous row's end, and a printable NUL-terminated text of at most two lines. The shared `subtitle_table_init` in `runtime/subtitle_core.c` is no longer called: it compares every row pair, about 780,000 cartridge-read pair checks at boot for the 1,249 rows of `english-draft-10`. The shared file is unchanged and still linked. Boot time was not measured on hardware with either check.
- Other limits: `EVA_ROW_TEXT` 60 bytes per caption, 1,024 glyph bytes and 6,144 SAVE words per caption (checked per row by `build.py`), unchanged. The movie-cue name check in `subtitle_core` is layout 2 only and not used here.
- `eva_row_overflow` no longer means "more than 16 rows"; see `load_window` above.

## Draft-11: fewer cartridge reads while a clip streams

Reason: on hardware, `english-draft-10` brought back a rare audio echo in long dialogs (my own test, 2026-11-09). The cause was not isolated. Draft-11 reduces every cartridge read that happens while a clip streams to less than what the hardware-clean draft-09 did at the same event. Sections above that describe the glyph cache, `eva_cfg.font`, 68-byte hot rows and the linear movie scan describe draft-09 and draft-10.

| Event | draft-09 / draft-10 cartridge read | draft-11 cartridge read |
|---|---|---|
| Clip start, identification | linear scan of the movie list (6 entries in draft-09, 171 in draft-10, 28 bytes each, two passes for 192x144) | 320-wide: scan of the leading 320-wide entries (3 in this pack). 192-wide: binary search by `header_key`, about 8 probes of one word, then one entry |
| Clip start, rows | binary search plus up to 16 rows of 68 bytes | binary search plus `{cue, start, end}` (12 bytes) of up to 64 rows |
| Caption change | font index binary search and bitmap copy for every glyph, roughly 1 KB or more | the row's text only, up to its NUL, at most 59 bytes |
| Window roll | every 16 captions, up to 16 rows of 68 bytes | every 64 captions, 12 bytes per row. No movie in this pack has more than 40 rows, so it never happens |
| Per frame | none | none |

How:

- **Font in the hot image.** `build.py` (`hot_font_source`) writes `hot_font.c` into the build directory: `eva_font_offset[95]` and `eva_font_glyphs[]` for printable ASCII 32 to 126, taken from `runtime/font_latin.h` (190 + 1,320 bytes). It is linked into the hot image as read-only data, so it is covered by the hot checksum. `glyph()` in `subtitles.c` is a table lookup. The glyph cache, `EVA_GLYPH_CACHE`, `eva_cfg.font` and `font.c` are gone. `eva_glyph_overflow` is kept for the verifiers and is always 0. The font no longer ships in the cartridge BLOB.
- **Time-only row window.** `hot_rows` holds `{start, end}` for `EVA_HOT_ROWS` = 64 rows. `frame_caption` copies the text of the row that starts into the single `row_text` buffer; `text_row` remembers which table row is there, so the read happens once per caption.
- **Sorted movie list.** `build.py` orders the movie entries 320-wide first, then 192-wide by `header_key`, and writes the rows in the same order. `eva_cfg.large_count` gives the split. `eva_install` rejects a list that is not in this order. Equal keys with different sample counts or clocks are stepped over after the search. For an unmatched 192x144 clip the FILM header hash is now always computed (work RAM only); before, it was skipped when no entry shared the sample count and clock.
- **Telemetry build.** Its readout code needs the room, so `build.py --telemetry` compiles the hot sources with `-DEVA_HOT_ROWS=24u` (76 bytes free). The subtitle build has 536 bytes free.

Not changed: the per-frame path, the save and restore mechanism, the SAVE region, the boot-time linear table check. `hot.cart-readers.txt` lists the functions that load the address of `eva_cfg`; `timed_after` is there for `idle_polls`, which is work RAM.

