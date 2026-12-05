#!/usr/bin/env python3
"""Inspect local GS-9051 V1.005 assets; emit metadata only, never payload bytes."""
import argparse
import hashlib
import json
from pathlib import Path

PRG_SHA = '8ac77dc754c8bda09c1e96472cf5909902243e2376d2c9eb02dfda09137688b2'
FONT_START = 0x1195c
FONT_BYTES = 128 * 8

def sha(data):
    return hashlib.sha256(data).hexdigest()

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--files', type=Path, default=Path('build/evangelion/files'))
    ap.add_argument('--high', type=Path)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    prg = (args.files / '0000.PRG').read_bytes()
    assert sha(prg) == PRG_SHA, 'Unsupported executable revision'
    font = prg[FONT_START:FONT_START+FONT_BYTES]
    # Known shapes establish the ASCII indexing of this embedded debug font.
    assert font[33*8:34*8] == bytes.fromhex('0808080800000800')
    assert font[65*8:66*8] == bytes.fromhex('1824427e42424200')
    assert font[97*8:98*8] == bytes.fromhex('00003c043c443a00')
    rows=[]
    for path in sorted(args.files.glob('*')):
        if not path.is_file():
            continue
        b=path.read_bytes()
        kind = ('executable' if path.name == '0000.PRG' else
                'FORM/AIFF' if b[:4] == b'FORM' and b[8:12] == b'AIFF' else
                'FILM' if b[:4] == b'FILM' else
                '68k-sound-driver' if path.name == '1000.CPK' and b'Ver1.33b95/08/31' in b else
                'sound-bank-candidate' if path.name in [f'{n}.CPK' for n in range(1001,1013)] else
                'unclassified')
        rows.append(dict(name=path.name,size=len(b),sha256=sha(b),kind=kind))
    result = dict(executable_sha256=sha(prg), embedded_debug_font=dict(
        file_offset=FONT_START,address=0x06004000+FONT_START,source_bytes=FONT_BYTES,
        glyph_count=128,width=8,height=8,bits_per_pixel=1,
        sha256=sha(font),expanded_bytes=128*8*8,
        init_site='0x0601553e',expand_routine='0x060155c6',destination='0x25e60000'),
        inspected_files=rows)
    if args.high:
        high=args.high.read_bytes()
        result['memory_check']=dict(path=str(args.high),sha256=sha(high),
            font_still_matches=high[0x4000+FONT_START:0x4000+FONT_START+FONT_BYTES]==font)
        assert result['memory_check']['font_still_matches']
    args.out.write_text(json.dumps(result,indent=2)+'\n')
    print(f'{len(rows)} local assets classified; ASCII font assertions passed')
if __name__=='__main__':
    main()
