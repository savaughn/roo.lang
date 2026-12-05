# Dialogue renderer trace: GS-9169 V1.004 disc 1

2026-11-08. Original Rev A disc 1 in the stock-backend emulator
(`ssrun --backend stock --fast`, BIOS `sega_101.bin`), plus the static
disassembly in `build/sakura-wars-2/runtime/sakura.dis` (base `0x06005000`).
Emulator only. No English shown, no pack, no hardware.

## Reaching the first dialogue

Start presses every 4 s from 30 s to 62 s (`--press T:start:0.2`) pass the
title, new game and the chapter card (第一話 花萌える帝都). Yoneda's first
line (SK0101 message 1) is typing at about 78-80 s and complete by 84 s.
A Start press during dialogue opens the item/option menu, so stop pressing
after 62 s.

## Where a bank goes at run time (observed in RAM dumps at 86 s)

| What | Address | Evidence |
|---|---|---|
| Bank file read buffer | `0x060C0000` | literal at `0x060299F4`; header words read from it |
| Script + message table + words (file bytes below the font offset) | copied to `0x00210000` | byte match of SK0101 header, script, table and words in the low-RAM dump |
| Font cells | copied to VDP1 VRAM `0x25C0D000` | all 600 cells byte-identical there; literal at `0x06029A08` |
| Copy job record | `0x060A81F0` | holds source `0x060D0584`, destination `0x25C0D000`, count `0x4B00` longs |
| Message words pointer | `0x060A8234` = `0x00217418` | |
| Message table pointer | `0x060A8260` = `0x00216754` | |
| Script pointer | `0x060A8240` = `0x00210518` | |

The loader step around `0x06029966`-`0x060299BC` queues two copies with
`0x060324AC`: header word 4 / 4 longs to `0x00210000`, then header word 5 / 4
longs from buffer + header word 4 to `0x25C0D000`. The read buffer is reused
afterwards (no font cells left in high RAM at 86 s). The buffer runs to the
end of high work RAM, so a bank cannot exceed `0x40000` bytes there (largest
original is 260,088). VDP1 VRAM directly after SK0101's 600 cells was in use
by other data; the largest original font is 971 cells, so space beyond the
current bank's own font size is not known to be free.

`0x06029E9C(n)` returns `words + 2 * table[n]` (message pointer; n from 1).

## How text is drawn

The dialogue box is a fixed grid of VDP1 normal sprites, one per cell:

- 3 rows x 14 columns, 16 x 16 pixels each, 16 pixel pitch, no kerning.
  Screen position x = 80 + 16 * column, y = 160 + 16 * row (local coordinate
  origin 160,112; command x = 16 * col - 80, y = 16 * row + 48).
- Command words: CMDPMOD `0x0080`, CMDCOLR `0x2010`, CMDSIZE `0x0210`,
  CMDSRCA = `0x1A00 + 16 * glyph` (that is `0xD000 + 128 * glyph` in VRAM).
- `0x06012E88(column, row, glyph)` stores `0x1A00 + 16 * glyph` into a
  42-word array at `0x060A5170` (index `row * 14 + column`; a glyph above
  `0xFEFF` becomes 0). Callers: `0x06012882`, `0x06012A18`, `0x06012C4E`,
  `0x06012ED4` (the typewriter/clear code, not read in detail).
- `0x06012DD8` walks the array every frame and queues the 42 sprites through
  `0x06006200`. Unused cells point at glyph 0 (blank).

Observed: 42 sprite commands at VDP1 `0x1040`-`0x1560` whose source cells
match message 1's glyph numbers in order, 14 + 10 + 8 used.

## On-screen proof that the message words drive the box

`run3`: `--load 0x00217418:msg0.bin@75` replaced message 1's 35 words with
14 x glyph 12, `FFFE`, 14 x glyph 21, `FFFE`, 4 x glyph 11, `FFFF`. The 90 s
screenshot shows a full row of の, a full row of 。 and きききき, with
Yoneda's portrait. So the game reads the words from low RAM when the line
starts, 14 cells exactly fill a row, and nothing checks the words against the
disc. Screenshot: `build/sakura-wars-2/renderer/run3/shot_090.0.png`
(regenerable, not in git).

## English shown in the native box (option A, emulator only, 2026-11-09)

`pair_cell_test.py` builds a same-size SK0101.BIN: header and script section
untouched, the first 12 messages replaced by the English drafts wrapped to
28 x 3 and encoded as two letters per 16 x 16 cell (Monaco 10 px, fill
palette entry 1, one-pixel outline entry 0xD), all other messages stubbed.
It writes a cooked MODE1/2048 track 1 with only that file's 71 sectors
replaced.

```sh
python3 games/sakura-wars-2/research/renderer/pair_cell_test.py --image DISC1.cue --out build/sakura-wars-2/renderer/pairtest
ssrun --backend stock --fast --bios-jp BIOS --cue build/sakura-wars-2/renderer/pairtest/test.cue --out . \
  --seconds 112 --shot 90,100,110 "${P[@]}" --press 92:a:0.2 --press 102:a:0.2
```

Result (`run4`, test bank SHA-256 `9d51a82f...af9cc89`): the box showed
"Yesterday's storm feels like / a lie. Looks like the cherry / blossoms held
on after all." with Yoneda's portrait, then after A "Thanks to that, I can
enjoy / a good drink today. Right, / Ogami?", then after A Ogami's "Yes,
sir. It's good to see / you looking so well, General / Yoneda." with his
portrait and cut-in. White letters with a dark outline, 28 per line, no
seams between cells, and the script advanced normally. Seen in three
screenshots; nothing else was checked (no audio check, no later scenes).

What this proves: the unmodified game renders 28 x 3 half-width English from
bank data alone. What it does not: delivery on a physical disc (this test
replaced disc sectors, which only the SD-image route can do), fonts larger
than the original 600 cells, or any other window.

Cell budget: 12 messages needed 186 pair cells; the 200 drafted messages
need 474 (337 at 50, 394 at 100), so growth flattens but a full 816-message
bank will probably pass the original 600 cells. 20 of the 200 drafts need
more than 3 lines at 28 columns and must be shortened or split.

## Font limit and the real builder (emulator only, 2026-11-09)

`games/sakura-wars-2/tools/build_bank.py` rebuilds a bank from its rows file.
Three builds of SK0101 with the 200 drafted rows (20 skipped as longer than
28 x 3, so 180 English and 636 Japanese messages):

| Build | Font cells | Result |
|---|---|---|
| v1: all 600 original cells kept, 442 pair cells appended | 1,042 | Text looked right in 7 screenshots, but in the VRAM dump cells 1,024-1,041 had been overwritten by other data |
| v2 (first try): Japanese cells renumbered from 0 | 985 | Not run; it moved the blank cell and was discarded |
| v2: cells 0-10 kept in place, 541 Japanese cells still needed, 442 pairs | 994 | `run6`: English lines 1-4 and 6, Japanese line 5 (a skipped row, renumbered cells) all correct; all 994 cells byte-identical in VRAM at 152 s |

So the font region is `0x25C0D000`-`0x25C2D000`: 1,024 cells, a hard limit
the builder now enforces. The rebuilt file (194,864 bytes, SHA-256
`fd15ecdb...f14caa8d`) is larger than the original 143,748 and loaded from a
new location on the test image (appended after track 1's last sector, ISO
directory record repointed), so the game follows the directory size and
copes with a bigger font offset and font size. Screenshot:
`builder-proof-run6.png`.

Why cells 0-10 stay: cell 0 is the blank; cells 2-10 are in the font but no
message uses them, so code may refer to them by number (not traced).

## Limits for English and the design choice they force

- Native capacity is 14 cells x 3 lines per message. In the scenario banks
  99.8% of Japanese lines are 14 glyphs or fewer and no message has more
  than 3 lines; 194 lines have 15-22 glyphs and are probably shown in a
  different window (not traced).
- Option A, no renderer change: put two half-width letters in each 16 x 16
  cell. That gives 28 characters x 3 lines. Each distinct aligned letter pair
  needs its own 128-byte cell, so font size grows with the text; VRAM room
  beyond 971 cells (124 KB) is unproven. Only the bank contents change.
- Option B, renderer patch: draw 8 x 16 sprites on a 28-column grid (replace
  `0x06012DD8`, `0x06012E88` and the column limit in their callers, move the
  cell array). About 100 cells of 64 bytes cover ASCII. More code to prove,
  and it must be reinstalled after the game's self-reload.
- Either way the English text must reach `0x00210000`/VRAM on a physical
  disc, which means a hook at the loader step above (after the file read,
  before the two copies) that swaps in an English bank held in the BLOB and
  keeps the script section unchanged.

Option A is now shown working in the emulator (above), so draft English to
28 characters x 3 lines. Open for option A: whether a fully English bank
stays under 1,024 cells (about 1,013 available for pairs; 442 used by 180
messages), and the loader hook for physical discs.

## Not established

Choice (LIPS) window layout and limits; the name/portrait path; windows used
by the 15+ glyph lines; `FFFA`-`FFFD` handling; the non-SK banks' renderers
(battle, minigames); how long a message may be in words; VRAM allocation
after the font; behaviour across the self-reload; anything on hardware.

## Reproduce

```sh
P=(); for t in 30 34 38 42 46 50 54 58 62; do P+=(--press "${t}:start:0.2"); done
ssrun --backend stock --fast --bios-jp BIOS --cue DISC1.cue --out . --seconds 86 --shot 86 "${P[@]}" \
  --dump 0x06000000:0x100000:hwram.bin --dump 0x00200000:0x100000:lwram.bin \
  --dump 0x25c00000:0x80000:vdp1.bin --dump 0x25e00000:0x80000:vdp2.bin
```

Dumps land in the working directory. Walk the VDP1 command list by its jump
links; it is not linear.

## Sector budget and the case for 8 x 16 sprites (option B), 2026-11-09

Disc 1 has 32 `SK*.BIN` banks in 1,645 sectors. If every bank were fully
English with the worst-case 1,013 pair cells, they would need 2,700 sectors:
1,055 more than they have, against 300 free sectors at the end of track 1.
Real banks will need less (small banks use few pairs), but not 3.5x less.
That worst case did not happen: the fully English SK0101 (815 rows) needs
663 pair cells and 76 sectors against 71 original (pack v2, 2026-11-09),
so option A should cover disc 1 within the 300 free sectors if other banks
grow at the same rate (about 7%). Pack v3 (SK0101-SK0104) confirmed it:
SK0103 (1,231 rows) even fits in place, and `build_sd.py` now reuses the
sectors a moved bank vacates (largest bank first, best-fit slot), so four
banks cost 84 of the 300 free sectors. Option B stays worth doing for looks
and for the physical-disc route, not for space.

Correction after pack v6 (sixteen banks, chapters 1-3, 2026-11-09): space
is a problem after all, because a grown bank needs a free run as large as
its whole new size. The end-of-track run is used up by SK0302, SK0206 and
SK0102; the other eleven moved banks sit in vacated slots; 217 free
sectors remain, the largest run 104 (`audit.json`, `free_runs_after`).
SK0402 (122 sectors) and SK0501 (121) cannot be moved anywhere if they
grow by even one sector. Fixed in pack v7 (same day): `build_sd.py` now
builds every bank first and pools the translated banks' own sectors with
the free runs (all SK banks on disc 1 are contiguous), so a bank grows in
place into a neighbour's space and the pool only gets better as more banks
are translated; 221 sectors free after v7 with the end run back to 151,
and the whole disc projects to about 1,815 of 1,945 pooled sectors. Space
is no longer the reason for option B; the font-cell limit is (SK0302 needs
885 of 1,024 and SK0402 has 1,664 rows).

Option B (8 x 16 letter sprites) makes banks smaller than the originals
(about 100 cells of 64 bytes instead of 600-971 cells of 128), so every bank
fits in place and no relocation is needed. On the SD-image route the code
patch can go into `SAKURA.BIN`'s own sectors through FMAP, which also
survives the game's self-reload (it re-reads the patched executable).
Routines that would change, all in `SAKURA.BIN` (base `0x06005000`):

| Routine | Role now | Change |
|---|---|---|
| `0x06012DD8` | per-frame drawer: 3 x 14 sprites from the 42-word array at `0x060A5170`, pitch 16, size `0x0210` | 3 x 28 sprites, pitch 8, size `0x0110`, one byte per cell in the same 84 bytes |
| `0x06012E88` | put glyph (col, row, glyph) -> `0x1A00 + 16 * glyph` | store a byte; CMDSRCA = `0x1A00 + 8 * glyph` for 64-byte cells |
| `0x06012EC0` | clear: loops col 0-13, row 0-2 | 0-27 |
| `0x06012F70` | direct string drawer (x step 16, colour `0x2010`/`0x2090`), used by other windows | x step 8, size `0x0110` |
| callers `0x06012882`, `0x06012A18`, `0x06012C4E` | typewriter: column limit 13, newline on `FFFE` | limit 27 |

The typewriter state at `@(24,r10)` keeps column (+2), row (+3) and the
current glyph (+4); at `0x06012852` it compares the column with 14 and
moves to the next row when the column is past it (`mov #14,r2; cmp/hi`), so
it wraps on its own as well as on `FFFE`. That constant becomes 28.
Not yet read: the choice window and name plate, and whether anything else
reads the 42-word array. This is runtime/code work for a stronger model and is
the recommended next step once the drafts are in; until then option A packs
are fine for single-bank tests.

## Full-disc packs, 2026-11-09

All translated banks packed per disc (`build_sd.py --disc N`): disc 1 v8
(30 banks, 1,790 sectors replaced, 155 free, largest font 894 cells),
disc 2 v1 (38 banks, 1,970 replaced, 103 free, largest 979 cells in
SK0702), disc 3 v1 (11 banks, 505 replaced, 221 free, 904 cells). Every
bank stayed under the 1,024-cell letter-pair limit, so option B was not
needed for space or cells; it remains a looks/physical-disc item. Disc 1
run `run14-disc1` (`pack-v8-run14.png`) shows the SK0101 English as
before; `run14-disc2`/`run14-disc3` booted to the "insert disc 1" caution
screen with the packs loaded (no crash, nothing English reachable without
a save). SK0702 (979 cells) and SK0602 (961) are the closest to the limit
and have not been seen in VRAM.

Control-word pass (2026-11-09): with FFFA/FFFB/FFFC arguments understood,
every row is English; disc 1 v9 (1,728 sectors, 217 free, max 798 cells),
disc 2 v2 (1,889 / 184 / 813), disc 3 v2 (486 / 249 / 659, now with
SK1306). `run15-disc1` (`pack-v9-run15.png`) shows SK0101 as before. The
passthrough of control words, the `{SP}` blank cell and the mid-word pause
tokens are covered by host tests only; no such row is in the opening.

On-screen control test (2026-11-09, `run16`-`run18`, test pack
`pack/test-ctrl`): SK0101 record 0 rewritten with two `{FFFB:90}` pauses
and a `{SP}` blank cell typed and displayed cleanly
(`ctrl-test-run18-074.png` mid-typing, `-076.png` complete). The blank cell
first rendered as two box glyphs when it started on an odd column; the
builder now pads it onto a pair boundary. Pause lengths not measured.
Final packs after the UNCERTAIN pass: disc 1 v10 (`run19-disc1`,
`pack-v10-run19.png`), disc 2 v3, disc 3 v3.

Pause timing (`run20-pause`, quarter-second shots,
`ctrl-test-run20-pause-sheet.png`): a `{FFFB:90}` token produced a stall of
about 1.3 s, but roughly four cells after its stream position; the second
pause's stall was shorter. Pauses work from rebuilt rows; placement is
not understood. Disc 2 bank test (`disc2bank-test`, `run21`): the rebuilt
SK0702 (813 cells) swapped in for SK0101 on a disc 1 test image rendered
English in the dialogue box (`disc2bank-sk0702-run21.png`).
