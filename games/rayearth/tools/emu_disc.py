#!/usr/bin/env python3
"""Run the Rayearth real-disc pack in `ssrun --backend stock`, which ignores
`--pack`: Mednafen's own CD block returns the Japanese sectors unchanged, as a
real drive does, and this script does the firmware's part by hand.

  * `--cart saroo` maps the cartridge window at 0x02800000. The pack's BLOB,
    taken from the .lang so the shipped bytes run, is loaded there at 1 s with
    the DISC mode word set to 1, as the firmware sets it for a real disc.
  * A pack for several pressings (VARS) gets its variant word set the way the
    firmware sets it: the index of the first record whose product, version
    and IP CRC equal those of `--cue`. No record matches: the script stops,
    as the firmware would load nothing. `--variant N` forces an index, to
    show that the runtime refuses a wrong one.
  * At `--entry-at` seconds (default 11.0), after the BIOS has read the whole
    first-read program and before it starts, the 12-byte entry jump the
    firmware writes is put at 0x06004000.

Mednafen save states do not include the cartridge window, so `--save NAME`
writes NAME.mcs and NAME.cart and `--resume NAME` restores both. After every
run the runtime's counters, the list of files it patched and the bytes at the
hook sites are written to stats.json. A test aid, not part of the pack.

  python3 games/rayearth/tools/emu_disc.py --pack build/.../GS-9018_V1.007.lang \
      --cue SCRATCH/JP.cue --out build/.../emu/boot --seconds 60 -- --shot-every 5
"""
import argparse
import os
import json
import struct
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'tools'))
from saturn_disc import Disc

SSRUN = os.environ.get('SSRUN', 'ssrun')  # the SAROO emulator runner (saroo-macos emu/mednafen/ssrun)
# The Japanese 1.01 BIOS; the first that exists is the default for --bios.
BIOS_PATHS = tuple(p for p in (os.environ.get('SATURN_BIOS'),) if p)
ENTRY = 0x06004000
STATUS = 'magic state refused_at reads matched runs bytes errors last_fad files'.split()
# Sites the stub rewrites (address, length, symbol the last four bytes should
# hold in state 1) come from the build's audit.json; these are the V1.007
# ones for audits written before the builder recorded them.
WRITTEN_V1007 = (('0602d1a0', 4, 'movie_open'), ('0602d2d8', 4, None), ('0602d2f0', 4, None),
                 ('0602d2fc', 4, None), ('0603be34', 12, 'text_glyph'), ('060acd20', 12, 'fread_hook'))


def sections_of(pack):
    data = Path(pack).read_bytes()
    if data[:4] != b'SRTR':
        raise SystemExit('not a pack')
    found = {}
    for i in range(struct.unpack_from('<H', data, 6)[0]):
        tag, offset, length = struct.unpack_from('<4sII', data, 12 + 12 * i)
        found[tag] = data[offset:offset + length]
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--pack', required=True, type=Path, help='GS-9018_V1.00x.lang from build_disc.py (audit.json beside it)')
    ap.add_argument('--cue', required=True, help='a scratch copy of the image the pack was built for')
    ap.add_argument('--out', required=True, type=Path)
    ap.add_argument('--seconds', type=float, default=60)
    ap.add_argument('--entry-at', type=float, default=11.0)
    ap.add_argument('--bios', default=next((x for x in BIOS_PATHS if Path(x).is_file()), None),
                    required=not BIOS_PATHS, help='Japanese 1.01 BIOS (sega_101.bin); default $SATURN_BIOS')
    ap.add_argument('--resume', type=Path, help='NAME: continue from NAME.mcs + NAME.cart')
    ap.add_argument('--save', type=Path, help='NAME: write NAME.mcs + NAME.cart at the end')
    ap.add_argument('--no-pack', action='store_true', help='control run: plain Japanese disc')
    ap.add_argument('--variant', type=int, help='force this variant word instead of matching --cue (refusal test)')
    ap.add_argument('rest', nargs=argparse.REMAINDER, help='after --: more ssrun options (--press, --shot, --shot-every, --dump)')
    a = ap.parse_args()
    audit = json.loads((a.pack.parent / 'audit.json').read_text())
    symbols = {k: int(v, 16) for k, v in audit['symbols'].items()}
    a.out.mkdir(parents=True, exist_ok=True)
    found = sections_of(a.pack)
    variant, variant_at = None, None
    if b'VARS' in found:
        variant_at, count = struct.unpack_from('<II', found[b'VARS'])
        with Disc(a.cue) as disc:
            identity, crc = disc.identity()
        key = identity + struct.pack('<I', crc)
        variant = next((i for i in range(count) if found[b'VARS'][8 + i * 56:28 + i * 56] == key), None)
        if variant is None:
            raise SystemExit('no VARS record matches this disc: the firmware would load no pack')
        written = audit['variants'][variant]['writtenSites']
        if a.variant is not None:
            variant = a.variant
    else:
        written = audit.get('writtenSites', WRITTEN_V1007)
    WRITTEN = [(int(a, 16), n, sym) for a, n, sym in written]
    base, size = struct.unpack_from('<II', found[b'BLOB'])
    blob = bytearray(found[b'BLOB'][8:8 + size])
    if base != 0x02800000 or b'DISC' not in found:
        raise SystemExit('not a real-disc pack')
    cmd = [SSRUN, '--backend', 'stock', '--cart', 'saroo', '--bios-jp', a.bios, '--cue', a.cue,
           '--out', str(a.out), '--seconds', str(a.seconds)]
    if a.resume:
        cmd += ['--state-in', str(a.resume) + '.mcs', '--load', f'0x02800000:{a.resume}.cart@0']
    elif not a.no_pack:
        mode = struct.unpack('<I', found[b'DISC'])[0]
        if mode != 0xffffffff:
            struct.pack_into('>I', blob, mode, 1)
        if variant is not None and variant_at != 0xffffffff:
            struct.pack_into('>I', blob, variant_at, variant)
        (a.out / 'blob.bin').write_bytes(blob)
        (a.out / 'entry.bin').write_bytes(bytes.fromhex('d001402b00090009') + struct.pack('>I', base))
        cmd += ['--load', f'0x02800000:{a.out / "blob.bin"}@1',
                '--load', f'{ENTRY:#x}:{a.out / "entry.bin"}@{a.entry_at}']
    if a.save:
        cmd += ['--state-out', str(a.save.resolve()) + '.mcs',
                '--dump', f'0x02800000:{len(blob)}:{a.save.resolve()}.cart']
    files = audit['files']
    cmd += ['--dump', f'{symbols["disc_status"]:#x}:{4 * len(STATUS)}:{a.out / "status.bin"}',
            '--dump', f'{symbols["disc_file_seen"]:#x}:{files}:{a.out / "seen.bin"}',
            '--dump', f'{symbols["disc_mode"]:#x}:4:{a.out / "mode.bin"}',
            '--dump', f'{ENTRY:#x}:12:{a.out / "entry-after.bin"}']
    if 'diary_status' in symbols:
        cmd += ['--dump', f'{symbols["diary_status"]:#x}:24:{a.out / "diary-status.bin"}']
    for address, length, _ in WRITTEN:
        cmd += ['--dump', f'{address:#x}:{length}:{a.out / f"site-{address:08x}.bin"}']
    cmd += [x for x in a.rest if x != '--']
    r = subprocess.run(cmd, capture_output=True, text=True)
    (a.out / 'ssrun.log').write_text(' '.join(cmd) + '\n' + r.stdout + r.stderr)
    if r.returncode:
        sys.exit(r.stderr[-2000:])
    st = dict(zip(STATUS, struct.unpack(f'>{len(STATUS)}I', (a.out / 'status.bin').read_bytes())))
    st['magic'] = struct.pack('>I', st['magic']).decode('latin1')
    st['refused_at'] = f'{st["refused_at"]:08x}'
    st['mode'] = struct.unpack('>I', (a.out / 'mode.bin').read_bytes())[0]
    st['variant'] = variant
    if 'diary_status' in symbols:
        st['diary'] = dict(zip('magic calls pages bytes errors last'.split(),
                               struct.unpack('>6I', (a.out / 'diary-status.bin').read_bytes())))
    seen = (a.out / 'seen.bin').read_bytes()
    st['seen_files'] = [entry['file'] for entry, flag in zip(audit['fileReport'], seen) if flag]
    st['entry'] = (a.out / 'entry-after.bin').read_bytes().hex()
    sites = {}
    for address, length, symbol in WRITTEN:
        got = (a.out / f'site-{address:08x}.bin').read_bytes()
        sites[f'{address:08x}'] = got.hex()
        if symbol and got[-4:] != struct.pack('>I', symbols[symbol]):
            st.setdefault('sites_not_hooked', []).append(f'{address:08x}')
    st['sites'] = sites
    (a.out / 'stats.json').write_text(json.dumps(st, indent=1) + '\n')
    print(' '.join(f'{k}={v}' for k, v in st.items() if k not in ('sites', 'seen_files')),
          f'seen={len(st["seen_files"])}')


if __name__ == '__main__':
    main()
