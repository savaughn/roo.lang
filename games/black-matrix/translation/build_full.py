#!/usr/bin/env python3
"""One-shot full Black/Matrix (T-20115G V1.001) English pack: scenario, parameter, item, name, battle, save and label text.

Inputs, all hash-checked per record by build_sd.py:
  * the reviewed scenario row files of the v16 pack (REVIEWED_SCENARIO), then the assembled full-game rows
    build/black-matrix/full-rows/full-rows.json (regenerated with research/full_batches.py assemble);
  * the v16 executable-label and parameter files, then every translation/system/*.json source.
The first row for a record wins; a later row for the same record is reported as superseded.
Graphics are rendered at build time from the translation/graphics specs (hash-checked, fail closed): SYSTEM.DAT SCR 27/0/1/2,
SCL4 sprite text in CHAR/SYSTEM/EVENT/MINIGAME.DAT (popups, mode banners, THINKING, plaques, save-manager labels, minigame
prompts, home menu), MAP.DAT SCR cards (chapter ends, time skips, game-show end card, minigame help pages) and the
GRAPHIC.DAT battle intro cards and the CHAR.DAT member 54 results screen (added after build_sd by add_battle_cards / add_results_screen, then repacked); the review
sheet graphics-review.png and graphics-report.json land next to the pack.
Layout is proportional with word wrapping (13 px advances, budget wrapping). A line that would need the 17th column moves its last word
down, else uses a tighter spacing; the native . ? ! token is the last resort (layout-notes.json lists both). Retained
【 F1xx 】 speaker lines lose their brackets (--unbracket-names). By default any row that does not
encode fails the build; --allow-failures skips and reports those rows instead.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import build_sd  # noqa: E402

IMAGE = ROOT / 'build/black-matrix/rerelease/Black-Matrix (Japan) (Rerelease).cue'
FULL_ROWS = ROOT / 'build/black-matrix/full-rows/full-rows.json'
WALK = ROOT / 'build/black-matrix/scenario-vm/walk.json'
REVIEWED_SCENARIO = ('first-message opening-second opening-third opening-fourth member7-first member7-second '
                     'member7-after-meal member7-close member13-north-paired member9-guard-paired '
                     'member9-west-paired member9-town-paired member10-exit-paired member10-interrogation-paired '
                     'member10-interrogation-later-paired member10-interrogation-close-paired chapter-first-paired '
                     'chapter-second-paired chapter-member114-paired').split()
REVIEWED_EXEC = ('map-save-load', 'town-battle-menu')
REVIEWED_PARAMETER = ('parameter-town-exit', 'parameter-save-confirm')
SYSTEM = HERE / 'system'
EXEC_KINDS = ('exec', 'strip', 'default_names')  # records addressed by a 1ST.BIN offset
TEXT_KEYS = ('english', 'english_lines', 'english_rows', 'english_columns', 'english_labels', 'english_slots')


def has_text(value):
    if isinstance(value, list):
        return any(has_text(item) for item in value)
    return value is not None


def translated_row(row):
    """A row that carries English (an all-null english_lines retains the record and counts as covered)."""
    return any(key in row and row[key] is not None for key in TEXT_KEYS)


def record_keys(row, kind):
    if kind in EXEC_KINDS:
        return [('1ST.BIN', row['offset'])]
    return [(member, row['offset']) for member in (row['member'], *row.get('also_members', []))]


def merge(files, kind, superseded):
    """Rows of all files in order; a record already covered by an earlier row is dropped and reported."""
    seen, merged = {}, []
    for path in files:
        for row in json.loads(Path(path).read_text()):
            row = {'_source': Path(path).name, **row}
            if not translated_row(row):
                merged.append(row)  # untranslated stub: the builder ignores it, coverage counts it separately
                continue
            keys = record_keys(row, kind)
            first = next((seen[key] for key in keys if key in seen), None)
            if first is not None:
                superseded.append(dict(kind=kind, record=str(keys[0]), dropped=row['_source'], kept=first))
                continue
            seen.update(dict.fromkeys(keys, row['_source']))
            merged.append(row)
    return merged


def write_rows(directory, name, rows):
    path = Path(directory) / f'{name}.json'
    path.write_text(json.dumps(rows))
    return path


def walk_records():
    walk = json.loads(WALK.read_text())
    return {(message['member'], message['offset']) for member in walk['members'] for message in member['messages']}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out', type=Path, required=True, help='fresh output directory')
    parser.add_argument('--image', type=Path, default=IMAGE)
    parser.add_argument('--allow-failures', action='store_true',
                        help='skip and report rows that fail to encode (default: fail closed)')
    parser.add_argument('--no-assemble', action='store_true', help='use the existing full-rows.json as is')
    args = parser.parse_args(argv)
    if args.out.exists():
        raise SystemExit(f'{args.out} already exists; give a fresh output directory')
    if not args.no_assemble:
        subprocess.run([sys.executable, str(ROOT / 'games/black-matrix/research/full_batches.py'), 'assemble'],
                       check=True, cwd=ROOT)
    superseded = []
    scenario_files = [HERE / f'{name}.json' for name in REVIEWED_SCENARIO] + [FULL_ROWS]
    exec_files = [HERE / f'{name}.json' for name in REVIEWED_EXEC] + [SYSTEM / 'exec-labels.json']
    parameter_files = ([HERE / f'{name}.json' for name in REVIEWED_PARAMETER]
                       + [SYSTEM / 'parameter-m5.json', SYSTEM / 'parameter-m6.json'])
    groups = dict(
        rows=('scenario', scenario_files), exec_rows=('exec', exec_files),
        strip_rows=('strip', [SYSTEM / 'spell-strip.json']),
        default_name_rows=('default_names', [SYSTEM / 'default-names.json']), parameter_rows=('parameter', parameter_files),
        item_rows=('items', [SYSTEM / 'parameter-m1-items.json']), name_rows=('names', [SYSTEM / 'names-m8.json']),
        unit_name_rows=('unit_names', [SYSTEM / 'names-m8-units.json']),
        char_rows=('char', [SYSTEM / 'char-m3-battle.json']), save_rows=('save', [SYSTEM / 'system-m18-save.json']),
        sound_title_rows=('sound_titles', [SYSTEM / 'system-m5-sound-titles.json']),
        voice_subtitle_rows=('voice', [SYSTEM / 'voice-subtitles.json']))
    for kind, files in groups.values():
        missing = [str(path) for path in files if not path.exists()]
        if missing:
            raise SystemExit(f'missing row files: {missing}')
    with tempfile.TemporaryDirectory(prefix='bm-full-') as temp:
        argv = ['--image', str(args.image), '--out', str(args.out), '--layout', 'proportional', '--wrap', '--graphics',
                '--unbracket-names', '--reflow-lines']
        merged = {}
        for option, (kind, files) in groups.items():
            merged[kind] = merge(files, kind, superseded)
            argv += [f'--{option.replace("_", "-")}', str(write_rows(temp, option, merged[kind]))]
        if args.allow_failures:
            argv.append('--allow-failures')
        summary = build_sd.main(argv)
    add_battle_cards(args.out, args.image, summary)
    add_results_screen(args.out, args.image, summary)
    coverage(args.out, summary, merged, superseded)


# ------------------------------------------------------------------------------------------------ graphics
def add_battle_cards(out, image, summary):
    """GRAPHIC.DAT battle intro cards (translation/graphics/battle-cards.json, battle_cards.py), added after build_sd.

    build_sd.py does not carry GRAPHIC.DAT, so this step renders the cards (hash-checked, fail closed), checks that only
    the card cell sections changed, writes out/GRAPHIC.DAT and re-runs `trans pack` with the same ELF, target and
    every replaced file build_sd wrote, plus GRAPHIC.DAT. The review sheet and graphics-report.json gain a section."""
    sys.path.insert(0, str(HERE / 'graphics'))
    import battle_cards
    import graphics_review
    sys.path.insert(0, str(ROOT / 'tools'))
    from saturn_disc import Disc
    with Disc(image) as disc:
        files = {name: (fad, size) for name, fad, size in disc.files()}
        original = disc.file_bytes(*files['GRAPHIC.DAT'])
        replaced = sorted(name for name in files if (out / name).is_file())
    localized, extents, reports = battle_cards.apply_graphic(original, build_sd.read_member)
    if any(localized[a:b] == original[a:b] for a, b in extents):
        raise ValueError('GRAPHIC.DAT: a battle card cell section was not changed')
    if build_sd.changed_outside(original, localized, extents):
        raise ValueError('GRAPHIC.DAT changed outside the battle card cell sections')
    (out / 'GRAPHIC.DAT').write_bytes(localized)
    if 'GRAPHIC.DAT' not in replaced:
        replaced.append('GRAPHIC.DAT')
    pack = Path(summary['pack'])
    target = HERE.parent / 'research' / 'rerelease-target.json'
    command = [sys.executable, str(ROOT / 'tools' / 'trans'), 'pack', '--elf', str(out / 'sd-entry.elf'),
               '--image', str(image), '--target', str(target)]
    for name in replaced:
        command += ['--file', f'{name}={out / name}']
    base_sha = hashlib.sha256(pack.read_bytes()).hexdigest()
    for stale in (pack, pack.with_suffix('.audit.json')):  # trans pack refuses to overwrite its outputs
        if stale.exists():
            stale.unlink()
    subprocess.run([*command, '-o', str(pack)], check=True)
    summary['pack_without_battle_cards_sha256'] = base_sha
    graphics_review.append_battle_cards(out / 'graphics-review.png', reports)
    report_path = out / 'graphics-report.json'
    report = json.loads(report_path.read_text()) if report_path.exists() else {}
    report['battle_cards'] = battle_cards.report_rows(reports)
    report_path.write_text(json.dumps(report, indent=1, ensure_ascii=False) + '\n')
    summary['pack_bytes'] = pack.stat().st_size
    summary['battle_cards'] = len(reports)
    summary_path = out / 'build-summary.json'
    saved = json.loads(summary_path.read_text())
    saved.update(pack_bytes=summary['pack_bytes'], battle_cards=len(reports), repacked_files=replaced,
                 pack_without_battle_cards_sha256=base_sha)
    summary_path.write_text(json.dumps(saved, indent=2) + '\n')
    print(f'Battle cards: {len(reports)} GRAPHIC.DAT cards; repacked {len(replaced)} files into {pack}')


def add_results_screen(out, image, summary):
    """CHAR.DAT member 54, the post-battle results screen (translation/graphics/results-screen.json, results_screen.py).

    Starts from out/CHAR.DAT (already localized by build_sd), renders the screen (member hash-checked, fail closed),
    checks that only that member's cell section changed, rewrites out/CHAR.DAT and re-runs `trans pack` over every
    file in out (GRAPHIC.DAT from add_battle_cards included)."""
    sys.path.insert(0, str(HERE / 'graphics'))
    import results_screen
    sys.path.insert(0, str(ROOT / 'tools'))
    from saturn_disc import Disc
    with Disc(image) as disc:
        files = {name: (fad, size) for name, fad, size in disc.files()}
        replaced = sorted(name for name in files if (out / name).is_file())
    before = (out / 'CHAR.DAT').read_bytes()
    localized, extents, info = results_screen.apply_char(before, build_sd.read_member)
    if any(localized[a:b] == before[a:b] for a, b in extents):
        raise ValueError('CHAR.DAT: the results screen cell section was not changed')
    if build_sd.changed_outside(before, localized, extents):
        raise ValueError('CHAR.DAT changed outside the results screen cell section')
    (out / 'CHAR.DAT').write_bytes(localized)
    if 'GRAPHIC.DAT' not in replaced or 'CHAR.DAT' not in replaced:
        raise ValueError('results screen repack lost GRAPHIC.DAT or CHAR.DAT')
    pack = Path(summary['pack'])
    target = HERE.parent / 'research' / 'rerelease-target.json'
    command = [sys.executable, str(ROOT / 'tools' / 'trans'), 'pack', '--elf', str(out / 'sd-entry.elf'),
               '--image', str(image), '--target', str(target)]
    for name in replaced:
        command += ['--file', f'{name}={out / name}']
    base_sha = hashlib.sha256(pack.read_bytes()).hexdigest()
    for stale in (pack, pack.with_suffix('.audit.json')):  # trans pack refuses to overwrite its outputs
        if stale.exists():
            stale.unlink()
    subprocess.run([*command, '-o', str(pack)], check=True)
    results_screen.review_image(info, results_screen.load_spec(),
                                ROOT / 'build/black-matrix/graphics/results-screen/results-screen.png')
    report_path = out / 'graphics-report.json'
    report = json.loads(report_path.read_text()) if report_path.exists() else {}
    report['results_screen'] = results_screen.report_row(info)
    report_path.write_text(json.dumps(report, indent=1, ensure_ascii=False) + '\n')
    summary['pack_bytes'] = pack.stat().st_size
    summary_path = out / 'build-summary.json'
    saved = json.loads(summary_path.read_text())
    saved.update(pack_bytes=summary['pack_bytes'], results_screen=True, repacked_files=replaced,
                 pack_without_results_screen_sha256=base_sha)
    summary_path.write_text(json.dumps(saved, indent=2) + '\n')
    print(f'Results screen: CHAR.DAT member 54; repacked {len(replaced)} files into {pack}')


def coverage(out, summary, merged, superseded):
    failures = summary['failures']
    failed = {}
    for failure in failures:
        failed.setdefault((failure['kind'], failure.get('source')), []).append(failure)
    walk = walk_records()
    applied = {(row['member'], row['offset']) for row in build_sd.expand_members(
        [row for row in merged['scenario'] if translated_row(row)])}
    lost = {(failure['member'], failure['offset']) for failure in failures if failure['kind'] == 'scenario'}
    done = (applied - lost) & walk
    report = dict(
        scenario=dict(translated=len(done), total=len(walk),
                      outside_walk=len((applied - lost) - walk)),
        sources={}, superseded=superseded, failures=failures,
        tiles=summary.get('tiles'), pack=summary['pack'], pack_bytes=summary['pack_bytes'])
    for kind, rows in merged.items():
        by_source = {}
        for row in rows:
            entry = by_source.setdefault(row['_source'], dict(total=0, untranslated=0, failed=0))
            if kind == 'scenario' or translated_row(row):
                entry['total'] += len(record_keys(row, kind)) if translated_row(row) else 0
            if not translated_row(row):
                entry['untranslated'] += 1
        for (fail_kind, source), items in failed.items():
            if fail_kind == kind and source in by_source:
                by_source[source]['failed'] = len(items)
        report['sources'][kind] = by_source
    (out / 'coverage.json').write_text(json.dumps(report, indent=2) + '\n')
    scenario = report['scenario']
    print(f'\nScenario records translated: {scenario["translated"]} / {scenario["total"]} walker records '
          f'({100 * scenario["translated"] / scenario["total"]:.1f}%)')
    for kind, by_source in report['sources'].items():
        if kind == 'scenario':
            total = sum(item['total'] for item in by_source.values())
            bad = sum(item['failed'] for item in by_source.values())
            print(f'  scenario rows: {total - bad} / {total} applied ({len(by_source)} files)')
            continue
        for source, item in by_source.items():
            print(f'  {kind:9} {source}: {item["total"] - item["failed"]} / {item["total"]} applied'
                  + (f', {item["untranslated"]} untranslated stubs' if item['untranslated'] else ''))
    if superseded:
        print(f'  {len(superseded)} later rows superseded by an earlier reviewed row')
    print(f'Failures: {len(failures)} (details: {out / "failures.json"})')
    print(f'Pack: {summary["pack"]} ({summary["pack_bytes"]} bytes)')


if __name__ == '__main__':
    main()
