# Wachenroeder pre-battle (PSEL) unit-screen name: where it comes from

## Answer
The name is **font text, not a bitmap**. It is a string of u16 codes stored in the unit database of
**PSEL.PAC section 6** (the PSEL screen's own copy), and drawn with the **8x16 "tall" font in
ASCII.PAC section 1** (not the 16x16 dialogue font in section 0, which is why every earlier search for
16x16 tokens / Shift-JIS / EUC found only story dialogue).

Two further identical copies exist, probably used by other screens:
- `STDAT.PAC` section 1 (14792 B decoded): the map-menu "status" screen. Its frame is STDAT s3 (VDP2 scene with LV/HP/AT/DF/... labels as graphics and a *blank* name area) and its 192x88 body-diagram is s2.
- `MM01..MM31.PS` section 8 (5268 B, 'padded' BPE stream): 1-byte-per-glyph copy with short names (ルシアン) in 11-byte slots at 0x7.., plus an extended list that has the full ルシアン・ティラー at ~0x1f8.
Which table the PSEL screen reads at runtime was NOT confirmed by a RAM dump or the executable; PSEL s6 is the natural owner (screen named PSEL, text identical to STDAT s1). A translation must patch all three to be safe.

## Evidence
1. Screenshot crop vs font render: `<session scratch folder, no longer available>` (top: screenshot, bottom: ASCII.PAC s1 glyph pairs for codes 7d 49 34 85 2f 58 35 7b 30). Pixel overlap (IoU) of the render with the screenshot mask is 0.84 at 1:1 scale, pitch 8 px, 16 rows (best of a search over height 11-17, pitch 8-9). The 16x16 font scaled/subsampled to fit scores 0.20 (wrong font).
   Glyphs are 8 px wide, 1 px strokes, katakana is the thin full-height set; with the 3 blank rows top and 1-2 bottom, that gives the ~11-12 px visible height and 8 px pitch.
2. Font: `ASCII.PAC` s1 (5376 B = 672 8x8 1bpp tiles, MSB-left). Render: `ascii_s1_8x16pairs.png`, `kana_labeled.png`, `kana_labeled2.png` (indices labelled).
   - Tiles 0..255 (pair index k = 0..127): 8x8 single-tile font (box/bar tiles, then ASCII punctuation, digits, upper and lower case, tile index = ASCII code).
   - Pairs k = 128..299: **8x16 glyphs, top tile = tile 2k, bottom = tile 2k+1**. k=128 blank, 129-138 digits 0-9, 139-164 A-Z, 165-170 punctuation, 175 ・, 176 ー, 177 ?, 178 !, 179.. katakana in 50-on order ァ ア ィ イ ... ヲ ン ヴ (179..262, with ガ/ザ.. voiced forms as separate glyphs, exact order = string `ァアィイゥウェエォオカガキギクグケゲコゴサザシジスズセゼソゾタダチヂッツヅテデトドナニヌネノハバパヒビピフブプヘベペホボポマミムメモャヤュユョヨラリルレロヮワヰヱヲンヴ`), then △ ▼ & after that. Rest are blank. No lowercase Latin and no hiragana/kanji in the 8x16 set; there is a lowercase set only in the 8x8 half.
   - String code = k - 128 (so 0 = blank, 1-10 = digits, 11-36 = A-Z, 0x2f = ・, 0x30 = ー, 0x31 '?', 0x32 '!', 0x33.. = ァ.., ル = 0x7d, シ = 0x49 ... kana start at 179-128 = 0x33; ル=253-128=0x7d).
3. Where the string lives: found by an offset-invariant (delta) search over every file, decoded BPE section and nested PAC of the disc (orig/ + 266 files that orig/ lacked, extracted from track1 to `names/disc_extra/`), for 1-byte and 2-byte elements, using the 8x16 glyph indices. Script `names/rec2.py`. Hits: PSEL.PAC/s6, STDAT.PAC/s1, MM01-31.PS/s8 only (all BPE sections; none raw on disc). `names/dec8.py` has the code table.
   Lucian string: u16 BE `007d 0049 0034 0085 002f 0058 0035 007b 0030` = ル シ ア ン ・ テ ィ ラ ー (no terminator word; the length is the record's first word).

## Record layout (STDAT s1 shown; PSEL s6 is the same records shifted by +0x4e8 bytes, i.e. name 0 at decoded offset 0x500 because it has a 0x4fa-byte prefix of s32 values)
Per unit (14 units, stride about 0x348 bytes; units: ルシアン・ティラー, キャロル・ミュー, タイタス・グローン, フランキー・ザッパ, スモール・フェイシズ, オレンジ・デラックス, ケミカル, ヴェルベット, アイドル・レース, ファットボーイ・スリム, デュレン・マット, ブノワ, ゲオルグ・カーン, レオノーラ):
- 3 header words `[name_len, 0x0009, 0x0002]`  (name_len = number of glyphs: 9 for Lucian, 8 for キャロル・ミュー ...)
- name glyph codes (u16 each, name_len of them)
- then up to 3 more strings, each preceded by a 3-word header `[len, 0x0019, n]` : weapon name (e.g. ソードオブシュルト), then 2 special-attack names (ヴューテンストーム, デュナミートエクストリーム). First record at STDAT s1 byte 0x12 (words 0x18..), others at 0x360, 0x6a8, 0x9f0, 0xd38, 0x1088, 0x13e0, 0x1724, 0x1a70, 0x1dc8, 0x2118, 0x245c, 0x27a8, 0x2af8 (header position; in PSEL s6: 0x4fa, 0x848, 0xb90, 0xed8, 0x1220, 0x1570, 0x18c8, 0x1c0c, 0x1f58, 0x22b0, 0x2600, 0x2944, 0x2c90, 0x2fe0).
- followed by per-level stat rows (u16: HP, AT, ... e.g. `00c8 0064 003d ...`, level 1 HP 200 = 0xc8) and `0021 / 0x2b` bytes of tables; the same table feeds LV/HP numbers (digits drawn with the same font).
Not decoded: the stat-row meaning, the 9-word prefix at the start of STDAT s1, STDAT s0 (description text as 16x16 tokens, e.g. weapon descriptions 近接：五剣帝のスレッジ原理をコピーした剣) which is a different (16x16) text path.

## Compression
Both PSEL.PAC s6 and STDAT.PAC s1 are BPE streams (wachpac kind 'stream'); decoded data is the table above. The font (ASCII.PAC s1) is also BPE. Nothing is raw on disc, so a patch must re-encode these sections (wachpac.pack handles it) and keep the section length sane.

## Translation implications
- Latin names must use the 8x16 set: only A-Z, 0-9, a few punctuation (. , ・ ー ? ! ( ) etc. in k 165..178 region) are available; lowercase does not exist in the tall set. Mixed-case needs either new tall glyphs added to ASCII.PAC s1 (blank pairs exist from k=299 to 335, 36 free pairs) or switching the draw routine, which was not examined.
- Name width = 8 px per glyph; the panel slot fits about 9-12 glyphs (Lucian 9 glyphs = 72 px, panel text line starts x~76 and the LV label sits at ~x 180).
- Not verified: that the executable draws the name with exactly this code (no disassembly of the draw routine); runtime memory was not dumped. The 0.84 IoU glyph match and byte-exact 9-glyph string match are strong static evidence.

## Files (all in this directory)
FINDINGS.md, r1.py (font16/ASCII s1 export), rec2.py (delta search), dec8.py (8x16 code table), compare_name.png, ascii_s1_8x16pairs.png, kana_labeled.png, kana_labeled2.png, STATUS_plane.png (STATUS.PS = background only), stdat_s2_img.png / stdat_s3_scene.png (status-screen frame, name area blank), stdat_s1.bin, psel_s6.bin, mm01_s8.bin, disc_extra/ (extracted extra disc files).
