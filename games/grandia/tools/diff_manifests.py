#!/usr/bin/env python3
"""Compare JP and EN extraction manifests: changed, added, removed files with sizes."""
import json, sys
jp = {r['name']: r for r in json.load(open(sys.argv[1]))['files']}
en = {r['name']: r for r in json.load(open(sys.argv[2]))['files']}
out = {'changed': [], 'same': 0, 'only_en': [], 'only_jp': []}
for n, r in jp.items():
    if n not in en: out['only_jp'].append(n); continue
    e = en[n]
    if r['sha256'] == e['sha256']: out['same'] += 1
    else: out['changed'].append({'name': n, 'jp_size': r['size'], 'en_size': e['size'], 'jp_fad': r['fad'], 'en_fad': e['fad']})
out['only_en'] = [{'name': n, 'size': en[n]['size']} for n in en if n not in jp]
json.dump(out, sys.stdout, indent=1)
