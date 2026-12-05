# Runtime static checkpoint — GS-9169 V1.004 disc 1

2026-11-05. Original local Rev A disc only. No English patch used. No emulator run, screenshot, hardware test, or verified live hook. Local game executable and disassembly remain in ignored `build/sakura-wars-2/runtime/`.

## Reproduce

From the repository root:

```sh
python3 games/sakura-wars-2/research/runtime/probe_runtime.py 'build/sakura-wars-2/disc1/Sakura Taisen 2 - Kimi, Shinitamou Koto Nakare (Japan) (Disc 1) (Rev A).cue'
```

This was run successfully. The probe reads the IP first-read address, checks the entry jump, hashes the executable, asserts candidate instruction bytes, and checks a concrete scenario bank structure. `disc1-static.json` is its metadata output. It intentionally rejects a different bank structure; it is not an all-revision adapter.

Disassembly used the installed `/path/to/saroo-macos/toolchain/sh-elf/bin/sh-elf-objdump -D -b binary -m sh2 --adjust-vma=0x06005000` against the locally extracted `SAKURA.BIN`. The base is established by IP offset `0xf0`, not borrowed from another game.

## Static facts and implications

* `SAKURA.BIN` is 549,968 bytes, loaded at `0x06005000`; its entry jumps to `0x06005030`. Startup clears BSS `[0x0608b450,0x060a9224)` and separately `[0x06003000,0x06004000)`. Translation code/data must not occupy those ranges.
* Routine `0x06008368` preserves filename from `r4`, size/request parameter from `r5`, destination from `r6`. It resolves the filename through calls at `0x0605b304` and `0x060707b0`, calculates a sector-rounded request, invokes `0x060711a4`, calls `0x06071108` to compare progress with a target, invokes the game's error path if insufficient, and calls `0x06070914` before returning. `GFS_SBL Version 2.14 1997-04-11` is embedded in the same executable. Function names such as GFS open/read/close are inferred from control flow and linked-library marker, not recovered symbols.
* `0x0600d2c4` is a cache wrapper: resolved file identity is compared with the long at `0x0608b570`. On a mismatch it invokes `0x06008368` and writes the new identity at `0x0600d2fc`. Hooking only this wrapper misses uncached reads and repeated same-file calls. A load-completion hook must retain original return/error semantics and caller register state.
* One concrete call at `0x0600caaa` passes `ETCPRG.BIN`, `r5=0x80000`, `r6=0x00204000` to that wrapper, then calls `0x00204008`. TITLE.BIN is also loaded into this low-RAM overlay area. External-program hooks need per-load checks, not a one-time startup patch.
* A self-reload path at `0x0600a468` passes `SAKURA.BIN`, `r5=0xc0000`, `r6=0x00204000` to the filename reader. Its continuation at `0x0600a4ac` prepares a call through `0x06003800` with source `0x00204000`, destination `0x06005000`, count `0x30000`, continuation `0x06005010`. This is evidence of code-replacement lifecycle; the copier's complete semantics and trigger have not been traced. Persistent startup hooks therefore require reload observation/reinstallation.
* `SAKURA1/SK0101.BIN` has six BE32 section offsets. Its section at `0x6754` begins with count 817 and offsets; section `0x7418` begins with small BE16 glyph indices and includes `0xfffe`/`0xffff`. These are not Shift-JIS or plain ASCII. Their line/end interpretation and later bitmap sections are candidates pending the interpreter/renderer trace. Native English needs text-bank and font/glyph integration; a string substitution cannot simply assume ASCII support.

## Purchase assessment and next bounded experiment

These facts support a GO purchase assessment as a translation-development project under the same reasonable-feasibility standard used for Evangelion. They do not establish a working English runtime. The initial hold assessment applied the stronger implementation-validation threshold to a feasibility question; see the game README for the corrected purchase judgment. A file-completion boundary exists statically, yet the dialogue renderer, bank ownership, glyph-cell geometry, choice timers, and physical-disc pack session across disc changes remain unproved. No known blocker such as mandatory full-disc replacement has been established; absence of a blocker is not validation.

Next experiment: boot this exact disc in the instrumented emulator without screenshots; log calls/returns for `0x06008368`, filename, `r5/r6`, file identity, and hash of the destination. Trap writes to the first scenario bank and trace the consumer of its six section pointers. Once the actual glyph fetch and draw routine is established, replace just one message with an equal-footprint English glyph-index sequence and a private small Latin atlas, preserving all control tokens and timer state. Require expected bytes on every code overlay and compare rendering-command/VRAM writes, input progression, voice association, and reload behavior. This must precede claiming an `.eng` works on physical discs. Firmware changes are not implemented by this investigation.
