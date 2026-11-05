"""Synthetic BPE round trips, including full byte alphabets and sector padding."""
import importlib.util
from pathlib import Path
import random
import unittest

path=Path(__file__).resolve().parents[1]/'games/sega-rally/tools/bpe.py'
spec=importlib.util.spec_from_file_location('rally_bpe',path)
bpe=importlib.util.module_from_spec(spec);spec.loader.exec_module(bpe)

class MenuCodecTests(unittest.TestCase):
 def test_binary_alphabets_and_repeated_runs(self):
  rng=random.Random(9047)
  cases=[bytes(range(256))*19,bytes(5000),b'ABABABA'*700,
         bytes(rng.randrange(64) for _ in range(5000)),b'']
  for raw in cases:
   with self.subTest(size=len(raw)):
    body=bpe.encode_block(raw);stream=len(body).to_bytes(4,'big')+body
    self.assertEqual(bpe.dec(stream)[0],raw)

 def test_changed_block_preserves_neighbor_and_padding(self):
  a=b'UNCHANGED'*400;b=b'JAPANESE GRAPHICS'*250
  aa=bpe.encode_block(a);bb=bpe.encode_block(b);body=aa+bb
  original=len(body).to_bytes(4,'big')+body
  changed=a+b'ENGLISH  GRAPHICS'*250
  rebuilt=bpe.replace_blocks(original,changed)
  self.assertEqual(bpe.dec(rebuilt)[0],changed)
  self.assertEqual(rebuilt[4:4+len(aa)],aa)
  # Empty blocks are valid while keeping a streaming resource in its sectors.
  body=rebuilt[4:]+bytes.fromhex('ff80fe0000')*77
  self.assertEqual(bpe.dec(len(body).to_bytes(4,'big')+body)[0],changed)


class PaddingTests(unittest.TestCase):
 def test_empty_blocks_every_size_decode_to_nothing(self):
  for size in range(5,258):
   block=bpe.empty_block(size)
   self.assertEqual(len(block),size)
   self.assertEqual(bpe.dec(len(block).to_bytes(4,'big')+block)[0],b'')
  for size in [0]+list(range(5,1500)):
   pad=bpe.padding(size)
   self.assertEqual(len(pad),size)
   self.assertEqual(bpe.dec(len(pad).to_bytes(4,'big')+pad)[0],b'')
  for size in range(1,5):
   with self.assertRaises(ValueError):bpe.padding(size)

 def test_span_keeps_stored_length_exactly(self):
  rng=random.Random(5)
  chunk=bytes(rng.randrange(40) for _ in range(5000))
  body=bpe.encode_block(chunk)+bpe.encode_block(chunk[:700])
  original=len(body).to_bytes(4,'big')+body
  raw=bpe.dec(original)[0]
  changed=bytearray(raw);changed[100:164]=bytes(64)
  rebuilt=bpe.replace_blocks(original,bytes(changed),span=len(body))
  self.assertEqual(int.from_bytes(rebuilt[:4],'big'),len(body))
  self.assertEqual(len(rebuilt),len(original))
  self.assertEqual(bpe.dec(rebuilt)[0],bytes(changed))
  # Data that cannot fit the original span must fail instead of moving anything.
  noisy=bytes(rng.randrange(256) for _ in range(len(raw)))
  with self.assertRaises(ValueError):bpe.replace_blocks(original,noisy,span=len(body))

 def test_expansion_depth_stays_inside_decoder_stack(self):
  for raw in (bytes(5000),b'AB'*2500,bytes(i//7%5 for i in range(5000))):
   stream=len(bpe.encode_block(raw)).to_bytes(4,'big')+bpe.encode_block(raw)
   self.assertLessEqual(bpe.stream_stack_depth(stream),bpe.MAX_STACK)

 def test_normalize_deep_original_preserves_decoded_data(self):
  # A left-nested chain emits 34 literal zeros with a 34-symbol stack.
  table=bytearray([255,0,0]) # skip 128; symbol 128 = (0,0)
  for symbol in range(129,161):table+=bytes([0,symbol-1,0])
  table+=bytes([127+(256-161)])
  body=bytes(table)+b'\x00\x01\xa0'
  original=len(body).to_bytes(4,'big')+body
  raw=bpe.dec(original)[0]
  self.assertGreater(bpe.stream_stack_depth(original),bpe.MAX_STACK)
  with self.assertRaises(ValueError):bpe.replace_blocks(original,raw)
  rebuilt=bpe.replace_blocks(original,raw,span=len(body),normalize_depth=True)
  self.assertEqual(bpe.dec(rebuilt)[0],raw)
  self.assertEqual(len(rebuilt),len(original))
  self.assertLessEqual(bpe.stream_stack_depth(rebuilt),16)

class MenuMapTests(unittest.TestCase):
 def setUp(self):
  import json
  self.maps=json.loads((Path(__file__).resolve().parents[1]/'games/sega-rally/menu-map.json').read_text())

 def test_targets_scrl_slt_not_cgdata(self):
  asset=self.maps['asset']
  self.assertEqual(asset['name'],'SCRL_SLT.DAT')
  self.assertEqual(asset['sha256'],'afd0b8df9b08fa2fac75e69a409cc4270de6e018a1814b11c05dd26daa1bf499')
  csv=(Path(__file__).resolve().parents[1]/'games/sega-rally/menu.csv').read_text(encoding='utf-8')
  self.assertNotIn('CGDATAAD',csv)
  self.assertIn('SCRL_SLT.DAT',csv)

 def test_text_cells_own_their_tiles_and_leave_art_alone(self):
  for name,layout in self.maps['layouts'].items():
   block=self.maps['blocks'][layout['block']]
   tiles=[t for row in layout['tiles'] for t in row if t is not None]
   self.assertEqual(len(tiles),len(set(tiles)),name)
   self.assertGreaterEqual(min(tiles),block['first_text_tile'])
   self.assertLess(max(tiles),block['tiles'])
   self.assertEqual(sum(row.count(None) for row in layout['tiles']),len(layout['shared_cells']),name)

class GridTests(unittest.TestCase):
 def load(self):
  import sys
  root=Path(__file__).resolve().parents[1]
  for extra in (root/'tools',root/'games/sega-rally/tools'):
   if str(extra) not in sys.path:sys.path.insert(0,str(extra))
  spec=importlib.util.spec_from_file_location('rally_build',root/'games/sega-rally/tools/build_menu.py')
  mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

 def test_ink_on_shared_blank_cell_is_rejected(self):
  m=self.load();layout={'tiles':[[0,None]]}
  raw=bytearray(64);img=[[7]*16 for _ in range(8)]
  with self.assertRaises(ValueError):m.write_grid(raw,layout,img,7+1)
  img=[[7]*16 for _ in range(8)]
  for y in range(8):
   for x in range(8):img[y][x]=3
  self.assertEqual(m.write_grid(raw,layout,img,7),{0})
  self.assertEqual(bytes(raw),bytes([3])*64)
  self.assertEqual(m.grid_image(raw,layout,7)[0][:8],[3]*8)

if __name__=='__main__':unittest.main()
