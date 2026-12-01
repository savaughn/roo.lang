# Executable translation SDK

This SDK is an optional starting point for a game-specific executable. A
contributor owns the C or assembly, translated assets, and build process. The
firmware recognizes the existing `MTCH`, `ENTR`, and `BLOB` pack sections; it
does not interpret the executable's code or data. No game adapter, renderer,
subtitle schema, or AI service is required. The generic editor and pack format
do not need a per-game registration.

The sample project is a boot smoke test, not a translation or evidence that a
game's text, graphics, or movie hooks work. Verify the exact game revision,
inspect and preserve original media, and develop the game-specific hooks and
assets in your project. Do not reuse offsets or code from another game's
revision without establishing their provenance and verifying them for the
target disc.

## Start an optional project

From the repository root, initialize a new directory against the exact local
disc image (CUE or another supported image):

```sh
python3 tools/trans sdk-init games/my-game --image /path/to/game.cue
cd games/my-game
```

This creates `translation.c`, `target.json`, `build.py`, and a project README.
Initialization refuses to overwrite an existing directory. The starter
records an exact disc fingerprint, including disc identity, IP checksum, and
the first-read file's name, location, size, hash, and load address.

Set `CROSS_COMPILE` to the prefix for the chosen SH-2 toolchain, then build and
pack with:

```sh
export CROSS_COMPILE=/path/to/toolchain/sh-elf-
python3 build.py --image /path/to/game.cue --out build
```

The generated script uses the SDK checkout path captured at initialization.
Set `ROO_LANG` to another checkout's root to override it after moving the
project. Existing outputs are not overwritten; choose a fresh `--out` path to
rebuild. The captured `target.json` must match the image passed to the build.

You can record a fingerprint separately:

```sh
python3 tools/trans fingerprint /path/to/game.cue -o target.json
```

## Build choices

`tools/trans compile` is a convenience, not a required build system. It accepts
C, assembly, or a mixture, invokes the configured compiler with SH-2 and
freestanding flags, and emits an ELF plus a build audit JSON. For example:

```sh
python3 tools/trans compile translation.c -o build/translation.elf
```

The default build links the optional SDK startup and small helpers. With
`--no-startup`, provide your own `_start` and do not expect `roo_main` or
`roo_boot_info` to exist. You may instead use your own toolchain, linker script,
or build system and pass its compatible ELF to `pack`.

The ELF packer accepts a fully linked 32-bit, big-endian SH-2 executable with
SH-1/SH-2 instruction-set flags (the assembler may mark subset-only code
as SH-1), an entry point at `0x02800000`, and load-segment physical
addresses equal to virtual addresses. It flattens loadable segments and zeroes
BSS. Section headers and symbols are optional for custom executables. Keep
the symbol table when using SDK startup, so the packager can fill its boot
object. Dynamic linking and retained relocations for allocated sections are
unsupported; fully link without `--emit-relocs`. The flattened image must fit in the
8 MiB BLOB window beginning at `0x02800000`. This is a firmware platform limit,
not a claim about available RAM or compatibility on every Saturn setup.

## Firmware handoff and optional startup

The standard startup is one optional way to run a translation once at boot.
Firmware transfers through the game's verified first-read entry trampoline
into the BLOB at `0x02800000`. Startup saves registers, PR, MACH, MACL, and SR;
masks interrupts; marks the boot status started; restores the game's original
12 entry bytes through an uncached address; calls `roo_main`; marks completion;
purges the master SH-2 cache; restores saved state; and resumes at the game's
original entry. No C library is provided. The optional helpers are limited to
small memory operations and byte-patch/cache helpers.

The optional `struct roo_boot_info` in [include/roo.h](include/roo.h) is 48
bytes of native big-endian SH-2 data. Its layout is:

| Offset | Size | Field |
| ---: | ---: | --- |
| 0 | 4 | magic (`0x524f4f31`, `ROO1`) |
| 4 | 4 | structure size (48) |
| 8 | 4 | original game entry address |
| 12 | 4 | flattened BLOB size |
| 16 | 12 | original game entry bytes |
| 28 | 4 | mode word (zero on image boot; firmware sets one on physical-disc boot) |
| 32 | 4 | volatile status: `ROO_BOOT_STARTED` or `ROO_BOOT_DONE` |
| 36 | 12 | three volatile user words for contributor diagnostics |

The packager fills these fields only when it finds the SDK boot-info object.
Custom startup is free to use another design and does not need `roo_main` or
this structure. In that case the custom code is responsible for its own game
resume behavior. A successful build or pack check does not show that the
translation hooks run correctly in an emulator or on hardware.

## Pack an executable

The starter invokes the generic pack command with the recorded target. The
basic form is:

```sh
python3 tools/trans pack --elf build/translation.elf \
  --image /path/to/game.cue --target target.json -o build/translation.lang
```

The pack command validates the image fingerprint when `--target` is given,
locates the firmware first-read entry, creates the standard boot sections,
then checks the candidate pack against the matching image. A successful check
means the pack's structure and disc match were checked; emulator and hardware
verification are not implied.

Optional pack inputs:

* `--file DISC_FILE=PATH` replaces an existing disc file only when the
  replacement has the exact original byte size. This produces an FMAP v2
  sector replacement map. It cannot be combined with a physical-disc pack.
* `--section TAG=PATH` adds a four-character printable opaque section. The
  firmware does not assign semantics to custom sections.
* `--physical-disc` declares physical-disc mode and adds a `DISC` section for
  the standard startup (or a no-mode-word marker for custom startup). It
  does not supply replacement sectors or MCU cue writes; physical-disc packs cannot use `--file` replacements.

Every pack is bound to the exact image details stored in `MTCH` and `ENTR`.
Use the matching revision and inspect the generated pack audit JSON when
recording results. Keep claims separate: a source review, structural pack
check, emulator run, and hardware test are different kinds of evidence.

## Install and inspect

For image boot, place the resulting `.lang` beside the matching `.cue` or `.iso`
with the same base name, using firmware that supports the emitted SRTR version.
A pack with FMAP requires version 2 loader support. Physical-disc installation
uses the firmware's physical-disc pack feature and needs a compatible runtime;
a `DISC` marker alone does not verify that runtime on hardware.

The [custom-startup Sega Rally example](examples/sega-rally/README.md) links
reviewed translated assets into its own assembly program and uses only the ELF
packager. See [validation](VALIDATION.md) for exact host/emulator evidence and
remaining hardware/visual checks.

## Scope of this SDK

This SDK supplies an executable packaging route and optional startup helpers;
it does not prescribe a translation architecture. A game project may use any
verified technique its authors can implement, including custom C/assembly,
binary data, fonts, graphics, or other assets. The generic firmware loader
continues to treat BLOB as opaque bytes. Existing adapter and localization
commands remain optional historical conveniences for projects that choose
them; they are not a prerequisite for a new game or this SDK workflow.

No model or AI workflow is required. If one is used for translation work, the
contributor remains responsible for reviewing wording and verifying it against
the supplied game material.
