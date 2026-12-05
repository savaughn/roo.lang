# roo.lang example packs

These are test packs for [Kangaroo](https://github.com/savaughn/kangaroo), the
firmware for the SAROO Sega Saturn cartridge. They exist so that you can try
Kangaroo's translation support on real games and see what a pack can do. They
are not finished translations.

The English was drafted by AI models, with some review by a person, and every
game has gaps: untranslated screens, guessed readings, wording nobody has
checked against the game. Most packs have run only in an emulator. The table
below says how far each one has been tested. The game guides in the
[roo.lang repository](https://github.com/savaughn/roo.lang) list what is
known to be missing or wrong, and the source and tools to rebuild every pack.

## What you need

- A SAROO cartridge running Kangaroo built on 2026-12-03 or later. Older
  builds look for other file names (see below).
- The exact Japanese disc a pack names. A pack checks the disc's product ID,
  version and checksums, and does nothing on any other disc: that disc boots
  in Japanese as usual.

## Install

Copy the `SAROO` folder to the root of the SD card. The packs land in
`/SAROO/TRANS/`, where Kangaroo looks when an original disc is in the
Saturn's drive.

To use a pack with a disc image on the SD card instead, copy it beside the
`.cue` or `.iso` and give it the image's base name: `Game.cue` and
`Game.lang`.

Sakura Wars 2 has three discs that share one product ID and version, so one
file name serves one disc at a time. `GS-9169_V1.004.lang` in `SAROO/TRANS` is
disc 1. To play disc 2 or 3, copy the file from `sakura-wars-2-disc2/` or
`sakura-wars-2-disc3/` over it.

Older Kangaroo builds:

- Built before 2026-12-03: the firmware finds only names with the version,
  such as `GS-9018_V1.007.lang`. The Rayearth pack, `GS-9018.lang`, serves two
  pressings; rename it to `GS-9018_V1.007.lang` to use it on the 4M disc with
  such firmware.
- Built before 2026-11-30: the extension was `.eng`. Rename `.lang` to `.eng`.

## Reporting what you see

What helps most is a short note per screen: the game, its disc version, the
pack's SHA-256 from `SHA256SUMS`, what you did, and what showed up (a photo is
best). Say whether you used the real disc or an image.
