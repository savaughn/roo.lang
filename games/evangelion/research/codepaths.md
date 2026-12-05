# Revision-specific executable interfaces

Scope: original `GS-9051 V1.005`, `0000.PRG` SHA-256 `8ac77dc754c8bda09c1e96472cf5909902243e2376d2c9eb02dfda09137688b2`. All findings here are static instruction analysis; execution, display correctness, concurrency, cache behavior and hardware were not tested by this investigation. Companion agents own movie behavior, disc extraction and font/archive analysis.

## Reproduce

From repository root, after the disc extraction probe has populated the local ignored files:

```sh
python3 games/evangelion/research/code_probe.py \
  --prg build/evangelion/files/0000.PRG \
  --out games/evangelion/research/codepaths.json
/path/to/saroo-macos/toolchain/sh-elf/bin/sh-elf-objdump \
  -D -b binary -m sh2 -EB --adjust-vma=0x06004000 \
  build/evangelion/files/0000.PRG > build/evangelion/codepaths/main.dis
```

Both commands ran successfully on 2026-11-05. The probe asserts the exact executable hash, size and short instruction guards, checks three file-ID/size correspondences, and lists every PC-relative literal reference to the candidate synchronous loader. It does not assert code reachability merely because a word disassembles as an instruction. Linear disassembly includes considerable embedded graphics, tables and sound data and must not be treated as a function map.

## Startup and residency

The executable is 427,200 bytes (`0x684c0`), loading at `0x06004000`, ending at `0x0606c4c0`. Startup at `0x06004000` loads an indirect stack pointer through `0x06005418`, sets SR and cache state, loads GBR `0x060ffc00`, then jumps to `0x06019efc`. The jump is at `0x06004026` with `ldc r0,gbr` in its delay slot. This entry can provide a revision-checked bootstrap, but replacing it must preserve the indirect stack initialization, SR/GBR and original initialization path.

Static global references begin at and beyond the image end, e.g. `0x0606c4c0`, `0x0607253c`, `0x060753b4` and `0x060797c0`. These are game state, not spare allocation space. High RAM `0x06089000` is explicitly used for an asset bank. A free-looking gap or zero-filled snapshot is insufficient evidence for English scratch memory. Keep new resident text, hooks and font in BLOB until lifetimes are proven.

## Shared synchronous load boundary

`0x06046a84` is a strong GFS-like synchronous file-load candidate. ABI derived from the complete body, not its filename:

| Register | Meaning supported by code |
| --- | --- |
| r4 | numeric directory file ID, forwarded to open `0x0604674c` |
| r5 | offset, saved in r8 and forwarded to seek `0x06046820` |
| r6 | destination, preserved as r10 and forwarded into read |
| r7 | requested count, preserved through MACL; `-1` has special whole-file behavior |
| r0 return | read result or negative error, after close |

At `0x06046a92–96` the function opens; `0x06046aac–ab2` seeks; `0x06046af6–afe` calls read `0x06046b44`; `0x06046b02–06` closes through `0x060467f0`. It clamps to file remaining length and converts units using the handle's sector size (fallback 2048/2324). Do not implement a simplistic byte-offset shim without first confirming the actual seek/count units for each caller and the return convention. The normal callers examined pass zero offset and exact byte sizes, avoiding this unresolved offset issue.

The probe finds 41 PC-relative loader references across native UI, title/collection and game setup code. This is substantially narrower than intercepting all CD block traffic but is still a general asset boundary, not a dialogue function. The candidate has not been runtime hooked.

Directory IDs include the two ISO special entries. Three independent static call sizes match `files.json` index plus two:

| ID | Original file | Length | Destination | Call |
| --- | --- | ---: | --- | --- |
| 3 | `1000.CPK` | 95,028 (`0x17334`) | `0x06089000` | `0x06041524`, delay slot sets r4=3 |
| 21 | `2005.CPK` | 446,528 (`0x6d040`) | `0x25c0e1c0` | `0x0604029a`, delay slot sets r4=21 |
| 55 | `2039.CPK` | 8,192 (`0x2000`) | `0x25e60000` | `0x06018bd0`, delay slot sets r4=55 |

These establish a reproducible ID mapping hypothesis with exact independent size matches. A runtime trace of open requests versus file extents should verify it before using IDs as translation keys. The loader streams directly to VDP1/VDP2 memory in some callers; English source may remain in BLOB and a translated texture may be copied to the same verified destination after the original load, preserving original size/allocation unless safely redesigned.

`1000.CPK` is not thereby a movie. Its load is followed by using `0x0608f868` as a 50-byte table, copying 45 words from `0x060a02da` to SCSP-side RAM and transferring `0x10a40` bytes from `0x0608f89a` to `0x25a55000`. File extensions alone do not establish formats.

## Native ASCII interface and strict limits of that finding

There is a small native ASCII/debug path: `0x06010560` takes NUL-terminated bytes at r4 and a VDP2 name-table destination in r5. It fetches a byte, zero-extends, exits on zero, doubles the character value, writes BE16 through `mov.w r0,@r5`, advances destination by two and loops. There is no line wrapping, bounds check, Japanese mapping or proportional advance here. A control/newline byte is a tile number, not a newline command.

`0x060104cc` forms a cursor address from r4=x and r5=y. It reads a bank field through GBR using mutable selector word `0x06010500`, combines the low-byte bank with `0x25e00000`, then adds `2*x + 128*y`. Preserve caller GBR and graphics configuration. Existing call at `0x06019e52` sends r4=`0x06019d88` (an embedded CPK debug instruction), r5=cursor returned by `0x060104cc`; second and third debug rows use identical ABI. This is proof of the native ASCII convention, not a Japanese dialogue hook. The debug screen may be unreachable in normal play.

The font initializer at `0x0601553e` uses embedded 1-bit glyphs and expands them into VDP2 patterns; see the archive/font report for independently measured geometry. Do not assume this debug bank remains visible or unmodified during game movies or menus.

## Avoided false leads

The bytes at `0x0605fce8` look like a character map because they contain printable ASCII ranges. Consumer `0x06036a58` passes their values to `0x06037014`, counts truthy results over 137 entries, and compares totals to thresholds 30, 60, 85, 95, 100, etc. This is consistent with collection/progression IDs, not established text encoding. Nearby copies at `0x06036982–69c8` target `0x25f00000` and following addresses: VDP2 color RAM, not VDP1. Neither observation establishes a Japanese font.

## Concrete first experiments

1. **Native asset lifetime/ID experiment:** instrument the guarded `0x06046a84` entry and return in a game-specific roo.lang diagnostic runtime, preserve registers including MACL/MACH/PR/SR/GBR, and log only ID, offset, destination, requested length, return, caller PC and sequence into a bounded BLOB ring. Confirm ID3/21/55 against disc extents and title/menu transitions. No MCU sector substitution is involved. Trampoline placement and interrupt safety still need implementation and execution validation.
2. **First native English diagnostic:** once a known normal-play point has the original debug font bank active, call `0x060104cc` then `0x06010560` with `"ENGLISH TEST"` from resident BLOB at a bounded visible cursor. Assert the resulting name words are `2*ASCII` and the matching font/palette remain live using VRAM/CRAM dumps. This proves a native font/name-table path only. It does not prove game text replacement, subtitle lifecycle or unobscured display.
3. **First translation-bearing UI experiment:** identify one small Japanese UI label in an observed asset bank by correlating VDP1 commands with texture extents and palette ownership. Author English texture pixels independently; hook the verified bank-complete boundary and update only that texture region. Compare stock/modified command lists and VRAM extents automatically. Do not redirect the whole 446,528-byte bank merely to replace one label, and do not infer total English memory from bank size.

The missing step is a confirmed normal-play Japanese label/record consumer and its texture geometry or encoding. No native Japanese text script decoder or safe first full dialogue replacement was established in this sub-investigation. The archive agent’s diagnostic render of ID21/2005.CPK suggests title-logo artwork, so ID21 is a useful lifetime trace target but is not yet a Japanese label candidate.
