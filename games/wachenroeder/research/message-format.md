# Wachenroeder (Saturn, GS-9183 V1.005) message section format

Status legend: **confirmed** = checked against data on every applicable
section (or by readable decoded text); **inferred** = consistent with all the
data but behaviour not verified in the game code; **unconfirmed** = guess.

All offsets below are byte offsets inside the *decoded* (BPE-expanded)
section, big-endian. Section files used: decoded originals from
`OPMES/VTKALL/TACTEVT/EVTTK*/BUP_DATA/SHOPDATA/STDAT/TITLE.PAC` and
`MES_TLE.PS`. The English fan-patch files were used only as structural
reference (no text reproduced).

Tooling: `games/wachenroeder/tools/wachmsg.py` (`parse_section`,
`build_section`, `dump`, `build`, `roundtrip`). Glyph text uses
`wachfont.code_to_char`.

## 1. Text tokens (confirmed)

A token `c >= 0x20` draws font glyph `c - 0x20` (ASCII.PAC section 0, 3411
glyphs, 16x16 1bpp, 32 bytes each). Maximum token value seen in the originals:
`0x0d07`. Evidence: rendered with this offset, `OPMES.PAC.2` reads
"暴都・・・工業の街、暴力の街 / その街の片隅のスラムで / 俺は生まれた...", and
punctuation lines up with JIS row 1 order of the font: glyph 1 `、`, 2 `。`,
5 `・`, 0x23 `…`, 0x28 `？`, 0x29 `！`, 0x35/0x36 `「」`, 0x37/0x38 `『』`.
So token `0x21`=`、`, `0x22`=`。`, `0x25`=`・` (three in a row = "・・・"),
`0x43`=`…`, `0x55/0x56`=`「」`, `0x57/0x58`=`『』`, `0x20`=full-width space
(glyph 0). The numbers in the brief (digits `0x6c`, `A` `0x76`, `a` `0x90`) are
*glyph indices*; the corresponding text tokens are +0x20 (digits `0x8c-0x95`,
`A` `0x96`, `a` `0xb0` — matches the English patch text, which also uses token
`0x20` as space).

Tokens below `0x20` are never glyphs.

## 2. Section layout (confirmed on all 155 original message sections)

```
u32  header_len
u16  header_words[(header_len-4)/2]      speaker/title name slots
u32  offsets[n]                          offsets[0] == header_len + 4*n
...  records, contiguous, last one runs to end of section
```

`n = (offsets[0] - header_len) / 4`. Offsets are strictly increasing, even,
and records tile the section with no gaps or padding (checked: rebuilding the
offset table from record lengths reproduces every section byte for byte).

### Header = name slots

Original slot width is 12 words (24 bytes), zero padded; the English patch
widens it to 16 words (32 bytes). Evidence: with 24-byte stride the
`TACTEVT.PAC.1` header (0x784) decodes as 80 clean names (ルシアン x6,
ガーディアン, キャロル x6, ... ごろつき); with a 32-byte stride they straddle.
`header_len` = `4 + 24*slots`:

| header_len | slots | sections |
|---|---|---|
| `0x1c` | 1 | OPMES 0-11, VTKALL 0-17 (names "ケイン", "カタールのヴェル") |
| `0x34` | 2 | BUP_DATA.4, SHOPDATA.0, STDAT.0, TITLE.3, MES_TLE.PS ("ケイン", "マスタ一") |
| `0x784` | 80 | TACTEVT odd sections (59), EVTTK01-61 section 1 (60 files) |
| `0xf4` | 10 | EVTTK99 section 1 |

`0x784` is ambiguous (60 x 32 B or 80 x 24 B); 80 x 24 B is the one that gives
names. The slot width is not stored: `wachmsg.guess_slot_words` picks 12 when
`(header_len-4)` divides by 24, else 16.

## 3. Record layout

```
lead            u16: speaker slot index (bits 0-14) | bit 15 flag      (see 3.1)
body            text tokens and controls (see 3.2)
[0006 NNNN]     optional cue directly before the terminator (VTKALL always)
terminator      u16: 0002 | 0003 | 0004 | 0005                          (see 3.3)
```

Every record in every file is `lead ... terminator` with at least 2 words. A
record is **one display unit**: no record contains more than one terminator
(the only 0002..0005 values inside a record are parameters of `0006`).

### 3.1 Lead word (speaker selector) — confirmed for use, behaviour inferred

* TACTEVT/EVTTK (80-slot header): lead is the **index into the header name
  slot table**. Checked on text: `EVTTK01.PAC.1` record 1 lead `0009` =
  キャロル says "何するのよ。あなた達！", record 3 lead `003c` = 看板娘
  says "キャロル様！ ここは私に任せて...", record 2 lead `8041` = スラップ.
  The English patch converts the same table (slot 0x4d = "Sister" etc.).
* Bit 15 (`0x8000`): set on 302 of 700 EVTTK records and on exactly 1 of
  1692 OPMES records (`OPMES.PAC.1` record 1, offset `0x40`, lead `8000`); never
  in TACTEVT. Within EVTTK it is the *same speakers* with and without the flag
  (e.g. 0x1e and 0x801e 22 times each), and after a `0003` terminator the next
  record flips bit 15 in 390 of 413 cases. Likely portrait side/position;
  **unconfirmed**.
* Lead `0x0000` = narration / title card (e.g. `EVTTK01.PAC.1` record 0 is
  a chapter card "〜 皇都 〜 / 「城下町裏通り」" with lead 0 although slot 0 is
  ルシアン). In 1-name-slot sections every record has lead 0 (OPMES 120/121,
  VTKALL 271/271, menu tables all). Slot 0 is therefore probably not
  displayed for lead 0 (**inferred**).
* Out-of-table leads occur: EVTTK99 uses `0x000a` (table has 10 slots,
  indices 0-9) in 16 records and TACTEVT.PAC.111 records 2-3 use `0x0050`
  (80 slots). Looks like "no name"; **unconfirmed**.
* Note the first word of a narration record is `0000`, so there is no
  separate line-break token before the first line; lines are separated by
  `0000` only *between* lines.

### 3.2 Body tokens and controls

Counts over all message sections of the original disc (records: OPMES 121,
VTKALL 271, TACTEVT 568, EVTTK 700, menus 554; glyph tokens: 1450 / 3235 /
16700 / 22132 / 6861):

| token | meaning | status | counts |
|---|---|---|---|
| `0000` | line break between two lines of a record (also lead 0) | confirmed position, behaviour obvious | 1701 inline (TACTEVT 708, EVTTK 993) + 196 in menus (SHOPDATA 162, STDAT 33, TITLE 1) |
| `0001` | pause / page separator inside a record, almost always after sentence punctuation (`。`, `、`, `…`, `！`, `？`): 495 `。`, 57 `、`, 74 `…`, 62 `！`, 32 `？`, ~20 other | position confirmed; exact behaviour (wait-for-key then clear vs. timed pause) **unconfirmed** | TACTEVT 369, EVTTK 383, none in OPMES/VTKALL/menus |
| `0006 NNNN` | two-word control carrying a cue number | confirmed as 2-word; meaning **unconfirmed** | VTKALL 271 (always the last body item), TACTEVT 15 inline, EVTTK 573 inline |
| `0007` | single rare control | **unconfirmed** (maybe has a parameter) | 1: `EVTTK18.PAC.1` record 13 offset `0xc80`: `002d 0007 000b 056c` |
| `000b` | seen once right after `0007` | probably 0007's parameter | same place |

`0006 NNNN` details:
* VTKALL: `... 0006 NN 0002` at the end of every record, NN in 25..250
  (`0064` 15x, `004b` 9x, ...). Plausibly a display time / voice length;
  **unconfirmed**. The patch retunes these values (swaps/changes), so they are
  not text-length independent.
* EVTTK/TACTEVT: appears right after the lead word in 380+6 records
  (`0009 0006 007a ...`) with mostly increasing values (EVTTK01: `007a`,
  `022a`, `022c`, `022b`, `022d`), also mid-record (193 + 9 times, e.g.
  `EVTTK04.PAC.1` record 10: offset `0xaae` right after the lead, and offset `0xae2` mid-record in `0022 0001 0006 0005`). Looks like
  a sound/voice/SE cue id. Range 1..729.
* Because the parameter can be any value including `0000/0001/0002`, a parser
  must treat `0006` as a 2-word token (wachmsg does).

### 3.3 Terminators

| terminator | where | count | notes |
|---|---|---|---|
| `0002` | any non-last record | OPMES 109, VTKALL 253, TACTEVT 496, EVTTK 151, menus 550 | ordinary end of message |
| `0003` | non-last record, EVTTK 413, TACTEVT 13 | 426 | in EVTTK 256 of 413 also carry a `0006` cue right after the lead; next record flips bit 15 in 94 % |
| `0005` | non-last record, EVTTK only | 75 | |
| `0004` | **last record of a section only** | 154 (= every message section ends with it: OPMES 12, VTKALL 18, TACTEVT 59, EVTTK 61, menus 4 + MES_TLE) | confirmed end-of-list marker (100 % of last records, 0 % of others) |

The English patch rewrote 424 `0003` and all 75 `0005` EVTTK/TACTEVT
terminators to `0002` and left `0004` alone (except one patch-damaged record).
So `0002`, `0003`, `0005` are all "end of this message"; the game-side
difference (probably voice-synchronised auto-advance for `0003`/`0005`) is
**unconfirmed**. It is safe to emit `0002` for non-last records and `0004` for
the last one (that is what the patch does).

### 3.4 Page / line model used by wachmsg

`pages` = body split at `0001`; each page = lines split at `0000`; line = list
of ints. A `0006 NNNN` pair stays inline as two ints; a `0006 NNNN` that is the
last thing before the terminator becomes `tail_cue`. Serialisation joins pages
with `0001`, lines with `0000`. Because the model only splits on already-known
separators, build(parse(x)) == x holds for all inputs; it makes no claim that
`0001` is a "page" in the game sense.

## 4. Which disc files carry message streams

Decoded with the BPE codec (pacdec); "N sections" is the PAC section count.

| file | sections | message sections | rest |
|---|---|---|---|
| `OPMES.PAC` | 12 | 0-11 (1-name header; opening narration, 121 records) | - |
| `VTKALL.PAC` | 20 | 0-17 (1-name header; 271 records, all `0006 NN` tail cue) | 18, 19: header `0000000c ...` then nibble data (`1111 2222`), a graphic/pattern block |
| `TACTEVT.PAC` | 118 | odd 1..117 (59 sections, 80 slots, 568 records) | even 0..116: byte-oriented tactical data (bytes like `06 00 00 00 03 01 ...`), not text; sizes 112-1562; **format not decoded** |
| `EVTTK01-57,59,60,61,99.PAC` (61 files; no 58) | 2 | section 1 (80 slots; 99 has 10); 700 records | section 0 (114208, 74528, 73504, ... bytes): scene graphics bundle, header `00000820 00000020 ...`, a `0x28`-pattern index table; 0 occurrences of a name table or `0002 0000`; many files share a byte-identical section 0 |
| `BUP_DATA.PAC` | 5 | 4 (59 records, save/backup menu text) | 0-3 not text |
| `SHOPDATA.PAC` | 4 | 0 (168 records, shop dialogue and item text) | 1-3 not text |
| `STDAT.PAC` | 6 | 0 (84 records, attack/skill descriptions) | 1-5 not text |
| `TITLE.PAC` | 6 | 3 (243 records, title/option menu text) | 0,1 raw (N=0), 2, 4 (11968 bytes, same size as B3OPN.4; not compared), , 5 graphics/tables |
| `MES_TLE.PS` | 1 (single BPE stream) | whole file = byte-identical to `TITLE.PAC` section 3 | - |
| `INTR_00-09.PS` | 1 | none: decode to 74528 bytes with the EVTTK section 0 header (`0x820`,`0x20`): graphics bundles | |
| `OP_02.PS` | 1 | none: 64288 bytes, same bundle header | |
| `B3OPN`, `BG3OP`, `RAND00-30` (no 11), `SENG00-08`, `WB_01-14`, `MEM01-17` (no 09), `PSEL`, `MM01-31.PS` | various | none found | graphics/map/sound/model data; MM*.PS are raw (not BPE) 12-entry containers; BG3OP, TITLE 0-1, MEM 0/1/3/4/7/8, PSEL 4 are not BPE streams (N=0) and were scanned raw for text runs, none found |
| `ASCII.PAC` | 2 | none | 0: 16x16 font, 109152 bytes = 3411 glyphs; 1: 5376 bytes, looks like 1bpp tile/bar graphics (unverified) |

Detection method: header-length + monotonic offset table + every record starts
at a word and ends with 2..5, scanned on every decoded PAC section and on raw
sections of table-style containers; plus a text-run scan (>=8 consecutive
tokens in 0x21..0xd07) on everything else. The run scan only flags index/tile
tables (`MEM*.PAC.9`, INTR/OP_02 bundles), no text. Not a proof that no text
exists in executable/overlay code.

### Per-file record counts / total u16 words (records/words)

OPMES: `0:1/15 1:2/31 2:8/111 3:7/101 4:25/338 5:14/177 6:12/199 7:14/174 8:8/85 9:19/300 10:4/64 11:7/97` (121 rec, 1692 words).

VTKALL: `0:19/286 1:11/169 2:11/168 3:27/473 4:26/424 5:11/162 6:10/149 7:10/173 8:7/113 9:9/161 10:16/244 11:11/194 12:32/521 13:27/418 14:14/216 15:10/161 16:10/144 17:10/143` (271 rec, 4319 words).

Menus: BUP_DATA.4 59/755, SHOPDATA.0 168/4198, STDAT.0 84/1515, TITLE.3 243/1697.

TACTEVT odd sections (section no.: rec/words): `1:14/408 3:7/179 5:3/97 7:12/269 9:5/120 11:10/155 13:19/688 15:6/131 17:26/746 19:10/441 21:5/78 23:4/107 25:12/412 27:25/809 29:23/610 31:49/1802 33:3/53 35:15/530 37:4/95 39:1/19 41:22/1256 43:3/91 45:9/171 47:5/237 49:5/139 51:9/305 53:18/536 55:7/195 57:2/31 59:4/112 61:11/208 63:6/151 65:1/13 67:2/31 69:12/305 71:1/11 73:8/322 75:19/667 77:2/69 79:14/496 81:3/70 83:19/569 85:4/142 87:8/334 89:4/169 91:1/23 93:4/104 95:5/136 97:6/474 99:9/353 101:5/91 103:16/710 105:4/192 107:8/246 109:4/62 111:29/1314 113:6/118 115:9/253 117:11/488` (568 rec, 18943 words).

EVTTK (file: rec/words): `01:6/125 02:7/182 03:3/58 04:52/1531 05:16/541 06:11/278 07:9/310 08:24/608 09:52/1333 10:4/178 11:31/1038 12:15/726 13:13/430 14:24/867 15:11/377 16:14/364 17:10/410 18:23/950 19:4/60 20:4/781 21:14/746 22:11/282 23:11/531 24:2/263 25:4/152 26:6/347 27:4/134 28:2/573 29:5/484 30:14/526 31:7/177 32:14/480 33:13/905 34:38/1350 35:3/62 36:16/517 37:11/439 38:13/1044 39:7/223 40:4/156 41:2/170 42:10/268 43:10/353 44:11/361 45:12/359 46:2/73 47:6/190 48:3/36 49:1/54 50:9/250 51:4/156 52:7/363 53:1/5 54:1/86 55:9/236 56:11/259 57:14/335 59:8/212 60:11/600 61:8/288 99:28/864` (700 rec, 26056 words).

Totals: 2214 records in 154 sections (155 files incl. the `MES_TLE.PS` duplicate).

## 5. How the script references the records

**Not established.** What is known:
* EVTTK section 0 contains no text and no pointers into section 1 that I could
  identify (it is a graphics bundle); the EVTTK file number appears to select a
  scene, and the records are consistently ordered conversations that end
  exactly once with `0004`, so the engine most likely plays records of a file
  sequentially. This matches 100 % `0004`-only-last (confirmed pattern,
  behaviour inferred).
* TACTEVT even sections (byte-oriented) are paired 1:1 with the odd message
  sections (N and N+1) and look like tactical-map/event data; whether they
  contain record indices is **unknown**.
* No disassembly of the interpreter was done, so token semantics above are
  from usage evidence only.

## 6. English patch (third-party, reference only)

Same record/terminator/offset-table grammar, differences:
* Name slots widened to 16 words: header_len `0x24` (1 slot) / `0x44` (2) /
  `0xa04` (80) / `0x144` (EVTTK99, 10); headers of originals `0x1c/0x34/0x784/0xf4`.
* Sections grow strongly (originals total 357,046 B across the compared
  sections, patched 616,730 B; TACTEVT 153,674 -> 259,140; OPMES 4,204 -> 11,336)
  because the Latin text needs one token per letter (and is wrapped with extra
  `0000` line breaks); SHOPDATA is the only shrink (9,120 -> 6,916).
* OPMES records are re-split: 7 of 12 sections have a different record count
  (e.g. section 2: 8 -> 9, section 3: 7 -> 5); all other message sections keep
  the record count and order.
* 424 `0003` + 75 `0005` terminators rewritten to `0002` (EVTTK); `0004`
  untouched.
* TACTEVT.PAC.3: 7 lead words remapped (`4d->01`, `4f->03`); EVTTK02 record 5
  lead `6->3`. VTKALL `0006 NN` values changed; extra `0001` pauses inserted in
  VTKALL and EVTTK.
* `VTKALL.PAC.2` (patched) carries `header_len` = `0x3f2` while the offset table
  actually starts at `0x24`; the stored length field does not match the layout
  there (does not parse). The game apparently does not rely on that field for
  that section (**unconfirmed**) or the patch is unfinished.
* One EVTTK record has its terminator replaced by a glyph word (`0x00c3`), a
  patch defect; parse of the other 153 patched sections round-trips.

## 7. Round-trip results (wachmsg.py)

`python3 wachmsg.py roundtrip <154 original message sections + MES_TLE.PS>`:
**155/155 byte-exact**, both direct (`build_section(parse_section(x)) == x`) and
through the JSON export/import path. The same tool also round-trips 153 of
the 154 English-patch sections (the exception is `VTKALL.PAC.2`, see above).
The 23 sections available from the user's pre-decoded folder
(`work/wachen-native/*.decoded`: OPMES x12, VTKALL 0-9 x10, EVTTK01.1) are
identical and round-trip too.

## 8. Open questions

1. Exact semantics of `0001`, `0003`, `0005`, `0006 NNNN`, `0007` and lead bit 15
   (needs the SH-2 interpreter or hardware test).
2. Out-of-table lead values (`0x0a` in EVTTK99, `0x50` in TACTEVT.111) and
   lead 0 behaviour (title card vs. speaker slot 0).
3. How TACTEVT even sections and the EVTTK scene data select message records.
4. What the 5376-byte ASCII.PAC section 1 and VTKALL 18/19 contain.
5. Whether the engine honours `header_len` (the English `VTKALL.PAC.2` anomaly
   suggests it may not, which would also constrain slot width changes).
6. Text box limits (glyphs per line / lines per box) are not recorded in the
   data.
