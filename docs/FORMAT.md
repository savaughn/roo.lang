# Kangaroo pack format reference

This documents the v1 and v2 loader contracts at the roo.lang split. The
canonical implementation and reference remain in
[Kangaroo](https://github.com/savaughn/kangaroo/blob/main/firmware/TRANSLATION.md).

## File name and location

A pack's file name ends in `.lang`, whatever language it holds. The loader does
not read a language from the name or the contents; a second language for a game
is another pack file. For an SD-card image, the pack sits beside the `.cue` or
`.iso` with the same base name (`Game.cue`, `Game.lang`); other packs in that
folder can be chosen in Kangaroo's per-game picker. For a physical disc, the
pack is `/SAROO/TRANS/<product-id>_<version>.lang`, with the product ID and
version as in the disc's IP header and spaces removed, for example
`T-20115G_V1.001.lang`, and it needs a `DISC` section. If that file is missing
or does not match the disc, Kangaroo built from 2026-12-03 then tries
`/SAROO/TRANS/<product-id>.lang`, for example `GS-9018.lang`: the name of a pack
that lists every pressing or disc it serves in a `VARS` section (below). Older
firmware looks only for the name with the version.

Until 2026-11-30 the extension was `.eng`. The format did not change. Kangaroo
built from that date finds only `.lang`; older firmware finds only `.eng`. To
move a pack between the two, rename the file. The tools here write `.lang`. Build records
and paths in this repository that name a `.eng` refer to packs built before the
change, which still exist under those names.

## Version 1 format contract

Container integers are little-endian. Saturn executable bytes and embedded
runtime tables are already in the byte order expected by the SH-2 code.
The existing `SRTR` magic is preserved for compatibility.

The 12-byte header is:

| Offset | Type | Meaning |
|---|---|---|
| 0 | 4 bytes | ASCII `SRTR` |
| 4 | u16 | Format version, 1 or 2 |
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
| `FILE` (optional, v1 only) | u32 record count (at most 256), records of u32 sector FAD, source CRC32, replacement CRC32, and payload-relative data offset, followed by 2048-byte replacement sector data |
| `FMAP` (optional, v2 only) | See the version 2 section below |

IP CRC32 covers the 2048-byte data of FADs 150–165. The first-read CRC32
covers its declared byte length. The loader currently accepts an entry in
high work RAM (`0x06000000` through `0x060fffff`), with an even address and
all 12 patched bytes within one sector. It bounds the first-read file at
32 MiB. Replacement sectors must have unique FADs and cannot replace the
entry sector.

## Version 2 sector replacements

Version 2 changes the replacement section only: it uses `FMAP` in place of
`FILE`. All other sections and identity checks remain the same. FMAP stores
contiguous runs, which lets a pack replace more than the v1 limit of 256
sectors. A v2 FMAP has a u32 run count from 1 to 512, followed by 20-byte
little-endian records: first FAD, sector count, replacement-data offset, CRC32
of original sectors, and CRC32 of replacement sectors. The data offset is
relative to the start of the FMAP payload; replacement data follows the record
table. Each run's original and replacement CRC32 covers the concatenated 2048
byte sector data in ascending FAD order.

Runs must be in ascending, non-overlapping FAD order, cannot include the entry
sector, and must refer to data-track sectors. Each replacement-data file offset
(the FMAP section's file offset plus the run-relative data offset) must be
512-byte aligned. Adjacent runs are valid but should be coalesced when possible.
There is no aggregate sector limit; the run table is capped at 512 entries.
The firmware checks all source and replacement CRCs before activating the pack.

Firmware compatibility follows the container version: current firmware accepts
v1 with `FILE` and v2 with `FMAP`. It ignores `FMAP` in v1 as an unknown
section. Older firmware rejects v2 and boots the original game without
translation. V2 packs must not contain `FILE`.

`CUES` reserves eight bytes inside BLOB for a big-endian cue ID and frame
word. The MCU sets the ID and resets the frame to zero on a matching
file-sector or CD-audio play event. The pack decides how to use that signal;
not every pack uses cues.

`DISC` (optional, 4 bytes) marks a pack written to run from a physical disc,
where the firmware cannot replace sectors or write the cue word. It holds a
little-endian u32: the byte offset within BLOB's data of a big-endian u32 mode
word, or `0xffffffff` for no mode word. The builder leaves the word 0 and the
firmware sets it to 1 on a physical-disc boot. Loaders that do not know `DISC`
ignore it, so the pack still works on images. `trans build` adds it from the
manifest key `disc_word_offset` (an offset, a BLOB symbol, or `"none"`), and
`trans add-disc in.lang out.lang [--word-offset N]` adds it to an existing pack,
fixing offsets and FMAP alignment. `trans dump` accepts a pack and lists its
sections.

`VARS` (optional) lets one pack serve several pressings or discs of a game, on
a physical disc or from an SD image. All integers are little-endian:

| `VARS` field | Type | Meaning |
|---|---|---|
| word offset | u32 | Byte offset within BLOB's data of a big-endian u32 variant word, or `0xffffffff` for none |
| count | u32 | Number of variants, 1 to 16 |
| records | count x 56 bytes | For each variant a 32-byte `MTCH` payload followed by a 24-byte `ENTR` payload, in the layouts above |

Record 0 equals the pack's own `MTCH` and `ENTR`, which describe variant 0 and
are all a loader without `VARS` support reads. No two records share their
first 20 bytes (product, version and IP CRC). The builder leaves the variant
word 0. On a physical-disc boot the Saturn menu sends the disc's 16 product
and version bytes and its IP CRC; the firmware compares those 20 bytes with
the pack's own `MTCH`, then with each record in order, takes the first that is
equal, returns that record's `MTCH` and `ENTR` to the menu and writes its
index to the variant word, as it writes the `DISC` mode word. For an SD image
the firmware compares the image's own identity (the same 20 bytes) with the
pack's `MTCH`, then with each record in order, and writes the matching index
to the variant word in BLOB. The first-read
CRC and the entry bytes are then checked against that record, as for any
pack. No record equal: no pack is applied. A menu older than `VARS` sends no
CRC, and the first record with the disc's product and version is returned;
that menu's own CRC compare then refuses a wrong one. `VARS` does not need
`DISC`. The firmware selects a variant and writes one number; the pack's
runtime reads the word and uses that variant's addresses. The runtime's entry stub restores the entry bytes from
BLOB, so `trans build` requires the entry address and the 12 original entry
bytes to be the same on every variant. `trans build` adds the section from the
manifest keys `variant_images` (a list of further images; the manifest's
`image` is variant 0) and `variant_word_offset` (an offset, a BLOB symbol, or
`"none"`), or from `--variant-image` on the command line; a build for one
image has no `VARS`. `trans merge` builds the section from packs already built one per pressing
(below). `trans dump` lists the variants, and `trans check PACK IMAGE` prints
which variant the image matches and checks that one, with that variant's
`FMAP` runs and `XTND` count. Rayearth
(`GS-9018`, V1.006 and V1.007) is the first user; see
[MULTI_REVISION_PACKS.md](MULTI_REVISION_PACKS.md).

A `VARS` pack with `FMAP` and no `VMAP` uses the plain `FMAP` (and `XTND`) for
every variant, so it suits pressings whose replaced sectors are the same. A pack
that replaces sectors at different FADs per pressing adds `VMAP`.

`VMAP` (optional, v2 only, requires `VARS` and `FMAP`) gives each variant its
own run table and `XTND` count. Its length is exactly the `VARS` count x 12
bytes: one little-endian record per variant, in `VARS` order.

| `VMAP` record field | Type | Meaning |
|---|---|---|
| table offset | u32 | Byte offset within the `FMAP` section of this variant's run records |
| run count | u32 | Number of runs, 1 to 512 |
| `XTND` count | u32 | Sectors appended to track 1 for this variant: 0 for none, else 1 to 262,144 |

A table is the 20-byte `FMAP` records described above, with no count prefix.
Each run's data offset stays relative to the start of `FMAP`. For every
variant, each run's data must start at or after the end of that variant's own
table (table offset + runs x 20) and lie inside `FMAP`, and the section's file
offset plus the data offset must be a multiple of 512. Within a variant, runs
are in ascending FAD order, do not overlap, and do not cover that variant's
`ENTR` sector. Runs of different variants may point at the same or overlapping
data, so replacement sectors that are the same on several pressings are stored
once. A run in appended sectors uses the zero-data source CRC, as for `XTND` above.

The builder lays `FMAP` out with the tables first, one after another, then
padding to a 512-byte file boundary, then the shared data. Variant 0's table is
at offset 4 and `FMAP`'s own run count word is variant 0's run count, so a
reader that does not know `VMAP` sees variant 0's table. If the pack has an
`XTND` section it equals variant 0's `XTND` count; a pack whose variant 0 has
count 0 has no `XTND` section. With `VMAP` the firmware takes the `XTND` count
from `VMAP`. A loader without `VMAP` support ignores the section.

`trans merge OUT --pack PACK IMAGE [--pack PACK IMAGE ...] [--variant-word
OFFSET|none]` combines version 2 packs built one per pressing (first one is
variant 0). It checks each pack against its own image as `trans check` does,
then writes `MTCH` and `ENTR` of variant 0, `VARS`, and for packs with `FMAP`
the merged `FMAP`, `VMAP` and, if variant 0 has one, `XTND`. It refuses packs
whose other sections (`BLOB`, `CUES`, `PTCH`, `DISC` and so on) are not
byte-identical, packs that already have `VARS` or `VMAP`, packs with different
entry addresses or original entry bytes, packs that share a product, version
and IP CRC, more than 16 packs, a mix of packs with and without `FMAP`, and a
variant word that is outside `BLOB` or not 0. Replacement data that appears in
several packs, whole or as part of a longer run at a 2048-byte boundary, is
stored once. `trans dump` lists each variant's runs, sectors and `XTND` count
and compares the stored replacement bytes with the sum over variants.

`XTND` (optional, v2 only, 4 bytes) appends sectors to the first track, for
SD images whose replacement data no longer fits the original data track. It
holds a little-endian u32 count N, 1 to 262,144. When the pack activates, the
firmware moves every later track and the leadout N sectors later (their file
data is unchanged) and presents FADs from the end of track 1's stored sectors,
for N sectors, as zero-filled Mode 1 data sectors. FMAP runs may target those
sectors; their source CRC is that of zero data. The shift happens before the
console reads the TOC, so the game sees a longer track 1. The pack must also
repoint the ISO directory records that should use the new sectors and any
record that points into a moved CD-DA track, and should grow the PVD volume
size. Physical-disc boots reject a pack with `XTND`. Firmware without `XTND`
support ignores the section, then fails the FMAP check on the appended runs,
so the game boots untranslated rather than half-patched. `trans check`
validates such packs against the extended layout. Grandia (T-4507G) is the
first user.

The roo.lang builder also emits a `PTCH` section for its Saturn runtime.
Kangaroo does not interpret it: the builder embeds the runtime's patch table
in BLOB and sets its pointer before packaging. Unknown valid sections are
ignored by the current loader. Dialogue and subtitle tables likewise belong
to the pack's runtime, not the MCU format parser.

## Optional editing metadata

`tools/trans` now emits an `EDIT` section for subtitle packs. It contains UTF-8
JSON with `version: 1`, `layout: "roo-subtitles-v1"`, `pointer_offset`,
`clock_hz`, and source `rows`. This is an authoring extension; the loader
ignores it. Existing v1 packs remain v1; the editor preserves the imported
container version, including v2 packs with FMAP. Original videos are not
included.

For this layout, BLOB's first eight bytes are its little-endian load address
and size. `pointer_offset` is relative to the runtime bytes after those eight
bytes and identifies an aligned big-endian pointer to the subtitle table.
The table begins with a big-endian u32 count followed by that many records of
big-endian u32 cue ID, start clock frame, exclusive end clock frame, and a
64-byte NUL-terminated ASCII caption. `|` separates up to two displayed lines
of at most 28 characters. `clock_hz` is the runtime clock, not the video FPS.

Layout `roo-subtitles-v2` appends a movie index after the rows: a big-endian
u32 movie count, then one record per movie of u32 cue ID and a 16-byte
NUL-padded upper-case file name such as `GAME_00.CPK`. The `.lang` reports the
movies it covers: `tools/trans check` prints the row and movie counts, and the
editor's pack profile lists each movie's cue and name. The runtime finds a
movie by name and uses its cue ID; movies with no subtitle rows are left out
and show no captions. `trans build` writes v2 when the script CSV has a `movie`
column. The editor writes the index from track media names on export. A runtime
without index support, or a v1 table, does not match movies by name.

An editor preserves opaque sections and existing runtime bytes except for the
subtitle pointer. It appends the replacement table, adjusts BLOB's size, and
rebuilds the section directory. Exported metadata includes `cue_ids`, source
row notes/original text, and optional track names/media filenames. Missing
`cue_ids` means only cue IDs present in the imported table are supported.
Changing a cue ID cannot create a runtime movie hook.

Legacy runtime profiles use the same version/layout/pointer/clock fields plus
`blob_crc32`, covering the entire BLOB section including its eight-byte header.
They are intended for exact-pack matching and must come from knowledge of the
original runtime's symbols. The editor does not scan executable code for
potential subtitle tables. Other dialogue, sector-replacement, or subtitle
layouts need separate editing support; metadata does not make arbitrary binaries
editable. The editor preserves FMAP run data and source CRCs while recalculating
aligned data offsets when section lengths move. Check exported packs with
`tools/trans check` against their disc. Combined game-text export currently
targets the Rayearth `GS-9018 V1.007` decoder and uses FMAP v2; see
[`TEXT_EDITOR.md`](TEXT_EDITOR.md) for scope and artifact status.

## Localization adapter metadata

The primary contributor route is the [executable SDK](../sdk/README.md):
`trans pack --elf` emits MTCH/ENTR/BLOB from an arbitrary fully linked SH-2
program, with no adapter or localization schema required. The following
metadata belongs to the optional [adapter workflow](LOCALIZATION_CONTRACT.md).
`trans package` accepts a `roo-localization` version 1 input referencing a
separate `roo-game-adapter` version 1 contract. It emits the existing SRTR
container, with the same MTCH/ENTR/BLOB loader boundary; contributors do not
provide MCU commands or firmware addresses.

An optional `L10N` section records UTF-8 JSON diagnostics: contract version,
stable game ID, exact identity, input/adapter hashes, compiled hook facts,
firmware container and media requirements, and supported feature declarations.
For subtitle adapters it includes ABI, renderer contract, clock rate, player
limit, layout and the accepted movie identities. This metadata is ignored by
the firmware and cannot install hooks or establish emulator/hardware support.
Subtitle `EDIT.runtime_contract` mirrors that subtitle declaration. The bounded
runtime uses `EDIT.table_length_offset` and `EDIT.blob_size_offset` to describe
its two big-endian BLOB bound words; see the
[implementation checkpoint](SUBTITLE_ADAPTER_IMPLEMENTATION.md).
