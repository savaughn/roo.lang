#!/usr/bin/env python3
"""Turn extracted glyph records into Japanese translation-source rows.

Inputs (from extract_text.py and identify_glyphs.py, in --dir): records.json,
glyphs.bin, glyph_votes.json. Durable outputs under --out
(games/sakura-wars-2/text):

  glyph-map.json   one entry per unique glyph cell, keyed by the SHA-1 of its
                   128 bytes: character, status, OCR votes, use count.
                   Entries with status "reviewed" are kept on re-run, so a
                   reviewer edits this file and re-exports.
  <BANK>.json      roo-translation-batch, one row per message: Japanese
                   (lines joined with newline), empty English, per-bank glyph
                   numbers as hex for fail-closed rebuilding, and how many
                   characters came from weak or missing OCR votes.

OCR status: "ocr-strong" (>= 3 votes and >= 70% agreement), "ocr-weak",
"unread" (no aligned OCR line), "bitmap-reviewed" / "review-low" (from
glyph-review.json, a reviewer's reading of the bitmap), "reviewed" (edited
by hand in glyph-map.json and kept on re-run).
Nothing here is audio- or screen-verified.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path

CELL = 128
CONTROL = {-2: '\n', -3: '{FFFD}', -4: '{FFFC}', -5: '{FFFB}', -6: '{FFFA}'}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--dir', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    data = (args.dir / 'glyphs.bin').read_bytes()
    cells = [data[i:i + CELL] for i in range(0, len(data), CELL)]
    votes = json.loads((args.dir / 'glyph_votes.json').read_text())
    files = json.loads((args.dir / 'records.json').read_text())
    uses = collections.Counter(g for f in files for r in f['records'] for line in r['lines'] for g in line if g >= 0)
    map_path = args.out / 'glyph-map.json'
    old = json.loads(map_path.read_text())['glyphs'] if map_path.exists() else {}
    review_path = args.out / 'glyph-review.json'
    review = json.loads(review_path.read_text())['reviewed'] if review_path.exists() else {}
    glyphs, by_id = {}, []
    for g, cell in enumerate(cells):
        key = hashlib.sha1(cell).hexdigest()
        ranked = votes.get(str(g), [])
        if old.get(key, {}).get('status') == 'reviewed':
            entry = dict(old[key], uses=uses[g], votes=ranked)
        elif not any(cell):
            entry = {'char': '　', 'status': 'reviewed', 'uses': uses[g], 'votes': [], 'note': 'blank cell'}
        elif not ranked:
            entry = {'char': '〓', 'status': 'unread', 'uses': uses[g], 'votes': []}
        else:
            top, total = ranked[0][1], sum(n for _, n in ranked)
            strong = top >= 3 and top >= 0.7 * total
            entry = {'char': ranked[0][0], 'status': 'ocr-strong' if strong else 'ocr-weak', 'uses': uses[g], 'votes': ranked}
        seen = review.get(key)
        if seen and seen.get('char') and entry['status'] != 'reviewed':
            # glyph-review.json: a reviewer read the bitmap; low confidence stays uncertain
            entry['ocr'] = entry['char']
            entry['char'] = seen['char']
            entry['status'] = 'review-low' if seen.get('confidence') == 'low' else 'bitmap-reviewed'
            if seen.get('note'):
                entry['note'] = seen['note']
        entry['cell'] = g
        glyphs[key] = entry
        by_id.append(entry)
    args.out.mkdir(parents=True, exist_ok=True)
    map_path.write_text(json.dumps({'format': 'sakura-wars-2-glyph-map', 'version': 1,
                                    'note': 'cell = index in the current build glyphs.bin; key = SHA-1 of the 128-byte cell',
                                    'glyphs': glyphs}, ensure_ascii=False, indent=1) + '\n')
    totals = collections.Counter()
    for f in files:
        name = f['file'].split('/')[-1]
        rows = []
        bank_path = args.out / (name.rsplit('.', 1)[0] + '.json')
        kept = {}
        if bank_path.exists():  # keep English and notes already written for the same glyph sequence
            kept = {r['id']: r for r in json.loads(bank_path.read_text())['rows'] if r.get('text') or r.get('note')}
        for number, rec in enumerate(f['records']):
            text, weak = [], 0
            for i, line in enumerate(rec['lines']):
                if i:
                    text.append('\n')
                for g in line:
                    if g <= -0x10000:
                        text[-1] = text[-1][:-1] + f':{g & 0xFFFF}}}'  # argument of the control before it
                    elif g < 0:
                        text.append(CONTROL[g])
                    else:
                        text.append(by_id[g]['char'])
                        weak += by_id[g]['status'] in ('ocr-weak', 'unread', 'review-low')
            local = '/'.join(' '.join(f'{g & 0xFFFF:04x}' for g in line) for line in rec['local'])
            rows.append({'id': f'{name}:{number}', 'original': ''.join(text), 'text': '',
                         'note': '', 'readingStatus': 'ocr-draft', 'uncertainGlyphs': weak,
                         'file': f['file'], 'record': number, 'glyphs': local,
                         'scriptHint': rec.get('hint')})
            before = kept.get(rows[-1]['id'])
            if before and before.get('glyphs') == local:
                rows[-1].update({k: before[k] for k in ('text', 'note', 'speaker', 'translationStatus') if k in before})
            totals['messages'] += 1
            totals['weak_messages'] += bool(weak)
        bank_path.write_text(json.dumps(
            {'format': 'roo-translation-batch', 'version': 1, 'sourceId': f['sha256'], 'file': f['file'], 'rows': rows},
            ensure_ascii=False, indent=1) + '\n')
    status = collections.Counter(e['status'] for e in by_id)
    weighted = collections.Counter()
    for e in by_id:
        weighted[e['status']] += e['uses']
    print(f'{len(files)} banks, {totals["messages"]} messages, {totals["weak_messages"]} with a weak/unread character')
    print('glyph cells by status:', dict(status))
    print('glyph uses by status:', dict(weighted))


if __name__ == '__main__':
    main()
