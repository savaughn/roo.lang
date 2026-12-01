#!/usr/bin/env python3
"""Build a dialogue checkpoint from source batches and a matching menu pack."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from assemble_text_translations import assemble
from eng_fmap import combine_replacements
from saturn_disc import Disc
from text_rebuild import rebuild_sources


# These area variants use the same text at every record and line.
# Their speaker/control bytes differ, so only the English rows are shared.
AREA_VARIANTS = {
    'STAGE06/ST060.MSG': ('STAGE06/ST065.MSG', 'STAGE06/ST068.MSG'),
    'STAGE13/ST130.MSG': ('STAGE13/ST133.MSG',),
    'STAGE15/ST150.MSG': ('STAGE15/ST153.MSG',),
    'STAGE26/ST260.MSG': ('STAGE26/ST266.MSG', 'STAGE26/ST268.MSG'),
    'STAGE33/ST330.MSG': ('STAGE33/ST337.MSG', 'STAGE33/ST338.MSG'),
    'STAGE36/ST360.MSG': ('STAGE36/ST368.MSG',),
    'STAGE39/ST390.MSG': tuple(f'STAGE39/ST39{i}.MSG' for i in range(3, 9)),
    'STAGE70/ST700.MSG': ('STAGE70/ST707.MSG',),
}


# These variants split or change a few runs. Their source batches supply
# replacements for those runs and for any adjacent lines that need reflow.
VARIANTS_WITH_OVERRIDES = {
    'STAGE09/ST090.MSG': tuple(f'STAGE09/ST09{i}.MSG' for i in (2, 3, 4, 5, 6, 7)),
    'STAGE11/ST110.MSG': ('STAGE11/ST118.MSG',),
    'STAGE35/ST350.MSG': ('STAGE35/ST358.MSG',),
    'STAGE70/ST700.MSG': ('STAGE70/ST705.MSG', 'STAGE70/ST708.MSG'),
}


def expand_area_overrides(project, batches):
    expanded = list(batches)
    for source in project['textSources']:
        by_file = {b['file']: b for b in batches if b['sourceId'] == source['id']}
        source_rows = {r['id']: r for r in source['rows']}
        for canonical_file, variants in VARIANTS_WITH_OVERRIDES.items():
            canonical = by_file.get(canonical_file)
            if canonical is None:
                continue
            for file in variants:
                override = by_file.get(file)
                if override is None:
                    raise ValueError(f'Missing reviewed area differences: {file}')
                rows = {r['id']: r for r in override['rows']}
                if len(rows) != len(override['rows']):
                    raise ValueError(f'Duplicate area override rows: {file}')
                for row in canonical['rows']:
                    suffix = row['id'].removeprefix(canonical_file)
                    destination = file + suffix
                    if destination in rows:
                        continue
                    original = source_rows[row['id']]
                    target = source_rows.get(destination)
                    if target is None or target['glyphs'] != original['glyphs']:
                        raise ValueError(f'Area source differs without an override: {destination}')
                    rows[destination] = {**row, 'id': destination,
                                         'note': f'{row["note"]} Matching area text at {row["id"]}.'}
                expanded[expanded.index(override)] = {**override, 'rows': list(rows.values())}
    return expanded


def reuse_batch(batch, file, evidence):
    copied = []
    for row in batch['rows']:
        _, record, line = row['id'].rsplit(':', 2)
        copied.append({**row, 'id': f'{file}:{record}:{line}',
                       'note': f'{row["note"]} {evidence} {row["id"]}.'})
    return {**batch, 'file': file, 'rows': copied}


def duplicate_batches(project, batches):
    """Reuse identical files and explicitly mapped area text variants."""
    by_file = {(b['sourceId'], b['file']): b for b in batches}
    result = []
    for source in project['textSources']:
        records, rows = defaultdict(list), defaultdict(list)
        for record in source['records']:
            records[record['file']].append((record['record'], record['raw']))
        for row in source['rows']:
            rows[row['file']].append((row['record'], row['line'], tuple(row['glyphs'])))
        for canonical, variants in AREA_VARIANTS.items():
            batch = by_file.get((source['id'], canonical))
            if batch is None:
                continue
            for file in variants:
                key = (source['id'], file)
                if key in by_file:
                    continue
                if canonical not in rows or file not in rows or rows[file] != rows[canonical]:
                    raise ValueError(f'Area variant source glyphs differ: {file}')
                clone = reuse_batch(batch, file, 'Matching source glyphs at')
                by_file[key] = clone
                result.append(clone)

        groups = defaultdict(list)
        for file, keys in rows.items():
            groups[(tuple(records[file]), tuple(keys))].append(file)
        for group in groups.values():
            # A file-specific draft takes precedence. If two versions have
            # been authored, leave the other variants for separate review.
            authored = [by_file[(source['id'], f)] for f in group if (source['id'], f) in by_file]
            if len(group) < 2 or len(authored) != 1:
                continue
            batch, = authored
            for file in group:
                if file == batch['file']:
                    continue
                result.append(reuse_batch(batch, file, 'Same records and glyphs as'))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--pack', type=Path, required=True)
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True, help='New checkpoint directory')
    args = parser.parse_args()
    project = json.loads(args.project.read_text())
    source_root = Path(__file__).resolve().parents[1] / 'text'
    batch_paths = [
        *source_root.glob('STAGE*/*.json'),
        *source_root.glob('HINTMES.json'),
        *source_root.glob('CLEFMES.json'),
    ]
    batch_bytes = {path.relative_to(source_root).as_posix(): path.read_bytes()
                   for path in sorted(batch_paths)}
    batches = [json.loads(data) for data in batch_bytes.values()]
    batches = expand_area_overrides(project, batches)
    reused = duplicate_batches(project, batches)
    edits = assemble(project, batches + reused)
    lookup = {source['id']: {r['id']: r for r in source['rows']} for source in edits}
    delta = []
    for source in project['textSources']:
        authored = lookup.get(source['id'], {})
        for row in source['rows']:
            if row['id'] in authored and row['text'].strip() and row['text'] != authored[row['id']]['text']:
                raise ValueError(f'Existing editor translation differs: {row["id"]}. Use the backed-up menu project or reconcile the edit.')
        source['rows'] = [authored.get(r['id'], r) for r in source['rows']]
        files = {row['file'] for row in authored.values()}
        delta.append({**source, 'rows': [r for r in source['rows'] if r['file'] in files]})

    base = args.pack.read_bytes()
    with Disc(args.image) as disc:
        patches, audit = rebuild_sources(disc, delta)
        pack = combine_replacements(base, patches, disc)
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / 'Rayearth-dialogue.lang').write_bytes(pack)
    (args.out / 'Rayearth-dialogue.roo.json').write_text(json.dumps(project, ensure_ascii=False))
    all_rows = [row for source in project['textSources'] for row in source['rows']]
    remaining = Counter(row['file'] for row in all_rows if not row['text'].strip())
    (args.out / 'audit.json').write_text(json.dumps({
        'batchSha256': {name: sha256(data).hexdigest() for name, data in batch_bytes.items()},
        'baseSha256': sha256(base).hexdigest(),
        'packSha256': sha256(pack).hexdigest(),
        'dialogueSectors': len(patches),
        'reusedFiles': [b['file'] for b in reused],
        'translatedRows': sum(f['translatedRows'] for f in audit),
        'extractedRows': len(all_rows),
        'authoredRows': len(all_rows) - remaining.total(),
        'remainingRowsByFile': dict(sorted(remaining.items())),
        'files': audit,
    }, indent=2) + '\n')


if __name__ == '__main__':
    main()
