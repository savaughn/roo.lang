#!/usr/bin/env python3
"""Assert native SW2 disc-number, mismatch and reload paths; metadata only."""
import hashlib,json,struct,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'tools'))
from saturn_disc import Disc
checks={
 0x060053d4:'2fe66ef3d1016010000b6ef6', # reads INF digit
 0x060082e2:'d616d416d117410be508', # filename read, size 8
 0x0601f6a2:'300cd128011d31208b24', # chapter table and mismatch
 0x0601f6f6:'d11562127211e11b2210', # task state1b
 0x0600ce82:'d60fd517d418d110410b0009d117410b64a3', # loadETC,call00204020
 0x0600a510:'e76bd205d305612577ff471523118dfa7302', # install 107 words copier
 0x06075222:'46158b05614676ff461525128dfa7504', # longword copy
}
results=[]
for number in (1,2,3):
 cue=next(Path(f'build/sakura-wars-2/disc{number}').glob('*.cue'))
 with Disc(cue) as d:
  files={n:(f,s) for n,f,s in d.files()}
  read=lambda n:d.file_bytes(*files[n])
  b=read('SAKURA.BIN'); inf=read('SAKURA5.INF');etc=read('SAKURA1/ETCPRG.BIN')
  for addr,expected in checks.items():
   got=b[addr-0x06005000:addr-0x06005000+len(bytes.fromhex(expected))].hex()
   assert got==expected,(hex(addr),got)
  assert inf[:8]==f'SAKURA2{number}'.encode()
  assert etc[0x70:0x74]==struct.pack('>I',0x00207d04)
  assert etc[0x3d94:0x3daa].hex()=='d110d611e57f410be400d11062127211e1092210e107'
  table=list(struct.unpack_from('>100H',b,0x75ba0))
  assert table==[1]*36+[2]*40+[3]*17+[2]*2+[1]+[3]*4
  results.append({'disc':number,'cue':str(cue.resolve()),'inf_first8':inf[:8].decode(),
    'executable_sha256':hashlib.sha256(b).hexdigest(),'etc_sha256':hashlib.sha256(etc).hexdigest(),
    'checks':{hex(a):v for a,v in checks.items()},'normal_chapter_map':{'0-35':1,'36-75':2,'76-92':3},
    'special_chapter_map':dict(zip(range(93,100),table[93:])),'status':'static control flow; no boundary save/load execution'})
print(json.dumps(results,indent=2))
