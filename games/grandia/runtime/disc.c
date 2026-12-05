/* Grandia (T-4507G) physical-disc runtime: rebuilds the fan English v1.0.1
 * files in RAM from the Japanese sectors a real disc returns.
 *
 * The game's CD code is the resident kernel in the disc's IP (0x06002000 to
 * 0x0600A000, the same on both discs). Every file read goes through its
 * handle API: open by name, request N sectors at the handle's sector offset,
 * ask how many sectors have arrived, fetch them into memory. One more entry
 * loads a whole file by directory index. This runtime hooks those entries.
 *
 * For a file the fan patch changed, the handle becomes a virtual English
 * file: its size is the English size; a request for English sectors turns
 * into a request for the Japanese sectors they are made from; "available"
 * counts the English sectors that can be built from what has arrived; fetch
 * builds them (tables from tools/disc_tables.py: identity sectors straight
 * from the drive, composed sectors from byte copies out of a window of recent
 * Japanese sectors plus literals held here). The whole-file loader keeps its
 * Japanese read and the result is rewritten in place afterwards.
 *
 * Movies are not covered (the re-encoded MOV files do not fit in cart RAM):
 * they play as on the Japanese disc. Unchanged files are never touched.
 *
 * GRANDIA_HOST builds the same logic against a mock kernel for tests. */
#ifdef GRANDIA_HOST
#include <stdint.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef int32_t s32;
static u32 rd32(const u8 *p) { return (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3]; }
#else
#include "roo.h"
typedef roo_u8 u8;
typedef roo_u32 u32;
typedef int s32;
void *memcpy(void *, const void *, roo_size);
void *memset(void *, int, roo_size);
#define rd32(p) (*(const u32 *)(p))
#endif
#include "disc.h"

#define SECTOR 2048u
#define NH 20u              /* kernel handles */
#define WIN 32u             /* must equal the tables' window */
#define QN 4u               /* requests outstanding per handle */
#define NONE 0xFFFFFFFFu
#define LITF 0x80000000u
#define SCRATCH (1024u * 1024u)  /* whole-file loader: Japanese copy of the file being rewritten */

struct vreq {
    u32 vpos, vend;         /* English sectors still to deliver */
    u32 jnext, jend;        /* Japanese sectors of the file: next to pull, end of the real request */
    u32 wlo;                /* lowest Japanese sector the window still holds */
    u32 run;                /* run index covering vpos (cursor) */
    u32 dummy;              /* the real request is one unused sector */
};
struct vh {
    const u8 *f;            /* table record of a virtual file, or 0 */
    u8 raw;                 /* opened by the whole-file loader: left Japanese */
    u8 busy;                /* an original kernel call for this handle is running */
    u8 qh, qn;
    struct vreq q[QN];
    u32 wtag[WIN];
};

struct grandia_stats grandia_stats;
u32 grandia_disc_mode;      /* DISC mode word: the firmware writes 1 on a physical-disc boot */

static struct {
    const u8 *files, *alias, *runs, *csect, *ops, *pool;
    u32 nfiles, nalias;
} T;
static struct vh vh[NH];
static u8 window[NH][WIN][SECTOR];
static u8 secbuf[NH][SECTOR];
static u8 loadbuf[SECTOR];
static u8 scratch[SCRATCH];
static u32 load_depth, load_fad;

static void fail(u32 code, u32 arg)
{
    grandia_stats.errors++;
    grandia_stats.error_mask |= 1u << code;
    grandia_stats.last_error = code;
    grandia_stats.last_arg = arg;
}

#define F_FAD(f) rd32(f)
#define F_JSIZE(f) rd32((f) + 4)
#define F_ESIZE(f) rd32((f) + 8)
#define F_RUN0(f) rd32((f) + 12)
#define F_NRUN(f) rd32((f) + 16)
#define F_JSECT(f) rd32((f) + 20)
#define F_ESECT(f) rd32((f) + 24)
#define RUN_EN(i) rd32(T.runs + 8u * (i))
#define RUN_VAL(i) rd32(T.runs + 8u * (i) + 4)

int grandia_tables(const u8 *t)
{
    if (rd32(t) != 0x47524454u || rd32(t + 4) != 1 || rd32(t + 36) != WIN)
        return 0;
    T.nfiles = rd32(t + 12);
    T.nalias = rd32(t + 16);
    T.files = t + rd32(t + 40);
    T.alias = t + rd32(t + 44);
    T.runs = t + rd32(t + 48);
    T.csect = t + rd32(t + 52);
    T.ops = t + rd32(t + 56);
    T.pool = t + rd32(t + 60);
    return 1;
}

static const u8 *find_file(u32 fad, u32 size)
{
    u32 lo = 0, hi = T.nfiles;
    while (lo < hi) {
        u32 mid = (lo + hi) >> 1;
        const u8 *f = T.files + 32u * mid;
        u32 v = F_FAD(f);
        if (v == fad)
            return F_JSIZE(f) == size ? f : 0;
        if (v < fad)
            lo = mid + 1;
        else
            hi = mid;
    }
    return 0;
}

/* Japanese sectors English sector k needs; *run is a cursor (absolute run index). */
static void need(const u8 *f, u32 k, u32 *run, u32 *lo, u32 *hi)
{
    u32 r = *run, first = F_RUN0(f), val;
    if (k >= F_ESECT(f)) {
        *lo = *hi = NONE;
        return;
    }
    if (r < first || r >= first + F_NRUN(f) - 1)
        r = first;
    while (RUN_EN(r) > k)
        r--;
    while (RUN_EN(r + 1) <= k)
        r++;
    *run = r;
    val = RUN_VAL(r);
    if (!(val & LITF)) {
        *lo = *hi = val + (k - RUN_EN(r));
    } else {
        const u8 *c = T.csect + 12u * ((val & ~LITF) + (k - RUN_EN(r)));
        *lo = rd32(c);
        *hi = rd32(c + 4);
    }
}

/* Build composed sector k (run r) into out. Japanese bytes come from mem
 * (a whole Japanese file image) or, when mem is 0, from the handle's window. */
static void compose(struct vh *v, u32 h, const u8 *f, u32 k, u32 r, const u8 *mem, u8 *out)
{
    u32 s0 = k * SECTOR, s1 = s0 + SECTOR, oi;
    if (k >= F_ESECT(f)) {
        memset(out, 0, SECTOR);
        return;
    }
    oi = rd32(T.csect + 12u * ((RUN_VAL(r) & ~LITF) + (k - RUN_EN(r))) + 8);
    for (;; oi++) {
        const u8 *o = T.ops + 8u * oi;
        u32 eo = rd32(o), src = rd32(o + 4), a, b;
        if (src == NONE || eo >= s1)
            break;
        a = eo > s0 ? eo : s0;
        b = rd32(o + 8);
        if (b > s1)
            b = s1;
        if (b <= a)
            continue;
        if (src & LITF) {
            memcpy(out + (a - s0), T.pool + (src & ~LITF) + (a - eo), b - a);
        } else if (mem) {
            memcpy(out + (a - s0), mem + src + (a - eo), b - a);
        } else {
            u32 pos = src + (a - eo), left = b - a;
            u8 *d = out + (a - s0);
            while (left) {
                u32 js = pos / SECTOR, in = pos % SECTOR, n = SECTOR - in;
                if (n > left)
                    n = left;
                if (v->wtag[js % WIN] != js) {
                    fail(GE_WINDOW, js);
                    memset(d, 0, n);
                } else {
                    memcpy(d, window[h][js % WIN] + in, n);
                }
                d += n;
                pos += n;
                left -= n;
            }
        }
    }
}

static void reset_handle(struct vh *v)
{
    u32 i;
    v->f = 0;
    v->raw = v->busy = v->qh = v->qn = 0;
    for (i = 0; i < WIN; i++)
        v->wtag[i] = NONE;
}

static int streq12(const char *a, const u8 *b)
{
    u32 i;
    for (i = 0; i < 12; i++) {
        if ((u8)a[i] != b[i])
            return 0;
        if (!b[i])
            return 1;
    }
    return a[12] == 0;
}

/* A fan-only file name: the alias record, or 0. */
static const u8 *find_alias(const char *name)
{
    u32 i;
    for (i = 0; i < T.nalias; i++)
        if (streq12(name, T.alias + 28u * i))
            return T.alias + 28u * i;
    return 0;
}

/* Directory lookup by name. The game asks this before it loads a map, only to
 * learn whether the file exists; a fan-only variant exists if its base does.
 * The index returned is the base map's, so the name must be opened by name
 * (grandia_open), which is what the map loader does. */
s32 grandia_lookup(const char *name)
{
    const u8 *a = find_alias(name);
    if (a) {
        grandia_stats.alias_lookups++;
        return k_lookup((const char *)(a + 12));
    }
    return k_lookup(name);
}

s32 grandia_open(const char *name)
{
    const u8 *a = find_alias(name), *af = 0;
    const char *use = name;
    s32 h;
    if (a) {
        af = T.files + 32u * rd32(a + 24);
        use = (const char *)(a + 12);
    }
    h = k_open(use);
    grandia_stats.opens++;
    if (h >= 0 && (u32)h < NH) {
        struct vh *v = &vh[h];
        u32 fad = K_FAD(h) & 0x7FFFFFu, size = K_SIZE(h);
        const u8 *f;
        reset_handle(v);
        if (af) {
            f = (F_FAD(af) == fad && F_JSIZE(af) == size) ? af : 0;
            if (!f)
                fail(GE_ALIAS, fad);
        } else {
            f = find_file(fad, size);
        }
        if (f) {
            if (load_depth && fad == load_fad) {
                v->raw = 1;
            } else {
                v->f = f;
                K_SIZE(h) = F_ESIZE(f);
                grandia_stats.vopens++;
            }
        }
    }
    return h;
}

static int is_virtual(u32 h)
{
    return h < NH && vh[h].f && !vh[h].raw && !vh[h].busy;
}

s32 grandia_request(u32 h, u32 n)
{
    struct vh *v;
    struct vreq *q;
    const u8 *f;
    u32 s, k, run, lo, hi, jlo = NONE, jhi = 0;
    s32 r;
    grandia_stats.requests++;
    if (!is_virtual(h))
        return k_request(h, n);
    v = &vh[h];
    f = v->f;
    s = K_POS(h);
    if (v->qn == QN) {
        fail(GE_QUEUE, h);
        return -1;
    }
    run = F_RUN0(f);
    for (k = s; k < s + n; k++) {
        need(f, k, &run, &lo, &hi);
        if (lo != NONE) {
            if (lo < jlo)
                jlo = lo;
            if (hi + 1 > jhi)
                jhi = hi + 1;
        }
    }
    q = &v->q[(v->qh + v->qn) % QN];
    q->dummy = 0;
    if (jlo == NONE) {           /* nothing Japanese needed: read one sector to keep the drive protocol */
        jlo = s < F_JSECT(f) ? s : F_JSECT(f) - 1;
        jhi = jlo + 1;
        q->dummy = 1;
    }
    v->busy = 1;
    K_POS(h) = jlo;
    r = k_request(h, jhi - jlo);
    v->busy = 0;
    if (r != 0) {
        K_POS(h) = s;
        return r;
    }
    K_POS(h) = s + n;
    q->vpos = s;
    q->vend = s + n;
    q->jnext = q->wlo = jlo;
    q->jend = jhi;
    q->run = F_RUN0(f);
    v->qn++;
    grandia_stats.vrequests++;
    return 0;
}

static int pull(struct vh *v, u32 h, struct vreq *q)
{
    u32 slot = q->jnext % WIN;
    s32 c;
    if (q->jnext >= q->jend) {
        fail(GE_RANGE, q->jnext);
        return 0;
    }
    v->wtag[slot] = NONE;
    v->busy = 1;
    c = k_fetch(h, 0, 1, window[h][slot]);
    v->busy = 0;
    if (c != 1)
        return 0;
    v->wtag[slot] = q->jnext++;
    if (q->jnext - q->wlo > WIN)
        q->wlo = q->jnext - WIN;
    grandia_stats.jp_pulled++;
    return 1;
}

/* English sectors of the head request that can be built now, up to limit. */
static u32 ready(struct vh *v, u32 h, u32 limit)
{
    struct vreq *q;
    u32 jacc, count = 0, k, run, lo, hi;
    s32 r;
    while (v->qn && v->q[v->qh].vpos == v->q[v->qh].vend) {
        v->qh = (u8)((v->qh + 1) % QN);
        v->qn--;
    }
    if (!v->qn)
        return 0;
    q = &v->q[v->qh];
    v->busy = 1;
    r = k_avail(h);
    v->busy = 0;
    if (r < 0)
        r = 0;
    if (q->dummy) {
        if (r < 1 || !pull(v, h, q))
            return 0;
        q->dummy = 0;
        r--;
    }
    jacc = q->jend - q->jnext;
    if ((u32)r < jacc)
        jacc = (u32)r;
    jacc += q->jnext;
    run = q->run;
    for (k = q->vpos; k < q->vend && count < limit; k++, count++) {
        need(v->f, k, &run, &lo, &hi);
        if (hi != NONE && hi >= jacc)
            break;
    }
    return count;
}

s32 grandia_avail(u32 h)
{
    if (!is_virtual(h) || !vh[h].qn)
        return k_avail(h);
    return (s32)ready(&vh[h], h, 0x7FFFFFFFu);
}

static void put_sector(u8 *dest, const u8 *src)
{
    if (((u32)(unsigned long)dest & 3) == 0) {
        u32 i;
        u32 *d = (u32 *)(void *)dest;
        const u32 *s = (const u32 *)(const void *)src;
        for (i = 0; i < SECTOR / 4; i++)
            d[i] = s[i];
    } else {
        memcpy(dest, src, SECTOR);
    }
}

s32 grandia_fetch(u32 h, u32 pos, u32 max, u8 *dest)
{
    struct vh *v;
    u32 total = 0;
    if (!is_virtual(h) || !vh[h].qn)
        return k_fetch(h, pos, max, dest);
    v = &vh[h];
    if (pos)
        fail(GE_POS, pos);
    while (total < max) {
        u32 n = ready(v, h, max - total);
        struct vreq *q = &v->q[v->qh];
        if (!n)
            break;
        while (n) {
            u32 lo, hi, r;
            need(v->f, q->vpos, &q->run, &lo, &hi);
            r = q->run;
            if (q->vpos < F_ESECT(v->f) && !(RUN_VAL(r) & LITF)) {
                u32 m = RUN_EN(r + 1) - q->vpos;
                s32 c;
                if (m > n)
                    m = n;
                while (q->jnext < lo)
                    if (!pull(v, h, q))
                        goto out;
                if (q->jnext != lo) {
                    fail(GE_ORDER, lo);
                    goto out;
                }
                v->busy = 1;
                c = k_fetch(h, 0, m, dest);
                v->busy = 0;
                if (c <= 0)
                    goto out;
                q->jnext += (u32)c;
                q->wlo = q->jnext;
                q->vpos += (u32)c;
                dest += (u32)c * SECTOR;
                total += (u32)c;
                n -= (u32)c;
                grandia_stats.direct += (u32)c;
            } else {
                if (hi != NONE)
                    while (q->jnext <= hi)
                        if (!pull(v, h, q))
                            goto out;
                if (lo != NONE && lo < q->wlo)
                    fail(GE_WINDOW, lo);
                compose(v, h, v->f, q->vpos, r, 0, secbuf[h]);
                put_sector(dest, secbuf[h]);
                q->vpos++;
                dest += SECTOR;
                total++;
                n--;
                grandia_stats.composed++;
            }
        }
    }
out:
    grandia_stats.en_sectors += total;
    return (s32)total;
}

s32 grandia_peek(u32 h, u32 pos, u32 max, u8 *dest)
{
    if (is_virtual(h) && vh[h].qn)
        fail(GE_PEEK, h);
    return k_peek(h, pos, max, dest);
}

s32 grandia_direct(u32 h, u32 a, u32 b, u32 c)
{
    if (is_virtual(h) && vh[h].qn)
        fail(GE_DIRECT, h);
    return k_direct(h, a, b, c);
}

/* The kernel's partition flush (close and the whole-file loader use it): what
 * was requested and not yet fetched is dropped, so the virtual queue goes too. */
s32 grandia_skip(u32 h, u32 a, u32 b, u32 c)
{
    if (is_virtual(h) && vh[h].qn) {
        vh[h].qh = vh[h].qn = 0;
        grandia_stats.flushes++;
    }
    return k_skip(h, a, b, c);
}

/* Whole-file loader (directory index, sector offset, destination, bytes). */
s32 grandia_load(u32 idx, u32 off, u8 *dest, u32 size)
{
    u32 fad = K_DIR_FAD(idx), jsize = K_DIR_SIZE(idx), saved = load_fad, k, run, lo, hi;
    const u8 *f = find_file(fad, jsize);
    s32 r;
    grandia_stats.loads++;
    if (f && (off || size != jsize || jsize + SECTOR > SCRATCH)) {
        fail(GE_LOAD, fad);
        f = 0;
    }
    load_fad = fad;
    load_depth++;
    r = k_load(idx, off, dest, size);
    load_depth--;
    load_fad = saved;
    if (!f || r != 0)
        return r;
    memcpy(scratch, dest, jsize);
    memset(scratch + jsize, 0, SECTOR);
    run = F_RUN0(f);
    for (k = 0; k < F_ESECT(f); k++) {
        u32 len = F_ESIZE(f) - k * SECTOR;
        if (len > SECTOR)
            len = SECTOR;
        need(f, k, &run, &lo, &hi);
        if (!(RUN_VAL(run) & LITF))
            memcpy(dest + k * SECTOR, scratch + lo * SECTOR, len);
        else {
            compose(0, 0, f, k, run, scratch, loadbuf);
            memcpy(dest + k * SECTOR, loadbuf, len);
        }
    }
    grandia_stats.loads_patched++;
    return r;
}
