/* Physical-disc entry for Black/Matrix T-20115G V1.001 (built by build_disc.py).
 *
 * With the real disc in the drive the firmware cannot replace sectors, so this program carries the
 * English bytes of every file the SD pack replaces (movies excepted) and puts them into RAM itself:
 *
 *   1ST.BIN      patched in RAM once, before the game starts (bm_disc_exec: address, original, new).
 *   *.DAT        the game reads every member of its ten archives through one loader, 0x0603e370.
 *                disc_hook.S is entered when a read completes; bm_disc_loaded() then rewrites the
 *                changed sectors of that member in the caller's buffer (bm_disc_overlay).
 *   *.AVI        the movies play from the disc unchanged; disc_movie.c paints English captions into
 *                each decoded frame (the Japanese text in the picture stays).
 *
 * The paired-tile renderer hook and the voice-subtitle hook of the SD pack are installed as there
 * (sd_voice_entry.c). Everything is checked first and nothing is written unless every check passes:
 * the loader's code around the hook, the renderer literal, the voice hook's words and table slots,
 * and the original bytes of every 1ST.BIN range. A failed check leaves the game Japanese and
 * untouched; roo_boot_info.user[2] holds the reason.
 *
 * Each changed sector also carries a checksum of its original contents. A sector whose buffer does
 * not hold exactly the disc's bytes is left alone and counted, so an unexpected read can't be
 * half-translated. */
#define BM_VOICE_MAIN bm_sd_main
#include "sd_voice_entry.c"

#define LOADER_HOOK_UNCACHED 0x2603e4bcu     /* six instructions replaced by the jump */
#define LOADER_CHECK_UNCACHED 0x2603e4b0u    /* state 2 of the loader up to its shared tail */
#define LOADER_ENTRY_UNCACHED 0x2603e370u
#define LOADER_LITERAL_UNCACHED 0x2603e4d0u  /* the "loaded" cell literal the replaced code used */
#define LOADED_CELL 0x0607b520u
#define DESCRIPTORS 0x0608abc8u              /* twelve 16-byte archive descriptors */
#define ARCHIVES 12u
#define SECTOR 2048u
#define OVERLAY_MAGIC 0x424d4f56u            /* BMOV */
#define EXEC_MAGIC 0x424d4558u               /* BMEX */
#define UNCACHED 0x20000000u

struct bm_overlay_header {
    roo_u32 magic, version, sectors, table, runs, size;
    struct { roo_u16 first, count; } archive[ARCHIVES];
};

struct bm_overlay_sector {
    roo_u16 sector, runs;   /* sector of the archive file; byte runs to write */
    roo_u32 sum;            /* checksum of the original 2048 bytes */
    roo_u32 offset;         /* of the first run, from header.runs */
};

/* Movie captions (disc_movie.c, disc_movie_hook.S): the two leaves of the frame decoder 0x06039020. */
#define MOVIE_LEAVES_UNCACHED 0x2603919eu    /* 0x0603919e (7 instructions) and 0x060391ac (4) */
#define MOVIE_LITERALS_UNCACHED 0x260391f4u  /* flip-pending cell, back-buffer cell */
#define MOVIE_CALL_BEFORE_UNCACHED 0x26039052u
#define MOVIE_CALL_AFTER_UNCACHED 0x260390f6u

extern const roo_u8 bm_disc_overlay[];
extern const roo_u8 bm_disc_exec[];
extern void bm_loader_hook(void);
extern void bm_movie_before_hook(void);
extern void bm_movie_after_hook(void);
extern roo_u32 bm_movie_reset(void);

/* loads seen, sectors written, sectors left alone, last descriptor index */
volatile roo_u32 bm_disc_stats[5] = {0x424d5354u, 0, 0, 0, 0};

/* T-20115G V1.001 words at 0x0603e4b0..0x0603e4cb, 0x0603e4d0 and 0x0603e370. */
static const roo_u32 loader_check[7] = {
    0xd30c430bu, 0x64c26403u, 0x24488b15u, 0xd204e101u, 0x63227302u, 0x2311e300u, 0xa0352932u};
static const roo_u32 loader_entry[2] = {0x2fe62fd6u, 0x2fc62fb6u};
/* T-20115G V1.001 halfwords at 0x0603919e..0x060391b3. */
static const roo_u16 movie_leaves[11] = {
    0xd315u, 0x6132u, 0x2118u, 0x8bfbu, 0xd214u, 0x000bu, 0x6022u, 0xd111u, 0xe301u, 0x000bu, 0x2132u};
static const roo_u32 movie_literals[2] = {0x0607a71cu, 0x0607a714u};

static roo_u32 sector_sum(const roo_u8 *bytes)
{
    roo_u32 sum = 0;
    if (!((roo_u32)bytes & 3u)) {
        const roo_u32 *words = (const roo_u32 *)bytes;
        for (roo_u32 i = 0; i < SECTOR / 4u; ++i)
            sum = ((sum << 1) | (sum >> 31)) + words[i];
    } else {
        for (roo_u32 i = 0; i < SECTOR; i += 4u)
            sum = ((sum << 1) | (sum >> 31))
                + (((roo_u32)bytes[i] << 24) | ((roo_u32)bytes[i + 1u] << 16)
                   | ((roo_u32)bytes[i + 2u] << 8) | bytes[i + 3u]);
    }
    return sum;
}

/* Called from disc_hook.S when the loader's read of one archive member has completed. */
void bm_disc_loaded(const roo_u32 *descriptor)
{
    const struct bm_overlay_header *header = (const struct bm_overlay_header *)bm_disc_overlay;
    const roo_u32 slot = (roo_u32)descriptor - DESCRIPTORS;
    if (slot >= ARCHIVES * 16u || (slot & 15u))
        return;
    const roo_u32 archive = slot >> 4;
    const roo_u32 first = descriptor[1], count = descriptor[2];
    roo_u8 *const destination = (roo_u8 *)descriptor[3];
    bm_disc_stats[1]++;
    bm_disc_stats[4] = (archive << 16) | (first & 0xffffu);
    roo_u32 low = header->archive[archive].first;
    const roo_u32 end = low + header->archive[archive].count;
    if (low == end || first > 0xffffu || count > 0xffffu || (roo_u32)destination >= 0x40000000u)
        return;
    const struct bm_overlay_sector *table = (const struct bm_overlay_sector *)(bm_disc_overlay + header->table);
    roo_u32 high = end;
    while (low < high) {                    /* first table row at or after the member's first sector */
        const roo_u32 middle = (low + high) >> 1;
        if (table[middle].sector < first)
            low = middle + 1u;
        else
            high = middle;
    }
    for (; low < end && table[low].sector < first + count; ++low) {
        roo_u8 *const sector = destination + (table[low].sector - first) * SECTOR;
        if (sector_sum((const roo_u8 *)((roo_u32)sector | UNCACHED)) != table[low].sum) {
            bm_disc_stats[3]++;
            continue;
        }
        const roo_u8 *run = bm_disc_overlay + header->runs + table[low].offset;
        for (roo_u32 i = table[low].runs; i; --i) {
            const roo_u32 offset = ((roo_u32)run[0] << 8) | run[1];
            const roo_u32 length = ((roo_u32)run[2] << 8) | run[3];
            roo_u8 *to = sector + offset;
            run += 4;
            for (roo_u32 n = 0; n < length; ++n)
                to[n] = run[n];
            run += (length + 1u) & ~1u;
        }
        bm_disc_stats[2]++;
    }
}

/* 1ST.BIN ranges: magic, count, then per range address, length, original bytes, new bytes (each
 * padded to four). write == 0 only compares. Returns 0, or the 1-based range that differs. */
static roo_u32 exec_ranges(int write)
{
    const roo_u32 *header = (const roo_u32 *)bm_disc_exec;
    const roo_u8 *at = bm_disc_exec + 8;
    for (roo_u32 i = 0; i < header[1]; ++i) {
        const roo_u32 *range = (const roo_u32 *)at;
        volatile roo_u8 *target = (volatile roo_u8 *)(range[0] | UNCACHED);
        const roo_u32 length = range[1], padded = (length + 3u) & ~3u;
        const roo_u8 *original = at + 8, *replacement = original + padded;
        for (roo_u32 n = 0; n < length; ++n) {
            if (write)
                target[n] = replacement[n];
            else if (target[n] != original[n])
                return i + 1u;
        }
        at = replacement + padded;
    }
    return 0;
}

static int words_match(roo_u32 address, const roo_u32 *expected, roo_u32 count)
{
    const volatile roo_u32 *words = (const volatile roo_u32 *)address;
    for (roo_u32 i = 0; i < count; ++i)
        if (words[i] != expected[i])
            return 0;
    return 1;
}

/* 0 when every word and byte this program will rely on or replace holds its V1.001 value. */
static roo_u32 check_everything(void)
{
    const struct bm_overlay_header *header = (const struct bm_overlay_header *)bm_disc_overlay;
    if (header->magic != OVERLAY_MAGIC || header->version != 1u || *(const roo_u32 *)bm_disc_exec != EXEC_MAGIC)
        return 0xbad20001u;
    if (!words_match(LOADER_CHECK_UNCACHED, loader_check, 7) || !words_match(LOADER_ENTRY_UNCACHED, loader_entry, 2)
            || *(volatile roo_u32 *)LOADER_LITERAL_UNCACHED != LOADED_CELL)
        return 0xbad20002u;
    if (*(volatile roo_u32 *)SCENARIO_RENDERER_LITERAL_UNCACHED != NATIVE_RENDERER)
        return 0xbad20003u;
    if (bm_voice_cue_count) {
        for (roo_u32 i = 0; i < bm_voice_check_count; ++i)
            if (*(volatile roo_u32 *)(bm_voice_checks[i][0] | UNCACHED) != bm_voice_checks[i][1])
                return 0xbad30000u | i;
        if (*(volatile roo_u32 *)OPCODE_53_SLOT_UNCACHED != 0u
                || *(volatile roo_u32 *)OPCODE_55_SLOT_UNCACHED != NATIVE_VOICE_PLAY)
            return 0xbad20004u;
    }
    const roo_u32 range = exec_ranges(0);
    if (range)
        return 0xbad40000u | range;
    const volatile roo_u16 *leaves = (const volatile roo_u16 *)MOVIE_LEAVES_UNCACHED;
    for (roo_u32 i = 0; i < 11u; ++i)
        if (leaves[i] != movie_leaves[i])
            return 0xbad50001u;
    /* The two calls sit on odd halfword addresses, so they are read as halfwords. */
    const volatile roo_u16 *before = (const volatile roo_u16 *)MOVIE_CALL_BEFORE_UNCACHED;
    const volatile roo_u16 *after = (const volatile roo_u16 *)MOVIE_CALL_AFTER_UNCACHED;
    if (!words_match(MOVIE_LITERALS_UNCACHED, movie_literals, 2)
            || before[0] != 0xb0a4u || before[1] != 0x2f16u    /* bsr 0x0603919e ; mov.l r1,@-r15 */
            || after[0] != 0xb059u || after[1] != 0x0009u)     /* bsr 0x060391ac ; nop */
        return 0xbad50002u;
    if (bm_movie_reset())
        return 0xbad50003u;
    return 0;
}

/* The leaves become jumps through the literals they used; the literals become the hook addresses. */
static void install_movie_captions(void)
{
    volatile roo_u32 *literals = (volatile roo_u32 *)MOVIE_LITERALS_UNCACHED;
    volatile roo_u16 *leaves = (volatile roo_u16 *)MOVIE_LEAVES_UNCACHED;
    literals[0] = (roo_u32)bm_movie_before_hook;
    literals[1] = (roo_u32)bm_movie_after_hook;
    leaves[1] = 0x432bu;    /* 0x060391a0: jmp @r3 (after mov.l 0x060391f4,r3) */
    leaves[2] = 0x0009u;
    leaves[7] = 0xd112u;    /* 0x060391ac: mov.l 0x060391f8,r1 */
    leaves[8] = 0x412bu;    /* jmp @r1 */
    leaves[9] = 0x0009u;
}

void roo_main(void)
{
    const struct bm_overlay_header *header = (const struct bm_overlay_header *)bm_disc_overlay;
    const roo_u32 failed = check_everything();
    if (failed) {
        roo_boot_info.user[2] = failed;
        return;
    }
    bm_sd_main();   /* renderer literal, then voice table slots; each compares again before writing */
    if (roo_boot_info.user[0] != 1u || (roo_boot_info.user[1] >> 20) == 0xbadu) {
        /* Not reachable after check_everything(); undo the renderer hook rather than run half a pack. */
        const roo_u32 native = NATIVE_RENDERER, hook = (roo_u32)render_scenario_glyph;
        roo_patch_bytes((volatile void *)SCENARIO_RENDERER_LITERAL_UNCACHED, &hook, &native, sizeof(native));
        roo_boot_info.user[2] = 0xbad20005u;
        return;
    }
    exec_ranges(1);
    /* mov.l @(4,pc),r2 ; jmp @r2 ; nop ; nop ; .long bm_loader_hook */
    volatile roo_u32 *site = (volatile roo_u32 *)LOADER_HOOK_UNCACHED;
    site[2] = (roo_u32)bm_loader_hook;
    site[1] = 0x00090009u;
    site[0] = 0xd201422bu;
    install_movie_captions();
    roo_boot_info.user[2] = 0xd15c0000u | (header->sectors & 0xffffu);
}
