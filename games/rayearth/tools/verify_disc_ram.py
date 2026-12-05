#!/usr/bin/env python3
"""Check an emulator run of the Rayearth real-disc pack against the SD pack
it was built from: for every file the runtime reports as patched, look for the
file in dumps of work RAM and compare it with the English and the Japanese
version at every byte where the two differ.

  python3 games/rayearth/tools/verify_disc_ram.py --build build/.../v3 \
      --cue JP.cue --run RUN_DIR

RUN_DIR is an emu_disc.py out folder made with
  -- --dump 0x06000000:0x100000:RUN_DIR/ram-high.bin --dump 0x00200000:0x100000:RUN_DIR/ram-low.bin
A file the game has freed or overwritten since reading it is reported as not
found; that is not an error by itself. A test aid, not part of the pack.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from eng_fmap import parse_pack
from saturn_disc import Disc
import build_disc

PROBE = 4096   # bytes compared at the start of each file, then the whole file


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--build', type=Path, required=True)
    ap.add_argument('--cue', required=True)
    ap.add_argument('--run', type=Path, required=True)
    a = ap.parse_args()
    audit = json.loads((a.build / 'audit.json').read_text())
    stats = json.loads((a.run / 'stats.json').read_text())
    ram = {name: (a.run / name).read_bytes() for name in ('ram-high.bin', 'ram-low.bin') if (a.run / name).is_file()}
    if not ram:
        raise SystemExit('no RAM dumps in the run folder')
    source = parse_pack(Path(audit['source']).read_bytes())[1]
    with Disc(a.cue) as disc:
        changed, first = build_disc.english_files(disc, source)
    changed.pop(first, None)
    result = {'run': str(a.run), 'pack': audit['packSha256'], 'files': []}
    for name in stats['seen_files']:
        _, size, japanese, english = changed[name]
        entry = {'file': name, 'size': size, 'found': None}
        # The two versions often share their first bytes, so find the file by
        # its start in either form, then judge it only where they differ.
        differing = [i for i in range(size) if japanese[i] != english[i]]
        best = None
        for dump, memory in ram.items():
            for probe in {english[:PROBE], japanese[:PROBE]}:
                at = memory.find(probe)
                while at >= 0:
                    held = memory[at:at + size].ljust(size, b'\0')
                    as_english = sum(held[i] == english[i] for i in differing)
                    same = sum(held[i] == english[i] for i in range(size))
                    if best is None or (as_english, same) > (best['differingBytesEnglish'], best['bytesEqualEnglish']):
                        best = {'dump': dump, 'offset': at, 'wholeEnglish': held == english,
                                'wholeJapanese': held == japanese, 'differingBytes': len(differing),
                                'differingBytesEnglish': as_english,
                                'differingBytesJapanese': sum(held[i] == japanese[i] for i in differing),
                                'bytesEqualEnglish': same}
                    at = memory.find(probe, at + 1)
        entry['found'] = best
        result['files'].append(entry)
    found = [f for f in result['files'] if f['found']]
    result['summary'] = {
        'seen': len(result['files']),
        'wholeEnglishInRam': [f['file'] for f in found if f['found']['wholeEnglish']],
        'wholeJapaneseInRam': [f['file'] for f in found if f['found']['wholeJapanese']],
        'partlyOverwritten': {f['file']: f"{f['found']['differingBytesEnglish']} English, "
                                         f"{f['found']['differingBytesJapanese']} Japanese of "
                                         f"{f['found']['differingBytes']} differing bytes"
                              for f in found if not f['found']['wholeEnglish'] and not f['found']['wholeJapanese']},
        'notFound': [f['file'] for f in result['files'] if not f['found']]}
    (a.run / 'ram-verify.json').write_text(json.dumps(result, indent=1) + '\n')
    print(json.dumps(result['summary'], indent=1))


if __name__ == '__main__':
    main()
