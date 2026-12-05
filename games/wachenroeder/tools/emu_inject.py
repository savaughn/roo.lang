#!/usr/bin/env python3
"""Inject the English runtime into `ssrun --backend stock` for screen tests.

The stock backend ignores `.lang` packs, but it gets past the picture-book
sequence that stalls under `--backend saroo`. `--load` can only write work
RAM, so this builds a two-part image:

  * the runtime (hook.c, hook.S, a build's sections.c) linked for the 4 MiB
    RAM cartridge at 0x02400000 (`--cart extram4`), which the game does not use;
  * a 60-byte copier linked at 0x00270000, followed by that runtime image.

The decoder stub first jumps to the copier. On the first decode it copies the
runtime into cartridge RAM, points the stub's literal at the cartridge
trampoline and continues there, so the work-RAM copy may be overwritten later.
0x00270000-0x002a2400 and 0x06082200-0x060a0000 were all zeros during the
first dialogue scene of a stock run (2026-11-08); a runtime larger than the
first region continues in the second. Load after the picture book:

  ssrun --backend stock --cart extram4 ... \\
    --load 0x00270000:OUT/inject.bin@383 --load 0x06082200:OUT/inject_hi.bin@383 \\
    --load 0x060343a0:OUT/stub.bin@384

(Start at 40/44 s, A every 3 s from 60 s.) Cartridge RAM cannot be dumped with
`--dump`, so check results on screen. This is a test aid, not the pack.
"""
import argparse
import os
import struct
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parent
ROO = GAME.parents[1]
CART = 0x02400000
COPIER = 0x00270000
IMAGE = COPIER + 0x100
LIMIT = 0x002a2400
HIGH = 0x06082200  # second zero run in work RAM-H at the same moment
HIGH_LIMIT = 0x060a0000
LITERAL = 0x060343a8  # the stub's jump target word

COPIER_S = '''
    .text
    .global _copy
_copy:
    mov.l r1,@-r15
    mov.l r2,@-r15
    mov.l r3,@-r15
    mov.l src,r0
    mov.l dst,r1
    mov.l cnt,r2
1:  mov.l @r0+,r3
    mov.l r3,@r1
    dt r2
    bf/s 1b
     add #4,r1
    mov.l src2,r0
    mov.l cnt2,r2
    tst r2,r2
    bt 3f
2:  mov.l @r0+,r3
    mov.l r3,@r1
    dt r2
    bf/s 2b
     add #4,r1
3:  mov.l lit,r1
    mov.l entry,r3
    mov.l r3,@r1
    mov.l @r15+,r3
    mov.l @r15+,r2
    mov.l @r15+,r1
    mov.l entry,r0
    jmp @r0
     nop
    .align 2
src:   .long 0x%08x
dst:   .long 0x%08x
cnt:   .long %d
src2:  .long 0x%08x
cnt2:  .long %d
lit:   .long 0x%08x
entry: .long 0x%08x
'''


def run(*cmd):
    return subprocess.run([str(c) for c in cmd], check=True, capture_output=True, text=True).stdout


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--sections', required=True, type=Path, help='sections.c from a build directory')
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    cc = os.environ.get('CROSS_COMPILE', 'sh-elf-')
    out = a.out
    out.mkdir(parents=True, exist_ok=True)
    cflags = ['-m2', '-Os', '-std=c99', '-ffreestanding', '-fno-builtin', '-I', ROO / 'sdk/include']
    objs = []
    for i, src in enumerate([ROO / 'sdk/src/helpers.c', GAME / 'runtime/hook.c',
                             GAME / 'runtime/hook.S', a.sections]):
        obj = out / ('%d.o' % i)
        run(cc + 'gcc', *cflags, '-c', src, '-o', obj)
        objs.append(obj)
    ld = out / 'cart.ld'
    ld.write_text((ROO / 'sdk/roo.ld').read_text().replace('0x02800000', '0x%08x' % CART))
    elf = out / 'cart.elf'
    run(cc + 'gcc', '-m2', '-nostartfiles', '-nostdlib', '-T', ld, *objs, '-o', elf, '-Wl,-e,_wach_decoder_entry')
    run(cc + 'objcopy', '-O', 'binary', elf, out / 'cart.bin')
    sym = {f[2]: int(f[0], 16) for f in (l.split() for l in run(cc + 'nm', elf).splitlines()) if len(f) == 3}
    words = (sym['__roo_end'] - CART + 3) // 4
    runtime = (out / 'cart.bin').read_bytes()
    runtime += bytes(words * 4 - len(runtime))  # bss as zeros
    entry = sym['_wach_decoder_entry']
    first = min(words, (LIMIT - IMAGE) // 4)
    second = words - first
    if second * 4 > HIGH_LIMIT - HIGH:
        raise SystemExit('runtime too large for both free regions (%d bytes)' % (words * 4))
    (out / 'copier.S').write_text(COPIER_S % (IMAGE, CART, first, HIGH, second, LITERAL, entry))
    run(cc + 'gcc', '-m2', '-c', out / 'copier.S', '-o', out / 'copier.o')
    run(cc + 'ld', '-Ttext=0x%08x' % COPIER, out / 'copier.o', '-o', out / 'copier.elf', '-e', '_copy')
    run(cc + 'objcopy', '-O', 'binary', '-j', '.text', out / 'copier.elf', out / 'copier.bin')
    copier = (out / 'copier.bin').read_bytes()
    assert len(copier) <= IMAGE - COPIER
    (out / 'inject.bin').write_bytes(copier + bytes(IMAGE - COPIER - len(copier)) + runtime[:first * 4])
    (out / 'inject_hi.bin').write_bytes(runtime[first * 4:])
    (out / 'stub.bin').write_bytes(bytes.fromhex('d001402b00090009') + struct.pack('>I', COPIER))
    print('inject.bin %d words at 0x%x, inject_hi.bin %d words at 0x%x, runtime 0x%x-0x%x, entry 0x%x'
          % (first, IMAGE, second, HIGH, CART, sym['__roo_end'], entry))


if __name__ == '__main__':
    main()
