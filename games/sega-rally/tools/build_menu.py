#!/usr/bin/env python3
"""Build the cumulative GS-9047 V1.000 menu and save-warning translation.

The Japanese lives in three BPE blocks of files/SCRL_SLT.DAT (see menu-map.json
and build/sega-rally/trace/prove.py). Only the text tiles of those blocks are
redrawn; every other byte of the file stays identical, every block stays at its
offset and inside its original stored span. The proven BACKUP.DAT warning is
also redrawn; save logic, runtime entry and palette selection are preserved.
"""
import argparse,collections,csv,hashlib,json,struct,subprocess,sys,zlib
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'tools'))
sys.path.insert(0,str(HERE))
from saturn_disc import Disc
from eng_fmap import serialize_pack,parse_pack,validate_replacements
from toolchain import tool
from bpe import dec,replace_blocks,stream_stack_depth,MAX_STACK
from build_save_warning import build_asset as build_save_warning
TILE=64 # bytes per 8bpp 8x8 tile

# Indices used by the Japanese art, confirmed against emulator screenshots (1:1 pixel
# correspondence of VRAM indices to rendered colours). Each box ramp is 16 greys;
# the soft indices blend the box background toward black; the footer ramp runs
# white (22) to dark red (29) and index 0 is transparent.
STYLE={
 'championship':dict(kind='box',bg=49,outline=1,ramp=range(33,49),soft=range(50,56)),
 'practice':dict(kind='box',bg=50,outline=1,ramp=range(17,33),soft=range(51,57)),
 'footer':dict(kind='footer',bg=0,core=22,ring=(27,29),ramp=range(22,30)),
}
# Placement (pixels inside the text region). Boxes: outline top row of each line.
FONT_DEFAULT='/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf'
BOX_LINE_TOPS=[0,17]
BOX_CAP=10
BOX_SPACING=1.0
BOX_X=3
# Fill levels (index into the 16-grey ramp, 0 = white) by position in a stroke.
BOX_LEVEL=dict(top=3,mid=1,bottom=0)
FOOTER_CAP=12
FOOTER_SPACING=1.5
FOOTER_TOP=0
FOOTER_GAP=(112,128) # no ink here in the top 8 rows (shared blank cells at map row 24)
SUPER=8

class Face:
 """Truetype face rasterised at SUPER x and box-filtered to a 1-bit mask."""
 def __init__(self,path,cap,spacing,thr=100):
  size=cap*SUPER
  for s in range(max(8,size-24),size+40):
   f=ImageFont.truetype(str(path),s)
   if abs(-f.getbbox('H',anchor='ls')[1]-cap*SUPER)<=SUPER//2:break
  self.font=f;self.cap=cap;self.spacing=spacing;self.thr=thr
 def width(self,text):
  return sum(self.font.getlength(c)/SUPER+self.spacing for c in text)-self.spacing
 def mask(self,w,h,pieces):
  """pieces: (text, x, baseline row); caps occupy rows baseline-cap .. baseline-1."""
  im=Image.new('L',(w*SUPER,h*SUPER),0);d=ImageDraw.Draw(im)
  for text,x,baseline in pieces:
   cx=x*SUPER
   for ch in text:
    d.text((cx,baseline*SUPER),ch,font=self.font,fill=255,anchor='ls')
    cx+=self.font.getlength(ch)+self.spacing*SUPER
  px=im.resize((w,h),Image.BOX).load()
  return [[px[x,y]>=self.thr for x in range(w)] for y in range(h)]

def grid_image(raw,layout,bg):
 """Index image of a layout region; shared (null) cells read as bg."""
 rows=layout['tiles'];h=len(rows)*8;w=len(rows[0])*8
 img=[[bg]*w for _ in range(h)]
 for ty,row in enumerate(rows):
  for tx,t in enumerate(row):
   if t is None:continue
   tile=raw[t*TILE:(t+1)*TILE]
   for y in range(8):
    for x in range(8):img[ty*8+y][tx*8+x]=tile[y*8+x]
 return img

def write_grid(raw,layout,img,bg):
 """Overwrite the layout's own tiles from img; return the set of tile numbers."""
 rows=layout['tiles'];touched=set()
 for ty,row in enumerate(rows):
  for tx,t in enumerate(row):
   cell=bytes(img[ty*8+y][tx*8+x] for y in range(8) for x in range(8))
   if t is None:
    if any(v!=bg for v in cell):raise ValueError('English ink falls on a shared blank tile at tile row %d col %d'%(ty,tx))
    continue
   if t in touched:raise ValueError('text tile %d is used twice in its layout'%t)
   raw[t*TILE:(t+1)*TILE]=cell;touched.add(t)
 return touched

def neighbours(mask,h,w,diag):
 out=[[False]*w for _ in range(h)]
 offs=[(1,0),(-1,0),(0,1),(0,-1)]+([(1,1),(1,-1),(-1,1),(-1,-1)] if diag else [])
 for y in range(h):
  for x in range(w):
   if mask[y][x]:continue
   out[y][x]=any(0<=y+dy<h and 0<=x+dx<w and mask[y+dy][x+dx] for dy,dx in offs)
 return out

def sample_box_style(jp,st):
 """Fill index by position in a stroke, measured on the Japanese tiles."""
 h=len(jp);w=len(jp[0]);ramp=set(st['ramp']);soft=set(st['soft'])
 allowed=ramp|soft|{st['bg'],st['outline']}
 stray=[v for row in jp for v in row if v not in allowed]
 if stray:raise ValueError('Japanese art uses unexpected indices %s'%sorted(set(stray)))
 isf=lambda y,x:0<=y<h and 0<=x<w and jp[y][x] in ramp
 table=collections.defaultdict(collections.Counter);softs=collections.Counter()
 for y in range(h):
  for x in range(w):
   v=jp[y][x]
   if v in soft:softs[v]+=1
   if v not in ramp:continue
   dt=0
   while dt<3 and isf(y-dt-1,x):dt+=1
   db=0
   while db<3 and isf(y+db+1,x):db+=1
   table[(dt,db)][v]+=1
 return {k:c.most_common(1)[0][0] for k,c in table.items()},softs.most_common(1)[0][0]

def box_art(lines,jp,st,face):
 """English lines drawn with indices sampled from the Japanese tiles; no resampling of indices."""
 h=len(jp);w=len(jp[0]);bg=st['bg']
 fill,soft=sample_box_style(jp,st)
 ramp=list(st['ramp']);used={v for row in jp for v in row}
 levels={k:ramp[v] for k,v in BOX_LEVEL.items()}
 missing=[v for v in levels.values() if v not in used]
 if missing:raise ValueError('fill indices %s do not occur in the Japanese art'%missing)
 pieces=[(t,BOX_X,top+1+face.cap) for t,top in zip(lines,BOX_LINE_TOPS)]
 F=face.mask(w,h,pieces)
 near4=neighbours(F,h,w,False)
 near8=neighbours([[F[y][x] or near4[y][x] for x in range(w)] for y in range(h)],h,w,True)
 img=[[bg]*w for _ in range(h)]
 for y in range(h):
  for x in range(w):
   if near8[y][x]:img[y][x]=soft
   if near4[y][x]:img[y][x]=st['outline']
   if F[y][x]:
    above=y>0 and F[y-1][x];below=y+1<h and F[y+1][x]
    img[y][x]=levels['mid'] if above and below else levels['top'] if below else levels['bottom']
 return img,F,fill,soft

def footer_art(pieces,st,face,w,h):
 F=face.mask(w,h,pieces)
 r1=neighbours(F,h,w,True)
 r2=neighbours([[F[y][x] or r1[y][x] for x in range(w)] for y in range(h)],h,w,True)
 img=[[st['bg']]*w for _ in range(h)]
 for y in range(h):
  for x in range(w):
   if r2[y][x]:img[y][x]=st['ring'][1]
   if r1[y][x]:img[y][x]=st['ring'][0]
   if F[y][x]:img[y][x]=st['core']
 return img,F

def ink_bbox(img,bg):
 ys=[y for y,row in enumerate(img) if any(v!=bg for v in row)]
 xs=[x for row in img for x,v in enumerate(row) if v!=bg]
 return (min(xs),min(ys),max(xs),max(ys)) if ys else None

def footer_pieces(parts,face,w,gap):
 """Left phrase ends before the shared blank gap, right phrase starts after it."""
 left,right=parts
 lw=face.width(left);rw=face.width(right)
 lx=gap[0]-3-lw # ink (with a 2 px outline) stays left of the gap
 rx=gap[1]+3
 base=FOOTER_TOP+2+face.cap
 if lx<2 or rx+rw>w-2:raise ValueError('footer English does not fit the text row')
 return [(left,lx,base),(right,rx,base)]

def preview(img,st,path,scale=6):
 h=len(img);w=len(img[0]);im=Image.new('RGB',(w,h))
 greys=[248,232,216,200,184,168,152,136,128,112,96,80,64,48,32,16]
 foot={22:(248,248,248),23:(240,200,200),24:(248,160,160),25:(248,120,120),26:(216,72,72),27:(216,48,40),28:(200,0,0),29:(160,8,8)}
 for y in range(h):
  for x in range(w):
   v=img[y][x]
   if st['kind']=='footer':c=foot.get(v,(72,104,160))
   elif v==st['outline']:c=(0,0,0)
   elif v in st['ramp']:g=greys[v-st['ramp'][0]];c=(g,g,g)
   elif v in st['soft']:
    f=(st['soft'][-1]-v+1)/(len(st['soft'])+1);c=tuple(int(k*f) for k in (248,248,64))
   else:c=(248,248,64) if st['bg']==49 else (64,216,112)
   im.putpixel((x,y),c)
 im.resize((w*scale,h*scale),Image.NEAREST).save(path)

def read_blocks(source,maps):
 """name -> dict(offset,stored,span,raw,stream); validates the container layout."""
 out={}
 for name,b in maps['blocks'].items():
  off=b['file_offset'];stored=struct.unpack_from('>I',source,off)[0]
  if stored!=b['stored']:raise ValueError('%s stored length differs from menu-map.json'%name)
  stream=source[off:off+4+stored];raw,sub=dec(stream)
  if len(raw)!=b['decoded']:raise ValueError('%s decoded length differs from menu-map.json'%name)
  out[name]=dict(offset=off,stored=stored,raw=raw,stream=stream,sub=sub)
 return out

def build(args):
 out=Path(args.out).resolve();out.mkdir(parents=True,exist_ok=True)
 font_path=Path(args.font)
 maps=json.loads((HERE.parent/'menu-map.json').read_text())
 asset=maps['asset']
 with Disc(args.image) as d:
  if d.identity()[0]!=b'GS-9047   V1.000':raise ValueError('requires GS-9047 V1.000')
  name,fad,size=next(r for r in d.files() if r[0]==asset['name'])
  source=d.file_bytes(fad,size)
  if len(source)!=asset['size'] or hashlib.sha256(source).hexdigest()!=asset['sha256']:raise ValueError('menu source revision mismatch')
  blocks=read_blocks(source,maps)
  with (HERE.parent/'menu.csv').open(newline='',encoding='utf-8') as stream:
   words={r['id']:r['english'].split('|') for r in csv.DictReader(stream)}
  box_face=Face(font_path,BOX_CAP,BOX_SPACING);foot_face=Face(font_path,FOOTER_CAP,FOOTER_SPACING)
  new={n:bytearray(b['raw']) for n,b in blocks.items()}
  touched={};audit_art={}
  for label in ('championship','practice'):
   layout=maps['layouts'][label];st=STYLE[label];raw=new[layout['block']]
   jp=grid_image(raw,layout,st['bg'])
   img,F,fill,soft=box_art(words[label],jp,st,box_face)
   touched[label]=write_grid(raw,layout,img,st['bg'])
   preview(img,st,out/(label+'-preview.png'))
   audit_art[label]=dict(ink=ink_bbox(img,st['bg']),soft_index=soft,fill_by_stroke={'%d,%d'%k:v for k,v in sorted(fill.items())})
  layout=maps['layouts']['footer'];st=STYLE['footer'];raw=new['footer']
  w=len(layout['tiles'][0])*8;h=len(layout['tiles'])*8
  img,F=footer_art(footer_pieces(words['controls'],foot_face,w,FOOTER_GAP),st,foot_face,w,h)
  touched['footer']=write_grid(raw,layout,img,st['bg'])
  preview(img,st,out/'footer-preview.png')
  audit_art['footer']=dict(ink=ink_bbox(img,0))
  # Re-encode each edited block into exactly its original stored span.
  replacement=bytearray(source);audit=[]
  for label,layout in maps['layouts'].items():
   block=layout['block'];b=blocks[block];raw=bytes(new[block])
   text=touched[label];first=maps['blocks'][block]['first_text_tile']
   if len(raw)!=len(b['raw']):raise ValueError('decoded length changed')
   for t in range(len(raw)//TILE):
    same=raw[t*TILE:(t+1)*TILE]==b['raw'][t*TILE:(t+1)*TILE]
    if t not in text and not same:raise ValueError('non-text tile %d of %s changed'%(t,block))
    if t<first and not same:raise ValueError('shared art tile %d of %s changed'%(t,block))
   enc=replace_blocks(b['stream'],raw,span=b['stored'])
   if len(enc)!=len(b['stream']):raise ValueError('block size changed')
   if dec(enc)[0]!=raw:raise ValueError('round trip mismatch')
   replacement[b['offset']:b['offset']+len(enc)]=enc
   audit.append({'block':block,'file_offset':b['offset'],'stored_original':b['stored'],'stored_new_with_padding':len(enc)-4,
                 'payload_before_padding':None,'text_tiles':len(text),'max_stack':stream_stack_depth(enc),'stack_limit':MAX_STACK})
  if len(replacement)!=len(source):raise ValueError('file allocation changed')
  # Everything outside the three block spans is byte-identical.
  spans=sorted((b['offset'],b['offset']+4+b['stored']) for b in blocks.values())
  pos=0
  for lo,hi in spans:
   if replacement[pos:lo]!=source[pos:lo]:raise ValueError('bytes outside edited blocks changed')
   pos=hi
  if replacement[pos:]!=source[pos:]:raise ValueError('bytes outside edited blocks changed')
  (out/name).write_bytes(replacement)
  gcc=tool('gcc');objcopy=tool('objcopy');nm=tool('nm')
  elf=out/'entry.elf';binary=out/'entry.bin'
  subprocess.run([str(gcc),'-m2','-nostartfiles','-nostdlib','-T',str(ROOT/'runtime/ldscript'),str(HERE.parent/'entry.S'),'-o',str(elf)],check=True)
  subprocess.run([str(objcopy),'-O','binary',str(elf),str(binary)],check=True)
  syms={r[2]:int(r[0],16)-0x02800000 for l in subprocess.check_output([str(nm),'-n',str(elf)],text=True).splitlines() if len(r:=l.split())==3}
  first_name,ffad,fsize=d.first();first=d.file_bytes(ffad,fsize);entry_addr=struct.unpack_from('>I',d.ip,0xf0)[0]
  blob=bytearray(binary.read_bytes())
  if not 0<len(blob)<=0x800000:raise ValueError('runtime exceeds BLOB allocation')
  struct.pack_into('>I',blob,syms['entry_address'],entry_addr);blob[syms['original_bytes']:syms['original_bytes']+12]=first[:12]
  binary.write_bytes(blob)
  parts={b'MTCH':d.identity()[0]+struct.pack('<IIII',d.identity()[1],zlib.crc32(first),ffad,fsize),b'ENTR':struct.pack('<IHHI',ffad,0,0,entry_addr)+first[:12],b'BLOB':struct.pack('<II',0x02800000,len(blob))+blob}
  replacements=[]
  for i in range((size+2047)//2048):
   old=d.read(fad+i);new_sector=bytearray(old);chunk=replacement[i*2048:(i+1)*2048];new_sector[:len(chunk)]=chunk
   if bytes(new_sector)!=old:replacements.append((fad+i,old,bytes(new_sector)))
  # Cumulative menu/save artwork, without changing save logic or language flags.
  backup_name,backup_fad,backup_size=next(r for r in d.files() if r[0]=='BACKUP.DAT')
  backup_source=d.file_bytes(backup_fad,backup_size)
  backup_edited,backup_audit=build_save_warning(backup_source,Face(font_path,10,.4),out,write_grid,neighbours)
  for i in range((backup_size+2047)//2048):
   old=d.read(backup_fad+i);new_sector=bytearray(old)
   chunk=backup_edited[i*2048:(i+1)*2048];new_sector[:len(chunk)]=chunk
   if bytes(new_sector)!=old:replacements.append((backup_fad+i,old,bytes(new_sector)))
  replacements.sort(key=lambda row:row[0])
  n=len(replacements)
  if not 0<n<=256:raise ValueError('FILE replacement count outside v1 bounds')
  table=bytearray(struct.pack('<I',n));data=bytearray()
  for f,old,new_sector in replacements:
   table+=struct.pack('<IIII',f,zlib.crc32(old),zlib.crc32(new_sector),4+n*16+len(data));data+=new_sector
  parts[b'FILE']=bytes(table+data)
  pack=serialize_pack(parts);version,sections=parse_pack(pack);validate_replacements(sections,version,d,ffad)
  output=out/'Sega Rally Championship (Japan).lang';output.write_bytes(pack)
  report={'scope':'SELECT GAME descriptions, select/confirm instruction, no-save startup warning, shared YES/NO artwork, and 80-block capacity notice','product_version':d.identity()[0].decode(),
          'asset':asset['name'],'source_sha256':asset['sha256'],'edited_file_sha256':hashlib.sha256(replacement).hexdigest(),
          'pack_sha256':hashlib.sha256(pack).hexdigest(),'replaced_sectors':n,'blocks':audit,'art':audit_art,
          'save_warning':backup_audit,'font':str(font_path),'font_sha256':hashlib.sha256(font_path.read_bytes()).hexdigest()}
  (out/'audit.json').write_text(json.dumps(report,indent=2)+'\n');print(output);print(json.dumps(report,indent=2))

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--image',required=True);p.add_argument('--out',required=True);p.add_argument('--font',default=FONT_DEFAULT);build(p.parse_args())
