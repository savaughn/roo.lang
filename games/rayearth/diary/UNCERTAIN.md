# Diary translation: what is uncertain

Written 2026-12-03 for the English in `text/ENIKKI*.json`. It lists every
place where the Japanese reading, a name, or the English wording is a guess
or a choice someone else might make differently.

Row ids are `file:entry`. For a row, the Japanese page is
`build/rayearth/diary/pages3x/<file>_<entry>.png` (3x enlargement) and the
English page is `build/rayearth/diary/en-v6/preview/<file>_<entry>.png`.
Only the doubtful words are quoted here; full transcriptions are in the
ignored `build/rayearth/diary/drafts/`.

## How much was checked

- Every page's Japanese was read once, from the page picture, by a
  lower-cost model. There is no second reading, no text dump to compare
  with (the writing only exists as pixels), and no outside source was used.
- Parent review read the Japanese and English of about 38 rows: the ones
  marked uncertain, the ones with unfamiliar names, the whole seven-page
  villain diary, the Fuu rows that first overflowed the page, and three rows
  the page checkers flagged for wording. It changed 10 of them.
- The other rows, about 144, were not compared with their Japanese by the
  parent.
  Their English was seen on the page previews, which catches garbled English
  but not a misread kanji that still makes a sensible sentence.

So the list below is the known doubt. Unknown doubt is most likely in the
single-read rows, and most likely a look-alike kanji.

## 1. Readings that are doubtful and change the meaning

| Row | Page | Doubtful Japanese | English now | What is unsure |
|---|---|---|---|---|
| `ENIKKI19:4` | Umi 39 | 精鳥の像 | "the Spirit Bird statue" | Hikaru's page of the same day (`ENIKKI19:3`) prints 鳥の像, "bird statue". The drafting model was unsure of 精. Hikaru's next page (`ENIKKI20:0`) was read as 精鳥の像 again, which supports it. Still marked uncertain. |
| `ENIKKI20:5` | Fuu 41 | 聞いたださなくては | "I must question Mr. Ferio properly." | The model could not settle 聞/間 and だ/か. Parent read it as 聞いただす, a spelling of 問いただす, "question closely". The sense fits the scene (Ferio's flute found on the roof); the characters were not re-read at higher zoom. |
| `ENIKKIXX:0` | Kuro 1 | 魔物, 水鏡 | "wild monsters", "Lord Zagato's water mirror" | Handwriting. 魔 is hard to make out; 水鏡 is a best reading. |
| `ENIKKIXX:2` | Kuro 3 | カルディナも / を | "neither Ascot nor Caldina, who followed him, could defeat the Magic Knights" | The particle after Caldina looks like を; も was used because it gives a sentence. The meaning is the same either way unless the line is really about Caldina being sent against the Knights. |
| `ENIKKIXX:3` | Kuro 4 | 魔法 (looks like 方法), 身体のキレ | "Their agility, swordsmanship and magic" | If it is 方法 the third item is "methods", not "magic". "Agility" for 身体のキレ is likely but not certain. |
| `ENIKKIXX:4` | Kuro 5 | 魔法 (looks like 方法), 親衛隊長 | "brainwash him with magic", "captain of the guard" | Same 魔法/方法 doubt. 親衛隊長 fits Rafaga's role in the rest of the game. |
| `ENIKKIXX:6` | Kuro 7 | 精獣 (or 聖獣, 霊獣), 進言, 雌雄 | "restore me to my original spirit beast form", "I advised Lord Zagato", "settle it with them once and for all" | Three best readings on one page. "Spirit beast" matches the word the girls' pages use for the lake creature (精獣). |

Two of the seven Kuro pages (`ENIKKIXX:1`, `:5`) were not marked uncertain
by the model, but they are the same handwriting and deserve the same
caution.

## 2. Names and terms with no confirmed English

| Term | Japanese | English used | Basis |
|---|---|---|---|
| The diary's writer | くろの日記 | "Kuro" in the row data; never shown in the pack | The title graphic is left as drawn. From the content (captures Rafaga, asks Zagato to return him to his spirit beast form) the writer is Inouva. That is an inference; the pages never name him. |
| Cloud Labyrinth | 雲の迷宮 | "Cloud Labyrinth" (`ENIKKI20:0`, `21:0`, `21:1`) | Own rendering. The game text has "Labyrinth of Azure Clouds" and the save menu "Azure Labyrinth"; whether those are this place was not checked. |
| Spirit Bird statue | 精鳥の像 | "Spirit Bird statue" | Own rendering; see the reading doubt above. |
| Water mirror | 水鏡 | "water mirror" | Own rendering, lower case. |
| Hanging Garden | 空中庭園 | "Hanging Garden" (six rows) | Follows three uses in the dialogue text. The save menu label says "Aeria Sky Garden". |
| Water Surge | 水流超波斬 | "Water Surge" | Follows the existing dialogue text; the 超波斬 part is not translated there either. |
| Poliz | ボリーズ / ポリーズ | "Poliz" | One drafter read ボ (bo) on `ENIKKI04:0` and `:3`, another read ポ (po) on `ENIKKI24:3`. The existing text and save menu use "Poliz". Parent review used that everywhere; the kana on the two pages were not compared. |
| Rukino | ルキノ | "Rukino" | The existing text has both Rukino (majority) and Lukino. |
| Artina | アルティナ | "Artina" | The existing text has both Artina (majority) and Altina. |
| The link | 通信 | "the link" (`ENIKKI26:4`) | Talking with Clef at a distance; "the link" is a free rendering. |

## 3. Wording choices someone may want to change

- **Fuu's honorifics.** Her さん is written out: "Miss Hikaru", "Miss Umi",
  "Mr. Ferio", "Mr. Rafaga", "Mr. Alto", "Miss Artina", "Miss Alcyone",
  "Master Clef". Only "Mr. Ferio" and "Master Clef" have precedent in the
  existing text; "Miss Alcyone" for an enemy reads oddly but is what she
  says.
- **Avenir's gender.** Treated as male ("Mr. Avenir", "he"). The existing
  text calls Avenir a playboy and gives no pronoun.
- **`ENIKKI19:2` (Fuu 38).** "A turtle-like form" was dropped to fit her
  200-character page. Hikaru's page for the same day keeps it.
- **`ENIKKI06:1` (Umi 12).** 海より深く反省 puns on her name (海, sea).
  English: "My regret runs deeper than the sea." The pun is lost.
- **`ENIKKI24:3` (Hikaru 49).** The Japanese trails off on Rafaga's name
  twice. English: "Just as Rafaga... as Rafaga asked with his last words."
  The stammer is kept; "asked" is slightly stronger than 言い残した, "left
  word".
- **`ENIKKI15:5` (Fuu 31).** Two short Japanese sentences were joined:
  "What Alcyone said troubles me."
- **`ENIKKI11:4` (Umi 23).** おばさん is "old lady".
- **`ENIKKI06:5` (Fuu 13).** Fuu slips into casual speech in the Japanese;
  the English stays formal.
- **`ENIKKIXX:3` (Kuro 4).** あいさつをしておいた is "I simply said hello",
  which is lighter in tone than the rest of his diary.
- **Length limits.** Every row was written to a character limit (Hikaru 300,
  Umi 250, Fuu 200, Kuro 260), so Fuu's rows especially are tighter than a
  free translation would be. Apart from `ENIKKI19:2`, no dropped content was
  reported; that was not checked row by row.

## 4. Oddities in the Japanese itself (no effect on the English)

These look like mistakes in the game's own writing. They are listed so
nobody takes them for misreadings.

| Row | Printed | Expected |
|---|---|---|
| `ENIKKI02:5` | 身を呈して | 身を挺して |
| `ENIKKI08:1` | いった何 | いったい何 |
| `ENIKKI13:4` | 行いっちゃう | 行っちゃう |
| `ENIKKI18:1` | なっちゃた | なっちゃった |
| `ENIKKI21:3` | ザガード | ザガート |
| `ENIKKIXX:0` | さまだげ | さまたげ |

## 5. Not translated

- The page titles (光の絵日記, 海の絵日記, 風♡絵日記, くろの日記) and the
  entry numbers are graphics and were left as drawn.
- Small writing inside some pictures (sound effects, speech bubbles) is part
  of the artwork and was left.
- `ENIKKI00:1`, `:2` and `ENIKKI29:3` to `:5` are unused placeholder pages.

## 6. Hints from the US release (checked 2026-12-03)

Source: Redump "Magic Knight Rayearth (USA)" (Working Designs, 1998), from
`/path/to/redump/`. Its
`DIARY/ENIKKI*.BIN` use the same format and the same page order, so each
US page was rendered with `diary_pages.py` and read next to ours. The US
disc also has voice clips for the diary (`DIARY/WORD*.ADP`), which the
Japanese disc does not; they were not listened to.

The US text is a loose rewrite, not a translation: it drops sentences
(nothing about Rafaga's last words on `ENIKKI24:3`), adds jokes ("polish his
boots", `ENIKKIXX:3`) and changes details. So it was used only for names and
for what happens, never for wording. Nothing in the English rows was changed
because of it.

| Row or term | US text | What it tells us |
|---|---|---|
| Diary writer | Title graphic "Innova's Journal" | Confirms the writer is Inouva, which section 2 only inferred. |
| `ENIKKIXX:0` 水鏡 | "Master Zagat's water mirror has revealed…" | Supports the 水鏡 reading. |
| `ENIKKIXX:2` カルディナも / を | "the failed efforts by Ascot and Caldina to stop the Magic Knights" | Supports も: both failed. The current English stands. |
| `ENIKKIXX:3`, `:4` 魔法 / 方法 | `:3` "laughable attacks and sword technique"; `:4` "brainwash him by means of a special mind-control armor" | Does not settle the reading. Separate from the US text: the doubtful first character is drawn the same way on both pages, and on `:3` it is followed by の威力, where 方法の威力 ("the power of their methods") makes little sense and 魔法の威力 does. That favors 魔法 on both pages (parent's inference from context, not a clearer reading). The US "armor" matches Fuu's `ENIKKI24:2` ("the armor Inouva gave him"), so the brainwashing used armor either way. |
| `ENIKKIXX:4` 親衛隊長 | "the former head of Princess Emerald's guard" | Supports 親衛隊長, "captain of the guard". |
| `ENIKKIXX:6` 精獣 | "allow me to return to my original form" | No help: the US drops the creature word. |
| `ENIKKI19:4` 精鳥の像 | "the Bird Statue" (Hikaru 39, Umi 39, Hikaru 40) | Weakly against 精: the US never has a "spirit" word for the statue. It may just have been dropped. Still uncertain. |
| `ENIKKI20:5` 聞いただす | "There is no choice but to get up the courage to ask Ferio about it." | Supports the "question Mr. Ferio" sense. |
| Poliz | "Polizu" (`ENIKKI04:0`, `ENIKKI24:3`) | Supports ポ (po) over ボ (bo). The kana on `ENIKKI04:0` was zoomed and is too small to tell the two marks apart; "Poliz" stays. |
| 雲の迷宮 | "the cloud maze", "the maze of clouds" | The US has no fixed name either; "Cloud Labyrinth" can stay. |
| 空中庭園 | "the Sky Garden" | Matches this game's save menu ("Aeria Sky Garden"), not the dialogue's "Hanging Garden". A choice to make for consistency; unchanged. |
| `ENIKKI26:4` 通信 | "Since we were able to talk to Clef during our adventure" | Supports talking at a distance; "the link" stays a free rendering. |
| `ENIKKI19:2` turtle | "a huge turtle with wing-like flaps on the sides" | The US keeps the turtle on Fuu's page that ours drops for length. |

US spellings that differ from ours (Zagat, Rafarga, Emerald, Cefiro) were
not adopted; the existing game text sets ours.

## If someone reviews this

The cheapest useful check is a second, independent reading of the Japanese
on the seven Kuro pages and the two rows in section 1 that are not Kuro,
then a spot check of perhaps twenty of the single-read rows against
their page pictures. A fluent reader with the 3x images would settle
section 1 in a few minutes.
