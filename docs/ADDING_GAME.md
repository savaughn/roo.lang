# Building a translation executable

Contributors own their game's code, translated assets and build process. The
firmware loads a compiled `.lang` program; it does not need a new game-specific
adapter or firmware update. Use any game-specific implementation that fits
the existing Saturn loader, such as text-pointer patches, replacement
compressed assets, a font renderer, or movie hooks.

The [SDK guide](../sdk/README.md) documents the executable format and optional
startup, and [Building a pack](BUILDING_PACKS.md) compares this route with the
others and covers checking and installing. Start a project from the repository root:

```sh
python3 tools/trans sdk-init games/my-game --image '/path/to/game.cue'
cd games/my-game
export CROSS_COMPILE=/path/to/toolchain/bin/sh-elf-
python3 build.py --image '/path/to/game.cue' --out build
```

The generated `translation.c` is a boot smoke test until you implement your
game's translation. Add your own C/assembly, fonts, compressed data or other
assets to that project and extend its build script as needed. You can replace
the entire startup and use your own compiler/build system: `trans pack --elf`
accepts a compatible executable with no SDK callback or metadata symbol.
The [Sega Rally example](../sdk/examples/sega-rally/README.md) demonstrates that
route with a custom assembly startup and linked English asset blocks.

Game-specific implementation stays in the contributor's project. Verify the
exact revision and original bytes, how the game loads or decodes the affected
content, pointer arithmetic, memory ownership, and hook lifetimes. Record that
evidence alongside sources. Do not infer hooks from filenames, editor media,
or addresses from another game or revision.

AI may help investigate the local image, write patch code and asset tools, and
run deterministic compilation/checks. A reusable request is:

```text
Build a self-contained translation executable for my supplied local game image.
Use sdk/README.md and the existing firmware loader. Own all game-specific
implementation in my project; do not modify firmware or require an adapter
framework. Identify the exact revision and trace the relevant content-loading
and rendering paths before installing any patch. Compile my code and reviewed
translated assets into an ELF and use tools/trans pack to create the .lang.
Keep original media and existing packs unchanged. Preserve evidence, source
hashes, output hashes and build commands. Separate pack checks, emulator
observations and physical hardware tests, and report unresolved game facts.
```

A build checks executable/pack structure and the matching disc. It does not
establish translated visuals or complete game compatibility. Test the actual
pack on the relevant routes and label emulator and hardware results separately.
The original game does not need to be rebuilt from source; contributors compile
their patch/runtime code and assets alongside the original binary game.

The older [adapter workflow](LOCALIZATION_CONTRACT.md) remains an optional
historical helper. It is not the contribution model required by the SDK.
