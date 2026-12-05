#!/usr/bin/env python3
"""Static walker for the Black/Matrix scenario script VM (T-20115G V1.001).

Two subcommands:

  derive  Symbolically executes each VM opcode handler in the original 1ST.BIN
          (SH-2) to learn how the handler advances the VM cursor, and writes
          scenario-vm-opcodes.json (addresses, sizes, hashes; no code bytes).
  walk    Recursive-descent walk of every SCENARIO.DAT member using that table;
          lists every message operand (metadata only, no text payloads).

Nothing here is a runtime or hardware claim.  The opcode table is static
instruction analysis; the walker is checked against recorded traces by
test_scenario_vm.py.
"""
import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
OPCODES_JSON = HERE / 'scenario-vm-opcodes.json'
DEFAULT_CUE = ROOT / 'build/black-matrix/rerelease/Black-Matrix (Japan) (Rerelease).cue'
DEFAULT_OUT = ROOT / 'build/black-matrix/scenario-vm'

EXE_SHA256 = 'fb9f8484510437d89623a96fc4d0678cd525dd52f95934729cd2b74b6e44daa3'
LOAD = 0x06008400            # rerelease-target.json first_read.load_address == 100697088
# Addresses below are for the V1.001 (T-20115G) executable.  The V1.000 addresses in
# executable.md are the same code shifted by region-dependent amounts; never mix them.
DISPATCH = 0x06062e5e        # V1.000 0x06062cf6
CURSOR_CELL = 0x0607e270     # V1.000 0x0607e0ec
OPCODE_BYTE = 0x06097e80     # V1.000 0x06097cf8
TABLE = 0x0607b18c           # main table; V1.000 0x0607b008
SUB15_TABLE = 0x0607b2ac     # first byte 15, then sub-opcode
SUB14_TABLE = 0x0607b2f8     # first byte 14, then sub-opcode
SUB14_HANDLER, SUB15_HANDLER = 0x06064788, 0x06063ff8
MAIN_OPCODES, SUB15_COUNT, SUB14_COUNT = 72, 19, 91
READERS = {0x6062fe2: 'u8', 0x6062ff0: 'u16', 0x606300e: 'u32', 0x6063044: 'u32', 0x6063098: 'expr'}
MEMBER_BASE_PLUS_16 = 0x20204010   # cursor value after loading a member: member + 16
MESSAGE_STYLE_GLOBAL = 0x0608c12e   # style (r5) is loaded from this halfword, not an operand

# --------------------------------------------------------------------------------------
# SH-2 symbolic explorer (derive only)
# --------------------------------------------------------------------------------------
M32 = 0xffffffff


def s32(x):
    x &= M32
    return x - (1 << 32) if x >> 31 else x


def K(n):
    return ('k', n & M32)


def isk(e):
    return e[0] == 'k'


def norm_add(a, b):
    if isk(a) and isk(b):
        return K(a[1] + b[1])
    for p, q in ((a, b), (b, a)):
        if isk(q):
            if p[0] == 'ptr':
                return ('ptr', p[1] + s32(q[1]))
            if p[0] == 'ptrv':
                return ('ptrv', p[1] + s32(q[1]), p[2])
    if isk(a) and a[1] == 0:
        return b
    if isk(b) and b[1] == 0:
        return a
    return ('add', a, b)


def op1(name, a):
    if isk(a):
        v = a[1]
        table = {'extub': v & 0xff, 'extuw': v & 0xffff,
                 'extsb': (v & 0xff) - (256 if v & 0x80 else 0),
                 'extsw': (v & 0xffff) - (65536 if v & 0x8000 else 0),
                 'shll': v << 1, 'shlr': v >> 1, 'shll2': v << 2, 'shlr2': v >> 2,
                 'shll8': v << 8, 'shlr8': v >> 8, 'shll16': v << 16, 'shlr16': v >> 16,
                 'neg': -v, 'not': ~v, 'shar': s32(v) >> 1,
                 'swapb': (v & 0xffff0000) | ((v & 0xff) << 8) | ((v >> 8) & 0xff),
                 'swapw': ((v & 0xffff) << 16) | (v >> 16)}
        if name in table:
            return K(table[name])
    return (name, a)


def op2(name, a, b):
    if name == 'add':
        return norm_add(a, b)
    if isk(a) and isk(b):
        x, y = a[1], b[1]
        r = {'sub': x - y, 'and': x & y, 'or': x | y, 'xor': x ^ y, 'mul': x * y}.get(name)
        if r is not None:
            return K(r)
    if name == 'sub' and a[0] == 'ptr' and isk(b):
        return ('ptr', a[1] - s32(b[1]))
    if name == 'sub' and a[0] == 'ptr' and b[0] == 'ptr':
        return K(a[1] - b[1])
    return (name, a, b)


def cmp_t(kind, a, b):
    if isk(a) and isk(b):
        x, y = a[1], b[1]
        sx, sy = s32(x), s32(y)
        return K({'eq': x == y, 'hs': x >= y, 'ge': sx >= sy, 'hi': x > y, 'gt': sx > sy}[kind])
    if a[0] == 'ptr' and b[0] == 'ptr':
        x, y = a[1], b[1]
        return K({'eq': x == y, 'hs': x >= y, 'ge': x >= y, 'hi': x > y, 'gt': x > y}[kind])
    return ('cmp', kind, a, b)


def cmp_tst(a, b):
    if isk(a) and isk(b):
        return K((a[1] & b[1]) == 0)
    return ('tst', a, b)


class Image:
    def __init__(self, data):
        self.b = data

    def inrange(self, a):
        return LOAD <= a < LOAD + len(self.b)

    def u16(self, a):
        return struct.unpack_from('>H', self.b, a - LOAD)[0]

    def s16(self, a):
        return struct.unpack_from('>h', self.b, a - LOAD)[0]

    def u32(self, a):
        return struct.unpack_from('>I', self.b, a - LOAD)[0]


def clone(st):
    c = dict(st)
    for key in ('r', 'mem', 'stk', 'calls', 'ret', 'visits', 'cond', 'reads'):
        c[key] = type(st[key])(st[key])
    return c


class Explorer:
    """Forks on every unknown condition; the cursor cell holds ('ptr', k) = cursor at
    handler entry + k.  Helper readers in the VM region are executed, so their cursor
    arithmetic is observed rather than assumed (the expression reader is a stub)."""

    def __init__(self, image, sim=(0x6062c00, 0x6066000)):
        self.img, self.sim = image, sim

    def run(self, entry, maxpaths=3000, maxsteps=4000, loopcap=40):
        st = dict(pc=entry, r=[('unk', i) for i in range(16)], t=('unk', 'T'),
                  mem={CURSOR_CELL: ('ptr', 0)}, stk={}, calls=[], ret=[], steps=0,
                  visits={}, cond=[], pend=None, reads=[])
        st['r'][15] = ('sp', 0)
        work, done, killed, paths = [st], [], [], 0
        while work:
            st = work.pop()
            paths += 1
            if paths > maxpaths:
                killed.append(('maxpaths', 0))
                break
            while True:
                if st['steps'] > maxsteps:
                    killed.append(('steps', st['pc']))
                    break
                result = self.step(st, work, loopcap)
                if result is None:
                    continue
                if result[0] == 'done':
                    done.append(st)
                else:
                    killed.append((result[1], st['pc']))
                break
        return done, killed

    def load(self, st, a, size, signed):
        if a[0] == 'sp':
            return st['stk'].get(a[1], ('unk', 'stack'))
        if a[0] == 'k':
            if size == 4 and a[1] in st['mem']:
                return st['mem'][a[1]]
            return ('mem', a[1], size)
        if a[0] == 'ptr':
            return ('rd', size, a[1], signed)
        return ('unk', 'load')

    def store(self, st, a, size, val):
        if a[0] == 'sp':
            st['stk'][a[1]] = val
        elif a[0] == 'k':
            if size == 4:
                st['mem'][a[1]] = val
            else:
                st['mem'].pop(a[1], None)

    def step(self, st, work, loopcap):
        pc = st['pc']
        ins = self.img.u16(pc)
        st['steps'] += 1
        pend = st['pend']
        if pend is not None:
            st['pend'] = None
            self.exec1(st, pc, ins)
            kind = pend[0]
            if kind in ('bra', 'seq'):
                st['pc'] = pend[1]
            elif kind == 'ret':
                if not st['ret']:
                    return ('done',)
                st['pc'] = st['ret'].pop()
            else:  # call
                target, retaddr = pend[1], pend[2]
                if target in READERS:
                    st['reads'].append((retaddr - 4, READERS[target]))
                if target == 0x6063098:
                    cell = st['mem'][CURSOR_CELL]
                    if cell[0] not in ('ptr', 'ptrv'):
                        return ('kill', 'expr-after-unknown-cursor')
                    segs = cell[2] if cell[0] == 'ptrv' else ()
                    st['mem'][CURSOR_CELL] = ('ptrv', cell[1], segs + (cell[1],))
                    st['r'][0] = ('unk', 'expr')
                    st['pc'] = retaddr
                elif self.sim[0] <= target < self.sim[1]:
                    st['ret'].append(retaddr)
                    st['pc'] = target
                else:
                    R = st['r']
                    st['calls'].append((target, tuple(R[4:8])))
                    for i in range(8):
                        R[i] = ('ret', target, i, len(st['calls']))
                    st['pc'] = retaddr
            return None
        st['visits'][pc] = st['visits'].get(pc, 0) + 1
        if st['visits'][pc] > loopcap:
            return ('kill', 'loop')
        hi, n, top, R = ins >> 12, (ins >> 8) & 15, ins >> 8, st['r']
        if top in (0x89, 0x8b, 0x8d, 0x8f):
            disp = ins & 0xff
            disp -= 256 if disp & 0x80 else 0
            target = pc + 4 + disp * 2
            want, delayed = top in (0x89, 0x8d), top in (0x8d, 0x8f)

            def go(s, taken):
                if delayed:
                    s['pend'] = ('bra', target) if taken else ('seq', pc + 4)
                    s['pc'] = pc + 2
                else:
                    s['pc'] = target if taken else pc + 2
            T = st['t']
            if isk(T):
                go(st, (T[1] != 0) == want)
                return None
            other = clone(st)
            st['cond'].append((pc, want))
            other['cond'].append((pc, not want))
            go(st, True)
            go(other, False)
            work.append(other)
            return None
        if hi in (0xA, 0xB):
            disp = ins & 0xfff
            disp -= 4096 if disp & 0x800 else 0
            target = pc + 4 + disp * 2
            st['pend'] = ('bra', target) if hi == 0xA else ('call', target, pc + 4)
            st['pc'] = pc + 2
            return None
        if ins == 0x000b:
            st['pend'] = ('ret',)
            st['pc'] = pc + 2
            return None
        if hi == 4 and (ins & 0xff) == 0x0b:
            if not isk(R[n]):
                return ('kill', 'jsr-indirect')
            st['pend'] = ('call', R[n][1], pc + 4)
            st['pc'] = pc + 2
            return None
        if hi == 4 and (ins & 0xff) == 0x2b:
            if not isk(R[n]):
                return ('kill', 'jmp-indirect')
            st['pend'] = ('bra', R[n][1])
            st['pc'] = pc + 2
            return None
        if hi == 0 and (ins & 0xff) in (0x23, 0x03):
            return ('kill', 'braf/bsrf')
        if ins == 0x002b:
            return ('kill', 'rte')
        result = self.exec1(st, pc, ins)
        if result:
            return result
        st['pc'] = pc + 2
        return None

    def exec1(self, st, pc, ins):
        hi, n, m, d = ins >> 12, (ins >> 8) & 15, (ins >> 4) & 15, ins & 15
        R, img = st['r'], self.img
        if hi == 0xE:
            i = ins & 0xff
            R[n] = K(i - 256 if i & 0x80 else i)
        elif hi == 0x7:
            i = ins & 0xff
            R[n] = norm_add(R[n], K(i - 256 if i & 0x80 else i))
        elif hi == 0x9:
            R[n] = K(img.s16(pc + 4 + (ins & 0xff) * 2))
        elif hi == 0xD:
            R[n] = K(img.u32(((pc + 4) & ~3) + (ins & 0xff) * 4))
        elif hi == 0x6:
            if d == 3:
                R[n] = R[m]
            elif d in (0, 1, 2):
                R[n] = self.load(st, R[m], 1 << d, True)
            elif d in (4, 5, 6):
                size = 1 << (d - 4)
                R[n] = self.load(st, R[m], size, True)
                if m != n:
                    R[m] = norm_add(R[m], K(size))
            else:
                names = {7: 'not', 8: 'swapb', 9: 'swapw', 0xB: 'neg', 0xC: 'extub',
                         0xD: 'extuw', 0xE: 'extsb', 0xF: 'extsw'}
                R[n] = op1(names[d], R[m]) if d in names else ('unk', 'negc')
        elif hi == 0x2:
            if d in (0, 1, 2):
                self.store(st, R[n], 1 << d, R[m])
            elif d in (4, 5, 6):
                size = 1 << (d - 4)
                R[n] = norm_add(R[n], K(-size))
                self.store(st, R[n], size, R[m])
            elif d == 8:
                st['t'] = cmp_tst(R[n], R[m])
            elif d == 9:
                R[n] = op2('and', R[n], R[m])
            elif d == 0xA:
                R[n] = op2('xor', R[n], R[m])
            elif d == 0xB:
                R[n] = op2('or', R[n], R[m])
            elif d in (7, 0xC):
                st['t'] = ('unk', 'cmp')
            elif d == 0xD:
                R[n] = ('unk', 'xtrct')
        elif hi == 0x3:
            kinds = {0: 'eq', 2: 'hs', 3: 'ge', 6: 'hi', 7: 'gt'}
            if d in kinds:
                st['t'] = cmp_t(kinds[d], R[n], R[m])
            elif d == 8:
                R[n] = op2('sub', R[n], R[m])
            elif d == 0xC:
                R[n] = op2('add', R[n], R[m])
            else:
                R[n] = ('unk', 'arith')
                st['t'] = ('unk', 'arith')
        elif hi == 0x4:
            lo = ins & 0xff
            shifts = {0x00: 'shll', 0x01: 'shlr', 0x08: 'shll2', 0x09: 'shlr2', 0x18: 'shll8',
                      0x19: 'shlr8', 0x28: 'shll16', 0x29: 'shlr16', 0x21: 'shar', 0x20: 'shll'}
            if lo in shifts:
                R[n] = op1(shifts[lo], R[n])
            elif lo == 0x10:
                R[n] = norm_add(R[n], K(-1))
                st['t'] = cmp_t('eq', R[n], K(0))
            elif lo == 0x11:
                st['t'] = cmp_t('ge', R[n], K(0))
            elif lo == 0x15:
                st['t'] = cmp_t('gt', R[n], K(0))
            elif lo in (0x04, 0x05, 0x24, 0x25):
                R[n] = ('unk', 'rot')
            elif lo == 0x1b:
                st['t'] = ('unk', 'tas')
            elif lo in (0x22, 0x02):  # sts.l pr/mach/macl,@-Rn
                R[15] = norm_add(R[15], K(-4))
                self.store(st, R[15], 4, ('unk', 'sysreg'))
            elif lo in (0x26, 0x06, 0x07, 0x17, 0x27):  # lds.l @Rn+
                R[15] = norm_add(R[15], K(4))
        elif hi == 0x5:
            R[n] = self.load(st, norm_add(R[m], K(d * 4)), 4, True)
        elif hi == 0x1:
            self.store(st, norm_add(R[n], K(d * 4)), 4, R[m])
        elif hi == 0x8:
            sub = (ins >> 8) & 15
            if sub == 0:
                self.store(st, norm_add(R[m], K(d)), 1, R[0])
            elif sub == 1:
                self.store(st, norm_add(R[m], K(d * 2)), 2, R[0])
            elif sub == 4:
                R[0] = self.load(st, norm_add(R[m], K(d)), 1, True)
            elif sub == 5:
                R[0] = self.load(st, norm_add(R[m], K(d * 2)), 2, True)
            elif sub == 8:
                i = ins & 0xff
                st['t'] = cmp_t('eq', R[0], K(i - 256 if i & 0x80 else i))
        elif hi == 0x0:
            lo = ins & 0xf
            if lo in (4, 5, 6):
                self.store(st, norm_add(R[0], R[n]), 1 << (lo - 4), R[m])
            elif lo in (0xC, 0xD, 0xE):
                R[n] = self.load(st, norm_add(R[0], R[m]), 1 << (lo - 0xC), True)
            elif lo == 7 or (ins & 0xff) in (0x29, 0x0a, 0x1a, 0x2a, 0x02, 0x12, 0x22):
                R[n] = ('unk', 'sysreg')
        elif hi == 0xC:
            sub, i = (ins >> 8) & 15, ins & 0xff
            if sub == 9:
                R[0] = op2('and', R[0], K(i))
            elif sub == 0xA:
                R[0] = op2('xor', R[0], K(i))
            elif sub == 0xB:
                R[0] = op2('or', R[0], K(i))
            elif sub == 8:
                st['t'] = cmp_tst(R[0], K(i))
            elif sub == 7:
                R[0] = K(((pc + 4) & ~3) + i * 4)
            else:
                R[0] = ('unk', 'gbr')
        elif hi != 0xF:
            return ('kill', 'undecoded %04x' % ins)
        return None


def layout_from_cursor(cursor):
    """Turn the final cursor symbol into [['fixed', n], ['expr'], ...] or None."""
    if cursor[0] == 'ptr':
        return [['fixed', cursor[1]]] if cursor[1] else []
    if cursor[0] == 'ptrv':
        out, prev = [], 0
        for pos in cursor[2]:
            if pos > prev:
                out.append(['fixed', pos - prev])
            out.append(['expr'])
            prev = pos
        if cursor[1] > prev:
            out.append(['fixed', cursor[1] - prev])
        return out
    return None


def layout_rank(layout):
    return (sum(1 for x in layout if x[0] == 'expr'), sum(x[1] for x in layout if x[0] == 'fixed'))


def handler_addresses(image):
    out = []
    for i in range(MAIN_OPCODES):
        address = image.u32(TABLE + 4 * i)
        if i == 14:
            address = SUB14_HANDLER
        elif i == 15:
            address = SUB15_HANDLER
        out.append((str(i), None if i in (14, 15) else TABLE + 4 * i, address))
    for i in range(SUB15_COUNT):
        out.append(('15.%d' % i, SUB15_TABLE + 4 * i, image.u32(SUB15_TABLE + 4 * i)))
    for i in range(SUB14_COUNT):
        out.append(('14.%d' % i, SUB14_TABLE + 4 * i, image.u32(SUB14_TABLE + 4 * i)))
    return out


# Handlers whose cursor effect needs a rule the explorer cannot express.  Each entry was
# read from the handler disassembly; `evidence` lists instruction addresses.
MANUAL = {
    '2': dict(kind='branch', layout=[['fixed', 4], ['expr']], confidence='high',
              rule='BE32 target then expression; if the expression is zero the cursor becomes '
                   'member+16+target (handler 0x60633b8..0x60633da), otherwise it falls through',
              edges=[dict(type='fallthrough'), dict(type='branch_if_zero', target='16+be32(operand+0)')],
              evidence=[0x60633bc, 0x60633c6, 0x60633d0, 0x60633d6, 0x60633d8]),
    '3': dict(kind='jump', layout=[['fixed', 4]], confidence='high',
              rule='cursor = member+16+BE32 operand (0x60633e2..0x60633f2)',
              edges=[dict(type='jump', target='16+be32(operand+0)')],
              evidence=[0x60633e4, 0x60633ec, 0x60633f2]),
    '16': dict(kind='member-load', layout=[['fixed', 2]], confidence='high',
               rule='BE16 member index stored on the member stack, category 1 reloaded to 0x20204000, '
                    'cursor reset to +16 of the NEW member (0x60634e8..0x6063532)',
               edges=[dict(type='load-member', member='be16(operand+0)', entry=16)],
               evidence=[0x60634fc, 0x6063508, 0x6063520, 0x6063530]),
    '18': dict(kind='end', layout=[], confidence='medium',
               rule='sets the VM end/return flag 0x607e274 (0x606353c..0x6063540); the dispatcher then '
                    'pops a saved member/cursor or ends the VM (0x6062f66..0x6062f90). No operand.',
               edges=[], evidence=[0x606353c, 0x6063540, 0x6062f66]),
    '20': dict(kind='message', layout=[['skip_record']], confidence='high',
               rule='u8 skip, cursor += skip, record (BE16 count + count BE16 tokens) at opcode+2+skip; '
                    'on completion cursor = message end pointer 0x608c130 (record end)',
               style_source=MESSAGE_STYLE_GLOBAL, evidence=[0x60635a6, 0x60635ac, 0x60635b8, 0x60635d0, 0x60635d4]),
    '21': dict(kind='message', layout=[['skip_record']], confidence='high',
               rule='same operand shape as opcode 20; different poll function (0x604cd0a)',
               style_source=MESSAGE_STYLE_GLOBAL, evidence=[0x60635e2]),
    '22': dict(kind='message', layout=[['skip_record']], confidence='high',
               rule='same operand shape as opcode 20; poll function 0x604cbaa',
               style_source=MESSAGE_STYLE_GLOBAL, evidence=[0x6063638]),
    '32': dict(kind='message', layout=[['skip_record', 2]], confidence='medium',
               rule='u8 skip, cursor += skip, BE16 window parameter p, then a counted record (BE16 count + '
                    'count tokens); handler stores the cursor after p as the text pointer (0x604e398 via '
                    '0x6063810) and finishes with cursor = 0x608c3d4 (0x6063882). Record extent inferred from '
                    'the data shape (p, count, count tokens, next opcode) and walk consistency; not traced.',
               evidence=[0x60637be, 0x60637cc, 0x60637d6, 0x6063806, 0x6063882, 0x6063886]),
    '61': dict(kind='linear', layout=[], confidence='medium',
               rule='state switch (braf at 0x6054856, 21 targets from table 0x6054864); each target was '
                    'explored separately and none advances the cursor',
               evidence=[0x6054856, 0x6054864]),
    '65': dict(kind='linear', layout=[['fixed', 2]], confidence='medium',
               rule='one BE16 operand (0x6063e08); later indirect call via 0x600026c is not followed',
               evidence=[0x6063e0a]),
    '14.56': dict(kind='linear', layout=[['fixed', 2], ['count_u16_list']], confidence='high',
                  rule='BE16 a, BE16 n at +2, then n BE16 reads in a loop (0x6064d3c..0x6064d74): '
                       'sub-operand length 4+2n',
                  evidence=[0x6064d3c, 0x6064d42, 0x6064d60, 0x6064d74]),
}
# Loop-only handlers where the explorer reports no cursor change but a bounded loop; explorer
# result accepted after the loop cap raise, so no extra entries are needed here.


def derive(image):
    table = {}
    for key, slot, address in handler_addresses(image):
        row = dict(handler=address, table_slot=slot)
        if key in ('14', '15'):
            row.update(kind='prefix', layout=None, confidence='high',
                       rule='dispatcher calls this sub-dispatcher directly (0x6062ec0..0x6062f38); the next '
                            'byte selects a handler from sub-table %s' % ('0x%x' % (SUB14_TABLE if key == '14' else SUB15_TABLE)))
            table[key] = row
            continue
        if address == 0 or not image.inrange(address):
            row.update(kind='invalid', layout=None, confidence='high',
                       rule='null table entry; the dispatcher calls 0x600aab4 (error) with r4=5/6')
            table[key] = row
            continue
        explorer = Explorer(image)
        done, killed = explorer.run(address)
        layouts, evidence = {}, {}
        for st in done:
            layout = layout_from_cursor(st['mem'][CURSOR_CELL])
            if layout is not None:
                tag = json.dumps(layout)
                layouts[tag] = layout
                evidence.setdefault(tag, set()).update(pc for pc, _ in st['reads'])
        other = sorted({repr(st['mem'][CURSOR_CELL])[:60] for st in done
                        if layout_from_cursor(st['mem'][CURSOR_CELL]) is None})
        if key in MANUAL:
            row.update({k: v for k, v in MANUAL[key].items() if k != 'evidence'})
            row['evidence'] = sorted(set(MANUAL[key]['evidence']) | {address})
            row['observed_layouts'] = sorted(layouts)
        else:
            if killed or other or not layouts:
                raise ValueError('opcode %s needs a manual rule: killed=%s other=%s' % (key, killed[:2], other[:2]))
            best = max(layouts.values(), key=layout_rank)
            nonzero = {t for t, l in layouts.items() if l}
            row.update(kind='linear', layout=best, confidence='high' if len(nonzero) <= 1 else 'medium',
                       rule='cursor advance is the longest explored path (state-machine handlers read '
                            'operands in the first call and poll in later calls)',
                       evidence=sorted({address} | evidence[json.dumps(best)]),
                       observed_layouts=sorted(layouts))
        table[key] = row
    return table


def build_opcode_report(exe):
    if hashlib.sha256(exe).hexdigest() != EXE_SHA256:
        raise ValueError('1ST.BIN is not the V1.001 executable')
    image = Image(exe)
    table = derive(image)
    valid = [k for k, v in table.items() if v['kind'] not in ('invalid', 'prefix')]
    return dict(
        evidence='Static SH-2 handler analysis of T-20115G V1.001 1ST.BIN. Addresses and sizes only. '
                 'Not runtime or hardware verified; see test_scenario_vm.py for trace validation.',
        target=dict(product='T-20115G', version='V1.001', executable='1ST.BIN', bytes=len(exe),
                    sha256=EXE_SHA256, load_address=hex(LOAD)),
        vm=dict(dispatcher=hex(DISPATCH), cursor_cell=hex(CURSOR_CELL), opcode_byte=hex(OPCODE_BYTE),
                main_table=hex(TABLE), sub15_table=hex(SUB15_TABLE), sub14_table=hex(SUB14_TABLE),
                sub14_handler=hex(SUB14_HANDLER), sub15_handler=hex(SUB15_HANDLER),
                cursor_after_opcode='cursor points at the first operand byte when a handler runs',
                v1000_correspondence='V1.000 dispatcher 0x06062cf6, cursor 0x0607e0ec, table 0x0607b008',
                member_entry_offset=16,
                jump_target_rule='member offset = 16 + BE32 (cursor = 0x20204010 + operand)',
                opcodes_above_71_are_not_main_opcodes='table indices 72..181 are the opcode 15 and 14 sub-tables',
                expression_operand='bytes until 0x00; 0x01 +BE16, 0x02 +BE32, other bytes consume only themselves '
                                   '(reader 0x6063098)',
                message_style='r5 is read from halfword 0x608c12e at handler run time; not a script operand',
                two_byte_opcodes='opcode 14 / 15 are followed by a sub-opcode byte (0 is unusable)'),
        stats=dict(valid_handlers=len(valid), invalid_slots=len(table) - len(valid),
                   manual_rules=sorted(MANUAL),
                   medium_confidence=sorted(k for k in valid if table[k]['confidence'] != 'high')),
        opcodes={k: table[k] for k in sorted(table, key=lambda s: tuple(int(x) for x in s.split('.')))})


# --------------------------------------------------------------------------------------
# Walker
# --------------------------------------------------------------------------------------
def load_opcodes(path=OPCODES_JSON):
    return json.loads(Path(path).read_text())


def read_member_range(archive, index):
    start, end = None, None
    if archive[:4] != b'CMP ':
        raise ValueError('Expected a CMP sector archive')
    count = struct.unpack_from('>H', archive, 8)[0]
    if not 0 <= index < count:
        raise ValueError('Invalid member index')
    sector, sectors = struct.unpack_from('>HH', archive, 16 + 4 * index)
    return sector * 2048, (sector + sectors) * 2048


def scan_expression(data, pos):
    """Return the offset after a 0x00-terminated expression starting at pos, or None."""
    while pos < len(data):
        b = data[pos]
        pos += 1
        if b == 0:
            return pos
        pos += 2 if b == 1 else 4 if b == 2 else 0
    return None


def layout_end(data, pos, layout, count_field=None):
    """Advance pos over a layout.  Returns (end, info) or (None, reason)."""
    info = {}
    for part in layout:
        kind = part[0]
        if kind == 'fixed':
            pos += part[1]
        elif kind == 'expr':
            pos = scan_expression(data, pos)
            if pos is None:
                return None, 'expression runs off member'
        elif kind == 'count_u16_list':
            if pos + 2 > len(data):
                return None, 'count past end'
            pos += 2 + 2 * struct.unpack_from('>H', data, pos)[0]
        elif kind == 'skip_record':
            if pos + 1 > len(data):
                return None, 'skip past end'
            record = pos + 1 + data[pos] + (part[1] if len(part) > 1 else 0)
            if record + 2 > len(data):
                return None, 'record past end'
            count = struct.unpack_from('>H', data, record)[0]
            end = record + 2 + 2 * count
            if end > len(data):
                return None, 'record overruns member'
            info = dict(record_offset=record, token_count=count, record_end=end)
            pos = end
        else:
            return None, 'unknown layout part %r' % (kind,)
        if pos > len(data):
            return None, 'operand runs off member'
    return pos, info


class Walker:
    def __init__(self, opcodes=None):
        report = opcodes if opcodes is not None else load_opcodes()
        self.table = report['opcodes']

    def decode(self, data, off):
        """Decode one instruction.  Returns a dict or ('unknown'|'overrun', reason)."""
        if off >= len(data):
            return dict(error='overrun', reason='opcode offset past member end')
        op = data[off]
        key, operand = str(op), off + 1
        if op in (14, 15):
            if off + 1 >= len(data):
                return dict(error='overrun', reason='missing sub-opcode')
            key, operand = '%d.%d' % (op, data[off + 1]), off + 2
        row = self.table.get(key)
        if row is None or row['kind'] == 'invalid':
            return dict(error='unknown', reason='opcode %s has no handler' % key, key=key)
        end, info = layout_end(data, operand, row['layout'])
        if end is None:
            return dict(error='overrun', reason=info, key=key)
        ins = dict(key=key, opcode=op, offset=off, operand_offset=operand, end=end, kind=row['kind'],
                   edges=[], **info)
        if row['kind'] in ('linear', 'message'):
            ins['edges'] = [('fall', end)]
        elif row['kind'] == 'branch':
            target = 16 + struct.unpack_from('>I', data, operand)[0]
            ins['edges'] = [('fall', end), ('branch', target)]
        elif row['kind'] == 'jump':
            ins['edges'] = [('jump', 16 + struct.unpack_from('>I', data, operand)[0])]
        elif row['kind'] == 'member-load':
            ins['loads_member'] = struct.unpack_from('>H', data, operand)[0]
        return ins

    def walk(self, data, member=None):
        """Recursive descent from +16.  Returns the per-member report."""
        reached, starts, messages = bytearray(len(data)), {}, []
        unknown, overrun, bad_targets, overlaps = [], [], [], 0
        loads, work, seen_msg = [], [16], set()
        while work:
            off = work.pop()
            if off in starts:
                continue
            ins = self.decode(data, off)
            if 'error' in ins:
                (unknown if ins['error'] == 'unknown' else overrun).append(
                    dict(offset=off, reason=ins['reason'], key=ins.get('key')))
                continue
            starts[off] = ins
            if any(reached[off:ins['end']]):
                overlaps += 1
            reached[off:ins['end']] = b'\x01' * (ins['end'] - off)
            if ins['kind'] == 'message':
                rec = data[ins['record_offset']:ins['record_end']]
                messages.append(dict(
                    member=member, opcode_offset=off, opcode=ins['opcode'], offset=ins['record_offset'],
                    style=None, count=ins['token_count'], record_end=ins['record_end'],
                    next_opcode_offset=ins['end'], source_sha256=hashlib.sha256(rec).hexdigest()))
            if ins['kind'] == 'member-load':
                loads.append(dict(offset=off, member=ins['loads_member']))
            for kind, target in ins['edges']:
                if kind != 'fall' and not 16 <= target < len(data):
                    bad_targets.append(dict(offset=off, target=target))
                    continue
                work.append(target)
        messages.sort(key=lambda m: m['opcode_offset'])
        data_end = len(data.rstrip(b'\0'))
        return dict(member=member, size=len(data), data_end=data_end, instructions=len(starts),
                    reached_bytes=sum(reached),
                    reached_fraction=round(sum(reached[:data_end]) / max(1, data_end - 16), 4),
                    max_reached_offset=max([i['end'] for i in starts.values()], default=16),
                    unknown_opcodes=unknown, overruns=overrun, bad_branch_targets=bad_targets,
                    overlapping_instructions=overlaps, member_loads=loads, messages=messages,
                    mid_instruction_targets=self._mid_targets(starts, reached))

    @staticmethod
    def _mid_targets(starts, reached):
        bad = []
        for off, ins in starts.items():
            for kind, target in ins['edges']:
                if kind != 'fall' and target not in starts and 16 <= target < len(reached):
                    bad.append(dict(offset=off, target=target))
        return bad


def load_scenario(cue):
    from saturn_disc import Disc
    from executable_sdk import fingerprint
    target = json.loads((HERE / 'rerelease-target.json').read_text())
    with Disc(cue) as disc:
        if fingerprint(disc) != target:
            raise ValueError('Disc does not match the T-20115G V1.001 target')
        files = {name: (fad, size) for name, fad, size in disc.files()}
        archive = disc.file_bytes(*files['SCENARIO.DAT'])
        exe = disc.file_bytes(*files['1ST.BIN'])
    return archive, exe


def members(archive):
    count = struct.unpack_from('>H', archive, 8)[0]
    for index in range(count):
        start, end = read_member_range(archive, index)
        yield index, archive[start:end]


def walk_all(archive, walker=None):
    walker = walker or Walker()
    return [walker.walk(data, index) for index, data in members(archive)]


def summarize(reports):
    messages = [m for r in reports for m in r['messages']]
    return dict(members=len(reports), messages=len(messages),
                members_with_unknown_opcodes=sum(1 for r in reports if r['unknown_opcodes']),
                members_with_overruns=sum(1 for r in reports if r['overruns']),
                members_with_bad_targets=sum(1 for r in reports if r['bad_branch_targets'] or r['mid_instruction_targets']),
                members_with_overlaps=sum(1 for r in reports if r['overlapping_instructions']),
                by_opcode={str(k): sum(1 for m in messages if m['opcode'] == k)
                           for k in sorted({m['opcode'] for m in messages})})


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('derive', help='analyse 1ST.BIN handlers and write scenario-vm-opcodes.json')
    p.add_argument('--cue', type=Path, default=DEFAULT_CUE)
    p.add_argument('--out', type=Path, default=OPCODES_JSON)
    p = sub.add_parser('walk', help='walk every SCENARIO.DAT member and write metadata JSON')
    p.add_argument('--cue', type=Path, default=DEFAULT_CUE)
    p.add_argument('--out', type=Path, default=DEFAULT_OUT / 'walk.json')
    args = parser.parse_args()
    archive, exe = load_scenario(args.cue)
    if args.command == 'derive':
        report = build_opcode_report(exe)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=1) + '\n')
        print(json.dumps(report['stats']))
        return
    reports = walk_all(archive)
    out = dict(evidence='Static walk; metadata only (no record payloads).',
               archive_sha256=hashlib.sha256(archive).hexdigest(), summary=summarize(reports), members=reports)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=1) + '\n')
    print(json.dumps(out['summary']))


if __name__ == '__main__':
    main()
