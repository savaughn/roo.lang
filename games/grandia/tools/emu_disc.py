#!/usr/bin/env python3
"""Run a Grandia physical-disc pack in `ssrun --backend stock`, which ignores
`--pack`: the stock CD block returns the Japanese sectors unchanged, as a real
drive does, and this script does the firmware's part by hand.

  * `--cart saroo` maps the cartridge window at 0x02800000; the pack's BLOB
    (extracted from the .lang, so the shipped bytes) is loaded there at 1 s;
  * at 10 s, after the BIOS has loaded the first-read program `0` and before it
    runs (it starts at about 11.3 s), the entry's jump literal at 0x0600A008 is
    pointed at the BLOB, which is the 12-byte entry patch the firmware writes.

Mednafen save states do not include that window, so a run can save the state
together with a dump of the window (`--save NAME` writes NAME.mcs and
NAME.cart) and a later run resumes both (`--resume NAME`). Counters from
runtime/disc.h are printed after every run. A test aid, not part of the pack.
"""
import argparse
import json
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
import os
SSRUN = os.environ.get('SSRUN', 'ssrun')  # the SAROO emulator runner (saroo-macos emu/mednafen/ssrun)
BIOS = os.environ.get('SATURN_BIOS', '')  # Japanese 1.01 BIOS, sega_101.bin
STATS = ('magic refused opens vopens requests vrequests en_sectors direct composed jp_pulled loads loads_patched '
         'errors error_mask last_error last_arg flushes alias_lookups').split()


def blob_of(pack):
    d = Path(pack).read_bytes()
    if d[:4] != b'SRTR':
        raise SystemExit('not a pack')
    for i in range(struct.unpack_from('<H', d, 6)[0]):
        tag, off, ln = struct.unpack_from('<4sII', d, 12 + 12 * i)
        if tag == b'BLOB':
            base, size = struct.unpack_from('<II', d, off)
            return base, d[off + 8:off + 8 + size]
    raise SystemExit('no BLOB')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--pack', required=True, type=Path, help='T-4507G_V1.00x.lang from build_disc.py (audit.json beside it)')
    ap.add_argument('--cue', required=True)
    ap.add_argument('--out', required=True, type=Path)
    ap.add_argument('--seconds', type=float, default=60)
    ap.add_argument('--resume', type=Path, help='NAME: continue from NAME.mcs + NAME.cart')
    ap.add_argument('--save', type=Path, help='NAME: write NAME.mcs + NAME.cart at the end')
    ap.add_argument('--no-pack', action='store_true', help='control run: plain Japanese disc')
    ap.add_argument('rest', nargs=argparse.REMAINDER, help='after --: more ssrun options (--press, --shot-every, --load, --dump)')
    a = ap.parse_args()
    audit = json.loads((a.pack.parent / 'audit.json').read_text())
    stats_addr = int(audit['symbols']['_grandia_stats'], 16)
    a.out.mkdir(parents=True, exist_ok=True)
    cmd = [SSRUN, '--backend', 'stock', '--cart', 'saroo', '--bios-jp', BIOS, '--cue', a.cue, '--out', str(a.out),
           '--seconds', str(a.seconds)]
    if a.resume:
        cmd += ['--state-in', str(a.resume) + '.mcs', '--load', f'0x02800000:{a.resume}.cart@0']
    elif not a.no_pack:
        base, blob = blob_of(a.pack)
        if base != 0x02800000:
            raise SystemExit('unexpected BLOB base')
        (a.out / 'blob.bin').write_bytes(blob)
        (a.out / 'entry.bin').write_bytes(struct.pack('>I', base))
        cmd += ['--load', f'0x02800000:{a.out / "blob.bin"}@1', '--load', f'0x0600A008:{a.out / "entry.bin"}@10']
    if a.save:
        cmd += ['--state-out', str(a.save.resolve()) + '.mcs', '--dump', f'0x02800000:{audit["ram_bytes"]}:{a.save}.cart']
    cmd += ['--dump', f'{stats_addr:#x}:{4 * len(STATS)}:{a.out / "stats.bin"}'] + [x for x in a.rest if x != '--']
    r = subprocess.run(cmd, capture_output=True, text=True)
    (a.out / 'ssrun.log').write_text(r.stdout + r.stderr)
    if r.returncode:
        sys.exit(r.stderr[-2000:])
    v = struct.unpack(f'>{len(STATS)}I', (a.out / 'stats.bin').read_bytes())
    st = dict(zip(STATS, v))
    st['magic'] = struct.pack('>I', st['magic']).decode('latin1')
    st['error_mask'] = hex(st['error_mask'])
    st['last_arg'] = hex(st['last_arg'])
    (a.out / 'stats.json').write_text(json.dumps(st, indent=1) + '\n')
    print(' '.join(f'{k}={x}' for k, x in st.items()))


if __name__ == '__main__':
    main()
