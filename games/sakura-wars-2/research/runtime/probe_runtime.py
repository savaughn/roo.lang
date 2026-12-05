#!/usr/bin/env python3
"""Read-only SW2 Rev A static runtime assertions; emits metadata, never payloads."""
import argparse, hashlib, json, struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'tools'))
from saturn_disc import Disc

def probe(cue):
    with Disc(cue) as disc:
        files = {n: (f,s) for n,f,s in disc.files()}
        def read(name): return disc.file_bytes(*files[name])
        b = read('SAKURA.BIN')
        base = struct.unpack_from('>I',disc.ip,0xf0)[0]
        assert base == 0x06005000, hex(base)
        assert b[:12].hex() == '0002cbf0400ed001402b0009'
        assert struct.unpack_from('>I',b,12)[0] == base+0x30
        # Static expected bytes, not a declaration that these hooks have executed.
        candidates = {}
        for name, address, expected in [
            ('filename_read_entry',0x06008368,'2f862f962fa62fb6'),
            ('filename_read_return',0x06008408,'6fe34f266ef66df6'),
            ('cached_overlay_read_entry',0x0600d2c4,'2f862f962fa62fb6'),
            ('cached_overlay_read_commit',0x0600d2fc,'2a926fe34f266ef6'),
        ]:
            actual=b[address-base:address-base+len(bytes.fromhex(expected))].hex()
            assert actual == expected, (name,actual)
            candidates[name]={'address':hex(address),'expected_bytes':expected,'status':'static candidate; no execution trace'}
        sk=read('SAKURA1/SK0101.BIN')
        header=struct.unpack_from('>6I',sk)
        assert header==(0x518,0x18,0x6754,0x7418,0x10584,0x12c00)
        result={'cue':str(Path(cue).resolve()),'product_version':disc.ip[0x20:0x30].decode('ascii'),
          'ip_first_read_address':hex(base),'executable_size':len(b),'executable_sha256':hashlib.sha256(b).hexdigest(),
          'bss_clear_start':'0x0608b450','bss_clear_end_exclusive':'0x060a9224',
          'candidates':candidates,'SK0101':{'size':len(sk),'sha256':hashlib.sha256(sk).hexdigest(),
          'header_be32':[hex(i) for i in header],'message_offset_table_count':struct.unpack_from('>I',sk,header[2])[0],
          'first_16_glyph_words':list(struct.unpack_from('>16H',sk,header[3]))}}
        return result
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('cue');p.add_argument('-o','--output');a=p.parse_args()
    s=json.dumps(probe(a.cue),indent=2)+'\n'
    if a.output:Path(a.output).write_text(s)
    else:print(s,end='')
