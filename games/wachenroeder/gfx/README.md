# Wachenroeder graphics

Tooling: `../tools/wachgfx.py`. Banner builder: `make_banners.py`. Tests: `tests/test_wachenroeder_gfx.py`.
Format research: `../research/graphics-catalogue.md`. All art here is drawn fresh; the fan patch's images are not used.

## Formats

- **img8 section** (WB_nn s1, 7176 B, 208x32): BE u16 w, u16 h, 4 bytes (`00 00 02 08`), 256 BE u16 RGB555 palette (+8), then w*h 8bpp pixels (+0x208). Colour is Saturn RGB555 (bits 0-4 R, 5-9 G, 10-14 B). `decode_img8` / `encode_img8` keep header and palette byte-identical.
- **VDP2 cell scene** (RAND s0/s1, SENG s1, OP_02.PS, INTR_nn.PS): 32-byte header of 8 BE u32 `[charOff, pnOff, palOff, charSize, pnSize, palSize, flags, 0x10000]`; flags bit 4 = 8bpp, else 4bpp. 16x16 cells stored as four 8x8 sub-cells (TL, TR, BL, BR); the char number unit is 128 bytes; 32x32 BE u16 name table (bits 0-9 char, 10 hflip, 11 vflip, 12-15 palette bank for 4bpp); 256-entry palette. `decode_scene(bytes, visible=True)` returns the 320x224 visible part (or the 512x512 plane) plus meta; `encode_scene(meta, pn=, chars=, palette_raw=)` rebuilds the bytes (identical when nothing is changed). Editing scenes (new tiles, re-laid name table) is not implemented yet.

## Text tool

`draw_label(base_indices, palette, text, box, font_path, size, fill_index, outline_index, ...)`:
1. finds the old lettering inside `box` (pixels with luminance >= `lum_thresh`, grown by `grow` px to take in the outline),
2. reconstructs the background (OpenCV is not installed, so: onion-peel diffusion plus grain copied from nearby known pixels on the same rows),
3. snaps to the nearest existing palette entry (the palette is never changed),
4. draws hard-edged serif text with a 1 px outline. `fill_index` may be a list, used as a top-to-bottom gradient.

## Done

- Roundtrips byte-exact: WB_01..14 s1; RAND00 s0/s1, SENG00 s1, OP_02.PS, INTR_00.PS (all tested).
- `WB_01_s1.bin` .. `WB_14_s1.bin`: English banners (Georgia Bold 15 px, grey gradient fill from palette greys 223..169, outline index 9), same length, header and palette as the originals. `review_WB.png`: original above English, 3x. Regenerate with `python3 -I make_banners.py ORIG_DIR .`.
- Names: Art of Noise, Dragon's Ash, Foggy City, Moon Flowers, Color City, Juam Village, Blue City, Heavy D, Smoke City, Imperial City, Wandering Tower, Woodsman Forest, Violent City, Inspiral Carpets. The catalogue's glosses came from reading the glyphs; "Carpets" and the kanji readings of 12 are not independently confirmed.

## Scene editing (batch 2)

`wachgfx.edit_scene(meta, new_plane, text_mask)` re-cuts an edited absolute-index plane (`scene_indexed`, then `draw_label` / `erase_transparent`) into 16x16 cells: changed cells only, 4bpp cells pick the best 16-colour bank (original bank wins ties, index 0 stays transparent), exact dedupe against all original chars and each other (with flips), and for 8bpp scenes a changed cell with no lettering may reuse a visually equal existing char (4x4 block means within 6/255). New unique cells take char slots no longer referenced. The char block, name table, palette and total length never change; `SceneFitError` is raised when slots run out, and `make_scenes.py` then tries a smaller font. All outputs have exactly the original decoded length (so they are <= the original). Palette bytes are untouched.

Outputs (`<FILE>_s<N>.bin`, decoded section bytes; .PS files use s0): SENG00_s1 (SENG01-08 s1 are byte-identical to it), RAND00..30 (no RAND11 on the disc dump) s0 and s1, OP_02_s0, INTR_00..09_s0 (INTR_07 and 09 identical). Review sheets (original left/above, English right/below, 2x or 1x): `review_SENG.png`, `review_RAND_s0.png`, `review_RAND_s1.png`, `review_OP_02.png`, `review_INTR.png`, `review_WB.png`. Originals contact sheet `RAND_s0_jp.png`; transcriptions and English in `RAND_titles.md`. Regenerate: `python3 -I make_scenes.py ORIG_DIR . [SENG RAND0 RAND1 OP INTR JP]`. `scenes_report.json` has per-file lengths, font size, new chars used and slots.

Erase approach per family: SENG and RAND s1 (flat transparent/green) erase to the transparent dot, exact; RAND s0, OP and INTR (dark grainy backgrounds) use the numpy inpaint (diffusion plus copied grain) and antialiased text snapped to the palette. No plates were needed.

Quality notes: RAND s0 and INTR erases look clean at 2x; the OP_02 "Vogel" watermark is smudged where the old glyph overlapped it and a few dark specks remain above "Bird"; grain in filled areas is statistically, not pixel-wise, matched. UI text is hard-edged Trebuchet Bold (the original is a pixel font), so letterforms differ. Orange text on the green panels is low contrast, as in the original. Text was only checked in renders, never in the game or on hardware, and nothing is packed into the BLOB yet. Where English was shortened: RAND21 title "Heavy Water Plant" (full name too long); condition lines are concise paraphrases.

### Output lengths (original decoded length = new length for all; chars = new unique chars / total slots)

| File | Length (orig = new) | New chars / slots | English |
|---|---|---|---|
| INTR_00 s0 | 74528 | 39 / 281 | Remnants |
| INTR_01 s0 | 74528 | 35 / 281 | Thieves |
| INTR_02 s0 | 74528 | 30 / 281 | Escape |
| INTR_03 s0 | 74528 | 41 / 281 | Hometown |
| INTR_04 s0 | 74528 | 50 / 281 | Hollow Tower |
| INTR_05 s0 | 74528 | 47 / 281 | Mad Noble |
| INTR_06 s0 | 74528 | 49 / 281 | Fallen Petals |
| INTR_07 s0 | 74528 | 40 / 281 | Afterglow |
| INTR_08 s0 | 74528 | 37 / 281 | Comrades |
| INTR_09 s0 | 74528 | 40 / 281 | Afterglow |
| OP_02 s0 | 64288 | 18 / 241 | Bird |
| RAND00 s0 | 21536 | 14 / 74 | Path |
| RAND01 s0 | 21536 | 28 / 74 | Back Alley |
| RAND02 s0 | 21536 | 26 / 74 | Dragon Ash |
| RAND03 s0 | 21536 | 26 / 74 | Dragon Ash |
| RAND04 s0 | 21536 | 23 / 74 | Execution Grounds |
| RAND05 s0 | 21536 | 25 / 74 | Underground Waterway |
| RAND06 s0 | 21536 | 23 / 74 | Moon Flowers |
| RAND07 s0 | 21536 | 22 / 74 | Juam Village Square |
| RAND08 s0 | 21536 | 15 / 74 | Mine |
| RAND09 s0 | 21536 | 30 / 74 | Rail Yard |
| RAND10 s0 | 21536 | 21 / 74 | Platform |
| RAND12 s0 | 21536 | 25 / 74 | Tower of Judgment |
| RAND13 s0 | 21536 | 26 / 74 | Castle Gate |
| RAND14 s0 | 21536 | 31 / 74 | Woodsmen's Hideout |
| RAND15 s0 | 21536 | 23 / 74 | Leome Palace |
| RAND16 s0 | 21536 | 25 / 74 | Control Room |
| RAND17 s0 | 21536 | 22 / 74 | Desert / GG Entrance |
| RAND18 s0 | 21536 | 24 / 74 | GG Tower Interior |
| RAND19 s0 | 21536 | 24 / 74 | GG Tower Interior |
| RAND20 s0 | 21536 | 25 / 74 | Underground Waterway |
| RAND21 s0 | 21536 | 26 / 74 | Heavy Water Plant |
| RAND22 s0 | 21536 | 23 / 74 | Rescue Leome |
| RAND23 s0 | 21536 | 25 / 74 | Control Room |
| RAND24 s0 | 21536 | 24 / 74 | Airship Hangar |
| RAND25 s0 | 21536 | 21 / 74 | Train Cannon Interior |
| RAND26 s0 | 21536 | 21 / 74 | Train Cannon Interior |
| RAND27 s0 | 21536 | 26 / 74 | Castle Gate |
| RAND28 s0 | 21536 | 25 / 74 | Palace Interior |
| RAND29 s0 | 21536 | 12 / 74 | Lab |
| RAND30 s0 | 21536 | 12 / 74 | Vlad |
| RAND00 s1 | 11936 | 70 / 73 | Defeat [all enemies] // [Lucian] is killed |
| RAND01 s1 | 15520 | 83 / 101 | Escape from / [Art of Noise] // [Lucian] is killed |
| RAND02 s1 | 12448 | 75 / 77 | Rescue the [prisoners] // [Lucian] is killed |
| RAND03 s1 | 14496 | 88 / 93 | Withstand the [thieves'] / fierce assault // [Lucian] is killed |
| RAND04 s1 | 17312 | 114 / 115 | Within the turn limit, / defeat [Slap] // All [woodsmen] are killed / [Lucian] is killed |
| RAND05 s1 | 13984 | 86 / 89 | Escape from the / [Underground Waterway] // [Lucian] is killed |
| RAND06 s1 | 11936 | 70 / 73 | Defeat [all enemies] // [Lucian] is killed |
| RAND07 s1 | 11936 | 70 / 73 | Defeat [all enemies] // [Lucian] is killed |
| RAND08 s1 | 13472 | 78 / 85 | Escape from the / [Mine] // [Lucian] is killed |
| RAND09 s1 | 17312 | 112 / 115 | Board the [train] / within the turn limit // Turn limit exceeded / [Lucian] is killed |
| RAND10 s1 | 11936 | 70 / 73 | Defeat [all enemies] // [Lucian] is killed |
| RAND12 s1 | 13216 | 66 / 83 | Rescue [Duren] // [Lucian] is killed |
| RAND13 s1 | 12448 | 76 / 77 | Break through the [gate] // [Lucian] is killed |
| RAND14 s1 | 11936 | 70 / 73 | Defeat [all enemies] // [Lucian] is killed |
| RAND15 s1 | 11936 | 70 / 73 | Defeat [all enemies] // [Lucian] is killed |
| RAND16 s1 | 17312 | 113 / 115 | Protect [Orange] and / defeat [all enemies] // [Orange] is killed / [Lucian] is killed |
| RAND17 s1 | 11936 | 70 / 73 | Defeat [all enemies] // [Lucian] is killed |
| RAND18 s1 | 15904 | 102 / 104 | Reach the top floor and / rescue the [prisoners] // [Lucian] is killed |
| RAND19 s1 | 14624 | 85 / 94 | Rescue [the King] / and [Carol] // [Lucian] is killed |
| RAND20 s1 | 14496 | 88 / 93 | Enter the [Heavy Water] / [Treatment Facility] // [Lucian] is killed |
| RAND21 s1 | 16416 | 107 / 108 | Destroy the [Heavy Water] / [Treatment Facility] // [Orange] is killed / [Lucian] is killed |
| RAND22 s1 | 13088 | 66 / 82 | Rescue [Leome] // [Lucian] is killed |
| RAND23 s1 | 11936 | 70 / 73 | Defeat [all enemies] // [Lucian] is killed |
| RAND24 s1 | 12960 | 72 / 81 | Board the [airship] // [Lucian] is killed |
| RAND25 s1 | 16160 | 102 / 106 | Reach the lead car and / defeat [Helder] // [Lucian] is killed |
| RAND26 s1 | 12192 | 66 / 75 | Defeat [Helder] // [Lucian] is killed |
| RAND27 s1 | 11936 | 70 / 73 | Defeat [all enemies] // [Lucian] is killed |
| RAND28 s1 | 11936 | 70 / 73 | Defeat [all enemies] // [Lucian] is killed |
| RAND29 s1 | 11936 | 62 / 73 | Defeat [Vlad] // [Lucian] is killed |
| RAND30 s1 | 11936 | 62 / 73 | Defeat [Vlad] // [Lucian] is killed |
| SENG00 s1 | 16928 | 49 / 112 | Victory! / Items / Money / Turns Taken / Turns |

## Command-label sprites (batch 3, `side/`)

`MEM01.PAC` s1 and `MM01.PS` s1 are raw nested PACs: three BPE streams (pixel pool, sprite table of n x 8 B `w, h, vram addr/8, size word`, 256-colour palette). `wachgfx.parse_sprite_sheet / get_sprite / put_sprite / rebuild_sprite_sheet` edit sprites and re-encode only the pool stream into its original slot (zero padded after the stream, header N is the true stream length); the offset table, sprite-table stream and palette stream stay byte-identical. Outputs `side/MEM_s1.bin` (11713 B) and `side/MM_s1.bin` (12407 B) have exactly the original length. The size word is only w/8 and h, so the bank is not stored in the table: all 12 labels use only the nibbles the originals use (14..23: ink nibble 1 on transparent 0; 24, 25: fill 11, outline 15 on 0), so the game's own bank/colour setting applies unchanged. The review sheet colours them with palette bank 1 as an assumption (bank 1 gives dark ink, grey/white for Yes/No, which matches the original look); it is not verified. Panel colours behind the labels are illustrative.

Changed (same sprite size, left aligned, Tahoma Bold hinted bitmap, crisp 1-bit): 14 移動 Move, 15 攻撃 Attack (9 px font, small), 16 アクション Action, 17 待機 Wait, 18 通常攻撃 Normal, 19 装器技 Tech, 20 超装器技 SuperTech, 21 スイッチ Switch, 22 アイテム Item, 23 回復 Heal ("Recover" only fits at an unreadable size), 24 はい Yes, 25 いいえ No. MEM and MM carry the same 12 label sprites at the same addresses; MM's extra sprites (67-87) are effects, digits and the English "HEAT" and have no Japanese. Sprites 3-13 are command icons, 26-41/48-57 digit icons, none with text. Not checked in the game.

## Two-cell shop labels (`make_glyphs.py`)

`font_glyphs.bin` holds 14 16x16 glyphs (7 words x 2 cells) for font cells 0xd00-0xd0d, blank in the original `ASCII.PAC` section 0: Perm, Ltd., Item, Spec (shop tabs 恒久 制限 消費 特殊) and Buy, Sell, Back (購入 売却 取消). Each word is built from the game's own 16x16 Latin letters, cropped to their ink and squeezed horizontally to 0.66-0.7 of their width (columns OR-sampled), centred in 32 px. `font_glyphs.json` maps each word to its tokens (`0d20`-`0d2d`), which `text/SHOPDATA.json` uses as `<xxxx xxxx>` markers. Review: `review_glyphs.png`. Regenerate: `python3 -I make_glyphs.py ASCII.PAC .`

## Status

All the graphics above are wired into the build (`tools/build_sections.py --gfx-dir`) as decoder-hook replacements, nested-pool swaps, side patches or, for the glyphs, a runtime copy. Seen in the emulator: the unit names, the command labels Move/Attack/Action/Wait/Normal, and the stage card "Path". The rest are checked only on the review sheets. Other banner-like art the 2021 patch did not redraw was not surveyed exhaustively.

## Save-memory warnings (`BACKUP.PAC`)

`make_backup.py` rebuilds the three raw scenes of `BACKUP.PAC`: system RAM not formatted, cartridge RAM not formatted, and not enough free space with Yes/No. Text pixels (bank 0 index 15) take their row's band colour, then the English is drawn in the half-width game letters (`tools/halfwidth.py`), aligned to the 16 px cell grid so cells dedupe. "Yes" and "No" use bank-1 indices 15 and 14 inside the bank-1 cells (rows 7-8, columns 7-12), because the game moves the highlight by swapping bank 1's palette. Output: `raw/BACKUP.PAC` (whole file, 49,388 bytes, section table unchanged) and `raw/review_BACKUP.png`. Regenerate: `python3 -I make_backup.py CUE raw`. The runtime copies it over the loaded file (see the README, Verification).

## Save-screen menus and header (`BUP_DATA.PAC` sections 1 and 3)

`make_bup.py` redraws two sprites in the 8bpp pool of `BUP_DATA.PAC` section 1 (table in section 0: w, h, address/8 from 0x2000, mode): sprite 2, 本体RAM / カートリッジRAM, becomes System RAM / Cartridge RAM, and sprite 3, セーブ / ロード, becomes Save / Load. Each line is a 16-row band with its own bar/text colour indices (129/133, 130/134, 131/135, 132/136), which the game swaps to show the highlight. Text pixels take the bar index, and the English is drawn in the text index with the half-width game letters, centred. Output `BUP_DATA_s1.bin` (11,904 bytes, same as the original) and `review_BUP_DATA_s1.png`. 

The load/save header strip (ロード 本体RAM and its variants) is not a sprite or text: it is spare cells at the end of section 3, the 8bpp VDP2 scene behind the save list, which the game writes into cell row 1 (units 192 194 196 | 218 220 222 224 228 for Load + System RAM, read from VDP2 VRAM at the load screen). Char units are 128 bytes, so only even units are whole 16x16 cells. The same script erases the Japanese (colours 17-22 inside bar rows 2-11) to the fill (23) and writes Load: (192-196), Save: (210-214 and 230-234), System RAM (218-224, 228 stays the end cap) and Cartridge RAM (198-208) in the game's 8x16 small font (`ASCII.PAC` section 1) at a 6 px advance in white (17); 216 and 226 become plain bar. The unit roles match the 2021 fan patch's LOAD:/SAVE:/SYSTEM/CARTRIDGE cells. Output `BUP_DATA_s3.bin` (32,800 bytes, same as the original) and `review_BUP_DATA_s3.png` (the four header lines, original above English). Regenerate both sections: `python3 -I make_bup.py CUE .`


## Equipment names (`SHOPDATA` s2, `STDAT` s1, `MM01-31` s7)

`make_equip.py` rewrites the 38 equipment names drawn in the tall 8x16 font (`ASCII.PAC` section 1; code word = glyph − 0x80: 0 blank, 1-10 digits, 11-36 A-Z, 0x30 dash, katakana from 0x33; no lowercase). `SHOPDATA` s2 (shop item list) and `STDAT` s1 hold them as a width word plus that many codes from 0xa8 / 0x30b4, followed by a pointer table, so widths and offsets stay fixed; `MM` s7 holds 39 fields of 13 words from 0x1a40 (a dash row first), byte-identical in all 31 files. The English follows the MM s10 names in capitals, fitted to the shop field width (and to 12 in MM). `STDAT_s1.bin` is patched in place on top of `make_names.py`'s unit names; only the equipment code words change. Regenerate: `python3 -I make_equip.py CUE .` (idempotent).