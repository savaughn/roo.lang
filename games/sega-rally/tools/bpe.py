from pathlib import Path
import struct

def dec(b):
 end=4+int.from_bytes(b[:4],'big');p=4;out=bytearray();blocks=[]
 while p<end:
  start=p;left=list(range(256));right=[0]*256;k=0
  while k<256:
   c=b[p];p+=1
   if c>127:k+=c-127;c=0
   if k==256:break
   for _ in range(c+1):
    left[k]=b[p];p+=1
    if k!=left[k]:right[k]=b[p];p+=1
    k+=1
  n=int.from_bytes(b[p:p+2],'big');p+=2;block=bytearray()
  for t in b[p:p+n]:
   stack=[t]
   while stack:
    t=stack.pop()
    if left[t]==t:block.append(t)
    else:stack.extend((right[t],left[t]))
  p+=n;out+=block;blocks.append((start,p,len(block)))
 assert p==end,(p,end)
 return bytes(out),blocks


MAX_STACK=32 # the SH-2 decoder at 0x06015be4 keeps pending symbols in a 32-byte stack

def symbol_depth(left,right,t,memo=None):
 """Peak stack bytes the decoder needs to expand symbol t from an empty stack."""
 memo={} if memo is None else memo
 if t in memo:return memo[t]
 if left[t]==t:memo[t]=0;return 0
 d=max(2,1+symbol_depth(left,right,left[t],memo),symbol_depth(left,right,right[t],memo))
 memo[t]=d;return d

def table_tokens(table):
 """Parse a table back into (left,right,end_offset)."""
 left=list(range(256));right=[0]*256;k=0;p=0
 while k<256:
  c=table[p];p+=1
  if c>127:k+=c-127;c=0
  if k==256:break
  for _ in range(c+1):
   left[k]=table[p];p+=1
   if k!=left[k]:right[k]=table[p];p+=1
   k+=1
 return left,right,p

def encode_block(raw,max_depth=16,max_merges=256):
 """Gage byte-pair table; each unused byte can name a pair of prior symbols.
 Every symbol keeps its expansion depth within max_depth stack bytes."""
 from collections import Counter
 left=list(range(256)); right=[0]*256; tokens=bytes(raw)
 free=[v for v in range(256) if v not in set(raw)]
 depth={};banned=set();merges=0
 while free and len(tokens)>2 and merges<max_merges:
  counts=Counter(zip(tokens,tokens[1:]))
  cands=[(n,pair) for pair,n in counts.items() if pair not in banned]
  if not cands:break
  n,pair=max(cands)
  if n<4:break
  d=max(2,1+symbol_depth(left,right,pair[0],depth),symbol_depth(left,right,pair[1],depth))
  if d>max_depth:banned.add(pair);continue
  symbol=free.pop();left[symbol],right[symbol]=pair;depth[symbol]=d;merges+=1
  tokens=tokens.replace(bytes(pair),bytes([symbol]))
 table=bytearray();k=0
 while k<256:
  if left[k]==k:
   skip=0
   while k+skip<256 and left[k+skip]==k+skip and skip<128:skip+=1
   table.append(127+skip);k+=skip
   if k==256:break
  else:table.append(0)
  table.append(left[k])
  if left[k]!=k:table.append(right[k])
  k+=1
 return bytes(table)+len(tokens).to_bytes(2,'big')+tokens

def stream_stack_depth(stream):
 """Largest stack requirement over every token the stream's tables can emit."""
 end=4+int.from_bytes(stream[:4],'big');p=4;peak=0
 while p<end:
  left,right,q=table_tokens(stream[p:end])
  n=int.from_bytes(stream[p+q:p+q+2],'big');memo={}
  for t in stream[p+q+2:p+q+2+n]:peak=max(peak,symbol_depth(left,right,t,memo))
  p+=q+2+n
 return peak

def empty_block(size):
 """A valid BPE block that emits nothing, exactly `size` bytes (5..257).
 The table is an identity table (no merges); n=0 tokens follow."""
 if not 5<=size<=257:raise ValueError('empty block size outside 5..257')
 t=size-2;m=t//2
 table=bytearray([255,128]) # skip 128 ids, identity entry for id 128
 k=129
 if t%2:
  for _ in range(m-1):table+=bytes([0,k]);k+=1
  table.append(127+256-k) # skip the rest
 else:
  for _ in range(m-2):table+=bytes([0,k]);k+=1
  s=255-k # skip s ids, then the identity entry for id 255
  table+=bytes([127+s if s else 0,255])
 block=bytes(table)+b'\x00\x00'
 if len(block)!=size:raise ValueError('empty block construction failed')
 return block

def padding(size):
 """Empty blocks totalling exactly `size` bytes; sizes 1..4 are impossible."""
 if size==0:return b''
 if size<5:raise ValueError('padding of 1..4 bytes cannot be made from valid blocks')
 out=[]
 while size:
  s=min(257,size)
  if 0<size-s<5:s-=5
  out.append(empty_block(s));size-=s
 return b''.join(out)

def replace_blocks(original, replacement, span=None, normalize_depth=False):
 """Keep untouched compressed blocks byte for byte, encode changed blocks.
 With span, the result's stored length is exactly span: the changed blocks must
 fit and the remainder is filled with valid empty blocks (fails loudly if not).
 normalize_depth also re-encodes original blocks exceeding MAX_STACK; their
 decoded bytes remain unchanged. BACKUP.DAT has one such original block."""
 raw,blocks=dec(original)
 if len(raw)!=len(replacement):raise ValueError('decoded allocation changed')
 if span is not None and int.from_bytes(original[:4],'big')!=span:raise ValueError('span differs from original stored length')
 def build(cap):
  pieces=[];p=0
  for start,end,n in blocks:
   chunk=replacement[p:p+n]
   old=original[start:end]
   deep=normalize_depth and stream_stack_depth(len(old).to_bytes(4,'big')+old)>MAX_STACK
   pieces.append(old if chunk==raw[p:p+n] and not deep else encode_block(chunk,max_merges=cap))
   p+=n
  return b''.join(pieces)
 body=build(256)
 if span is not None:
  cap=256;seen=set()
  while True:
   pad=span-len(body)
   if pad<0:raise ValueError('re-encoded data exceeds the original stored span: %d > %d'%(len(body),span))
   if pad==0 or pad>=5:body+=padding(pad);break
   # 1..4 spare bytes cannot be filled by valid blocks; encode slightly less tightly.
   cap-=1
   if cap<0 or len(seen)>200:raise ValueError('no valid padding for spare %d bytes'%pad)
   seen.add(cap);body=build(cap)
 encoded=len(body).to_bytes(4,'big')+body
 if span is not None and len(body)!=span:raise ValueError('stored length mismatch')
 if dec(encoded)[0]!=replacement:raise ValueError('BPE round-trip mismatch')
 if stream_stack_depth(encoded)>MAX_STACK:raise ValueError('symbol expansion exceeds the decoder stack')
 return encoded
