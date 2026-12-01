# Building a pack

A pack is one `.lang` file that Kangaroo matches to an exact disc and loads at
boot. This page says which build route to use, what each command takes, how to
check the result and where the file goes. The container itself is in
[FORMAT.md](FORMAT.md).

## What you need

- Python 3.11 or newer.
- The exact disc image the pack targets (CUE/BIN or ISO). A pack records the
  product ID, version and checksums of one revision and loads on no other.
- For any route that compiles code: SH-2 tools. `tools/toolchain.py` looks for
  `$CROSS_COMPILE` (a prefix such as `/path/to/bin/sh-elf-`), then
  `toolchain/sh-elf/bin/` in this repository (built by `toolchain/build.sh`),
  then `sh-elf-*` on `PATH`.

Run the commands below from the repository root.

## Choose a route

| You want to | Use | Needs the toolchain |
|---|---|---|
| Rebuild a game that already has sources here | That game's build script | Yes |
| Start a new game with your own C or assembly | `tools/trans sdk-init`, then `tools/trans pack --elf` | Yes |
| Package an ELF from your own build system | `tools/trans pack --elf` | No |
| Change subtitle wording or timing in an existing subtitle pack | The editor: Import .lang, edit, Export .lang | No |
| Build a subtitle or patch-table pack on the shared `runtime/` | `tools/trans build` with a manifest | Yes |
| Make an existing pack load from a physical disc | `tools/trans add-disc` | No |
| Add an IPS file patch to an existing v1 pack | `tools/trans import-ips` | No |

`tools/trans package` and `tools/trans requirements` belong to the older
adapter workflow in [LOCALIZATION_CONTRACT.md](LOCALIZATION_CONTRACT.md). New
work does not need them.

## A game that is already here

Each game keeps its builder and the exact command in its README under
`games/<title>/`. The [playbook](GAME_TRANSLATION_PLAYBOOK.md) lists them in
one table (section 2.6). A builder takes the disc image and an output
directory and checks the pack against the image before it finishes. Most
refuse to overwrite an existing directory and write an `audit.json` of input
and output hashes beside the pack. Most compile a game-specific program and
call `trans pack --elf`; Rayearth's movie builder writes a manifest and calls
`trans build`.

```sh
python3 games/rayearth/movie-runtime/build.py \
  --image '/path/to/Magic Knight Rayearth (Japan) (4M).cue' --out build/rayearth-new
```

## A new game: `sdk-init` and `pack --elf`

```sh
python3 tools/trans sdk-init games/my-game --image '/path/to/game.cue'
cd games/my-game
python3 build.py --image '/path/to/game.cue' --out build
```

`sdk-init` writes a starter `translation.c`, a `target.json` fingerprint of the
disc, and a `build.py` that compiles and packs. The starter only proves the
pack boots; the translation is yours to write. [The SDK guide](../sdk/README.md)
covers the start-up code, the boot record and the ELF rules, and
[ADDING_GAME.md](ADDING_GAME.md) covers what to establish about the game first.

To package an ELF you built yourself:

```sh
python3 tools/trans pack --elf build/translation.elf \
  --image '/path/to/game.cue' -o build/translation.lang
```

| Option | Effect |
|---|---|
| `--elf FILE` | Fully linked big-endian SH-2 ELF with its entry at `0x02800000`. It becomes `BLOB`. |
| `--image FILE` | The matching disc. Supplies `MTCH` and `ENTR`. |
| `--target FILE` | A fingerprint from `trans fingerprint`. The pack is refused if the image differs. |
| `--entry-offset N` | Byte offset in the first-read file of the 12 bytes the loader replaces. Default 0. |
| `--file DISC_FILE=PATH` | Replace a disc file with one of the same size. Makes a v2 pack with `FMAP`. May repeat. Image boot only. |
| `--section TAG=PATH` | Add an opaque four-character section. May repeat. |
| `--physical-disc` | Add `DISC` so the pack can load with a real disc in the drive. Cannot be combined with `--file`. |
| `-o FILE` | Output pack. |

`pack` checks the new pack against the image before it reports success.

## Subtitle edits in the editor

`python3 tools/translation_gui.py` opens the editor. **Import .lang** reads a
pack that carries an `EDIT` section, **Export .lang** writes a new pack with
the edited subtitle table and everything else unchanged. It cannot add movie
hooks or support for another game; that comes from the pack you import. Limits
and the legacy-profile path are in the [README](../README.md) and
[TRANSLATION_WORKFLOW.md](TRANSLATION_WORKFLOW.md).

## `trans build` and its manifest

```sh
python3 tools/trans build manifest.toml [--image GAME.cue] -o OUT.lang
```

`build` takes a flat binary linked at `0x02800000` and a TOML manifest. It
fills in the words the shared runtime in `runtime/` expects (entry address,
original entry bytes, table pointers), appends the patch and subtitle tables,
and writes a version 1 pack. It does not compile anything and does not run
`check`; do both yourself. Paths in the manifest are relative to the manifest
file.

A minimal manifest needs two keys:

```toml
image = "game.cue"
blob = "entry.bin"
```

All keys:

| Key | Meaning |
|---|---|
| `image` | Disc image. `--image` on the command line overrides it. |
| `blob` | Required. The program, 1 byte to 8 MiB. |
| `entry_offset` | Byte offset in the first-read file of the 12 bytes to hook. Default 0. Must be even and leave all 12 bytes in one sector. |
| `symbol_elf` | The ELF the blob came from. `build` runs `nm` on it and takes the offsets below from symbols, so the manifest need not list them. Needs the toolchain. |
| `restore_offset` | Where to write the game's 12 original entry bytes. Symbol `original_bytes`. |
| `entry_address_offset` | Where to write the game's entry address. Symbol `entry_address`. |
| `patch_table_address_offset` | Where to write the pointer to the patch table. Symbol `patch_table_address`. Required when there is a `[[patch]]`. |
| `subtitle_table_address_offset` | Where to write the pointer to the subtitle table. Symbol `subtitle_table_address`. Required when the script has subtitle rows. |
| `table_length_offset`, `blob_size_offset` | Where to write the subtitle table's length and the final BLOB size, for a runtime that bounds its reads. Give both or neither. Symbols `subtitle_table_length`, `subtitle_blob_size`. |
| `cue_word_offset` | Offset of the 8-byte cue word, or `"auto"` to append it. Required when there are cues. |
| `cue_word_address_offset` | Where to write the cue word's address. Symbol `cue_word_address`. |
| `overlay_test`, `overlay_enable_offset` | `overlay_test = true` writes 1 at `overlay_enable_offset`. Symbol `overlay_enable`. |
| `disc_word_offset` | Adds `DISC`. An offset, a symbol name, or `"none"` for a physical-disc pack with no mode word. |
| `script` | CSV of translated rows, described below. |
| `encoding` | Encoding for `new_string` patches. Default `shift_jis`. |
| `cue_files` | A file-name pattern such as `"GAME_*.CPK"`. Each matching disc file, in name order, gets cue ID 1, 2, 3 and so on. |
| `[[cue]]` | One explicit cue: `id`, `start_fad`, `end_fad` (exclusive). At most 64 cues in all. |
| `[[patch]]` | One boot patch, described below. At most 128. |

All offsets are byte offsets into the blob. With `symbol_elf`, a symbol named
`runtime_end` also pads the blob to that size before tables are appended.

A `[[patch]]` changes up to 16 bytes inside the first-read file once it is in
memory. The runtime skips a patch whose original bytes do not match.

```toml
[[patch]]
address = "0x0602d1a0"      # Saturn address inside the first-read file
original_hex = "060ac8d4"   # optional; the build fails if the disc differs
new_hex = "028006f2"        # the replacement bytes
```

Use `new_string = "ROW_ID"` in place of `new_hex` to append that script row's
English text to the blob and write its address as the replacement.

The script CSV has an `id` and an `english` column. A row with a `cue` value
is a subtitle and also needs `start` and `end` in frames of the runtime's clock. Subtitle text
is printable ASCII, at most 63 bytes, at most two lines split by `|`, each at
most 28 characters, and rows for one cue may not overlap. If the CSV has a
`movie` column, every subtitle row must name its movie file, and the pack
gets a movie index so the runtime finds rows by file name.

The output has `MTCH`, `ENTR` and `BLOB`, plus `PTCH` for patches, `CUES` for
cues, `DISC` if asked, and `EDIT` when there are subtitles. `build` never adds
replacement sectors; use `pack --file`, the editor's combined export, or
`import-ips` for those.

## Changing an existing pack

```sh
python3 tools/trans add-disc IN.lang OUT.lang [--word-offset N]
python3 tools/trans import-ips IN.lang GAME.cue --file DISC_FILE PATCH.ips -o OUT.lang
```

`add-disc` adds a `DISC` section to a pack that has none. The pack's code must
already work without replaced sectors and cue signals; the section does not
make it so. `import-ips` applies an IPS patch to one disc file and stores the
changed sectors in a `FILE` section. It works on version 1 packs with no
`FILE` section yet, cannot change the file's size, and stops at 256 sectors.

## Check and inspect

```sh
python3 tools/trans check OUT.lang '/path/to/game.cue'
python3 tools/trans dump OUT.lang
python3 tools/trans dump '/path/to/game.cue'
```

`check` confirms the pack belongs to that image: product and version, the IP
and first-read checksums, the 12 entry bytes, every patch's original bytes,
and the source and replacement checksum of every replaced sector. It also
checks section layouts and prints the subtitle rows and movies a pack carries.
`dump` on a pack lists its version and sections. `dump` on an image prints the
product ID, version, checksums, load address and every file with its sector.
`trans strings IMAGE --scan DISC_FILE` lists likely Japanese strings in a disc
file as a starting survey; it is not a decoder.

## Name and install

| Boot | Where the pack goes | Pack must have |
|---|---|---|
| Image on the SD card | Beside the `.cue` or `.iso`, same base name: `Game.cue`, `Game.lang` | Nothing extra |
| Real disc in the drive | `/SAROO/TRANS/<product-id>_<version>.lang`, for example `T-20115G_V1.001.lang` | `DISC`, and no `XTND` |

`dump` on the image prints the product ID and version to use in the second
name; drop the spaces. With a real disc the firmware cannot replace sectors or
send cue signals, so a pack's `FILE`, `FMAP` and `CUES` sections have no effect
there and its code must not depend on them. On an image, a pack with `FMAP` or
`XTND` needs firmware that supports them; older firmware boots the game
untranslated instead. The
extension, the earlier `.eng` name and which firmware reads which are in
[FORMAT.md](FORMAT.md#file-name-and-location).

## What a passing build shows

A pack that passes `check` is well formed and matches the disc. That says
nothing about whether its code runs or its text appears. Record emulator runs
and hardware tests as separate results, for the exact pack and disc revision,
as [AGENTS.md](../AGENTS.md) and the playbook require.
