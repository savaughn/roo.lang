#!/usr/bin/env python3
"""Read-only static inventory for the two local Riglordsaga 2 Saturn ZIPs.

Extracts only each archive's CUE and Track 1 into the selected build directory;
all disc-file contents are read through tools/saturn_disc.py and only hashes,
metadata, and selected file footprints are written to JSON.
"""
from __future__ import annotations
import argparse
import os
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
from saturn_disc import Disc

REDUMP = Path(os.environ.get('REDUMP_DIR', '/path/to/redump'))
DEFAULT_ZIPS = [
    REDUMP / 'Riglordsaga 2 (Japan) (1M).zip',
    REDUMP / 'Riglordsaga 2 (Japan) (2M).zip',
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fp:
        for block in iter(lambda: fp.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def sha256_disc_file(disc: Disc, fad: int, size: int) -> str:
    h = hashlib.sha256()
    for chunk in disc.chunks(fad, size):
        h.update(chunk)
    return h.hexdigest()


def crc32_disc_file(disc: Disc, fad: int, size: int) -> str:
    import zlib
    value = 0
    for chunk in disc.chunks(fad, size):
        value = zlib.crc32(chunk, value)
    return f'{value & 0xffffffff:08x}'


def extract_minimum(zip_path: Path, work_root: Path) -> tuple[Path, list[dict]]:
    folder = work_root / zip_path.stem
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        candidates = archive.infolist()
        cue_items = [item for item in candidates if item.filename.lower().endswith('.cue')]
        track_items = [item for item in candidates if re.search(r'\(track\s*1\)\.bin$', item.filename, re.I)]
        if len(cue_items) != 1 or len(track_items) != 1:
            raise ValueError(f'Expected one CUE and one Track 1 in {zip_path}')
        for item in (cue_items[0], track_items[0]):
            target = folder / Path(item.filename).name
            if not target.resolve().is_relative_to(folder.resolve()):
                raise ValueError('Archive member path escapes extraction directory')
            with archive.open(item) as src, target.open('wb') as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
    return folder / Path(cue_items[0].filename).name, [
        {'name': item.filename, 'uncompressed_size': item.file_size, 'compressed_size': item.compress_size}
        for item in candidates
    ]


def inspect(zip_path: Path, work_root: Path) -> dict:
    cue_path, members = extract_minimum(zip_path, work_root)
    track_path = next(cue_path.parent.glob('*(Track 1).bin'))
    with Disc(cue_path) as disc:
        ident, ip_crc = disc.identity()
        rows = []
        selected = {}
        wanted = {'RIG2INIT.DAT', '1_RIG2.BIN'}
        first_name, first_fad, first_size = disc.first()
        for name, fad, size in disc.files():
            in_track = fad >= 150 and fad - 150 + (size + 2047) // 2048 <= disc.sector_count
            row = {'name': name, 'fad': fad, 'size': size,
                   'sha256': sha256_disc_file(disc, fad, size) if in_track else None}
            if not in_track:
                row['hash_unavailable'] = 'ISO extent falls outside extracted Track 1; other tracks were intentionally not extracted.'
            rows.append(row)
            leaf = name.rsplit('/', 1)[-1].upper()
            if leaf in wanted or leaf.endswith('.MAP'):
                selected[name] = {'fad': fad, 'size': size, 'sha256': row['sha256']}
        map_rows = [row for row in rows if row['name'].rsplit('/', 1)[-1].upper().endswith('.MAP')]
        selected['_MAP_AGGREGATE'] = {'file_count': len(map_rows),
            'total_bytes': sum(row['size'] for row in map_rows),
            'hashed_bytes': sum(row['size'] for row in map_rows if row['sha256'] is not None),
            'all_hashes_available': all(row['sha256'] is not None for row in map_rows)}
        ip = disc.ip
        result = {
            'source_zip': str(zip_path),
            'source_zip_size': zip_path.stat().st_size,
            'source_zip_sha256': sha256_file(zip_path),
            'archive_members': members,
            'extracted': {'cue': cue_path.name, 'track1': track_path.name,
                          'track1_size': track_path.stat().st_size,
                          'track1_sha256': sha256_file(track_path)},
            'ip': {
                'product_version_raw': ident.decode('ascii', 'replace'),
                'product_version': ident.decode('ascii', 'replace').strip(),
                'ip_crc32_fads_150_165': f'{ip_crc:08x}',
                'initial_program_size': int.from_bytes(ip[0xe0:0xe4], 'big'),
                'load_address': f'0x{int.from_bytes(ip[0xf0:0xf4], "big"):08x}',
            },
            'first_iso_file': {'name': first_name, 'fad': first_fad, 'size': first_size,
                               'sha256': sha256_disc_file(disc, first_fad, first_size)},
            'selected_file_footprint': selected,
            'iso_files': rows,
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--zip', action='append', type=Path, dest='zips', help='source ZIP (repeat twice)')
    parser.add_argument('--work-dir', type=Path, default=ROOT / 'build/riglord-saga-2',
                        help='temporary extraction root (default: build/riglord-saga-2)')
    parser.add_argument('--output', type=Path, default=ROOT / 'games/riglord-saga-2/research/static-inventory.json')
    args = parser.parse_args()
    sources = args.zips or DEFAULT_ZIPS
    args.work_dir.mkdir(parents=True, exist_ok=True)
    records = [inspect(path.resolve(), args.work_dir.resolve()) for path in sources]
    logical = []
    if len(records) == 2:
        a, b = records
        by_name_a = {r['name']: (r['size'], r['sha256']) for r in a['iso_files']}
        by_name_b = {r['name']: (r['size'], r['sha256']) for r in b['iso_files']}
        logical = [{'name': name, 'same_size_and_sha256': (None if (by_name_a.get(name, (None, None))[1] is None or by_name_b.get(name, (None, None))[1] is None) else by_name_a[name] == by_name_b[name]),
                    '1M': dict(zip(('size', 'sha256'), by_name_a[name])) if name in by_name_a else None,
                    '2M': dict(zip(('size', 'sha256'), by_name_b[name])) if name in by_name_b else None}
                   for name in sorted(set(by_name_a) | set(by_name_b))]
    output = {'scope': 'Static read-only logical ISO inventory; no executable disassembly or emulation.',
              'method': 'Extracted only CUE and Track 1 from each source ZIP; Disc API reads ISO sectors. ISO extents outside Track 1 are listed but not hashed; no disc payload copied into games/.',
              'sources': records, 'logical_revision_comparison': logical}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2) + '\n', encoding='utf-8')
    print(f'Wrote {args.output}')
    for row in records:
        print(f"{row['ip']['product_version']}: ZIP sha256={row['source_zip_sha256']} files={len(row['iso_files'])}")

if __name__ == '__main__':
    main()
