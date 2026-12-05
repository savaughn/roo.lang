#!/usr/bin/env python3
"""Merge agent draft files into a bank's rows file.

Draft files (games/sakura-wars-2/text/drafts/*.json) hold
{"file": ..., "rows": [{"id", "text", "speaker", "note"}]}. Each draft row is
checked with build_bank.wrap_english before it is merged; rows that do not
fit are reported and left as they were. Existing text is only replaced when
--replace is given (used for the shortened rows). translationStatus is set
to the --status value (default agent-draft).
"""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_bank  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--bank', type=Path, required=True, help='rows file, e.g. text/SK0101.json')
    ap.add_argument('--status', default='agent-draft')
    ap.add_argument('--replace', action='store_true', help='overwrite rows that already have text')
    ap.add_argument('drafts', type=Path, nargs='+')
    args = ap.parse_args()
    bank = json.loads(args.bank.read_text())
    rows = {r['id']: r for r in bank['rows']}
    merged, unfit, kept = 0, [], 0
    for path in args.drafts:
        draft = json.loads(path.read_text())
        if draft.get('file') != bank['file']:
            raise SystemExit(f'{path}: file {draft.get("file")} is not {bank["file"]}')
        for d in draft['rows']:
            row = rows.get(d['id'])
            if row is None:
                raise SystemExit(f'{path}: unknown id {d["id"]}')
            text = (d.get('text') or '').strip()
            if not text and '{FFF' in row['original']:
                # control-code row left Japanese on purpose; keep the note only
                row['note'] = d.get('note', '') or 'control code; left Japanese'
                row['translationStatus'] = 'left-original'
                continue
            try:
                build_bank.wrap_english(text)
            except build_bank.Unfit as problem:
                unfit.append((d['id'], str(problem)))
                continue
            if row.get('text') and not args.replace:
                kept += 1
                continue
            row['text'] = text
            row['note'] = d.get('note', '')
            row['speaker'] = d.get('speaker', 'unknown')
            row['translationStatus'] = args.status
            merged += 1
    args.bank.write_text(json.dumps(bank, ensure_ascii=False, indent=1) + '\n')
    done = sum(1 for r in bank['rows'] if r.get('text'))
    print(f'merged {merged}, kept existing {kept}, unfit {len(unfit)}; bank now {done}/{len(bank["rows"])} with text')
    for id_, why in unfit:
        print(f'  UNFIT {id_}: {why}')


if __name__ == '__main__':
    main()
