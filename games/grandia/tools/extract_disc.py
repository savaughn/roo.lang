#!/usr/bin/env python3
"""Extract every ISO file of a Saturn CUE into DIR and write manifest.json (name, fad, size, sha256)."""
import argparse, hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'tools'))
from saturn_disc import Disc

ap = argparse.ArgumentParser()
ap.add_argument('cue'); ap.add_argument('out')
a = ap.parse_args()
out = Path(a.out); out.mkdir(parents=True, exist_ok=False)
rows = []
with Disc(a.cue) as d:
    ident, crc = d.identity()
    for name, fad, size in d.files():
        if not d.contains(fad) or not d.is_form1(fad):
            rows.append({'name': name, 'fad': fad, 'size': size, 'sha256': None, 'note': 'not a data sector'}); continue
        data = d.file_bytes(fad, size)
        p = out / 'files' / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
        rows.append({'name': name, 'fad': fad, 'size': size, 'sha256': hashlib.sha256(data).hexdigest()})
(out / 'manifest.json').write_text(json.dumps({'cue': str(Path(a.cue).resolve()), 'identity': ident.decode('ascii', 'replace'),
    'ip_crc32': '%08x' % crc, 'files': rows}, indent=1))
print(len(rows), 'files ->', out)
