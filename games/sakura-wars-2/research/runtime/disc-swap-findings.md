# Native disc selection and reload evidence

2026-11-05, original GS-9169 V1.004 Rev A discs 1–3. This is static original-code evidence. No completed chapter-boundary save/relaunch test, physical-disc swap, or hardware result is claimed.

Run from the repository root:

```sh
python3 games/sakura-wars-2/research/runtime/disc-swap-probe.py > /tmp/sakura-disc-swap-check.json
```

The command passed against all three selected local discs. Durable metadata/guard bytes are in `disc-swap-static.json`. The probe reads source images and emits only metadata and short instruction guards. Local executable/disassembly are `build/sakura-wars-2/runtime/SAKURA.BIN`, `sakura.dis`, `ETCPRG.BIN`, and `swap-etc.dis`. The latter was generated with the installed SH-2 objdump, binary base `0x00204000`.

## Actual disc number is read from the disc

`SAKURA5.INF` begins with exactly eight bytes `SAKURA21`, `SAKURA22`, or `SAKURA23` on the corresponding disc. The remainder of these three 107-byte files is identical.

At `0x060082a4`, the executable initializes filesystem structures and invokes the GFS-like initializer at `0x0605b10c`, with a negative-result error branch. At `0x060082e2` it loads destination `r6=0x06003bc0`, filename `r4="SAKURA5.INF"`, function `r1=0x06008368`; the `jsr` at `0x060082e8` has `r5=8` in its delay slot. Thus this is a proved source-disc read, not a filename-string inference. `0x06005528` also reads these eight bytes at `0x0600561a` as part of startup continuation.

The getter `0x060053d4` loads the byte at `0x06003bc7` and returns it. Multiple callers explicitly compare that return with ASCII `0x31/0x32/0x33`. `0x06008b68` separately distinguishes an initial disc-1 path from disc-2/3 paths.

## The native game checks loaded progress against the inserted disc

Routine `0x0601f62c` copies six saved/working halfwords from `0x00200b00+0x140` into `0x00200000` through `0x0020000a`, invokes other restoration routines, calls the disc-digit getter, maps ASCII 1/2/other to numeric 1/2/3, then indexes a BE16 table at `0x0607aba0` using the halfword at `0x00200006`.

At `0x0601f6a2` the index is doubled; at `0x0601f6a6` the table word is read; at `0x0601f6a8` it is compared with actual disc number. Mismatch branches to `0x0601f6f6`, which writes `0x1b` to byte `+0x11` of the main task referenced by `0x0608d2ac`. The direct table access has no local bounds check; this probe does not suggest modifying chapter IDs arbitrarily.

The checked first 100 entries are:

| Internal chapter index | Required disc |
|---|---:|
| 0–35 | 1 |
| 36–75 | 2 |
| 76–92 | 3 |
| 93–94 | 2 |
| 95 | 1 |
| 96–99 | 3 |

These are internal indices, not episode numbers. Eight `0xffff` words follow, and adjacent data begins afterward; 108 is not established as an accepted public index bound.

Another startup routine, `0x0601f754`, clears a low-RAM working block and selects special initial indices 95/93/96 for discs 1/2/3. `0x0601f854` can select 0/36/76 when a mode flag is set and the current index is zero. These independently corroborate the three ordinary ranges; they do not themselves prove every chapter is playable from a new game.

## Wrong-disc handling returns to title; it is not an identified remount loop

Main task dispatcher `0x0600c938` indexes its relative-offset table at `0x0600c968`. State `0x1b` selects `0x0600ce4a`. After waiting for two transition flags to clear, that branch reads `ETCPRG.BIN` into `0x00204000` through the existing cache/read wrapper and calls `0x00204020`.

`ETCPRG.BIN+0x20` is a jump stub via the exact pointer at file offset `0x70`, `0x00207d04`. It creates a task running at `0x00207d30`. This task has multiple display/input substates. Its exit path at `0x00207d94` calls back into the main executable, then writes main task state 9 through `0x0608d2ac`. Main state 9 leads to the TITLE.BIN path at `0x0600cc9c`. The display messages are graphic assets; their Japanese wording was not read or verified.

This proves a native wrong-disc validation and title-return route. It does **not** prove that opening the lid within gameplay resumes seamlessly with another disc. No later-INF-read/remount path was established in this bounded trace. Save, exit/reboot, launch the required next disc, and continue from the shared save is consistent with these routines and with Saturn lifecycle requirements; an actual boundary save read/write and resume test is still needed to call that sequence game-verified.

## Reload copier: corrected byte count and destructive range

Previous notes described the reload copier's arguments but had not resolved its count units. The native initialization routine `0x0600a50c` copies 107 halfwords (214 bytes) from executable address `0x06075170` to `0x06003800`. These bytes are position-dependent for their relocated address and can be inspected in `sakura.dis` at the source location.

The `0x06003800` entry masks interrupts and jumps to relocated `0x06003840`. That path clears high RAM using constants `0x06005000` and `0x060ffffc`, then copies `r6` **longwords** from `r4` to `r5`, resets the stack to `0x06002000`, and jumps through `r7`. The clear loop writes `[0x06005000,0x060ffffc)`, preserving the final four bytes at its upper bound.

`0x0600a4ac` passes source `0x00204000`, destination `0x06005000`, count `0x30000`, continuation `0x06005010`. The count therefore means **0xc0000 bytes**, not 0x30000 bytes. This path clears/replaces ordinary RAM hooks and game BSS. The English asset bank can stay outside that range in cartridge BLOB, but hooks inside game RAM need reinstallation at a verified lifecycle point. External-program loaders `0x0600a358` and `0x0600a3d4` also reach this copier; their triggers include native menu/development/overlay transitions, so this copier is not independently established as a disc-swap operation.

## Practical consequence for physical disc + SD translation

There is a concrete, disc-aware native continuation design. A pack can use each disc's verified identity and preserve save compatibility; it need not replace physical CD sectors to implement English. A save-and-relaunch boundary gives the loader an ordinary opportunity to load the matching pack afresh. The current evidence does not justify requiring one persistent RAM hook set to survive a lid-open in-session swap, nor claiming that it already does.

Next bounded execution test: use a valid native checkpoint immediately before the disc-1/2 boundary, record the save filename/data and completion, launch original disc 2 against that same backup memory, and trace the getter, table comparison, task transitions, and first resumed scenario load. Repeat 2→3. For any retained session design, separately exercise wrong disc, lid open, BIOS return, timeout/reset, and reapplication of expected-byte hooks. Keep any checkpoint/media local.
