#!/usr/bin/env python3
"""Build an SD-image .lang (FMAP v2 + XTND) that carries the fan English v1.0.1
patch of Grandia (T-4507G) onto the original Japanese disc image.

The English source is the user-supplied fan-patched image (both discs). Every
file is compared with the Japanese one by SHA-256:

  * an unchanged file keeps its Japanese sectors;
  * a changed or new file is placed, largest first, in its own Japanese extent
    when it still fits, else best fit in the pool of free sectors (sectors of
    moved files plus all-zero unused sectors of track 1), else in sectors the
    pack appends after track 1 (XTND; firmware support required);
  * the English ISO directory tree (names, sizes, order, dates) is written into
    the Japanese directory extents with every extent repointed to this layout;
  * the PVD volume size grows by the appended count, and CD-DA entries that
    point past track 1 move with the shifted audio tracks.

Disc 1's fan `0` (486,736 bytes) is only a "SegaXtreme" splash program that
then copies the byte-identical Japanese `0` (embedded at offset 0x73D50) to
0x0600A000 and jumps there. The splash is dropped: the pack keeps the Japanese
`0` on both discs, and the builder fails unless the fan `0` embeds it intact.
The splash's one lasting effect, byte 0x06000D70 = 1, is checked by the fan
map-variant hook in BIN/FDATA.BIN, so disc 1 uses runtime/boot_flag.c to set it.

Fails closed on disc identity (recorded target), English image hashes, run
count and sector limits; runs `tools/trans check`; writes audit.json.
SD-image route only.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
from eng_fmap import ExtendedDisc, combine_replacements, parse_pack, serialize_pack  # noqa: E402
from executable_sdk import fingerprint  # noqa: E402
from saturn_disc import Disc  # noqa: E402

SECTOR = 2048
GAME = Path(__file__).resolve().parents[1]
# SHA-256 of the fan English v1.0.1 image track files (data + audio in one .bin).
EN_SHA256 = {1: 'b0891bde7871cbe819c00d5ca1e961a02476f74ea0f65b4e62cce49bb43f0197',
             2: '7a0907382d766370804abc5c608e224570c8fd609894024cfe19744d2f552822'}


SPLASH_JP0 = 0x73D50   # Japanese `0` inside the fan splash program (disc 1)


def sectors(size):
    return max(1, math.ceil(size / SECTOR))


def walk(disc):
    """ISO tree: list of dirs {path, lba, size, data}, and {path: (lba, size, is_dir)}."""
    pvd = disc.read(166)
    if pvd[:7] != b'\x01CD001\x01':
        raise SystemExit('no ISO9660 PVD at FAD 166')
    root = pvd[156:190]
    dirs, entries = [], {}
    todo = [('', struct.unpack_from('<I', root, 2)[0], struct.unpack_from('<I', root, 10)[0])]
    while todo:
        path, lba, size = todo.pop(0)
        data = disc.file_bytes(lba + 150, size)
        dirs.append({'path': path, 'lba': lba, 'size': size, 'data': data})
        for off, rec in records(data):
            name = rec[33:33 + rec[32]]
            if name in (b'\0', b'\1'):
                continue
            full = path + name.decode('ascii').split(';')[0]
            elba, esize = struct.unpack_from('<I', rec, 2)[0], struct.unpack_from('<I', rec, 10)[0]
            is_dir = bool(rec[25] & 2)
            entries[full] = (elba, esize, is_dir)
            if is_dir:
                todo.append((full + '/', elba, esize))
    return pvd, dirs, entries


def records(data):
    off = 0
    while off < len(data):
        n = data[off]
        if not n:
            off = (off // SECTOR + 1) * SECTOR
            continue
        yield off, data[off:off + n]
        off += n


def put_both32(buf, off, value):
    struct.pack_into('<I', buf, off, value)
    struct.pack_into('>I', buf, off + 4, value)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--image', type=Path, required=True, help='Japanese disc CUE')
    ap.add_argument('--english', type=Path, required=True, help='fan English v1.0.1 CUE for the same disc')
    ap.add_argument('--disc', type=int, choices=(1, 2), required=True)
    ap.add_argument('--out', type=Path, required=True, help='new output directory')
    ap.add_argument('--skip-en-hash', action='store_true', help='do not hash the English image (slow); not for releases')
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit(f'{args.out} exists; choose a new output path')
    if not os.environ.get('CROSS_COMPILE'):
        raise SystemExit('set CROSS_COMPILE to the sh-elf- toolchain prefix')
    target_path = GAME / f'target-disc{args.disc}.json'
    target = json.loads(target_path.read_text())
    en_bins = sorted(args.english.parent.glob(args.english.stem + '*.bin'))
    if not args.skip_en_hash:
        for b in en_bins:
            h = hashlib.sha256()
            with open(b, 'rb') as f:
                for chunk in iter(lambda: f.read(1 << 22), b''):
                    h.update(chunk)
            if h.hexdigest() != EN_SHA256[args.disc]:
                raise SystemExit(f'{b}: SHA-256 {h.hexdigest()} is not the recorded fan v1.0.1 disc {args.disc}')
    args.out.mkdir(parents=True)
    trans = [sys.executable, str(ROOT / 'tools/trans')]

    jp, en = Disc(args.image), Disc(args.english)
    if fingerprint(jp) != target:
        raise SystemExit('Japanese disc does not match the recorded target')
    if en.identity()[0] != jp.identity()[0]:
        raise SystemExit('English image is for a different disc/version')
    jp_pvd, jp_dirs, jp_ent = walk(jp)
    en_pvd, en_dirs, en_ent = walk(en)
    track_end = jp.tracks[0].fad_end          # first FAD after track 1
    jp_dir_paths = {d['path']: d for d in jp_dirs}
    if [d['path'] for d in en_dirs] != [d['path'] for d in jp_dirs]:
        raise SystemExit('directory sets differ; not supported')

    # ---- what changed
    def blob(disc, ent):
        lba, size, _ = ent
        return disc.file_bytes(lba + 150, size)
    files = {}          # path -> dict(new bytes or None for unchanged, jp extent)
    for path, ent in en_ent.items():
        if ent[2]:
            continue
        if ent[0] + 150 >= en.tracks[0].fad_end:   # CD-DA pointer (CDDA1)
            files[path] = {'kind': 'cdda'}
            continue
        data = blob(en, ent)
        jpe = jp_ent.get(path)
        if jpe and not jpe[2] and jpe[0] + 150 < track_end and blob(jp, jpe) == data:
            files[path] = {'kind': 'same', 'lba': jpe[0], 'size': jpe[1]}
        else:
            files[path] = {'kind': 'new', 'data': data, 'home': jpe}
    first_name = next(iter(jp.files()))[0]
    if files[first_name]['kind'] == 'new':
        jpe = jp_ent[first_name]
        jp0 = blob(jp, jpe)
        if args.disc != 1 or files[first_name]['data'][SPLASH_JP0:SPLASH_JP0 + len(jp0)] != jp0:
            raise SystemExit('unexpected change to the first-read program')
        files[first_name] = {'kind': 'same', 'lba': jpe[0], 'size': jpe[1], 'splash_dropped': True}

    # ---- occupancy: system area, directories, path tables and unchanged files stay
    used = bytearray(track_end - 150)
    first_file = min(e[0] for p, e in jp_ent.items() if not e[2] and e[0] + 150 < track_end)
    for i in range(first_file):
        used[i] = 1
    for d in jp_dirs:
        for i in range(sectors(d['size'])):
            used[d['lba'] + i] = 1
    for f in files.values():
        if f['kind'] == 'same':
            for i in range(sectors(f['size'])):
                used[f['lba'] + i] = 1
    pool, run = [], None
    for lba in range(first_file, track_end - 150):
        # Unused sectors: a moved file's old extent, or filler (checked below).
        if not used[lba]:
            if run is None:
                run = [lba, 0]
                pool.append(run)
            run[1] += 1
        else:
            run = None
    # Unreferenced non-zero sectors in track 1 that are not inside a moved file would be
    # lost data; check them.
    moved_home = bytearray(track_end - 150)
    for f in files.values():
        if f['kind'] == 'new' and f['home']:
            for i in range(sectors(f['home'][1])):
                moved_home[f['home'][0] + i] = 1
    for start, count in pool:
        for lba in range(start, start + count):
            if not moved_home[lba] and any(jp.read(lba + 150)):
                raise SystemExit(f'LBA {lba}: unreferenced non-zero sector in track 1')
    pool = [tuple(r) for r in pool]
    pool_total = sum(c for _, c in pool)

    # ---- place changed/new files: largest first; home, best fit, else appended
    appended = 0
    order = sorted((p for p, f in files.items() if f['kind'] == 'new'), key=lambda p: -len(files[p]['data']))
    for path in order:
        f = files[path]
        need = sectors(len(f['data']))
        home = f['home']
        slot = None
        if home:
            slot = next((r for r in pool if r[0] <= home[0] and home[0] + need <= r[0] + r[1]), None)
            where = home[0] if slot else None
        if slot is None:
            slot = min((r for r in pool if r[1] >= need), key=lambda r: r[1], default=None)
            where = slot[0] if slot else None
        if slot is None:
            where = track_end - 150 + appended
            appended += need
            f['place'] = 'appended'
        else:
            pool.remove(slot)
            if slot[0] < where:
                pool.append((slot[0], where - slot[0]))
            if where + need < slot[0] + slot[1]:
                pool.append((where + need, slot[0] + slot[1] - where - need))
            pool.sort()
            f['place'] = 'in place' if home and where == home[0] else 'moved'
        f['lba'] = where
        f['size'] = len(f['data'])
    if appended == 0:
        appended = 1      # keep XTND present for one code path; one zero sector
    extra = appended

    # ---- directories: English records, repointed
    dir_lba = {d['path']: jp_dir_paths[d['path']]['lba'] for d in en_dirs}
    for d in en_dirs:
        if sectors(d['size']) > sectors(jp_dir_paths[d['path']]['size']):
            raise SystemExit(f'directory {d["path"] or "/"} grew past its Japanese extent')
    replacements = {}
    for d in en_dirs:
        data = bytearray(d['data'])
        parent = d['path'].rstrip('/').rpartition('/')[0]
        parent = parent + '/' if parent else ''
        for off, rec in records(data):
            name = rec[33:33 + rec[32]]
            if name == b'\0':
                put_both32(data, off + 2, dir_lba[d['path']])
                continue
            if name == b'\1':
                put_both32(data, off + 2, dir_lba[parent if d['path'] else ''])
                continue
            full = d['path'] + name.decode('ascii').split(';')[0]
            if rec[25] & 2:
                put_both32(data, off + 2, dir_lba[full + '/'])
                continue
            f = files[full]
            if f['kind'] == 'cdda':
                jpe = jp_ent[full]
                put_both32(data, off + 2, jpe[0] + extra)
                put_both32(data, off + 10, jpe[1])
            else:
                put_both32(data, off + 2, f['lba'])
                put_both32(data, off + 10, f['size'])
        jd = jp_dir_paths[d['path']]
        padded = bytes(data).ljust(sectors(jd['size']) * SECTOR, b'\0')
        if len(d['data']) != jd['size']:
            raise SystemExit(f'directory {d["path"] or "/"} size changed; parent records keep the Japanese size')
        for i in range(sectors(jd['size'])):
            sec = padded[i * SECTOR:(i + 1) * SECTOR]
            if sec != jp.read(jd['lba'] + i + 150):
                replacements[jd['lba'] + i + 150] = sec
    # PVD: volume space size grows; root record keeps the Japanese extent.
    pvd = bytearray(jp_pvd)
    put_both32(pvd, 80, struct.unpack_from('<I', jp_pvd, 80)[0] + extra)
    replacements[166] = bytes(pvd)

    # ---- file data
    for path, f in files.items():
        if f['kind'] != 'new':
            continue
        padded = f['data'].ljust(sectors(f['size']) * SECTOR, b'\0')
        for i in range(sectors(f['size'])):
            replacements[f['lba'] + i + 150] = padded[i * SECTOR:(i + 1) * SECTOR]
    # appended sectors with no file stay zero; only replaced ones are stored.

    # ---- runtime + base pack
    elf = args.out / 'runtime.elf'
    if args.disc == 1:
        # the fan map-variant hook in FDATA.BIN needs the splash's flag byte
        src, runtime = GAME / 'runtime/boot_flag.c', 'games/grandia/runtime/boot_flag.c (sets 0x06000D70 = 1)'
    else:
        src, runtime = ROOT / 'sdk/examples/translation.c', 'sdk/examples/translation.c (no hooks)'
    subprocess.run([*trans, 'compile', str(src), '-o', str(elf)], check=True)
    base = args.out / 'base.lang'
    subprocess.run([*trans, 'pack', '--elf', str(elf), '--image', str(args.image), '--target', str(target_path),
                    '-o', str(base)], check=True)
    xdisc = ExtendedDisc(jp, extra)
    pack = combine_replacements(base.read_bytes(), replacements, xdisc)
    version, sections = parse_pack(pack)
    sections[b'XTND'] = struct.pack('<I', extra)
    pack = serialize_pack(sections, version=2)
    out = args.out / f'grandia-disc{args.disc}.lang'
    out.write_bytes(pack)
    subprocess.run([*trans, 'check', str(out), str(args.image)], check=True)
    placed = {p: {'place': f['place'], 'fad': f['lba'] + 150, 'sectors': sectors(f['size']), 'size': f['size'],
                  'sha256': hashlib.sha256(f['data']).hexdigest()} for p, f in files.items() if f['kind'] == 'new'}
    runs = len(parse_runs(sections[b'FMAP']))
    audit = {'pack': out.name, 'pack_sha256': hashlib.sha256(pack).hexdigest(), 'pack_size': len(pack),
             'target': target, 'english_source': str(args.english), 'english_sha256': EN_SHA256[args.disc],
             'english_hash_checked': not args.skip_en_hash, 'runtime': runtime,
             'splash_dropped': args.disc == 1,
             'xtnd_sectors': extra, 'xtnd_start_fad': track_end, 'replaced_sectors': len(replacements),
             'fmap_runs': runs, 'pool_sectors': pool_total, 'pool_left': sum(c for _, c in pool),
             'unchanged_files': sum(1 for f in files.values() if f['kind'] == 'same'),
             'changed_files': len(placed), 'files': placed,
             'route': 'SD image (FMAP v2 + XTND); needs firmware with XTND support; not for physical discs',
             'verified': 'tools/trans check only; emulator and hardware status recorded separately'}
    (args.out / 'audit.json').write_text(json.dumps(audit, indent=1) + '\n')
    print(f'{out}: {len(pack)} bytes, SHA-256 {audit["pack_sha256"]}; {len(placed)} files placed '
          f'({sum(1 for v in placed.values() if v["place"] == "appended")} appended), {extra} XTND sectors, {runs} runs')


def parse_runs(payload):
    count = struct.unpack_from('<I', payload)[0]
    return [struct.unpack_from('<IIIII', payload, 4 + i * 20) for i in range(count)]


if __name__ == '__main__':
    main()
