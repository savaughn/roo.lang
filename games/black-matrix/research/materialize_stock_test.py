#!/usr/bin/env python3
"""Materialize FMAP sectors in a local cooked image for stock emulator tests."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
from eng_fmap import _decode_fmap_runs, parse_pack
from executable_sdk import fingerprint
from saturn_disc import Disc, mode2_form1_sector
import shutil


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True, type=Path)
    parser.add_argument('--pack', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    cue = args.image.read_text(encoding='utf-8-sig')
    tracks = re.findall(r'^FILE "([^"\n]+)" BINARY$', cue, re.MULTILINE)
    if (len(tracks) != 3 or len(set(tracks)) != 3 or cue.count('TRACK 01 MODE1/2352') != 1
            or any(Path(track).name != track or '\\' in track for track in tracks)):
        raise ValueError('Expected the local rerelease three-file CUE')
    target = json.loads((HERE / 'rerelease-target.json').read_text())
    version, sections = parse_pack(args.pack.read_bytes())
    if version != 2 or b'FMAP' not in sections:
        raise ValueError('Expected an FMAP SD-image pack')
    subprocess.run([sys.executable, str(ROOT / 'tools/trans'), 'check', str(args.pack), str(args.image)], check=True)
    replacements = {}
    for fad, sectors, _, payload in _decode_fmap_runs(sections[b'FMAP']):
        for index in range(sectors):
            replacements[fad + index] = payload[index * 2048:(index + 1) * 2048]
    with Disc(args.image) as disc:
        if fingerprint(disc) != target:
            raise ValueError('Disc does not match T-20115G V1.001 target')
        if any(not disc.contains(fad) for fad in replacements):
            raise ValueError('FMAP replacement outside the readable data tracks')
        first = disc.tracks[0]
        by_track = {}
        for fad, data in replacements.items():
            by_track.setdefault(disc.track_for(fad).number, {})[fad] = data
        args.out.mkdir(parents=True, exist_ok=False)
        cooked_first = 1 in by_track
        if cooked_first:
            with (args.out / 'Track01.iso').open('xb') as file:
                for fad in range(first.fad_start, first.fad_end):
                    file.write(replacements[fad] if fad in replacements else disc.read(fad))
        # Later data tracks (Track 2 MODE2/2352 FMV): copy the bin and patch user data in place,
        # rebuilding EDC/ECC; sync/header/subheader bytes are kept.
        patched = {}
        for number, rows in by_track.items():
            if number == 1:
                continue
            track = next(t for t in disc.tracks if t.number == number)
            name = tracks[number - 1]
            target_file = args.out / name
            shutil.copyfile(track.file, target_file)
            with target_file.open('r+b') as out:
                for fad, data in sorted(rows.items()):
                    pos = track.byte_start + (fad - track.fad_start) * track.sector_size
                    out.seek(pos)
                    raw = out.read(track.sector_size)
                    out.seek(pos)
                    out.write(mode2_form1_sector(raw, data))
            patched[number] = len(rows)
    for number, name in enumerate(tracks, 1):
        if number == 1 and cooked_first:
            continue
        if not (args.out / name).exists():
            (args.out / name).symlink_to((args.image.parent / name).resolve(strict=True))
    replaced = len(replacements)
    out_cue = cue
    if cooked_first:
        out_cue = cue.replace(tracks[0], 'Track01.iso', 1).replace('TRACK 01 MODE1/2352', 'TRACK 01 MODE1/2048', 1)
    output = args.out / 'stock-test.cue'
    output.write_text(out_cue)
    print(f'Materialized {replaced} sectors for local testing in {output} '
          f'(Track 1 cooked: {cooked_first}; patched later-track sectors: {patched})')


if __name__ == '__main__':
    main()
