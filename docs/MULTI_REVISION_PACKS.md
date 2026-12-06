# One pack per game: revision variants

Status: implemented 2026-12-03 in the pack format, `tools/`, the Kangaroo MCU
and menu, and Rayearth. Checked in host tests, the STM32 emulator and the
Saturn emulator; not run on a console. This began as a proposal; the design
text below is kept, corrected where the built version differs (see "What
changed from the proposal").

## Problem

A real-disc pack is found as `/SAROO/TRANS/<product-id>_<version>.lang` and is
applied only if the disc's product, version, boot-sector CRC and first-read
CRC all match. A user has to know which pressing they own and find the pack
for exactly that one. Three cases so far:

| Game | What happened |
|---|---|
| Rayearth `GS-9018` | The pack was built for V1.007; the user's disc is V1.006 and was refused. A second pack had to be built |
| Sakura Wars 2 `GS-9169` | All three discs carry the same product and version, so one file name serves one disc at a time |
| Grandia `T-4507G` | Two discs, two versions, two files |

The Rayearth V1.006 and V1.007 packs show how little separates two pressings.
All 298 translated files are byte-identical on both discs, so the 5.7 MB
difference table is the same. Only the first-read program moved: six written
hook sites, sixteen checked sites and seven renderer addresses differ. The two
packs are the same translation stored twice.

## Goal

One file per game, `/SAROO/TRANS/<product-id>.lang`, that the firmware applies
to any pressing or disc the pack knows. A pressing it does not know boots
untranslated, as now. Existing per-version packs keep working unchanged.

## Design

### Pack format: a `VARS` section

A pack keeps its top-level `MTCH` and `ENTR`. They describe variant 0 and are
all that older firmware reads. A new optional section lists every variant:

| `VARS` field | Type | Meaning |
|---|---|---|
| word offset | u32 | Byte offset within BLOB's data of a big-endian u32 variant word, or `0xffffffff` for none |
| count | u32 | Number of variants, 1 to 16 |
| records | count x 56 bytes | For each variant: a 32-byte `MTCH` payload followed by a 24-byte `ENTR` payload, in the existing layouts |

Record 0 must equal the top-level `MTCH` and `ENTR`. The builder leaves the
variant word 0. When the firmware selects variant N it writes N to the word,
the same way it writes the `DISC` mode word today.

The firmware stays game-independent: it picks a record and writes one number.
Everything revision-specific lives in the pack. The pack's stub reads the
variant word and uses that variant's address table for its hooks and checks.
Shared data (text, fonts, captions, difference tables) is stored once.

Loaders that do not know `VARS` ignore it and treat the pack as a
single-revision pack for variant 0.

### Choosing a variant on a real disc

Before variants the Saturn menu sent the disc's 16 product and version bytes,
the MCU found a pack by name and returned its `MTCH` and `ENTR`, and the menu
compared the boot-sector CRC it computed with the one in `MTCH`. The
first-read CRC and the 12 entry bytes are checked later, in RAM, before the
jump is written.

Now:

1. The menu also sends the boot-sector CRC it already computes
   (`PACKLOG_P->disc_crc` in `disc_pack`, `saturn/menu.c`): 4 bytes after the
   16 identity bytes at `MSG_ADDR`, low byte first as `MTCH` stores it. It
   calls `MC_PACK_DISC` with argument 1 to say it did.
2. The MCU looks for `<product-id>_<version>.lang` first, so a specific pack
   still wins, then `<product-id>.lang` if the first is missing or refused,
   then packs beside SD images as before.
3. The MCU compares the 20 bytes with the pack's own `MTCH`, then with each
   `VARS` record in order, and takes the first equal. It copies that record's
   `MTCH` and `ENTR` to `MSG_ADDR`, sets the `DISC` mode word to 1 and writes
   the record index (big-endian) to the variant word. A variant word offset
   outside `BLOB` refuses the pack before `BLOB` is copied.
4. The menu's own CRC compare and the later first-read and entry-byte checks
   are unchanged, now against the chosen record.

No record matches: no pack is applied and the disc boots untranslated. The
refusal is logged only; nothing is shown on screen.

An older menu calls with argument 0 and sends no CRC. The MCU then compares 16
bytes and returns the first record with that identity, which is the earlier
behaviour; the menu's compare refuses it if the CRC is wrong.

This selects correctly for all three cases above. Rayearth's pressings differ
in version. Sakura Wars 2's discs share product and version but have
different boot-sector CRCs. Grandia's discs differ in version.

### What the pack's runtime has to do

Each real-disc runtime today has its addresses compiled in, one build per
revision (Rayearth uses `-DRAYEARTH_V1006`). For a multi-variant pack:

- Addresses move into a table with one row per variant, indexed by the
  variant word.
- The stub checks the original bytes at that variant's sites before writing
  anything and fails closed as a group, as now.
- The builder checks, per variant image, every hook site and that each
  translated file is byte-identical to the one the shared data was made
  against. If a file differs on some pressing, that pressing needs its own
  data for that file, or it is left out of the pack.

Multi-disc games use the same table: a row per disc, each naming the banks or
files that disc loads.

### Tools

- `trans dump` lists variants. `trans check PACK IMAGE` reports which variant
  the image matches and checks that one.
- A game builder takes several images (`--image` repeated) and writes one
  pack. Building for one image still gives a pack without `VARS`.
- Finding a new pressing's addresses is builder-side work that needs that
  pressing's image once. Rayearth's were found by matching code between
  revisions (`build/rayearth/realdisc/research/map_rev.py`), then compared
  routine by routine. That method should be moved under `tools/` and reused.

## Firmware cost

Measured (the proposal estimated 150 to 250 bytes for `VARS` and 40 to 80 for
the second name):

| Image | Before | After | Limit |
|---|---|---|---|
| `mcuapp.bin` | 64,596 bytes | 64,888 bytes (+292) | 65,536; 648 free |
| `ssfirm` code and data | | +32 bytes | image ends at `0x0201d0c4`, limit `0x02020000`; 12,092 bytes free |

`ssfirm.bin` stays 484,246 bytes. The scan of packs beside SD images for a
real disc (`pack_disc` in `mcu/main.c`) was kept; everything fitted.

Kangaroo's cart loader for a stock Saturn (`firmware/cartloader/`) was not
changed. It takes `MTCH` and `ENTR` from a pack at build time (`cartpack.py`)
and has no file lookup, so it treats a `VARS` pack as its variant 0 only.
Supporting variants there would mean one `PACKS.BIN` entry per variant and
writing the variant word in `loader.c`.

## Limits and risks

- **One BLOB, 8 MiB.** All variants share it. Sakura Wars 2's three discs
  together measured 8,305,244 bytes, 83 KB under the cap, with no room to
  grow. If that is too tight, the alternative is one product-named file whose
  variants point at separate BLOB sections, which costs more firmware.
- **Shared data is not guaranteed.** Rayearth's translated files were
  identical across pressings. A game whose data files changed between
  pressings needs per-variant data for those files.
- **An unknown pressing is still untranslated.** The user-facing gain is that
  the pack name no longer depends on the pressing, and the boot log already
  records the disc's identity and CRC (`PACKLOG`), so a report of an
  unsupported pressing carries what is needed to add it.
- **Disc swap.** The check runs at boot only. A multi-disc pack has to cope
  with the next disc itself, as the single-disc packs already must.
- **SD-image packs were out of scope for the first version.** Their `FMAP`
  runs carry CRCs of the original sectors, and the entry sector differs per
  pressing, so one sector-replacement pack for several pressings needs
  per-variant runs. Added 2026-12-06: see "SD-image variants" below.

## Order of work

Steps 1 to 3 are done except the console run. Step 5 is done in the format,
tools and firmware, with no game pack built yet. Step 4 is not done.

1. Format and tools: `VARS` in `docs/FORMAT.md`, `trans dump`, `trans check`,
   a serializer, host tests.
2. Firmware: MCU selection and the product-only name; menu sends the CRC.
   Test in the STM32 emulator with a two-variant test pack (right variant
   chosen, word written, unknown CRC refused, old menu argument 0, old pack
   without `VARS`), then `ssrun`.
3. Rayearth as the first user: one `GS-9018.lang` for V1.006 and V1.007,
   checked in the emulator against both images, then on the user's V1.006
   disc.
4. Sakura Wars 2 (three discs, BLOB size permitting) and Grandia (two discs).
5. Variants for SD-image packs.

## SD-image variants

Added 2026-12-06. Checked in host tests and the STM32 emulator; not run in the
Saturn emulator or on a console, and no game pack uses it yet.

An SD image picks its variant as a disc does, but the MCU does all of it
because it reads the image itself. It runs the whole identity check against
the pack's own `MTCH` and `ENTR`, then against each `VARS` record, takes the
first that passes and writes its index to the variant word. Such a pack needs
no `DISC` section.

A `VMAP` section gives each variant its own run table and `XTND` count
(`docs/FORMAT.md`). The replacement sectors stay in `FMAP` and are stored
once when pressings share them. Only the selected variant's runs are checked
and served. A `VARS` pack without `VMAP` uses the plain `FMAP` for every
variant, which is enough when the replaced sectors sit at the same place on
every pressing.

- Tools: `trans merge OUT --pack PACK IMAGE [--pack PACK IMAGE ...]
  [--variant-word OFFSET|none]` joins packs built per pressing into one. It
  checks each pack against its own image first. Every section but `MTCH`,
  `ENTR`, `FMAP` and `XTND` must be the same in all of them, so the runtime
  has to be built once with a table of addresses per variant, as for a disc
  pack. The entry address and the 12 entry bytes must also be the same.
  `trans check` validates the matching variant's runs and `trans dump` shows
  how much data the variants share. `tests/test_vmap.py`: 30 host tests, pass.
- Sharing is by run: a run's data is reused when the same bytes are already
  stored at a sector boundary, whole or inside a longer run. A longer run
  that contains an earlier shorter one is stored again in full.
- Firmware: `mcuapp.bin` 64,888 to 65,056 bytes (+168); 480 free. `ssfirm` is
  unchanged. The verified-sector marker is now named from the pack's path and
  the image's IP CRC, so one pack is verified once per pressing; markers from
  older firmware are not found and each pack is verified once more.
- Firmware test: `emu/vmap_test.py` in the saroo-macos repository, 161 checks,
  pass; with `ROO_LANG` set to this checkout it also loads two `trans merge`
  packs (168 checks). `emu/vars_test.py` (49) and `emu/fwtest.py` pass on the
  same build.
- Not done: a game pack with SD variants; Automatic lookup of one pack file
  for several discs in one folder (each image still needs a pack with its own
  base name, or a saved choice in the picker); variants in the cart loader.

## Decided

- 2026-12-03, user: the product-only file name is accepted
  (`/SAROO/TRANS/GS-9018.lang` for Rayearth). The card's file system does not
  distinguish case, so `gs-9018.lang` is the same file.
- 2026-12-03, user: the version-specific `<id>_<version>.lang` wins over
  `<id>.lang`.
- 2026-12-03, user: an unsupported pressing is logged only, with no on-screen
  message.
- 2026-12-03, user: Sakura Wars 2 and Grandia stay separate files for now, so
  the 83 KB BLOB headroom question for a single Sakura Wars 2 file is not
  decided.
- 2026-12-03, user: one shared variant word, not a per-variant `DISC` word.

## What changed from the proposal

- With argument 1 the MCU's 20-byte compare also applies to a pack without
  `VARS`. The proposal had the MCU match 16 bytes and leave the CRC to the
  menu. Now a version-named pack for a different disc with the same product and
  version (Sakura Wars 2's discs) is refused by the MCU and the lookup falls
  through to `<product-id>.lang`. The menu's own CRC compare is unchanged. For
  such a disc the boot log's `pack:` line now shows lookup 3 with pack 0 (no
  pack) where it used to show lookup 4 with the pack's CRC.
- The scan of packs beside SD images was not given up.
- The MCU also sets the `DISC` mode word to 1 and refuses a variant word offset
  outside `BLOB` before copying it.
- The open questions were answered (see "Decided").

## Status and evidence

All dated 2026-12-03.

- Format and tools: `VARS` is in `docs/FORMAT.md`. `tools/eng_fmap.py` has
  `vars_payload` and `parse_vars`; `tools/trans build` takes manifest keys
  `variant_images` and `variant_word_offset` and `--variant-image`; `trans dump`
  lists variants; `trans check PACK IMAGE` prints `Variant N of M` and checks
  that record. A one-image build has no `VARS`. `tests/test_vars.py`: 15 host
  tests, pass.
- Firmware test: `emu/vars_test.py` in the saroo-macos repository (STM32
  emulator; run as `emu/.venv/bin/python vars_test.py MCUAPP.bin` from `emu/`).
  49 checks pass on the new build; on the unchanged build 23 of them fail (the
  `VARS`, product-only-name and argument-1 ones). It covers: a two-variant pack
  picks by CRC and writes the word; same identity with different CRCs; unknown
  CRC refused; argument 0 returns the first record with the identity; a pack
  without `VARS` unchanged; version-specific name wins and a refused one falls
  through; malformed `VARS`; a `VARS` pack beside an image. `emu/fwtest.py` was
  not run (stale failures). The `ssrun` real-disc path is not exercised by
  `--pack` (the stock backend ignores it), so the menu-to-MCU call was not run
  end to end in an emulator; the menu change is 32 bytes of code checked by
  reading.
- Rayearth: one `GS-9018.lang` (5,931,316 bytes) with two variants, V1.007 as
  variant 0 and V1.006 as variant 1. `trans check` accepts it against the
  Redump V1.007 and V1.006 images. In the Saturn emulator (`ssrun --backend
  stock`) both images boot with the hooks installed and English text on screen,
  and a forced wrong variant is refused with the game still booting. One room
  and one dialogue box were run; no later stage. Details, hashes and the build
  command are in `games/rayearth/README.md`, "One pack for both pressings".
- SD card: `/SAROO/TRANS/GS-9018.lang` and the new `mcuapp.bin` and `ssfirm.bin`
  were copied and compared. `GS-9018_V1.006.lang` and `GS-9018_V1.007.lang` are
  still on the card. The firmware tries a version-named pack first, so
  `GS-9018.lang` is used only after those two are renamed or removed (for
  example to `.lang.off`).
- Not run on a console: neither the new firmware nor the pack has been reported
  working on hardware.
- Not done: Sakura Wars 2 and Grandia variants; `FMAP` (SD-image) variants;
  variant support in the cart loader; moving `map_rev.py` under `tools/`.
