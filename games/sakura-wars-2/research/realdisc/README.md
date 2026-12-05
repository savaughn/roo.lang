# Physical-disc packs: loader hook and reload handling

2026-11-30. GS-9169 V1.004 (Rev A), `SAKURA.BIN` SHA-256 `d99677c9...81343b0f`,
load address `0x06005000`, byte-identical on the three discs. Static
disassembly (`build/sakura-wars-2/runtime/sakura.dis`) plus emulator runs.
Nothing here has run on a console.

A real disc feeds the game its own sectors, so the SD-image packs' sector
replacement does nothing. The firmware applies a pack to a real disc only if
it has `DISC`, and then loads just the BLOB into cart RAM at `0x02800000` and
writes the entry jump. These packs carry the rebuilt English banks in the BLOB
and swap one in after the game's own read of the Japanese bank.

Runtime: [`../../runtime/disc.c`](../../runtime/disc.c). Builder:
[`../../tools/build_disc.py`](../../tools/build_disc.py).

## How the game loads an SK bank

| What | Where | Note |
|---|---|---|
| Bank loader | `0x06029894(index)` | 4 callers (`0x0601126c`, `0x06031c44`, `0x06031d60`, `0x06031e44`, literals) |
| Name table | `0x0607c8f4` | 108 entries of 8 bytes (chapter word, name pointer): `SK0101.BIN` ... `SK1308.BIN`, `SKCM01`-`SKCM08`. Only `0x060298dc` refers to it |
| Whole-file reader | `0x06008558(name, dest)` | Synchronous: name to file id, open, read all sectors, close, returns the byte count. 6 callers; the bank loader reaches it through the literal at `0x060298e0` |
| Read buffer | `0x060c0000` | Fixed. The loader ignores the reader's return value |
| After the read | `0x06029934` state machine | Queues the copies of script/text to `0x00210000` and font to VRAM `0x25c0d000` from the bank's own header (see `../renderer/README.md`) |

`0x060298f0` is the twin loader for `STORYnn.BIN` (table `0x0607cc54`); it has
its own literal and is not touched. `SK0000.BIN` is in no name table and no
program on any disc names it: it is a two-line developer test bank that
nothing loads, so the packs leave it out.

## The hook

The literal at `0x060298e0` (`0x06008558`) is pointed at `sw2_bank_load` in
cart RAM. That function calls the game's reader unchanged, so the drive, the
error path and the timing of the read stay the game's own. Then, if the
destination is `0x060c0000` and the name is in the pack's table, it compares
the first 24 bytes (the six section offsets) and a 32-bit sum of the first
2,048 bytes of what was read with the Japanese bank the English one was built
from. Only on a match does it copy the English bank over the buffer. A bank
the pack does not carry, or a file that is not the expected original, is left
as read.

One 4-byte data patch, no code moved, the reader's return value passed through.

## Size and buffer

English banks are not the size of the originals: on disc 1, 21 of 29 are
larger, by up to 19,620 bytes (SK1304, 44,464 to 64,084). So the copy can
write past the end of what the game just read. The bound used:

- The buffer is one fixed address for every bank and the game's own largest
  bank read into it is 127 sectors (260,096 bytes, to `0x060ff800`).
- The largest English bank is 239,420 bytes (SK0402); disc 2 238,304, disc 3
  150,840. `build_disc.py` refuses a bank over 127 sectors.
- The game sizes its two copies from the bank header, so it does not need the
  file size (the SD packs already rely on this: they load the same grown banks
  into the same buffer from a repointed directory record).

Other code has literals inside `0x060c0000`-`0x060fffff` (`0x060cc000`,
`0x060d0000`, `0x060e0000`, `0x060f0000`, `0x060fe000` ...). Whether any of
those holds data across a bank load was not traced; the argument above is that
the game itself overwrites the whole range when it loads its largest bank.
This exposure is the same as on the SD-image route.

## Why the hook has to be put back

`SAKURA.BIN` is not resident. The battle program `SAKURA2/0.SLG` and the ten
`SAKURA3/0000*.BIN` programs are loaded over it at `0x06005000`, and each
reads `SAKURA.BIN` back from the disc when it ends. On a real disc that copy
is the unpatched original, so a hook installed once at boot would be gone
after the first battle and the rest of the game would be Japanese.

Every switch goes through one 214-byte position-dependent copier that runs at
`0x06003800`: mask interrupts, purge the cache, clear `0x06005000`-`0x060ffffc`,
copy `r6` longs from `r4` (`0x00204000`) to `r5` (`0x06005000`), set the stack
to `0x06002000`, `jmp @r7` (`0x06005010`, the warm entry, which does not clear
`0x06003000`-`0x06004000`). Each program carries the image (SAKURA.BIN at
`0x06075170`) and copies it to `0x06003800` itself: SAKURA.BIN in its init
(`0x0600a50c`), `0.SLG` right before it calls it (`0x0600c216`). All twelve
programs on disc 1, twelve on disc 2 and three on disc 3 (SAKURA.BIN, 0.SLG,
0000ENDI.BIN) hold the identical image once, long aligned (`build_disc.py`
checks this for every program that names `SAKURA.BIN` and fails the build
otherwise).

The runtime patches the image, wherever it finds it:

| Offset | Was | Now |
|---|---|---|
| `0x2c` | `.long 0x06003852` (entry `0x06003820`) | `.long 0x06003840`: that entry ran a second copy of the same code |
| `0x4e` | `jmp @r7` | `mov.l 0x06003854,r0` |
| `0x50` | `nop` | `jmp @r0` |
| `0x52` | (second copy) | `nop` |
| `0x54` | (second copy) | `.long sw2_copier_tail` |

`sw2_copier_tail` calls `sw2_install` and then jumps to `r7` as the copier
would have. `sw2_install` runs at boot and after every switch, with whatever
program is now at `0x06005000`:

1. It scans the 0xc0000 bytes at `0x06005000` on long boundaries for the
   unmodified 214-byte image and patches each one, and the live copy at
   `0x06003800` if that is still unmodified. This keeps the chain through
   programs that are not SAKURA.BIN.
2. If the program is SAKURA.BIN, with every checked site unchanged (reader
   prologue, the loader's call site and its three literals, the first name
   table entry and its string, the copier image), it sets the reader literal.
   If any differs it sets nothing in SAKURA.BIN.

A program without the image breaks the chain: the next SAKURA.BIN is
unhooked and shows Japanese. Nothing is written without an exact match.

## Emulator evidence (2026-11-30)

Pack `build/sakura-wars-2/pack/realdisc-d1-v1/sakura-wars-2-disc1-realdisc.eng`,
SHA-256 `5c7429eb75aa5290931ca307333c479a7a59281e9b722b9a919dba4d5dab2505`
(the first build, `realdisc-d1-t1`, is byte-identical and is the one the runs
name). Unmodified disc 1 image in every run; the pack has no `FMAP`.
`run_first_scene.sh` holds the common inputs; outputs are under
`build/sakura-wars-2/realdisc/` (regenerable).

| Run | Backend | What was done | Result |
|---|---|---|---|
| `run1`, `run2` | saroo, `--pack` | Boot to the first scene | MCU log `0 runs, 0 sectors`; SK0101 English in the box (`pack-d1-v1-saroo-run1.png`); literal `0x060298e0` = `sw2_bank_load`; live copier and its source patched; counters 1 install, 1 swap, 0 refused |
| `stock1` | stock, `--cart saroo` | BLOB bytes loaded at `0x02800000` at 1 s, the firmware's 12-byte entry jump written at `0x06005000` at 10.75 s (file in RAM at 10.5 s, game running by 11.5 s) | Mednafen's own CD block. Same English through three messages (`pack-d1-v1-stock-run.png`); entry bytes restored, status `DONE` |
| `run7-0103` | saroo | Name pointer of table entry 0 set to `SK0103.BIN` at 20 s, so the first scene loads SK0103 | The game read the Japanese SK0103 and the pack swapped it: Ogami's room and the Kinematron scene with Kohran in English, about ten messages (`pack-d1-v1-sk0103-run7.png`). The same poke with SK0102 gave a black screen and with SK0104/SK0201 the Start presses opened the settings page; their swaps are counted but no text was seen |
| `run3` | saroo | Main task state (`[0x0608d2ac]+0x11` = `0x0608dced`) set to 7 at 100 s, which launches `0.SLG` | `0.SLG` at `0x06005000`, its copier image at `0x0602d194` patched, live copier still patched |
| `run4`, `run5` | saroo | As `run3`, then `0.SLG` task state (`[0x06033fdc]+0x11` = `0x06031e91`) set to 3 at 135 s, which makes it read SAKURA.BIN back | Title screen at 150 s, 2 installs, literal set again; new game from the title shows SK0101 English again and advances (`pack-d1-v1-reload-run5.png`), 2 swaps |
| `boot-d2`, `boot-d3` | saroo | Disc 2 and 3 images with their own packs, 60 s | Packs load, 1 install, title screen. No bank is reachable without a save |

The pokes in `run3`-`run7` are navigation aids for the emulator, not part of
the pack. `--load` on the stock backend can write the `0x02800000` window when
the cart is `saroo`.

Not shown: a battle played and ended normally, a mini-game program
(`0000*.BIN`) round trip, any bank beyond SK0101/SK0103 on screen, discs 2
and 3 past the title, the firmware's disc-mode load of this pack in the STM32
emulator (its checks were read against the pack's sections: version 1, `DISC`
4 bytes, entry at `0x06005000` inside the first-read file, BLOB under 8 MiB,
mode word offset inside the BLOB), and anything on a console.

## Three discs, one file name

All three discs have the header `GS-9169 V1.004`, so the card has one name
for them: `/SAROO/TRANS/GS-9169_V1.004.eng`.

- MCU, `pack_disc` / `trans_load_disc` / `trans_open` (disc mode): takes that
  file if it exists, has `DISC`, and its `MTCH` product and version equal the
  disc's. It cannot read the disc, so it does not compare the IP CRC. It
  returns the first file that passes; if the `TRANS` file is absent or fails,
  it tries the `.eng` beside each image in the game list, again first match.
- Saturn menu, `disc_pack`: compares the IP CRC of the disc with the one in
  `MTCH` and drops the pack on a mismatch. It does not ask for another file.

The IP CRCs differ (`0480f70d`, `624c361f`, `f6d88b2e`), so one file serves
exactly one disc: the one whose IP CRC is in its `MTCH`. With the disc 1 pack
installed, discs 2 and 3 boot untranslated (the BLOB is still copied to cart
RAM and stays inert). Nothing in a pack can change that.

What works today without a firmware change: one pack per disc, and the file
for the disc about to be played copied to the card under that name. Disc 2
and 3 packs are built for this (`realdisc-d2-v1`, `realdisc-d3-v1`).

One file for all three discs needs two things:

- Pack side, done as a fit test: all 79 loadable banks in one BLOB come to
  8,305,244 bytes, 83,364 under the 8 MiB limit, with no compression
  (`build_disc.py --all-discs`, output `realdisc-all-fit-test`; SK1304 and
  SK1305 are the same English bank carried twice, 64,084 bytes that could be
  shared). No bank name is used on two discs, so the name lookup needs no disc
  number. The MCU would copy 8.3 MB at each boot instead of 1 to 3.8 MB.
- Firmware side, not done (no firmware was changed): the menu's IP CRC test
  has to accept any of the three discs. The smallest change is in
  `disc_pack` (`firmware/saturn/menu.c`): when the CRC differs from `MTCH`,
  accept it if it is in a short list the pack supplies. The list has to reach
  the Saturn without the MCU's help (`mcuapp.bin` has 12 bytes free), for
  example at a fixed place at the start of the BLOB, which is already in cart
  RAM when `disc_pack` runs. The alternative is MCU side: send the IP CRC with
  `MC_PACK_DISC`, compare it in disc mode and try further file names
  (`..._2.eng`, `..._3.eng`); that needs room in `mcuapp.bin`.

## Changing discs during play

The pack check runs only when the cart menu boots a disc. The game does not
hot-swap: at a disc boundary it saves, and the next disc is started from the
BIOS (see `../swap/README.md`: work RAM is cleared and the new disc's
`SAKURA.BIN` is loaded by the BIOS). That start does not go through the cart,
so no entry jump is written and there is no hook: the next disc plays in
Japanese even if the BLOB in cart RAM held its banks. Nothing crashes, because
all hooks live in the RAM that was cleared.

To continue in English: save at the boundary, power off (or reset to the cart
menu), make the next disc's pack the active file, boot the next disc from the
cart menu, load the save. With a one-file pack and the firmware change above,
the file step disappears but the boot through the cart menu stays.

If a different disc is read while the hook is live (lid opened in play), a
bank is swapped only when the bytes just read match the expected Japanese
bank, so a wrong disc gets no English from this pack.
