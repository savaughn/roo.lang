#!/usr/bin/env python3
"""Split the remaining Black/Matrix scenario records into translation batches, check them, and expand them to rows.

Inputs: build/black-matrix/script-ja/script.json (transcribe_scenario.py output over the static VM walk).
Batch inputs (Japanese, local only) go to build/black-matrix/full-batches/batch-NNN.json.
Translators write games/black-matrix/translation/full/batch-NNN.json, a list of
  {"source_sha256", "english": str | [str | null, ...], "speaker": str | null, "notes": str}
or, for records that need exact per-line control, "english_lines" in place of "english"; opcode 32 menus
use "english_columns": [[option, ...]] (one option list per line, one option per Japanese menu item).
English text may hold {f101}/{name}/{style} placeholders for the record's native controls
("dynamic_columns" reserves the runtime name width); see translation/full/README.md.
`assemble` expands every record to all of its walker locations as builder rows.
"""
import argparse
import glob
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
GAME = ROOT / 'games/black-matrix'
SCRIPT = ROOT / 'build/black-matrix/script-ja/script.json'
BATCH_IN = ROOT / 'build/black-matrix/full-batches'
BATCH_OUT = GAME / 'translation/full'
ROWS_OUT = ROOT / 'build/black-matrix/full-rows'
IMAGE = ROOT / 'build/black-matrix/rerelease/Black-Matrix (Japan) (Rerelease).cue'
sys.path.insert(0, str(GAME / 'translation'))


def records():
    return json.loads(SCRIPT.read_text())['records']


def done_hashes():
    """Hashes covered by the existing reviewed (non-draft) row files."""
    done = set()
    for path in glob.glob(str(GAME / 'translation/*.json')):
        if 'draft' in path:
            continue
        try:
            rows = json.loads(Path(path).read_text())
        except ValueError:
            continue
        if isinstance(rows, list):
            done |= {r['source_sha256'] for r in rows if isinstance(r, dict) and r.get('source_sha256')
                     and ('english_lines' in r or 'english' in r)}
    return done


def prep(args):
    recs = records()
    done = done_hashes()
    order = sorted((h for h in recs if h not in done),
                   key=lambda h: min((loc['member'], loc['offset']) for loc in recs[h]['locations']))
    BATCH_IN.mkdir(parents=True, exist_ok=True)
    batches = [order[i:i + args.size] for i in range(0, len(order), args.size)]
    for number, hashes in enumerate(batches, 1):
        items = []
        for h in hashes:
            r = recs[h]
            first = min(r['locations'], key=lambda loc: (loc['member'], loc['offset']))
            items.append(dict(source_sha256=h, first_location=first, locations=len(r['locations']),
                              japanese=r['lines'], native_line_cells=r['native_line_cells'],
                              confidence=r['confidence']['level']))
        (BATCH_IN / f'batch-{number:03d}.json').write_text(json.dumps(items, ensure_ascii=False, indent=1) + '\n')
    print(f'{len(order)} records in {len(batches)} batches of up to {args.size}; {len(done & set(recs))} already done')


# Entry fields that become builder row fields. english_columns (opcode 32 menus), dynamic_columns
# (name width reserved for {f101}-style placeholders) and item_cells pass through unchanged.
EXPAND_KEYS = ('english', 'english_lines', 'english_columns', 'speaker', 'notes', 'wrap',
               'dynamic_columns', 'item_cells')


def expand(entries, recs):
    rows = []
    for entry in entries:
        h = entry['source_sha256']
        r = recs[h]
        base = {k: v for k, v in entry.items() if k in EXPAND_KEYS}
        if 'english' in base and base.get('speaker') is None:
            base.pop('speaker', None)
        base.setdefault('text_layout', 'proportional')
        if 'english' in base:
            base.setdefault('wrap', True)
        for loc in sorted(r['locations'], key=lambda loc: (loc['member'], loc['offset'])):
            rows.append(dict(member=loc['member'], offset=loc['offset'], source_sha256=h,
                             japanese=r['lines'], **base))
    return rows


def original_scenario():
    cache = ROOT / 'build/black-matrix/full-rows/.original-scenario'
    if cache.exists():
        return cache.read_bytes()
    from build_sd import Disc, fingerprint
    target = json.loads((GAME / 'research/rerelease-target.json').read_text())
    with Disc(IMAGE) as disc:
        if fingerprint(disc) != target:
            raise ValueError('Disc does not match T-20115G V1.001 target')
        files = {name: (fad, size) for name, fad, size in disc.files()}
        data = disc.file_bytes(*files['SCENARIO.DAT'])
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(data)
    return data


def check_rows(rows, scenario, glyphs):
    """Encode each record alone so one failure does not hide the others."""
    import build_sd
    failures = []
    tiles = {}
    for row in rows:
        try:
            build_sd.replace_messages(scenario, [row], glyphs, tiles, layout='proportional', wrap=True)
        except Exception as exc:  # report every record's problem
            failures.append((row['source_sha256'][:12], row['member'], row['offset'], str(exc)))
    return failures


def check(args):
    recs = records()
    glyphs = json.loads((GAME / 'translation/latin-glyphs.json').read_text())['glyphs']
    scenario = original_scenario()
    total = 0
    for path in args.files or sorted(glob.glob(str(BATCH_OUT / 'batch-*.json'))):
        entries = json.loads(Path(path).read_text())
        rows = expand(entries, recs)
        # One location per record is enough for a fit check; locations share bytes.
        seen, unique = set(), []
        for row in rows:
            if row['source_sha256'] not in seen:
                seen.add(row['source_sha256'])
                unique.append(row)
        failures = check_rows(unique, scenario, glyphs)
        missing = [e['source_sha256'] for e in entries if e['source_sha256'] not in recs]
        batch_in = BATCH_IN / Path(path).name
        expected = {i['source_sha256'] for i in json.loads(batch_in.read_text())} if batch_in.exists() else set()
        absent = expected - {e['source_sha256'] for e in entries}
        print(f'{Path(path).name}: {len(entries)} records, {len(failures)} failures, '
              f'{len(missing)} unknown hashes, {len(absent)} untranslated from its input batch')
        for failure in failures:
            print('  FAIL', *failure)
        total += len(failures) + len(missing)
    return 1 if total else 0


def propagate_reviewed(recs):
    """Copy each reviewed scenario row to the walker locations of its record that the reviewed files omit."""
    from build_full import REVIEWED_SCENARIO
    reviewed = [row for name in REVIEWED_SCENARIO
                for row in json.loads((GAME / f'translation/{name}.json').read_text())]
    listed = {(member, row['offset']) for row in reviewed
              for member in (row['member'], *row.get('also_members', []))}
    extra, seen = [], set()
    for row in reviewed:
        h = row.get('source_sha256')
        if h not in recs:
            continue
        for loc in recs[h]['locations']:
            key = (loc['member'], loc['offset'])
            if key in listed or key in seen:
                continue
            seen.add(key)
            copy = {k: v for k, v in row.items() if k != 'also_members'}
            copy.update(member=loc['member'], offset=loc['offset'])
            extra.append(copy)
    print(f'{len(extra)} extra locations for reviewed records')
    return extra


def assemble(args):
    recs = records()
    rows = []
    for path in sorted(glob.glob(str(BATCH_OUT / 'batch-*.json'))):
        rows += expand(json.loads(Path(path).read_text()), recs)
    rows += propagate_reviewed(recs)
    ROWS_OUT.mkdir(parents=True, exist_ok=True)
    out = ROWS_OUT / 'full-rows.json'
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + '\n')
    covered = {r['source_sha256'] for r in rows} | done_hashes()
    print(f'{len(rows)} rows for {len({r["source_sha256"] for r in rows})} records -> {out}')
    print(f'coverage: {len(covered & set(recs))} / {len(recs)} unique scenario records')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('prep')
    p.add_argument('--size', type=int, default=150)
    c = sub.add_parser('check')
    c.add_argument('files', nargs='*')
    sub.add_parser('assemble')
    args = parser.parse_args()
    return {'prep': prep, 'check': check, 'assemble': assemble}[args.command](args) or 0


if __name__ == '__main__':
    raise SystemExit(main())
