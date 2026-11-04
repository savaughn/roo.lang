# USA message comparison

Compared the current Japanese text batches with the corresponding records in
the supplied local USA release. This is a local release comparison, not a
verification against a separately published script. The USA disc identifies
as `T-12706H  V1.000`; the Japanese source identifies as `GS-9018   V1.007`.

The USA archive was unpacked locally through `tools/game_import.py` into
`build/media-cache/archives/9db3591bfefa1c2bb5d89506/`. Only `WINMSG.BIN` and
`ADV/INITMES.BIN` were read. Their USA record counts match the Japanese counts:
138 and 91. I compared record indexes, concatenating the authored Japanese
rows at each record; no record-count shift was found in either file. Line
breaks and row boundaries differ, so the comparisons below use record meaning.
The USA records retain raw bytes and absolute file offsets in
[`usa-messages.json`](../../../build/english-reference/usa-messages.json).
For `0x18...0x7d` runs, the reference decodes ASCII; USA bracket glyph bytes
`0x21` and `0x22` are labeled as brackets, and all other controls remain
visible in the chunks and raw hex. In `WINMSG.BIN`, records 0–54 contain the
USA text runs; records 55–137 are predominantly glyph-only data and are not
treated as decoded English. Equal record counts do not establish semantic
alignment for that glyph-only range. The 91 `ADV/INITMES.BIN` records align by
index for the comparison. Pointer entries are offsets relative to
byte 12; the header's second word is used directly as the absolute glyph/end
offset, without adding 12.

## Translation review candidates

| Japanese row | USA record evidence | Finding and suggested review |
|---|---|---|
| `WINMSG.BIN:15:0` | Record 15, offset `0x0510`: `Illustrated Diary Writing`. | 絵日記 includes “illustrated/picture diary”; current title `Keep a Diary` omits that nuance. Row `WINMSG.BIN:15:1` currently says `Write down everything that has happened so far`; the separate “illustrated diary” phrase appears at `WINMSG.BIN:16:1`. Consider a title such as `Keep an Illustrated Diary`. |
| `ADV/INITMES.BIN:3:6`–`:3:8` | Record 3, offset `0x02de`: `...or copy some data to the Cartridge RAM, then restart the game.` | Current row-by-row English concatenates as `...or... copy the data to cartridge RAM, then and restart the game.` The Japanese wraps the clause across different rows, so English word order needs a coordinated rewrite. One possible sequence is `...or...` / `copy the data to the cartridge RAM,` / `then` / `restart the game.` Review the row assignment together; do not retain the current stray “and.” |
| `ADV/INITMES.BIN:44:0` | Record 44, offset `0x0643`: `Earia - The Sky Garden`. | Japanese エアリア is also consistent with the USA spelling `Earia`; current `Aeria` is a spelling variant. Consider it only if it fits the project's chosen name style. |

## Useful checks against the USA version

- `WINMSG.BIN:2:0` (record 2, offset `0x027b`): the USA phrase “Massive puppy pounding” does not express the Japanese description of a powerful attack that heavily damages every enemy. The current Japanese-based draft is the better guide here.
- `WINMSG.BIN:7:0` (record 7, offset `0x0363`): USA calls the spell “Green Squall,” while the Japanese 嵐の疾風 has no “green.” Current “Storm Gale” follows the Japanese source.
- `WINMSG.BIN:37:0`–`:37:1` (record 37, offset `0x08ea`): the USA gives a generic special-reward description. Japanese says the medal proves all amulets were collected; the current description preserves that detail.
- `WINMSG.BIN:42:0`–`:42:1` (record 42, offset `0x09f0`): USA calls the medicine “Athena's Elixir.” Japanese names Riley (ライリー) and describes a cure-all; current “Riley’s Cure-All” follows the Japanese text.
- `WINMSG.BIN:47:0`–`:49:0` (records 47–49, offsets `0x0ae3`, `0x0b17`, `0x0b47`): USA uses “God”/“Machine” and spells the water/sky Mashin names “Ceres” and “Windham.” Current “Mashin,” “Celes,” and “Windam” reflect alternate terminology and spelling; these are localization choices, not evidence to replace the Japanese-based text wholesale.
- `ADV/INITMES.BIN:14:0`, `:35:0`, and `:37:0` (records 14, 35, and 37; offsets `0x04ae`, `0x05d6`, `0x05e5`): USA uses “Imagination Master's Mansion,” misspells Riley as “Lairy,” and spells ラカタク as “Lakataku.” Current “Guru’s House,” “Riley,” and “Rakataku” remain closer to the Japanese wording/reading.

No USA text was copied into the translation batches. This comparison is
limited to these two message files and record-level alignment; it does not
verify other scripts, gameplay context, or the USA localization against a
separate publication.

## Approval boundary

Naming preference: prefer verified official English spellings over invented
phonetic romanizations. Keep the Japanese dialogue/tone. Proposed name changes
still require user approval before applying USA-derived overwrites.

The [current official anime character page](https://rayearth-anime.com/character/)
uses **Hikaru Shidou**, **Ceres**, and **Windom**. This is the current anime's
English lettering, not verification of the classic English dub's spelling.
The supplied USA game supports **Shidou**, **Ceres**, and **Windham**. Thus
`Shido → Shidou` and `Celes → Ceres` agree across these sources; `Windam`
requires a choice between USA-game `Windham` and current-anime `Windom`.
The user approved exactly these three spellings: **Shidou, Ceres, and Windom**
(current anime). The approval applies to `WINMSG.BIN:9:0`, `:9:1`, `:48:0`,
and `:49:0` only. Those four English fields and their row notes now record the
approved spellings and provenance. USA records 9 and 48 agree on Shidou and
Ceres; record 49 uses Windham, while the user chose current-anime Windom.

No other comparison suggestion is approved or applied. Preserve the Japanese
release's tone and charm, including slightly literal or unusual English; ask
before making any other USA-sourced overwrite.

Only the listed proper-name spellings were approved. The other entries above
remain evidence and review proposals; the Japan-specific wording remains the
source of truth, and USA-only localization changes are not automatic
corrections.
