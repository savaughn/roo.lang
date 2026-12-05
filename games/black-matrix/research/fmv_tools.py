#!/usr/bin/env python3
"""Black/Matrix Track 2 FMV tools.

Track 2 is MODE2/2352 (Form 1, 2048 user bytes at +24 of each raw sector).

Commands
  list                      AVI clips in Track 2: FAD, sector, RIFF size, extent size
  extract [--names ...]     copy AVIs to build/black-matrix/graphics/fmv/
  frames  [--names ...]     sample frames every --step seconds (ffmpeg) into <out>/frames/<clip>/
  tm1-selftest              re-encode the decoded frames of --clip with the local TrueMotion 1 encoder
                            (lossless-to-original check, size vs original)
  proto-chap02              composite English cards over CHAP02 and re-encode (see proto_chap02)

TrueMotion 1 encoder (this file): keyframe-only, compression 8 (RGB16H 2x2), deltaset 0, vector
table pc_tbl2 (the exact stream parameters of every Black/Matrix clip).  Decoder semantics follow
FFmpeg libavcodec/truemotion1.c (LGPL; table data copied from truemotion1data.h).  Stage 1 picks
closed-loop per-application delta entries (plus an optional 5x "escape" entry); stage 2 packs them
into the 255 table vectors with an exact DP, so a representable frame (e.g. any original frame)
re-encodes losslessly in <= its original size.  Game video and frames are local build products;
never commit them.
"""
import argparse, json, os, struct, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

SEC = 2352
T2 = '/tmp/blackmatrix-rerelease/Black-Matrix (Japan) (Rerelease) (Track 2).bin'
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
OUT = os.path.normpath(os.path.join(HERE, '..', '..', '..', 'build', 'black-matrix', 'graphics', 'fmv'))
NAMES = ['OPDEMO', 'OPENING', 'PROLOGUE'] + ['CHAP%02d' % i for i in range(2, 11)] + \
    ['EPILOGUE', 'STAFF'] + ['ENDING_' + c for c in 'ABCDEF']
FONT = '/System/Library/Fonts/Supplemental/Georgia Bold.ttf'
W, H = 288, 192

# ---------------------------------------------------------------- Track 2 access


def scan(path=T2):
    """One dict per AVI in track-file order (FAD = file sector + 149100 - 225)."""
    out = []
    with open(path, 'rb') as f:
        n = os.path.getsize(path) // SEC
        for s in range(n):
            f.seek(s * SEC + 24)
            d = f.read(12)
            if d[:4] == b'RIFF' and d[8:12] == b'AVI ':
                out.append((s, int.from_bytes(d[4:8], 'little')))
    if len(out) != len(NAMES):
        raise SystemExit('unexpected AVI count %d' % len(out))
    res = []
    for i, (name, (s, sz)) in enumerate(zip(NAMES, out)):
        nxt = out[i + 1][0] if i + 1 < len(out) else n
        res.append(dict(name=name, sector=s, fad=s + 149100 - 225, riff_size=sz, file_size=sz + 8,
                        extent_sectors=nxt - s, extent_bytes=(nxt - s) * 2048))
    return res


def read_extent(path, sector, nbytes):
    buf = bytearray()
    with open(path, 'rb') as f:
        for s in range((nbytes + 2047) // 2048):
            f.seek((sector + s) * SEC + 24)
            buf += f.read(2048)
    return bytes(buf[:nbytes])


# ---------------------------------------------------------------- AVI helpers

def avi_chunks(d):
    """[(id, payload_offset, size)] of the movi list."""
    off = 12
    while off < len(d):
        cid, sz = d[off:off + 4], struct.unpack('<I', d[off + 4:off + 8])[0]
        if cid == b'LIST' and d[off + 8:off + 12] == b'movi':
            p, chunks = off + 12, []
            while p < off + 8 + sz:
                c, s = d[p:p + 4], struct.unpack('<I', d[p + 4:p + 8])[0]
                chunks.append((c, p + 8, s))
                p += 8 + s + (s & 1)
            return chunks
        off += 8 + sz + (sz & 1)
    raise ValueError('no movi list')


def tm1_header_size(b):
    return ((b >> 5) | (b << 3)) & 0x7f


def read_avi_info(path):
    """(bytes, [(payload offset, size)] video frames, header sizes, stream params)."""
    d = open(path, 'rb').read()
    frames = [(o, s) for c, o, s in avi_chunks(d) if c == b'00dc']
    hdrs = [tm1_header_size(d[o]) if sz else 0 for o, sz in frames]
    nzi = [i for i, f in enumerate(frames) if f[1]]
    o1 = frames[nzi[1]][0]
    hb = bytes(d[o1 + i] ^ d[o1 + i + 1] for i in range(1, hdrs[nzi[1]]))
    params = dict(compression=hb[0], deltaset=hb[1], vectable=hb[2], height=struct.unpack('<H', hb[3:5])[0],
                  width=struct.unpack('<H', hb[5:7])[0], flags=hb[11])
    return d, frames, hdrs, params


def build_avi(orig_path, streams, out_path):
    """Replace video index streams (None = keep original frame bytes). Each chunk is padded with 01..FF
    to its original size, so chunk layout, audio interleave and file size stay identical."""
    d, frames, hdrs, _ = read_avi_info(orig_path)
    res = bytearray(d)
    for (o, s), h, st in zip(frames, hdrs, streams):
        if st is None:
            continue
        if h + len(st) > s:
            raise ValueError('frame stream %d > %d' % (h + len(st), s))
        body = bytes(d[o:o + h]) + st
        if len(body) < s:
            body += b'\x01' * (s - len(body) - 1) + b'\xff'
        res[o:o + s] = body
    open(out_path, 'wb').write(res)


def write_index(d, res, i1, ents):
    """Write the rewritten chunk index to idx1 and to the front 'iddx' copy.  These AVIs carry a second copy of
    idx1 as an 'iddx' chunk before movi (offset 4084, inside the 22 header sectors the game reads first), and the
    game's player reads that copy, not idx1.  With iddx left stale after resizing, the subtitled PROLOGUE trapped
    in the TrueMotion decode path (SH-2 exception loop at 0x06000956, PR 0x0609e940) at interval 16; the same file
    with iddx = idx1 plays through.  Both copies must match the movi list."""
    n = len(ents)
    a = d.find(b'iddx', 0, d.find(b'movi'))
    if a >= 0:
        if struct.unpack('<I', d[a + 4:a + 8])[0] != 16 * n or d[a + 8:a + 8 + 16 * n] != d[i1 + 8:i1 + 8 + 16 * n]:
            raise ValueError('iddx is not a copy of idx1')
    for j, e in enumerate(ents):
        b = struct.pack('<4sIII', *e)
        res[i1 + 8 + 16 * j:i1 + 24 + 16 * j] = b
        if a >= 0:
            res[a + 8 + 16 * j:a + 24 + 16 * j] = b


def build_avi_pooled(orig_path, streams, pools, out_path):
    """Like build_avi, but `pools` {leader video index: [follower video indices]} moves each follower's payload
    bytes into its leader (followers become zero-size "repeat previous frame" chunks, as the ENDING clips already
    use).  Followers must directly follow the leader in the movi list (no audio chunk in between), so every
    audio chunk and every chunk outside a pool keeps its exact offset; idx1 is rewritten to match and the file
    size is unchanged."""
    d, frames, hdrs, _ = read_avi_info(orig_path)
    res = bytearray(d)
    ch = avi_chunks(d)
    vid = [j for j, c in enumerate(ch) if c[0] == b'00dc']        # video index -> chunk index
    movi = d.find(b'movi')
    i1 = d.find(b'idx1', ch[-1][1] + ch[-1][2])
    ents = [list(struct.unpack('<4sIII', d[i1 + 8 + 16 * j:i1 + 24 + 16 * j])) for j in range(len(ch))]
    if any(e[0] != c[0] or e[3] != c[2] or e[2] != c[1] - 8 - movi for e, c in zip(ents, ch)):
        raise ValueError('idx1 does not match the movi chunks')
    followers = {f_ for fs in pools.values() for f_ in fs}
    for v, (o, sz) in enumerate(frames):
        if v in followers:
            continue
        st = streams[v]
        if v in pools:
            fs = pools[v]
            if [vid[f_] for f_ in fs] != list(range(vid[v] + 1, vid[v] + 1 + len(fs))):
                raise ValueError('pool %d: followers %r are not the next chunks' % (v, fs))
            if any(frames[f_][1] & 1 for f_ in [v] + fs):
                raise ValueError('odd chunk size in pool')
            cap = sz + sum(frames[f_][1] for f_ in fs)
            body = bytes(d[o:o + hdrs[v]]) + st
            if len(body) > cap:
                raise ValueError('pooled frame stream %d > %d' % (len(body), cap))
            body += b'\x01' * (cap - len(body) - 1) + b'\xff'
            res[o - 4:o] = struct.pack('<I', cap)
            res[o:o + cap] = body
            p_ = o + cap
            ents[vid[v]][3] = cap
            for f_ in fs:
                res[p_:p_ + 8] = b'00dc' + struct.pack('<I', 0)
                ents[vid[f_]][2] = p_ - movi
                ents[vid[f_]][3] = 0
                ents[vid[f_]][1] = 2                                   # flags of the original zero-size chunks
                p_ += 8
            continue
        if st is None:
            continue
        if hdrs[v] + len(st) > sz:
            raise ValueError('frame stream %d > %d' % (hdrs[v] + len(st), sz))
        body = bytes(d[o:o + hdrs[v]]) + st
        if len(body) < sz:
            body += b'\x01' * (sz - len(body) - 1) + b'\xff'
        res[o:o + sz] = body
    write_index(d, res, i1, ents)
    if len(res) != len(d):
        raise ValueError('pooled AVI size changed')
    open(out_path, 'wb').write(res)


def build_avi_resized(orig_path, streams, sizes, out_path):
    """Like build_avi, but `sizes` {video index: new payload size} re-splits the bytes of runs of adjacent video
    chunks (no audio chunk inside a run): size 0 makes a zero-size "repeat previous frame" chunk (as the ENDING
    clips already use), and its bytes go to the other frames of the run.  Each run keeps its total length, so every
    audio chunk and every chunk outside a run keeps its exact offset; idx1 is rewritten and the file size is
    unchanged."""
    d, frames, hdrs, _ = read_avi_info(orig_path)
    res = bytearray(d)
    ch = avi_chunks(d)
    vid = [j for j, c in enumerate(ch) if c[0] == b'00dc']
    movi = d.find(b'movi')
    i1 = d.find(b'idx1', ch[-1][1] + ch[-1][2])
    ents = [list(struct.unpack('<4sIII', d[i1 + 8 + 16 * j:i1 + 24 + 16 * j])) for j in range(len(ch))]
    if any(e[0] != c[0] or e[3] != c[2] or e[2] != c[1] - 8 - movi for e, c in zip(ents, ch)):
        raise ValueError('idx1 does not match the movi chunks')
    nzflag = next(e[1] for e, c in zip(ents, ch) if c[0] == b'00dc' and c[2])
    vs = sorted(sizes)
    runs, cur = [], []
    for v in vs:
        if cur and vid[v] == vid[cur[-1]] + 1:
            cur.append(v)
        else:
            if cur:
                runs.append(cur)
            cur = [v]
    if cur:
        runs.append(cur)
    for run in runs:
        if any(frames[v][1] & 1 or sizes[v] & 1 for v in run):
            raise ValueError('odd chunk size in a resized run')
        if sum(frames[v][1] for v in run) != sum(sizes[v] for v in run):
            raise ValueError('resized run changes its length')
        p_ = frames[run[0]][0] - 8
        for v in run:
            o, sz = frames[v]
            n = sizes[v]
            res[p_:p_ + 8] = b'00dc' + struct.pack('<I', n)
            if n:
                body = bytes(d[o:o + hdrs[v]]) + streams[v]
                if len(body) > n:
                    raise ValueError('resized frame stream %d > %d' % (len(body), n))
                if len(body) < n:
                    body += b'\x01' * (n - len(body) - 1) + b'\xff'
                res[p_ + 8:p_ + 8 + n] = body
            ents[vid[v]][1:] = [nzflag if n else 2, p_ - movi, n]
            p_ += 8 + n
    for v, (o, sz) in enumerate(frames):
        if v in sizes or streams[v] is None:
            continue
        if hdrs[v] + len(streams[v]) > sz:
            raise ValueError('frame stream %d > %d' % (hdrs[v] + len(streams[v]), sz))
        body = bytes(d[o:o + hdrs[v]]) + streams[v]
        if len(body) < sz:
            body += b'\x01' * (sz - len(body) - 1) + b'\xff'
        res[o:o + sz] = body
    write_index(d, res, i1, ents)
    if len(res) != len(d):
        raise ValueError('resized AVI size changed')
    open(out_path, 'wb').write(res)


# ---------------------------------------------------------------- TrueMotion 1 encoder
PC_TBL2_HEX = (
    '08000000000800000000081000000008010000000800100000080001000008000010000800000100'
    '08000000100800000001060000000610000006010000060010000600010006000001060000100600'
    '00020600002006201000060002010600201006020100061100000600200006000200062000000601'
    '10000602000006010002061000200600010206100100060010200610100006100001062000100602'
    '00010601010006010010060011000610000206000110060000110610001006010001060000220602'
    '01010610201006010201062010100601002006001001062110000610020106120100060120100601'
    '02000610200006001002060001200600022106000220060000120600002106201100060001010611'
    '10000600201206002011062010020602012006002211060010100602110006002110060002030620'
    '10010600120104110004002204200004011004022004002004020004100104001104020104022104'
    '00020420020401010410100410020422000410000401000421000412000400100420120401110400'
    '01040102041102041101041020042001042211040012042010042201040120040021041011042110'
    '04102204020304120104201104111004203004112004021004221004111104302004300004012204'
    '01120402110403020403000410210412200400000412210421110402220410120431000420200400'
    '03040202042220040121042102042112041122040030041211042022043120042130042202042222'
    '04203104130204031004111204001304210104120304130004131004021304300104121004221304'
    '03120431010430220400310401310402230401300411210422210401130410030422030430210421'
    '31043300041312041131043002041202041113041222042032041013042231042120040133043310'
    '04201304312204133004010304113304202104133104032204310204002402000210022002300240'
    '02500260020102110221023102410251026102020212022202320242025202620203021302230233'
    '02430253026302040214022402340244025402640205021502250235024502550265020602160226'
    '0236024602560266'
)

C_SOURCE = r'''/* Duck TrueMotion 1 keyframe encoder (compression 8 = RGB16H 2x2, deltaset 0, pc_tbl2), two stage:
 * 1) closed-loop per-application delta choice (base entry + optional 5x escape entry)
 * 2) exact-match DP packing of entries into the table's vectors.
 * usage: tm1enc2 pc_tbl2.bin W H N in.rgb555le caps.txt out.bin rec.rgb555le [lambda]
 * env WMAP=path: optional u8 W*H per frame importance map; distortion weight *= 1 + WMK*m/255 (WMK default 12),
 *   and rate control then keeps the passing ladder rung with the least *weighted* error (subtitle layer).
 * out.bin: per frame u32 size + index-stream bytes (4 trailing pad bytes). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <math.h>
static int W,H,NA;
static int vn[256]; static uint8_t ve[256][4];
static const int ydt[8]={0,-1,1,-3,3,-6,6,-6};
static const int cdt[8]={0,-1,1,-2,3,-4,5,-4};
static uint8_t *atype; static int *ay,*axp; static uint8_t *arow;
static uint16_t *rec; static const uint16_t *tgt;
static int single_idx[64],single_ent[64],nsingle;
static int8_t *ebase,*eesc; /* per-app entry byte (or -1) */
static int *eidx; /* row index used for escape */
static double WZ=0.3,WN=1.0,WE=2.0,TB=0.05; static int CHROMA_ROW1=1;
static double PW=0.0; static int PK=8; static float *wv; /* vertical persistence weight per pixel */
static int vec_lookup[4][1<<16]; /* n-1, packed entries -> row index (0 none) */
static inline int ch5(uint16_t p,int c){return c==0?(p>>10)&31:c==1?(p>>5)&31:p&31;}
static inline int pe(uint16_t o,uint16_t t){int dr=ch5(o,0)-ch5(t,0),dg=ch5(o,1)-ch5(t,1),db=ch5(o,2)-ch5(t,2);return dr*dr+dg*dg+db*db;}
/* candidate deltas set: base b (0..6) + escape e (-1 none or 0..6) -> value */
static inline int yval(int b,int e){return ydt[b]+(e>=0?5*ydt[e]:0);}
static inline int cval(int b,int e){return cdt[b]+(e>=0?5*cdt[e]:0);}
static int encode_entries(double lam){
  int32_t hp0=0,hp1=0,cr=0,cb=0; /* cr/cb: cumulative chroma part within hp (same for both lanes) */
  for(int a=0;a<NA;a++){
    if(arow[a]){hp0=hp1=0;cr=cb=0;}
    int y=ay[a],x=axp[a]*2;
    if(atype[a]==0){
      /* desired cumulative chroma shift S*: mean over lanes (and row y+1) of target chroma minus above-out chroma */
      double sr=0,sb=0;int cnt=0;
      for(int l=0;l<2;l++){
        uint32_t ab=y>0?rec[(y-1)*W+x+l]:0; int ac_r=ch5(ab,0)-ch5(ab,1),ac_b=ch5(ab,2)-ch5(ab,1);
        uint16_t t=tgt[y*W+x+l]; sr+=ch5(t,0)-ch5(t,1)-ac_r; sb+=ch5(t,2)-ch5(t,1)-ac_b;cnt++;
        if(CHROMA_ROW1&&y+1<H){t=tgt[(y+1)*W+x+l]; sr+=ch5(t,0)-ch5(t,1)-ac_r; sb+=ch5(t,2)-ch5(t,1)-ac_b;cnt++;}
      }
      sr/=cnt;sb/=cnt; double dr=sr-cr,db=sb-cb;
      /* flag 0 */
      double best=1e30;int bb1=0,bb2=0,be1=-1,be2=-1;
      for(int esc=0;esc<2;esc++){
        double e_r=1e30,e_b=1e30;int br=0,er=-1,bb=0,eb=-1;
        for(int b=0;b<7;b++)for(int e=(esc?0:-1);e<(esc?7:0);e++){
          double d=cval(b,e)-dr;d*=d; if(d<e_r){e_r=d;br=b;er=e;}
          d=cval(b,e)-db;d*=d; if(d<e_b){e_b=d;bb=b;eb=e;}
        }
        double wc=0.5*(wv[y*W+x]+wv[y*W+x+1]);
        double J=(e_r+e_b)*wc*2+(lam+TB)*((br==0&&bb==0&&!esc)?WZ:WN)+(esc?(lam+TB)*WE:0);
        if(J<best){best=J;bb1=br;bb2=bb;be1=er;be2=eb;}
      }
      ebase[a]=(bb1<<4)|bb2; eesc[a]=(be1>=0)?((be1<<4)|be2):-1;
      cr+=cval(bb1,be1);cb+=cval(bb2,be2);
      /* both lanes get chroma: r field += cr, b field += cb */
      int c=cval(bb1,be1)*1024+cval(bb2,be2); hp0+=c;hp1+=c;
    } else {
      uint32_t v=0; if(y>0) v=rec[(y-1)*W+x]|((uint32_t)rec[(y-1)*W+x+1]<<16);
      double best=1e30;int bb1=0,bb2=0,be1=-1,be2=-1;
      for(int esc=0;esc<2;esc++){
        double tot=0;int p[2],e[2];
        for(int l=0;l<2;l++){
          int32_t hp=l?hp1:hp0; uint16_t vl=l?(v>>16)&0xffff:v&0xffff; uint16_t t=tgt[y*W+x+l];
          double bl=1e30;int bp=0,be=-1;
          for(int b=0;b<7;b++)for(int ee=(esc?0:-1);ee<(esc?7:0);ee++){
            uint32_t o=(uint32_t)(vl+hp+yval(b,ee)*1057)&0xffff;
            double er=pe(o&0x7fff,t)*wv[y*W+x+l];
            if(((y&3)==0||(y&3)==2)&&y+1<H&&CHROMA_ROW1){uint16_t t2=tgt[(y+1)*W+x+l];
              int dr=(ch5(o,0)-ch5(o,1))-(ch5(t2,0)-ch5(t2,1)),db=(ch5(o,2)-ch5(o,1))-(ch5(t2,2)-ch5(t2,1));er+=dr*dr+db*db;}
            if(er<bl){bl=er;bp=b;be=ee;}
          }
          tot+=bl;p[l]=bp;e[l]=be;
        }
        double J=tot+(lam+TB)*(((p[0]==0&&p[1]==0)&&!esc)?WZ:WN)+(esc?(lam+TB)*WE:0);
        if(J<best){best=J;bb1=p[0];bb2=p[1];be1=e[0];be2=e[1];}
      }
      ebase[a]=(bb1<<4)|bb2; eesc[a]=(be1>=0)?((be1<<4)|be2):-1;
      hp0+=yval(bb1,be1)*1057; hp1+=yval(bb2,be2)*1057;
      uint32_t o=v+(uint32_t)hp0+((uint32_t)hp1<<16);
      rec[y*W+x]=o&0xffff; rec[y*W+x+1]=(o>>16)&0xffff;
    }
  }
  return 0;
}
/* ---- trellis (Viterbi) stage 1: per row, per lane/chroma chain, state = cumulative delta ---- */
#define CYR 40
#define NS (2*CYR+1)
typedef struct{int dy,b,e;} Tr;
static Tr tr_y[64],tr_c[64]; static int ntr_y,ntr_c,nesc_y,nesc_c; /* [0,nplain) plain, rest escape */
static int nplain_y,nplain_c;
static int TRELLIS=1,ITER=2,CLAMPSAFE=1; static long n_oor=0; static double BEAM=400;
static void build_tr(void){
  ntr_y=ntr_c=0;
  for(int b=0;b<7;b++){tr_y[ntr_y++]=(Tr){ydt[b],b,-1}; tr_c[ntr_c++]=(Tr){cdt[b],b,-1};}
  nplain_y=ntr_y;nplain_c=ntr_c;
  for(int b=0;b<7;b++)for(int e=1;e<7;e++){tr_y[ntr_y++]=(Tr){ydt[b]+5*ydt[e],b,e}; tr_c[ntr_c++]=(Tr){cdt[b]+5*cdt[e],b,e};}
}
static short bkS[1024][NS]; static unsigned char bkT[1024][NS];
/* chain Viterbi. mode 0 = luma lane, 1 = chroma R/B chain.  dd(xp,state) distortion supplied by callback arrays:
   cost[xp][ns] precomputed by caller.  other_zero[xp], other_esc[xp]: partner chain's choice for pair rate. */
static double *distbuf; /* [npair][NS] */
static int chain_viterbi(int npair,int mode,const uint8_t*ozero,const uint8_t*oesc,double lam,int*ob,int*oe,int*ocum){
  const Tr*T=mode?tr_c:tr_y; int nt=mode?ntr_c:ntr_y;
  double cur[NS],nxt[NS]; for(int i=0;i<NS;i++)cur[i]=1e300; cur[CYR]=0;
  double L=lam+TB;
  for(int xp=0;xp<npair;xp++){
    for(int i=0;i<NS;i++)nxt[i]=1e300;
    double best=1e300; for(int i=0;i<NS;i++)if(cur[i]<best)best=cur[i];
    for(int s=0;s<NS;s++){ double c=cur[s]; if(c>best+BEAM)continue;
      for(int t=0;t<nt;t++){
        int ns=s+T[t].dy; if(ns<0||ns>=NS)continue;
        int zero=(T[t].b==0&&T[t].e<0); int esc=T[t].e>=0;
        double rate=((zero&&ozero[xp])?WZ:WN)+((esc&&!oesc[xp])?WE:0);
        double v=c+distbuf[(size_t)xp*NS+ns]+L*rate;
        if(v<nxt[ns]){nxt[ns]=v;bkS[xp][ns]=s;bkT[xp][ns]=t;}
      }
    }
    memcpy(cur,nxt,sizeof cur);
  }
  int bs=0;for(int i=1;i<NS;i++)if(cur[i]<cur[bs])bs=i;
  double tot=cur[bs];
  for(int xp=npair-1;xp>=0;xp--){int t=bkT[xp][bs];ob[xp]=T[t].b;oe[xp]=T[t].e;ocum[xp]=bs-CYR;bs=bkS[xp][bs];}
  return (int)tot;
}
static int encode_entries_trellis(double lam){
  int a=0; static uint8_t zero0[1024],zero1[1024],esc0[1024],esc1[1024];
  int B0[1024],E0[1024],C0[1024],B1[1024],E1[1024],C1[1024];
  static int crc[1024],cbc[1024];
  int npair=W/2;
  for(int y=0;y<H;y++){
    int chroma=((y&3)==0||(y&3)==2)&&1; int a0=a;
    for(int xp=0;xp<npair;xp++){crc[xp]=cbc[xp]=0;}
    if(chroma){
      /* chroma chains: desired cumulative shift per pair */
      for(int ch=0;ch<2;ch++){
        for(int xp=0;xp<npair;xp++){
          int x=xp*2; double sum=0;int cnt=0; double wsum=0;
          for(int l=0;l<2;l++){
            uint32_t ab=y>0?rec[(y-1)*W+x+l]:0; int ac=ch==0?ch5(ab,0)-ch5(ab,1):ch5(ab,2)-ch5(ab,1);
            for(int rr=0;rr<2&&y+rr<H;rr++){ if(rr&&!CHROMA_ROW1)break; uint16_t t=tgt[(y+rr)*W+x+l];
              sum+=(ch==0?ch5(t,0)-ch5(t,1):ch5(t,2)-ch5(t,1))-ac; cnt++; }
            wsum+=wv[y*W+x+l];
          }
          double mean=sum/cnt, w=wsum/2;
          for(int ns=0;ns<NS;ns++){double d=mean-(ns-CYR);distbuf[(size_t)xp*NS+ns]=d*d*cnt*w;}
        }
        /* alternate with partner chain: ch0 (R) first with partner zero, then ch1 given ch0 */
        static uint8_t oz[1024],oe_[1024];
        if(ch==0){ for(int xp=0;xp<npair;xp++){oz[xp]=1;oe_[xp]=0;} chain_viterbi(npair,1,oz,oe_,lam,B0,E0,crc);
          for(int xp=0;xp<npair;xp++){zero0[xp]=(B0[xp]==0&&E0[xp]<0);esc0[xp]=E0[xp]>=0;} }
        else { chain_viterbi(npair,1,zero0,esc0,lam,B1,E1,cbc);
          for(int it=1;it<ITER;it++){
            for(int xp=0;xp<npair;xp++){zero1[xp]=(B1[xp]==0&&E1[xp]<0);esc1[xp]=E1[xp]>=0;}
            /* re-solve R given B: need R distortion again */
            for(int xp=0;xp<npair;xp++){int x=xp*2;double sum=0,wsum=0;int cnt=0;
              for(int l=0;l<2;l++){uint32_t ab=y>0?rec[(y-1)*W+x+l]:0;int ac=ch5(ab,0)-ch5(ab,1);
                for(int rr=0;rr<2&&y+rr<H;rr++){if(rr&&!CHROMA_ROW1)break;uint16_t t=tgt[(y+rr)*W+x+l];sum+=ch5(t,0)-ch5(t,1)-ac;cnt++;}
                wsum+=wv[y*W+x+l];}
              double mean=sum/cnt,w=wsum/2;
              for(int ns=0;ns<NS;ns++){double d=mean-(ns-CYR);distbuf[(size_t)xp*NS+ns]=d*d*cnt*w;}}
            chain_viterbi(npair,1,zero1,esc1,lam,B0,E0,crc);
            for(int xp=0;xp<npair;xp++){zero0[xp]=(B0[xp]==0&&E0[xp]<0);esc0[xp]=E0[xp]>=0;}
          } }
      }
      /* record chroma apps */
      for(int xp=0;xp<npair;xp++){
        int ap=a0+xp*2;
        ebase[ap]=(B0[xp]<<4)|B1[xp];
        if(E0[xp]>=0||E1[xp]>=0) eesc[ap]=((E0[xp]<0?0:E0[xp])<<4)|(E1[xp]<0?0:E1[xp]); else eesc[ap]=-1;
      }
    }
    /* luma lanes */
    int stride=chroma?2:1;
    for(int pass=0;pass<ITER;pass++)for(int l=0;l<2;l++){
      for(int xp=0;xp<npair;xp++){
        int x=xp*2+l;
        uint32_t ab=y>0?rec[(y-1)*W+x]:0;
        int C=chroma?(crc[xp]*1024+cbc[xp]):0;
        uint16_t t=tgt[y*W+x]; float w=wv[y*W+x];
        uint16_t t2=(chroma&&CHROMA_ROW1&&y+1<H)?tgt[(y+1)*W+x]:0; int use2=chroma&&CHROMA_ROW1&&y+1<H;
        for(int ns=0;ns<NS;ns++){
          uint32_t o=(uint32_t)((int32_t)ab+C+(ns-CYR)*1057)&0xffff;
          double er=pe(o&0x7fff,t)*w;
          if(CLAMPSAFE){ /* a channel leaving 0..31 wraps/borrows in packed arithmetic; decoders disagree there */
            int cy_=ns-CYR; int rr=ch5(ab,0)+(chroma?crc[xp]:0)+cy_, gg=ch5(ab,1)+cy_, bb=ch5(ab,2)+(chroma?cbc[xp]:0)+cy_;
            if(rr<0||rr>31||gg<0||gg>31||bb<0||bb>31) er+=1e6; }
          if(use2){int dr=(ch5(o,0)-ch5(o,1))-(ch5(t2,0)-ch5(t2,1)),db=(ch5(o,2)-ch5(o,1))-(ch5(t2,2)-ch5(t2,1));er+=dr*dr+db*db;}
          distbuf[(size_t)xp*NS+ns]=er;
        }
      }
      static uint8_t oz[1024],oe_[1024];
      if(pass==0&&l==0){for(int xp=0;xp<npair;xp++){oz[xp]=1;oe_[xp]=0;}}
      else if(l==0){for(int xp=0;xp<npair;xp++){oz[xp]=(B1[xp]==0&&E1[xp]<0);oe_[xp]=E1[xp]>=0;}}
      else {for(int xp=0;xp<npair;xp++){oz[xp]=(B0[xp]==0&&E0[xp]<0);oe_[xp]=E0[xp]>=0;}}
      if(l==0)chain_viterbi(npair,0,oz,oe_,lam,B0,E0,C0);
      else chain_viterbi(npair,0,oz,oe_,lam,B1,E1,C1);
      if(pass==0&&l==0){/* lane1 initial partner = lane0 */}
    }
    for(int xp=0;xp<npair;xp++){
      int ap=a0+xp*stride+(chroma?1:0);
      ebase[ap]=(B0[xp]<<4)|B1[xp];
      eesc[ap]=(E0[xp]>=0||E1[xp]>=0)?(((E0[xp]<0?0:E0[xp])<<4)|(E1[xp]<0?0:E1[xp])):-1;
      int x=xp*2;
      uint32_t ab0=y>0?rec[(y-1)*W+x]:0, ab1=y>0?rec[(y-1)*W+x+1]:0;
      int C=chroma?(crc[xp]*1024+cbc[xp]):0;
      { /* packed 32-bit pair arithmetic exactly as the decoder (a lane that under/overflows borrows from its neighbour) */
        { int cc[2]={C0[xp],C1[xp]}; uint32_t ab[2]={ab0,ab1};
          for(int l=0;l<2;l++){int rr=ch5(ab[l],0)+(chroma?crc[xp]:0)+cc[l],gg=ch5(ab[l],1)+cc[l],bb=ch5(ab[l],2)+(chroma?cbc[xp]:0)+cc[l];
            if(rr<0||rr>31||gg<0||gg>31||bb<0||bb>31)n_oor++;} }
        uint32_t o=(ab0|(ab1<<16))+(uint32_t)(C+C0[xp]*1057)+((uint32_t)(C+C1[xp]*1057)<<16);
        rec[y*W+x]=o&0xffff; rec[y*W+x+1]=(o>>16)&0xffff; }
    }
    a+=npair*stride;
  }
  return 0;
}
static int esc_row(int ent){for(int q=0;q<nsingle;q++)if(single_ent[q]==ent)return single_idx[q];return -1;}
#define INF 0x3fffffff
static int nstate; static int sid_v[512],sid_off[512]; static int sid_of[256][4];
static int by_first[256][64],nby[256]; /* rows (>=1) whose first entry == key */
static int *fS,*fT; static uint8_t *chSrow,*chSn,*chSv2,*chT;
static uint8_t *tdone;
static inline int base_at(int i){return (uint8_t)ebase[i];}
static int pack(uint8_t*out){
  if(!fS){fS=malloc((NA+8)*sizeof(int));fT=malloc((size_t)(NA+8)*nstate*sizeof(int));
    chSrow=malloc(NA+8);chSn=malloc(NA+8);chSv2=malloc(NA+8);chT=malloc((size_t)(NA+8)*nstate);}
  for(int s=0;s<nstate;s++)fT[(size_t)NA*nstate+s]=0; fS[NA]=0;
  for(int i=NA-1;i>=0;i--){
    int noesc=eesc[i]<0; int eent=eesc[i];
    /* tails at i */
    for(int st=0;st<nstate;st++){
      int v=sid_v[st],off=sid_off[st],m=vn[v];
      int c=INF; uint8_t ch=0;
      if(base_at(i)==ve[v][off]){
        if(off<m-1){ if(noesc) c=fT[(size_t)(i+1)*nstate+sid_of[v][off+1]]; }
        else{
          if(noesc) c=fS[i+1];
          else for(int q=0;q<nby[eent];q++){int v2=by_first[eent][q],m2=vn[v2];
            int cc=2+(m2==1?fS[i+1]:fT[(size_t)(i+1)*nstate+sid_of[v2][1]]);
            if(cc<c){c=cc;ch=v2;}}
        }
      }
      fT[(size_t)i*nstate+st]=c; chT[(size_t)i*nstate+st]=ch;
    }
    /* start at i */
    int best=INF,br=0,bn=0,bv2=0;
    for(int r=1;r<256;r++){
      int n=vn[r]; int ok=1;
      for(int j=0;j<n&&i+j<NA;j++){ if(base_at(i+j)!=ve[r][j]){ok=0;break;} if(j<n-1&&i+j<NA&&eesc[i+j]>=0){ok=0;break;} }
      if(!ok)continue;
      int e=i+n-1;
      if(e>=NA){ if(1+0<best){best=1;br=r;bn=n;bv2=0;} continue; }
      if(eesc[e]<0){ int c=1+fS[i+n]; if(c<best){best=c;br=r;bn=n;bv2=0;} }
      else{ int x=eesc[e];
        for(int q=0;q<nby[x];q++){int v2=by_first[x][q],m2=vn[v2];
          int c=3+(m2==1?fS[i+n]:fT[(size_t)(i+n)*nstate+sid_of[v2][1]]);
          if(c<best){best=c;br=r;bn=n;bv2=v2;} } }
    }
    fS[i]=best;chSrow[i]=br;chSn[i]=bn;chSv2[i]=bv2;
  }
  /* reconstruct */
  int n=0,i=0;
  while(i<NA){
    int r=chSrow[i],bn=chSn[i],v2=chSv2[i]; out[n++]=r; int e=i+bn-1;
    i+=bn;
    if(e>=NA)break;
    if(eesc[e]>=0){ out[n++]=0; out[n++]=v2;
      /* follow tail of v2 */
      int m2=vn[v2];
      int cv=v2,off=1;
      if(m2>1){
        while(1){
          if(i>=NA)break;
          int st=sid_of[cv][off]; int m=vn[cv];
          if(off<m-1){off++;i++;continue;}
          /* last entry of tail: apply, maybe escape */
          int e2=i; i++;
          if(eesc[e2]>=0){int nv=chT[(size_t)e2*nstate+st];out[n++]=0;out[n++]=nv;
            if(vn[nv]==1)break; cv=nv;off=1; continue;}
          break;
        }
      }
    }
  }
  for(int k=0;k<4;k++)out[n++]=1;
  return n;
}
int main(int argc,char**argv){
  if(argc<9){fprintf(stderr,"args\n");return 1;}
  FILE*f=fopen(argv[1],"rb");uint8_t tb[808];if(fread(tb,1,808,f)!=808)return 1;fclose(f);
  int i=0;for(int r=0;r<256;r++){vn[r]=tb[i]/2;memcpy(ve[r],tb+i+1,vn[r]);i+=1+vn[r];}
  nsingle=0;for(int r=1;r<256;r++)if(vn[r]==1){single_ent[nsingle]=ve[r][0];single_idx[nsingle++]=r;}
  for(int r=1;r<256;r++){ if(vn[r]<=2){int key=0;for(int j=0;j<vn[r];j++)key=(key<<8)|ve[r][j]; if(!vec_lookup[vn[r]-1][key])vec_lookup[vn[r]-1][key]=r;} }
  nstate=0;for(int r=1;r<256;r++)for(int o=1;o<vn[r];o++){sid_v[nstate]=r;sid_off[nstate]=o;sid_of[r][o]=nstate++;}
  for(int r=1;r<256;r++){int k=ve[r][0];by_first[k][nby[k]++]=r;}
  W=atoi(argv[2]);H=atoi(argv[3]);int N=atoi(argv[4]);
  NA=0;for(int y=0;y<H;y++)NA+=(W/2)*(((y&3)==0||(y&3)==2)?2:1);
  atype=malloc(NA);ay=malloc(NA*sizeof(int));axp=malloc(NA*sizeof(int));arow=malloc(NA);ebase=malloc(NA);eesc=malloc(NA);
  int k=0;for(int y=0;y<H;y++)for(int xp=0;xp<W/2;xp++){
    if((y&3)==0||(y&3)==2){atype[k]=0;ay[k]=y;axp[k]=xp;arow[k]=(xp==0);k++;}
    atype[k]=1;ay[k]=y;axp[k]=xp;arow[k]=(xp==0&&!((y&3)==0||(y&3)==2));k++;}
  FILE*fi=fopen(argv[5],"rb");FILE*fc=fopen(argv[6],"r");FILE*fo=fopen(argv[7],"wb");FILE*fr=fopen(argv[8],"wb");
  double lam_fixed=argc>9?atof(argv[9]):-1;
  FILE*fw=getenv("WMAP")?fopen(getenv("WMAP"),"rb"):0; double WMK=getenv("WMK")?atof(getenv("WMK")):12.0;
  if(getenv("PW"))PW=atof(getenv("PW")); if(getenv("PK"))PK=atoi(getenv("PK"));
  if(getenv("TB"))TB=atof(getenv("TB")); if(getenv("WZ"))WZ=atof(getenv("WZ")); if(getenv("WE"))WE=atof(getenv("WE")); if(getenv("CR1"))CHROMA_ROW1=atoi(getenv("CR1"));
  build_tr(); distbuf=malloc((size_t)(W/2)*NS*sizeof(double)); if(getenv("TRELLIS"))TRELLIS=atoi(getenv("TRELLIS")); if(getenv("ITER"))ITER=atoi(getenv("ITER")); if(getenv("CLAMPSAFE"))CLAMPSAFE=atoi(getenv("CLAMPSAFE")); if(getenv("BEAM"))BEAM=atof(getenv("BEAM"));
  size_t fs=(size_t)W*H;
  wv=malloc(fs*sizeof(float));
  uint16_t*frame=malloc(fs*2);rec=malloc(fs*2);uint8_t*out=malloc(NA*4+64); uint8_t*wm=malloc(fs);
  for(int fn=0;fn<N;fn++){
    int cap=0; if(fscanf(fc,"%d",&cap)!=1)cap=1<<30;
    if(fread(frame,2,fs,fi)!=fs)break; tgt=frame;
    /* vertical persistence: an uncorrected error at (y,x) is inherited by every row below while the
       target keeps (nearly) the same colour, so weight the distortion by that run length */
    for(int x=0;x<W;x++){
      for(int y=H-1;y>=0;y--){
        int run=0; uint16_t t=frame[y*W+x];
        while(run<PK&&y+run+1<H){uint16_t u=frame[(y+run+1)*W+x];
          int d=abs(ch5(t,0)-ch5(u,0)); int d1=abs(ch5(t,1)-ch5(u,1)); int d2=abs(ch5(t,2)-ch5(u,2));
          if(d>1||d1>1||d2>1)break; run++;}
        wv[y*W+x]=1.0f+(float)PW*run;
      }
    }
    if(fw){ if(fread(wm,1,fs,fw)!=fs)return 3; for(size_t p=0;p<fs;p++)wv[p]*=1.0f+(float)(WMK*wm[p]/255.0); }
    #define ERRW(p) (fw?pe(rec[p]&0x7fff,frame[p])*(double)wv[p]:(double)pe(rec[p]&0x7fff,frame[p]))
    int n; double lam;
    #define RUN(l) do{memset(rec,0,fs*2);if(TRELLIS)encode_entries_trellis(l);else encode_entries(l);n=pack(out);}while(0)
    if(lam_fixed>=0){lam=lam_fixed;RUN(lam);}
    else{
      /* rate control: rate is not monotonic in lambda, so scan a ladder and keep the passing
         result with the smallest squared error (the 1e9 rung is the all-zero stream, always <= cap) */
      /* rate is only roughly monotone in lambda: bracket the smallest passing lambda on a fine geometric
         ladder by bisection, then scan a window around it and keep the passing result with the least
         squared error.  Lambda 1e9 (all-zero stream) always passes. */
      enum{NL=48}; double lad[NL+1]; lad[0]=0; for(int q=1;q<NL;q++)lad[q]=0.02*pow(1.3,q-1); lad[NL]=1e9;
      double beste=1e300; static uint8_t*bo=0; static uint16_t*br=0; if(!bo){bo=malloc(NA*4+64);br=malloc(fs*2);} int bn=0; double bl=0;
      int done[NL+1]; memset(done,0,sizeof done);
      #define TRY(q) do{ if(!done[q]){done[q]=1; RUN(lad[q]); if(n<=cap){ double e=0; for(size_t p=0;p<fs;p++)e+=ERRW(p); \
          if(e<beste){beste=e;bn=n;bl=lad[q];memcpy(bo,out,n);memcpy(br,rec,fs*2);} passed=1;} else passed=0; } } while(0)
      int passed=0, lo=0, hi=NL; /* hi always passes */
      RUN(lad[0]); if(n<=cap){double e=0;for(size_t p=0;p<fs;p++)e+=ERRW(p);beste=e;bn=n;bl=lad[0];memcpy(bo,out,n);memcpy(br,rec,fs*2);done[0]=1;hi=0;}
      while(hi-lo>1){int mid=(lo+hi)/2; TRY(mid); if(passed)hi=mid; else lo=mid;}
      for(int q=(hi>5?hi-5:0);q<=(hi+8<NL?hi+8:NL)&&beste>0;q++)TRY(q);
      if(!bn){ RUN(lad[NL]); bn=n;bl=lad[NL];memcpy(bo,out,n);memcpy(br,rec,fs*2);}
      n=bn;lam=bl;memcpy(out,bo,n);memcpy(rec,br,fs*2);
    }
    uint32_t sz=n;fwrite(&sz,4,1,fo);fwrite(out,1,n,fo);fwrite(rec,2,fs,fr);
    fprintf(stderr,"frame %d bytes %d cap %d lam %.3f%s oor_last_run %ld\n",fn,n,cap,lam,n>cap?" OVER":"",n_oor);
  }
  return 0;}
'''


def build_encoder(workdir):
    os.makedirs(workdir, exist_ok=True)
    c, exe, tbl = [os.path.join(workdir, n) for n in ('tm1enc.c', 'tm1enc', 'pc_tbl2.bin')]
    open(c, 'w').write(C_SOURCE)
    open(tbl, 'wb').write(bytes.fromhex(PC_TBL2_HEX))
    subprocess.run(['cc', '-O2', '-o', exe, c, '-lm'], check=True)
    return exe, tbl


def decode_raw(avi, raw):
    # passthrough: zero-size video chunks (repeat previous frame) produce no decoded frame
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', avi, '-fps_mode', 'passthrough', '-f', 'rawvideo', '-pix_fmt', 'rgb555le', raw], check=True)


def _encode_chunk(args):
    frames555, caps, workdir, lam, env, wmap = args
    exe, tbl = build_encoder(workdir)
    n, h, w = frames555.shape
    raw, capf, outb, recf = [os.path.join(workdir, x) for x in ('in.raw', 'caps.txt', 'out.bin', 'rec.raw')]
    frames555.astype('<u2').tofile(raw)
    env = dict(env)
    if wmap is not None:
        wmap.astype(np.uint8).tofile(os.path.join(workdir, 'wmap.raw'))
        env['WMAP'] = os.path.join(workdir, 'wmap.raw')
    open(capf, 'w').write('\n'.join(map(str, caps)))
    cmd = [exe, tbl, str(w), str(h), str(n), raw, capf, outb, recf] + ([str(lam)] if lam is not None else [])
    log = subprocess.run(cmd, check=True, capture_output=True, text=True, env=dict(os.environ, **env)).stderr
    b = open(outb, 'rb').read()
    streams, p = [], 0
    while p < len(b):
        k = struct.unpack('<I', b[p:p + 4])[0]
        streams.append(b[p + 4:p + 4 + k])
        p += 4 + k
    return streams, np.fromfile(recf, '<u2').reshape(n, h, w), log


def encode_frames(frames555, caps, workdir, lam=None, workers=None, env=None, wmap=None):
    """frames555: uint16 (N,H,W) rgb555; caps: max index-stream bytes per frame (lam=None: per-frame
    rate-distortion search -- trellis (Viterbi) stage 1 with a lambda bisection -- until the cap is met).
    wmap: optional uint8 (N,H,W) importance map (subtitle layer) that up-weights distortion there.
    Frames are independent keyframes, so chunks run in parallel.  Returns (streams, recon, log)."""
    import multiprocessing as mp
    env = dict({'PW': '1'}, **(env or {}))
    n = len(frames555)
    workers = workers or min(os.cpu_count() or 1, max(1, n))
    step = max(1, -(-n // (workers * 3)))
    jobs = [(frames555[i:i + step], caps[i:i + step], os.path.join(workdir, 'c%03d' % (i // step)), lam, env,
             None if wmap is None else wmap[i:i + step]) for i in range(0, n, step)]
    os.makedirs(workdir, exist_ok=True)
    if len(jobs) == 1:
        res = [_encode_chunk(jobs[0])]
    else:
        with mp.get_context('fork').Pool(workers) as pool:
            res = pool.map(_encode_chunk, jobs)
    streams = [s for r in res for s in r[0]]
    return streams, np.concatenate([r[1] for r in res]), ''.join(r[2] for r in res)


def psnr555(a, b):
    def ch(x):
        return np.stack([(x >> 10) & 31, (x >> 5) & 31, x & 31], -1).astype(float)
    mse = ((ch(a & 0x7fff) - ch(b & 0x7fff)) ** 2).mean()
    return 99.0 if mse == 0 else float(10 * np.log10(961 / mse))


def tm1_selftest(clip, workdir):
    src = os.path.join(OUT, clip + '.AVI')
    d, fr, hdrs, params = read_avi_info(src)
    print('stream params', params, 'frames', len(fr))
    raw = os.path.join(workdir, 'orig.raw')
    os.makedirs(workdir, exist_ok=True)
    decode_raw(src, raw)
    a = np.fromfile(raw, '<u2').reshape(-1, params['height'], params['width'])
    caps = [s - h for (_, s), h in zip(fr, hdrs)]
    streams, rec, _ = encode_frames(a, caps, workdir, lam=0)
    over = [(i, len(s), c) for i, (s, c) in enumerate(zip(streams, caps)) if len(s) > c]
    print('lossless:', bool(((rec ^ a) & 0x7fff == 0).all()), 'bytes new/orig', sum(map(len, streams)), sum(caps),
          'frames over cap', over[:8])


# ---------------------------------------------------------------- CHAP02 prototype compositor

def load_rgb555(path):
    a=np.fromfile(path,'<u2').reshape(-1,H,W)
    return np.stack([(a>>10)&31,(a>>5)&31,a&31],-1).astype(np.float32)
def pack_rgb555(rgb):
    v=np.clip(np.rint(rgb),0,31).astype(np.uint16)
    return ((v[...,0]<<10)|(v[...,1]<<5)|v[...,2]).astype('<u2')

def render_sprite(text,box,font_path=FONT,track=0.0,ss=4):
    """white-on-black mask (float 0..1) HxW, text fitted in box=(x0,y0,x1,y1) (max w/h), centred."""
    x0,y0,x1,y1=box; bw,bh=x1-x0,y1-y0
    best=None
    for size in range(40,6,-1):
        f=ImageFont.truetype(font_path,size*ss)
        w=sum(f.getlength(c) for c in text)+track*ss*(len(text)-1)
        bb=f.getbbox(text)
        h=bb[3]-bb[1]
        if w/ss<=bw and h/ss<=bh: best=(size,f,w,bb);break
    size,f,w,bb=best
    im=Image.new('L',(W*ss,H*ss),0);d=ImageDraw.Draw(im)
    cx=(x0+x1)/2*ss; cy=(y0+y1)/2*ss
    x=cx-w/2; y=cy-(bb[1]+bb[3])/2
    for c in text:
        d.text((x,y),c,font=f,fill=255); x+=f.getlength(c)+track*ss
    im=im.resize((W,H),Image.LANCZOS)
    return np.asarray(im,np.float32)/255.0,size

def zoomavg(mask,s,w,cx,cy,K=7):
    """average of copies of mask scaled about (cx,cy) by factors in [s-w,s+w]"""
    im=Image.fromarray(mask,'F'); acc=np.zeros_like(mask)
    for k in range(K):
        sc=s if K==1 else s-w+2*w*k/(K-1)
        sc=max(sc,0.05)
        # output(x)=input(cx+(x-cx)/sc)
        a=1/sc
        t=im.transform((W,H),Image.AFFINE,(a,0,cx*(1-a),0,a,cy*(1-a)),Image.BICUBIC)
        acc+=np.asarray(t)
    return acc/K

def gauss1d(sig):
    r=int(3*sig)+1; x=np.arange(-r,r+1); k=np.exp(-x*x/(2*sig*sig)); return k/k.sum()
def blur_sep(m,sx,sy):
    out=m
    if sx>0.05:
        k=gauss1d(sx);p=len(k)//2
        o=np.pad(out,((0,0),(p,p)));out=sum(k[i]*o[:,i:i+W] for i in range(len(k)))
    if sy>0.05:
        k=gauss1d(sy);p=len(k)//2
        o=np.pad(out,((p,p),(0,0)));out=sum(k[i]*o[i:i+H,:] for i in range(len(k)))
    return out

def estimate_gain(F,ref,excl):
    """robust LS of F ~ g*ref + c(channel) outside excl; returns (g, c[3])"""
    m=~excl & (ref.mean(-1)>1.2)
    if m.sum()<50: return 0.0,F[~excl].mean(0)
    r=ref[m];f=F[m];g=1.0
    for _ in range(5):
        c=np.median(f-g*r,axis=0)
        res=np.abs(f-g*r-c).max(-1); keep=res<3
        rr=r[keep]-r[keep].mean(0); ff=f[keep]-f[keep].mean(0)
        g=(rr*ff).sum()/max((rr*rr).sum(),1e-6)
    c=np.median(f-g*r,axis=0)
    return float(g),c

def dilate(m,k=1):
    p=np.pad(m,k);o=np.zeros_like(m)
    for dy in range(2*k+1):
        for dx in range(2*k+1): o|=p[dy:dy+H,dx:dx+W]
    return o

def fit(T,M0,region,grid):
    """find best (s,w,sx,sy,alpha,dx,dy) so alpha*shift(blur(zoom(M0))) ~ T (mean over channels); T,M0 HxW"""
    y0,y1,x0,x1=region
    tm=T[y0:y1,x0:x1]
    tmass=tm.sum()
    if tmass<1: return None
    ys,xs=np.mgrid[y0:y1,x0:x1]
    tc=((tm*xs).sum()/tmass,(tm*ys).sum()/tmass)
    best=None
    m0c=((M0*np.mgrid[0:H,0:W][1]).sum()/M0.sum(),(M0*np.mgrid[0:H,0:W][0]).sum()/M0.sum())
    for s,w,sx,sy in grid:
        Z=zoomavg(M0,s,w,m0c[0],m0c[1])
        Z=blur_sep(Z,sx,sy)
        zm=Z[y0:y1,x0:x1]
        zs=zm.sum()
        if zs<1e-3: continue
        zc=((zm*xs).sum()/zs,(zm*ys).sum()/zs)
        dx,dy=tc[0]-zc[0],tc[1]-zc[1]
        # shift via roll-free affine
        Zs=np.asarray(Image.fromarray(Z,'F').transform((W,H),Image.AFFINE,(1,0,-dx,0,1,-dy),Image.BILINEAR))
        zm=Zs[y0:y1,x0:x1]
        a=(tm*zm).sum()/max((zm*zm).sum(),1e-6)
        if a<0: a=0
        err=((tm-a*zm)**2).sum()
        if best is None or err<best[0]: best=(err,s,w,sx,sy,a,dx,dy)
    return best

def make_grid(smax=3.0):
    ss=[1.0]+[round(1+0.1*i,2) for i in range(1,int((smax-1)/0.1)+1)]+[round(1-0.05*i,2) for i in range(1,8)]
    grid=[]
    for s in ss:
        for w in ([0] if abs(s-1)<1e-6 else [0,0.1*abs(s-1)+0.05,0.3*abs(s-1)+0.1]):
            for sx,sy in [(0,0),(1,0.5),(2,1),(3.5,1.5),(6,2),(9,3)]:
                grid.append((s,w,sx,sy))
    return grid


KEEP = [2.5, 1]  # glyph-layer threshold / dilation (spec keep_thr, keep_dil)
RM = [0.8, 3]    # halo removal threshold / reach (spec rm_thr, rm_reach)


def _layer_of(F, ref, t, reg):
    """(gain, fit layer, removal layer).  Background model = gain*clean frame + black level.  Pass 1 fits it
    outside the card region, pass 2 refits it everywhere except the glyph footprint (so a spatially
    non-uniform glow fade under the text is modelled locally).  Fit layer = positive residual on glyph pixels
    (> KEEP[0], dilated KEEP[1]); removal layer = signed residual on those pixels plus the halo within RM[1] px
    (|residual| > RM[0]), so dim outlines/shadows leave no ghost while background elsewhere stays bit-exact."""
    y0, y1, x0, x1 = reg
    excl = np.zeros((H, W), bool)
    excl[y0:y1, x0:x1] = True
    g, c = estimate_gain(F[t], ref, excl)
    res = F[t] - (g * ref + c)
    Tr = np.zeros_like(res)
    Tr[y0:y1, x0:x1] = np.clip(res, 0, None)[y0:y1, x0:x1]
    keep1 = dilate(Tr.mean(-1) > KEEP[0], KEEP[1])
    if keep1.any():
        g, c = estimate_gain(F[t], ref, dilate(keep1, 4) | excl & False)
        res = F[t] - (g * ref + c)
    Tp = np.zeros_like(res)
    Tp[y0:y1, x0:x1] = np.clip(res, 0, None)[y0:y1, x0:x1]
    keep = dilate(Tp.mean(-1) > KEEP[0], KEEP[1])
    sig = np.zeros_like(res)
    sig[y0:y1, x0:x1] = res[y0:y1, x0:x1]
    rm = keep | (dilate(keep, RM[1]) & (np.abs(sig).mean(-1) > RM[0]))
    return g, Tp * keep[..., None], sig * rm[..., None]


# CHAP02 phases (15 fps): line 2 of the first card (第２章) and the chapter title card
CHAP02_PHASES = [
    dict(name='ch', region=(90, 192, 0, 288), frames=range(13, 67), hold=45, hold_rng=range(36, 55),
         text='Chapter 2', box=(0, 0, 120, 24), track=1.5),
    dict(name='ti', region=(60, 135, 30, 260), frames=range(83, 158), hold=105, hold_rng=range(93, 127),
         text='Prison of Golgotha', box=(0, 0, 170, 24), track=0.0),
]
_G = {}


def _faint_job(ph, t, P, g, F, ref, reg):
    """Frames whose Japanese ink is below the glyph-layer threshold (very early fade-in / late fade-out tails):
    static template fit, alpha = LS of the residual on the hold-frame glyph template; the footprint is reset to the
    background model and the English sprite is added at the same alpha."""
    y0, y1, x0, x1 = reg
    excl = np.zeros((H, W), bool)
    excl[y0:y1, x0:x1] = True
    g, c = estimate_gain(F[t], ref, excl)
    res = F[t] - (g * ref + c)
    foot = dilate(P['M0'] > 0.05, 2)
    m = np.zeros((H, W), bool)
    m[y0:y1, x0:x1] = foot[y0:y1, x0:x1]
    w = P['M0'] * m
    a = float((res.mean(-1) * w).sum() / max((P['M0'] * w).sum(), 1e-6)) / P['pk']
    if a < 0.01:
        return t, None, None
    layer = a * P['E0'][..., None] * P['col'] * P['pk']
    new = np.where(m[..., None], F[t] - res, F[t]) + layer * m[..., None]
    return t, np.clip(new, 0, 31), dict(frame=t, faint=True, alpha=round(a, 3))


def _frame_job(args):
    ph, t = args
    F, ref, P = _G['F'], _G['ref'], _G[ph['name']]
    y0, y1, x0, x1 = reg = ph['region']
    g, T, Trm = _layer_of(F, ref, t, reg)
    Tt = T.mean(-1) / P['pk']
    if Tt.sum() < 0.5:
        return _faint_job(ph, t, P, g, F, ref, reg)
    grid = [(1.0, 0, 0, 0)] if t in ph['hold_rng'] else make_grid()
    best = fit(Tt.astype(np.float32), P['M0'], reg, grid)
    if best is None:
        return t, None, None
    err, s, w, sx, sy, a, dx, dy = best
    Z = blur_sep(zoomavg(P['E0'], s, w, P['e0c'][0], P['e0c'][1]), sx, sy)
    Zs = np.asarray(Image.fromarray(Z, 'F').transform((W, H), Image.AFFINE, (1, 0, -dx, 0, 1, -dy), Image.BILINEAR))
    layer = a * Zs[..., None] * P['col'] * P['pk']
    mask = np.zeros((H, W, 1), np.float32)
    mask[y0:y1, x0:x1] = 1
    return t, np.clip(F[t] - Trm + layer * mask, 0, 31), dict(frame=t, gain=round(float(g), 3), s=s, w=round(w, 2), sx=sx, sy=sy, alpha=round(float(a), 3))


def composite_chap02(F, phases=CHAP02_PHASES, ref_frame=75, workers=8):
    """F float32 (N,H,W,3) decoded 5-bit RGB.  The glyph layer of each frame (frame minus gain-scaled
    clean background) is fitted as zoom/blur/translate/alpha of the Japanese hold-frame glyphs and the
    same transform is applied to the English sprite."""
    import multiprocessing as mp
    ref = F[ref_frame]
    _G['F'], _G['ref'] = F, ref
    ys_, xs_ = np.mgrid[0:H, 0:W]
    for ph in phases:
        _, Th, _ = _layer_of(F, ref, ph['hold'], ph['region'])
        Tm = Th.mean(-1)
        pk = float(Tm.max())
        M0 = (Tm / pk).astype(np.float32)
        M0[M0 < 0.08] = 0
        ys, xs = np.where(M0 > 0.3)
        jc = ((xs.min() + xs.max() + 1) / 2, (ys.min() + ys.max() + 1) / 2)
        col = Th[Tm > 0.8 * pk].mean(0) / pk
        bx = ph['box']
        box = (jc[0] - bx[2] / 2, jc[1] - bx[3] / 2, jc[0] + bx[2] / 2, jc[1] + bx[3] / 2)
        E0, size = render_sprite(ph['text'], box, track=ph['track'])
        e0c = ((E0 * xs_).sum() / E0.sum(), (E0 * ys_).sum() / E0.sum())
        _G[ph['name']] = dict(M0=M0, E0=E0, pk=pk, col=col, e0c=e0c, size=size)
    jobs = [(ph, t) for ph in phases for t in ph['frames']]
    out, log = F.copy(), []
    with mp.get_context('fork').Pool(workers) as pool:
        for t, new, info in pool.imap_unordered(_frame_job, jobs):
            if new is not None:
                out[t] = new
                log.append(info)
    return out, sorted(log, key=lambda r: r['frame'])


def proto_chap02(workdir, out_avi):
    src = os.path.join(OUT, 'CHAP02.AVI')
    d, fr, hdrs, params = read_avi_info(src)
    raw = os.path.join(workdir, 'orig.raw')
    os.makedirs(workdir, exist_ok=True)
    decode_raw(src, raw)
    a = np.fromfile(raw, '<u2').reshape(-1, H, W)
    out, log = composite_chap02(load_rgb555(raw))
    new555 = pack_rgb555(out)
    changed = [t for t in range(len(a)) if ((new555[t] ^ a[t]) & 0x7fff).any()]
    caps = [fr[i][1] - hdrs[i] for i in changed]
    streams_c, rec, elog = encode_frames(new555[changed], caps, workdir)
    streams = [None] * len(fr)
    for i, s in zip(changed, streams_c):
        streams[i] = s
    build_avi(src, streams, out_avi)
    np.save(os.path.join(workdir, 'composite.npy'), new555)
    over = [(i, len(s), c) for i, s, c in zip(changed, streams_c, caps) if len(s) > c]
    summary = dict(changed_frames=len(changed), first=changed[0], last=changed[-1], over_cap=over,
                   avi_bytes=os.path.getsize(out_avi), orig_bytes=os.path.getsize(src),
                   encoder_psnr_vs_composite=[round(psnr555(rec[k], new555[i]), 1) for k, i in enumerate(changed)])
    json.dump(dict(summary=summary, fit_log=log, encoder_log=elog.splitlines()),
              open(os.path.join(workdir, 'proto-chap02.json'), 'w'))
    return summary


# ---------------------------------------------------------------- generic card engine
SPEC_DIR = os.path.normpath(os.path.join(HERE, '..', 'translation', 'fmv'))
EN_DIR = os.path.join(OUT, 'en')
PACK_DIR = os.path.normpath(os.path.join(OUT, '..', '..', 'fmv-pack'))


def set_dims(w, h):
    global W, H
    W, H = w, h


def load_specs():
    """(clips, fonts): every translation/fmv/*.json holds {"fonts": {name: [path, index]}, "clips": {...}}."""
    clips, fonts = {}, {}
    for fn in sorted(os.listdir(SPEC_DIR)):
        if fn.endswith('.json'):
            d = json.load(open(os.path.join(SPEC_DIR, fn), encoding='utf-8'))
            fonts.update(d.get('fonts', {}))
            clips.update(d.get('clips', {}))
    return clips, fonts


def font_at(fonts, name, size):
    path, idx = fonts[name]
    return ImageFont.truetype(path, int(size), index=idx)


def render_block(lines, box, font, fonts, track=0.0, align='c', ss=4, max_size=60, gap=0.18, size=None):
    """white-on-black float mask (H,W) of centred multi-line text.  The block is the largest font size
    (or `size`) whose widest line fits box width and total height fits box height; lines are aligned
    l/c/r inside the box, the block is vertically centred."""
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    chosen = None
    for sz in ([size] if size else range(max_size, 5, -1)):
        f = font_at(fonts, font, sz * ss)
        ws = [sum(f.getlength(c) for c in l) + track * ss * (len(l) - 1) for l in lines]
        pitch = sz * ss * (1 + gap)
        boxes = [f.getbbox(l) for l in lines]
        top = boxes[0][1]
        bottom = pitch * (len(lines) - 1) + boxes[-1][3]
        if max(ws) / ss <= bw and (bottom - top) / ss <= bh:
            chosen = (sz, f, ws, pitch, top, bottom)
            break
    if chosen is None:
        raise ValueError('text does not fit %r' % (lines,))
    sz, f, ws, pitch, top, bottom = chosen
    im = Image.new('L', (W * ss, H * ss), 0)
    d = ImageDraw.Draw(im)
    oy = (y0 + y1) / 2 * ss - (top + bottom) / 2
    for i, l in enumerate(lines):
        if align == 'l':
            x = x0 * ss
        elif align == 'r':
            x = x1 * ss - ws[i]
        else:
            x = (x0 + x1) / 2 * ss - ws[i] / 2
        for c in l:
            d.text((x, oy + i * pitch), c, font=f, fill=255)
            x += f.getlength(c) + track * ss
    im = im.resize((W, H), Image.LANCZOS)
    return np.asarray(im, np.float32) / 255.0, sz


def fit_phase_sprite(ph, fonts, jc):
    bx = ph['box']
    box = (jc[0] - bx[0] / 2, jc[1] - bx[1] / 2, jc[0] + bx[0] / 2, jc[1] + bx[1] / 2)
    return render_block(ph['lines'], box, ph.get('font', 'title'), fonts, track=ph.get('track', 0.0),
                        align=ph.get('align', 'c'), max_size=ph.get('max_size', 40))


def composite_fit(F, spec, fonts, workers=8):
    """Zoom-blur chapter cards: glyph layer fitted per frame (see composite_chap02) and replaced by the
    English block rendered from the spec."""
    import multiprocessing as mp
    ref = F[spec['ref_frame']]
    _G['F'], _G['ref'] = F, ref
    KEEP[:] = [spec.get('keep_thr', 2.5), spec.get('keep_dil', 1)]
    RM[:] = [spec.get('rm_thr', 0.8), spec.get('rm_reach', 3)]
    ys_, xs_ = np.mgrid[0:H, 0:W]
    phases = []
    for p in spec['phases']:
        ph = dict(p)
        ph['frames'] = range(p['frames'][0], p['frames'][1])
        ph['hold_rng'] = range(p['hold_range'][0], p['hold_range'][1])
        ph['region'] = tuple(p['region'])
        phases.append(ph)
    for ph in phases:
        _, Th, _ = _layer_of(F, ref, ph['hold'], ph['region'])
        Tm = Th.mean(-1)
        pk = float(Tm.max())
        M0 = (Tm / pk).astype(np.float32)
        M0[M0 < 0.08] = 0
        ys, xs = np.where(M0 > 0.3)
        jc = ((xs.min() + xs.max() + 1) / 2, (ys.min() + ys.max() + 1) / 2)
        col = Th[Tm > 0.8 * pk].mean(0) / pk
        E0, size = fit_phase_sprite(ph, fonts, jc)
        e0c = ((E0 * xs_).sum() / E0.sum(), (E0 * ys_).sum() / E0.sum())
        _G[ph['name']] = dict(M0=M0, E0=E0, pk=pk, col=col, e0c=e0c, size=size)
        ph['_size'] = size
    jobs = [(ph, t) for ph in phases for t in ph['frames']]
    out, log = F.copy(), []
    with mp.get_context('fork').Pool(workers) as pool:
        for t, new, info in pool.imap_unordered(_frame_job, jobs):
            if new is not None:
                out[t] = new
                log.append(info)
    return out, sorted(log, key=lambda r: r['frame']), {ph['name']: ph['_size'] for ph in phases}


def _nnls_small(A, b, iters=40):
    """Non-negative LS for a handful of unknowns (projected coordinate descent)."""
    n = A.shape[1]
    x = np.zeros(n)
    AtA, Atb = A.T @ A, A.T @ b
    for _ in range(iters):
        for k in range(n):
            if AtA[k, k] > 1e-9:
                x[k] = max(0.0, x[k] + (Atb[k] - AtA[k] @ x) / AtA[k, k])
    return x


def text_runs(F, fps=15, flat_frac=0.88):
    """Contiguous runs of text-on-flat-background frames: [(first, last)].  A frame counts when >=flat_frac of
    its pixels sit within 1.5 levels of the frame's median colour and a few pixels are brighter."""
    runs, cur = [], None
    for t in range(len(F)):
        med = np.median(F[t].reshape(-1, 3), axis=0)
        d = (F[t] - med).max(-1)
        flat = (np.abs(F[t] - med).max(-1) < 1.5).mean() >= flat_frac
        ink = int((d > 2.5).sum())
        ok = flat and ink >= 10
        if ok and cur is None:
            cur = [t, t]
        elif ok:
            cur[1] = t
        elif cur is not None and not flat or (cur is not None and t - cur[1] > 2):
            runs.append(tuple(cur))
            cur = None
    if cur is not None:
        runs.append(tuple(cur))
    return runs


NARROW_OUT = {}


def _sep(a, k, fn):
    p = k // 2
    for ax in (0, 1):
        pad = [(0, 0)] * a.ndim
        pad[ax] = (p, p)
        q = np.pad(a, pad, mode='edge')
        n = a.shape[ax]
        a = fn(np.stack([np.take(q, range(i, i + n), axis=ax) for i in range(k)]), axis=0)
    return a


def _strokes(Fr):
    """Glyph layer of a hold frame: bright near-white strokes above the smooth background (picture detail under
    the card is mostly darker or coloured and is ignored)."""
    lay = np.clip(Fr - bg_estimate(Fr), 0, None)
    white = Fr.min(-1) >= 0.7 * float(Fr.max())
    return lay * (white & (lay.mean(-1) > 4))[..., None]


def bg_estimate(Fr, k=11):
    """Smooth background under thin bright strokes: per-channel grey opening (min then max filter, k px).
    Works for flat dark cards and for cards that sit on a fading dim picture."""
    med = np.median(Fr.reshape(-1, 3), axis=0)
    if (np.abs(Fr - med).max(-1) < 1.5).mean() >= 0.85:
        # flat card: the true background is the frame's median colour (a local estimate is pulled up or down by
        # the dense glyph clusters and leaves bright blobs or dark silhouettes where the glyphs were removed)
        return np.broadcast_to(med.astype(Fr.dtype), Fr.shape).copy()
    # picture background: grey opening, lifted by at most 2 levels toward a local median (an opening alone sits
    # below the dithered background and leaves dark silhouettes)
    op = _sep(_sep(Fr, k, np.min), k, np.max)
    p = 4
    q = np.pad(Fr, ((p, p), (p, p), (0, 0)), mode='edge')
    H_, W_ = Fr.shape[:2]
    st = np.stack([q[dy:dy + H_, dx:dx + W_] for dy in range(9) for dx in range(9)])
    return np.minimum(np.median(st, axis=0), op + 2).astype(Fr.dtype)


def _bbox_mask(g, thr, pad):
    ys, xs = np.where(g > thr)
    m = np.zeros(g.shape, bool)
    m[max(ys.min() - pad, 0):ys.max() + pad + 1, max(xs.min() - pad, 0):xs.max() + pad + 1] = True
    return m


def _explained(A, a, obs):
    """fraction of the observed ink energy explained by the fitted card layers (guards padded fade frames)"""
    o = obs.astype(np.float64)
    m = A @ a
    return float(o @ m) / max(float(np.sqrt((o ** 2).sum() * (m ** 2).sum())), 1e-9)   # cosine similarity


def _flat(f, frac=0.6, tol=3.0):
    med = np.median(f.reshape(-1, 3), axis=0)
    return (np.abs(f - med).max(-1) < tol).mean() >= frac


def composite_fade(F, spec, fonts, fps=15, times=None, skip=(), narrow=None):
    """Cards that only fade in/out on a flat dark background: per frame, non-negative LS amplitudes of each
    card's Japanese hold-frame layer; the English layer replaces it with the same amplitude:
    out = F + sum_k a_k (English_k - Japanese_k).  Anything not explained by the cards stays untouched."""
    N = len(F)
    times = list(range(N)) if times is None else list(times)
    # a decoded frame stays on screen until the next decoded frame's chunk (zero-size chunks repeat it)
    tend = times[1:] + [times[-1] + 1]
    runs = text_runs(F, fps)
    cards = []
    for c in spec['cards']:
        t0, t1 = c['t']
        hits = [r for r in runs if tend[r[1]] / fps >= t0 and times[r[0]] / fps <= t1]
        if not hits:
            raise ValueError('no text run overlaps %s %s' % (spec.get('clip'), c['t']))
        r = hits[0] if 'run' not in c else runs[c['run']]
        lo, hi = r
        # faint fade tails fall below the run detector: extend over neighbouring flat frames
        # fade tails (and fades over a dim picture) are not 'flat': extend by time and let the per-frame fit
        # (alpha >= 0.03 and >= 60% of the stroke energy explained by the card layer) decide
        t_lo, t_hi = times[lo] - 30, times[hi] + 30
        lo = next(k for k in range(N) if times[k] >= t_lo)
        hi = max(k for k in range(N) if times[k] <= t_hi)
        if 'window' in c:
            lo = next(k for k in range(N) if times[k] / fps >= c['window'][0])
            hi = max(k for k in range(N) if times[k] / fps <= c['window'][1])
        hold = max(k for k in range(N) if times[k] / fps <= c['hold']) if 'hold' in c else None
        if hold is None:
            # peak ink among this run's frames shown inside the card's [t0, t1] window
            ks = [k for k in range(lo, hi + 1) if tend[k] / fps >= t0 and times[k] / fps <= t1] or list(range(lo, hi + 1))
            bes = [bg_estimate(F[k]) for k in ks]
            en = [float(((F[k] - b).max(-1) > 16).sum()) for k, b in zip(ks, bes)]   # bright strokes only
            # cleanest frame: near-peak ink on the darkest background (cards may fade to white while still shown)
            bgm = [float(b.mean()) for b in bes]
            cand = [i for i in range(len(ks)) if en[i] >= 60 and ks[i] not in skip] or \
                   [i for i in range(len(ks)) if en[i] >= 60] or [int(np.argmax(en))]
            hold = ks[min(cand, key=lambda i: (round(bgm[i]), -en[i]))]
        if narrow and hold in narrow:   # card only exists in 192-wide frames: template from the native frame, widened
            fh = narrow[hold]
            lay = _resize_f(_strokes(fh), W, H, Image.BILINEAR)
        else:
            lay = _strokes(F[hold])
        if 'region' in c:
            y0, y1, x0, x1 = c['region']
            m = np.zeros((H, W, 1), np.float32)
            m[y0:y1, x0:x1] = 1
            lay = lay * m
        # removal footprint: every pixel the hold frame's glyphs touch, antialiased fringes included (the stroke
        # layer above keeps only near-white pixels, which left faint specks of the Japanese glyphs behind)
        if narrow and hold in narrow:
            hf = narrow[hold]
            hraw = _resize_f((hf - bg_estimate(hf)).max(-1), W, H, Image.BILINEAR) > 0.8
        else:
            hraw = (F[hold] - bg_estimate(F[hold])).max(-1) > 0.8
        if 'region' in c:
            hraw = hraw & (m[..., 0] > 0)
        g = lay.mean(-1)
        pk = float(g.max())
        hf0 = narrow[hold] if (narrow and hold in narrow) else F[hold]
        if (np.abs(hf0 - np.median(hf0.reshape(-1, 3), 0)).max(-1) < 1.5).mean() >= 0.85:
            hraw = hraw & _bbox_mask(g, 0.1 * pk, 6)      # flat card only (a picture's texture is not glyph)
        else:
            hraw = np.zeros_like(hraw)
        ys, xs = np.where(g > 0.25 * pk)
        bb = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)
        ex = c.get('expand', [0, 0, 0, 0])
        box = (bb[0] - ex[0], bb[1] - ex[1], bb[2] + ex[2], bb[3] + ex[3])
        if 'center_box' in c:
            cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
            bw_, bh_ = c['center_box']
            box = (cx - bw_ / 2, cy - bh_ / 2, cx + bw_ / 2, cy + bh_ / 2)
        if 'box' in c:
            box = tuple(c['box'])
        E, size = render_block(c['lines'], box, c.get('font', spec.get('font', 'title')), fonts,
                               track=c.get('track', 0.0), align=c.get('align', 'c'), max_size=c.get('max_size', 30),
                               gap=c.get('gap', 0.18))
        col = lay[g > 0.7 * pk].mean(0)
        col = col / max(float(col.max()), 1e-6) * pk
        cards.append(dict(spec=c, run=(lo, hi), run0=tuple(r), hold=hold, J=lay, Jg=g, foot=dilate((g > 0.03 * pk) | hraw, 2), E=E[..., None] * col, size=size, box=box, pk=pk))
    out = F.copy()
    log = []
    out_n = {}
    narrow = narrow or {}
    W0, H0 = W, H
    wn = hn = None
    if narrow:
        hn, wn = next(iter(narrow.values())).shape[:2]
        set_dims(wn, hn)
        for c in cards:
            c['Jg_n'] = _resize_f(c['Jg'], wn, hn)
            c['E_n'] = _resize_f(c['E'], wn, hn)
            c['foot_n'] = dilate((c['Jg_n'] > 0.03 * c['pk'] * 0.7) | (_resize_f(c['foot'].astype(np.float32), wn, hn) > 0.3), 1)
            c['bb_n'] = _bbox_mask(c['Jg_n'], 0.1 * c['pk'], 4)
        set_dims(W0, H0)
    for c in cards:
        c['bb'] = _bbox_mask(c['Jg'], 0.1 * c['pk'], 4)

    def fit(k):
        """(alphas, explained, active cards, frame, bg, narrow?) for decoded frame k, or None"""
        nar = k in narrow
        fk = narrow[k] if nar else F[k]
        act = [c for c in cards if c['run'][0] <= k <= c['run'][1]
               and min(c['spec']['t'][0] - 1.5, times[c['run0'][0]] / fps - 0.5) <= times[k] / fps
               <= max(c['spec']['t'][1] + 2.0, tend[c['run0'][1]] / fps + 0.5)]
        if not act:
            return None
        set_dims(wn, hn) if nar else None
        bg = bg_estimate(fk)
        set_dims(W0, H0)
        key = 'Jg_n' if nar else 'Jg'
        bb = np.zeros(fk.shape[:2], bool)
        for c in act:
            bb |= c['bb_n' if nar else 'bb']
        obs = (np.clip(fk - bg, 0, None).mean(-1) * bb).ravel().astype(np.float64)
        A = np.stack([(c[key] * bb).ravel() for c in act], 1).astype(np.float64)
        keep = list(range(len(act)))
        while True:
            a = np.zeros(len(act))
            a[keep] = _nnls_small(A[:, keep], obs)
            # a card whose strong stroke pixels are mostly NOT inked in the frame is a look-alike of another card's
            # strokes (faint ghost amplitudes): drop the worst such card and refit
            bad = []
            for i in keep:
                if a[i] < 0.03:
                    continue
                strong = A[:, i] > 0.5 * act[i]['pk']
                if strong.sum() < 8:
                    continue
                cov = float((obs[strong] > 0.5 * a[i] * A[strong, i]).mean())
                if cov < 0.75:
                    bad.append((cov, i))
            if not bad:
                break
            keep.remove(min(bad)[1])
        return a, _explained(A, a, obs), act, fk, bg, nar

    def good(r):
        return r is not None and r[0].max() >= 0.03 and r[1] >= 0.4

    # frames inside a card's detected run are accepted when they fit; frames in the padded fade tails are only
    # accepted when they fit AND touch an accepted neighbour (grown outward), so look-alike picture detail
    # elsewhere cannot trigger an edit
    fits = {k: fit(k) for k in range(N)}
    accepted = {k for k, r in fits.items() if good(r) and any(c['run0'][0] <= k <= c['run0'][1] for c in r[2])}
    grew = True
    while grew:
        grew = False
        for k in range(N):
            if k not in accepted and good(fits[k]) and ((k - 1) in accepted or (k + 1) in accepted):
                accepted.add(k)
                grew = True
    for k in sorted(accepted):
        a, ex, act, fk, bg, nar = fits[k]
        foot = np.zeros(fk.shape[:2], bool)
        add = np.zeros_like(fk)
        for ak, c in zip(a, act):
            if ak >= 0.03:
                foot |= c['foot_n' if nar else 'foot']
                add += ak * c['E_n' if nar else 'E']
        res = np.clip(np.where(foot[..., None], bg, fk) + add, bg, 31)
        if nar:
            out_n[k] = res
        else:
            out[k] = res
        log.append(dict(frame=k, chunk=times[k], amps=[round(float(x), 3) for x in a], expl=round(ex, 2), narrow=nar,
                        cards=[c['spec'].get('id', '') for c in act]))
    NARROW_OUT.clear()
    NARROW_OUT.update(out_n)
    info = [dict(id=c['spec'].get('id', ''), run=c['run'], seconds=[times[c['run'][0]] / fps, tend[c['run'][1]] / fps], hold=c['hold'], size=c['size'], box=[float(v) for v in c['box']])
            for c in cards]
    return out, log, info


def decode_native(avi, widths, h):
    """Decode every non-empty chunk at its native size (no scaling); widths = native width per decoded frame."""
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', avi, '-noautoscale', '-fps_mode', 'passthrough', '-f', 'rawvideo',
                          '-pix_fmt', 'rgb555le', '-'], check=True, capture_output=True).stdout
    out, p = [], 0
    for w in widths:
        n = w * h * 2
        out.append(np.frombuffer(raw[p:p + n], '<u2').reshape(h, w))
        p += n
    if p != len(raw):
        raise ValueError('native decode size mismatch')
    return out


def _resize_f(a, w, h, method=Image.BOX):
    if a.ndim == 2:
        return np.asarray(Image.fromarray(a.astype(np.float32), 'F').resize((w, h), method))
    return np.stack([_resize_f(a[..., c], w, h, method) for c in range(a.shape[-1])], -1)


def hdr_width(d, frame, hsize):
    """native width stored in a frame's TM1 header"""
    o = frame[0]
    hb = bytes(d[o + i] ^ d[o + i + 1] for i in range(1, hsize))
    return struct.unpack('<H', hb[5:7])[0]


def clip_dims(avi):
    d, fr, hdrs, params = read_avi_info(avi)
    return params['width'], params['height'], d, fr, hdrs


def verify_clip(orig, new, widths, h, comp_by_k, sub_masks=None, On_cached=None, drop=()):
    """Checks on a re-encoded clip: file size, audio chunk identity, native-size decode of every frame: changed
    frames vs their composite (PSNR), all other frames bit-exact vs the original decode."""
    do, dn = open(orig, 'rb').read(), open(new, 'rb').read()
    co, cn = avi_chunks(do), avi_chunks(dn)
    # audio chunks: same position, size and bytes (video chunk sizes may differ inside frame pools)
    audio_same = len(co) == len(cn) and all(a[0] == b[0] and (a[0] == b'00dc' or (a[1:] == b[1:] and do[a[1]:a[1] + a[2]] == dn[b[1]:b[1] + b[2]]))
                                          for a, b in zip(co, cn))
    On = On_cached if On_cached is not None else decode_native(orig, widths, h)
    keep = [k for k in range(len(widths)) if k not in drop]          # pooled followers are zero-size chunks now
    Nn = dict(zip(keep, decode_native(new, [widths[k] for k in keep], h)))
    ps = [psnr555(Nn[k], c555) for k, c555 in comp_by_k.items()]
    exact = all(((On[k] ^ Nn[k]) & 0x7fff == 0).all() for k in keep if k not in comp_by_k)
    mse = np.mean([10 ** (-p_ / 10) * 961 if p_ < 99 else 0 for p_ in ps]) if ps else 0
    sub = {}
    if sub_masks:
        def ch(x):
            return np.stack([(x >> 10) & 31, (x >> 5) & 31, x & 31], -1).astype(float)
        po, pi = [], []
        for k, m in sub_masks.items():
            xn, xc = ch(Nn[k]), ch(comp_by_k[k]) if k in comp_by_k else ch(On[k])
            eo = ((xn - xc) ** 2)[~m].mean()   # outside the box the target is the original (or card composite)
            ei = ((xn - xc) ** 2)[m].mean()
            po.append(99.0 if eo == 0 else 10 * np.log10(961 / eo))
            pi.append(99.0 if ei == 0 else 10 * np.log10(961 / ei))
        ks_ = list(sub_masks)
        worst = sorted(range(len(pi)), key=lambda i: pi[i])[:4] + sorted(range(len(po)), key=lambda i: po[i])[:4]
        sub = dict(sub_worst=[(ks_[i], round(float(pi[i]), 1), round(float(po[i]), 1)) for i in worst], sub_psnr_outside_mean=round(float(np.mean(po)), 2), sub_psnr_outside_min=round(float(np.min(po)), 2),
                   sub_psnr_outside_p5=round(float(np.percentile(po, 5)), 2),
                   sub_psnr_box_mean=round(float(np.mean(pi)), 2), sub_psnr_box_min=round(float(np.min(pi)), 2))
    return dict(**sub, size=len(dn), orig_size=len(do), size_ok=len(dn) <= len(do), audio_chunks_identical=bool(audio_same),
                frames=len(On), changed=len(comp_by_k), frames_decoded=len(keep), unchanged_exact=bool(exact),
                psnr_mean=round(float(np.mean(ps)), 2) if ps else None, psnr_min=round(float(np.min(ps)), 2) if ps else None,
                psnr_mean_8bit_equiv=round(float(np.mean(ps)) + 18.3, 2) if ps else None,
                psnr_pooled=round(float(10 * np.log10(961 / mse)), 2) if mse > 0 else 99.0)


def build_clip(name, spec, fonts, work, out_dir=EN_DIR, workers=None, src_dir=OUT, encode=True, subs=None, style=None):
    """spec: card edits (None = none); subs: subtitle list for this clip (see load_subtitles)."""
    src = os.path.join(src_dir, name + '.AVI')
    w, h, d, fr_all, hdrs_all = clip_dims(src)
    set_dims(w, h)
    # decoded frames map to the non-empty video chunks (zero-size chunks repeat the previous frame)
    nz = [i for i, (o, sz) in enumerate(fr_all) if sz]
    fr = [fr_all[i] for i in nz]
    hdrs = [hdrs_all[i] for i in nz]
    widths = [hdr_width(d, fr_all[i], hdrs_all[i]) for i in nz]
    raw = os.path.join(work, name + '.orig.raw')
    os.makedirs(work, exist_ok=True)
    if not os.path.exists(raw):
        decode_raw(src, raw)
    a = np.fromfile(raw, '<u2').reshape(-1, h, w)
    if len(a) != len(nz):
        raise ValueError('decoded %d frames but %d non-empty chunks' % (len(a), len(nz)))
    F = np.stack([(a >> 10) & 31, (a >> 5) & 31, a & 31], -1).astype(np.float32)
    On = decode_native(src, widths, h)
    out_n = {}
    if spec is None:
        out, log, info = F.copy(), [], []
    elif spec['kind'] == 'fit':
        out, log, info = composite_fit(F, spec, fonts)
    else:
        skip = {k for k, ww in enumerate(widths) if ww != w}
        narrow = {k: np.stack([(On[k] >> 10) & 31, (On[k] >> 5) & 31, On[k] & 31], -1).astype(np.float32) for k in skip}
        out, log, info = composite_fade(F, spec, fonts, times=nz, skip=skip, narrow=narrow)
        out_n = {k: pack_rgb555(v) for k, v in NARROW_OUT.items()}
    # subtitle layer, over the card composite (full-width frames) or the native narrow frame
    wmaps, sub_frames, pre = {}, {}, {}
    if subs:
        spf = avi_spf(src)
        for k in range(len(a)):
            t0 = nz[k] * spf
            t1 = (nz[k + 1] if k + 1 < len(nz) else len(fr_all)) * spf
            s_ = sub_for_interval(subs, t0, t1, style)
            if s_ is None:
                continue
            wk = widths[k]
            A, O = render_sub(s_['en'], wk, h, style, s_.get('pos', 'bottom'))
            if wk == w:
                pre[k] = pack_rgb555(out[k])
                out[k] = apply_sub(out[k], A, O, style)
            else:
                base = out_n[k] if k in out_n else On[k]
                pre[k] = base.astype('<u2')
                out_n[k] = pack_rgb555(apply_sub(np.stack([(base >> 10) & 31, (base >> 5) & 31, base & 31], -1).astype(np.float32), A, O, style))
            wmaps[k] = sub_box(O)
            sub_frames[k] = s_['en']
    new555 = pack_rgb555(out)
    comp = {}
    for t in range(len(a)):
        if widths[t] == w and ((new555[t] ^ On[t]) & 0x7fff).any():
            comp[t] = new555[t]
    for k, v in out_n.items():
        if ((v ^ On[k]) & 0x7fff).any():
            comp[k] = v
    changed = sorted(comp)
    np.save(os.path.join(work, name + '.composite.npy'), new555)
    if not encode:
        return dict(changed=changed, info=info, log=log)
    streams = [None] * len(fr_all)
    env = dict(PK='170', PW='16') if spec and spec['kind'] == 'fade' else None
    sizes, followers = plan_redistribute(name, src, d, fr_all, nz, widths, comp, On, sub_frames, work, style, workers) \
        if sub_frames else ({}, set())
    capk = {k: sizes.get(k, fr[k][1]) - hdrs[k] for k in changed}
    sub_dropped = []
    for tag, ks in (('w', [k for k in changed if widths[k] == w and k not in followers]),
                    ('n', [k for k in changed if widths[k] != w and k not in followers])):
        if not ks:
            continue
        arr = np.stack([comp[k] for k in ks])
        caps = [capk[k] for k in ks]
        wm = None
        if any(k in wmaps for k in ks):
            wm = np.stack([wmaps[k] if k in wmaps else np.zeros(comp[k].shape, bool) for k in ks]).astype(np.uint8) * 255
            env = dict(env or {}, WMK=str(style['wmk']))
        st, rec, elog = encode_frames(arr, caps, os.path.join(work, name + '.enc' + tag), workers=workers, env=env, wmap=wm)
        for k, s_, c_ in zip(ks, st, caps):
            if len(s_) > c_:
                raise ValueError('%s frame %d over cap' % (name, k))
            streams[nz[k]] = s_
        # fallback: a subtitled frame whose budget could not hold the text (box PSNR < SUB_FAIL_BOX or picture
        # PSNR < SUB_FAIL_OUT, e.g. a white or black frame at the minimum stream size that could not be pooled)
        # loses its subtitle for that frame instead of showing a broken picture
        bad = []
        for i, k in enumerate(ks):
            if k not in wmaps:
                continue
            m = wmaps[k]
            x, y = [np.stack([(v >> 10) & 31, (v >> 5) & 31, v & 31], -1).astype(float) for v in (rec[i] & 0x7fff, comp[k])]
            e = (x - y) ** 2
            pb = 10 * np.log10(961 / max(e[m].mean(), 1e-9))
            po = 10 * np.log10(961 / max(e[~m].mean(), 1e-9))
            if pb < SUB_FAIL_BOX or po < SUB_FAIL_OUT:
                bad.append(k)
        for k in bad:
            sub_dropped.append(k)
            del wmaps[k]
            if not ((pre[k] ^ On[k]) & 0x7fff).any() and k not in sizes:
                streams[nz[k]] = None           # original chunk bytes
                del comp[k]
            else:
                comp[k] = pre[k]
        rk = [k for k in bad if k in comp]
        if rk:
            st2, _, _ = encode_frames(np.stack([comp[k] for k in rk]), [capk[k] for k in rk],
                                      os.path.join(work, name + '.encf' + tag), workers=workers, env=env)
            for k, s_ in zip(rk, st2):
                if len(s_) > capk[k]:
                    raise ValueError('%s frame %d over cap' % (name, k))
                streams[nz[k]] = s_
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, name + '.AVI')
    if sizes:
        rs = {nz[k]: v for k, v in sizes.items()}
        rs.update({nz[k]: 0 for k in followers})
        build_avi_resized(src, streams, rs, dst)
    else:
        build_avi(src, streams, dst)
    chk = verify_clip(src, dst, widths, h, {k: v for k, v in comp.items() if k not in followers},
                      {k: v for k, v in wmaps.items() if k not in followers}, On, drop=followers)
    chk['over_cap'] = []
    chk['resized_frames'] = len(sizes)
    chk['sub_dropped_frames'] = [[k, round(nz[k] * avi_spf(src), 2)] for k in sorted(sub_dropped)]
    chk['dropped_frames'] = len(followers)
    chk['subtitled_frames'] = len(wmaps)
    chk['subtitles'] = len(subs or [])
    chk['changed_chunks'] = [nz[k] for k in changed]
    chk['narrow_frames_edited'] = sum(1 for k in changed if widths[k] != w)
    chk['info'] = info
    json.dump(dict(check=chk, log=log), open(os.path.join(work, name + '.build.json'), 'w'))
    import shutil, glob as _glob
    for p_ in _glob.glob(os.path.join(work, name + '.enc*')) + _glob.glob(os.path.join(work, name + '.lossless*')):
        shutil.rmtree(p_, ignore_errors=True)   # large per-frame encoder scratch; the AVI and build.json are kept
    for p_ in (raw, os.path.join(work, name + '.composite.npy')):
        if os.path.exists(p_):
            os.remove(p_)                         # ~90 MB each; re-decoded on the next build
    return chk


def contact_sheet(name, new555_path, frames, out_png, w, h, scale=2, cols=6, orig=None):
    comp = np.load(new555_path)
    def rgb(v):
        v = v.astype(np.uint16)
        return np.stack([((v >> 10) & 31) * 255 // 31, ((v >> 5) & 31) * 255 // 31, (v & 31) * 255 // 31], -1).astype(np.uint8)
    tiles = []
    for t in frames:
        im = Image.fromarray(rgb(comp[t])).resize((w * scale, h * scale), Image.NEAREST)
        ImageDraw.Draw(im).text((2, 2), '%s f%d' % (name, t), fill=(255, 255, 0))
        tiles.append(im)
    rows = -(-len(tiles) // cols)
    sheet = Image.new('RGB', (cols * w * scale, rows * h * scale))
    for i, im in enumerate(tiles):
        sheet.paste(im, ((i % cols) * w * scale, (i // cols) * h * scale))
    sheet.save(out_png)


# ---------------------------------------------------------------- subtitle layer (burned-in speech subtitles)
# translation/fmv/subtitles.json: {"style": {...}, "subtitles": {CLIP: [{"start", "end", "ja", "en", "confidence",
# optional "pos": "top"}]}}.  "en" may contain "\n" for a manual line break; otherwise it is wrapped into at most
# two balanced lines.  Text is laid out in display space (every frame is shown 288 px wide: 192-wide video frames
# are stretched 1.5x by the player), rendered 4x supersampled and box-filtered to the frame's native width, so it
# looks the same on 288- and 192-wide frames.  White text, 1 native-px dark outline, bottom-centred.
SUB_STYLE = dict(font='/System/Library/Fonts/Supplemental/Tahoma Bold.ttf', size=10, pitch=11, bottom=4, top=4,
                 margin=8, display_w=288, outline=1.6, text=31.0, dark=1.0, wmk=12)
_SUB_CACHE = {}


def load_subtitles():
    p = os.path.join(SPEC_DIR, 'subtitles.json')
    if not os.path.exists(p):
        return {}, dict(SUB_STYLE)
    d = json.load(open(p, encoding='utf-8'))
    return d.get('subtitles', {}), dict(SUB_STYLE, **d.get('style', {}))


def wrap_sub(text, font, maxw):
    """manual '\n' breaks, else one line if it fits, else the most balanced two-line split at a space."""
    if '\n' in text:
        lines = text.split('\n')
    elif font.getlength(text) <= maxw:
        lines = [text]
    else:
        words = text.split(' ')
        best = None
        for i in range(1, len(words)):
            a, b = ' '.join(words[:i]), ' '.join(words[i:])
            m = max(font.getlength(a), font.getlength(b))
            if best is None or m < best[0]:
                best = (m, [a, b])
        lines = best[1]
    if len(lines) > 2 or max(font.getlength(l) for l in lines) > maxw:
        raise ValueError('subtitle does not fit two lines: %r' % text)
    return lines


def _maxf(a):
    P = np.pad(a, 1)
    h, w = a.shape
    return np.max([P[dy:dy + h, dx:dx + w] for dy in range(3) for dx in range(3)], 0)


def render_sub(text, w, h, style, pos='bottom'):
    """(text alpha, outline alpha) float (h, w) masks at native width w."""
    key = (text, w, h, pos, json.dumps(style, sort_keys=True))
    if key in _SUB_CACHE:
        return _SUB_CACHE[key]
    ss, dw = 4, style['display_w']
    f = ImageFont.truetype(style['font'], style['size'] * ss)
    lines = wrap_sub(text, f, (dw - 2 * style['margin']) * ss)
    pitch = style['pitch'] * ss
    asc, desc = f.getmetrics()
    block = pitch * (len(lines) - 1) + asc + desc
    y0 = style['top'] * ss if pos == 'top' else h * ss - style['bottom'] * ss - block
    im = Image.new('L', (dw * ss, h * ss), 0)
    d = ImageDraw.Draw(im)
    for i, l in enumerate(lines):
        d.text(((dw * ss - f.getlength(l)) / 2, y0 + i * pitch), l, font=f, fill=255)
    A = np.asarray(im.resize((w, h), Image.BOX), np.float32) / 255.0
    O = np.clip(_maxf(A) * style['outline'], 0, 1)
    _SUB_CACHE[key] = (A, O)
    return A, O


def apply_sub(frame, A, O, style):
    """frame: float (h, w, 3) on the 0..31 scale."""
    f = frame * (1 - O[..., None]) + style['dark'] * O[..., None]
    return f * (1 - A[..., None]) + style['text'] * A[..., None]


def sub_at(subs, t):
    for s_ in subs:
        if s_['start'] <= t < s_['end']:
            return s_
    return None


def sub_for_interval(subs, t0, t1, style):
    """The subtitle for a decoded frame shown from t0 to t1 (a held frame -- zero-size repeat chunks -- can span
    several seconds).  Subtitles overlapping at least half of min(their duration, the hold) qualify; two that
    each fit one line are stacked (a still shown across two cues), otherwise the larger overlap wins."""
    cand = []
    for s_ in subs:
        ov = min(t1, s_['end']) - max(t0, s_['start'])
        if ov > 0 and (s_['start'] <= t0 < s_['end'] or ov >= 0.5 * min(s_['end'] - s_['start'], t1 - t0)):
            cand.append((ov, s_))
    if not cand:
        return None
    if len(cand) == 1 or t1 - t0 <= 0.5:
        return max(cand, key=lambda c: c[0])[1]
    cand.sort(key=lambda c: c[1]['start'])
    f = ImageFont.truetype(style['font'], style['size'] * 4)
    maxw = (style['display_w'] - 2 * style['margin']) * 4
    two = cand[:2]
    if len(cand) == 2 and all('\n' not in c[1]['en'] and f.getlength(c[1]['en']) <= maxw for c in two) \
            and two[0][1].get('pos', 'bottom') == two[1][1].get('pos', 'bottom'):
        return dict(two[0][1], en=two[0][1]['en'] + '\n' + two[1][1]['en'])
    return max(cand, key=lambda c: c[0])[1]


def sub_box(O):
    """bool mask of the subtitle footprint (outline + 1 px), used for the encoder weight map and PSNR split."""
    return _maxf((O > 0.02).astype(np.float32)) > 0


def avi_spf(path):
    """seconds per frame from the avih header"""
    d = open(path, 'rb').read(4096)
    i = d.find(b'avih')
    return struct.unpack('<I', d[i + 8:i + 12])[0] / 1e6


POOL_STATIC_DB = 36.0   # consecutive original frames this similar (rgb555 PSNR) may share one pooled keyframe
POOL_MAX = 4
POOL_NEAR_MIN = 800
SUB_FAIL_BOX, SUB_FAIL_OUT = 15.0, 20.0


def plan_pools(name, src, d, fr_all, nz, widths, comp, On, sub_frames, work, style, workers):
    """Frame pooling for subtitled frames that cannot hold the text in their own byte budget.  Many narration
    frames are black or still and coded at (or near) the minimum TrueMotion stream size, so no in-place encode
    can add text.  When the next decoded frame(s) are the next chunks (no audio between), show the same subtitle
    and are near-identical in the original, their payload bytes are pooled into the first frame and they become
    zero-size repeat chunks.  Moving pictures are never pooled; they use the in-place rate-distortion encode.
    Returns {leader k: [follower k, ...]} in decoded-frame indices."""
    ch = avi_chunks(d)
    vid = [j for j, c in enumerate(ch) if c[0] == b'00dc']
    ks = sorted(sub_frames)
    need = {}
    for wd in sorted({widths[k] for k in ks}):
        kk = [k for k in ks if widths[k] == wd]
        st, _, _ = encode_frames(np.stack([comp[k] for k in kk]), [1 << 30] * len(kk), os.path.join(work, name + '.lossless%d' % wd),
                                 lam=0, workers=workers)
        need.update({k: len(s_) for k, s_ in zip(kk, st)})
    hdr_k = {k: tm1_header_size(d[fr_all[nz[k]][0]]) for k in ks}
    def cap(k):
        return fr_all[nz[k]][1] - hdr_k[k]
    def near_min(k):
        # coded within POOL_NEAR_MIN bytes of the smallest possible TrueMotion stream (every byte a 4-delta
        # vector): no in-place encode can draw text here, so pooling is the only way (fades on credit cards)
        return cap(k) < minsize(k) + POOL_NEAR_MIN
    def minsize(k):
        return (widths[k] // 2) * (On[k].shape[0] // 4 * 6) // 4 + 4
    def hopeless(k):
        # the text costs more bytes than zeroing every other delta could free
        return need[k] - cap(k) > cap(k) - minsize(k)
    def joinable(a, b):
        return (b == a + 1 and b in sub_frames and sub_frames[b] == sub_frames[a] and widths[a] == widths[b]
                and vid[nz[b]] == vid[nz[a]] + 1 and nz[b] == nz[a] + 1
                and (psnr555(On[a], On[b]) >= POOL_STATIC_DB or (near_min(a) and near_min(b)) or hopeless(a) or hopeless(b)))
    # maximal runs of mutually poolable frames, then greedy groups inside each run; a short tail joins the
    # previous group so the last frame before an audio chunk is not left alone
    runs, cur = [], [ks[0]] if ks else []
    for a_, b_ in zip(ks, ks[1:]):
        if joinable(a_, b_):
            cur.append(b_)
        else:
            runs.append(cur)
            cur = [b_]
    if cur:
        runs.append(cur)
    pools = {}
    for run in runs:
        groups, i = [], 0
        while i < len(run):
            g, total = [run[i]], cap(run[i])
            while total < need[run[i]] * 1.01 + 16 and len(g) < POOL_MAX and i + len(g) < len(run):
                g.append(run[i + len(g)])
                total += fr_all[nz[g[-1]]][1]
            if total < need[run[i]] and groups and len(groups[-1]) + len(g) <= POOL_MAX:
                groups[-1] += g
            else:
                groups.append(g)
            i += len(g)
        for g in groups:
            if len(g) > 1:
                pools[g[0]] = g[1:]
    return pools


def plan_redistribute(name, src, d, fr_all, nz, widths, comp, On, sub_frames, work, style, workers):
    """Temporal byte redistribution for subtitled frames.  A TrueMotion keyframe has no spare bytes (black and
    still frames sit at the minimum stream size, moving frames fill their chunk), and the text costs ~1-2 KB, so
    an in-place encode has to smear the whole picture.  Instead, inside each run of adjacent subtitled chunks
    (no audio chunk between, same width), the fewest evenly spaced frames are dropped (zero-size repeat chunks)
    so their bytes cover every kept frame's lossless size: kept frames are the exact original picture plus the
    subtitle.  Returns ({kept k: new payload size}, {dropped k}); runs that cannot be covered are left to the
    in-place rate-distortion encode."""
    ch = avi_chunks(d)
    vid = [j for j, c in enumerate(ch) if c[0] == b'00dc']
    ks = sorted(sub_frames)
    need = {}
    for wd in sorted({widths[k] for k in ks}):
        kk = [k for k in ks if widths[k] == wd]
        st, _, _ = encode_frames(np.stack([comp[k] for k in kk]), [1 << 30] * len(kk), os.path.join(work, name + '.lossless%d' % wd),
                                 lam=0, workers=workers)
        need.update({k: len(s_) for k, s_ in zip(kk, st)})
    hdr_k = {k: tm1_header_size(d[fr_all[nz[k]][0]]) for k in ks}
    def adj(a, b):
        return b == a + 1 and widths[a] == widths[b] and nz[b] == nz[a] + 1 and vid[nz[b]] == vid[nz[a]] + 1
    runs, cur = [], []
    for k in ks:
        if cur and adj(cur[-1], k):
            cur.append(k)
        else:
            if cur:
                runs.append(cur)
            cur = [k]
    if cur:
        runs.append(cur)
    sizes, drops = {}, set()
    for run in runs:
        n = len(run)
        caps = [fr_all[nz[k]][1] for k in run]
        dfc = [max(0, int(need[k] * 1.01) + 16 + hdr_k[k] - c) for k, c in zip(run, caps)]
        dfc = [x + (x & 1) for x in dfc]
        if not any(dfc):
            continue
        for m in range(1, n):
            pos = sorted({min(n - 1, max(1, int(round((j + 1) * n / (m + 1))))) for j in range(m)})
            if len(pos) < m:
                continue
            kept = [i for i in range(n) if i not in pos]
            if sum(dfc[i] for i in kept) <= sum(caps[i] for i in pos):
                break
        else:
            continue
        new = {i: caps[i] + dfc[i] for i in kept}
        slack = sum(caps) - sum(new.values())
        share = (slack // len(kept)) & ~1
        for i in kept:
            new[i] += share
        new[kept[-1]] += sum(caps) - sum(new.values())
        for i in kept:
            sizes[run[i]] = new[i]
        for i in pos:
            sizes[run[i]] = 0
            drops.add(run[i])
    return {k: v for k, v in sizes.items() if v}, drops


def subtitle_sheets(name, subs, out_dir, en_dir=EN_DIR, src_dir=OUT, cols=4):
    """decode the built clip at each subtitle's midpoint (from the AVI, not the composite) and write display-aspect
    (192-wide frames stretched to 288) contact sheets at 1x and 2x, plus a 3x zoom of the subtitle band."""
    src, new = os.path.join(src_dir, name + '.AVI'), os.path.join(en_dir, name + '.AVI')
    w, h, d, fr_all, hdrs_all = clip_dims(new)      # the built clip's own chunk list (pooled frames are zero-size)
    nz = [i for i, (o, sz) in enumerate(fr_all) if sz]
    widths = [hdr_width(d, fr_all[i], hdrs_all[i]) for i in nz]
    Nn = decode_native(new, widths, h)
    spf = avi_spf(src)
    os.makedirs(out_dir, exist_ok=True)
    tiles = []
    for i, s_ in enumerate(subs):
        tm = (s_['start'] + s_['end']) / 2
        k = max(j for j in range(len(nz)) if nz[j] * spf <= tm)
        v = Nn[k].astype(np.uint16)
        rgb = np.stack([((v >> 10) & 31) * 255 // 31, ((v >> 5) & 31) * 255 // 31, (v & 31) * 255 // 31], -1).astype(np.uint8)
        im = Image.fromarray(rgb).resize((288, h), Image.NEAREST)
        tiles.append((i, k, tm, im))
    paths = []
    for scale in (1, 2):
        rows = -(-len(tiles) // cols)
        lab = 10 if scale == 1 else 14
        sheet = Image.new('RGB', (cols * 288 * scale, rows * (h * scale + lab)), (40, 40, 40))
        dr = ImageDraw.Draw(sheet)
        for j, (i, k, tm, im) in enumerate(tiles):
            x, y = (j % cols) * 288 * scale, (j // cols) * (h * scale + lab)
            sheet.paste(im.resize((288 * scale, h * scale), Image.NEAREST), (x, y + lab))
            dr.text((x + 2, y), '%s #%d f%d %.1fs' % (name, i, k, tm), fill=(255, 255, 0))
        p = os.path.join(out_dir, '%s-%dx.png' % (name, scale))
        sheet.save(p)
        paths.append(p)
    return paths


# ---------------------------------------------------------------- pack integration (Track 2 FMAP sectors)

def fmv_replacements(disc, en_dir=EN_DIR, names=None, merge_gap=8):
    """{fad: 2048-byte sector} for every re-encoded clip in en_dir, ready for
    eng_fmap.combine_replacements(source_pack, replacements, disc).  Only sectors whose bytes differ are
    returned; gaps of <= merge_gap unchanged sectors are filled with the original bytes to keep the FMAP run
    count low (limit 512).  The new AVI must have exactly the original file size (build_avi guarantees it)."""
    files = {n: (fad, size) for n, fad, size in disc.files()}
    out = {}
    for name in names or NAMES:
        path = os.path.join(en_dir, name + '.AVI')
        if not os.path.exists(path) or name + '.AVI' not in files:
            continue
        fad, size = files[name + '.AVI']
        new = open(path, 'rb').read()
        if len(new) != size:
            raise ValueError('%s: size %d != original %d' % (name, len(new), size))
        diff = {}
        for i in range((size + 2047) // 2048):
            sec = new[i * 2048:(i + 1) * 2048]
            old = disc.read(fad + i)
            sec = sec + old[len(sec):]          # keep the original tail bytes of the last sector
            if sec != old:
                diff[fad + i] = sec
        keys = sorted(diff)
        for a, b in zip(keys, keys[1:]):
            if 1 < b - a <= merge_gap + 1:
                for f in range(a + 1, b):
                    diff[f] = disc.read(f)
        out.update(diff)
    return out


def coalesce(repl, disc, budget):
    """Fill the smallest gaps between replacement runs with original sectors until there are <= budget runs."""
    keys = sorted(repl)
    starts = [keys[0]] + [b for a, b in zip(keys, keys[1:]) if b != a + 1]
    if len(starts) <= budget:
        return repl
    ends = [a for a, b in zip(keys, keys[1:]) if b != a + 1] + [keys[-1]]
    gaps = sorted(range(len(starts) - 1), key=lambda i: starts[i + 1] - ends[i])
    out = dict(repl)
    for i in gaps[:len(starts) - budget]:
        for f in range(ends[i] + 1, starts[i + 1]):
            out[f] = disc.read(f)
    return out


def pack_fmv(cue, source_pack, out_pack, names=None, drop_fmap=False, max_runs=None):
    """Merge the FMV sector replacements into an SRTR pack (v1 or v2 FMAP) and write an FMAP v2 pack.
    max_runs: coalesce the FMV runs (fill the smallest gaps with original sectors) to fit that FMAP run total."""
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    from saturn_disc import Disc
    import eng_fmap
    src = open(source_pack, 'rb').read()
    if drop_fmap:
        version, sections = eng_fmap.parse_pack(src)
        sections.pop(b'FMAP', None)
        src = eng_fmap.serialize_pack(sections, version=1)
    with Disc(cue) as disc:
        repl = fmv_replacements(disc, names=names)
        keys = sorted(repl)
        raw_runs = 1 + sum(1 for a, b in zip(keys, keys[1:]) if b != a + 1)
        base_runs = 0
        version, sections = eng_fmap.parse_pack(src)
        if version == 2 and b'FMAP' in sections:
            base_runs = len(eng_fmap._decode_fmap_runs(sections[b'FMAP']))
        if max_runs:
            repl = coalesce(repl, disc, max_runs - base_runs)
        pack = eng_fmap.combine_replacements(src, repl, disc)
    os.makedirs(os.path.dirname(os.path.abspath(out_pack)), exist_ok=True)
    open(out_pack, 'wb').write(pack)
    version, sections = eng_fmap.parse_pack(pack)
    runs = eng_fmap._decode_fmap_runs(sections[b'FMAP'])
    return dict(sectors=sum(r[1] for r in runs), runs=len(runs), pack_bytes=len(pack),
                fmv_sectors=len(repl), fmv_runs_uncoalesced=raw_runs, source_runs=base_runs)


# ---------------------------------------------------------------- CLI

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['list', 'extract', 'frames', 'tm1-selftest', 'proto-chap02', 'build', 'pack', 'subsheets'])
    ap.add_argument('--workers', type=int, default=None, help='build: parallel encoder processes')
    ap.add_argument('--no-subs', action='store_true', help='build: card edits only (no subtitle layer)')
    ap.add_argument('--sheet-dir', default=os.path.normpath(os.path.join(OUT, '..', '..', 'fmv-subs')))
    ap.add_argument('--max-runs', type=int, default=None, help='pack: coalesce FMV runs so the pack has <= this many FMAP runs')
    ap.add_argument('--cue')
    ap.add_argument('--source-pack')
    ap.add_argument('--out-pack')
    ap.add_argument('--drop-fmap', action='store_true')
    ap.add_argument('--track2', default=T2)
    ap.add_argument('--out', default=OUT)
    ap.add_argument('--names', nargs='*')
    ap.add_argument('--step', type=float, default=0.5)
    ap.add_argument('--clip', default='CHAP02')
    ap.add_argument('--work', default=os.path.join(OUT, 'work'))
    ap.add_argument('--out-avi', default=os.path.join(OUT, 'CHAP02_EN_proto.AVI'))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if a.cmd == 'build':
        clips, fonts = load_specs()
        subs, style = load_subtitles()
        if a.no_subs:
            subs = {}
        summ_p = os.path.join(EN_DIR, 'summary.json')
        summ = json.load(open(summ_p)) if os.path.exists(summ_p) else {}
        for n in a.names or sorted(set(clips) | {k for k, v in subs.items() if v}):
            r = build_clip(n, clips.get(n), fonts, a.work, subs=subs.get(n), style=style, workers=a.workers)
            summ[n] = {k: v for k, v in r.items() if k not in ('info', 'changed_chunks')}
            summ[n]['over_cap'] = len(r['over_cap'])
            print(n, json.dumps(summ[n]))
            json.dump(summ, open(summ_p, 'w'), indent=1)
        return
    if a.cmd == 'subsheets':
        subs, style = load_subtitles()
        for n in a.names or sorted(k for k, v in subs.items() if v):
            print(n, subtitle_sheets(n, subs[n], a.sheet_dir))
        return
    if a.cmd == 'pack':
        print(json.dumps(pack_fmv(a.cue, a.source_pack, a.out_pack, a.names, a.drop_fmap, max_runs=a.max_runs)))
        return
    if a.cmd == 'tm1-selftest':
        tm1_selftest(a.clip, a.work)
        return
    if a.cmd == 'proto-chap02':
        print(json.dumps(proto_chap02(a.work, a.out_avi), indent=1))
        return
    clips = scan(a.track2)
    if a.cmd == 'list':
        print(json.dumps(clips, indent=1))
        return
    for c in clips:
        if a.names and c['name'] not in a.names:
            continue
        p = os.path.join(a.out, c['name'] + '.AVI')
        if a.cmd == 'extract':
            if not os.path.exists(p):
                open(p, 'wb').write(read_extent(a.track2, c['sector'], c['file_size']))
        else:
            d = os.path.join(a.out, 'frames', c['name'])
            os.makedirs(d, exist_ok=True)
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', p, '-vf', 'fps=%g' % (1 / a.step), '-q:v', '3',
                            os.path.join(d, '%04d.jpg')], check=True)


if __name__ == '__main__':
    main()
