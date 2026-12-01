#!/usr/bin/env python3
"""Build the full Rayearth movie-loop subtitle candidate, without CUES/VBlank.

Usage: python3 build.py --image JP.cue --out /tmp/rayearth-movie
No firmware or SD-card files are modified.
"""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
from toolchain import tool
from saturn_disc import Disc

def combined_script(out):
    """Merge every movie's subtitle rows into one CSV. Each movie gets cue NN+1
    (the editor's track numbering) and a movie column for the runtime index.
    Movies with no rows are skipped, so they get no index entry."""
    root = ROOT / 'games' / 'rayearth'
    sources = {0: root / 'script.csv'}
    for path in (root / 'subtitles').glob('GAME_[0-9][0-9].csv'):
        sources.setdefault(int(path.stem[5:]), path)
    fields = ['id', 'japanese', 'english', 'note', 'cue', 'start', 'end', 'movie']
    rows = []
    for number, source in sorted(sources.items()):
        with source.open(newline='', encoding='utf-8') as fp:
            movie_rows = list(csv.DictReader(fp))
        for row in movie_rows:
            row['cue'] = str(number + 1)
            row['movie'] = f'GAME_{number:02d}.CPK'
            rows.append({k: row.get(k, '') for k in fields})
    path = out / 'script-combined.csv'
    with path.open('w', newline='', encoding='utf-8') as fp:
        writer = csv.DictWriter(fp, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--image', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--script', type=Path, help='Explicit reviewed CSV with movie assignments')
    args = ap.parse_args()
    if args.script:
        with args.script.open(newline='', encoding='utf-8') as fp:
            if 'movie' not in (csv.DictReader(fp).fieldnames or []):
                raise ValueError('--script requires verified movie assignments')
    with Disc(args.image) as disc:
        if disc.identity()[0].decode('ascii').split() != ['GS-9018', 'V1.007']:
            raise ValueError('Movie adapter requires Japanese GS-9018 V1.007')
    here = Path(__file__).resolve().parent
    root = ROOT
    runtime = root / 'runtime'
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    cc = tool('gcc')

    def run(*argv):
        subprocess.run([str(a) for a in argv], check=True)

    objects = []
    for name, source, extra in (
        ('entry', runtime / 'entry.S', ['-D_vblank_install=_movie_install', '-DROO_SUBTITLE_BOUNDED']),
        ('patch', runtime / 'patch.c', []),
        ('overlay', here / 'renderer.c', []),
        ('core', runtime / 'subtitle_core.c', []),
        ('movie', here / 'movie.c', []),
    ):
        obj = out / (name + '.o')
        run(cc, '-m2', '-Os', '-std=c99', '-fno-builtin', *extra,
            '-c', source, '-o', obj)
        objects.append(obj)
    elf, blob = out / 'entry.elf', out / 'entry.bin'
    run(cc, '-m2', '-nostartfiles', '-nostdlib', '-T', runtime / 'ldscript',
        *objects, '-lgcc', '-o', elf)
    run(tool('objcopy'), '-O', 'binary', elf, blob)
    nm = subprocess.check_output([str(tool('nm')), '-n', str(elf)], text=True)
    symbols = {r[2]: int(r[0], 16) for line in nm.splitlines()
               if len(r := line.split()) == 3}
    # Only the movie-loop call-site literals change, not library entry points.
    hooks = (
        (0x0602d1a0, 0x060ac8d4, '_movie_open'),
        (0x0602d2d8, 0x060ac0d6, '_movie_start'),
        (0x0602d2f0, 0x060ac3ea, '_movie_status'),
        (0x0602d2fc, 0x060abb84, '_movie_destroy'),
    )
    manifest = '\n'.join([
        'image = ' + json.dumps(str(args.image.resolve())),
        'blob = ' + json.dumps(str(blob)),
        'symbol_elf = ' + json.dumps(str(elf)),
        'overlay_test = true',
        'script = ' + json.dumps(str(args.script.resolve() if args.script else combined_script(out))),
    ]) + '\n'
    for addr, original, symbol in hooks:
        manifest += (f'\n[[patch]]\naddress = "0x{addr:08x}"\n'
                     f'original_hex = "{original:08x}"\n'
                     f'new_hex = "{symbols[symbol]:08x}"\n')
    config = out / 'movie.toml'
    config.write_text(manifest)
    pack = out / 'rayearth-movie.lang'
    run(sys.executable, root / 'tools/trans', 'build', config, '-o', pack)
    run(sys.executable, root / 'tools/trans', 'check', pack, args.image.resolve())
    print(pack)


if __name__ == '__main__':
    main()
