# Executable SDK validation

The SDK uses the existing firmware executable loader. No firmware source was
changed or rebuilt for these tests. The available `ssrun` host binary from the
sibling firmware checkout was used; these are emulator results, not physical
Saturn tests. The original discs, installed packs and editor projects were
not modified.

## SDK startup smoke programs

The same contributor `sdk/examples/translation.c` source compiled into an ELF
and was packaged for two exact local discs. The firmware accepted both packs
and patched their game entry sectors. Each program completed its optional SDK
startup (`ROO_BOOT_DONE`), restored the exact original 12 game-entry bytes, and
reported correct linked read-only data, initialized data and zeroed BSS through
the user diagnostic words. The generic project created by `sdk-init` also built
successfully using its generated `build.py`.

| Artifact | SHA-256 |
|---|---|
| `build/executable-sdk/final/rayearth-smoke.eng` | `2e379e044e9db3b9888da4a9195e10834614bfee7dfc7c6a032a2731a7de955e` |
| `build/executable-sdk/final/sega-rally-smoke.eng` | `4592f8627b194039ac6d4a903135914a25c370b4957ae0fa90327f270751aa17` |

Logs, entry/BLOB dumps and screenshots are in
`build/executable-sdk/final/emulator-rayearth-smoke/` and
`build/executable-sdk/final/emulator-sega-rally-smoke/`. These are boot tests; their
example string is not drawn into the original game.

## Contributor-owned startup and translated assets

The [Sega Rally example](examples/sega-rally/README.md) supplies its own assembly
startup and links reviewed English compressed blocks into its ELF. It has no
SDK boot-info symbol, callback or adapter. Its 58,976-byte BLOB was verified
byte-for-byte against the ELF's load segments, both in the emitted pack and
in an emulator cartridge-memory dump. The restored game entry and all six
live game pointer values matched the contributor program. The pack passed its
matching-disc check and loaded through the same unchanged host firmware.

Artifact: `build/executable-sdk/sega-rally-custom-v1/translation.eng`, SHA-256
`7c2c6458e0a414510b98bae72d2332a7315fe4e0be2e95f78097945165d83316`.
Logs and dumps: `build/executable-sdk/emulator-sega-rally-custom/`, including
`full-blob-check/`. Source and asset hashes are in the example's adjacent audit
files. The full loaded BLOB SHA-256 is
`664bd87208fe2559bde3a8adfc6d1e7a9f559ae3fccf87bb17b1ae3cb7b59537`.
This proves executable startup, asset residency and pointer installation in
that emulator; translated visuals and physical-disc behavior were not tested.

## Host checks

Run `python3 tests/test_executable_sdk.py` for stripped/custom ELF acceptance,
file/BSS loading, corrupt bounds/architecture/relocation rejection, optional
SDK boot-info filling, original-image preservation, target identity rejection,
opaque sections, FMAP file replacements, physical-disc limitations, exclusive
outputs and optional helper behavior. The packaging tests use the real pack
checker and synthetic discs, without a required cross-compiler.

Other focused checks include `tests/test_pack_metadata.py`,
`tests/test_disc_section.py`, `tests/test_fmap.py`, and existing editor pack
round-trip tests. Compiler and pack checks validate structure and matching-disc
facts. Every new game still needs its own code/data investigation and relevant
emulator/hardware testing.

The machine-readable evidence summary is `build/executable-sdk/verification.json`.
The final starter project reproduces the emulator-tested Rayearth smoke pack
byte-for-byte. The smoke program uses a volatile read so the linked read-only
asset access cannot be replaced by a compile-time constant.
