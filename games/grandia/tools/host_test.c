/* Host test for runtime/disc.c: the runtime's own C code against a mock of the
 * game's CD kernel. For every changed file it reads the English file through
 * the hooked API in the patterns the game uses and compares with the fan
 * English bytes. Built and run by build_disc.py.
 * usage: host_test tables.bin cases.txt
 * cases.txt lines: open_name jp_fad jp_size jp_padded_path en_path */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef int32_t s32;
#include "disc.h"

#define SECTOR 2048u
u32 host_fad[20], host_size[20], host_pos[20];
static struct { char name[16]; u32 fad, size; u8 *jpp; u32 nsect; } *dir;
static u32 ndir;
static struct { u32 file; u32 q[65536]; u32 qh, qt; u32 arrived; } part[20];   /* sectors requested per handle */
static u32 next_h, trickle = 7, raw_opens;

u32 host_dir_fad(u32 i) { return dir[i].fad; }
u32 host_dir_size(u32 i) { return dir[i].size; }
static u32 lookup(const char *name)
{
    u32 i;
    for (i = 0; i < ndir; i++) if (!strcmp(dir[i].name, name)) return i;
    return 0xFFFFFFFFu;
}
s32 k_lookup(const char *name) { return (s32)lookup(name); }
s32 k_open(const char *name)
{
    u32 i = lookup(name), h;
    if (i == 0xFFFFFFFFu) return -1;
    h = next_h; next_h = (next_h + 1) % 20;
    host_fad[h] = dir[i].fad | 0x800000u; host_size[h] = dir[i].size; host_pos[h] = 0;
    part[h].file = i; part[h].qh = part[h].qt = part[h].arrived = 0;
    raw_opens++;
    return (s32)h;
}
s32 k_request(u32 h, u32 n)
{
    u32 i;
    for (i = 0; i < n; i++) {
        if (host_pos[h] + i >= dir[part[h].file].nsect) { fprintf(stderr, "mock: request past the Japanese file\n"); exit(1); }
        part[h].q[part[h].qt++ % 65536] = host_pos[h] + i;
    }
    host_pos[h] += n;
    return 0;
}
s32 k_avail(u32 h) { return (s32)part[h].arrived; }
static void tick(u32 h)       /* the drive delivers a few more sectors */
{
    u32 pending = part[h].qt - part[h].qh - part[h].arrived, n = trickle < pending ? trickle : pending;
    if (part[h].arrived + n > 198) n = 198 - part[h].arrived;
    part[h].arrived += n;
}
s32 k_fetch(u32 h, u32 pos, u32 max, u8 *dest)
{
    u32 n = part[h].arrived < max ? part[h].arrived : max, i;
    (void)pos;
    for (i = 0; i < n; i++) {
        u32 s = part[h].q[part[h].qh++ % 65536];
        memcpy(dest + i * SECTOR, dir[part[h].file].jpp + s * SECTOR, SECTOR);
    }
    part[h].arrived -= n;
    return (s32)n;
}
s32 k_peek(u32 h, u32 pos, u32 max, u8 *dest) { (void)h; (void)pos; (void)max; (void)dest; return 0; }
s32 k_direct(u32 h, u32 a, u32 b, u32 c) { (void)h; (void)a; (void)b; (void)c; return 0; }
s32 k_skip(u32 h, u32 a, u32 b, u32 c) { (void)h; (void)a; (void)b; (void)c; return 0; }
/* The kernel's whole-file loader calls its own open/request/fetch, which are hooked. */
s32 k_load(u32 idx, u32 off, u8 *dest, u32 size)
{
    static u8 sec[SECTOR];
    s32 h = grandia_open(dir[idx].name);
    u32 n = (size + SECTOR - 1) / SECTOR, done = 0;
    if (h < 0) return -1;
    host_pos[h] = off;
    if (grandia_request((u32)h, n)) return -2;
    while (done < size) {
        tick((u32)h);
        if (grandia_avail((u32)h) > 0) {
            u32 len = size - done < SECTOR ? size - done : SECTOR;
            if (len == SECTOR) { if (grandia_fetch((u32)h, 0, 1, dest + done) != 1) return -3; }
            else { if (k_fetch((u32)h, 0, 1, sec) != 1) return -3; memcpy(dest + done, sec, len); }   /* raw tail read */
            done += len;
        }
    }
    return 0;
}

static u8 *slurp(const char *p, u32 *n)
{
    FILE *f = fopen(p, "rb"); u8 *b; long l;
    if (!f) { perror(p); exit(1); }
    fseek(f, 0, SEEK_END); l = ftell(f); fseek(f, 0, SEEK_SET);
    b = malloc((size_t)l + 4 * SECTOR);
    if (fread(b, 1, (size_t)l, f) != (size_t)l) { perror(p); exit(1); }
    memset(b + l, 0, 4 * SECTOR);
    fclose(f); *n = (u32)l; return b;
}
static u32 rnd_state = 12345;
static u32 rnd(u32 n) { rnd_state = rnd_state * 1103515245u + 12345u; return (rnd_state >> 8) % n; }

/* Read English sectors [s, s+c) the way the game's loader does. */
static int stream(u32 h, u32 s, u32 c, const u8 *en, u32 chunk, const char *what, const char *name)
{
    static u8 buf[450 * SECTOR];
    u32 got = 0, spins = 0;
    host_pos[h] = s;
    if (grandia_request(h, c)) { printf("FAIL %s %s: request\n", what, name); return 1; }
    while (got < c) {
        s32 a, n;
        tick(h);
        a = grandia_avail(h);
        if (a < 0 || (u32)a > c - got) { printf("FAIL %s %s: avail %d of %u left\n", what, name, a, c - got); return 1; }
        if (!a) { if (++spins > 100000) { printf("FAIL %s %s: stalled at %u of %u\n", what, name, got, c); return 1; } continue; }
        n = grandia_fetch(h, 0, chunk ? (rnd(chunk) + 1) : 20, buf + got * SECTOR);
        if (n <= 0 || (u32)n > (u32)a) { printf("FAIL %s %s: fetch %d with %d available\n", what, name, n, a); return 1; }
        got += (u32)n;
    }
    if (memcmp(buf, en + s * SECTOR, c * SECTOR)) { printf("FAIL %s %s: data, sectors %u+%u\n", what, name, s, c); return 1; }
    if (part[h].arrived || part[h].qh != part[h].qt) { printf("FAIL %s %s: %u Japanese sectors left in the partition\n", what, name, part[h].qt - part[h].qh); return 1; }
    return 0;
}

int main(int argc, char **argv)
{
    u32 n, fails = 0, cases = 0, i;
    u8 *tables;
    FILE *f;
    char name[64], jpath[1024], epath[1024];
    u32 fad, size;
    struct { char name[16]; u32 dir; u8 *en; u32 en_size; } *cs;
    if (argc != 3) return 2;
    tables = slurp(argv[1], &n);
    if (!grandia_tables(tables)) { printf("FAIL tables rejected\n"); return 1; }
    f = fopen(argv[2], "r");
    dir = calloc(4096, sizeof *dir); cs = calloc(4096, sizeof *cs);
    while (fscanf(f, "%63s %u %u %1023s %1023s", name, &fad, &size, jpath, epath) == 5) {
        u32 jn, d;
        for (d = 0; d < ndir; d++) if (dir[d].fad == fad) break;
        if (d == ndir) {
            dir[d].jpp = slurp(jpath, &jn); dir[d].nsect = jn / SECTOR; dir[d].fad = fad; dir[d].size = size;
            snprintf(dir[d].name, sizeof dir[d].name, "J%u", fad);
            ndir++;
        }
        if (strncmp(name, "ALIAS:", 6)) { snprintf(dir[d].name, sizeof dir[d].name, "%s", name); snprintf(cs[cases].name, 16, "%s", name); }
        else snprintf(cs[cases].name, 16, "%s", name + 6);
        cs[cases].dir = d; cs[cases].en = slurp(epath, &cs[cases].en_size);
        cases++;
    }
    for (i = 0; i < cases; i++) {
        const u8 *en = cs[i].en;
        u32 es = (cs[i].en_size + SECTOR - 1) / SECTOR, t;
        s32 h = grandia_open(cs[i].name);
        if (h < 0) { printf("FAIL open %s\n", cs[i].name); fails++; continue; }
        if (grandia_lookup(cs[i].name) != (s32)cs[i].dir) { printf("FAIL lookup %s\n", cs[i].name); fails++; }
        if (host_size[h] != cs[i].en_size) { printf("FAIL size %s: %u\n", cs[i].name, host_size[h]); fails++; continue; }
        trickle = 7;
        if (es <= 450) fails += (u32)stream((u32)h, 0, es, en, 0, "whole", cs[i].name);
        for (t = 0; t < 8; t++) {
            u32 s = rnd(es), c = 1 + rnd(es - s < 450 ? es - s : 450);
            trickle = 1 + rnd(40);
            fails += (u32)stream((u32)h, s, c, en, 1 + rnd(30), "part", cs[i].name);
        }
        if (es >= 4) {   /* two requests outstanding on one handle */
            static u8 b2[64 * SECTOR];
            u32 a = rnd(es - 2), c1 = 1 + rnd(2), bq = rnd(es - 2), c2 = 1 + rnd(2), got = 0;
            host_pos[h] = a; grandia_request((u32)h, c1);
            host_pos[h] = bq; grandia_request((u32)h, c2);
            trickle = 3;
            for (t = 0; t < 100000 && got < c1 + c2; t++) { s32 r; tick((u32)h); r = grandia_fetch((u32)h, 0, 5, b2 + got * SECTOR); if (r > 0) got += (u32)r; }
            if (got != c1 + c2 || memcmp(b2, en + a * SECTOR, c1 * SECTOR) || memcmp(b2 + c1 * SECTOR, en + bq * SECTOR, c2 * SECTOR)) { printf("FAIL queued %s\n", cs[i].name); fails++; }
        }
        if (dir[cs[i].dir].size + SECTOR <= 1024u * 1024u && !strcmp(dir[cs[i].dir].name, cs[i].name)) {   /* whole-file loader */
            u8 *dest = malloc(cs[i].en_size + 8 * SECTOR + dir[cs[i].dir].size);
            memset(dest, 0xEE, cs[i].en_size + 16);
            trickle = 5;
            if (grandia_load(cs[i].dir, 0, dest, dir[cs[i].dir].size) || memcmp(dest, en, cs[i].en_size)) { printf("FAIL load %s\n", cs[i].name); fails++; }
            free(dest);
        }
    }
    printf("host_test: %u files, %u failures; stats: opens %u (virtual %u), requests %u (virtual %u), English sectors %u (direct %u, composed %u), Japanese pulled %u, loads patched %u/%u, errors %u mask %x last %u arg %u\n",
           cases, fails, grandia_stats.opens, grandia_stats.vopens, grandia_stats.requests, grandia_stats.vrequests, grandia_stats.en_sectors,
           grandia_stats.direct, grandia_stats.composed, grandia_stats.jp_pulled, grandia_stats.loads_patched, grandia_stats.loads,
           grandia_stats.errors, grandia_stats.error_mask, grandia_stats.last_error, grandia_stats.last_arg);
    return fails || grandia_stats.errors ? 1 : 0;
}
