#!/usr/bin/env python3
"""Read-only local media audit; hashes/metadata only, no payload output."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import sys
import zlib
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'tools'))
from saturn_disc import Disc


def digest(stream):
    h = hashlib.sha256()
    while chunk := stream.read(4 * 1024 * 1024):
        h.update(chunk)
    return h.hexdigest()


def header(ip):
    assert ip.startswith(b'SEGA SEGASATURN ')
    return {k: ip[a:b].decode('ascii').strip() for k, a, b in (
        ('product', 0x20, 0x2a), ('version', 0x2a, 0x30),
        ('date', 0x30, 0x38), ('disc', 0x38, 0x40),
        ('area', 0x40, 0x4a), ('title', 0x60, 0xd0))}


def archives(root):
    result = []
    for p in sorted(root.glob('Sakura Taisen 2*.zip')):
        print(p.name, file=sys.stderr, flush=True)
        row = {'path': str(p), 'members': []}
        with zipfile.ZipFile(p) as z:
            for member in z.infolist():
                m = {'name': member.filename, 'bytes': member.file_size,
                     'zip_crc32': f'{member.CRC:08x}'}
                with z.open(member) as f:
                    m['sha256'] = digest(f)  # also exercises ZIP CRC validation
                if '(Track 1).bin' in member.filename:
                    with z.open(member) as f:
                        raw = f.read(2352 * 16)
                    cooked = b''.join(raw[n:n+2048] for n in range(16, len(raw), 2352))
                    m['ip'] = header(cooked)
                    m['boot_crc32'] = f'{zlib.crc32(cooked):08x}'
                row['members'].append(m)
        result.append(row)
    return result


def selected(root):
    result = []
    for cue in sorted(root.glob('disc*/*.cue')):
        with Disc(cue) as disc:
            files = []
            for name, fad, size in disc.files():
                if fad - 150 + (size + 2047) // 2048 > disc.sector_count:
                    files.append({'path': name, 'fad': fad, 'bytes': size,
                                  'sha256': None, 'note': 'Extent outside data track; audio-track alias, not hashed as ISO payload'})
                    continue
                h = hashlib.sha256()
                for chunk in disc.chunks(fad, size):
                    h.update(chunk)
                files.append({'path': name, 'fad': fad, 'bytes': size, 'sha256': h.hexdigest()})
            groups = collections.defaultdict(lambda: {'count': 0, 'bytes': 0, 'max_bytes': 0})
            for f in files:
                g = groups[Path(f['path']).suffix.upper() or '(none)']
                g['count'] += 1
                g['bytes'] += f['bytes']
                g['max_bytes'] = max(g['max_bytes'], f['bytes'])
            result.append({'cue': str(cue.resolve()), 'ip': header(disc.ip),
                           'boot_crc32': f'{disc.identity()[1]:08x}',
                           'boot_load_address': f'0x{int.from_bytes(disc.ip[0xf0:0xf4], "big"):08x}',
                           'groups': dict(sorted(groups.items())), 'files': files})
    assert len(result) == 3
    maps = [{f['path']: f for f in d['files']} for d in result]
    common_names = set.intersection(*(set(m) for m in maps))
    same = sorted(n for n in common_names if maps[0][n]['sha256'] is not None and len({m[n]['sha256'] for m in maps}) == 1)
    variants = sorted(common_names - set(same))
    unique_content = {}
    for d in result:
        for f in d['files']:
            if f['sha256'] is not None:
                unique_content[f['sha256']] = f['bytes']
    return {'discs': result, 'cross_disc': {
        'identical_all_three_count': len(same),
        'identical_all_three_bytes': sum(maps[0][n]['bytes'] for n in same),
        'identical_all_three_paths': same,
        'same_path_different_content': variants,
        'only_on_disc': [sorted(set(m) - set.union(*(set(o) for o in maps if o is not m))) for m in maps],
        'unique_content_count': len(unique_content),
        'unique_content_bytes': sum(unique_content.values())}}


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode', choices=['archives', 'selected'])
    ap.add_argument('root', type=Path)
    ap.add_argument('output', type=Path)
    args = ap.parse_args()
    data = archives(args.root) if args.mode == 'archives' else selected(args.root)
    args.output.write_text(json.dumps(data, indent=2) + '\n')
