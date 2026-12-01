#!/usr/bin/env python3
"""Upgrade movie code while retaining the RVW1 dialogue renderer and text edits."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
from eng_fmap import parse_pack, serialize_pack, combine_replacements
from saturn_disc import Disc
from build_spacing import HOOK, ORIGINAL, PACK_MARKER, install_renderer, replacement_sectors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError('Output already exists')
    source = args.source.read_bytes()
    version, sections = parse_pack(source)
    spacing_marker = sections.get(b'RVWF')
    if spacing_marker not in (PACK_MARKER, b'GS-9018 V1.007 RVW2'):
        raise ValueError('Expected the matching RVW1 spacing renderer')
    original_sectors = replacement_sectors(source)
    with Disc(args.image) as disc, tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        temp = Path(temp)
        _, first_fad, _ = disc.first()
        load = struct.unpack_from('>I', disc.ip, 0xf0)[0]
        hook_offset = HOOK - load
        hook_fad, pos = first_fad + hook_offset // 2048, hook_offset % 2048
        hook_sector = bytearray(original_sectors[hook_fad])
        if hook_sector[pos:pos + 8] != bytes.fromhex('d001402b00090009'):
            raise ValueError('Unexpected existing text hook')
        old_entry = struct.unpack_from('>I', hook_sector, pos + 8)[0]
        base, size = struct.unpack_from('<II', sections[b'BLOB'])
        if not base <= old_entry < base + size:
            raise ValueError('Existing text hook points outside the source runtime')
        hook_sector[pos:pos + len(ORIGINAL)] = ORIGINAL
        del sections[b'RVWF']
        # Reset just this hook before recompiling its code at the new address.
        intermediate = combine_replacements(serialize_pack(sections, version),
                                            {hook_fad: bytes(hook_sector)}, disc)
        stripped, upgraded = temp / 'source.lang', temp / 'upgraded.lang'
        stripped.write_bytes(intermediate)
        subprocess.run(['node', str(ROOT / 'games/rayearth/tools/upgrade_movie_runtime.js'),
                        str(stripped), str(args.runtime), str(upgraded)], check=True)
        result, renderer = install_renderer(upgraded.read_bytes(), disc, temp)
        if spacing_marker != PACK_MARKER:
            final_version, marked_sections = parse_pack(result)
            marked_sections[b'RVWF'] = spacing_marker
            result = serialize_pack(marked_sections, final_version)
        final_sectors = replacement_sectors(result)
        if set(final_sectors) != set(original_sectors):
            raise ValueError('Replacement sector set changed')
        for fad, expected in original_sectors.items():
            actual = final_sectors[fad]
            if fad == hook_fad:
                if actual[:pos + 8] != expected[:pos + 8] or actual[pos + 12:] != expected[pos + 12:]:
                    raise ValueError('Changes outside text hook address')
            elif actual != expected:
                raise ValueError(f'Text/graphics replacement sector {fad} changed')
        _, final_sections = parse_pack(result)
        for tag, data in sections.items():
            if tag not in (b'BLOB', b'PTCH', b'EDIT', b'FMAP') and final_sections[tag] != data:
                raise ValueError(f'Opaque section {tag!r} changed')
        candidate = temp / 'candidate.lang'
        candidate.write_bytes(result)
        subprocess.run([sys.executable, str(ROOT / 'tools/trans'), 'check',
                        str(candidate), str(args.image)], check=True)
        audit = {'source': str(args.source.resolve()),
                 'sourceSha256': sha256(source).hexdigest(),
                 'outputSha256': sha256(result).hexdigest(),
                 'replacementSectorsPreserved': len(original_sectors),
                 'onlyReplacementChange': 'Four-byte dialogue renderer jump address',
                 'oldTextEntry': old_entry, 'renderer': renderer}
        with args.output.open('xb') as fp:
            fp.write(result)
        args.output.with_suffix('.audit.json').write_text(json.dumps(audit, indent=2) + '\n')
        print(args.output.resolve())
        print('SHA256', audit['outputSha256'])


if __name__ == '__main__':
    main()
