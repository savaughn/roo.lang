# Custom-startup executable example

This contributor project builds the Japanese Sega Rally revision
`GS-9047 V1.000`. All game-specific facts and translated blocks belong to the
project. It uses the existing contributor assembly in
`games/sega-rally/disc_entry.S`, embeds its original entry bytes and six checked
pointer changes, and links four reviewed English compressed blocks into the
same ELF. It supplies its own startup and has no `roo_main`, SDK boot object,
adapter manifest, subtitle interface or game registration.

From the repository root, with a configured SH-2 toolchain:

```sh
export CROSS_COMPILE=/path/to/bin/sh-elf-
python3 sdk/examples/sega-rally/build.py \
  --image '/path/to/Sega Rally Championship (Japan).cue' \
  --menu build/sega-rally/menu-v4/SCRL_SLT.DAT \
  --backup build/sega-rally/menu-v6/BACKUP.DAT \
  --out build/my-sega-rally-executable
```

The two input files are reviewed localized game-format assets produced by the
game's existing tools, not SDK presets or bundled game media. Supply the real
paths when those generated files are absent. The example verifies the exact
original executable identity/hash and source pointer bytes. Its generated
assembly, ELF, target fingerprint, input audit and `.lang` remain in the output
directory; an existing directory is never overwritten.

Internally it calls only:

```sh
python3 tools/trans compile --no-startup /path/to/translation.S -o /path/to/translation.elf
python3 tools/trans pack --elf /path/to/translation.elf \
  --image '/path/to/Sega Rally Championship (Japan).cue' \
  --target /path/to/target.json --physical-disc -o /path/to/translation.lang
```

The SDK packager reads the ELF's load segments, zeroes BSS, and wraps the
executable in the existing firmware container. It does not interpret this
program's patch table or localized asset format. In this example, the full
BLOB is byte-identical to the flattened ELF. The optional physical-disc marker
has no mode word (`0xffffffff`) because the custom program needs none. That
marker is a capability declaration; this example has not been tested on a
physical Saturn.

The current host firmware emulator accepted the exact pack, executed the
custom startup, restored the original entry, and installed all six pointer
values from the linked program. A complete cartridge-memory dump matched the
ELF bytes. This confirms code loading and pointer changes; it does not by
itself establish every translated screen or gameplay route. See
[SDK validation](../../VALIDATION.md) for exact artifacts and evidence.
