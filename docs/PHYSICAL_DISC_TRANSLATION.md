# Translation packs with a physical game disc

This note describes the conceptual runtime path when a Saturn game continues to read its original physical disc while a translation pack is loaded from SD. It is a model of responsibilities, not a claim that every game or pack uses every runtime feature. English assets do not need to exist on the original disc.

```mermaid
flowchart TB
  Disc["Original Japanese disc<br/>Unchanged game, levels, audio and video"]

  subgraph SAROO["SAROO cartridge"]
    SD["SD card: matching .lang pack<br/>English assets + game-specific patch code"]
    FW["Generic firmware<br/>Identifies disc and loads the pack"]
    RAM["Cartridge RAM<br/>English text, graphics, fonts<br/>and game-specific runtime code"]
  end

  subgraph Saturn["Saturn"]
    Game["Game running in memory<br/>With patched pointers or hooks"]
    Render["Rendering<br/>Game's renderer + any added subtitle code"]
  end

  TV["TV displays the game in English"]

  SD -.->|startup: read pack| FW
  FW -.->|startup: load and start pack| RAM
  RAM -.->|startup: pack installs its game-specific changes| Game

  Disc -->|normal disc reads| Game
  Game -->|requests translated content| RAM
  Game -->|game graphics| Render
  RAM -->|English assets / subtitle drawing| Render
  Render --> TV
```

Dashed arrows represent startup loading and solid arrows represent runtime activity. The boxes and arrows simplify real control flow: a game may read the disc throughout play, and a pack may only install code or data needed for particular features. They do not imply that every pack adds an extra runtime hook or that all English text is fetched through one interface.

## Who does what

The generic firmware handles the pack container and boot integration. It checks the target identity and revision information in `MTCH`, including the recorded disc identity and checksums; uses `ENTR` to identify the entry location and its 12 expected original bytes; and loads the `BLOB` code/data payload into the specified cartridge memory region. The boot integration transfers control to the pack's entry code before the game proceeds. Runtime patch tables also check expected original bytes according to their patch contract. For example, the generic patch loop skips individual records whose expected bytes do not match; this is not an all-or-nothing guarantee for every runtime. The current format contract sets the BLOB load address to `0x02800000` and caps its payload at 8 MiB. See [the pack format reference](FORMAT.md) for the fields and bounds.

The firmware does not need a built-in list of each game's text routines or patch addresses. That information travels with the pack. Adding a game that fits the existing loader contract means building another pack; a new container capability or a change to the boot path can still require firmware work.

The pack supplies the game-specific behavior. Its runtime can install the pointers, code hooks, tables, or other changes that apply to its supported game revision. In the generic entry stub, the original entry bytes are restored, pack patch application and VBlank setup are called, the master SH-2 cache is purged after changing game code, and control resumes at the game's original entry point ([runtime/entry.S](../runtime/entry.S)). Exact hook locations and work depend on the pack and game. A pack is not a general-purpose patch for arbitrary revisions.

At runtime, the original game continues to own its normal logic and graphics. If a game-specific patch redirects a text request, the game may obtain translated strings from loaded English assets. A subtitle runtime may similarly supply caption data to a renderer. The renderer can be the game's own path, a verified overlay path, or another implementation appropriate to that title. Translation assets and code must remain available for the session and be protected from normal game writes. Powering off removes those in-memory changes; the physical disc stays unchanged, while the pack remains on SD.

## Physical-disc limits and hooks

A physical-disc pack is installed as `/SAROO/TRANS/<product-id>_<version>.lang` on the SD card ([file name and location](FORMAT.md#file-name-and-location)). For a compatible physical-disc boot path, sector replacement through `FILE` or `FMAP` is unavailable, and the runtime cannot rely on MCU cue-word writes. The optional `DISC` section marks a pack's physical-disc behavior and may identify a mode word that firmware sets on physical-disc boot. A `DISC` marker or a mode word by itself does not turn an image-oriented pack into a working physical-disc pack: the runtime and its assumptions must support that mode. The diagram describes the mechanism conceptually, not universal shipped-firmware or hardware validation. These distinctions are defined in [the format reference](FORMAT.md).

Redirecting game text or drawing graphics through an existing verified game renderer may be possible without movie subtitles. Subtitles need more: a verified game hook or callback for the movie lifecycle, a usable playback clock and movie identity, and a renderer integration that works for that game revision. Merely importing a movie, adding subtitle rows, assigning a cue ID, or seeing an editor cue does not create any such hook. The adapter design describes these game-specific requirements and the limits of current subtitle support ([subtitle adapter design](SUBTITLE_ADAPTER_DESIGN.md)).

Some games store text positions or pointers as a base plus an offset. If a game adds a known delta `D` to a stored pointer `Pstored`, one possible compensation is `Pstored = (Penglish - D) mod 2^32`, so the game computes `Penglish`. This is only a conceptual example for a verified arithmetic path; it does not apply to every game, pointer representation, or hook. Any such change needs revision-specific evidence and validation.

Translations are prepared and reviewed by people and tools during authoring. They are packaged as assets and code; the running game does not automatically translate dialogue with a live AI model. Follow the [translation workflow](TRANSLATION_WORKFLOW.md) for source, review, pack, and evidence handling.

## Coverage and evidence

Keep support claims tied to the exact game revision, runtime, pack, and test surface. A source inspection or successful pack check can establish format and identity facts, not on-hardware display behavior. An emulator result is not a physical Saturn test, and a test of one movie or one text path does not establish support for every movie or menu. Report which features are authored, hooked, previewed, pack-validated, emulator-tested, and hardware-tested separately. Claim hardware support only for configurations actually tested on hardware. General physical-disc availability does not establish universal compatibility.
