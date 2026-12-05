#!/usr/bin/env python3
"""Reproduce synthetic lid/BIOS relaunch tests; no story-boundary or pack claim."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--out',type=Path,default=Path('build/sakura-wars-2/swap-research'))
p.add_argument('--run',action='store_true',help='Run the prepared local ssrun-swap, then validate logs')
a=p.parse_args()
root=a.out.resolve()
marker=b'SW2-RAM-SENTINEL'
results=[]
for first,second in ((1,2),(2,3)):
    out=root/f'lid-open-disc{first}-to{second}'
    if a.run:
        out.mkdir(parents=True,exist_ok=True)
        order=(first,second,6-first-second)
        cues=[next(Path(f'build/sakura-wars-2/disc{n}').glob('*.cue')).resolve() for n in order]
        playlist=root/f'disc{first}-first.m3u'
        playlist.write_text('\n'.join(map(str,cues))+'\n')
        sentinel=root/'sentinel.bin';sentinel.write_bytes(marker)
        cmd=[str(root/'ssrun-swap'),'--backend','stock','--cue',str(playlist),
             '--out',str(out),'--seconds','115' if first==1 else '90','--cart','saroo',
             '--load',f'0x0287f000:{sentinel}@18','--press','55:start',
             '--press','65:start','--press','75:start','--dump',f'0x06000000:0x100000:{out}/highram.bin']
        env={'SW2_MEDIA_EVENTS':'40:0:0,45:2:1'}
        (out/'command.json').write_text(json.dumps({'argv':cmd,'env':env},indent=2)+'\n')
        with (out/'stdout.log').open('w') as so,(out/'stderr.log').open('w') as se:
            subprocess.run(cmd,env=dict(os.environ,**env),stdout=so,stderr=se,check=True)
    lines=(out/'media-events.txt').read_text().splitlines()
    samples=[]
    for line in lines:
        m=re.fullmatch(r'sample ([0-9.]+) pc=(\w+) pr=(\w+) inf=(\w+) sentinel=(\w+) entry=(\w+)',line)
        if m:
            t,pc,pr,inf,sentinel,entry=m.groups()
            samples.append({'t':float(t),'pc':pc,'pr':pr,'inf':inf,'sentinel':sentinel,'entry':entry})
    assert len(samples)>=6, lines
    assert bytes.fromhex(samples[0]['inf'])==f'SAKURA2{first}'.encode()
    assert bytes.fromhex(samples[2]['inf'])==bytes(8)
    assert bytes.fromhex(samples[2]['entry'])==bytes(16)
    assert bytes.fromhex(samples[4]['inf'])==f'SAKURA2{second}'.encode()
    assert bytes.fromhex(samples[5]['inf'])==f'SAKURA2{second}'.encode()
    assert all(bytes.fromhex(s['sentinel'])==marker for s in samples)
    results.append({'from_disc':first,'to_disc':second,'samples':samples,
                    'scope':'Stock CD backend, synthetic lid events during startup/title, emulated SAROO RAM sentinel; no boundary save or English pack'})
summary={'results':results,'assertions':'PASS; initial identity -> cleared work RAM after lid open -> next-disc identity after BIOS relaunch; cartridge sentinel survives in this emulator model'}
(root/'checked-media-events.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
