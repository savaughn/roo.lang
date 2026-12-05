#!/usr/bin/env python3
"""Validate candidate EV*.SE offset tables on extracted Sakura Taisen 2 discs.

Read-only; emits corpus statistics and opaque structure fingerprints only.
"""
import collections, hashlib, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'tools'))
from saturn_disc import Disc


def main():
    paths = sorted((ROOT / 'build/sakura-wars-2').glob('disc*/*.cue'))
    all_rows=[]
    for cue in paths:
        rows=[]
        with Disc(cue) as disc:
            ident, crc = disc.identity()
            for name, fad, size in disc.files():
                if not re.fullmatch(r'SAKURA2/EV\d+\.SE', name, re.I) or size < 8:
                    continue
                if size > 2*1024*1024:
                    raise ValueError(f'file over bounded SE limit: {name} {size}')
                b=disc.file_bytes(fad,size)
                n=int.from_bytes(b[0:2], 'big')
                table_start=8
                if n > 128 or table_start+4*n > len(b):
                    rows.append({'name':name,'size':size,'count':n,'table_bounds':False})
                    continue
                # Candidate: N entries, each {BE16 byte offset, BE16 auxiliary field}.
                entries=[(int.from_bytes(b[table_start+4*i:table_start+4*i+2],'big'),
                          int.from_bytes(b[table_start+4*i+2:table_start+4*i+4],'big')) for i in range(n)]
                raw_offsets=[x[0] for x in entries]
                # Every sampled file ends the index with BE16 sentinel 1; test it
                # separately from the preceding N-1 record offsets.
                sentinel=bool(raw_offsets and raw_offsets[-1] == 1)
                offsets=raw_offsets[:-1] if sentinel else raw_offsets
                valid=bool(offsets) and all(0 < x < size for x in offsets)
                monotonic=all(a < z for a,z in zip(offsets,offsets[1:]))
                after_table=offsets[0] >= table_start+4*n if offsets else False
                deltas=[z-a for a,z in zip(offsets,offsets[1:])]
                # Opaque record spans; only fingerprint shape, no content emitted.
                spans=[z-a for a,z in zip(offsets,offsets[1:])]
                first=offsets[0] if offsets else 0
                last=offsets[-1] if offsets else 0
                rows.append({'name':name,'size':size,'count':n,'aux4':int.from_bytes(b[4:6],'big'),
                             'bounds':valid,'strictly_increasing':monotonic,'after_index':after_table,'terminal_1':sentinel,
                             'first':first,'last':last,'delta_hist':collections.Counter(deltas).most_common(3),
                             'aux_nonzero':sum(v != 0 for _,v in entries),
                             'target_prefix_sha256':hashlib.sha256(b[first:first+32]).hexdigest() if first else ''})
        summary={'disc':cue.parent.name,'identity':ident.decode('ascii','replace').strip(),'pvd_crc32':f'{crc:08x}',
                 'count':len(rows),'valid_table':sum(r.get('bounds') and r.get('strictly_increasing') and r.get('after_index') for r in rows),
                 'count_distribution':dict(sorted(collections.Counter(r['count'] for r in rows).items())),
                 'aux4_distribution':dict(sorted(collections.Counter(r.get('aux4') for r in rows).items())),
                 'aux_nonzero_files':sum(r.get('aux_nonzero',0)>0 for r in rows)}
        print(json.dumps(summary))
        for r in rows: all_rows.append((cue.parent.name,r))
    print(json.dumps({'total_ev_se':len(all_rows),'candidate_tables_valid':sum(bool(r.get('bounds') and r.get('strictly_increasing') and r.get('after_index')) for _,r in all_rows),
                      'files_with_aux_words_nonzero':sum(bool(r.get('aux_nonzero',0)) for _,r in all_rows),
                      'terminal_1_count':sum(bool(r.get('terminal_1')) for _,r in all_rows),
                      'sample_files':[{'disc':d,**r} for d,r in all_rows[:3]]}))

if __name__=='__main__': main()
