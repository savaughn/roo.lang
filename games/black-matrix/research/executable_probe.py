#!/usr/bin/env python3
"""Revision-locked read-only Black/Matrix executable structural probe.
Writes hashes, addresses and call-site metadata only; no extracted game bytes.
"""
import argparse, hashlib, json, struct, sys
from pathlib import Path
BASE=0x06008400
SHA='038136d962e55b85751e64e8e61e348eaafc0b0443a15d6a6f29e74e877f1c37'
SPANS=[('archive_header_init',0x603e1d0,244),('archive_header_read',0x603e330,172),('polled_member_load',0x603e3dc,356),('blocking_member_load',0x603e574,34),('member_selection',0x603e75e,230),('glyph_expansion',0x603eaee,248),('scenario_dispatch',0x6062cf6,116),('scenario_load_opcode',0x6063380,84),('message_opcode20',0x6063424,86),('message_init',0x604c9c8,52),('message_count_init',0x604cf20,56),('message_token_loop_prefix',0x604d098,256),('bulk_glyph_build',0x604f2b0,282)]
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cue',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--lowram-dump',type=Path);a=p.parse_args()
 sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'tools'))
 from saturn_disc import Disc
 with Disc(a.cue) as d:
  fs={n:(f,z)for n,f,z in d.files()};b=d.file_bytes(*fs['1ST.BIN']);sha=hashlib.sha256(b).hexdigest()
  if sha!=SHA or d.ip[0x20:0x30]!=b'T-20113G  V1.000':raise ValueError('Wrong revision')
  assert struct.unpack_from('>I',d.ip,0xf0)[0]==BASE
  u32=lambda address:struct.unpack_from('>I',b,address-BASE)[0]
  names=['SYSTEM.DAT','SCENARIO.DAT','PARAMETA.DAT','SOUND.DAT','MAP.DAT','FACE.DAT','GRAPHIC.DAT','CHAR.DAT','EVENT.DAT','MINIGAME.DAT','PCM1.DAT','PCM2.DAT']
  table=[u32(0x607b008+4*i) for i in range(24)]
  assert table[20:23]==[0x6063424,0x606347a,0x60634d0]
  assert u32(0x603ec08)==0x20214000
  rows=[]
  for label,address,size in SPANS:
   literals=[BASE+i for i in range(0,len(b)-3,4) if struct.unpack_from('>I',b,i)[0]==address]
   pc_loads=[]
   for i in range(0,len(b)-1,2):
    ins=struct.unpack_from('>H',b,i)[0]
    if ins>>12!=13:continue
    pool=((BASE+i+4)&~3)+4*(ins&255)
    if BASE<=pool<=BASE+len(b)-4 and u32(pool)==address:pc_loads.append(hex(BASE+i))
   rows.append({'label':label,'address':hex(address),'span_bytes':size,'span_sha256':hashlib.sha256(b[address-BASE:address-BASE+size]).hexdigest(),'aligned_literal_addresses':[hex(x)for x in literals],'pc_relative_load_candidates':pc_loads})
  r={'target':{'product':'T-20113G','version':'V1.000','ip_date':'19980629','executable':'1ST.BIN','fad':fs['1ST.BIN'][0],'bytes':len(b),'load_address':hex(BASE),'sha256':sha},'evidence':'offline structural and instruction inspection; no hook validated','functions':rows,'archive_categories':dict(enumerate(names)),'scenario_opcode_handlers_0_to_23':[hex(x)for x in table],'assertions':['matching executable SHA256','IP load address','scenario opcode20..22 table','glyph source base literal'],'cautions':['linear disassembly literal loads can include data misdecoded as code','function labels and ABI inferred from instructions; no safe patch established','message text pointer doubles as VM continuation and requires original continuation preservation']}
  if a.lowram_dump:
   ram=a.lowram_dump.read_bytes()
   if len(ram)!=256*1024:raise ValueError('Expected 256KiB dump based at 0x00200000')
   system=d.file_bytes(*fs['SYSTEM.DAT']);off,sectors=struct.unpack_from('>HH',system,16+4*5);font=system[off*2048:(off+sectors)*2048]
   scenario=d.file_bytes(*fs['SCENARIO.DAT']);matches=[]
   for i in range(struct.unpack_from('>H',scenario,8)[0]):
    off,sectors=struct.unpack_from('>HH',scenario,16+4*i);member=scenario[off*2048:(off+sectors)*2048]
    if len(member)<=len(ram)-0x4000 and member==ram[0x4000:0x4000+len(member)]:matches.append(i)
   r['optional_emulator_dump_comparison']={'dump_sha256':hashlib.sha256(ram).hexdigest(),'font_source_bytes':len(font),'font_source_sha256':hashlib.sha256(font).hexdigest(),'raw_SYSTEM_member5_equals_RAM_0x00214000':font==ram[0x14000:0x14000+len(font)],'raw_SCENARIO_members_equal_RAM_0x00204000':matches,'scope':'byte equivalence only; no message display or hook validation'}
 a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps({'out':str(a.out),'target':r['target'],'checks':len(r['assertions'])}))
if __name__=='__main__':main()
