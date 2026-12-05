#!/usr/bin/env python3
"""Clear boilerplate UNCERTAIN notes (menu-choice, code-unreliable, speaker-inferred,
romanization) from draft rows and rows a reviewer read and left unchanged; keep notes that name a
real doubt (OCR, meaning, cut, ambiguous ...)."""
import json, re, sys
from pathlib import Path
PAT = re.compile(r'menu[- ]choice|player option|code (is )?unreliable|portrait code|not in (the )?(term|glossary)|no glossary|transliterat|romaniz|speaker inferred|speaker assumed|no script hint|silent line|item/gallery description|shop clerk|speaker guessed|inferred (speaker|as)', re.I)
KEEP = re.compile(r'OCR|meaning|cut|dropped|ambiguous|missing|fragment|runtime|inserted', re.I)
for b in sys.argv[1:]:
    p = Path('games/sakura-wars-2/text') / f'{b}.json'
    d = json.loads(p.read_text()); n = 0
    for r in d['rows']:
        note = r.get('note') or ''
        if r.get('translationStatus') in ('agent-draft', 'agent-reviewed-unchanged') and note.startswith('UNCERTAIN') and PAT.search(note) and not KEEP.search(note):
            r['note'] = ''; n += 1
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + '\n')
    print(b, 'cleared boilerplate notes', n)
