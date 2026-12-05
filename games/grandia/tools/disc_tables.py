#!/usr/bin/env python3
"""Delta tables for the Grandia physical-disc packs.

A physical disc always returns the Japanese sectors, so the pack's runtime
rebuilds each fan English file from the Japanese file it reads plus data kept
in cartridge RAM. This module turns one (Japanese file, English file) pair into
that description and serializes all of them for runtime/disc.c.

Per English file, in whole 2048-byte sectors (the last one zero-padded):

  * an *identity* sector is some whole Japanese sector of the same file, taken
    straight from the drive;
  * a *composed* sector is built from byte ops: COPY from a Japanese byte range
    of the same file, or LIT from the literal pool.

The runtime reads the Japanese file forward only and keeps the last WINDOW
sectors it pulled, so this planner turns every COPY that would need an older
sector (or a far forward jump for a short match) into a literal. plan_file()
and Reader (a line-for-line model of the runtime's stream reader) are checked
against each other by verify().
"""
import struct
import subprocess

SECTOR = 2048
WINDOW = 32          # Japanese sectors the runtime keeps per stream
GAP = 16             # forward skip allowed for a copy shorter than LONG_COPY
LONG_COPY = 8192
NONE = 0xFFFFFFFF
LIT = 0x80000000
MAGIC = 0x47524454   # "GRDT"
VERSION = 1


def run_delta(delta_bin, jp_path, en_path):
    out = subprocess.run([str(delta_bin), str(jp_path), str(en_path)], check=True, capture_output=True, text=True).stdout
    ops = []
    for line in out.splitlines():
        f = line.split()
        if f[0] == 'C':
            ops.append((int(f[1]), int(f[3]), int(f[2])))      # en_off, len, jp_off
        else:
            ops.append((int(f[1]), int(f[2]), None))            # en_off, len, literal
    return ops


def plan_file(jp, jpp, en, ops):
    """jp: Japanese file bytes; jpp: the same padded to whole sectors with the
    disc's own bytes; en: English file bytes; ops: run_delta() output.
    Returns {'runs': [...], 'en_sectors', 'jp_sectors', stats}. A run is
    ('I', en_sector, count, jp_sector) or ('C', en_sector, count, sectors)
    where sectors is a list of (lo, hi, [(en_off, length, jp_off or bytes)])."""
    n_en = max(1, -(-len(en) // SECTOR))
    n_jp = len(jpp) // SECTOR
    enp = en.ljust(n_en * SECTOR, b'\0')
    if sum(o[1] for o in ops) != len(en):
        raise ValueError('delta does not cover the English file')
    if len(en) < len(enp):
        ops = ops + [(len(en), len(enp) - len(en), None)]
    sectors = []                 # per EN sector: ('I', j) or ('C', lo, hi, pieces)
    jcur = 0                     # Japanese sectors pulled so far
    wlo = 0                      # lowest Japanese sector the window can still hold
    oi = 0
    stats = {'identity': 0, 'composed': 0, 'literal_bytes': 0, 'window_literal_bytes': 0, 'skipped_jp': 0}
    for k in range(n_en):
        s0, s1 = k * SECTOR, (k + 1) * SECTOR
        while ops[oi][0] + ops[oi][1] <= s0:
            oi += 1
        pieces = []
        i = oi
        while i < len(ops) and ops[i][0] < s1:
            eo, ln, src = ops[i]
            a, b = max(eo, s0), min(eo + ln, s1)
            pieces.append((a, b - a, None if src is None else src + (a - eo), ln))
            i += 1
        # identity: the whole sector equals one Japanese sector not yet passed
        p0 = pieces[0]
        ident = None
        if p0[2] is not None and (p0[2] - p0[0]) % SECTOR == 0:
            j = p0[2] // SECTOR
            if j < n_jp and enp[s0:s1] == jpp[j * SECTOR:(j + 1) * SECTOR] and j >= jcur \
                    and (j - jcur <= GAP or p0[3] >= LONG_COPY):
                ident = j
        if ident is not None:
            stats['skipped_jp'] += ident - jcur
            sectors.append(('I', ident))
            jcur = ident + 1
            wlo = jcur
            stats['identity'] += 1
            continue
        keep = []
        for a, ln, src, oplen in pieces:
            if src is not None and (src + ln - 1) // SECTOR > jcur + GAP and oplen < LONG_COPY:
                src = None
            keep.append([a, ln, src])
        while True:
            his = [(p[2] + p[1] - 1) // SECTOR for p in keep if p[2] is not None]
            top = max([jcur - 1] + his)
            floor = max(wlo, top - WINDOW + 1)
            bad = [p for p in keep if p[2] is not None and p[2] // SECTOR < floor]
            if not bad:
                break
            for p in bad:
                stats['window_literal_bytes'] += p[1]
                p[2] = None
        out = []
        for a, ln, src in keep:
            if src is None:
                data = enp[a:a + ln]
                stats['literal_bytes'] += ln
                if out and isinstance(out[-1][2], bytes):
                    out[-1] = (out[-1][0], out[-1][1] + ln, out[-1][2] + data)
                else:
                    out.append((a, ln, data))
            elif out and isinstance(out[-1][2], int) and out[-1][2] + out[-1][1] == src:
                out[-1] = (out[-1][0], out[-1][1] + ln, out[-1][2])
            else:
                out.append((a, ln, src))
        cp = [p for p in out if isinstance(p[2], int)]
        if cp:
            lo = min(p[2] // SECTOR for p in cp)
            hi = max((p[2] + p[1] - 1) // SECTOR for p in cp)
            if hi >= jcur:
                stats['skipped_jp'] += 0
            jcur = max(jcur, hi + 1)
            wlo = max(wlo, jcur - WINDOW)
            if lo < wlo:
                raise AssertionError('planner window invariant')
        else:
            lo = hi = NONE
        sectors.append(('C', lo, hi, out))
        stats['composed'] += 1
    runs = []
    for k, s in enumerate(sectors):
        if s[0] == 'I':
            if runs and runs[-1][0] == 'I' and runs[-1][1] + runs[-1][2] == k and runs[-1][3] + runs[-1][2] == s[1]:
                runs[-1] = ('I', runs[-1][1], runs[-1][2] + 1, runs[-1][3])
            else:
                runs.append(('I', k, 1, s[1]))
        else:
            if runs and runs[-1][0] == 'C' and runs[-1][1] + runs[-1][2] == k:
                runs[-1][3].append(s[1:])
                runs[-1] = ('C', runs[-1][1], runs[-1][2] + 1, runs[-1][3])
            else:
                runs.append(('C', k, 1, [s[1:]]))
    return {'runs': runs, 'en_sectors': n_en, 'jp_sectors': n_jp, 'en_size': len(en), 'jp_size': len(jp), 'stats': stats}


class Pool:
    """Literal pool with whole-run and substring reuse. Offset 0 is a zero sector."""

    def __init__(self):
        self.data = bytearray(SECTOR)
        self.seen = {}

    def add(self, b):
        if not any(b) and len(b) <= SECTOR:
            return 0
        off = self.seen.get(b)
        if off is None and len(b) >= 24:
            off = self.data.find(b)
            if off < 0:
                off = None
        if off is None:
            off = len(self.data)
            self.data += b
        self.seen[b] = off
        return off


def serialize(disc_no, entries, aliases):
    """entries: [{'jp_fad', 'plan'}] sorted by FAD; aliases: [{'name', 'base', 'jp_fad' (of base), 'plan'}],
    names without directory, at most 12 characters.
    Big-endian image for runtime/disc.c:
      header 16 u32: magic, version, disc, nfiles, nalias, nruns, ncsect, nops, pool bytes, WINDOW,
                     off_files, off_alias, off_runs, off_csect, off_ops, off_pool
      file   8 u32: jp_fad, jp_size, en_size, first run, run count, jp_sectors, en_sectors, 0
      alias  28 bytes: name[12] and base file name[12], NUL-padded, u32 file index
      run    2 u32: en_sector, identity jp_sector or 0x80000000|csect index (a sentinel run ends each file)
      csect  3 u32: lo, hi (Japanese sectors needed, 0xFFFFFFFF none), index of the sector's first op
      op     2 u32: en byte offset, jp byte offset or 0x80000000|pool offset (a sentinel op ends each run)
    """
    pool = Pool()
    files, runs, csect, ops = [], [], [], []
    for e in entries + aliases:
        p = e['plan']
        first = len(runs)
        for r in p['runs']:
            if r[0] == 'I':
                runs.append((r[1], r[3]))
            else:
                runs.append((r[1], LIT | len(csect)))
                for lo, hi, pieces in r[3]:
                    csect.append((lo, hi, len(ops)))
                    for a, ln, src in pieces:
                        ops.append((a, src if isinstance(src, int) else LIT | pool.add(src)))
                ops.append(((r[1] + r[2]) * SECTOR, NONE))
        runs.append((p['en_sectors'], NONE))
        files.append((e['jp_fad'], p['jp_size'], p['en_size'], first, len(runs) - first, p['jp_sectors'], p['en_sectors'], 0))
    while len(pool.data) % 4:
        pool.data.append(0)
    al = b''.join(a['name'].encode('ascii').ljust(12, b'\0') + a['base'].encode('ascii').ljust(12, b'\0')
                  + struct.pack('>I', len(entries) + i) for i, a in enumerate(aliases))
    al += bytes(-len(al) % 4)
    parts = [b''.join(struct.pack('>8I', *f) for f in files), al,
             b''.join(struct.pack('>2I', *r) for r in runs), b''.join(struct.pack('>3I', *c) for c in csect),
             b''.join(struct.pack('>2I', *o) for o in ops), bytes(pool.data)]
    offs, pos = [], 64
    for part in parts:
        offs.append(pos)
        pos += len(part)
    head = struct.pack('>16I', MAGIC, VERSION, disc_no, len(entries), len(aliases), len(runs), len(csect), len(ops),
                       len(pool.data), WINDOW, *offs)
    counts = {'files': len(entries), 'aliases': len(aliases), 'runs': len(runs), 'composed_sectors': len(csect),
              'ops': len(ops), 'pool_bytes': len(pool.data)}
    return head + b''.join(parts), counts


class Tables:
    def __init__(self, blob):
        h = struct.unpack_from('>16I', blob)
        if h[0] != MAGIC or h[1] != VERSION:
            raise ValueError('not a Grandia table image')
        self.blob = blob
        (self.disc, self.nfiles, self.nalias, self.nruns, self.ncsect, self.nops, self.pool_bytes, self.window,
         self.o_files, self.o_alias, self.o_runs, self.o_csect, self.o_ops, self.o_pool) = h[2:]

    def file(self, i):
        return struct.unpack_from('>8I', self.blob, self.o_files + 32 * i)

    def run(self, i):
        return struct.unpack_from('>2I', self.blob, self.o_runs + 8 * i)

    def cs(self, i):
        return struct.unpack_from('>3I', self.blob, self.o_csect + 12 * i)

    def op(self, i):
        return struct.unpack_from('>2I', self.blob, self.o_ops + 8 * i)


class Reader:
    """Model of the runtime stream reader for one request on one file: it is
    given Japanese sectors in order (as the drive delivers them) and must
    produce the English sectors. Mirrors runtime/disc.c."""

    def __init__(self, t, fi, jpp):
        self.t, self.f, self.jpp = t, t.file(fi), jpp
        self.pulled = 0

    def find_run(self, k):
        first, n = self.f[3], self.f[4]
        lo, hi = 0, n - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.t.run(first + mid)[0] <= k:
                lo = mid
            else:
                hi = mid - 1
        return first + lo

    def need(self, k):
        r = self.find_run(k)
        es, val = self.t.run(r)
        if not val & LIT:
            j = val + (k - es)
            return j, j, r
        lo, hi, _ = self.t.cs((val & ~LIT) + (k - es))
        return lo, hi, r

    def plan(self, s, n):
        lo, hi = NONE, 0
        any_jp = False
        for k in range(s, s + n):
            a, b, _ = self.need(k)
            if a != NONE:
                lo, hi, any_jp = min(lo, a), max(hi, b), True
        if not any_jp:
            j = min(s, self.f[5] - 1)
            return j, j + 1
        return lo, hi + 1

    def read(self, s, n):
        jlo, jend = self.plan(s, n)
        jnext, wlo = jlo, jlo
        win = {}
        out = bytearray()

        def pull():
            nonlocal jnext
            if jnext >= jend:
                raise AssertionError('reads past the planned Japanese range')
            win[jnext % self.t.window] = (jnext, self.jpp[jnext * SECTOR:(jnext + 1) * SECTOR])
            jnext += 1
            self.pulled += 1

        for k in range(s, s + n):
            lo, hi, r = self.need(k)
            es, val = self.t.run(r)
            if not val & LIT:
                while jnext < lo:
                    pull()
                if jnext != lo:
                    raise AssertionError('identity sector already passed')
                out += self.jpp[lo * SECTOR:(lo + 1) * SECTOR]      # direct fetch
                jnext += 1
                self.pulled += 1
                wlo = jnext
                continue
            if hi != NONE:
                while jnext <= hi:
                    pull()
                wlo = max(wlo, jnext - self.t.window)
                if lo < wlo:
                    raise AssertionError('window miss')
            _, _, oi = self.t.cs((val & ~LIT) + (k - es))
            s0, s1 = k * SECTOR, (k + 1) * SECTOR
            sec = bytearray(SECTOR)
            while True:
                eo, src = self.t.op(oi)
                if eo >= s1 or src == NONE:
                    break
                nxt = self.t.op(oi + 1)[0]
                a, b = max(eo, s0), min(nxt, s1)
                if b > a:
                    if src & LIT:
                        p = self.t.o_pool + (src & ~LIT) + (a - eo)
                        sec[a - s0:b - s0] = self.t.blob[p:p + (b - a)]
                    else:
                        pos = src + (a - eo)
                        for i in range(b - a):
                            js = (pos + i) // SECTOR
                            tag, data = win[js % self.t.window]
                            if tag != js:
                                raise AssertionError('window slot overwritten')
                            sec[a - s0 + i] = data[(pos + i) % SECTOR]
                oi += 1
            out += sec
        return bytes(out), jend - jlo
