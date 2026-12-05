#!/usr/bin/env python3
"""Add English illustrated-diary files to an SD-image text pack.

  PYTHONPATH=.:tools python3 games/rayearth/tools/diary_pack.py JP.cue SOURCE.lang \
      --diary OUT/DIARY -o NEW.lang

OUT/DIARY is what diary_english.py wrote. Each file must be exactly the size
of the one on the disc; only sectors that differ are added to the pack.
"""
import argparse
from pathlib import Path

SECTOR_BYTES = 2048


def diary_sectors(disc, folder):
    if disc.identity()[0].split() != [b'GS-9018', b'V1.007']:
        raise ValueError('The diary files were checked against the Japanese 4M GS-9018 V1.007 disc')
    replacements = {}
    files = {name.upper(): (fad, size) for name, fad, size in disc.files()}
    for path in sorted(Path(folder).glob('ENIKKI*.BIN')):
        fad, size = files[f'DIARY/{path.name}']
        original = disc.file_bytes(fad, size)
        edited = path.read_bytes()
        if len(edited) != size:
            raise ValueError(f'{path.name}: {len(edited)} bytes, the disc file has {size}')
        for start in range(0, size, SECTOR_BYTES):
            chunk = edited[start:start + SECTOR_BYTES]
            if chunk != original[start:start + SECTOR_BYTES]:
                sector = fad + start // SECTOR_BYTES
                replacements[sector] = bytes(chunk) + disc.read(sector)[len(chunk):]
    return replacements


def main():
    from eng_fmap import combine_replacements
    from saturn_disc import Disc

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('pack', type=Path)
    parser.add_argument('--diary', type=Path, required=True)
    parser.add_argument('-o', '--out', type=Path, required=True)
    args = parser.parse_args()
    with Disc(args.image) as disc:
        sectors = diary_sectors(disc, args.diary)
        output = combine_replacements(args.pack.read_bytes(), sectors, disc)
    with args.out.open('xb') as stream:
        stream.write(output)
    print(f'{len(sectors)} diary sectors added; {args.out} is {len(output)} bytes')


if __name__ == '__main__':
    main()
