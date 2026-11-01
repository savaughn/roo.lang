# Kangaroo pack format reference

This is the version 1 loader contract at the roo.lang split. The canonical
implementation and reference remain in [Kangaroo](https://github.com/savaughn/kangaroo/blob/main/firmware/TRANSLATION.md).

## Version 1 format contract

Container integers are little-endian. Saturn executable bytes and embedded
runtime tables are already in the byte order expected by the SH-2 code.
The existing `SRTR` magic is preserved for compatibility.

The 12-byte header is:

| Offset | Type | Meaning |
|---|---|---|
| 0 | 4 bytes | ASCII `SRTR` |
| 4 | u16 | Format version, currently 1 |
| 6 | u16 | Section count, at most 16 |
| 8 | u32 | Total file size |

Each 12-byte section descriptor contains a four-byte ASCII tag, a u32 file
offset, and a u32 byte length. Sections must be nonempty and inside the file,
after the header and descriptor table.

| Section | Payload |
|---|---|
| `MTCH` (required, 32 bytes) | 16 raw product/version bytes from IP offset `0x20`, followed by u32 IP CRC32, first-read CRC32, first-read starting FAD, and first-read byte size |
| `ENTR` (required, 24 bytes) | u32 entry-sector FAD, u16 offset within its data, u16 reserved, u32 Saturn entry address, and 12 original entry bytes |
| `BLOB` (required) | u32 load address (`0x02800000`), u32 byte size, and that many code/data bytes; maximum 8 MiB |
| `CUES` (optional) | u32 cue-word offset within BLOB, u32 record count (at most 64), then records of u32 start FAD, exclusive end FAD, and nonzero cue ID |
| `FILE` (optional) | u32 record count (at most 256), records of u32 sector FAD, source CRC32, replacement CRC32, and payload-relative data offset, followed by 2048-byte replacement sector data |

IP CRC32 covers the 2048-byte data of FADs 150–165. The first-read CRC32
covers its declared byte length. The loader currently accepts an entry in
high work RAM (`0x06000000` through `0x060fffff`), with an even address and
all 12 patched bytes within one sector. It bounds the first-read file at
32 MiB. Replacement sectors must have unique FADs and cannot replace the
entry sector.

`CUES` reserves eight bytes inside BLOB for a big-endian cue ID and frame
word. The MCU sets the ID and resets the frame to zero on a matching
file-sector or CD-audio play event. The pack decides how to use that signal;
not every pack uses cues.

The roo.lang builder also emits a `PTCH` section for its Saturn runtime.
Kangaroo does not interpret it: the builder embeds the runtime's patch table
in BLOB and sets its pointer before packaging. Unknown valid sections are
ignored by the current loader. Dialogue and subtitle tables likewise belong
to the pack's runtime, not the MCU format parser.
