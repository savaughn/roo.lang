#!/usr/bin/env python3
"""Revision-bound GS-9051 stream catalog; no payload in JSON. Uses ISO unit/gap.
Extracted copyrighted assets, if requested, stay in a caller-selected local folder.
"""
import argparse, collections, hashlib, json, math, struct, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'tools'))
from saturn_disc import Disc

def u32(b,o): return struct.unpack_from('>I',b,o)[0]
def bcd(v):
    assert (v&15)<10 and v>>4<10
    return (v>>4)*10+(v&15)
def fad(b):return (bcd(b[12])*60+bcd(b[13]))*75+bcd(b[14])
def records(d):
    p=d.read(166);r=p[156:190];raw=d.file_bytes(struct.unpack_from('<I',r,2)[0]+150,struct.unpack_from('<I',r,10)[0]);i=0
    while i<len(raw):
        n=raw[i]
        if not n:i=(i//2048+1)*2048;continue
        r=raw[i:i+n];i+=n;name=r[33:33+r[32]]
        if name in (b'\0',b'\1'):continue
        assert not r[25]&2,'Flat target expected'
        yield dict(name=name.decode('ascii').split(';')[0],fad=struct.unpack_from('<I',r,2)[0]+150,size=struct.unpack_from('<I',r,10)[0],unit=r[26],gap=r[27])
def film(b):
    assert b[:4]==b'FILM' and b[16:20]==b'FDSC' and b[48:52]==b'STAB'
    head=u32(b,4);n=u32(b,60);hz=u32(b,56)
    assert head==64+16*n and hz
    chunks=[struct.unpack_from('>IIII',b,64+16*i) for i in range(n)]
    assert all(head+off+size<=len(b) for off,size,t,d in chunks)
    v=[(off,size,t&0x7fffffff,d) for off,size,t,d in chunks if t!=0xffffffff]
    return dict(kind='FILM',version=b[8:12].decode(),codec=b[24:28].decode(),width=u32(b,32),height=u32(b,28),header_bytes=head,clock_hz=hz,chunks=n,video_chunks=len(v),duration_seconds=max((t+d for off,size,t,d in v),default=0)/hz,max_chunk_bytes=max(size for off,size,t,d in chunks),audio_channels=b[37],audio_bits=b[38],audio_compression=b[39])
def aiff(b):
    assert b[:4]==b'FORM' and b[8:12]==b'AIFF' and b[12:16]==b'COMM'
    rate=b[28:38];sgnexp=int.from_bytes(rate[:2],'big');mant=int.from_bytes(rate[2:],'big');hz=math.ldexp(mant,(sgnexp&0x7fff)-16383-63)
    assert b[38:42]==b'APCM'
    return dict(kind='AIFF/APCM',form_bytes=u32(b,4)+8,channels=int.from_bytes(b[20:22],'big'),declared_sample_frames=u32(b,22),bits=int.from_bytes(b[26:28],'big'),sample_rate=hz,apcm_chunk_bytes=u32(b,42))
def main():
    ap=argparse.ArgumentParser();ap.add_argument('cue',type=Path);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--extract',type=Path);a=ap.parse_args()
    # This exact disc has a second MODE2 track. Resolve its path from its CUE;
    # first raw MSF supplies absolute FAD, including the 225-sector pregap.
    import re
    cue=a.cue.read_text();matches=re.findall(r'FILE "([^"]+)" BINARY\s+TRACK \d+ MODE2/2352',cue)
    assert len(matches)==1
    tr=a.cue.parent/matches[0];fp=tr.open('rb');first=fp.read(2352);base=fad(first)
    rows=[]
    with Disc(a.cue) as d:
        assert d.identity()[0]==b'GS-9051   V1.005'
        for r in records(d):
            if r['fad']<base: continue
            count=(r['size']+2047)//2048;parts=[];channels=collections.Counter()
            for k in range(count):
                pos=r['fad']+(k//r['unit'])*(r['unit']+r['gap'])+k%r['unit'] if r['unit'] else r['fad']+k
                fp.seek((pos-base)*2352);s=fp.read(2352)
                assert len(s)==2352 and s[15]==2 and fad(s)==pos
                assert s[16:20]==s[20:24],'Subheader copies differ'
                channels[s[17]]+=1;parts.append(s[24:2072])
            b=b''.join(parts)[:r['size']];r['sha256']=hashlib.sha256(b).hexdigest();r['sector_channels']=dict(channels)
            r.update(film(b) if b.startswith(b'FILM') else aiff(b))
            if a.extract:
                a.extract.mkdir(parents=True,exist_ok=True);dest=a.extract/r['name']
                if dest.exists():assert dest.read_bytes()==b
                else:dest.write_bytes(b)
            rows.append(r)
    exe=(Path(__file__).resolve().parents[3]/'build/evangelion/files/0000.PRG').read_bytes()
    assert hashlib.sha256(exe).hexdigest()=='8ac77dc754c8bda09c1e96472cf5909902243e2376d2c9eb02dfda09137688b2'
    sites={hex(v):exe[v-0x6004000:v-0x6004000+12].hex() for v in [0x6042824,0x6042914,0x6042aa4,0x6042afa,0x6043028,0x6043046,0x6043090,0x6043138,0x604315c,0x6043174,0x6043196,0x60431a0,0x6045efc,0x6046148,0x604b732]}
    cpk=[r for r in rows if r['kind']=='FILM'];adp=[r for r in rows if r['kind']=='AIFF/APCM']
    result=dict(identity='GS-9051 V1.005',track2_base_fad=base,track2_raw_bytes=tr.stat().st_size,summary=dict(streams=len(rows),movies=len(cpk),audio_files=len(adp),movie_bytes=sum(r['size'] for r in cpk),audio_bytes=sum(r['size'] for r in adp),movie_seconds=sum(r['duration_seconds'] for r in cpk),max_movie_bytes=max(r['size'] for r in cpk),max_header_bytes=max(r['header_bytes'] for r in cpk),max_video_chunk_bytes=max(r['max_chunk_bytes'] for r in cpk),resolutions=dict(collections.Counter(f"{r['width']}x{r['height']}" for r in cpk))),static_guards=sites,streams=rows)
    a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result['summary'],indent=2))
if __name__=='__main__':main()
