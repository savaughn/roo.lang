# Rayearth word-wrap handoff

## User request and scope

The user clarified that wording should stay unchanged. The requested change is
word-boundary wrapping in the Rayearth dialogue renderer. A prior RVW1 reflow
merged Japanese source newlines that divided English sentences, but the legacy
runtime still wrapped proportionally spaced text one glyph at a time. In the
reported Fuu line, “Watching” could therefore break as “Watchin” / “g”.

The RVW2 change is general across translated message files. It does not add a
sentence-specific patch, shorten text, or edit the saved project's English.

## RVW2 format and renderer behavior

RVW2 retains the proportional font's advance byte per glyph and the existing
eight-byte footer layout: the `RVW2` marker and big-endian glyph count. In each
advance byte, bits 0–4 hold the advance and bit 7 marks a whitespace tile. No
word-start or word-end bits are needed. Encoded tiles do not span spaces, so the
renderer can identify a word by looking ahead through the following glyph
codes and summing their individually scaled advances. Lookahead stops at a
whitespace tile, scene control, or font-data bound. Before drawing each tile,
the renderer moves the word to the next line when the remaining word fits an
empty window but would overrun the current line. Words too wide for an empty
window can still wrap by glyph.

The assembly entry shim passes the message cursor only for the two verified
interpreter call returns, `0x0603c028` and `0x0603c088`. The installer checks
the corresponding call sites against the exact `GS-9018 V1.007` disc. Other
callers keep glyph-at-a-time behavior. The original RVW1 renderer and legacy
fonts remain supported.

## Build evidence

The final pack is
`build/rayearth-word-wrap/Rayearth-word-wrap-final.eng` with SHA256
`f84c2c556c0c6dd85cfac1d608244040752d95dcf0935290143862bbb3e9317d`. Its
runtime-upgrade audit is
`build/rayearth-word-wrap/Rayearth-word-wrap-final.audit.json`; the source font
build audit is `build/rayearth-word-wrap/audit.json`. The raw font candidate
`build/rayearth-word-wrap/Rayearth-word-wrap.eng` (SHA256
`702a57e037a40a5999a3aa6bb294682e0ccd594db64182bc0adebbceac3c3f16`) is
superseded by the final runtime-upgraded pack. The final runtime log is
`build/rayearth-word-wrap/final-runtime.log`.

The source build checked all 295 translated files against the saved RVW1
baseline, changed 294 files across 3,271 replacement sectors, and passed every
per-file font budget. Examples near their limits are `STAGE01/EV000.MSG` at
6,247 / 6,304 bytes, `STAGE03/EV05B.MSG` at 4,466 / 4,540 bytes, and
`STAGE01/ST010.MSG` at 43,101 / 43,116 bytes. Two files use the existing
continuous-line fallback because their existing allocations were already tight:
`STAGE03/EV03F.MSG` (2 translated rows) and `STAGE66/EV076.MSG` (3 rows).
No wording was shortened to meet budgets.

The final runtime upgrade preserves the source font build and all 10,846
replacement sectors except the verified four-byte renderer hook change. The
final pack has the RVW2 marker, passes `tools/trans check` against the matching
GS-9018 V1.007 image, and retains 94 subtitle rows for 20 movie mappings. The
movie rows and mappings match the original reflow pack.

Focused checks passed: renderer 2, spacing 9, text rebuild 6, and combined
export 3. The renderer checks include the reported paragraph at 69 combinations
of window widths (144–320 pixels) and 1x, 1.5x, and 2x scale; the sentence did
not wrap inside a word in those cases. The renderer suite also covers exact-fit
words, spaces, extended glyph codes, and wait/control bounds. These are host
checks, not an emulator playthrough.

No emulator, physical hardware, or live-editor test was performed. No live
project was changed. Speech wait and speaker controls remain in place, so their
authored timing commands are preserved; on-screen readability and gameplay
remain unverified. Next, test this exact final pack in the opening at normal and
enlarged dialogue sizes, including Fuu's Tokyo Tower dog scene and the Zagato
opening, then check menu choices and scrolling. Record the tested pack hash and
test surface.
