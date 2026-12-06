# Wachenroeder script sources

JSON export of every message-bearing section of Wachenroeder (Saturn, GS-9183 V1.005): one file per PAC
(`OPMES.json`, `VTKALL.json`, `TACTEVT.json`, `EVTTK01.json` .. `EVTTK99.json`, `BUP_DATA.json`,
`SHOPDATA.json`, `STDAT.json`, `TITLE.json`; `MES_TLE.PS` equals `TITLE` section 3 and is skipped) plus
`INDEX.json` (per file/section record counts, glyph-token counts for JP and the English reference, alignment status counts).

## Schema

```
{"file": "OPMES.PAC", "sections": [
  {"index": 2, "header_len": 28,
   "slots": [{"index": 0, "jp": "...", "en": ""}],
   "en_ref_slots": ["Kane"],               # patch speaker names (ASCII-normalised), if the patch section parsed
   "records": [{"index": 0, "lead": "0000", "speaker": "...", "flag15": false,
                "jp": "page1line1 | page1line2 / page2line1",   # pages " / ", lines " | "
                "jp_pages": [["line", "line"], ["line"]],        # exact, controls as <0006 007a>, unknown glyphs <xxxx>
                "en": "",                                        # final English: to be written
                "en_ref": "...", "en_ref_status": "aligned|merged|unaligned|missing",
                "tail_cue": "0064"|null, "terminator": "0002"}],
   "en_ref_unaligned": ["..."],           # all patch records, present only when the section is not fully aligned
   "en_ref_error": "..."}]}               # present only if the patch section failed to parse
```

`en_ref` keeps the patch's own line splits (hard-wrapped, trailing padding spaces preserved); full-width Latin is
converted to ASCII. `jp_pages` is exact: `tail_cue` and `terminator` are separate fields and are not in `jp`.
Raw (unparseable) records, if any, carry `raw` instead of text fields. The `merged` status is defined but never
produced by the current exporter.

Alignment: equal record counts align 1:1. With differing counts the patch records go to `en_ref_unaligned`;
a lead-sequence prefix/suffix is aligned only if the section's leads are not all identical (they are all `0000` in
OPMES/VTKALL/menu sections, so those sections stay fully unaligned).

## Regenerate

```
python3 games/wachenroeder/tools/export_script.py \
  --cue "/path/to/Wachenroeder (Japan).cue" \
  --patched-dir <dir with the reconstructed patched PAC files> --out games/wachenroeder/text
```

## Sources and attribution

Japanese text is extracted from the user's own disc. The English reference is Glenn Rudy III's GameFAQs
translation as transcribed in Knight0fDragon's v0.49 fan patch; it is their work, so the JSON files in this
folder are not in Git. Regenerate them as shown above. `en_ref` is reference material only, not final text; `en` is empty until written.
Nothing here has been checked in game or on hardware.

## Alignment statistics (154 sections)

Records: 2214; aligned 2110, merged 0, unaligned 93, missing 11.
Parse failure: `VTKALL.PAC` section 2 in the patch (bad header length 0x3f2), so all 11 records are `missing`.

## Sections needing manual alignment

- `OPMES.PAC` section 2: 8 JP records, 9 patch records; 8 unaligned, 0 missing
- `OPMES.PAC` section 3: 7 JP records, 5 patch records; 7 unaligned, 0 missing
- `OPMES.PAC` section 4: 25 JP records, 20 patch records; 25 unaligned, 0 missing
- `OPMES.PAC` section 5: 14 JP records, 12 patch records; 14 unaligned, 0 missing
- `OPMES.PAC` section 6: 12 JP records, 10 patch records; 12 unaligned, 0 missing
- `OPMES.PAC` section 8: 8 JP records, 6 patch records; 8 unaligned, 0 missing
- `OPMES.PAC` section 9: 19 JP records, 18 patch records; 19 unaligned, 0 missing
- `VTKALL.PAC` section 2: 11 JP records, None patch records; 0 unaligned, 11 missing
