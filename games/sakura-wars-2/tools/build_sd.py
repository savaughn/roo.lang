#!/usr/bin/env python3
"""Build an SD-image .lang (FMAP v2) that replaces Sakura Wars 2 text banks.

For each rows file, build_bank.rebuild_bank makes the English bank. All
banks are built first; then their original sectors and the free, all-zero
sectors of track 1 that no file uses form one pool (adjacent pieces merged),
and every bank is placed into it, largest first, best fit, preferring its own
original position when it still fits. So a bank grows in place into a
neighbour's space when that neighbour moves, and nothing is lost to
fragmentation between banks. A bank whose extent or size changed gets its
ISO directory record repointed. The
runtime is the SDK boot smoke test: it installs no hooks, because sector
replacement alone carries the text. Fails closed on disc identity (via the
recorded target), bank hashes, fit, the font cell limit and free space, then
runs `tools/trans check` on the result and writes audit.json.

SD-image route only: nothing here works from a physical disc.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from eng_fmap import combine_replacements  # noqa: E402
from executable_sdk import fingerprint  # noqa: E402
from saturn_disc import Disc  # noqa: E402
import build_bank  # noqa: E402

SECTOR = 2048
HERE = Path(__file__).resolve().parent


def free_runs(disc, files):
    """Unused sector FADs inside the data track that hold only zeros."""
    used = bytearray(disc.sector_count)
    for _, fad, size in files:
        for s in range(fad - 150, min(disc.sector_count, fad - 150 + (size + SECTOR - 1) // SECTOR)):
            used[s] = 1
    first = min(fad for _, fad, _ in files)
    runs, run = [], None
    for index in range(first - 150, disc.sector_count):
        if used[index] or any(disc.read(index + 150)):
            run = None
            continue
        if run is None:
            run = [index + 150, 0]
            runs.append(run)
        run[1] += 1
    return [tuple(r) for r in runs], used


def directory_sector(disc, used, path, fad, size):
    """(FAD, offset) of the ISO directory record for path, searched in non-file sectors."""
    name = path.split('/')[-1].encode() + b';1'
    key = struct.pack('<I', fad - 150) + struct.pack('>I', fad - 150) + struct.pack('<I', size) + struct.pack('>I', size)
    hits = []
    for index in range(disc.sector_count):
        if used[index]:
            continue
        sector = disc.read(index + 150)
        at = sector.find(key)
        while at >= 0:
            if at >= 2 and sector[at - 2 + 33:at - 2 + 33 + len(name)] == name:
                hits.append((index + 150, at - 2))
            at = sector.find(key, at + 1)
    if len(hits) != 1:
        raise ValueError(f'{path}: expected one directory record, found {len(hits)}')
    return hits[0]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--image', type=Path, required=True)
    ap.add_argument('--rows', type=Path, action='append', required=True)
    ap.add_argument('--out', type=Path, required=True, help='new output directory')
    ap.add_argument('--disc', type=int, default=1, help='disc number (picks target-discN.json and the output name)')
    ap.add_argument('--target', type=Path, help='override the disc target file')
    ap.add_argument('--skip-unfit', action='store_true')
    ap.add_argument('--font', default=build_bank.DEFAULT_FONT)
    ap.add_argument('--font-size', type=int, default=10)
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit(f'{args.out} exists; choose a new output path')
    cross = os.environ.get('CROSS_COMPILE')
    if not cross:
        raise SystemExit('set CROSS_COMPILE to the sh-elf- toolchain prefix')
    if args.target is None:
        args.target = HERE.parent / f'target-disc{args.disc}.json'
    target = json.loads(args.target.read_text())
    args.out.mkdir(parents=True)
    trans = [sys.executable, str(ROOT / 'tools/trans')]
    elf = args.out / 'runtime.elf'
    subprocess.run([*trans, 'compile', str(ROOT / 'sdk/examples/translation.c'), '-o', str(elf)], check=True)
    base = args.out / 'base.lang'
    subprocess.run([*trans, 'pack', '--elf', str(elf), '--image', str(args.image), '--target', str(args.target),
                    '-o', str(base)], check=True)
    render = build_bank.make_renderer(args.font, args.font_size)
    replacements, banks = {}, []
    with Disc(args.image) as disc:
        if fingerprint(disc) != target:
            raise SystemExit('disc does not match the recorded target')
        files = [(p, f, s) for p, f, s in disc.files() if f - 150 < disc.sector_count]
        runs, used = free_runs(disc, files)
        dirty_dirs = {}
        built = []
        for rows_path in args.rows:
            batch = json.loads(rows_path.read_text())
            fad, size = next((f, s) for p, f, s in files if p == batch['file'])
            data = disc.file_bytes(fad, size)
            new, audit = build_bank.rebuild_bank(data, batch, render, args.skip_unfit)
            built.append((batch['file'], rows_path, fad, size, new, audit))
        # pool: free runs plus every translated bank's original sectors, adjacent pieces merged
        pool = sorted(runs + [(fad, (size + SECTOR - 1) // SECTOR) for _, _, fad, size, _, _ in built])
        merged = []
        for start, count in pool:
            if merged and merged[-1][0] + merged[-1][1] == start:
                merged[-1] = (merged[-1][0], merged[-1][1] + count)
            else:
                merged.append((start, count))
        pool = merged
        pool_total = sum(c for _, c in pool)
        built.sort(key=lambda b: -len(b[4]))  # largest first
        for path, rows_path, fad, size, new, audit in built:
            sectors = (len(new) + SECTOR - 1) // SECTOR
            # prefer the original position when the pool still has room there
            home = next((r for r in pool if r[0] <= fad and fad + sectors <= r[0] + r[1]), None)
            if home:
                where = fad
                pool.remove(home)
                if fad > home[0]:
                    pool.append((home[0], fad - home[0]))
                if fad + sectors < home[0] + home[1]:
                    pool.append((fad + sectors, home[0] + home[1] - fad - sectors))
            else:
                slot = min((r for r in pool if r[1] >= sectors), key=lambda r: r[1], default=None)  # best fit
                if not slot:
                    raise SystemExit(f'{path}: needs {sectors} sectors; largest free run is '
                                     f'{max((r[1] for r in pool), default=0)}')
                where = slot[0]
                pool.remove(slot)
                if slot[1] > sectors:
                    pool.append((slot[0] + sectors, slot[1] - sectors))
            pool.sort()
            placement = 'in place' if where == fad else f'moved to FAD {where}'
            if where != fad or len(new) != size:
                dir_fad, offset = directory_sector(disc, used, path, fad, size)
                sector = dirty_dirs.get(dir_fad) or bytearray(disc.read(dir_fad))
                struct.pack_into('<I', sector, offset + 2, where - 150)
                struct.pack_into('>I', sector, offset + 6, where - 150)
                struct.pack_into('<I', sector, offset + 10, len(new))
                struct.pack_into('>I', sector, offset + 14, len(new))
                dirty_dirs[dir_fad] = sector
            padded = new.ljust(sectors * SECTOR, b'\0')
            for s in range(sectors):
                replacements[where + s] = padded[s * SECTOR:(s + 1) * SECTOR]
            (args.out / path.split('/')[-1]).write_bytes(new)
            audit.update({'placement': placement, 'fad': where, 'sectors': sectors, 'original_fad': fad,
                          'original_sectors': (size + SECTOR - 1) // SECTOR, 'rows': str(rows_path),
                          'rows_sha256': hashlib.sha256(rows_path.read_bytes()).hexdigest()})
            banks.append(audit)
            print(f'{path}: {audit["translated"]} English, {audit["left_japanese"]} Japanese, '
                  f'{audit["font_cells"]} cells, {len(new)} bytes, {placement}')
        runs = pool
        for dir_fad, sector in dirty_dirs.items():
            replacements[dir_fad] = bytes(sector)
        pack = combine_replacements(base.read_bytes(), replacements, disc)
        free_after = sorted(runs, key=lambda r: -r[1])
        print(f'pool {pool_total} sectors; free runs left (FAD, sectors): {free_after[:6]} ... total {sum(r[1] for r in runs)}')
    out = args.out / f'sakura-wars-2-disc{args.disc}.lang'
    out.write_bytes(pack)
    subprocess.run([*trans, 'check', str(out), str(args.image)], check=True)
    audit = {'pack': out.name, 'pack_sha256': hashlib.sha256(pack).hexdigest(), 'pack_size': len(pack),
             'base_sha256': hashlib.sha256(base.read_bytes()).hexdigest(), 'runtime': 'sdk/examples/translation.c (no hooks)',
             'target': target, 'replaced_sectors': len(replacements), 'directory_sectors': sorted(dirty_dirs),
             'font': {'path': args.font, 'size': args.font_size,
                      'sha256': hashlib.sha256(Path(args.font).read_bytes()).hexdigest()},
             'banks': banks, 'pool_sectors': pool_total, 'free_runs_after': free_after, 'free_sectors_after': sum(r[1] for r in free_after),
             'route': 'SD image (FMAP v2); not for physical discs',
             'verified': 'tools/trans check only; emulator and hardware status recorded separately'}
    (args.out / 'audit.json').write_text(json.dumps(audit, indent=1) + '\n')
    print(f'{out} SHA-256 {audit["pack_sha256"]}, {len(replacements)} sectors replaced')


if __name__ == '__main__':
    main()
