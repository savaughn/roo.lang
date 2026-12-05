#!/usr/bin/env python3
"""Build the local stock-emulator RAM trace for the exact rerelease."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SDK = ROOT / 'sdk'
BASE = 0x027e0000
INIT_LITERAL = 0x06063768
NATIVE_INIT = 0x0604caa4
FONT_BASE = 0x02700000
CART_BASE = 0x02400000  # start of the 4 MB extram4 cartridge window
CART_END = 0x02800000
FONT_LITERAL = 0x0604f4bc
NATIVE_FONT = 0x0603ead2
sys.path.insert(0, str(ROOT / 'tools'))
from executable_sdk import fingerprint
from saturn_disc import Disc
from toolchain import tool


def compile_probe(out, name, base, *sources):
    linker = out / f'{name}.ld'
    linker.write_text((SDK / 'roo.ld').read_text().replace('0x02800000', f'{base:#x}'))
    gcc = str(tool('gcc'))
    objects = []
    for index, source in enumerate((SDK / 'src/start.S', SDK / 'src/helpers.c', *sources)):
        obj = out / f'{name}-{index}.o'
        subprocess.run([gcc, '-m2', '-Os', '-std=c99', '-ffreestanding', '-fno-builtin',
                        '-I', str(SDK / 'include'), '-c', str(source), '-o', str(obj)], check=True)
        objects.append(str(obj))
    elf = out / f'{name}.elf'
    binary = out / f'{name}.bin'
    subprocess.run([gcc, '-m2', '-nostartfiles', '-nostdlib', '-T', str(linker),
                    *objects, '-lgcc', '-o', str(elf)], check=True)
    subprocess.run([str(tool('objcopy')), '-O', 'binary', str(elf), str(binary)], check=True)
    symbols = {name: int(address, 16) for address, _, name in map(str.split,
               subprocess.check_output([str(tool('nm')), '-n', str(elf)], text=True).splitlines())}
    return binary, symbols


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--paired-font', type=Path, help='paired-font.c from the exact SD build')
    parser.add_argument('--font-base', type=lambda v: int(v, 0), default=FONT_BASE,
                        help=f'load address of the paired renderer + tile table (default {FONT_BASE:#x}); '
                             f'use {CART_BASE:#x} for tables too large for the window below the trace blob')
    args = parser.parse_args()
    target = json.loads((HERE / 'rerelease-target.json').read_text())
    with Disc(args.image) as disc:
        if fingerprint(disc) != target:
            raise ValueError('Disc does not match T-20115G V1.001 target')
        first = target['first_read']
        executable = disc.file_bytes(first['fad'], first['size'])
        offset = INIT_LITERAL - first['load_address']
        if struct.unpack_from('>I', executable, offset)[0] != NATIVE_INIT:
            raise ValueError('Scenario initializer literal differs from the verified target')
        if args.paired_font:
            offset = FONT_LITERAL - first['load_address']
            if struct.unpack_from('>I', executable, offset)[0] != NATIVE_FONT:
                raise ValueError('Scenario renderer literal differs from the verified target')
    args.out.mkdir(parents=True, exist_ok=False)
    binary, symbols = compile_probe(args.out, 'trace', BASE, HERE / 'trace_messages.c')
    boot = symbols['_roo_boot_info'] - BASE
    blob = bytearray(binary.read_bytes().ljust(symbols['__roo_end'] - BASE, b'\0'))
    if len(blob) > 65536 or blob[boot:boot + 4] != b'ROO1':
        raise ValueError('Trace layout outside the stock RAM diagnostic bounds')
    # The emulator injects these initialized bytes and calls the trace routine
    # directly. It does not run the translation pack startup code.
    struct.pack_into('>IIII', blob, boot + 32, 0x444f4e45, symbols['_records'], 140, 0)
    binary.write_bytes(blob)
    literal = args.out / 'init-literal.bin'
    literal.write_bytes(struct.pack('>I', symbols['_trace_message']))
    audit = dict(target=target, sdk_boot_info_offset=boot, blob_base=BASE, replacements=[])
    (args.out / 'trace-audit.json').write_text(json.dumps(audit, indent=2) + '\n')
    options = (f'--cart extram4 --load {BASE:#x}:{binary}@45 '
               f'--load {INIT_LITERAL:#x}:{literal}@45 --dump {BASE:#x}:65536:blob.bin')
    if args.paired_font:
        source = HERE.parent / 'translation' / 'sd_paired_entry.c'
        font_base = args.font_base
        if not CART_BASE <= font_base < CART_END or font_base & 3:
            raise ValueError(f'--font-base {font_base:#x} is outside the extram4 window or unaligned')
        renderer, symbols = compile_probe(args.out, 'paired', font_base, source, args.paired_font)
        address = symbols['_render_scenario_glyph']
        font_end = symbols['__roo_end']
        if not font_base <= address < font_end <= CART_END:
            raise ValueError('Paired renderer leaves the extram4 window')
        if font_base < BASE + 65536 and font_end > BASE:
            raise ValueError('Paired renderer overlaps the stock trace allocation')
        literal = args.out / 'font-literal.bin'
        literal.write_bytes(struct.pack('>I', address))
        options += f' --load {font_base:#x}:{renderer}@45 --load {FONT_LITERAL:#x}:{literal}@45'
        (args.out / 'probe.json').write_text(json.dumps(dict(
            font_base=font_base, font_end=font_end, renderer_bytes=renderer.stat().st_size,
            renderer_symbol=address, trace_base=BASE, trace_bytes=65536), indent=2) + '\n')
    print(f'Stock replay options: {options}')


if __name__ == '__main__':
    main()
