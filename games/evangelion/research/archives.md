# Native storage, records, and font investigation

Target: original GS-9051 V1.005 executable `0000.PRG`, loaded at `0x06004000`. This work is static analysis plus one comparison against the parent's stock headless emulator memory dump. It does not establish an English dialogue runtime or hardware behavior.

## What the disc does and does not contain

The ISO directory has 719 entries. Only 101 lie on the first MODE1 track; the second MODE2 track contains the remaining 618 entries. The movie investigation independently extracted those 618 as 309 FILM videos and 309 FORM/AIFF/APCM companions. Do not use `.CPK` extension alone as a format identifier: it names sound drivers, sound-bank candidates, raw graphics candidates, and actual FILM movies on this disc.

The first-track assets are `0000.PRG`, `1000.CPK` through `1012.CPK`, `2000.CPK` through `2039.CPK`, and `2500.CPK` through `2546.CPK`. There is no separately named script, message, font, or archive bank in that inventory. This is negative evidence, not proof that no native Japanese text exists: data can be embedded in the executable or graphics, and a Japanese message/glyph consumer has not been identified.

`1000.CPK` is a 95,028-byte 68000 sound driver image rather than a text archive: its header has a longword offset table, its code at file `0x1000` begins `46fc2700` (68k `move.w #0x2700,sr`), and its embedded identifiers include a 1995 sound-driver version/sample label. The codepaths investigation traces its load and sound copy. `1001`–`1012` have a common header and smooth waveform-like tail data; the probe deliberately calls them **sound-bank candidates**, since this investigation did not trace their SCSP consumer. Do not reinterpret their binary command-like bytes as dialogue control codes.

`2011.CPK` and `2012.CPK` begin FORM/AIFF and contain APCM chunks. Several other 2000/2500 assets are raw indexed-graphics candidates. `2005.CPK` is 446,528 bytes, and the executable investigation found a direct load to VDP1 VRAM. A targeted static diagnostic render of `2005.CPK` showed a recognizable EVANGELION star/title-logo shape. Its trial stride/color interpretation is unverified; this identifies likely title artwork, not a texture layout or Japanese menu. A raw asset's full size is not a native English memory requirement. Texture dimensions/offsets must be recovered before selecting a translated subtexture.

No generic PAC/LZ decompressor or dialogue control-record format was established. An archive unpacker would currently invent structure. No native SJIS/EUC-JP Japanese string was confirmed: searches for a small set of common UI/character words found none in the executable or 1000-series assets. This is explicitly an incomplete encoding search, not a full script census. Random instruction/table bytes also form superficially valid SJIS and were rejected as evidence.

## Verified embedded ASCII debug font

The executable contains an uncompressed 128-glyph 8×8, 1-bit font at file `0x1195c` / Saturn `0x0601595c`, exactly 1,024 bytes, ending at file `0x11d5c`. ASCII indexing is supported by independently recognizable glyph shapes at `base + character*8`: `!` has rows `08 08 08 08 00 00 08 00`, `A` has `18 24 42 7e 42 42 42 00`, and `a` has `00 00 3c 04 3c 44 3a 00`. These short rows are checks in the metadata probe, not a redistributed font asset.

Source-backed conversion path:

- `0x0601553e` loads source `0x0601595c` into r4; `0x06015540` sets r5 to 128; destination is `0x25e60000`.
- `0x0601554c` calls `0x060155c6`.
- At `0x060155c8` the expansion loops eight rows per glyph. It consumes one byte per row at `0x060155ca`, shifts the eight source bits and emits four words (eight pixels) through `0x060155e2`; glyph count decrements at `0x060155ee`.
- Result: 1,024 resident source bytes become 8,192 bytes of 8-bit VDP2 character data. The same initializer also expands three additional 1-bit glyphs at `0x06015d5c`, and converts 24 4-bit glyphs from `0x06015d74` through `0x060155f6`.

The codepaths agent independently identifies an ASCII debug renderer at `0x06010560`. This font is a useful first-English **debug/UI proof** and a possible resource, but it is not a verified Japanese dialogue font. Its 8×8 size may be unsuitable for production subtitles.

The parent's `build/evangelion/run-stock-40/high.bin` retains the exact original 1,024 font bytes at high-RAM offset `0x1595c`. This establishes presence at that one stock run checkpoint. It does not prove VRAM contents, permanent lifetime, or all scene transitions.

A compact byte map at `0x0605fce8` initially looked like a font map. Consumer tracing by the codepaths agent rejected that hypothesis: `0x06036a58` feeds IDs into `0x06037014` and counts truthy results against collection-like thresholds. It must not be used as a Japanese character encoding.

## Reproduce

From the repository root, after the parent's source extraction:

```sh
python3 games/evangelion/research/archive_probe.py \
  --files build/evangelion/files \
  --high build/evangelion/run-stock-40/high.bin \
  --out build/evangelion/archive-repeat.json
```

Omit `--high` if no matching dump exists. The probe requires the exact executable SHA-256, checks three independent ASCII glyph shapes, computes source/expanded font budgets, hashes/classifies the 101 first-track files, and optionally asserts the font is unchanged in high RAM. `archives.json` is the metadata output from the executed probe. It contains no game payload bytes. Full local disassembly is ignored at `build/evangelion/archives/prg.dis` and can be regenerated with the installed SH-2 objdump.

## Next bounded experiments

1. Follow the existing ASCII renderer/VDP2 initializer and invoke a short independently authored English debug message at a verified reachable title callback. Capture command/RAM/VRAM state and assert expected character-name words. This proves an English display mechanism without pretending to translate dialogue.
2. Recover descriptors for the texture asset `2005.CPK` and identify a specific Japanese title/menu texture by static source rendering. Replace only that independently authored texture through the native completed-load boundary, preserving all unrelated texture offsets and palettes. A whole replacement-file size is not the required resident budget.
3. Determine whether speech captions are absent or baked into FILM video, using selected source frames and consumer tracing; a movie-ID/frame-clock subtitle path remains separate from native menu textures.

No source media/audio was uploaded, no game payload was committed, no emulator screenshots were taken, and no hardware test was performed by this investigation.
