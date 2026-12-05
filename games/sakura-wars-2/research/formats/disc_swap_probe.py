#!/usr/bin/env python3
"""Compare disc label/config and bounded identity files on selected Sakura Taisen 2 discs."""
import collections, hashlib, json, re, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
SAKURA_LOAD=0x06005000
DISC_TABLE=0x0607aba0
CHAPTER_MAP_COUNT=100
sys.path.insert(0,str(ROOT/'tools'))
from saturn_disc import Disc


def main():
    cues=sorted((ROOT/'build/sakura-wars-2').glob('disc*/*.cue'))
    rows=[]
    chapter_map=None
    for cue in cues:
        with Disc(cue) as d:
            ident,boot_crc=d.identity()
            index={n:(fad,size) for n,fad,size in d.files()}
            ev_ids=sorted(int(m.group(1)) for n in index if (m:=re.fullmatch(r'SAKURA2/EV(\d+)\.SE',n,re.I)))
            movie_ids=sorted(int(m.group(1)) for n in index if (m:=re.fullmatch(r'SAKURA1/SK2MV_(\d+)\.CAK',n,re.I)))
            inf_entry=index.get('SAKURA5.INF')
            if not inf_entry: raise SystemExit(f'{cue}: SAKURA5.INF absent')
            fad,size=inf_entry
            if size>4096: raise SystemExit(f'{cue}: unexpectedly large SAKURA5.INF')
            inf=d.file_bytes(fad,size)
            lines=inf.rstrip(b'\x1a\x00').decode('ascii','strict').splitlines()
            if len(lines)<2 or not re.fullmatch(r'SAKURA2[123]',lines[0]): raise SystemExit(f'{cue}: unknown disc label {lines[:1]}')
            common={}
            for path in ('SAKURA.BIN','SAKURA5.INF'):
                entry=index.get(path)
                if not entry: common[path]=None;continue
                pos,n=entry
                if n>2*1024*1024: raise SystemExit(f'{path} exceeds hash bound')
                blob=d.file_bytes(pos,n)
                common[path]={'size':n,'sha256':hashlib.sha256(blob).hexdigest()}
            if chapter_map is None and 'SAKURA.BIN' in index:
                pos,n=index['SAKURA.BIN']
                exe=d.file_bytes(pos,n)
                map_off=DISC_TABLE-SAKURA_LOAD
                words=[int.from_bytes(exe[map_off+2*i:map_off+2*i+2],'big') for i in range(CHAPTER_MAP_COUNT)]
                tail=[int.from_bytes(exe[map_off+2*(CHAPTER_MAP_COUNT+i):map_off+2*(CHAPTER_MAP_COUNT+i+1)],'big') for i in range(8)]
                runs=[]
                for value in words:
                    if not runs or runs[-1]['disc'] != value: runs.append({'disc':value,'count':1})
                    else: runs[-1]['count'] += 1
                chapter_map={'load_address':hex(SAKURA_LOAD),'table_address':hex(DISC_TABLE),
                             'file_offset':hex(map_off),'entry_count':len(words),'runs':runs,
                             'following_words_hex':[hex(v) for v in tail]}
                expected=[{'disc':1,'count':36},{'disc':2,'count':40},{'disc':3,'count':17},
                          {'disc':2,'count':2},{'disc':1,'count':1},{'disc':3,'count':4}]
                if runs != expected or tail != [0xffff]*8: raise SystemExit('unexpected chapter map layout')
            rows.append({'disc':cue.parent.name,'cue':cue.name,'ip_identity':ident.decode('ascii','replace').strip(),
                         'boot_crc32':f'{boot_crc:08x}','inf_size':size,'inf_first_line':lines[0],
                         'inf_options':lines[1:],'common_hashes':common,
                         'file_count':len(index),'ev_se_count':len(ev_ids),'ev_id_range':[min(ev_ids),max(ev_ids)] if ev_ids else [],
                         'ev_id_thousands':dict(sorted(collections.Counter(i//1000 for i in ev_ids).items())),
                         'sk2mv_cak_count':len(movie_ids),'sk2mv_id_range':[min(movie_ids),max(movie_ids)] if movie_ids else [],
                         'named_file_sizes':{n:s for n,(f,s) in index.items() if n in ('SAKURA.BIN','SAKURA5.INF','SKRA_ABS.TXT','SKRA_CPY.TXT','SKRA_BIB.TXT')}})
    option_sets={tuple(r['inf_options']) for r in rows}
    if len(option_sets)!=1: raise SystemExit('config options differ across discs')
    print(json.dumps({'discs':rows,'chapter_to_disc_map':chapter_map,'assertions':{'three_disc_labels':len(rows)==3,
        'labels_are_21_22_23':sorted(r['inf_first_line'] for r in rows)==['SAKURA21','SAKURA22','SAKURA23'],
        'remaining_inf_options_identical':len(option_sets)==1,
        'sakura_bin_hashes_equal':len({r['common_hashes']['SAKURA.BIN']['sha256'] for r in rows})==1}},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
