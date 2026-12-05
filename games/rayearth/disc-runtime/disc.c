/* GS-9018 real-disc runtime (V1.007, or V1.006 with -DRAYEARTH_V1006;
 * the addresses are in ../movie-runtime/addresses.h and those quoted in the
 * comments here are the V1.007 ones). With -DRAYEARTH_MULTI one build serves
 * every pressing the builder was given: the firmware writes the index of the
 * pressing it matched to disc_variant, and every address is read from that
 * row of ray_table (ray_multi.h and ray_table.c, written by the builder).
 *
 * With a real disc in the drive the firmware cannot replace sectors, so the
 * English message files, fonts and menu graphics are carried in the BLOB as
 * differences against the Japanese files and applied in RAM after the game
 * reads each one. Every blocking read in this game ends in one library
 * routine, GFS_Fread at 0x060acd20 (GFS_Load calls it, and so does the
 * game's buffered FIO layer), so that is the only loader hook.
 *
 * Nothing is written to the game unless every hook site and every routine
 * this code calls still holds the bytes of the program the pack was built for.
 */
#include "../movie-runtime/addresses.h"
typedef unsigned char u8;
typedef unsigned int u32;
typedef signed int s32;

extern void movie_install(void);
extern u32 movie_open(const char *);
extern void movie_start(void *);
extern u32 movie_status(void *);
extern void movie_destroy(void *);
extern void text_glyph(void);
extern void fread_hook(void);
extern void diary_decompress(void);   /* diary.c; really u8 *(u8 *, const u8 *) */
extern const u8 disc_diff[];

/* Read by emulator checks through a memory dump; see build_disc.py. */
struct disc_status {
    u32 magic;        /* 'RDSC' */
    u32 state;        /* 0 not run, 1 hooks installed, 2 refused */
    u32 refused_at;   /* address of the first site that did not match */
    u32 reads;        /* GFS_Fread calls seen */
    u32 matched;      /* calls on a file that has differences */
    u32 runs;         /* difference runs written */
    u32 bytes;        /* bytes written */
    u32 errors;       /* size mismatch or range outside the file */
    u32 last_fad;     /* last matched file */
    u32 files;        /* distinct files matched at least once */
};
struct disc_status disc_status = { 0x52445343u, 0, 0, 0, 0, 0, 0, 0, 0, 0 };

/* One byte per file in the difference table, set when the file is patched. */
#define DISC_MAX_FILES 512
u8 disc_file_seen[DISC_MAX_FILES] = { 0 };

static u32 be32(const u8 *p)
{
    return ((u32)p[0] << 24) | ((u32)p[1] << 16) | ((u32)p[2] << 8) | p[3];
}

#ifdef RAYEARTH_MULTI
/* The row of the pressing in the drive. It is row 0 until disc_install()
 * has read the variant word; nothing uses it before that. */
const unsigned int *ray_rev = ray_table[0];
extern volatile u32 disc_variant;
extern volatile u32 ray_text_return_short, ray_text_return_long, ray_gfs_tell, ray_gfs_fread_resume;
/* A site names its address, and a kind 1 site its expected literal, by the
 * column of ray_table; SITE_VALUE reads that column of the selected row. */
#define A(name) RAYF_##name
#define SITE_VALUE(column) (ray_rev[column])
#else
/* One pressing compiled in: a site holds the address and literal themselves. */
#define A(name) name
#define SITE_VALUE(value) (value)
#endif

struct site {
    u32 address;         /* A(name) */
    u32 offset;          /* bytes past that address */
    u32 length;          /* bytes compared; 2, 4, 8 or 12 */
    u32 literal;         /* kind 1: A(name) of the routine the literal must hold */
    u8 original[12];     /* other kinds: the bytes the site must hold */
    u32 kind;            /* 0 verify only, 1 write a 32-bit literal, 2 write a 12-byte jump */
    void (*target)(void);
};

#define FN(f) ((void (*)(void))(f))
static const struct site sites[] = {
    /* Movie loop call-target literals. */
    { A(RAY_SITE_MOVIE_OPEN), 0, 4, A(RAY_MOVIE_OPEN), { 0 }, 1, FN(movie_open) },
    { A(RAY_SITE_MOVIE_START), 0, 4, A(RAY_MOVIE_START), { 0 }, 1, FN(movie_start) },
    { A(RAY_SITE_MOVIE_STATUS), 0, 4, A(RAY_MOVIE_STATUS), { 0 }, 1, FN(movie_status) },
    { A(RAY_SITE_MOVIE_DESTROY), 0, 4, A(RAY_MOVIE_DESTROY), { 0 }, 1, FN(movie_destroy) },
    /* Message glyph renderer entry. */
    { A(RAY_SITE_TEXT_GLYPH), 0, 12, 0, { 0x2f, 0xe6, 0x60, 0x53, 0x2f, 0xd6, 0x6e, 0x43, 0x4f, 0x22, 0x64, 0xe3 }, 2, text_glyph },
    /* GFS_Fread entry: six position-independent pushes and moves. */
    { A(RAY_GFS_FREAD), 0, 12, 0, { 0x2f, 0xe6, 0x6e, 0x43, 0x2f, 0xd6, 0x2f, 0xc6, 0x2f, 0xb6, 0x2f, 0xa6 }, 2, fread_hook },
    /* GFS_Fread continues here after the hook. */
    { A(RAY_GFS_FREAD_RESUME), 0, 8, 0, { 0x2f, 0x96, 0x2f, 0x86, 0x4f, 0x22, 0xe8, 0x00 }, 0, 0 },
    /* GFS_Tell, called by the hook. */
    { A(RAY_GFS_TELL), 0, 8, 0, { 0x4f, 0x22, 0x7f, 0xfc, 0x24, 0x48, 0x8b, 0x03 }, 0, 0 },
    /* GFS_Load's call into GFS_Fread, and the field offsets it uses. */
    { A(RAY_SITE_GFS_LOAD_INFO), 0, 8, 0, { 0x65, 0xe3, 0x75, 0x0c, 0x56, 0x54, 0x64, 0x63 }, 0, 0 },
    { A(RAY_SITE_GFS_LOAD_CALL), 0, 4, 0, { 0xb0, 0x15, 0x64, 0xe3 }, 0, 0 },
    /* Message interpreter callers whose return addresses the renderer tests. */
    { A(RAY_SITE_TEXT_PUSH), 0, 2, 0, { 0x2f, 0x32 }, 0, 0 },
    { A(RAY_SITE_TEXT_SHORT), 0, 12, 0, { 0x84, 0xf4, 0x69, 0xe3, 0x65, 0x03, 0x65, 0x5c, 0x85, 0x9d, 0x67, 0x03 }, 0, 0 },
    { A(RAY_SITE_TEXT_SHORT), 12, 8, 0, { 0x85, 0x9c, 0x66, 0x03, 0xbf, 0x06, 0x64, 0xe3 }, 0, 0 },
    { A(RAY_SITE_TEXT_LONG), 0, 12, 0, { 0x84, 0xf4, 0x60, 0x0c, 0x61, 0xf2, 0x65, 0x03, 0x75, 0xe5, 0x45, 0x18 }, 0, 0 },
    { A(RAY_SITE_TEXT_LONG), 12, 12, 0, { 0x71, 0x01, 0x2f, 0x12, 0x85, 0x9d, 0x71, 0xff, 0x61, 0x10, 0x67, 0x03 }, 0, 0 },
    { A(RAY_SITE_TEXT_LONG), 24, 12, 0, { 0x85, 0x9c, 0x61, 0x1c, 0x35, 0x1c, 0x66, 0x03, 0xbe, 0xd6, 0x64, 0xe3 }, 0, 0 },
    /* Diary page decompressor (diary.c): the literal the two page loaders jump
     * through, the size-table literal beside it, and the routine's first words. */
    { A(RAY_SITE_DIARY_DECOMP), 0, 4, A(RAY_DIARY_DECOMP), { 0 }, 1, diary_decompress },
    { A(RAY_SITE_DIARY_TABLE), 0, 4, 0, { 0x00, 0x2c, 0x32, 0x20 }, 0, 0 },
    { A(RAY_DIARY_DECOMP), 0, 12, 0, { 0xd6, 0x06, 0xd7, 0x06, 0x47, 0x05, 0x8b, 0x01, 0x63, 0x55, 0x43, 0x28 }, 0, 0 },
};
#define SITES (sizeof sites / sizeof sites[0])

static u32 site_address(const struct site *s)
{
    return SITE_VALUE(s->address) + s->offset;
}

static int site_matches(const struct site *s)
{
    const volatile u8 *p = (const volatile u8 *)site_address(s);
    u32 i;
    if (s->kind == 1) {
        u32 literal = SITE_VALUE(s->literal);
        return p[0] == (u8)(literal >> 24) && p[1] == (u8)(literal >> 16)
            && p[2] == (u8)(literal >> 8) && p[3] == (u8)literal;
    }
    for (i = 0; i < s->length; i++)
        if (p[i] != s->original[i]) return 0;
    return 1;
}

/* entry.S calls this once, before the game's first instruction. */
void disc_install(void)
{
    u32 i;
    if (disc_status.state) return;
    if (be32(disc_diff) != 0x52444946u || be32(disc_diff + 4) > DISC_MAX_FILES) {
        disc_status.state = 2;
        disc_status.refused_at = (u32)disc_diff;
        return;
    }
#ifdef RAYEARTH_MULTI
    /* Which pressing: the firmware's variant word. An index the table does
     * not have refuses here; a wrong one refuses at the first site below. */
    if (disc_variant >= ray_variants) {
        disc_status.state = 2;
        disc_status.refused_at = (u32)&disc_variant;
        return;
    }
    ray_rev = ray_table[disc_variant];
#endif
    for (i = 0; i < SITES; i++)
        if (!site_matches(&sites[i])) {
            disc_status.state = 2;
            disc_status.refused_at = site_address(&sites[i]);
            return;
        }
#ifdef RAYEARTH_MULTI
    /* Literals of the two assembly wrappers, set before either is reachable. */
    ray_text_return_short = RAY_TEXT_RETURN_SHORT;
    ray_text_return_long = RAY_TEXT_RETURN_LONG;
    ray_gfs_tell = RAY_GFS_TELL;
    ray_gfs_fread_resume = RAY_GFS_FREAD_RESUME;
#endif
    movie_install();
    for (i = 0; i < SITES; i++) {
        volatile u8 *p = (volatile u8 *)site_address(&sites[i]);
        u32 target = (u32)sites[i].target;
        if (sites[i].kind == 2) {
            /* mov.l @(4,pc),r0; jmp @r0; nop; nop; .long target */
            p[0] = 0xd0; p[1] = 0x01; p[2] = 0x40; p[3] = 0x2b;
            p[4] = 0x00; p[5] = 0x09; p[6] = 0x00; p[7] = 0x09;
            p += 8;
        }
        if (sites[i].kind) {
            p[0] = (u8)(target >> 24); p[1] = (u8)(target >> 16);
            p[2] = (u8)(target >> 8); p[3] = (u8)target;
        }
    }
    disc_status.state = 1;
    /* entry.S purges the instruction cache after this returns. */
}

/* Difference table, big-endian:
 *   u32 'RDIF', u32 file count,
 *   per file, ascending FAD: u32 fad, u32 byte size, u32 run table offset, u32 run count
 *   run table: (count + 1) x { u32 file offset, u32 data offset }; the last
 *   record is a sentinel { file size, end of this file's data }.
 * Offsets are from the start of the table. A run's length is the next
 * record's data offset minus its own.
 */
static const u8 *find_file(u32 fad, u32 *index)
{
    u32 lo = 0, hi = be32(disc_diff + 4);
    while (lo < hi) {
        u32 mid = (lo + hi) >> 1;
        const u8 *e = disc_diff + 8 + mid * 16;
        u32 at = be32(e);
        if (at == fad) { *index = mid; return e; }
        if (at < fad) lo = mid + 1; else hi = mid;
    }
    return 0;
}

/* Called after the original GFS_Fread returns. gfs is the library's file
 * handle. Its file record starts at +12: identifier, then the CD block's
 * file info (first FAD at +16, byte size at +20, unit, gap, file number at
 * +26, attribute at +27), then sector size at +28 and sector count at +32.
 * The accessor at 0x060adb10 and GFS_Load read exactly those offsets. position is
 * GFS_Tell before the read, in 2048-byte sectors; result is the byte count
 * the library reported, or an error below zero. */
void disc_after_read(const u8 *gfs, u8 *buffer, s32 position, s32 result)
{
    const u8 *entry, *runs;
    u32 index, size, count, start, end, lo, hi;

    disc_status.reads++;
    if (!gfs || !buffer || result <= 0 || position < 0 || position > 0x100000) return;
    entry = find_file(be32(gfs + 16), &index);
    if (!entry) return;
    size = be32(entry + 4);
    start = (u32)position * 2048u;
    if (be32(gfs + 20) != size || start >= size) {
        disc_status.errors++;
        return;
    }
    end = start + (u32)result;
    if (end > size) end = size;   /* the last sector's padding is not ours */
    runs = disc_diff + be32(entry + 8);
    count = be32(entry + 12);

    /* First run that ends after start. */
    lo = 0; hi = count;
    while (lo < hi) {
        u32 mid = (lo + hi) >> 1;
        if (be32(runs + mid * 8) < start) lo = mid + 1; else hi = mid;
    }
    if (lo > 0) {
        const u8 *r = runs + (lo - 1) * 8;
        if (be32(r) + (be32(r + 12) - be32(r + 4)) > start) lo--;
    }
    for (; lo < count; lo++) {
        const u8 *r = runs + lo * 8;
        u32 at = be32(r), data = be32(r + 4), length = be32(r + 12) - data;
        u32 from = at < start ? start : at;
        u32 to = at + length > end ? end : at + length;
        const u8 *src;
        u8 *dst;
        if (at >= end) break;
        if (to <= from) continue;
        src = disc_diff + data + (from - at);
        dst = buffer + (from - start);
        disc_status.runs++;
        disc_status.bytes += to - from;
        while (from++ < to) *dst++ = *src++;
    }
    disc_status.matched++;
    disc_status.last_fad = be32(entry);
    if (!disc_file_seen[index]) {
        disc_file_seen[index] = 1;
        disc_status.files++;
    }
}
