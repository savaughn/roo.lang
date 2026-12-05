#!/usr/bin/env python3
"""Revision-checked static interface probe. Emits metadata, never game payloads."""
import argparse, hashlib, json, struct
from pathlib import Path
BASE = 0x06004000
SHA = '8ac77dc754c8bda09c1e96472cf5909902243e2376d2c9eb02dfda09137688b2'
SITES = {
 'entry': (0x06004000, 'df0ae0f0600c6ff2d30a400ee1a44108'),
 'ascii_names': (0x06010560, '6044600c20088d03300c2501aff87502'),
 'cursor': (0x060104cc, '91180012001d440045184501610cd008'),
 'sync_load': (0x06046a84, '2f862f962fa64f224f1268536a63d025'),
 'open': (0x0604674c, '2f862f962fa64f22d1206212913d6823'),
 'main_sprite_load': (0x06040292, 'd754d654d055e500400be415'),
 'sound_bank_load': (0x0604151a, 'd739d8396683e500d039400be403'),
}
def main():
 p=argparse.ArgumentParser();p.add_argument('--prg',type=Path,required=True);p.add_argument('--manifest',type=Path,default=Path('games/evangelion/research/files.json'));p.add_argument('--out',type=Path);a=p.parse_args()
 b=a.prg.read_bytes(); sha=hashlib.sha256(b).hexdigest()
 manifest=json.loads(a.manifest.read_text()); expected=next(x['sha256'] for x in manifest if x['name']=='0000.PRG')
 assert len(b)==427200 and sha==expected==SHA, 'Unsupported executable'
 sites=[]
 for name,(addr,guard) in SITES.items():
  actual=b[addr-BASE:addr-BASE+len(bytes.fromhex(guard))];assert actual.hex()==guard,(name,actual.hex())
  sites.append(dict(name=name,address=hex(addr),offset=hex(addr-BASE),guard=guard))
 loads=[]
 for fid,name,size,dst in [(3,'1000.CPK',0x17334,0x06089000),(21,'2005.CPK',0x6d040,0x25c0e1c0),(55,'2039.CPK',0x2000,0x25e60000)]:
  index=next(i for i,f in enumerate(manifest) if f['name']==name);assert index+2==fid and manifest[index]['size']==size
  loads.append(dict(file_id=fid,iso_index=index,name=name,bytes=size,destination=hex(dst)))
 refs=[]
 for off in range(0,len(b)-1,2):
  op=struct.unpack_from('>H',b,off)[0]
  if op>>12==0xd:
   pool=((BASE+off+4)&~3)+(op&255)*4
   q=pool-BASE
   if 0<=q<=len(b)-4 and struct.unpack_from('>I',b,q)[0]==0x06046a84:refs.append(dict(pc=hex(BASE+off),pool=hex(pool)))
 result=dict(executable_sha256=sha,executable_bytes=len(b),load_base=hex(BASE),load_end_exclusive=hex(BASE+len(b)),evidence='Static guarded instruction and literal analysis; no execution assertions',sites=sites,loads=loads,sync_loader_literal_references=refs)
 output=json.dumps(result,indent=2)+'\n'
 if a.out:a.out.write_text(output)
 else:print(output,end='')
if __name__=='__main__':main()
