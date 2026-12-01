#!/usr/bin/env python3
"""Rebuild RVW1 English paragraphs, verifying the saved text against the pack."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import multiprocessing
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
from eng_fmap import combine_replacements, parse_pack, _decode_fmap_runs
from saturn_disc import Disc
from text_rebuild import rebuild


SOURCES = []


def compile_file(job):
    source_index, name, fad, size, original, packed = job
    source = SOURCES[source_index]
    baseline, _ = rebuild(original, source, name, proportional=True, reflow=False)
    if baseline != packed[:size]:
        raise ValueError(f'{name}: saved project differs from base pack')
    fresh, audit = rebuild(original, source, name, proportional=True)
    return name, fad, size, packed, fresh if fresh != baseline else None, audit


def main():
    global SOURCES
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('image', 'base', 'project', 'out'):
        ap.add_argument('--' + name, type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    destination = args.out / 'Rayearth-dialogue-reflow.lang'
    if destination.exists():
        raise ValueError('Choose a fresh output directory')
    pack = args.base.read_bytes()
    _, sections = parse_pack(pack)
    if sections.get(b'RVWF') != b'GS-9018 V1.007 RVW1':
        raise ValueError('Expected the GS-9018 V1.007 RVW1 renderer')
    project = json.loads(args.project.read_bytes())
    SOURCES = project['textSources']
    sectors = {fad + i: data[i * 2048:(i + 1) * 2048]
               for fad, count, _, data in _decode_fmap_runs(sections[b'FMAP'])
               for i in range(count)}
    patches, audits, seen = {}, [], set()
    with Disc(args.image) as disc:
        if disc.identity()[0].decode().split() != ['GS-9018', 'V1.007']:
            raise ValueError('Wrong disc revision')
        files = {name.upper(): (fad, size) for name, fad, size in disc.files()}
        jobs = []
        for source_index, source in enumerate(SOURCES):
            for name in sorted({r['file'] for r in source['rows'] if r.get('text', '').strip()}):
                if name in seen:
                    raise ValueError('Duplicate text file')
                seen.add(name)
                fad, size = files[name]
                original = disc.file_bytes(fad, size)
                packed = b''.join(sectors.get(at, disc.read(at))
                                  for at in range(fad, fad + (size + 2047) // 2048))
                jobs.append((source_index, name, fad, size, original, packed))
        # Independent deterministic file compiles share the immutable source
        # dataset through fork. Results are merged in original filename order.
        with ProcessPoolExecutor(max_workers=4, mp_context=multiprocessing.get_context('fork')) as pool:
            for index, (name, fad, size, packed, fresh, audit) in enumerate(pool.map(compile_file, jobs), 1):
                if fresh is not None:
                    audits.append(audit)
                    for offset in range(0, size, 2048):
                        chunk = fresh[offset:offset + 2048]
                        patches[fad + offset // 2048] = chunk + packed[offset + len(chunk):offset + 2048]
                print(f'{index} {name}: {audit["reflowedBreaks"]} soft breaks', flush=True)
        output = combine_replacements(pack, patches, disc)
    _, updated = parse_pack(output)
    final_sectors = {fad + i: data[i * 2048:(i + 1) * 2048]
                     for fad, count, _, data in _decode_fmap_runs(updated[b'FMAP'])
                     for i in range(count)}
    if set(final_sectors) != set(sectors):
        raise ValueError('Replacement sector set changed')
    if any(final_sectors[fad] != data for fad, data in sectors.items() if fad not in patches):
        raise ValueError('Unrelated replacement sector changed')
    for tag, value in sections.items():
        if tag != b'FMAP' and updated[tag] != value:
            raise ValueError(f'Unexpected change to {tag!r}')
    result = {'base': str(args.base.resolve()), 'baseSha256': sha256(pack).hexdigest(),
              'project': str(args.project.resolve()), 'projectSha256': sha256(args.project.read_bytes()).hexdigest(),
              'outputSha256': sha256(output).hexdigest(), 'verifiedFiles': len(seen),
              'changedFiles': len(audits), 'reflowedBreaks': sum(a['reflowedBreaks'] for a in audits),
              'preservedSections': [tag.decode() for tag in sections if tag != b'FMAP'],
              'files': audits, 'gameplayTested': False}
    destination.write_bytes(output)
    (args.out / 'audit.json').write_text(json.dumps(result, indent=2) + '\n')
    print(destination, result['outputSha256'])


if __name__ == '__main__':
    main()
