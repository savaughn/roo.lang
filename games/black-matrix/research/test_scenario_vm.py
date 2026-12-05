#!/usr/bin/env python3
"""Validate the static scenario VM walker against recorded traces and translation rows.

Run:  python3 games/black-matrix/research/test_scenario_vm.py [--cue CUE] [--report out.json]

Ground truth is existing stock-emulator trace metadata (calls.json files and *trace*.json);
nothing is replayed here.  Exit status is nonzero when any check fails.
"""
import argparse
import hashlib
import json
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'tools'))
import scenario_vm as vm  # noqa: E402

TRANSLATION = HERE.parent / 'translation'
NON_SCENARIO_ROW_FILES = ('parameter-',)   # PARAMETA member 5 rows
NON_SCENARIO_ROW_NAMES = {'map-save-load.json', 'town-battle-menu.json'}   # 1ST.BIN labels


def trace_calls():
    """Every traced scenario message call: dicts with offset/count/source_sha256/members."""
    files = sorted((ROOT / 'build/black-matrix/checkpoint-runner').glob('*/calls.json'))
    files += sorted(HERE.glob('*trace*.json'))
    found = []

    def visit(node, path):
        if isinstance(node, dict):
            if {'offset', 'count', 'source_sha256'} <= node.keys():
                members = node.get('members') or ([node['member']] if 'member' in node else [])
                # PARAMETA / 1ST.BIN records carry their file name; only SCENARIO.DAT calls count here
                if members and node.get('file', 'SCENARIO.DAT') == 'SCENARIO.DAT':
                    found.append(dict(file=path, offset=node['offset'], count=node['count'],
                                      style=node.get('style'), members=members,
                                      sha=node['source_sha256']))
                return
            for value in node.values():
                visit(value, path)
        elif isinstance(node, list):
            for value in node:
                visit(value, path)
    for path in files:
        visit(json.loads(path.read_text()), str(path.relative_to(ROOT)))
    return files, found


def translation_rows():
    rows, skipped = [], Counter()
    for path in sorted(TRANSLATION.glob('*.json')):
        if path.name.startswith(NON_SCENARIO_ROW_FILES) or path.name in NON_SCENARIO_ROW_NAMES \
                or path.name in ('latin-glyphs.json', 'japanese-kana.json', 'japanese-extra-glyphs.json'):
            skipped['non-scenario file'] += 1
            continue
        for row in json.loads(path.read_text()):
            if 'member' not in row or 'offset' not in row:
                skipped['row without member/offset'] += 1
                continue
            if 'source_sha256' not in row:
                skipped['row without source_sha256'] += 1
                continue
            for member in (row['member'], *row.get('also_members', [])):
                rows.append(dict(file=path.name, member=member, row=row))
    return rows, skipped


def split_lines(tokens):
    lines = [[]]
    for token in tokens:
        if token == 0xf000:
            lines.append([])
        else:
            lines[-1].append(token)
    return lines


def row_structure_problem(row, tokens):
    original = split_lines(tokens)
    # Wrapped free text, menu columns and proportional rows are laid out (and validated) by build_sd.py,
    # which may move words and padding between lines; only fixed english_lines rows have a 1:1 line shape.
    if 'english_lines' not in row or row.get('text_layout') == 'proportional' or 'english_columns' in row:
        return None
    lines = row['english_lines']
    if not isinstance(lines, list) or len(lines) != len(original):
        return 'expected %d lines, row has %d' % (len(original), len(lines) if isinstance(lines, list) else -1)
    paired = row.get('pair_glyphs', False)
    for i, (text, cells) in enumerate(zip(lines, original), 1):
        if text is None:
            continue
        if any(t >= 2048 for t in cells) and '{' not in str(text):
            return 'line %d has control tokens but is not null or a placeholder line' % i
        if not isinstance(text, str):
            return 'line %d is not text' % i
        if len(text) > len(cells) * (2 if paired else 1):
            return ('fit', 'line %d has %d characters for %d native cells' % (i, len(text), len(cells)))
    return None


def check(name, ok, detail, failures):
    print('%s %s: %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        failures.append(name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cue', type=Path, default=vm.DEFAULT_CUE)
    parser.add_argument('--report', type=Path, help='write the counts as JSON (metadata only)')
    args = parser.parse_args()
    failures = []

    archive, exe = vm.load_scenario(args.cue)
    opcodes = vm.load_opcodes()
    check('executable identity', hashlib.sha256(exe).hexdigest() == opcodes['target']['sha256'] == vm.EXE_SHA256,
          opcodes['target']['sha256'][:16], failures)
    image = vm.Image(exe)
    slots_ok = all(row['handler'] == (image.u32(row['table_slot']) if row['table_slot'] else row['handler'])
                   for row in opcodes['opcodes'].values())
    check('opcode table slots still match 1ST.BIN', slots_ok, '%d entries' % len(opcodes['opcodes']), failures)

    walker = vm.Walker(opcodes)
    reports = vm.walk_all(archive, walker)
    datas = dict(vm.members(archive))
    by_member = {r['member']: r for r in reports}
    msgs = {(r['member'], m['offset']): m for r in reports for m in r['messages']}
    print('walker: %d members, %d message operands (%s)' % (
        len(reports), len(msgs), ', '.join('opcode %s: %d' % kv for kv in vm.summarize(reports)['by_opcode'].items())))
    check('no walk runs off a member / bad branch / overlap',
          not any(r['overruns'] or r['bad_branch_targets'] or r['mid_instruction_targets']
                  or r['overlapping_instructions'] for r in reports), 'all 400 members', failures)

    # ---- traces
    files, calls = trace_calls()
    pairs = {(c['members'][0], c['offset'], c['count'], c['sha']) for c in calls}
    alias_pairs = {(m, c['offset'], c['count'], c['sha']) for c in calls for m in c['members']}

    def trace_ok(item):
        member, offset, count, sha = item
        found = msgs.get((member, offset))
        return bool(found) and found['count'] == count and found['source_sha256'] == sha
    primary_bad = sorted(p for p in pairs if not trace_ok(p))
    alias_bad = sorted(p for p in alias_pairs if not trace_ok(p))
    styles = Counter(c['style'] for c in calls)
    print('trace sources: %d files, %d traced calls (incl. repeats)' % (len(files), len(calls)))
    print('traced calls matched (call x its first member): %d / %d' % (
        sum(trace_ok((c['members'][0], c['offset'], c['count'], c['sha'])) for c in calls), len(calls)))
    print('unique traced (member, offset): %d / %d matched; with aliased members: %d / %d' % (
        len(pairs) - len(primary_bad), len(pairs), len(alias_pairs) - len(alias_bad), len(alias_pairs)))
    print('trace style values (not derivable statically; runtime global 0x608c12e): %s' % dict(styles))
    for item in primary_bad[:10]:
        print('  trace miss', item[0], hex(item[1]), item[2])
    check('every traced (member, offset) is a walker operand with the same count and hash',
          not primary_bad and not alias_bad, '%d unique primary, %d with aliases' % (len(pairs), len(alias_pairs)), failures)

    # ---- translation rows
    rows, skipped = translation_rows()
    row_fail, structure_fail, fit_warn = [], [], []
    for entry in rows:
        row, member = entry['row'], entry['member']
        found = msgs.get((member, row['offset']))
        if not found or found['source_sha256'] != row['source_sha256']:
            row_fail.append((entry['file'], member, row['offset'], 'not a walker operand' if not found else 'hash differs'))
            continue
        data = datas[member]
        tokens = struct.unpack_from('>%dH' % found['count'], data, found['offset'] + 2)
        problem = row_structure_problem(row, tokens)
        if isinstance(problem, tuple):   # English longer than the native cells: a draft fit issue
            fit_warn.append((entry['file'], member, row['offset'], problem[1]))
        elif problem:
            structure_fail.append((entry['file'], member, row['offset'], problem))
    print('translation rows (member x alias, with source_sha256; skipped %s): %d' % (dict(skipped), len(rows)))
    print('rows matched as walker operands with the same hash: %d / %d' % (len(rows) - len(row_fail), len(rows)))
    print('rows whose line count / control-token lines differ from the native record: %d' % len(structure_fail))
    print('rows whose English exceeds native cells (draft fit warning, not a walker fault): %d' % len(fit_warn))
    for item in (row_fail + structure_fail + fit_warn)[:15]:
        print('  row problem', item)
    check('every scenario row is a walker operand with matching hash', not row_fail,
          '%d / %d' % (len(rows) - len(row_fail), len(rows)), failures)
    check('every English row has the native line count and keeps control-token lines null', not structure_fail,
          '%d failures' % len(structure_fail), failures)

    # ---- unknown opcodes in members that matter
    needed = {m for m, _, _, _ in alias_pairs} | {e['member'] for e in rows}
    unknown_members = {r['member']: r['unknown_opcodes'] for r in reports if r['unknown_opcodes']}
    check('no unknown opcode in any traced or translated member', not (needed & set(unknown_members)),
          'unknown-opcode members overall: %s' % sorted(unknown_members), failures)

    # ---- comparison with the heuristic index
    import index_scenario
    candidates = {}
    for index, data in datas.items():
        for c in index_scenario.candidates(data):
            candidates[(index, c['offset'])] = c
    walker_2022 = {k: m for k, m in msgs.items() if m['opcode'] in (20, 21, 22)}
    false_positive = {k for k in candidates if k not in msgs}
    wrong_hash = {k for k, c in candidates.items() if k in msgs and msgs[k]['source_sha256'] != c['source_sha256']}
    missed = {k for k in walker_2022 if k not in candidates}
    reasons = Counter()
    for key in missed:
        count = walker_2022[key]['count']
        data = datas[key[0]]
        tokens = struct.unpack_from('>%dH' % count, data, key[1] + 2)
        if count < 6:
            reasons['count < 6'] += 1
        elif count > 64:
            reasons['count > 64'] += 1
        elif len(set(tokens)) < 5:
            reasons['< 5 distinct tokens'] += 1
        elif any(t >= 2048 and t != 0xf000 and t >> 8 not in (0xf1, 0xf2) for t in tokens):
            reasons['token >= 0x800 other than F000/F1xx/F2xx'] += 1
        elif data[walker_2022[key]['opcode_offset'] + 1] > 4:
            reasons['skip byte > 4'] += 1
        else:
            reasons['other'] += 1
    traced = {(m, o) for m, o, _, _ in alias_pairs}
    print('index_scenario candidates: %d; walker 20/21/22 operands: %d; walker opcode 32 operands: %d' % (
        len(candidates), len(walker_2022), len(msgs) - len(walker_2022)))
    print('  candidates that are not walker operands (false positives): %d' % len(false_positive))
    print('  candidates that are operands with a different record hash: %d' % len(wrong_hash))
    print('  walker 20/21/22 operands the index missed: %d  %s' % (len(missed), dict(reasons)))
    print('  traced records missing from the index: %d / %d' % (sum(k not in candidates for k in traced), len(traced)))
    print('  member 9 offset 0x6f2 (4-token pause): walker %s, index %s' % (
        'yes' if (9, 0x6f2) in msgs else 'no', 'yes' if (9, 0x6f2) in candidates else 'no'))
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(dict(
            walker_messages=len(msgs), by_opcode=vm.summarize(reports)['by_opcode'],
            traced_unique=len(pairs), traced_failures=len(primary_bad), traced_alias_failures=len(alias_bad),
            rows=len(rows), row_failures=len(row_fail), row_structure_failures=len(structure_fail),
            row_fit_warnings=len(fit_warn),
            index_candidates=len(candidates), index_false_positives=len(false_positive),
            index_wrong_hash=len(wrong_hash), index_misses=len(missed), index_miss_reasons=dict(reasons),
            unknown_opcode_members=sorted(unknown_members)), indent=1) + '\n')
    if failures:
        print('\nFAILED: %s' % ', '.join(failures))
        sys.exit(1)
    print('\nAll scenario VM checks passed.')


if __name__ == '__main__':
    main()
