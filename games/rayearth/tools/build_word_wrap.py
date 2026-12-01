#!/usr/bin/env python3
"""Build the RVW2 word-wrapping variant of a reviewed Rayearth text pack."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import multiprocessing
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
from eng_fmap import combine_replacements, parse_pack, serialize_pack, _decode_fmap_runs
from saturn_disc import Disc
from text_rebuild import rebuild


SOURCES = []


def compile_file(job):
    source_index, name, fad, size, original, baseline_pack, upgraded_pack = job
    source = SOURCES[source_index]
    baseline, _ = rebuild(original, source, name, proportional=True,
                          reflow=True, word_wrap=False)
    if baseline != baseline_pack[:size]:
        raise ValueError(f'{name}: saved project does not reproduce baseline RVW1 sectors')
    if baseline != upgraded_pack[:size]:
        raise ValueError(f'{name}: runtime-upgraded pack changed this message file')
    fresh, audit = rebuild(original, source, name, proportional=True,
                           reflow=True, word_wrap=True)
    glyph_end = struct.unpack_from('>I', original, 8)[0]
    if len(fresh) != len(original) or fresh[glyph_end:] != original[glyph_end:]:
        raise ValueError(f'{name}: wrapped rebuild changed the file size or file tail')
    return name, fad, size, upgraded_pack, fresh, audit


def decoded_sectors(sections):
    return {fad + i: data[i * 2048:(i + 1) * 2048]
            for fad, count, _, data in _decode_fmap_runs(sections[b'FMAP'])
            for i in range(count)}


def main():
    global SOURCES
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('image', 'base', 'project', 'out'):
        ap.add_argument('--' + name, type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    destination = args.out / 'Rayearth-word-wrap.lang'
    audit_path = args.out / 'audit.json'
    if destination.exists() or audit_path.exists():
        raise ValueError('Choose a fresh output directory')

    base_pack = args.base.read_bytes()
    _, base_sections = parse_pack(base_pack)
    marker = b'GS-9018 V1.007 RVW1'
    if base_sections.get(b'RVWF') != marker:
        raise ValueError('Expected the matching RVW1 dialogue-reflow base pack')
    runtime_pack_path = args.out / 'runtime' / 'runtime-spaces.lang'
    if not runtime_pack_path.is_file():
        raise ValueError(f'Missing upgraded runtime pack: {runtime_pack_path}')
    upgraded_pack = runtime_pack_path.read_bytes()
    _, upgraded_sections = parse_pack(upgraded_pack)
    if upgraded_sections.get(b'RVWF') != marker:
        raise ValueError('Expected the upgraded pack to retain its RVW1 marker before font conversion')
    if b'FMAP' not in base_sections or b'FMAP' not in upgraded_sections:
        raise ValueError('Both source packs must contain FMAP replacements')

    project_bytes = args.project.read_bytes()
    project = json.loads(project_bytes)
    SOURCES = project['textSources']
    base_sectors = decoded_sectors(base_sections)
    upgraded_sectors = decoded_sectors(upgraded_sections)
    if set(upgraded_sectors) != set(base_sectors):
        raise ValueError('Runtime upgrade changed the replacement sector set')
    patches, audits, seen, changed_files = {}, [], set(), set()
    with Disc(args.image) as disc:
        if disc.identity()[0].decode('ascii').split() != ['GS-9018', 'V1.007']:
            raise ValueError('Wrong disc revision')
        files = {name.upper(): (fad, size) for name, fad, size in disc.files()}
        jobs = []
        for source_index, source in enumerate(SOURCES):
            if source['identity'].split() != ['GS-9018', 'V1.007']:
                raise ValueError('Project text belongs to another disc revision')
            names = sorted({row['file'] for row in source['rows']
                            if row.get('text', '').strip()})
            for name in names:
                if name in seen:
                    raise ValueError(f'Duplicate text file: {name}')
                seen.add(name)
                fad, size = files[name]
                original = disc.file_bytes(fad, size)
                count = (size + 2047) // 2048
                base_file = b''.join(base_sectors.get(at, disc.read(at))
                                     for at in range(fad, fad + count))
                upgraded_file = b''.join(upgraded_sectors.get(at, disc.read(at))
                                         for at in range(fad, fad + count))
                jobs.append((source_index, name, fad, size, original,
                             base_file, upgraded_file))

        with ProcessPoolExecutor(max_workers=4,
                                 mp_context=multiprocessing.get_context('fork')) as pool:
            for index, (name, fad, size, old_file, fresh, audit) in enumerate(
                    pool.map(compile_file, jobs), 1):
                audits.append(audit)
                if fresh != old_file[:size]:
                    changed_files.add(name)
                    for offset in range(0, size, 2048):
                        chunk = fresh[offset:offset + 2048]
                        sector = old_file[offset:offset + 2048]
                        replacement = chunk + sector[len(chunk):]
                        at = fad + offset // 2048
                        if replacement != sector:
                            patches[at] = replacement
                print(f'{index} {name}: {audit["usedBytes"]}/{audit["budgetBytes"]} bytes, '
                      f'{audit["glyphs"]} glyphs', flush=True)

        sections = dict(upgraded_sections)
        sections[b'RVWF'] = b'GS-9018 V1.007 RVW2'
        marked = serialize_pack(sections, 2)
        output = combine_replacements(marked, patches, disc)

    _, final_sections = parse_pack(output)
    if final_sections.get(b'RVWF') != b'GS-9018 V1.007 RVW2':
        raise ValueError('Output does not carry the RVW2 marker')
    for tag, value in upgraded_sections.items():
        expected = b'GS-9018 V1.007 RVW2' if tag == b'RVWF' else value
        if tag != b'FMAP' and final_sections.get(tag) != expected:
            raise ValueError(f'Unexpected upgraded pack section change: {tag!r}')
    final_sectors = decoded_sectors(final_sections)
    if set(final_sectors) != set(upgraded_sectors):
        raise ValueError('Replacement sector set changed')
    if any(final_sectors[at] != data for at, data in upgraded_sectors.items()
           if at not in patches):
        raise ValueError('An unpatched replacement sector changed')

    result = {
        'base': str(args.base.resolve()),
        'baseSha256': sha256(base_pack).hexdigest(),
        'runtimeUpgradedPack': str(runtime_pack_path.resolve()),
        'runtimeUpgradedSha256': sha256(upgraded_pack).hexdigest(),
        'project': str(args.project.resolve()),
        'projectSha256': sha256(project_bytes).hexdigest(),
        'outputSha256': sha256(output).hexdigest(),
        'verifiedFiles': len(seen),
        'changedFiles': len(changed_files),
        'changedSectors': len(patches),
        'preservedSections': [tag.decode('ascii') for tag, value in upgraded_sections.items()
                              if tag not in (b'FMAP', b'RVWF')],
        'markerTransition': {'from': marker.decode('ascii'),
                             'to': final_sections[b'RVWF'].decode('ascii')},
        'marker': final_sections[b'RVWF'].decode('ascii'),
        'files': audits,
        'gameplayTested': False,
    }
    destination.write_bytes(output)
    audit_path.write_text(json.dumps(result, indent=2) + '\n')
    print(destination.resolve())
    print('SHA256', result['outputSha256'])


if __name__ == '__main__':
    main()
