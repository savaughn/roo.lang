# Sakura Taisen 2: disc 1 format probes

Scope: original Rev A disc 1 (`GS-9169 V1.004`, IP/boot CRC32 `0480f70d`) read through the repository's read-only `tools/saturn_disc.py` `Disc` API. Media was extracted by the parent before probing. Nothing in this folder contains extracted game payload; the script prints bounded metadata/signatures and hashes.

Run from repository root:

```sh
python3 games/sakura-wars-2/research/formats/probe_formats.py 'build/sakura-wars-2/disc1/Sakura Taisen 2 - Kimi, Shinitamou Koto Nakare (Japan) (Disc 1) (Rev A).cue'
```

## Verified observations

- The ISO has `SAKURA1`, `SAKURA2`, `SAKURA3` directories, scenario-like files named `EVnnnnn.SE`, multiple `SYSnn.MES` and `STNSYSnn.MES`, `.SE` animation/resource files, and `.CAK` movie assets. This is a native asset layout, not the generic `.eng` subtitle pack format.
- `.CAK` `SAKURA1/SK2MV_00.CAK` starts with readable big-endian-style chunk tags `FILM`, `FDSC`, `cvid`, `STAB`. Its 64-byte prefix also carries version text `1.09`; likely a chunked Cinepak movie container. `cvid` indicates Cinepak codec; full chunk lengths/index and playback linkage are not yet parsed. Probe skipped this 27,907,140-byte file's full content (prefix/hash only bounded to 32 MiB).
- `.SE` samples are not Shift-JIS plaintext at their starts. `SAKURA2/EV00001.SE` begins `00 19 00 00 00 66 00 00`, followed by monotonically increasing 32-bit big-endian-looking values (`0x86, 0xa6, 0xc6...`) that appear to be an index/offset table. This supports structured/indexed records, but semantics, record boundaries, compression, and controls remain unverified.
- `SAKURA1/ADV1_1.SE` begins `00 02 00 00 00 0a 00 00 00 2a 01 e0 ...`; this differs from event `.SE` headers and suggests the extension spans multiple resource subformats. No control-code catalog is asserted.
- `SYS00.MES` and `STNSYS00.MES` are ~82 KB, have 140 leading zero bytes, ~49% zero bytes, and no straightforward decoded Shift-JIS stream in whole-file decoding. Their nearly fixed sizes and data profile are consistent with packed graphics/tile resources more than a conventional text script, but that remains an inference.
- `SAKURA.BIN` starts with recurring binary words and no obvious text, indicating executable/data rather than directly extractable script. No executable disassembly attempted.
- No event IDs or runtime dispatch mapping have been proven. Filenames are event-like identifiers only. No event/control code should be added to a translation runtime based on these probes.

## Next useful work

Compare `.SE` records in a narrowly selected `EV*.SE` across discs and against any executable references to learn whether the offset table points to fixed-width event records. Pair only with a verified scene/movie correspondence before assigning IDs. Find a parser/renderer or the game's runtime routine to distinguish dialogue tokens from animation/audio/resource commands. The current notes establish leads, not a text export path or timing clock.

## Corpus-level `.SE` index arithmetic (read-only probe)

`corpus_index_probe.py` validates the candidate event `.SE` envelope across the extracted Rev A trilogy (script takes no payload files as output):

```sh
python3 games/sakura-wars-2/research/formats/corpus_index_probe.py
```

Observed counts are 35 EV `.SE` files on disc 1, 51 on disc 2, and 54 on disc 3 (140 total). Every sample satisfies this candidate shape:

- BE16 count `N` at offset 0; two zero bytes follow.
- BE16 at offset 4 is `4*N + 2` in all 140 files; two zero bytes follow.
- `N` four-byte slots begin at offset 8. First 16 bits in slots 0 through N-2 are strictly increasing, in-file offsets beyond the table. Their corresponding second 16-bit words are mostly zero. The final slot's first halfword is `0001` in all 140 samples.
- EV00001.SE has N=25; offsets run 0x86 through 0x4a6 (24 actual pointers), with 0x0001 terminal marker. Consecutive target starts often differ by 0x20, but variable gaps show these are not simply fixed-size records.
- Data at the first target begins with repeated structured bytes across EV assets (`sha256` of the first 32 bytes is emitted by the probe); no plaintext Japanese was found in the examined prefix. This is compatible with resource/animation descriptors but does not prove their semantics.

This is a validated structural pattern, not a decoded event grammar. The second halfwords, target structures, data compression, and any command/control vocabulary remain unresolved. No glyph charset or subtitles/timing were found in EV `.SE`. The runtime investigation separately identified `SK0101.BIN` as a dialogue candidate with an 817-entry table of BE16 glyph IDs; `FFFE` newline and `FFFF` terminator are still candidate interpretations, not yet a reviewed format. That is the more promising text path for captions/translations.
