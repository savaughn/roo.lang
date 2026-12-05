# Wachenroeder unit-name tables (names, weapons, special attacks)

Generated from one reviewed row set; outputs are complete decoded sections with the original length:
`PSEL_s6.bin` (PSEL.PAC section 6, 13208 B), `STDAT_s1.bin` (STDAT.PAC section 1, 14792 B, same 14-unit table),
`MM01_s8.bin` (MM01.PS section 8, 5268 B; MM01-MM31 section 8 are byte-identical, so one output covers all 31 files).
Only glyph code words/bytes inside the strings change. Codes: 0 blank, 1-10 digits, 11-36 A-Z, 0x2f dot, 0x30 dash, 0x31 ?, 0x32 !.

## Layouts

- PSEL s6 / STDAT s1: per unit four strings, each `[len, w1, w2]` header words then `len` u16 codes (header and `len` unchanged; English is left-aligned and padded with blank 0 up to `len`). PSEL record headers at 0x4fa + n*~0x348, STDAT 0x4e8 lower.
- MM s8, 1 byte per glyph, three parts: (a) 46 short-name slots of 11 bytes at 0x000-0x1f9, **right-aligned** (slot 11 blank); (b) 46 records of 55 bytes from 0x1fa: name field 16 bytes (+0, left-aligned), weapon field 13 (+16), attack 1 field 13 (+29), attack 2 field 13 (+42), all left-aligned; (c) after 0xbdc (not text) image/palette/other data, untouched.
  Unused attack fields hold 13 x 0x30 (dash filler) and unused fields blank; both are left untouched. Record 11 is blank; the record order is the 11 player units, a blank, then Georg, Leonora/Madame Leonora, Leome, Blue Oyster, Vlad, Helder, Walter, Gilberto, Slapp, Caliph, Caesar, Anita, Style, Neue Vlad, Blind Guardian A-D, the three monkeys, Discharge, Pickbag, Tempest, Metro, Beryl A/B, PFM, Bandits A/B, Blind Lord, Conflict, Guardian Easy, Benoit.
  Capacity used in MM: short 11, name 14, weapon 12, attack 13, i.e. the largest string actually seen in that column (the field itself is 16/13/13/13 wide, but the true draw width was not confirmed). English in MM may be longer than the Japanese string within that capacity; in PSEL/STDAT the string length is the header `len` and is never exceeded.
- Allowed glyphs: A-Z 0-9 blank dot dash ? !. The 0x89 "&" glyph exists in the font but is outside the set, so "&" became the dot.


## PSEL.PAC section 6 (decoded offsets of the first code word)

| Offset | Japanese | English | Glyphs (orig / new) |
|---|---|---|---|
| 0x0500 | ルシアン・ティラー | LUCIAN T | 9 / 8 |
| 0x0518 | ソードオブシュルト | SCHULT SW | 9 / 9 |
| 0x0530 | ヴューテンストーム | RAGESTORM | 9 / 9 |
| 0x0548 | デュナミートエクストリーム | DYNAMIT EXTRM | 13 / 13 |
| 0x084e | キャロル・ミュー | CARROL M | 8 / 8 |
| 0x0864 | ヴァイヒフィスト | SOFTFIST | 8 / 8 |
| 0x087a | カインバックフィッシュ | KAIN BACKFS | 11 / 11 |
| 0x0896 | シュトゥルムブリューテ | STURM BLUTE | 11 / 11 |
| 0x0b96 | タイタス・グローン | TITUS G | 9 / 7 |
| 0x0bae | ドンナーンランス | DONLANCE | 8 / 8 |
| 0x0bc4 | クレフティヒスロー | KRAFTHROW | 9 / 9 |
| 0x0bdc | フールオンザファルバイル | FOOLFALLBEIL | 12 / 12 |
| 0x0ede | フランキー・ザッパ | FRANKIE Z | 9 / 9 |
| 0x0ef6 | タプファーヘルム | TAPFERHM | 8 / 8 |
| 0x0f0c | クラウチングカノーネ | CROUCH GUN | 10 / 10 |
| 0x0f26 | クラフトアクトアッパー | KRAFT UPPER | 11 / 11 |
| 0x1226 | スモール・フェイシズ | SMALLFACES | 10 / 10 |
| 0x1240 | ブーメランフリューゲル | BOOMER WING | 11 / 11 |
| 0x125c | シュヴァルベカッター | SWALLOWCUT | 10 / 10 |
| 0x1276 | ツインターンファルケ | TWIN FALKE | 10 / 10 |
| 0x1576 | オレンジ・デラックス | ORANGE DLX | 10 / 10 |
| 0x1590 | パンツァーファウストDX | PZRFAUST DX | 12 / 11 |
| 0x15ae | グレネードヴェルファー | GRENADE LCH | 11 / 11 |
| 0x15ca | ツヴァイマールグレネード | 2X GRENADE | 12 / 10 |
| 0x18ce | ケミカル | CHEM | 4 / 4 |
| 0x18dc | エンデルングボール | CHGE BALL | 9 / 9 |
| 0x18f4 | リーゼングロースバーレル | GIANT BARREL | 12 / 12 |
| 0x1912 | ドレーウングシュート | SPIN SHOOT | 10 / 10 |
| 0x1c12 | ヴェルベット | VELVET | 6 / 6 |
| 0x1c24 | ディヒテリッシュボウ | POETIC BOW | 10 / 10 |
| 0x1c3e | ルーイヒサザンウインド | CALM S WIND | 11 / 11 |
| 0x1c5a | ハイリヒノーザンストーム | HOLY N STORM | 12 / 12 |
| 0x1f5e | アイドル・レース | IDLERACE | 8 / 8 |
| 0x1f74 | フェアエンダーングローブ | CHANGE GLOBE | 12 / 12 |
| 0x1f92 | ニートリヒスキップ＆ラブ | SKIP・LOVE | 12 / 9 |
| 0x1fb0 | リューリヒアタック＆ピース | ATTACK・PEACE | 13 / 12 |
| 0x22b6 | ファットボーイ・スリム | FATBOY SLIM | 11 / 11 |
| 0x22d2 | シュピッツェナイフ | TIP KNIFE | 9 / 9 |
| 0x22ea | ミリオンメテオーレ | 1M METEOR | 9 / 9 |
| 0x2302 | シューティングシュテルン | SHOOTINGSTAR | 12 / 12 |
| 0x2606 | デュレン・マット | DURRENMT | 8 / 7 |
| 0x261c | スレッジソード | SLEDGE | 7 / 6 |
| 0x2630 | ブロウダウンリンゲ | BLOWDOWN | 9 / 8 |
| 0x2648 | ドライガングゲトリーベ | 3GEAR DRIVE | 11 / 11 |
| 0x294a | ブノワ | BEN | 3 / 3 |
| 0x2956 | アルターブラオドラゴン | BLUE DRAGON | 11 / 11 |
| 0x2972 | リュウーガーショウーザン | RYUGA SHOZAN | 12 / 12 |
| 0x2990 | オウギーリュウーザンーラク | OGI RYUZAN | 13 / 10 |
| 0x2c96 | ゲオルグ・カーン | GEORGE K | 8 / 7 |
| 0x2cac | グルントザッツブレード | GRUND BLADE | 11 / 11 |
| 0x2cc8 | シュトルツシュトーツ | STOLZSTOSS | 10 / 10 |
| 0x2ce2 | ファレングライヒフェレン | FAREN GLEICH | 12 / 12 |
| 0x2fe6 | レオノーラ | LEONO | 5 / 5 |
| 0x2ff6 | モーントラング＆クルツ | LONG・SHORT | 11 / 10 |
| 0x3012 | コダチノホウーツバメ | TSUBAME | 10 / 7 |
| 0x302c | タチノチュウダンーイズナ | CHUDAN IZUNA | 12 / 12 |

## STDAT.PAC section 1

| Offset | Japanese | English | Glyphs (orig / new) |
|---|---|---|---|
| 0x0018 | ルシアン・ティラー | LUCIAN T | 9 / 8 |
| 0x0030 | ソードオブシュルト | SCHULT SW | 9 / 9 |
| 0x0048 | ヴューテンストーム | RAGESTORM | 9 / 9 |
| 0x0060 | デュナミートエクストリーム | DYNAMIT EXTRM | 13 / 13 |
| 0x0366 | キャロル・ミュー | CARROL M | 8 / 8 |
| 0x037c | ヴァイヒフィスト | SOFTFIST | 8 / 8 |
| 0x0392 | カインバックフィッシュ | KAIN BACKFS | 11 / 11 |
| 0x03ae | シュトゥルムブリューテ | STURM BLUTE | 11 / 11 |
| 0x06ae | タイタス・グローン | TITUS G | 9 / 7 |
| 0x06c6 | ドンナーンランス | DONLANCE | 8 / 8 |
| 0x06dc | クレフティヒスロー | KRAFTHROW | 9 / 9 |
| 0x06f4 | フールオンザファルバイル | FOOLFALLBEIL | 12 / 12 |
| 0x09f6 | フランキー・ザッパ | FRANKIE Z | 9 / 9 |
| 0x0a0e | タプファーヘルム | TAPFERHM | 8 / 8 |
| 0x0a24 | クラウチングカノーネ | CROUCH GUN | 10 / 10 |
| 0x0a3e | クラフトアクトアッパー | KRAFT UPPER | 11 / 11 |
| 0x0d3e | スモール・フェイシズ | SMALLFACES | 10 / 10 |
| 0x0d58 | ブーメランフリューゲル | BOOMER WING | 11 / 11 |
| 0x0d74 | シュヴァルベカッター | SWALLOWCUT | 10 / 10 |
| 0x0d8e | ツインターンファルケ | TWIN FALKE | 10 / 10 |
| 0x108e | オレンジ・デラックス | ORANGE DLX | 10 / 10 |
| 0x10a8 | パンツァーファウストDX | PZRFAUST DX | 12 / 11 |
| 0x10c6 | グレネードヴェルファー | GRENADE LCH | 11 / 11 |
| 0x10e2 | ツヴァイマールグレネード | 2X GRENADE | 12 / 10 |
| 0x13e6 | ケミカル | CHEM | 4 / 4 |
| 0x13f4 | エンデルングボール | CHGE BALL | 9 / 9 |
| 0x140c | リーゼングロースバーレル | GIANT BARREL | 12 / 12 |
| 0x142a | ドレーウングシュート | SPIN SHOOT | 10 / 10 |
| 0x172a | ヴェルベット | VELVET | 6 / 6 |
| 0x173c | ディヒテリッシュボウ | POETIC BOW | 10 / 10 |
| 0x1756 | ルーイヒサザンウインド | CALM S WIND | 11 / 11 |
| 0x1772 | ハイリヒノーザンストーム | HOLY N STORM | 12 / 12 |
| 0x1a76 | アイドル・レース | IDLERACE | 8 / 8 |
| 0x1a8c | フェアエンダーングローブ | CHANGE GLOBE | 12 / 12 |
| 0x1aaa | ニートリヒスキップ＆ラブ | SKIP・LOVE | 12 / 9 |
| 0x1ac8 | リューリヒアタック＆ピース | ATTACK・PEACE | 13 / 12 |
| 0x1dce | ファットボーイ・スリム | FATBOY SLIM | 11 / 11 |
| 0x1dea | シュピッツェナイフ | TIP KNIFE | 9 / 9 |
| 0x1e02 | ミリオンメテオーレ | 1M METEOR | 9 / 9 |
| 0x1e1a | シューティングシュテルン | SHOOTINGSTAR | 12 / 12 |
| 0x211e | デュレン・マット | DURRENMT | 8 / 7 |
| 0x2134 | スレッジソード | SLEDGE | 7 / 6 |
| 0x2148 | ブロウダウンリンゲ | BLOWDOWN | 9 / 8 |
| 0x2160 | ドライガングゲトリーベ | 3GEAR DRIVE | 11 / 11 |
| 0x2462 | ブノワ | BEN | 3 / 3 |
| 0x246e | アルターブラオドラゴン | BLUE DRAGON | 11 / 11 |
| 0x248a | リュウーガーショウーザン | RYUGA SHOZAN | 12 / 12 |
| 0x24a8 | オウギーリュウーザンーラク | OGI RYUZAN | 13 / 10 |
| 0x27ae | ゲオルグ・カーン | GEORGE K | 8 / 7 |
| 0x27c4 | グルントザッツブレード | GRUND BLADE | 11 / 11 |
| 0x27e0 | シュトルツシュトーツ | STOLZSTOSS | 10 / 10 |
| 0x27fa | ファレングライヒフェレン | FAREN GLEICH | 12 / 12 |
| 0x2afe | レオノーラ | LEONO | 5 / 5 |
| 0x2b0e | モーントラング＆クルツ | LONG・SHORT | 11 / 10 |
| 0x2b2a | コダチノホウーツバメ | TSUBAME | 10 / 7 |
| 0x2b44 | タチノチュウダンーイズナ | CHUDAN IZUNA | 12 / 12 |

## MM01-31.PS section 8 (identical in all 31 files)

| Offset | Field | Rec | Japanese | English | Glyphs (orig / new) |
|---|---|---|---|---|---|
| 0x0000 | short | 0 | ルシアン | LUCIAN | 4 / 6 |
| 0x000b | short | 1 | キャロル | CARROL | 4 / 6 |
| 0x0016 | short | 2 | タイタス | TITUS | 4 / 5 |
| 0x0021 | short | 3 | ザッパ | ZAPPA | 3 / 5 |
| 0x002c | short | 4 | スモール | SMALL | 4 / 5 |
| 0x0037 | short | 5 | オレンジ | ORANGE | 4 / 6 |
| 0x0042 | short | 6 | ケミカル | CHEMICAL | 4 / 8 |
| 0x004d | short | 7 | ヴェルベット | VELVET | 6 / 6 |
| 0x0058 | short | 8 | アイドル | IDLE | 4 / 4 |
| 0x0063 | short | 9 | ファットボーイ | FATBOY | 7 / 6 |
| 0x006e | short | 10 | デュレン | DURRENMATT | 4 / 10 |
| 0x0084 | short | 12 | ゲオルグ | GEORGE | 4 / 6 |
| 0x008f | short | 13 | レオノーラ | LEONORA | 5 / 7 |
| 0x009a | short | 14 | レオーメ | LEOME | 4 / 5 |
| 0x00a5 | short | 15 | オイスター | OYSTER | 5 / 6 |
| 0x00b0 | short | 16 | ヴラド | VLAD | 3 / 4 |
| 0x00bb | short | 17 | ヘルダー | HOLDER | 4 / 6 |
| 0x00c6 | short | 18 | ワルター | WALTER | 4 / 6 |
| 0x00d1 | short | 19 | ジルベルト | GILBERTO | 5 / 8 |
| 0x00dc | short | 20 | スラップ | SLAPP | 4 / 5 |
| 0x00e7 | short | 21 | カリフ | CALIPH | 3 / 6 |
| 0x00f2 | short | 22 | チェザール | CAESAR | 5 / 6 |
| 0x00fd | short | 23 | アニタ | ANITA | 3 / 5 |
| 0x0108 | short | 24 | スタイル | STYLE | 4 / 5 |
| 0x0113 | short | 25 | ノイエ・ヴラド | NEUE VLAD | 7 / 9 |
| 0x011e | short | 26 | ブラインド・GーA | BLIND G A | 9 / 9 |
| 0x0129 | short | 27 | ブラインド・GーB | BLIND G B | 9 / 9 |
| 0x0134 | short | 28 | ブラインド・GーC | BLIND G C | 9 / 9 |
| 0x013f | short | 29 | ブラインド・GーD | BLIND G D | 9 / 9 |
| 0x014a | short | 30 | ミザル | MIZARU | 3 / 6 |
| 0x0155 | short | 31 | イワザル | IWAZARU | 4 / 7 |
| 0x0160 | short | 32 | キカザル | KIKAZARU | 4 / 8 |
| 0x016b | short | 33 | ディスチャージ | DISCHARGE | 7 / 9 |
| 0x0176 | short | 34 | ピックバッグ | PICKBAG | 6 / 7 |
| 0x0181 | short | 35 | テンペスト | TEMPEST | 5 / 7 |
| 0x018c | short | 36 | メトロ | METRO | 3 / 5 |
| 0x0197 | short | 37 | ベリル・A | BERYL A | 5 / 7 |
| 0x01a2 | short | 38 | ベリル・B | BERYL B | 5 / 7 |
| 0x01ad | short | 39 | PFM | PFM | 3 / 3 |
| 0x01b8 | short | 40 | バンディッツ・A | BANDITS A | 8 / 9 |
| 0x01c3 | short | 41 | バンディッツ・B | BANDITS B | 8 / 9 |
| 0x01ce | short | 42 | ブラインド・ロード | BLIND LORD | 9 / 10 |
| 0x01d9 | short | 43 | コンフリクト | CONFLICT | 6 / 8 |
| 0x01e4 | short | 44 | G・イージー | G EASY | 6 / 6 |
| 0x01ef | short | 45 | ブノワ | BENOIT | 3 / 6 |
| 0x01fa | name | 0 | ルシアン・ティラー | LUCIAN TILLER | 9 / 13 |
| 0x020a | weapon | 0 | ソードオブシュルト | SCHULT SWORD | 9 / 12 |
| 0x0217 | attack1 | 0 | ヴューテンストーム | RAGE STORM | 9 / 10 |
| 0x0224 | attack2 | 0 | デュナミートエクストリーム | DYNAMIT EXTRM | 13 / 13 |
| 0x0231 | name | 1 | キャロル・ミュー | CARROL MEW | 8 / 10 |
| 0x0241 | weapon | 1 | ヴァイヒフィスト | SOFT FIST | 8 / 9 |
| 0x024e | attack1 | 1 | カインバックフィッシュ | KAIN BACKFS | 11 / 11 |
| 0x025b | attack2 | 1 | シュトゥルムブリューテ | STURM BLUTE | 11 / 11 |
| 0x0268 | name | 2 | タイタス・グローン | TITUS GROAN | 9 / 11 |
| 0x0278 | weapon | 2 | ドンナーンランス | DONNER LANCE | 8 / 12 |
| 0x0285 | attack1 | 2 | クレフティヒスロー | KRAFTIG THROW | 9 / 13 |
| 0x0292 | attack2 | 2 | フールオンザファルバイル | FOOL FALLBEIL | 12 / 13 |
| 0x029f | name | 3 | フランキー・ザッパ | FRANKIE ZAPPA | 9 / 13 |
| 0x02af | weapon | 3 | タプファーヘルム | TAPFER HELM | 8 / 11 |
| 0x02bc | attack1 | 3 | クラウチングカノーネ | CROUCHING GUN | 10 / 13 |
| 0x02c9 | attack2 | 3 | クラフトアクトアッパー | KRAFT UPPER | 11 / 11 |
| 0x02d6 | name | 4 | スモール・フェイシズ | SMALL FACES | 10 / 11 |
| 0x02e6 | weapon | 4 | ブーメランフリューゲル | BOOMER WING | 11 / 11 |
| 0x02f3 | attack1 | 4 | シュヴァルベカッター | SWALLOW CUT | 10 / 11 |
| 0x0300 | attack2 | 4 | ツインターンファルケ | TWIN FALKE | 10 / 10 |
| 0x030d | name | 5 | オレンジ・デラックス | ORANGE DELUXE | 10 / 13 |
| 0x031d | weapon | 5 | パンツァーファウストDX | PZRFAUST DX | 12 / 11 |
| 0x032a | attack1 | 5 | グレネードヴェルファー | GRENADE LCH | 11 / 11 |
| 0x0337 | attack2 | 5 | ツヴァイマールグレネード | 2X GRENADE | 12 / 10 |
| 0x0344 | name | 6 | ケミカル | CHEMICAL | 4 / 8 |
| 0x0354 | weapon | 6 | エンデルングボール | CHANGE BALL | 9 / 11 |
| 0x0361 | attack1 | 6 | リーゼングロースバーレル | GIANT BARREL | 12 / 12 |
| 0x036e | attack2 | 6 | ドレーウングシュート | SPIN SHOOT | 10 / 10 |
| 0x037b | name | 7 | ヴェルベット | VELVET | 6 / 6 |
| 0x038b | weapon | 7 | ディヒテリッシュボウ | POETIC BOW | 10 / 10 |
| 0x0398 | attack1 | 7 | ルーイヒサザンウインド | CALM S WIND | 11 / 11 |
| 0x03a5 | attack2 | 7 | ハイリヒノーザンストーム | HOLY N STORM | 12 / 12 |
| 0x03b2 | name | 8 | アイドル・レース | IDLE RACE | 8 / 9 |
| 0x03c2 | weapon | 8 | フェアエンダーングローブ | CHANGE GLOBE | 12 / 12 |
| 0x03cf | attack1 | 8 | ニートリヒスキップ＆ラブ | SKIP・LOVE | 12 / 9 |
| 0x03dc | attack2 | 8 | リューリヒアタック＆ピース | ATTACK・PEACE | 13 / 12 |
| 0x03e9 | name | 9 | ファットボーイ・スリム | FATBOY SLIM | 11 / 11 |
| 0x03f9 | weapon | 9 | シュピッツェナイフ | TIP KNIFE | 9 / 9 |
| 0x0406 | attack1 | 9 | ミリオンメテオーレ | 1M METEOR | 9 / 9 |
| 0x0413 | attack2 | 9 | シューティングシュテルン | SHOOTING STAR | 12 / 13 |
| 0x0420 | name | 10 | デュレン・マット | DURRENMATT | 8 / 10 |
| 0x0430 | weapon | 10 | スレッジソード | SLEDGE SWORD | 7 / 12 |
| 0x043d | attack1 | 10 | ブロウダウンリンゲ | BLOWDOWN | 9 / 8 |
| 0x044a | attack2 | 10 | ドライガングゲトリーベ | 3GEAR DRIVE | 11 / 11 |
| 0x048e | name | 12 | ゲオルグ・カーン | GEORGE KAHN | 8 / 11 |
| 0x049e | weapon | 12 | グルントザッツブレード | GRUND BLADE | 11 / 11 |
| 0x04ab | attack1 | 12 | シュトルツシュトーツ | STOLZ STOSS | 10 / 11 |
| 0x04b8 | attack2 | 12 | ファレングライヒフェレン | FAREN GLEICH | 12 / 12 |
| 0x04c5 | name | 13 | マダム・レオノーラ | MADAME LEONORA | 9 / 14 |
| 0x04d5 | weapon | 13 | モーントラング＆クルツ | LONG・SHORT | 11 / 10 |
| 0x04e2 | attack1 | 13 | コダチノホウーツバメ | TSUBAME | 10 / 7 |
| 0x04ef | attack2 | 13 | タチノチュウダンーイズナ | CHUDAN IZUNA | 12 / 12 |
| 0x04fc | name | 14 | ミス・レオーメ | MISS LEOME | 7 / 10 |
| 0x0533 | name | 15 | ブルー・オイスター | BLUE OYSTER | 9 / 11 |
| 0x056a | name | 16 | ヴラド・レインズ | VLAD REINS | 8 / 10 |
| 0x057a | weapon | 16 | トイフリッシュアーム | DEVILISH ARM | 10 / 12 |
| 0x0587 | attack1 | 16 | ライトアームゼーゲン | R ARM SEGEN | 10 / 11 |
| 0x05a1 | name | 17 | ヘルダー・リーン | HOLDER LEAN | 8 / 11 |
| 0x05b1 | weapon | 17 | スチームシュトラール | STEAM BEAM | 10 / 10 |
| 0x05be | attack1 | 17 | ドライファハストローク | TRIPLE STROKE | 11 / 13 |
| 0x05d8 | name | 18 | ワルター・ワンダレイ | WALTER WANDLEY | 10 / 14 |
| 0x05e8 | weapon | 18 | トルハイト | TORHEIT | 5 / 7 |
| 0x05f5 | attack1 | 18 | グラオザームシザース | CRUEL SHEARS | 10 / 12 |
| 0x060f | name | 19 | ジルベルト・ジル | GILBERTO GIL | 8 / 12 |
| 0x061f | weapon | 19 | ブェルーアウィップ | BUERUA WHIP | 9 / 11 |
| 0x062c | attack1 | 19 | シュランゲファング | SNAKE FANG | 9 / 10 |
| 0x0646 | name | 20 | スラップ・ハッピー | SLAPP HAPPY | 9 / 11 |
| 0x0656 | weapon | 20 | テートリヒサイス | DEATH SCYTHE | 8 / 12 |
| 0x0663 | attack1 | 20 | トーデスシュトラーフェ | DEATH PENALTY | 11 / 13 |
| 0x067d | name | 21 | カリフ・ヴァセック | CALIPH VASEK | 9 / 12 |
| 0x068d | weapon | 21 | クリークスパイラル | WAR SPIRAL | 9 / 10 |
| 0x069a | attack1 | 21 | ヘリッシュエッジ | HELLISH EDGE | 8 / 12 |
| 0x06b4 | name | 22 | チェザール | CAESAR | 5 / 6 |
| 0x06c4 | weapon | 22 | フリーゲンスクロウ | FLYING CLAW | 9 / 11 |
| 0x06d1 | attack1 | 22 | アインシュラークサンダー | THUNDERSTRIKE | 12 / 13 |
| 0x06eb | name | 23 | アニタ・デコブラ | ANITA DECOBRA | 8 / 13 |
| 0x06fb | weapon | 23 | リープリングライフル | SWEET RIFLE | 10 / 11 |
| 0x0708 | attack1 | 23 | エクサクトシューティング | EXACT SHOOT | 12 / 11 |
| 0x0722 | name | 24 | スタイル・カウンシル | STYLE COUNCIL | 10 / 13 |
| 0x0732 | weapon | 24 | ローツェンハンマー | ROTZ HAMMER | 9 / 11 |
| 0x073f | attack1 | 24 | スイングシュレーガー | SWING SLUGGER | 10 / 13 |
| 0x0759 | name | 25 | ノイエ・ヴラド | NEUE VLAD | 7 / 9 |
| 0x0769 | weapon | 25 | エントヴィックルング | DEVELOPMENT | 10 / 11 |
| 0x0776 | attack1 | 25 | エントエアゲープニス | ENDERGEBNIS | 10 / 11 |
| 0x0790 | name | 26 | ブラインド・ガーディアンーA | BLIND GUARD A | 14 / 13 |
| 0x07a0 | weapon | 26 | スレッジソード | SLEDGE SWORD | 7 / 12 |
| 0x07c7 | name | 27 | ブラインド・ガーディアンーB | BLIND GUARD B | 14 / 13 |
| 0x07d7 | weapon | 27 | スレッジハンマー | SLEDGEHAMMER | 8 / 12 |
| 0x07fe | name | 28 | ブラインド・ガーディアンーC | BLIND GUARD C | 14 / 13 |
| 0x080e | weapon | 28 | スレッジシューター | SLEDGE SHOOT | 9 / 12 |
| 0x0835 | name | 29 | ブラインド・ガーディアンーD | BLIND GUARD D | 14 / 13 |
| 0x0845 | weapon | 29 | スレッジボウ | SLEDGE BOW | 6 / 10 |
| 0x086c | name | 30 | ミザル | MIZARU | 3 / 6 |
| 0x087c | weapon | 30 | ミザルチャクラム | CHAKRAM | 8 / 7 |
| 0x08a3 | name | 31 | イワザル | IWAZARU | 4 / 7 |
| 0x08b3 | weapon | 31 | イワザルエッジ | IWAZARU EDGE | 7 / 12 |
| 0x08da | name | 32 | キカザル | KIKAZARU | 4 / 8 |
| 0x08ea | weapon | 32 | キカザルナイフ | KIKA KNIFE | 7 / 10 |
| 0x0911 | name | 33 | ディスチャージ | DISCHARGE | 7 / 9 |
| 0x0921 | weapon | 33 | スレッジカノン | SLEDGECANNON | 7 / 12 |
| 0x0948 | name | 34 | ピックバッグ | PICKBAG | 6 / 7 |
| 0x0958 | weapon | 34 | スレッジバスソー | SLEDGE SAW | 8 / 10 |
| 0x097f | name | 35 | テンペスト | TEMPEST | 5 / 7 |
| 0x098f | weapon | 35 | スレッジスピア | SLEDGE SPEAR | 7 / 12 |
| 0x09b6 | name | 36 | メトロ | METRO | 3 / 5 |
| 0x09c6 | weapon | 36 | スレッジスティック | SLEDGE STICK | 9 / 12 |
| 0x09ed | name | 37 | ベリルーA | BERYL A | 5 / 7 |
| 0x09fd | weapon | 37 | スレッジクラッカー | SLEDGE CRKR | 9 / 11 |
| 0x0a24 | name | 38 | ベリルーB | BERYL B | 5 / 7 |
| 0x0a34 | weapon | 38 | スレッジショット | SLEDGE SHOT | 8 / 11 |
| 0x0a5b | name | 39 | PFM | PFM | 3 / 3 |
| 0x0a6b | weapon | 39 | ガトリング | GATLING | 5 / 7 |
| 0x0a92 | name | 40 | バンディッツーA | BANDITS A | 8 / 9 |
| 0x0aa2 | weapon | 40 | スレッジソード | SLEDGE SWORD | 7 / 12 |
| 0x0ac9 | name | 41 | バンディッツーB | BANDITS B | 8 / 9 |
| 0x0ad9 | weapon | 41 | スレッジゴーガン | SLEDGE GOGUN | 8 / 12 |
| 0x0b00 | name | 42 | ブラインド・ロード | BLIND LORD | 9 / 10 |
| 0x0b10 | weapon | 42 | スレッジブレード | SLEDGE BLADE | 8 / 12 |
| 0x0b37 | name | 43 | コンフリクト | CONFLICT | 6 / 8 |
| 0x0b47 | weapon | 43 | アーム | ARM | 3 / 3 |
| 0x0b6e | name | 44 | ガーディアン・イージー | GUARDIAN EASY | 11 / 13 |
| 0x0b7e | weapon | 44 | スレッジカタール | SLEDGE KATAR | 8 / 12 |
| 0x0ba5 | name | 45 | ブノワ | BENOIT | 3 / 6 |
| 0x0bb5 | weapon | 45 | アルターブラオドラゴン | BLUE DRAGON | 11 / 11 |
| 0x0bc2 | attack1 | 45 | オウギーリュウーザンーラク | OGI RYUZAN | 13 / 10 |

## Readings and uncertainty

Japanese is katakana rendering of German/English; nothing here was checked against audio or an official source. Readings, with confidence:

- Confident: Lucian Tiller, Carrol Mew, Titus Groan, Frankie Zappa, Small Faces, Orange Deluxe, Chemical, Velvet, Idle Race, Fatboy Slim, Duren Matt, Benoit, Georg Kahn, Leonora (given by the project); Style Council, Gilberto Gil, Blue Oyster, Madame Leonora, Miss Leome, Mizaru/Iwazaru/Kikazaru, Gatling, Discharge, Tempest, Metro, Conflict, Sledge weapons (Sword/Hammer/Shooter/Bow/Cannon/Spear/Stick/Shot/Blade/Katar).
- Likely: Schult Sword (Sword of Schult), Dynamit Extreme, Soft Fist (weich), Sturm Blute, Donner Lance, Tapfer Helm, Crouching Kanone, Kraft Act Upper, Boomerang Flugel, Schwalbe Cutter, Twin Turn Falke, Panzerfaust DX, Grenade Werfer, Zwei Mal Grenade (2X), Giant Barrel (Riesengross), Spin Shoot (Drehung), Poetic Bow (dichterisch), Calm South Wind (ruhig), Holy North Storm (heilig), Tip Knife (Spitze), 1M Meteor, Shooting Stern, Blow Down, Drei Gang Getriebe (3 gear drive), Blue Dragon (Alter Blau Drachen), Grund(satz) Blade, Stolz Stoss, Chudan Izuna, Devilish Arm (Teuflisch), Triple Stroke (Dreifach), Cruel Shears (Grausam), Snake Fang, Death Scythe (Todlich Sense), Death Penalty (Todes Strafe), War Spiral (Kriegs Spiral), Hellish Edge, Flying Claw, Darling Rifle (Liebling), Exact Shooting, Swing Slugger, Development (Entwicklung), Steam Strahl.
- Tentative: Rage Storm (Wuten Storm; "Wuten" = rage, literal reading kept in mind), Kain Backfish/Backfisch (maybe "Kein Backfisch"), Kraftig Throw (could be "slow"), Fool on the Fallbeil (Beatles pun, the Fall-/Fallbeil = guillotine reading is a guess), Change Ball / Change Globe (Anderung / Veranderung), Skip & Love and Attack & Peace (first words Niedrig/Neutrich? and Ruhrig unresolved, only the English halves used), Faren Gleich (could be Fallen/Fahren), Long & Short with "Mond" dropped (Mond Lang & Kurz), Tsubame (Kodachi no Hou, Tsubame; Kodachi dropped), Ogi Ryuzan (Ogi, Ryu, Zan, Raku; Raku dropped), Ryuga Shozan (transliteration), Buerua Whip (transliteration, Japanese Bueru-a unclear), Rotz Hammer (Rotzen/Lotzen?), Endergebnis (katakana has T, maybe Entergebnis), R Arm Segen (Segen/Sagen), Torheit, Pickbag (could be Pigbag), Gogun (Go Gun?), Vlad Reins (Raines/Rains), Helder Lean, Walter Wandley (Wanderley?), Caliph Vasek, Anita Decobra, Chakram/Kika Knife shortened (monkey name dropped).
- Name consistency (settled 2026-11-08 by the user: use the dialogue spellings): Durrenmatt (DURRENMATT; DURRENMT in the 8-glyph unit-list slots), George (GEORGE KAHN / GEORGE K), Holder (HOLDER, HOLDER LEAN), Slapp (SLAPP). The RAND objective cards use the same spellings.

## Abbreviations forced by the string length (PSEL/STDAT, exact length)

Lucian T (9), Carrol M (8), Titus G (9), Frankie Z (9), Smallfaces (10), Orange Dlx (10), Chem (4), Idlerace (8), Durrenmt (8), Ben (3), George K (8), Leono (5); weapons/attacks: Schult Sw, Ragestorm, Dynamit Extrm, Softfist, Kain Backfs, Donlance, Krafthrow, Foolfallbeil, Tapferhm, Crouch Gun, Kraft Upper, Boomer Wing, Swallowcut, Pzrfaust DX, Grenade Lch, Chge Ball, Skip dot Love, Attack dot Peace, Shootingstar, Sledge (for Sledge Sword), Blowdown, 3gear Drive, Ogi Ryuzan, Stolzstoss, Long dot Short, Tsubame.
