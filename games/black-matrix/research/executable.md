# Black/Matrix executable investigation

Evidence date: 2026-11-05. This file records static instruction inspection of the original Japanese release. No existing translation patch was used. The addresses below apply only to the SHA-256 in `executable-findings.json`; none is a runtime-proven safe hook.

`1ST.BIN` is 637,960 bytes at FAD 174, loaded at `0x06008400`. The IP identifies `T-20113G V1.000`, date `19980629`. Startup sets SP to `0x06001ffc` and jumps to `0x0600842c`. The executable contains the library identification `GFS_SBL Version 2.12 1996-12-04`. Do not apply these addresses to the rerelease without separately comparing it.

## Native archive loading

The initialization function at `0x0603e1d0` builds twelve 16-byte descriptors at `0x0608aa40`. Each descriptor ultimately holds a GFS handle at +0, member sector offset at +4, sector count at +8, and a destination pointer at +12. The category order is SYSTEM, SCENARIO, PARAMETA, SOUND, MAP, FACE, GRAPHIC, CHAR, EVENT, MINIGAME, PCM1, PCM2. These are native `.DAT` files, not reconstructed hacked files.

Initialization calls `0x0603e330` with a temporary three-word record containing filename, header-sector count and header destination. It finds a file through `0x0606b558`, opens it through `0x0606b6f6`, then calls `0x0606bad0` with the header-sector count and byte count (`sectors << 11`). It retries and checks the byte-count result. The inferred GFS names need independent library-symbol or runtime confirmation; the call addresses and argument construction are directly visible.

The headers are read to uncached low-RAM aliases:

| Category | Header destination | Header sectors |
|---|---:|---:|
| SYSTEM | `0x20220000` | 1 |
| SCENARIO | `0x20220800` | 1 |
| PARAMETA | `0x20221000` | 1 |
| SOUND | `0x20221800` | 1 |
| MAP | `0x20222000` | 2 |
| FACE | `0x20223000` | 1 |
| GRAPHIC | `0x20223800` | 1 |
| CHAR | `0x20224000` | 2 |
| EVENT | `0x20225000` | 1 |
| MINIGAME | `0x20225800` | 1 |
| PCM1 | `0x20226000` | 5 |
| PCM2 | `0x20228800` | 6 |

At `0x0603e75e`, r4 selects category and r5 selects member. Header +8 contains a BE16 member count. Member i's BE16 sector offset and sector count are at +16+4*i and +18+4*i. Invalid category/index returns -1; valid selection copies the values to descriptor +4/+8 and returns zero. Category `0x50` is a combined PCM selector: indices below `0x08c1` use PCM1, higher indices use PCM2 with the threshold subtracted.

`0x0603e3dc` is the polled load state machine, with r4 category, r5 member, r6 destination. It keeps its state at `0x0608ab00` and retry/progress state at `0x0608ab04`, so it must not be assumed reentrant. State 0 validates/selects the member and stores r6 at descriptor +12. State 1 performs GFS seek/read work, passing descriptor +4 as the sector position, then descriptor +8 as sector count and the saved pointer as destination. State 2 polls completion, resets state to zero on success, and handles retry/error paths. The return is the current state, with zero meaning the operation has finished. `0x0603e574` repeatedly calls this function with the same three arguments until it returns zero. This is a synchronous wrapper around the same core used by callers that poll across frames; a patch of only the wrapper misses the polled path.

The inspected path transfers whole stored sectors into caller-owned destinations. It does not show decompression between archive read and destination completion. This observation does not prove all native assets are uncompressed. Archive magic or an apparent name such as CMP does not establish a compression algorithm.

## Scenario VM and message lifetime

The initial scenario member is loaded by `0x060085a0..0x060085aa`: r4=1, r5 is read from `0x0607b3a0`, r6=`0x20204000`, through the synchronous loader. `0x06062c9c` initializes the VM cursor at `0x0607e0ec` to `0x20204010`, skipping the 16-byte member header. `0x06062cf6` dispatches byte opcodes through the pointer table at `0x0607b008`; the opcode is stored at `0x06097cf8`. Byte and BE16 operand readers are at `0x06062e7a` and `0x06062e88`.

Opcode 16 is handled at `0x06063380`: it reads the next scenario-member index, then polls `0x0603e3dc` with category 1 and destination `0x20204000`. On completion it resets the cursor to `0x20204010`. The branch/return path at `0x06062e0c..0x06062e24` also reloads a saved scenario member through the blocking wrapper. These concrete reload paths make a one-time startup buffer patch insufficient for full-game support.

Opcodes 20, 21 and 22 point to `0x06063424`, `0x0606347a` and `0x060634d0`. Each reads a one-byte skip operand, adds it to the current cursor, and passes the resulting pointer in r4 plus a style/window value in r5 to `0x0604c9c8`. The initializer stores the pointer at `0x0608bfa8`, stores style at `0x0608bf34`, and resets message state. The handlers then poll message functions `0x0604cace` or `0x0604cc2e`.

`0x0604cf20` reads a BE16 token count from the message pointer into `0x0608c2c4`, advances the pointer by two, then calls `0x0604f2b0` to build glyph graphics using r4=token stream, r5=`0x25c0a000`, r6=token count. The typewriter loop at `0x0604d098` advances `0x0608bfa8` through the same 16-bit stream while maintaining line/column and timing state.

The inspected control branches establish these token classes:

- `0xf000`: advances the message row and resets column.
- `0xf1xx`: dynamic text reference indexed by the low byte into the pointer table at `0x0608bec0`; referenced strings themselves begin with a BE16 count. This path expands inserted names or other runtime text; exact meanings of each index remain unknown.
- `0xf2xx`: the low three bits are stored at `0x0608bf46`, an appearance/state field. Calling it a specific color requires visual confirmation.
- Other tokens reach glyph handling; their Japanese character mapping is not established by this executable analysis.

**Continuation hazard:** when the message finishes, each scenario handler copies the consumed pointer at `0x0608bfa8` back into VM cursor `0x0607e0ec`. Thus an initializer hook that only redirects r4 into a cartridge English string would also cause subsequent VM execution to continue from that cartridge string's end. Record and restore the original native end pointer, or keep the first experiment inside the original token allocation with its count unchanged. Embedded skip/branch relationships also need to remain intact.

## Font and rendering boundary

`0x060088ba..0x060088c2` loads SYSTEM member 5 to `0x20214000`. `0x0603eaee` uses its unsigned r5 glyph index to select `0x20214000 + 24*index`. It reads twelve BE16 row words and expands individual bits into two 32-bit words per row. That is a stored 16x12 one-bit bitmap, 24 bytes per glyph, expanded to 96 bytes of 4bpp pixels. This is stronger evidence than an inferred file size: both address arithmetic and the twelve-row loop appear in code. Visual orientation and usable glyph-ID range still need the actual font bank checked.

`0x0604f2b0` builds these expanded glyphs in work RAM at `0x260a6800` and copies batches of 64 glyphs (`0x1800` bytes) to VDP1 texture RAM, beginning at `0x25c0a000` for this message path. `0x0604d3e4..0x0604d3f6` calls `0x0604ee7e` with message sprite handle, glyph-position index and appearance state. The exact sprite-command ABI and all VRAM overlaps have not been traced. Do not reuse a movie-overlay renderer or assume this VDP1 region is free outside the native message path.

The game's native font and text APIs provide a small first experiment without replacing archive files: author a few Latin glyphs as 24-byte bitmaps; substitute a same-count native message with their IDs; let the game handle expansion, typewriter timing, windowing and continuation. The broader solution can pass English message pointers from pack memory once it also preserves the native VM continuation and native dynamic-reference semantics. A custom Latin font-base branch in `0x0603eaee` can serve reserved IDs from cartridge memory while leaving Japanese indices intact; it requires index bounds, expected instruction checks, a trampoline with correct register preservation, and runtime validation. Replacing the global source base would alter all remaining Japanese text and is unsuitable for incremental coverage.

## Reproduce and next experiment

```sh
python3 games/black-matrix/research/executable_probe.py \
  --cue 'build/black-matrix/media/Black-Matrix (Japan).cue' \
  --out games/black-matrix/research/executable-findings.json
```

The probe rejects any executable SHA mismatch, checks the IP load address and key literal/table relationships, and records function-span hashes plus candidate literal call sites. A linear disassembly can decode data as instructions, so candidate references are leads for inspection, not a verified call graph. Extracted executable and disassembly remain only in ignored `build/black-matrix/`.

The next experiment should stop a stock emulator on the first opcode 20/21/22, record original r4, BE16 token count, native end pointer, r5, current scenario member and glyph IDs. Confirm that the font RAM equals SYSTEM member 5 after loading. Before using real Saturn hooks, first replace a short same-count message in emulator RAM, using visually confirmed existing Latin glyph IDs or a bounded custom font slot, and verify text, completion, following VM opcode, replay/reload and another window style. A subsequent pack must check the exact revision and every touched code span before installing any hook; partial hook installation must fail closed. No pack build, emulator display result or physical Saturn result is claimed by this static report.

A later comparison used the parent's stock-emulator dump `build/black-matrix/newgame-stock/lowram.bin` (256 KiB at physical low RAM base `0x00200000`). All 49,152 bytes of raw SYSTEM member 5 matched RAM at `0x00214000` byte for byte; SHA-256 `a45d4e630c36325ebba8aca14686b63c81ffe11136517f2b79a11c87bea294c4`. Raw SCENARIO member 5, 2,048 bytes, also matched RAM at `0x00204000`. These comparisons demonstrate direct native stored-bank equivalence for those two observed loads. They do not prove every DAT member is uncompressed, nor validate message display or hooks. Use `--lowram-dump build/black-matrix/newgame-stock/lowram.bin` on the probe to reproduce the comparisons; the dump itself is not included in deliverables.

At that sampled state the parent reported cursor `0x202040c0` and no active message pointer. Member 5's payload is a VM command sequence, not a message string. Selecting an arbitrary count-shaped word there would be unsafe. Capture an actual `0x0604c9c8` invocation to establish the first replaceable message, its scenario member and its continuation before attempting the native text mutation.
