#!/usr/bin/env python3
"""Gather the example packs listed in release/packs.json into a dist folder.

    python3 tools/make_dist.py [--out dist/roo-lang-packs-YYYY-MM-DD] [--zip]

Each pack is copied from its build folder only if its SHA-256 matches the list.
The folder gets the packs laid out for an SD card, a README (release/README.md
plus a table of the packs), SHA256SUMS and packs.json. Packs are build output
and are not in Git: build them first with each game's builder.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIST = ROOT / 'release' / 'packs.json'


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fp:
        for chunk in iter(lambda: fp.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def table(packs, held):
    rows = ['| File | Game and disc | Covers | Tested |', '|---|---|---|---|']
    for p in packs:
        covers = p['covers'] + (f". {p['credit']}" if p.get('credit') else '')
        rows.append(f"| `{p['dist']}` | {p['game']}: {p['discs']} | {covers} | {p['tested']} |")
    out = ['## The packs', '', *rows, '']
    if held:
        out += ['Not included:', '']
        out += [f"- {h['game']}: {h['reason']}" for h in held]
        out.append('')
    return '\n'.join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--out', type=Path,
                    default=ROOT / 'dist' / f'roo-lang-packs-{datetime.date.today().isoformat()}')
    ap.add_argument('--zip', action='store_true', help='also write OUT.zip')
    args = ap.parse_args(argv)
    spec = json.loads(LIST.read_text())
    out = args.out
    if out.exists():
        raise SystemExit(f'{out} exists; choose a new --out')
    problems = []
    for p in spec['packs']:
        src = ROOT / p['source']
        if not src.is_file():
            problems.append(f"{p['source']}: missing")
        elif sha256(src) != p['sha256']:
            problems.append(f"{p['source']}: SHA-256 {sha256(src)} is not the listed {p['sha256']}")
    if problems:
        raise SystemExit('\n'.join(problems))
    sums = []
    for p in spec['packs']:
        target = out / p['dist']
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / p['source'], target)
        sums.append(f"{p['sha256']}  {p['dist']}")
    readme = (ROOT / 'release' / 'README.md').read_text().rstrip('\n')
    (out / 'README.md').write_text(readme + '\n\n' + table(spec['packs'], spec.get('held_back', [])))
    (out / 'SHA256SUMS').write_text('\n'.join(sums) + '\n')
    shutil.copyfile(LIST, out / 'packs.json')
    print(f'{out}: {len(spec["packs"])} packs')
    if args.zip:
        archive = shutil.make_archive(str(out), 'zip', out.parent, out.name)
        print(f'{archive}: {sha256(Path(archive))}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
