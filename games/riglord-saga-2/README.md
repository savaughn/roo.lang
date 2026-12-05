# Riglord Saga 2 pre-purchase feasibility

Research date: 2026-11-05. Scope: native English text/assets while playing the original physical Saturn disc through roo.lang and saroo-macos. This directory contains research, not a translation pack.

**Verdict: plausible but unproven for physical-disc play.** Native English text is supported by title-specific public demonstrations and reverse-engineering reports. No sequel-specific physical-disc hook or working roo.lang pack has been demonstrated here. Buying a disc does not currently guarantee English play.

Confidence is high that the native renderer can display English; moderate that a resident translation can be routed through its interfaces; low for coverage, implementation effort, and physical-disc compatibility until the load/lookup path is traced. No identified impossibility emerged. The missing evidence is concrete game integration, not a reason to assume generic cartridge capability is enough.

## Local static checks

Existing local 1M and 2M archives were found under `/path/to/redump/`; no image was downloaded. CUE and Track 1 were extracted to `build/riglord-saga-2/`. Both identify as `GS-9084   V1.100`. The reproducible inventory records archive/track hashes, logical file hashes and extent limits in [research/static-inventory.json](research/static-inventory.json).

The 1M copy has 2,039 ISO file records. Its first-read file is `0_OP.BIN`, 198,240 bytes, FAD 168499, loaded at `0x06004000`; SHA-256 is `0205600d95d8d5a99bc4a1a24c7464900ed4a13d2bced60d46c07a63e13a0289`. `1_RIG2.BIN` is 625,008 bytes and `RIG2INIT.DAT` is 360,892 bytes. File existence/size confirms the public investigation has sequel-specific counterparts locally; it does not prove its font format or loading semantics.

A bounded SH-2 disassembly of the first-read code finds a `1_RIG2.BIN` filename pointer loaded at `0x0600796a`, followed by calls through literals resolving to `0x060205fc` and `0x0602099e`. These are candidates for later load tracing, not approved patch sites or established GFS function identities. The filename and literal references can be reproduced with [research/native_loader_probe.py](research/native_loader_probe.py); its [output](research/native-loader-candidates.json) records the first-read hash. Some boot code will plausibly give way to later executable content, so an entry-only modification cannot establish persistent native text support. No message consumer, DMA completion point or cart-pointer acceptance has been verified.

Some ISO records extend outside the extracted Track 1. The inventory retains these records and marks unavailable hashes. This Track-1-only probe does not diagnose them as corrupt or claim to compare all audio tracks. The original CUE references other tracks that were deliberately not extracted.

The 1M and 2M Track 1 SHA-256 hashes are identical (`a125a5f2f18f3b8701d765024fddacb0d52ac6f5611159ff8250009a435caccb`), as are the 2,036 readable logical files. Both IP CRC32 values are `22e7a123`. The three unverified file records are `SILENT5.CD`, `TIGAU.CD`, and `TITLE.CD`. This supports reusing data-track research across these two local copies, with exact target checks retained. It does not prove audio-track identity or every pressing's compatibility.

## Identity and existing work

Sega identifies リグロードサーガ２ as GS-9084, released 1996-11-08. The first game is separately listed as GS-9021. Do not use Mystaria / Blazing Heroes addresses or assets as sequel evidence. [Sega official software list](https://www.sega.jp/history/hard/segasaturn/software.html).

In the [translation project's technical discussion, posts 41–44](https://segaxtreme.net/threads/time-to-translate-riglord-saga-2-wip.25757/page-3), DragonsOfSaturn and Malenko report working native ASCII replacement. Lirinica reports RIG2INIT.DAT holds font data, 8×12 and 16×12 ASCII fonts, VDP1 text generation, and a calculated message-offset scheme. These are first-person technical reports, not independently verified hook addresses. English rendering does not require adopting that project's patched image or translation.

The [project's December 2025 update](https://segaxtreme.net/threads/time-to-translate-riglord-saga-2-wip.25757/page-4) estimated combat at 99% translated and story at 10–15%, with an interaction-prompt bug still under investigation and no public build then. [Translator Sessh's January 2026 posts](https://segaxtreme.net/threads/time-to-translate-riglord-saga-2-wip.25757/page-5) describe continuing work. These historical progress estimates do not establish current completeness. No released full translation or roo.lang sequel runtime was found in this research.

[Bo Bayles's sequel-specific debug research](https://32bits.substack.com/p/saturn-rpg-hacking-roundup-riglordsaga) documents debug mode and test maps, providing a possible aid for later coverage testing. No debug patch was applied here; its published addresses must be verified against the chosen revision before use.

## Physical-disc boundary

Source checked: roo.lang `67f778d962b3553a0e0bc83b4f8887fea662ef98`; saroo-macos `65126efff6896fe940350dcbdf6bb40ddf62222a`.

- `saroo-macos/firmware/mcu/trans.c:267` enforces BLOB base `0x02800000` and maximum 8 MiB. This includes code and resident translated assets.
- `trans.c:340–369` loads a physical-disc BLOB, then resets the pack session. `trans_reset` closes the pack and clears mapping/cue state. Existing FILE/FMAP substitution and MCU cues do not translate physical-disc reads.
- `saroo-macos/firmware/saturn/savemem.c:413–430` checks the first-read CRC and original entry bytes before installing the pack trampoline. This validates startup, not subsequent text loading.
- `sdk/README.md` and `sdk/include/roo.h` permit game-owned later hooks. English can be resident in BLOB, with native lookups redirected to it or verified post-load buffers rewritten before parsing. These are candidate architectures, not discovered Riglord Saga 2 interfaces.

The first experiment should fit the current resident window. The 155 MAP files total 32,243,087 bytes (30.7 MiB), already exceeding 8 MiB before code or other assets. This rules out simply carrying every complete MAP in the current BLOB. Whole-game translated-text footprint remains unmeasured until messages are separated from graphics/audio/code. Copying every MAP file is not the same as storing translated strings. Do not raise PACK_MAX on the strength of this report. Larger CS0 mappings need hardware and lifecycle verification. On-demand SD assets would require a new bounded generic service and retained session; the MC_PACK_SECT discussion in REAL_DISC_PACKS.md is a proposal.

## Smallest proof that changes the purchase decision

On one hashed sequel revision, identify one dialogue lookup and one menu lookup through the actual native renderer. Record control codes, offset arithmetic, buffer limits, and load completion. Determine whether the consumers accept cartridge pointers; otherwise locate a safe post-load copy point. Verify that overlays and repeated loads do not remove the hook or overwrite translated data.

Then use a tiny resident pack with one English conversation and one menu label. Keep disc sectors unchanged and FILE/FMAP absent. A real-CD-block emulator trace should show translated pointers or buffer bytes reaching the native renderer, correct dialogue advancement, and survival across a town/battle transition and reopening the menu. This is the minimum useful integration proof, beyond merely booting a stub. Finally, establish physical-disc compatibility on Saturn with that exact revision/pack and normal audio/loading. That final hardware proof can come from an existing owner; this report does not require purchasing a disc to continue useful research.

Full-game work still includes script extraction/reinsertion, pointer/control-code validation, text expansion and layout, menus/combat/graphics coverage, reviewed translation, and progression testing. Existing native ASCII reduces font work; it does not remove those tasks.

## Actual status and preservation

Only read-only media inspection and research were authorized here. Original archives remain unchanged. No firmware implementation, translation, emulator run, screenshot, pack build, or hardware test was performed. Other games' concurrent directories were preserved. No editor state was changed; no sequel editor project existed in the inspected cache. Existing Rayearth projects are unrelated and were left untouched. ASR/model caches are unnecessary for this static feasibility work.

Static inventory, exact local source identities, reproducible probe, and measured limits are recorded under `research/`. Extracted game payloads belong only in ignored `build/riglord-saga-2/`, never this directory.

Checks performed: both static probes ran against local media; bounded first-read SH-2 disassembly; inventory assertions for identities/load address, identical Track 1, 2,036 matching file hashes and three unknown comparisons; Python syntax compilation; `git diff --check`. No gameplay evidence is implied by these checks.
