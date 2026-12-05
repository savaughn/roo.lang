# Disc metadata files (WACH_*.TXT)

`WACH_ABS.TXT` and `WACH_BIB.TXT` are the ISO 9660 abstract and bibliographic files named in the disc's volume descriptor. The originals are Shift-JIS: ゲームタイトル　バッケンローダー / ゲーム内容　シミュレーション・ＲＰＧ (abstract) and ... / ゲーム内容　オリジナルタイトル (bibliographic). `WACH_CPY.TXT` is already English (`Copyright(c)SEGA ENTERPRISES,LTD 1998`).

The game never reads them: the executable contains no `.TXT` file names (checked 2026-11-08), so they are not shown on screen. The physical-disc pack swaps data as the game decodes it and cannot change files on the disc. The English versions here are for anyone rebuilding a disc image; keep each file's ISO extent in mind (73 and 67 bytes originally).
