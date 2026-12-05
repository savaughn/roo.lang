#!/usr/bin/env python3
"""Build a physical-disc .lang for Sakura Wars 2: English banks in the BLOB.

A real disc cannot have sectors replaced, so this pack has no FMAP. The rows
files are rebuilt into banks exactly as build_sd.py does (same builder, same
font), linked into the runtime in runtime/disc.c, and the runtime swaps a bank
in after the game's own read of the Japanese file (see that file for the hook
and the reload handling). The pack is marked with `DISC`; it also loads on an
SD image of the same disc, where it works the same way.

SAKURA.BIN decides the pressing: Rev A (V1.004) and the first pressing (V1.002)
hold the same code at shifted addresses (REVISIONS). The runtime is compiled
with the site addresses of the executable on the given disc, and a pack matches
only that disc, so each pressing needs its own target file (--target) and pack.

Fails closed before packing on: disc identity, SAKURA.BIN hash, the bytes at
every site the runtime checks, the copier image in every program that reloads
SAKURA.BIN, a bank that would not fit the game's read buffer, a bank whose
file is not in the game's name table, and the 8 MiB BLOB limit. Then runs
`tools/trans check` and writes audit.json.

--disc picks target-disc{N}.json. --all-discs IMAGE2 IMAGE3 also carries the
banks of the other two discs (rows are assigned to the disc that has their
file); the pack still matches only the disc given by --image/--disc, because
MTCH holds one IP CRC.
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
from executable_sdk import fingerprint  # noqa: E402
from saturn_disc import Disc  # noqa: E402
import build_bank  # noqa: E402

HERE = Path(__file__).resolve().parent
RUNTIME = HERE.parent / 'runtime/disc.c'
BASE = 0x06005000
COPIER_SIZE = 214
COPIER_SHA256 = '46b82096b6becfafc0fcddfc2aefc8363adefd0fcad3c62deda7a4d161d6bd78'
NAME_COUNT = 108
# SAKURA.BIN SHA-256 -> where the sites the runtime uses are in that executable.
# Rev A was traced (research/realdisc/README.md). The first pressing was found by
# comparing the two files: the same code and data, shifted by a few bytes in
# places; every site below is checked byte for byte before a pack is built.
REVISIONS = {
    'd99677c92a7f757f7f07a8168ce18ca2e3512c7e5a633ddea52879fa81343b0f': {
        'name': 'Rev A (V1.004)', 'copier': 0x06075170, 'reader': 0x06008558, 'call_site': 0x060298A4,
        'buffer_lit': 0x060298D8, 'table_lit': 0x060298DC, 'reader_lit': 0x060298E0,
        'name_table': 0x0607C8F4, 'first_name': 0x060297C8},
    'b08ba96f9f3b0a4ff573468da51e8800e0d1e70502d53b45d0ea1f1f91000396': {
        'name': 'first pressing (V1.002)', 'copier': 0x06075180, 'reader': 0x06008558, 'call_site': 0x0602989C,
        'buffer_lit': 0x060298D0, 'table_lit': 0x060298D4, 'reader_lit': 0x060298D8,
        'name_table': 0x0607C904, 'first_name': 0x060297C0},
}
REV_A = 'd99677c92a7f757f7f07a8168ce18ca2e3512c7e5a633ddea52879fa81343b0f'
BUFFER, BUFFER_END = 0x060C0000, 0x06100000
# The game's own largest read into the buffer is 127 sectors; stay inside it.
BANK_LIMIT = 127 * 2048
BLOB_LIMIT = 0x800000


def sites(rev):
    """(address, bytes): the same sites runtime/disc.c compares before it patches."""
    return [
        (rev['reader'], '2f862f962fa62fb62fe64f22'),
        (rev['call_site'], 'd50cd90d6a834a083aac61a3319cd00b400b5411'),
        (rev['buffer_lit'], '%08x' % BUFFER),
        (rev['table_lit'], '%08x' % rev['name_table']),
        (rev['reader_lit'], '%08x' % rev['reader']),
        (rev['name_table'] + 4, '%08x' % rev['first_name']),
        (rev['first_name'], '534b303130312e42494e00'),
        # the copier: entry literals and the two tails the patch rewrites
        (rev['copier'] + 0x2C, '06003852'),
        (rev['copier'] + 0x4E, '472b0009b0170009b0220009b02a0009df1a472b0009'),
    ]


def at(image, address, size):
    return image[address - BASE:address - BASE + size]


def name_table(sakura, rev):
    names = []
    for i in range(NAME_COUNT):
        pointer = struct.unpack_from('>I', sakura, rev['name_table'] - BASE + 8 * i + 4)[0]
        raw = sakura[pointer - BASE:pointer - BASE + 12]
        names.append(raw[:raw.index(0)].decode('ascii'))
    return names


def check_programs(disc, copier):
    """Every program that can read SAKURA.BIN back must carry the copier image
    once, long aligned, or the bank hook would be lost after it runs."""
    found = []
    for path, fad, size in disc.files():
        if fad - 150 >= disc.sector_count or not path.upper().endswith(('.BIN', '.SLG')) or size > 0xC0000:
            continue
        data = disc.file_bytes(fad, size)
        hits = [i for i in range(0, len(data) - COPIER_SIZE + 1, 4) if data[i:i + COPIER_SIZE] == copier]
        loads_sakura = b'SAKURA.BIN\0' in data
        if loads_sakura and (len(hits) != 1 or data.count(copier) != 1):
            raise SystemExit(f'{path}: names SAKURA.BIN but has {data.count(copier)} copier images '
                             f'({len(hits)} long aligned); the reload hook would not survive it')
        if hits:
            found.append({'file': path, 'size': size, 'copier_offset': hits[0], 'loads_sakura': loads_sakura})
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--image', type=Path, required=True, help='the disc the pack is for')
    ap.add_argument('--rows', type=Path, action='append', required=True)
    ap.add_argument('--out', type=Path, required=True, help='new output directory')
    ap.add_argument('--disc', type=int, default=1, help='disc number (picks target-discN.json and the output name)')
    ap.add_argument('--target', type=Path, help='override the disc target file')
    ap.add_argument('--all-discs', type=Path, nargs='+', default=[], metavar='IMAGE',
                    help='other discs of the set whose banks are carried too')
    ap.add_argument('--font', default=build_bank.DEFAULT_FONT)
    ap.add_argument('--font-size', type=int, default=10)
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit(f'{args.out} exists; choose a new output path')
    if not os.environ.get('CROSS_COMPILE'):
        raise SystemExit('set CROSS_COMPILE to the sh-elf- toolchain prefix')
    if args.target is None:
        args.target = HERE.parent / f'target-disc{args.disc}.json'
    target = json.loads(args.target.read_text())
    render = build_bank.make_renderer(args.font, args.font_size)
    batches = [(path, json.loads(path.read_text())) for path in args.rows]
    pending = {batch['file']: (path, batch) for path, batch in batches}
    if len(pending) != len(batches):
        raise SystemExit('two rows files name the same bank')
    banks, programs, copier, names, sakura_sha, rev = [], {}, None, None, None, None
    for number, image in enumerate([args.image, *args.all_discs]):
        with Disc(image) as disc:
            print_id = fingerprint(disc)
            if number == 0 and print_id != target:
                raise SystemExit('disc does not match the recorded target')
            first = print_id['first_read']
            sakura = disc.file_bytes(first['fad'], first['size'])
            this_sha = hashlib.sha256(sakura).hexdigest()
            if this_sha not in REVISIONS or first['load_address'] != BASE:
                raise SystemExit(f'{image}: SAKURA.BIN is not an executable this runtime has addresses for')
            if sakura_sha not in (None, this_sha):
                raise SystemExit(f'{image}: not the same pressing as {args.image}; one runtime fits one executable')
            sakura_sha, rev = this_sha, REVISIONS[this_sha]
            for address, expected in sites(rev):
                if at(sakura, address, len(expected) // 2).hex() != expected:
                    raise SystemExit(f'{image}: bytes at {address:#010x} differ from the traced executable')
            copier = at(sakura, rev['copier'], COPIER_SIZE)
            if hashlib.sha256(copier).hexdigest() != COPIER_SHA256:
                raise SystemExit(f'{image}: the program copier differs from the traced one')
            names = name_table(sakura, rev)
            programs[str(image)] = check_programs(disc, copier)
            files = {p: (f, s) for p, f, s in disc.files() if f - 150 < disc.sector_count}
            for file in sorted(pending):
                if file not in files:
                    continue
                rows_path, batch = pending.pop(file)
                name = file.split('/')[-1]
                if name not in names:
                    raise SystemExit(f'{file}: not in the game\'s bank name table, so nothing would load it')
                if any(b['name'] == name for b in banks):
                    raise SystemExit(f'{name}: carried twice')
                fad, size = files[file]
                original = disc.file_bytes(fad, size)
                new, audit = build_bank.rebuild_bank(original, batch, render, False)
                if len(new) > BANK_LIMIT:
                    raise SystemExit(f'{file}: {len(new)} bytes; the read buffer at {BUFFER:#x} is only known '
                                     f'to take {BANK_LIMIT}')
                if len(original) < 24:
                    raise SystemExit(f'{file}: original shorter than its header')
                sum_longs = min(len(original) // 4, 512)
                audit.update({'rows': str(rows_path), 'rows_sha256': hashlib.sha256(rows_path.read_bytes()).hexdigest(),
                              'disc_image': str(image), 'buffer_end': f'{BUFFER + len(new):#010x}'})
                banks.append({'name': name, 'new': new, 'audit': audit,
                              'head': struct.unpack_from('>6I', original),
                              'sum_longs': sum_longs,
                              'sum': sum(struct.unpack_from(f'>{sum_longs}I', original)) & 0xFFFFFFFF})
                print(f'{file}: {audit["translated"]} English, {audit["left_japanese"]} Japanese, '
                      f'{audit["font_cells"]} cells, {len(new)} bytes (original {size})')
    if pending:
        raise SystemExit('no given disc has: ' + ', '.join(sorted(pending)))
    banks.sort(key=lambda b: b['name'])
    args.out.mkdir(parents=True)
    (args.out / 'copier.bin').write_bytes(copier)
    lines = ['/* Generated by games/sakura-wars-2/tools/build_disc.py. */',
             ' .section .rodata', ' .align 2',
             ' .global _sw2_bank_count', '_sw2_bank_count: .long %d' % len(banks),
             ' .global _sw2_copier', '_sw2_copier: .incbin "%s"' % (args.out / 'copier.bin').resolve(),
             ' .align 2', ' .global _sw2_banks', '_sw2_banks:']
    for i, bank in enumerate(banks):
        lines.append(' .ascii "%s"' % (bank['name'] + '\\0' * (12 - len(bank['name']))))
        lines.append(' .long sw2_bank_%d, %d' % (i, len(bank['new'])))
        lines.append(' .long ' + ', '.join('0x%08x' % w for w in bank['head']))
        lines.append(' .long %d, 0x%08x' % (bank['sum_longs'], bank['sum']))
    for i, bank in enumerate(banks):
        path = args.out / bank['name']
        path.write_bytes(bank['new'])
        lines += [' .align 2', 'sw2_bank_%d: .incbin "%s"' % (i, path.resolve())]
    lines.append(' .align 2')
    table = args.out / 'banks.S'
    table.write_text('\n'.join(lines) + '\n')
    trans = [sys.executable, str(ROOT / 'tools/trans')]
    elf = args.out / 'runtime.elf'
    source = RUNTIME
    if sakura_sha != REV_A:
        # The same runtime with this executable's addresses; Rev A's are its defaults.
        source = args.out / 'runtime.c'
        defines = [('SW2_COPIER_SRC', 'copier'), ('SW2_READER', 'reader'), ('SW2_CALL_SITE', 'call_site'),
                   ('SW2_BUFFER_LIT', 'buffer_lit'), ('SW2_TABLE_LIT', 'table_lit'), ('SW2_READER_LIT', 'reader_lit'),
                   ('SW2_NAME_TABLE', 'name_table'), ('SW2_FIRST_NAME', 'first_name')]
        source.write_text(f'/* Generated by games/sakura-wars-2/tools/build_disc.py: {rev["name"]}. */\n'
                          + ''.join(f'#define {macro} {rev[key]:#010x}u\n' for macro, key in defines)
                          + f'#include "{RUNTIME.resolve()}"\n')
    subprocess.run([*trans, 'compile', str(source), str(table), '-o', str(elf)], check=True)
    blob_size = json.loads(elf.with_suffix('.build.json').read_text())['blob_size']
    if blob_size > BLOB_LIMIT:
        raise SystemExit(f'BLOB is {blob_size} bytes; the firmware limit is {BLOB_LIMIT}')
    out = args.out / f'sakura-wars-2-disc{args.disc}-realdisc.lang'
    subprocess.run([*trans, 'pack', '--elf', str(elf), '--image', str(args.image), '--target', str(args.target),
                    '--physical-disc', '-o', str(out)], check=True)
    subprocess.run([*trans, 'check', str(out), str(args.image)], check=True)
    pack = out.read_bytes()
    audit = {'pack': out.name, 'pack_sha256': hashlib.sha256(pack).hexdigest(), 'pack_size': len(pack),
             'blob_size': blob_size, 'blob_limit': BLOB_LIMIT, 'blob_free': BLOB_LIMIT - blob_size,
             'runtime': {'path': str(RUNTIME.relative_to(ROOT)), 'sha256': hashlib.sha256(RUNTIME.read_bytes()).hexdigest()},
             'target': target, 'sakura_sha256': sakura_sha, 'pressing': rev['name'],
             'site_addresses': {key: f'{value:#010x}' for key, value in rev.items() if key != 'name'},
             'copier_sha256': hashlib.sha256(copier).hexdigest(),
             'sites_checked': [f'{a:#010x}' for a, _ in sites(rev)],
             'programs_with_copier': programs,
             'font': {'path': args.font, 'size': args.font_size,
                      'sha256': hashlib.sha256(Path(args.font).read_bytes()).hexdigest()},
             'bank_bytes': sum(len(b['new']) for b in banks),
             'largest_bank': max(len(b['new']) for b in banks), 'bank_limit': BANK_LIMIT,
             'banks': [b['audit'] for b in banks],
             'route': 'physical disc (DISC, BLOB only, no sector replacement); also loads on an SD image',
             'verified': 'tools/trans check only; emulator and hardware status recorded separately'}
    (args.out / 'audit.json').write_text(json.dumps(audit, indent=1) + '\n')
    print(f'{out} SHA-256 {audit["pack_sha256"]}, {len(banks)} banks, BLOB {blob_size} of {BLOB_LIMIT} bytes')


if __name__ == '__main__':
    main()
