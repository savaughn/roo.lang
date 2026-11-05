# Game integration evidence

This template is incomplete and does not establish support for any game.
Record observations and commands; mark unknown facts as unresolved.

- Exact game identity/revision and local source image:
- IP CRC32 and original first-read filename/FAD/size/SHA-256:
- Each hook: purpose, address, expected original bytes, source disassembly:
- Asset formats, decoding/encoding rules, source hashes and allocation limits:
- Pointer arithmetic and every relocation/addend, where used:
- Renderer memory/register ownership and authoritative restoration source:
- Movie identity, clock units/origin/wrap, pause/skip/reset/end, where used:
- Unsupported paths/movies and reasons:
- Localized inputs and review/translation uncertainty:
- Build command, compiler, output pack hash and matching-disc check:
- Host tests (exact commands/results):
- Emulator tests (exact pack, route, logs/screenshots):
- Physical hardware tests (exact pack/disc/route, or explicitly untested):

Keep source assets and original disc read-only. Keep game-specific implementation
and evidence in this package. Shared firmware must not need a new game name,
address table, command, or special case for a game fitting the existing contract.
