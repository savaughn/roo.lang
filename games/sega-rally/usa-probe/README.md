# Sega Rally (USA) timing probe

Kangaroo pack that hooks the game's master SH-2 (RAM patches with checked original bytes, `jmp` to a stub in the pack
window at 0x02800000) and logs to cart SDRAM at 0x02810000. Layout and record formats: `probe.h`. Hooks and stubs:
`hooks.S`; logic: `probe.c`; address tables are generated per image by `build.py` (patches.h) and verified identical
across images. Build: `python3 build.py --help`; it packs one `.lang` per `NAME=cue` and cross-checks MTCH/ENTR against
the image. Decoder and hardware procedure: segarally2 `re/work/r8/` (decode_probe.py, README.md).
