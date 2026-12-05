# Black/Matrix: native English translation research

**Hardware, 2026-12-04 (reported by the repository owner):** the pack in the example download (`T-20115G_V1.001.lang`, listed in [release/packs.json](../../release/packs.json)) was tested on a Saturn from the real disc and from an SD-card image. Statements below that a pack is emulator-only or untested on a console predate this report.

## Physical-disc pack with movie captions (disc-full-v2, 2026-11-30)

The user ran disc-full-v1 on the real disc on 2026-11-30: Choose your master and the rest of the game showed English, and the two intro movies had no subtitles. That was v1's stated limit, not a fault. v2 is v1 plus captions painted over the movies at run time. Nothing else changed: same overlay (2,264 sectors), same 20 1ST.BIN ranges, same hooks.

- **Pack:** `build/black-matrix/disc-full-v2/T-20115G_V1.001.lang`, 3,526,472 bytes, sha256 `adb522dd65a66a99420ba889e71ece078e0caaa5998e6fd9362c1a8367cda3ca`, BLOB 3,526,344 bytes, sections MTCH, ENTR, BLOB, DISC. `tools/trans check` passes against `build/black-matrix/rerelease/`.
- **Card:** installed 2026-11-30 as `<SD card>/SAROO/TRANS/T-20115G_V1.001.lang`, over v1; `cmp` against the build is identical (same sha256) and `tools/trans check` passes on the card's copy. Every pack in the card's `TRANS` folder is named `.lang` now and none is `.eng`; v1 was there under the `.lang` name when the user ran it, so the cartridge firmware reads `.lang`. v1 is still in `build/black-matrix/disc-full-v1/`. Copying with `cp` left a `._T-20115G_V1.001.lang` metadata file on the card, which was removed.
- **Build:** `CROSS_COMPILE=... python3 games/black-matrix/translation/build_disc.py --out DIR [--movie-pack <v21 pack>]`. It now also needs the original AVIs in `build/black-matrix/graphics/fmv/` (`research/fmv_tools.py extract`) for each clip's size and frame count, and checks their headers against the disc. Host tests: `python3 tests/test_black_matrix_disc.py` (16 pass).
- **Rows:** `translation/movie_captions.py` builds the caption tables from the rows the SD movies were made from: `fmv/subtitles.json` (104 subtitles of OPENING, PROLOGUE and ENDING_A-F), `fmv/opening.json` (four credit cards), `fmv/chapters.json`, `fmv/epilogue.json` and `fmv/endings.json`. 166 cues in 18 clips, 128 distinct captions, 258,436 bytes. The cue list with frame numbers is `movie-captions.json` in the build directory. No wording changed; the Japanese is still ASR-assisted and nobody has listened to it.
- **The Japanese text in the picture stays.** A real drive can't serve the repainted movie sectors, so the credit cards, chapter titles, epilogue and ending cards are still Japanese, with the English next to them: under or above each OPENING credit card, and at the bottom for chapter titles ("Chapter 2", then "Golgotha Prison") and for the epilogue and ending cards. `fmv/disc-cards.json` holds the frames on which each OPENING credit card is visible, measured from the decoded movie; the `t` values in `opening.json` are up to 3.5 s late for the two bottom-right cards.

How it works (`translation/disc_movie.c`, `disc_movie_hook.S`, installed by `disc_entry.c`):
- The player decodes each TrueMotion frame straight into a 16-bit VDP2 bitmap, 288 pixels of a 512-pixel row, alternating between VRAM `0x25e00000` and `0x25e40000`. `0x06039020` decodes one frame. It calls two leaves that nothing else calls: `0x0603919e` waits for the last flip (flag `0x0607a71c`) and returns the back buffer (`0x0607a714`), and `0x060391ac` sets the flag after a good decode. The vertical-blank routine `0x0603850a` then shows that buffer.
- Both leaves become jumps through the literals they used (`0x060391f4`, `0x060391f8`). After a decode, the caption for that frame is painted into the back buffer and the pixels under it are saved. Before the next decode into the same buffer they are put back, so the decoder always works on its own picture. A caption is put back only while the buffer still shows it.
- A held picture (zero-size chunk) is not decoded again, so a caption that starts or ends during a hold is changed on the buffer being shown.
- `0x0608697c` is the index of the video chunk being decoded and `0x06086954` the movie number, the slot of its name at `0x0607a838` (OPENING 2, CHAP02-10 3-11, ENDING_A-F 13-18, PROLOGUE 20, EPILOGUE 21). A clip is captioned only if the stream is 288 wide and has the clip's height.
- Fail closed, as before: the 22 bytes of the two leaves, both literals and both call sites must hold their V1.001 values, or nothing in the pack is installed (`user[2]` = `0xbad5000x`). No 1ST.BIN range may touch them.
- Captions are Tahoma Bold 10 px with a dark outline, as in the SD movies, but drawn at the full 288-pixel width instead of inside the 192-pixel coded picture.

Emulator evidence, 2026-11-30 (`ssrun --backend stock --cart saroo`, original image; summary in `build/black-matrix/disc-full-v2/emu/movie-captions-emulator.json`):
- `movies-natural` (300 s, a screenshot every second): OPENING plays with its subtitles and the four credit captions, PROLOGUE plays to the end with its subtitles, and the game goes on to Choose your master and the Dominna portrait. 2,939 frames painted, 2,939 captions put back, none dropped. Sheets `emu/sheet-movies-natural-0..3.png`.
- Slot tests (`emu/slot-tests/`): a scratch clone of the image with the OPENING.AVI directory record pointed at another clip, and a test pack built with `--caption-alias CLIP=OPENING`. CHAP02 (288x192), EPILOGUE (held pictures), ENDING_A and ENDING_E play to the end with their captions, and no caption pixels are left behind on later frames. The last ENDING_E line shows on the white hold at its spoken time, which the SD movie could not do.

Untested or open:
- **Hardware.** v2 has not run on a Saturn. The emulator does not show what the extra work costs on a real SH-2: per frame with a caption up, about 2,000-3,800 pixels are saved and painted, then put back. If a movie stutters or its sound drifts on hardware, this is the first suspect.
- CHAP03-10, ENDING_B, C, D and F were not played; they share the code and row format of the clips that were. No movie other than OPENING and PROLOGUE played at its own story trigger.
- Caption timing was checked on screenshots 1 s or 0.5 s apart, not frame by frame.
- OPDEMO, STAFF and EVENT have no rows (music only, or already English).

## Physical-disc pack (disc-full-v1, 2026-11-30)

Superseded by disc-full-v2 above, which adds movie captions. The notes below describe the parts v2 keeps unchanged.

For the real T-20115G V1.001 disc in the drive. The SD-image packs below replace sectors (FMAP), which the firmware can't do for a real disc, and it ignores a pack without a `DISC` section there. This pack carries the same text and graphics as the v17/v21 SD packs, without the movies, and puts them into RAM itself.

- **Pack:** `build/black-matrix/disc-full-v1/T-20115G_V1.001.eng`, 3,233,852 bytes, sha256 `bcae6b14e09b21d379d78e4cc7256512c3f3653a162b881aea4d2ab5733bdd79`. Sections MTCH, ENTR, BLOB (3,233,724 bytes) and DISC; no FILE or FMAP. On the card it goes to `/SAROO/TRANS/T-20115G_V1.001.eng`, the name the firmware builds from the disc header.
- **Build:** `CROSS_COMPILE=... python3 games/black-matrix/translation/build_disc.py --out DIR [--movie-pack <v21 pack>]`. It reads the localized files, `paired-font.c` and `voice-subtitles.c` of `build/black-matrix/sd-full-v17/` (the non-movie base of v21), checks them against that pack's audit, and requires its changed sectors to equal the v17 FMAP sector for sector (2,268 sectors). Host tests: `python3 tests/test_black_matrix_disc.py`.
- **Card:** installed 2026-11-30 as `<SD card>/SAROO/TRANS/T-20115G_V1.001.eng`; `cmp` against the build is identical (same sha256). `tools/trans check` passes against the card's image, `/SAROO/ISO/Test/Black-Matrix (Japan) (Rerelease)/`, and against the local copy in `build/black-matrix/rerelease/`. The v21 SD pack beside that image is unchanged; it has no `DISC`, so the firmware does not pick it for a real disc.

How it works:
- **1ST.BIN** (683 changed bytes, 20 ranges: menu labels, default names, spell strip). `disc_entry.c` writes them into RAM before the game starts, after comparing every range's original bytes.
- **Archives.** Every member of the ten non-PCM `.DAT` archives is read by one polled loader, `0x0603e370` (state word `0x0608ac88`, twelve 16-byte descriptors at `0x0608abc8`: handle, sector offset, sector count, destination). It has one completion branch, at `0x0603e4bc`. `disc_hook.S` is entered from there with the descriptor in r12, and `bm_disc_loaded()` rewrites the changed sectors of that member in the caller's buffer before the loader reports the read as done. PCM1/PCM2 use a second reader (`0x06056820`) and are not touched. The header reader (`0x0603e2b4`) is not hooked; no header sector changes, and the builder fails if one would.
- **Data.** 2,264 changed sectors of 8 archives (SYSTEM 70, SCENARIO 411, PARAMETA 107, MAP 163, GRAPHIC 1,414, CHAR 38, EVENT 56, MINIGAME 5) are stored as byte runs, 1,923,418 bytes, each with a checksum of the original sector. A sector whose buffer doesn't hold the disc's bytes is left alone and counted (`bm_disc_stats`).
- **Fail closed.** Nothing is written unless everything matches V1.001: the loader code around the hook, the renderer literal, the voice hook's words and table slots, and all 20 executable ranges. Otherwise the game runs Japanese and unmodified, and `roo_boot_info.user[2]` holds a `0xbad…` code (`0xd15c08d8` when installed). The paired-tile renderer hook and the voice-only subtitles (33 cues installed, as in v17) are the SD pack's (`sd_voice_entry.c`, now with an overridable entry name; its compiled code is unchanged).

**Movies are not included.** Their English is burned into re-encoded movie sectors (54,424 sectors in v21: CHAP02-10, OPENING, PROLOGUE, EPILOGUE, ENDING_A-F), which can't be served with the real drive. On a real disc the opening credits, the chapter title movies and the epilogue text stay Japanese, and PROLOGUE and the endings have no subtitles.

Emulator evidence, 2026-11-30 (`ssrun --backend stock --cart saroo`, original image, no sector replacement; runs under `build/black-matrix/disc-full-v1/emu/`, driver `run.py`):
- The pack's exact BLOB, with the DISC word set as the MCU leaves it, is loaded to `0x02800000`, and the firmware's 12-byte entry jump to `0x06008400` at 11.0 s. The BIOS has finished reading 1ST.BIN by 10.8 s and the game starts at 11.3 s (`emu/calib`). The firmware itself is not part of this run.
- `town` (1,045 s, presses from the v14 stock script): status DONE, user `1`, `0x21`, `0xd15c08d8`; 96 loads seen, 113 sectors written, 0 rejected. On screen in English: "Is this master OK?" Yes/No, the opening monologue, room dialogue with speaker names, name entry ("Your name? (up to 8)", "Master's name?", "Is this OK?", Hira/Kat./Abc/Del/End), the "Next Day" card (MAP.DAT), the "spring" label and the "Go outside / Stay inside" choice. Contact sheets `emu/sheet-a.png` and `sheet-b.png`. The opening movie credits are Japanese, as expected. The script entered the names as "Abel7777" and "Dominna7": its timing was tuned for another build.
- `resume-a` (80 s from the saved state `town-1045.mcs`): Start opens the town command menu with Equip, Ritual, Shop, Save, Load, Setup, Exit, which are 1ST.BIN labels (`emu/sheet-resume-a.png`).
- RAM dumps (`emu/verify_ram.py`): all 683 changed 1ST.BIN bytes are English in RAM; English PARAMETA, SCENARIO and SYSTEM sectors are found in low work RAM and no changed sector is found there in its Japanese form.
- `failclosed2`: with one wrong byte in the first 1ST.BIN range, user[2] is `0xbad40001`, the hook site, renderer literal, table slots and entry bytes are original, and no load is hooked.

Untested or open:
- **Hardware.** No run on a Saturn. The firmware's real-disc boot (lookup in `/SAROO/TRANS/`, BLOB copy, entry patch after the first read) has run on hardware for other games, not with this pack.
- **Reach.** The emulator run covers the first 1,125 s. GRAPHIC (battle intro cards), CHAR, EVENT, MINIGAME and most MAP sectors were not loaded in it; for them the evidence is the builder's model, which reproduces every member of every archive from the disc bytes, plus the fact that they pass through the same loader. Battles, saves, Continue and reset were not run with this pack.
- **Load time.** Each hooked load reads its changed sectors back for the checksum and copies the runs from cartridge RAM. The cost on hardware isn't measured. The most changed sectors in one member is 30 (GRAPHIC.DAT member 214).
- **Other readers.** The loader is the only reader of these archives found in a search of every reference to the GFS read calls and the descriptor table. That is static analysis of 1ST.BIN, not a trace of a whole playthrough.

## Full-game English pack (first draft)

`translation/build_full.py --out DIR` builds the complete pack in one step, with `CROSS_COMPILE` set to the SH-2 toolchain prefix. Its v10 output is `build/black-matrix/sd-full-v10/Black-Matrix (Japan) (Rerelease).eng` (2,953,728 bytes, sha256 `e35e32989de530fce5afe4639ad6df1865eef11e42e62bcc666d928d9316d6ce`), built with 0 failures. Every row is hash-checked against the matching disc, and the build fails closed.

The current full pack, with movies, is **v21**: `build/black-matrix/sd-full-v21-fmv/Black-Matrix (Japan) (Rerelease).eng` (117,423,104 bytes, sha256 `2cfaf23069600f4a65f115e0036d1831fb12977298366b3196eaf8beff3ec7a6`, 512 FMAP runs of the 512 limit, `tools/trans check` OK on 2026-11-10). v21 is v20 with one PROLOGUE line corrected after faster-whisper **large-v3** ASR (`build/speech-models/`; the venv lacks `av`, so the script stubs it and passes PCM arrays; script `research/prologue_largev3_asr.py`, output `research/prologue-largev3-asr.txt`). That line, 選ばれた強者の子孫, now reads "is the surest proof we descend from the chosen strong." The reading kyōsha is solid, the kanji 強 is inferred from context, and it was seen in the v21 end-to-end emulator run (`fmv-emu/run21-natural/shot_246.0.png`). The city name is confirmed as リニア in both lines and kept as "Linia". v20 (sha256 `2cc56ec7…71ba`) is otherwise identical. The v20 notes follow. It packs all 18 re-encoded clips onto the non-FMV base `build/black-matrix/sd-full-v17/` (sha256 `7b987340…`) with `fmv_tools.py pack --max-runs 512 --names <all 18>`: CHAP02-10, EPILOGUE, and subtitled OPENING, PROLOGUE and ENDING_A-F. **Front-index fix:** these AVIs carry a copy of idx1 as an `iddx` chunk at file offset 4084, inside the header sectors the game reads before streaming. `build_avi_pooled` and `build_avi_resized` used to rewrite idx1 but leave `iddx` stale, so every resized clip in v18 and v19 shipped a wrong front index. The subtitled PROLOGUE crashed on it about 15 s in: a PC trace showed the SH-2 entering the BIOS trap loop at 0x06000956 right after the decode setup at PR 0x0609e940, and interval bisection confirmed it. `write_index()` in `fmv_tools.py` now writes both copies and fails closed if `iddx` doesn't start as an exact copy of idx1. Exactly how the player reads `iddx` wasn't traced. All 18 clips were checked with `iddx == idx1`. **Emulator:** v20 played end to end on the stock backend (`build/black-matrix/fmv-emu/run20-natural/sheet.png`, 300 s). The OPENING credits and subtitles play, then all of PROLOGUE with its subtitles, and the game continues to Choose your master. The bisection runs are `fmv-emu/runbm-*` and the slot run is `run20-PROLOGUE/`. In the OPENING-slot swap test, all six endings now play to the end with subtitles, ENDING_E's last line included, and the game then moves on to PROLOGUE (`fmv-emu/run20L-endings-sheet.png`, runs `run20L-ENDING_*`). Before the fix, they stopped about 20-30 s in, so the earlier "endings stop in the slot" note is most likely the same stale-index fault. The last ENDING_E line now shows early, 98.9-100.27 s, before the white hold; it is spoken 100.9-106.7 s. The rebuilt clip has no dropped subtitle frames. v19 (`sd-full-v19-fmv/`, original PROLOGUE, stale `iddx` in the resized clips) and `sd-full-v19-fmv-bad-prologue/` are superseded. Changes v15-v20, all found in SAROO play by the user:
- **Item and unit messages** (`translation/system/parameter-m5.json` slots 3, 5, 6, 8, 9, 11, 26, 27, 30, 31): use, awaken, obtain (`Obtained {f103}`), drop, sell, BLOOD purify and level-up prompts. Each keeps its `{f103}` item slot (9 cells) and `{f105}`/`{f106}` number on the Japanese line. The ▲ money glyph (00ce) is dropped because rows have no raw glyph syntax.
- **Battle results screen:** CHAR.DAT SCR 54 hides BATTLE / VICTORY / RESULTS / Earned / Bonus / Carried / Turns / Cmd Time in palette groups 160-255 (`translation/graphics/results-screen.json`, `results_screen.py`, `add_results_screen()` in `build_full.py`). The cyan colour for the last group is a guess. The review image is `build/black-matrix/graphics/results-screen/results-screen.png`.
- **Voice-only subtitles:** `translation/sd_voice_entry.c` with `system/voice-subtitles.json` (34 cues) via `--voice-subtitle-rows`. The jail-scene Dominna lines were seen in the stock emulator (`research/sd-full-v16-voice-emulator.json`).
- **Movie subtitles:** described below. v19/v20 fix the PROLOGUE corridor streaks (about 57-73 s) and the OPENING "Flight-Plan" credit streaks. Within each subtitled run, the encoder now drops the fewest evenly spaced frames to zero-size repeats and codes the kept frames losslessly (`plan_redistribute`, `build_avi_resized`), so subtitles play at about 4/5 frame rate. Outside the box, PSNR against the original decode is 62-80 dB. In v20, OPENING and PROLOGUE play fully at their own triggers in the stock emulator, and ENDING_A-F play fully in the slot test. Contact sheets are in `build/black-matrix/fmv-subs/`.

The previous movie pack was **v14**: `build/black-matrix/sd-full-v14-fmv/Black-Matrix (Japan) (Rerelease).eng` (34,661,888 bytes, sha256 `91a991eeeebb004cb44fba04e800fca81037986698160b1eddebe161025e63bd`, 483 FMAP runs of the 512 limit, `tools/trans check` OK). Its non-FMV base is `build/black-matrix/sd-full-v14/` (sha256 `5274b104…6129`, 0 failures). v14 adds two surfaces found by playing into battle 2:
- **Battle intro cards:** GRAPHIC.DAT SCR 175-224, 42 distinct cards (chapter, battle number, title, victory condition), revealed in stages by palette groups 192-255. They are now English in the same colour groups (`translation/graphics/battle-cards.json`, `battle_cards.py`). Card 175 was seen fading in on the stock emulator (`build/black-matrix/sd-full-v14-cards/emu/card175/`); the rest are on the review sheet.
- **Enemy and NPC unit names:** PARAMETA members 8/9 hold 511 EID records, and `names-m8.json` covered only 124. `translation/system/names-m8-units.json` adds 369 records (30 distinct names) via `--unit-name-rows`, and the build now fails if any EID name keeps a Japanese glyph. The 9 records already in Latin are kept, including the original's German sin names (Zorn, Begierde, Unfeusch, Fressere, Tragheir, Neid, Hochfart; three look misspelled in the source). "Guard" was seen in the battle 2 Stats header (unit table written from the v14 disc bytes; `research/sd-full-v12-battle-items.json`).

**Movie subtitles (packed in v19):** `translation/fmv/subtitles.json` holds 104 timed English subtitles with the corrected Japanese for the 8 clips with speech: OPENING 10, PROLOGUE 28, ENDING_A-F 9/11/10/12/13/11. The Japanese comes from ASR (faster-whisper medium, two passes plus re-runs on short windows), corrected against the scenario text. Nobody has listened to check it, and the `confidence` and `note` fields mark the uncertain words. OPDEMO, STAFF and CHAP02-10 have only music or sound effects (Silero VAD and the ASR hallucinations), and EPILOGUE has no audio. `fmv_tools.py build` burns the subtitles in: Tahoma Bold 10 px, white with a 1 px dark outline, bottom-centred, laid out at 288 px display width and box-filtered to the 192 px video frames. Some cues move to the top to avoid the OPENING credit cards. The encoder gives the subtitle box 12x distortion weight (`WMAP`/`WMK`). Black, white and still frames are often coded at the minimum TrueMotion stream size, so in-place text is impossible there. For runs of near-identical or hopeless frames, the encoder pools the next chunks' bytes into the first frame and turns the rest into zero-size repeat chunks, which the ENDING clips already use (`plan_pools`, `build_avi_pooled`). Audio chunk offsets stay unchanged and idx1 is rewritten. A frame that still can't hold the text drops the subtitle for that frame only (`sub_dropped_frames` in `graphics/fmv/en/summary.json`). The last ENDING_E line falls on a white minimum-size hold and can't be shown. `fmv_tools.py subsheets` writes contact sheets to `build/black-matrix/fmv-subs/`. Merging needs `pack --max-runs 512`: the subtitled FMV alone has 656 runs, which coalesce to 228 and about 111 MB of FMV sectors. The pooled zero-size chunks in the 192-wide OPENING/PROLOGUE clips still need a test in the game's decoder.

v13 (`sd-full-v13-fmv/`, superseded) fixed the movies:
- **CHAP02-10:** the Japanese chapter title showed on the fade-in frames (about 5.2-5.5 s). Both cards now cover their full fade-in and fade-out.
- **EPILOGUE:** the vertical streaks under the text are gone (encoder vertical-persistence weight PW=16, PK=170 for fade clips).
- **OPENING, EPILOGUE, ENDING_A-F:** a background-estimating fade engine fits over pictures and white fades. Flat cards use the frame median, so no dark silhouettes. The removal footprint covers the antialiased fringes of the Japanese column, so no specks.

All 17 clips keep their original byte size, audio chunks and unchanged frames, with no frame over its byte cap.

v12 (base `build/black-matrix/sd-full-v12/`, sha256 `bd7cc200…3ae0`) changed from v11:
- **Name-entry buttons:** the five stacked 2-cell mode buttons (かな/カナ/英数/削除/終了, PARAMETA member 5 offset 0x1800) get one label each, Hira / Kat. / Abc / Del / End, via `english_columns` with `item_cells: 2`. v11 sliced one strip across them (`research/sd-full-v11-emulator.json`). The v12 stock replay shows all five labels (`build/black-matrix/sd-full-v12/emu/stock-name/zoom410.png`); the period of "Kat." is cut at the button edge.
- **Master names:** the default names follow the game's own Latin name plates (SYSTEM.DAT SCL4 34): Abel, Dominna, Pulicca, Courrege, Michette, Plagh, Zero. The plate reads "Courreges", but the name record holds 8 letters.
- **Wording:** the last 28 UNCERTAIN dialogue notes are resolved. Chapter 6 is "Beyond the Hills of Narcissus Tazetta..." (ナルシス・テーゼッタ is the flower; the narration calls it 水仙) and chapter 7 is "Cities of Two Equalities". SYSTEM 8 reads "NO ONE WILL CLAIM YOUR BONES".
- **Punctuation:** the builder tries tile-only rewrapping, then tighter spacing, before falling back to the native column-17 glyph. That fallback went from 60 records to 1: member 334 offset 0xb56 has 17+17+16 tokens in a 3x16 window. Counts are in `build-summary.json` (`native_punctuation_rows`, `tight_spacing_rows`).
- **Name brackets:** 【 (0x08) and 】 (0x1e) came only from retained scenario speaker lines (`0x08 F1xx 0x1e`). `--unbracket-names`, on in `build_full.py`, replaces them in all 202 lines.

v11 (`build/black-matrix/sd-full-v11/`) was v10 plus FMV, merged with:

```
python3 games/black-matrix/research/fmv_tools.py build        # AVIs -> build/black-matrix/graphics/fmv/en/ from translation/fmv/*.json
python3 games/black-matrix/research/fmv_tools.py pack --cue "build/black-matrix/rerelease/Black-Matrix (Japan) (Rerelease).cue" \
  --source-pack build/black-matrix/sd-full-v14/"Black-Matrix (Japan) (Rerelease).eng" --out-pack build/black-matrix/sd-full-v14-fmv/"Black-Matrix (Japan) (Rerelease).eng"
```

The 17 FMV clips are CHAP02-10, OPENING (four credit cards), EPILOGUE and ENDING_A-F. OPDEMO and STAFF are already English and PROLOGUE has no text. Each re-encoded TrueMotion 1 clip keeps its original byte size, audio chunks and unchanged frames. `tools/saturn_disc.py` reads multi-track CUEs and `tools/eng_fmap.py` writes Track 2 (Form 1) FMAP sectors. `fmv_tools.py build` needs the original AVIs extracted under `build/black-matrix/graphics/fmv/` (`fmv_tools.py extract`). See `research/fmv-findings.json`.

What the text build contains (v10 onward):
- All 5,989 scenario message operands from the static VM walker (4,526 unique records). The 30 batches in `translation/full/` were reviewed after drafting, and names follow `translation/glossary.json`.
- System text: 1ST.BIN labels, PARAMETA member 5/6 messages, 986 item names and descriptions, 124 + 369 EID names, CHAR.DAT battle strings, 63 save-screen strings, the 7 default names and the spell strip.
- Graphics (`translation/graphics/`): 97 sprite part groups in CHAR, SYSTEM, EVENT and MINIGAME.DAT; SYSTEM.DAT warning screens 0-2 and "Choose your master"; 19 MAP.DAT cards; 42 GRAPHIC.DAT battle intro cards. The review sheet is `graphics-review.png` in each build directory. TTF text uses the host's `/System/Library/Fonts` fonts.

Emulator evidence (stock emulator unless noted; no physical Saturn test):
- **Record harness:** end cursors matched for 56/56 traced and 12/12 random records (`research/sd-full-v10-harness.json`), plus the v12 punctuation records.
- **SAROO backend (v11, `research/sd-full-v11-emulator.json`):** the pack boots, the OPENING credits play from Track 2 FMAP sectors, and the first English dialogue shows. The screen goes black after about 395 s; the untouched Japanese disc does the same at the same moment, so this is a SAROO-emulator limitation.
- **Movies (`research/sd-full-v12-fmv-emulator.json`):** OPENING plays at its trigger and CHAP02 at its story trigger. The other 16 clips played in the game's decoder by pointing OPENING.AVI's directory entry at each clip in a scratch copy (`build/black-matrix/fmv-emu/`). In that slot the endings stop after about 20 s, as the Japanese originals do.
- **Screens seen:** town menu, Leave town? Yes/No, name entry (typing a custom name works), Choose your master, Placement Mode, end-placement confirm, the Chapter 1 end card, save screen, the deployment flow ("Deploy now?", "Choose units to deploy", "Distribute BLOOD."), battle menus, ENEMY TURN / PLAYER TURN banners, damage popups, the THINKING sprite and battle dialogue (`research/sd-full-v12-battle-items.json`).

The pipeline:
1. `research/scenario_vm.py` derives the V1.001 opcode table from 1ST.BIN and walks all 400 SCENARIO members. Its `walk` command writes `build/black-matrix/scenario-vm/walk.json`. `research/test_scenario_vm.py` checks the walk against all 761 traced calls and every reviewed row. V1.001 addresses: dispatcher `0x06062e5e`, VM cursor `0x0607e270`, table `0x0607b18c`. The V1.000 values in the table below don't apply to the rerelease.
2. `research/build_font_map.py` maps every font glyph to a character. It writes `translation/japanese-font-map.json`. `research/transcribe_scenario.py` transcribes every walker record into `build/black-matrix/script-ja/`. 3,443 of the 4,526 records are entirely high-confidence glyphs.
3. `research/full_batches.py prep | check | assemble` creates the batch inputs, fit-checks translator output, and expands each record to every walker location. It also copies reviewed rows to every location of their record. Authoring rules are in `translation/full/README.md`. Names and terms are in `translation/glossary.json`.
4. `research/record_harness.py` runs the game's own message initializer on any record from a saved state. It checks the end cursor against the Japanese and takes a screenshot. `--font-probe` loads a pack's tile table.

Renderer facts behind the layout. Each was measured in the harness and is recorded in `research/tile-renderer-findings.json`:
- **Glyph stride.** Dialogue glyphs are 16×12 sprites placed every 13 px (`0x0604ef8a`). Proportional text is sliced every 13 px, which gives 208 px per 16-column line. The older paired layout overlaps at that stride; that was the cause of the "Little e d d you" garble. Don't use it for new rows.
- **Window width.** The window has 17 columns (`0x0604d034`). A token in column 17 wraps unless it is native punctuation from 0x10 to 0x1f. The builder caps lines at 16 cells, moves padding to lines with room, and can put a final `.` `?` `!` in column 17.
- **Record length.** Records can be up to 128 tokens; 200 were tested. Only the total token count matters to the VM. Wrapped text uses up to 16 columns per line within that budget.
- **Name references.** An F1xx token expands to its string's length, at most 9 columns, and the builder reserves 8. F2xx takes no column. Lines can use `{f100}`/`{name}` placeholders.
- **Opcode 32 menus.** Menus are P items of 10 cells each, written with `english_columns`.

- **Exec labels.** 1ST.BIN labels (town/battle menu, unit menus, status messages, map Save/Load) are drawn at the same 13 px stride (measured in `vdp1-1046.bin`: X = 27, 40, 53), so under `--layout proportional` they are 13 px slices too, and a 3-cell label holds 39 px. Capitals are about 10 px wide, so these labels are Title case, shortened where needed ("FIT:" in the row notes). The town-exit Yes/No box is the 6-cell record at 1ST.BIN 0x70e3c, in `translation/system/exec-labels.json`.

Open work:
- **SAROO hardware:** the user plays v14-v18 on SAROO and reports untranslated screens with photos; each report so far is fixed in v21. v21 itself has not been run on hardware, and nobody has watched PROLOGUE or the endings with subtitles on hardware.
- **In-game reach:** the 41 battle cards after battle 2, Standby Mode, MISS/status popups and spell descriptions were checked through the swap harness, not at their own story points. Movies other than OPENING and CHAP02 weren't played at their own triggers.
- **FMAP budget:** v19 uses all 512 runs; adding more replaced sectors needs run coalescing or fewer movie edits.
- **Renderer limit:** one record (334:0xb56) still needs the native column-17 `!`, which leaves a small gap.
- **Wording:** no UNCERTAIN notes remain. Movie and battle-card wording hasn't had a second review. Courrege is the official Courreges cut to the 8-letter name field; the battle popup STONE is abbreviated "STON" (4-char box). Three of the original's German sin names look misspelled in the source data and are left as written.
- **Audio:** most dialogue is text-only, but some scenes have voice-only lines (34 subtitled via the voice hook) and 8 movies have speech. All Japanese for these comes from ASR plus scenario text, with no human listening pass. The PROLOGUE's two uncertain spots were rechecked with large-v3: リニア is confirmed ("Linia" is a chosen romanization) and kyōsha is read as 強者 from context. The last ENDING_E line shows early, before it is spoken, because the clip ends on a white minimum-size hold. 

## T-20115G SD translation checkpoint

The sixteenth SD pack carries the translation through the rest of the interrogation, the member 108 save prompt, the member 113 chapter narration and the member 114 cell scene. It adds `member10-interrogation-paired.json`, `member10-interrogation-later-paired.json`, `member10-interrogation-close-paired.json`, `chapter-first-paired.json`, `chapter-second-paired.json` and `chapter-member114-paired.json` to the v14 rows, plus `--parameter-rows games/black-matrix/translation/parameter-save-confirm.json`. The driver is `build/black-matrix/checkpoint-runner/v16-driver.py`. It makes a cold stock run to 1575 seconds: the v14 inputs, then the presses from `story-after-town`, `story-after-arrest` and `chapter-advance`. All 56 traced calls from the town trace load at 1041 seconds through member 114 offset 1178 matched the Japanese `chapter-advance` run in order, offset, style, token count and member. Fifty-three carried English payloads. The three unchanged calls are dynamic-name records. The VM and text cursors matched (`0x20204082`, `0x202fb0a4`). Both runs report member 115 as the active loaded member after the last member 114 call. This is probably the battle map, but that is unconfirmed. See `research/sd-opening-v16-verification.json`. The output is `build/black-matrix/sd-opening-v16/Black-Matrix (Japan) (Rerelease).eng` (SHA-256 `6c622ef7…b57d`). The save-confirm glyph bytes, SAROO boot and physical Saturn playback were not checked for v16.

The v15 pack was built from the same rows without the member 113 wording fixes. Its replay stopped at the member 108 save prompt at 1380 seconds, so it is superseded. All 37 calls matched up to that point (`research/sd-opening-v15-verification.json`). The v15 driver doubled its output path. The v16 driver uses the full prefix and asserts the result. The runner keeps one checkpoint slot, so a run saves only its last `--checkpoint`.

Member 114 has no dialogue after offset 1178. The Japanese replay continues into a tactical battle: first a placement mode, then **PLAYER TURN** with the command menu. Japanese checkpoint `checkpoint-runner/chapter-advance-5/chapter.mcs` (1765 seconds) is at the first player turn. See `research/member114-later-trace.json`. This battle is the place to check the localized battle menu's **DEPLOY** variant and capture any battle dialogue. The next member change comes after it. The 審問官長 speaker label holds at most 12 characters, so it shares the label "Inquisitor" with 審問官.

The fourteenth SD pack covers 116 English dialogue records and adds **Leave town?** to the translated menus. Add `translation/member10-exit-paired.json` to v13 and pass `--parameter-rows games/black-matrix/translation/parameter-town-exit.json`. The stock exit replay matched 103 original scenario calls, including 94 English payloads, and entered member 10 with the original cursors. The English prompt matched all 672 glyph bytes in both staging and VDP1 RAM. The exact SD pack loaded the full 12,288-byte localized parameter bank in the SAROO emulator. See `research/sd-opening-v14-verification.json`. The output is `build/black-matrix/sd-opening-v14/Black-Matrix (Japan) (Rerelease).eng`. The remainder of the game and physical Saturn playback are still open.

The thirteenth SD pack adds two seven-label executable menus to the 111 English dialogue records in v12. Use `--exec-rows games/black-matrix/translation/town-battle-menu.json` in addition to the map Save and Load record. A stock replay of the town menu matched all 2,016 English texture bytes and the original menu state. The exact SD pack loaded both replacement records in the SAROO emulator. The battle menu's **DEPLOY** variant still needs a live battle replay. See `research/sd-opening-v13-verification.json`.

The twelfth SD pack covers the remaining four town events. Add `translation/member9-town-paired.json` to v11. The Japanese and localized runs reached the same final cursors and matched all calls in each event, including pauses and repeats. The trace recovered a four-token pause at `0x6f2` that was absent from the static index. See `research/member9-town-trace.json` and `research/sd-opening-v12-verification.json`.

From the guard map entrance, Start opens the seven-label town command menu. Six Down presses reach **EXIT**. Confirm, then press Up to select Yes and confirm again. The original replay loads member 10 and reaches 28 dialogue calls by 1220 seconds. The exact input timings and source hashes are in `research/member10-town-exit-trace.json`.

The next Japanese replay reached the end of member 10, then member 108 and a save prompt. Pressing B advanced into member 113 and reached its first 12 calls. The timing, slot 41 save confirmation, and exact source hashes are in `research/member10-to-chapter-trace.json`. The later interrogation rows and save messages are translation drafts for the next localized replay.

The exit prompt is slot 64 in the 96-slot text bank in `PARAMETA.DAT` member 5. Each slot is 128 bytes. At runtime the original member matches RAM at `0x2020c000`, and the initializer receives the prompt at `0x2020e000`. `research/index_parameter_messages.py` exports a local review index with counts, hashes and optional kanji hints. `build_sd.py --parameter-rows` applies the same checked text encoder within each fixed slot. The save and battle drafts in `translation/parameter-*-draft.json` have host fit checks and still need their respective live UI paths.

The local stock runner under `build/black-matrix/checkpoint-runner/` supports `--checkpoint PATH` at the end of a run and `--restore PATH` for a branch. Keep the generated `.clock` alongside its state file. Press times and `--seconds` remain absolute. Restore with the same CUE, backend, cartridge and emulator build, and omit earlier RAM loads and inputs. Build a separate checkpoint for each localized image. The source change is `research/ssrun-stock-checkpoint.patch`. Apply it to a local copy of the companion `driver/ssrun.cpp` and link it with the same objects and flags as the companion `build.sh`. Japanese and v11 resumes matched the cold replays' four RAM dumps and all 82 sampled frame hashes. See `research/stock-checkpoint-verification.json`. These checkpoints use the stock backend and do not capture screenshots.

The eleventh SD pack covers 103 English dialogue records across the opening routes and includes **SAVE** and **LOAD**. Add `translation/member9-west-paired.json` to the v10 inputs. The stock replay matched all 116 original calls, including 107 English payloads because the west exchange repeated six times. The translated and Japanese runs ended in member 9 with identical VM and text cursors. The exact SD pack also booted in the SAROO emulator and loaded the same English menu record as v10. See `research/sd-opening-v11-verification.json`. The output is `build/black-matrix/sd-opening-v11/Black-Matrix (Japan) (Rerelease).eng`.

The tenth SD pack adds the map menu's **SAVE** and **LOAD** labels. Build it with the v9 rows and `--exec-rows games/black-matrix/translation/map-save-load.json`. The pack adds FAD 402 from `1ST.BIN` and keeps the v9 runtime and scenario sectors byte for byte. The SAROO emulator loaded the exact English record from the SD pack. A separate stock menu replay matched all 768 English glyph bytes in VDP1 RAM and the original menu state and cursors. See `research/map-menu-trace.json` and `research/sd-opening-v10-menu-verification.json`. The output is `build/black-matrix/sd-opening-v10/Black-Matrix (Japan) (Rerelease).eng`.

The ninth SD pack covers 100 English messages through the first guard conversation. Add `translation/member9-guard-paired.json` to the v8 inputs. Seventeen FMAP sectors passed the matching-disc check. At 1100 seconds, the Japanese and localized stock replays matched all 111 initializer calls in order, style and token count. Both retained member 9 and the same final VM and text cursors. See `research/sd-opening-v9-verification.json`. The local output is `build/black-matrix/sd-opening-v9/Black-Matrix (Japan) (Rerelease).eng`. Physical Saturn testing and the rest of the game are still open.

The eighth SD pack covers 89 English messages, including 11 in the scene reached by the north exit. Add `translation/member13-north-paired.json` to the v7 inputs to build it. The original and localized stock traces matched all 98 initializer calls, loaded member 9, and ended at the same script and text cursors. See `research/sd-opening-v8-verification.json`. The local output is `build/black-matrix/sd-opening-v8/Black-Matrix (Japan) (Rerelease).eng`.

Three Up presses at 940, 942 and 944 seconds reached event 3 at (8, 0). The replay then displayed 13 member 13 records and reached the guard map at (10, 10). From there one Right and seven Up presses reached event 1 at (11, 3). A activated the first guard conversation. The trace matched 13 exact records in the initial exchange, including a five-token interjection absent from the static index. It repeated the exchange on subsequent presses. See `research/member13-north-trace.json` and `research/member9-guard-trace.json`. `research/replay_opening.py` accepts `--north-route` and `--guard-route` with a stock trace probe.

From the guard map's entrance, two Left presses and one Up reach event 2 at (8, 9). A opened the west NPC's three-line exchange. Six repeats matched the same three records, and the first sequence is in `research/member9-west-trace.json`. `translation/member9-west-paired.json` adds the exact record copies across five route members. The next Japanese replay heads to event 3 at (7, 18). Its local command and output are under `build/black-matrix/trace-rerelease/stock-ram-trace/` as `command-run-guard-south-npc.json` and `run-guard-south-npc/`.

Rows with `pair_glyphs: true` put two printable ASCII characters into each native tile. The builder retains the original line breaks, token counts, and any null lines byte for byte. It generates `paired-font.c` in the build directory and compiles the checked renderer hook into the SD pack. The standalone paired trial rendered “My whole body hurts.” in the SAROO emulator from the original image and SD pack. The matching member and 960 tile bytes in staging and VDP1 RAM were exact. The VM and text cursors matched the unpatched replay. See `research/paired-sd-verification.json`. For stock validation of a paired pack, use the generated font with `prepare_stock_trace.py --paired-font`. This loads the same renderer source at a separate diagnostic RAM address and uses a cooked local image from the FMAP sectors.

Six stat increase records live in the rerelease executable at `0x0607abb6 + 32*index`. The status handler selects one at `0x0604680c` and calls the native message initializer with style 0. The source records and hashes are in `research/status-message-table.json`. These are static findings and the records are outside the scenario pack.

The seventh SD pack covers 78 opening messages for the rerelease. The local output is `build/black-matrix/sd-opening-v7/Black-Matrix (Japan) (Rerelease).eng`. Rebuild with the previous row files plus `translation/member7-after-meal.json` and `translation/member7-close.json`. The ten FMAP sectors pass the matching-disc check.

At 930.01 seconds the stock emulator trace matched 85 initializer calls to the rebuilt archive. Seventy-eight carried English payloads. The Japanese and translated calls retained the same order, styles and token counts. Both replays loaded member 8 and ended with identical VM and text cursors. `research/verify_stock_pack.py` reproduced these checks in `research/sd-opening-v7-verification.json`. The 71-message v6 checkpoint has separate evidence in `research/sd-opening-v6-verification.json`.

`research/suggest_ordered_kanji.py` uses native JIS order and local font shape comparison to suggest Japanese readings. It recovered 77 of 80 held-out visual anchors and produced 1,182 kanji review hints. The local index `build/black-matrix/scenario-kanji-hints.json` includes explicit hint markers for unreviewed glyphs. Review those against native bitmaps before translating them.

The first guard drafts are `translation/member9-first-draft.json` and `translation/member9-second-draft.json`. The replayable guard rows are in `translation/member9-guard-paired.json`. The opcode 0x24 handler reads player coordinates and a 16-bit field at `map + 10 + 6*(x + 30*y)`. If bit `0x400` is clear, bits 2–6 hold the event ID. The script dispatches the tile event on A. This explains why repeated A at the opening position (8, 3) stayed in member 8.

A separate stock-emulator font probe fit “My whole body hurts.” in ten paired tiles within its original 15-cell record. The renderer made exactly ten custom calls, and all 960 expected tile bytes matched both staging RAM and VDP1 RAM. This used a temporary RAM hook; the v7 pack does not install it. See `research/paired-glyph-probe-verification.json`, `research/paired_glyph_probe.c`, and `research/paired_tiles.py`.

The fifth SD pack covers 54 messages through the first meal exchange. Add `translation/member7-second.json` after the previous batches. The local output is `build/black-matrix/sd-opening-v5/Black-Matrix (Japan) (Rerelease).eng`. Its nine FMAP sectors pass the matching-disc check.

The stock replay of those exact sectors captured 59 calls at the native initializer. Fifty-four had English payloads, and all preserved the Japanese replay's call order, styles and token counts. Member 7 in RAM matched the rebuilt archive exactly. The translated and Japanese runs had the same VM and text cursors at 635.01 seconds (`0x2020492c` and `0x20204938`). See `research/sd-opening-v5-verification.json`. Visual layout and Saturn hardware remain to be checked.

`research/replay_opening.py --stock-trace` accepts the local probe directory from `prepare_stock_trace.py`. Use the original CUE for the Japanese replay and the cooked test CUE from `materialize_stock_test.py` for the translation replay. `collect_trace.py --reference` checks the two call sequences. `render_review_sheet.py` renders source glyphs from either the candidate index or exact trace metadata and recalculates native widths from the disc bytes.

The Japanese replay through 780.01 seconds captured 19 additional member 7 records and matched them all to the disc. Their metadata is in `research/member7-later-trace.json`. `translation/member7-after-meal.json` has 17 fitted English records for the next build and preserves the two original pause calls by leaving their records untouched. The file passed host fit checks and awaits pack replay.

The fourth SD pack covers 37 opening messages across scene members 6 and 7. Its output is `build/black-matrix/sd-opening-v4/Black-Matrix (Japan) (Rerelease).eng`. Add `translation/opening-fourth.json` and `translation/member7-first.json` as the fourth and fifth `--rows` arguments after the previous batches. The build uses eight FMAP sectors and preserves native dynamic names, line breaks and token counts.

The matching-disc check passed. A stock emulator trace using a local cooked test image built from the exact FMAP sectors captured 42 calls at the native message initializer. All matched the rebuilt archive. Thirty-seven carried translated text and five retained the original records. The calls matched the Japanese run in order, count and style, and both runs reached the same VM and text cursors at 535 seconds. The stock trace uses an emulator expansion RAM cartridge for diagnostics. The SD pack itself does not require that probe. See `research/sd-opening-v4-verification.json`.

`research/prepare_stock_trace.py` builds the revision-checked RAM probe used for that replay. Run the stock backend with its printed `extram4`, `--load` and `--dump` options. `research/materialize_stock_test.py` creates the local cooked test image from the exact checked FMAP sectors. The optional `--scenario` in `collect_trace.py` validates translated call bytes against the rebuilt archive and its audit hashes. The unpatched stock probe and the uninstrumented stock run produced the same 536 sampled frame hashes and the same final cursors.

The third SD pack covers 23 opening messages. It adds the conversation up to the first dynamic-name response in member 6. The F101 line stays byte for byte. `translation/opening-third.json` contains the seven new rows. Add it as a third `--rows` argument to the build command. The local pack is `build/black-matrix/sd-opening-v3/Black-Matrix (Japan) (Rerelease).eng`.

The disc check passed. The third build changes 199 byte values relative to v2, all inside the seven new records. Counts, line breaks and control tokens are preserved. A stock emulator test used a local cooked image assembled from the pack's six FMAP sectors. Its active member 6 matched the translated archive exactly, and its message and VM cursors matched the original stock run at 445.01 seconds (`0x202047fe` and `0x202047ff`). The stock test verified the sector payload in game memory. SD boot through that point remains to be checked on hardware. See `research/sd-opening-v3-verification.json`.

The SAROO backend returned to BIOS at the 392.805 second PC sample in both the unpatched run and the alternate seek timing run with a trace pack. The stock replay with inputs shifted 4.3 seconds earlier remained in game code and reached the dynamic-name response. This narrows the replay problem to behavior that differs between those tested configurations. The cause is still open.

The second SD pack covers 16 opening messages. The seven additions are in `translation/opening-second.json`, with route copies selected by exact native record matches. The local output is `build/black-matrix/sd-opening-v2/Black-Matrix (Japan) (Rerelease).eng`. Build it with the command below, adding `--rows games/black-matrix/translation/first-message.json --rows games/black-matrix/translation/opening-second.json` and selecting a fresh output directory. `research/replay_opening.py` replays the same inputs and collects RAM dumps and frame hashes.

The second pack matched the rebuilt member 6 in emulator RAM. At 379.27 seconds, its VM cursor (`0x202044f2`) and text cursor (`0x202044fe`) matched the Japanese trace replay. A separate diagnostic pack with the same FMAP captured all 16 translated records at the native initializer. Their order, styles and token counts matched the Japanese trace, and their bytes matched the rebuilt archive. The Japanese trace, translated trace and unpatched run settle on the same frame from 396 to 445 seconds. Work beyond that transition still needs runtime evidence. See `research/sd-opening-v2-verification.json`.

The builder now accepts `english_lines` with `null` for a source line that must stay byte for byte, including dynamic name tokens. It rejects English substitution over a line containing those tokens. The next control-bearing drafts are in `translation/opening-controls-draft.json` pending reachability and language review. `research/index_scenario.py` inventories bounded record candidates across all 400 members. The scan found 5,901 candidates and 4,515 unique record hashes. These are review leads from byte patterns, with possible false positives and omissions.

`research/read_scenario_glyphs.py` uses local Tesseract to vote on Japanese glyphs from those candidates. The first pass aligned 1,439 of 3,479 samples and 257 glyphs met the vote threshold. Only seven distinct candidates had every glyph cell resolved in that pass, so use the output as an aid alongside the original glyphs. The cache uses Japanese language data from [Tesseract tessdata_fast 4.1.0](https://github.com/tesseract-ocr/tessdata_fast/blob/4.1.0/jpn.traineddata), SHA-256 `1f5de9236d2e85f5fdf4b3c500f2d4926f8d9449f28f5394472d9e8d83b91b4d`.

`translation/japanese-kana.json` adds 163 kana checked against labeled glyph bitmaps. The review corrected the initial draft's assumption that kana occupied consecutive slots. The reader applies this map before OCR guesses. Combining it with the first OCR pass yields 271 distinct candidates with no unresolved glyph cells and 2,557 with at most three. The combined local review data is `build/black-matrix/scenario-tesseract-with-kana.json`. These counts describe coverage, and each candidate still needs record and wording review.

`translation/japanese-extra-glyphs.json` contains 72 manually reviewed kanji and punctuation glyphs. The latest review corrected several draft mappings against the labeled bitmaps. The updated local data is `build/black-matrix/scenario-review-v5.json`. It has 608 distinct candidates with every glyph cell assigned and 3,650 with at most three unresolved cells. OCR-assigned kanji still need source review.

```sh
python3 games/black-matrix/research/read_scenario_glyphs.py \
  --image 'build/black-matrix/rerelease/Black-Matrix (Japan) (Rerelease).cue' \
  --index build/black-matrix/scenario-candidate-index.json \
  --tessdata build/black-matrix/tessdata \
  --out build/black-matrix/scenario-tesseract-recheck.json
```

The first SD-image pack covers nine lines of the opening monologue. Six scenario members contain identical copies of those records. The build checks each original record hash and translates all six copies. The source rows record Japanese read from native glyphs, compact English, and the offsets confirmed by a trace of the game's message initializer. Two GPT-6 Luna workers prepared the opening draft and verified the Latin glyph map.

The build keeps each record's token count and line breaks so the game resumes at its original script offset. It pads shorter English lines with the native blank glyph. The SDK packs changed sectors as FMAP for SD-image boot. Control tokens within translated dialogue still need separate handling.

```sh
CROSS_COMPILE=/path/to/saroo-macos/toolchain/sh-elf/bin/sh-elf- \
  python3 games/black-matrix/translation/build_sd.py \
  --image 'build/black-matrix/rerelease/Black-Matrix (Japan) (Rerelease).cue' \
  --out build/black-matrix/sd-opening-v1-rebuild
python3 tools/trans check \
  'build/black-matrix/sd-opening-v1-rebuild/Black-Matrix (Japan) (Rerelease).eng' \
  'build/black-matrix/rerelease/Black-Matrix (Japan) (Rerelease).cue'
```

The local checkpoint is `build/black-matrix/sd-opening-v1/Black-Matrix (Japan) (Rerelease).eng`. To try it on SD, place it beside the matching rerelease CUE with the same base name. The game image and generated replacement archive stay local. Rebuild from the source rows in `translation/`.

On 2026-11-07 the SAROO emulator loaded this exact pack with six FMAP runs and six replacement sectors. At 355.01 emulated seconds, the active scenario member in low RAM matched the rebuilt member 6 byte for byte. The VM cursor (`0x20204237`) and consumed text cursor (`0x20204236`) matched the Japanese trace run at the same point. The text cursor was at the end of the ninth record. These checks used RAM dumps and frame hashes. Visual layout and physical Saturn operation remain to be checked.

The user supplied the MIT-licensed [Black/Matrix 00 project](https://github.com/minhnhattonthat/black-matrix-00-en), a patch for the 2004 PlayStation prequel (SLPS-03573/03574). Its [glossary](https://github.com/minhnhattonthat/black-matrix-00-en/blob/main/glossary.md) is useful for candidate spellings where the Saturn scene identifies the same name. The Saturn candidate index has カイン in members 57 (`0xc56`) and 58 (`0x1bcc`), and ヨハネ as a self-introduction and speaker label in member 121 (`0x282`, `0x3e6`). The PlayStation spellings are **Cain** and **Johannes**; review the Saturn context before adopting either. In the guard draft, the glossary's “Master” for ご主人様 agrees with the Saturn wording in member 9 at `0x4d6`. It does not supply the Saturn guard or slave identification terminology. The Saturn opening comes from its own native records; no PlayStation story text, assets, or patch code were imported.

The next implementation step is to extend extraction through the following scene messages, retain the route identities, and plan wider English layout around the native cell and control rules. Battle, menus, picture text and movies need their own paths.

## Earlier physical-disc research

Research checkpoint: 2026-11-05. **Engineering assessment: high confidence that the Saturn game is technically translatable with roo.lang while retaining its original physical disc.** The native archive, message and glyph paths provide a concrete implementation route. No fundamental format, encryption or memory-capacity blocker was found in the inspected paths. This is a feasibility assessment, not a finished translation or a claim that a Black/Matrix pack has run on a Saturn.

**Purchase/implementation target update:** the user is buying **T-20115G V1.001**. Target that release when implementing. A follow-up executable comparison found unique exact 24-byte prefix matches for all six sampled loader/message/font routines in the rerelease, at shifted addresses. SYSTEM and SCENARIO retain the same archive sizes, member counts and bounded sector-directory structure. This supports carrying the same implementation approach across; it is not a full function-body or control-flow equivalence proof. See `research/rerelease-comparison.json`. The deeper addresses below remain labeled original-release evidence until individually ported and checked.

The user wants to buy a Japanese disc and resume full implementation later. This session therefore ends with revision-bound structural probes and implementation notes. No further emulator screenshot work is needed to resume. The next implementation milestone is one native English message, not a complete pack or more title-screen screenshots.

## Target and local sources

| Release | Product/version | IP date | Executable |
| --- | --- | --- | --- |
| Original, investigated | **T-20113G V1.000** | 19980629 | `1ST.BIN`, 637,960 bytes |
| Rerelease, identity comparison only | **T-20115G V1.001** | 19981006 | `1ST.BIN`, 638,352 bytes |

Original executable SHA-256: `038136d962e55b85751e64e8e61e348eaafc0b0443a15d6a6f29e74e877f1c37`. FAD 174, load address `0x06008400`, IP CRC32 `9f1e292d`, executable CRC32 `f0328cf8`. Startup jumps to `0x0600842c`. All game addresses below refer to this exact executable.

Rerelease executable SHA-256: `fb9f8484510437d89623a96fc4d0678cd525dd52f95934729cd2b74b6e44daa3`; IP CRC32 `267eaeb1`. **Do not apply the original release's addresses to it.** Port the identified interfaces and revision guards to the user's T-20115G release. Packaging alone does not establish executable identity.

Local source archives remain unchanged at:

```text
/path/to/redump/Black-Matrix (Japan).zip
/path/to/redump/Black-Matrix (Japan) (Rerelease).zip
```

Original media was extracted to ignored `build/black-matrix/media/Black-Matrix (Japan).cue` and its three BIN tracks. Original Track 1 SHA-256 is `24c6c8a2fb0f9177eed36b549d0c5fc130cc418118dc267483333a2093ac4109`; rerelease Track 1 is `2e94c13f6066271bd13406ed3932fd70cb1ee85cc628cbfae4ac03d9719143e6`. The CUE has MODE1 data, MODE2 video and audio tracks. The generic `tools/saturn_disc.py` reader addresses only the first track: ISO-listed AVI extents outside that track are recorded but deliberately not hashed by the revision probe. Do not interpret that reader limitation as missing video data.

## Why this is a credible implementation project

Sega Rally already supplies the relevant physical-disc architecture: a revision-checked entry transfers control to a resident cartridge BLOB, and a game-specific patch redirects native source pointers to English assets. Its `tools/build_disc.py` and `disc_entry.S` operate without FILE/FMAP sector replacement. Black/Matrix can use the same platform mechanism with its own message interfaces. Sega Rally's addresses, compressed-block format and pointer-rebase delta do not transfer to this game.

MKR supplies a second useful precedent: a pack can integrate with a game's own lifecycle and renderer rather than substitute the disc. Its movie runtime uses game open/start/status/destroy hooks and a game clock, with documented Saturn success. Black/Matrix has a different renderer, but we have now located its native message initializer, token consumer and glyph builder. We do not need to invent a general overlay renderer to display the first English message.

Keep the precedent claims precise. Sega Rally's handoff records physical-disc pack boot and an emulator-tested English pointer-redirection route; its README does not claim the latest cumulative pack is hardware tested. MKR's opening movie runtime has hardware evidence, while the combined game-text pack has an unresolved user-reported Continue black screen. Those are implementation lessons about state, pointers and lifecycle, not reasons to reject Black/Matrix's feasibility.

The Black/Matrix evidence is more specific than a list of filenames: the archive directory interpretation agrees with executable consumers; the message pointer and control-token branches have been traced; and native font storage has a concrete raster conversion. Independently, two observed emulator RAM banks exactly equal their original disc members. The purchase judgment rests on these interfaces and the existing platform, not on an English patch for another Black/Matrix port.

## Native formats and memory ownership

Ten non-PCM DAT archives have a `CMP ` directory header: BE16 member count at +8; BE16 relative sector offset and sector count at +16+4*i and +18+4*i. All ten directory tables fit their expected header sectors, remain inside their files and contain no overlapping member extents. PCM1/PCM2 have a separate `PCMP` header and selector convention. `CMP ` is not evidence of a compression algorithm.

The inspected loader reads member sectors directly into caller-selected destinations. Raw SYSTEM member 5 and SCENARIO member 5 match sampled RAM byte-for-byte. No decompressor is required for these two banks. Other members, artwork and audio still require their own consumer analysis; do not run a guessed CMP decoder across them.

| Native bank | Members | Sum of member allocations | Largest member allocation |
| --- | ---: | ---: | ---: |
| SCENARIO.DAT | 400 | 1,220,608 bytes | 16,384 bytes |
| SYSTEM.DAT | 37 | 1,042,432 bytes | 88,064 bytes |
| PARAMETA.DAT | 65 | 360,448 bytes | 69,632 bytes |

These are original native sector allocations, not a translated-text budget. SCENARIO contains VM instructions as well as text. Nevertheless, a 1.22 MB original scenario archive and a 49 KB font give no current reason to require expanded cartridge memory. Measure authored English records, code, font, lookup tables and scratch before choosing residency or banking. Do not budget reconstructed files from a ROM hack.

The native scenario destination is `0x20204000`, with execution starting at +16. The font source is `0x20214000`, 49,152 bytes. These are uncached low-work-RAM aliases, not free allocations for pack data. Header buffers begin at `0x20220000`. Preserve these game-owned buffers and their reload lifetimes. Store English records and game-specific code in the BLOB; do not assume unused-looking gaps in game RAM are available.

## Revision-bound interfaces

| Address | Static role | Implementation implication |
| --- | --- | --- |
| `0x0603e1d0` | Twelve DAT descriptors at `0x0608aa40`, stride 16 | Category, handle, member extent and destination ownership |
| `0x0603e75e` | Member selection, r4 category / r5 index | Bounded directory lookup; category 1 is SCENARIO |
| `0x0603e3dc` | Polled load, r4 category / r5 member / r6 destination | Shared state at `0x0608ab00`; not assumed reentrant |
| `0x0603e574` | Blocking wrapper around the polled load | Hooking only this wrapper misses other reads |
| `0x06062cf6` | Scenario VM dispatcher | Cursor at `0x0607e0ec`; table at `0x0607b008` |
| `0x06063380` | Opcode 16: scenario-member load | Repeated loads invalidate one-time startup buffer edits |
| `0x06063424`, `0x0606347a`, `0x060634d0` | Opcodes 20/21/22: message operations | Narrow scene-message call sites |
| `0x0604c9c8` | Message initializer: r4 record, r5 style | Stores message cursor at `0x0608bfa8` |
| `0x0604cf20` | Reads BE16 token count and starts glyph build | Records are counted streams, not NUL-terminated strings |
| `0x0604d098` | Typewriter/control-token consumer | Preserve native timing, window and dynamic-reference semantics |
| `0x0603eaee` | Glyph expansion | Reads native 24-byte glyph and emits 96 bytes of 4bpp pixels |
| `0x0604f2b0` | Bulk message glyph builder | Native staging and VDP1 upload path |

These are instruction-derived candidates, not authorized blind patch offsets. [Executable notes](research/executable.md) include argument construction, header destinations, completion behavior, call-site candidates and function-span hashes. `executable_probe.py` checks the original executable hash and key table/literal relationships before emitting findings.

A message begins with a BE16 count, then that many BE16 tokens. Identified controls include `F000` newline, `F1xx` counted dynamic-string references through `0x0608bec0`, and `F2xx` appearance/state values. This is a partial grammar, not a complete script extractor. Preserve controls and game effects when authoring translations. Menu/system/battle paths must be traced separately before claiming complete coverage.

**The critical continuation rule:** after a scenario message finishes, the handlers copy its consumed text cursor back into the VM cursor. A hook that merely points r4 at English in cartridge RAM would make the VM resume in cartridge text afterward. For variable-length English, retain the original record's native end pointer and restore it at the appropriate message completion boundary. Preserve nested dynamic strings and distinguish scenario calls from other initializer users.

## Font and the first English message

SYSTEM member 5 is at relative sector 92, length 24 sectors: **2,048 glyphs × 24 source bytes**. Each glyph is 16×12 at 1bpp; the renderer expands it to 96 bytes at 4bpp. Source and expanded sizes must not be confused. The original bank SHA-256 is `a45d4e630c36325ebba8aca14686b63c81ffe11136517f2b79a11c87bea294c4`.

An enlarged native-font atlas corrected the initial visual reading. A=`0x003a` through Z=`0x0053`, a=`0x0054` through z=`0x006d`, and digits run from `0x0030` through `0x0039`. The blank glyph is `0x0020`. `translation/latin-glyphs.json` records the checked glyph map and the font hash shared by both releases.

For the first implementation, reuse these existing glyphs and preserve a native record's token count/allocation. That isolates the message hook and continuation behavior before introducing a new font. A production Latin font can later use reserved glyph IDs and a bounded font-source branch, or a verified replacement font load. Keep Japanese fallback available for untranslated messages. Do not replace the global font base indiscriminately.

Native bulk conversion stages batches of 64 glyphs in high work RAM through the `0x260a6800` alias, then uploads VDP1 textures starting at `0x25c0a000` for this message path. The scratch size, total texture capacity, window dimensions, wrapping and sprite lifecycle need explicit bounds before longer English is accepted. The native 16-pixel cell makes compact wording possible for a proof; attractive full English layout will likely need a narrower font and spacing changes.

## Implementation order when resuming

1. Verify the owned disc against `research/target.json`; rebuild metadata if needed. Start a game-specific executable project in this directory using the existing SDK, physical-disc `DISC` marker and current 8 MiB BLOB contract. Do not copy Wachenröder or Sega Rally game addresses.
2. Instrument a **real invocation** of `0x0604c9c8` reached through scenario opcode 20/21/22. Record scenario member, record offset, r4, r5, count, control tokens and native continuation. This can be a bounded cartridge trace ring or debugger observation; screenshots are not required. The sampled startup state had SCENARIO member 5, cursor `0x202040c0` and no active message. It is not a captured dialogue record.
3. Substitute one same-count record using confirmed native Latin glyphs. Preserve controls and allocation. Confirm completion returns to the original next VM opcode and that scene reload does not lose the substitution. This is the smallest meaningful translation milestone.
4. Add resident English records keyed by confirmed member/message identity. Wrap the narrow scenario initializer/completion paths to preserve native continuation while permitting different English length. Preserve ABI, delay slots, registers, cache coherency, and all mutually dependent original-byte checks. Check every target before installing any hook; fail closed as a group.
5. Define font/layout bounds and English bank ownership. Preserve native dynamic values, input waits, sound/timing effects and Japanese fallback. Verify repeated message calls, another window style, scene transitions, battle/menu entry, saves/Continue, reset and replay.
6. Expand the script grammar and cover menu/system/battle text and picture text with their actual consumers. Movie subtitles need separate identity/lifecycle/clock and rendering work. An editor track or visible AVI is not a movie hook.

Keep code and English assets in roo.lang. A resident first message needs no speculative saroo-macos firmware feature. If measured total assets later exceed residency but active banks fit, design a new generic bounded SD asset-read service and retained physical-disc pack session. The existing physical-disc loader closes its pack state; there is no current on-demand asset API. FILE/FMAP and MCU cues cannot intercept original-disc traffic. Expanded SDRAM also needs verified AA24 hardware, page handling, lifecycle and tooling changes; changing PACK_MAX alone is unsafe. See [platform inspection](research/platform.md).

## Reproduce the research

Run from the repository root with the local original-release CUE. Output is metadata, never extracted game payloads:

```sh
python3 games/black-matrix/research/revision_probe.py \
  --cue 'build/black-matrix/media/Black-Matrix (Japan).cue' \
  --out build/black-matrix/revision-recheck.json
python3 games/black-matrix/research/asset_probe.py \
  'build/black-matrix/media/Black-Matrix (Japan).cue' \
  -o build/black-matrix/assets-recheck.json
python3 games/black-matrix/research/executable_probe.py \
  --cue 'build/black-matrix/media/Black-Matrix (Japan).cue' \
  --out build/black-matrix/executable-recheck.json
```

The optional `--lowram-dump build/black-matrix/newgame-stock/lowram.bin` on the executable probe reproduces raw member comparisons. `research/runtime_evidence.py` also checks the low/high RAM dumps and emits metadata; `research/runtime-findings.json` records font equality, SCENARIO member 5 equality and VM cursor. The optional dumps are generated artifacts and may disappear. They are not needed for the static probes.

The executable disassembly was made with the existing SH-2 objdump in `/path/to/saroo-macos/toolchain/sh-elf/bin/`; executable bytes and disassembly stay under ignored `build/black-matrix/`. The build cache is not the only source of conclusions: durable numeric metadata and probes are under `research/`.

## Evidence, references and remaining work

Completed: source identity/hash checks; all ten non-PCM DAT directory validations; static loader/VM/text/font tracing; original/rerelease comparison; native bank sizing; Python compilation; whitespace checks; raw font and scenario equality against local emulator RAM. Before the user requested no further screenshot investigation, an unmodified stock run reached the title and opening credits, and a SAROO-backend run rendered intro video. These were baseline runs, not translated gameplay or physical-disc emulation. No more screenshot work followed that request.

At the end of the earlier physical-disc investigation, whole-game control grammar, all text consumers, font width and layout changes, picture text, movie subtitles and transition safety remained implementation work. The SD checkpoint above records subsequent progress. No Black/Matrix physical-disc pack has been tested on hardware. The latest inspected saved editor project was unrelated Rayearth work.

Public primary-source cross-check: the [Saturn translation project thread](https://segaxtreme.net/threads/translating-black-matrix.25680/) discusses the native data and specifically warns against assuming the CMP header means compression. Its linked Google technical notes were not readable through the available web tool, so their contents were not used as verified evidence. No existing translation patch, patch bytes or replacement-file architecture was used. Other Black/Matrix ports do not establish Saturn compatibility.

Asset and executable investigations were delegated separately; the platform worker failed with a usage-limit error, and the parent completed that source inspection. Existing untracked `games/wachenroeder/` work was preserved; saroo-macos stayed unchanged. Research probes and metadata contain no distributed game asset payloads.

The decision for a later session is to proceed with implementation for the user's **T-20115G V1.001**, first porting the identified interfaces and guards, then making a trace-backed native message substitution. Hardware validation remains part of implementation, not a prerequisite for the positive technical-feasibility judgment above.
