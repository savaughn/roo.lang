#!/usr/bin/env python3
"""Read existing ssrun RAM dumps; emit metadata only, no game bytes."""
import argparse,hashlib,json,struct
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('snapshots',nargs='+',type=Path);p.add_argument('--assets',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 catalog={}
 for f in a.assets.glob('*.CPK'):
  with f.open('rb') as fp:
   first=fp.read(8)
   if first[:4]!=b'FILM':continue
   n=struct.unpack_from('>I',first,4)[0];fp.seek(0);head=fp.read(n)
   catalog[hashlib.sha256(head).hexdigest()]=f.name
 out=[]
 for folder in a.snapshots:
  high=(folder/'high.bin').read_bytes();u=lambda addr:struct.unpack_from('>I',high,addr-0x06000000)[0]
  handle=u(0x06078898);context=u(handle);head=u(context+0x140)
  assert 0x06000000<=handle<0x06100000 and 0x06000000<=context<0x06100000
  r=dict(snapshot=folder.name,high_sha256=hashlib.sha256(high).hexdigest(),handle=f'0x{handle:08x}',context=f'0x{context:08x}',header_pointer=f'0x{head:08x}',context_words={f'0x{i:x}':u(context+i) for i in [0,4,0xc,0x20,0x24,0x38,0x3c,0x40,0x44,0x48,0x58,0xc8,0xcc,0x114,0x11c,0x12c,0x13c]})
  lo=folder/'low.bin'
  if lo.exists():
   low=lo.read_bytes();o=head-0x00200000;assert low[o:o+4]==b'FILM';n=struct.unpack_from('>I',low,o+4)[0];h=hashlib.sha256(low[o:o+n]).hexdigest()
   r.update(low_sha256=hashlib.sha256(low).hexdigest(),film_header_sha256=h,movie=catalog.get(h),timebase=struct.unpack_from('>I',low,o+56)[0],film_samples=struct.unpack_from('>I',low,o+60)[0])
  out.append(r)
 a.output.write_text(json.dumps(dict(evidence='Independent stock emulator snapshots; bytes read from existing dumps, not runtime hook validation',snapshots=out),indent=2)+'\n')
 for r in out:print(r['snapshot'],r.get('movie','header not dumped'),r['context_words']['0x40'],r['context_words']['0x58'])
if __name__=='__main__':main()
