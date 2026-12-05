#include "hook.h"
#define DECODER 0x060343a0u
#define DECODER_CONTINUE 0x060343acu
#define FNV_OFFSET 0x811c9dc5u
#define FNV_PRIME 0x01000193u

volatile roo_u32 wach_hook_calls;     /* decoder entries seen */
volatile roo_u32 wach_hook_hits;      /* entries redirected to English */
volatile roo_u32 wach_hook_installed; /* 1 after the guarded patch */
volatile roo_u32 wach_last_source;    /* last original source pointer */
volatile roo_u32 wach_last_length;    /* its BE24 stream length */
volatile roo_u32 wach_last_fnv;       /* FNV-1a 32 when a length matched */
volatile roo_u32 wach_side_hits;      /* raw regions replaced in place */
volatile roo_u32 wach_weather_installed; /* 1 after the guarded weather patch */
volatile roo_u32 wach_glyph_hits;     /* times the extra glyphs were copied */
volatile roo_u32 wach_backup_installed; /* 1 after the guarded BACKUP.PAC patch */
volatile roo_u32 wach_backup_hits;    /* English warning screens copied in */
static roo_u32 weather_tried;
static roo_u8 *font_destination;      /* where the font section was decoded */
/* The decoded font sat here in a stock-emulator RAM dump of this disc
 * (2026-11-08); used only after the hash check below. */
#define WACH_FONT_FIXED ((roo_u8 *)0x00200000u)

/* Ring of the last WACH_LOG_SIZE redirected decodes for headroom checks:
 * destination buffer, original stream length, table index. Read by tests. */
#define WACH_LOG_SIZE 32u
volatile roo_u32 wach_log_next;
volatile roo_u32 wach_log[WACH_LOG_SIZE][3];

void wach_decoder_entry(void);

static roo_u32 be24(const roo_u8 *p)
{
    return ((roo_u32)p[0] << 16) | ((roo_u32)p[1] << 8) | p[2];
}

static roo_u32 fnv1a(const roo_u8 *p, roo_u32 n)
{
    roo_u32 h = FNV_OFFSET;
    while (n--) {
        h ^= *p++;
        h *= FNV_PRIME;
    }
    return h;
}

static void apply_sides(const roo_u8 *source, roo_u32 length, roo_u32 *hash, int *hashed)
{
    roo_u32 i, k;
    for (i = 0; i < wach_side_count; i++) {
        const struct wach_side *s = &wach_sides[i];
        roo_u8 *region;
        if (s->trigger_length != length)
            continue;
        if (!*hashed) {
            *hash = fnv1a(source + 3, length);
            *hashed = 1;
        }
        if (s->trigger_fnv != *hash)
            continue;
        region = (roo_u8 *)source - s->back_offset;
        if (fnv1a(region, s->region_length) != s->region_fnv)
            continue;  /* already replaced, or not the layout we expect */
        for (k = 0; k < s->region_length; k++)
            region[k] = s->data[k];
        wach_side_hits++;
    }
}

static int same_bytes(const roo_u8 *a, const roo_u8 *b, roo_u32 n)
{
    while (n--)
        if (*a++ != *b++)
            return 0;
    return 1;
}

/* Runs at every decoder entry, so a font decoded by the previous call (or
 * loaded before the hook) gets the glyphs before it is drawn from. A block
 * whose first glyph already matches is skipped without hashing it. */
static void apply_glyphs(void)
{
    roo_u8 *fonts[2];
    roo_u32 i, j, k;
    if (!wach_glyph_block_count)
        return;
    fonts[0] = font_destination;
    fonts[1] = WACH_FONT_FIXED;
    for (i = 0; i < 2; i++) {
        roo_u8 *font = fonts[i];
        if (!font || (i == 1 && font == fonts[0]))
            continue;
        if (fnv1a(font, wach_font_check_length) != wach_font_check_fnv)
            continue;
        for (j = 0; j < wach_glyph_block_count; j++) {
            const struct wach_glyph_block *b = &wach_glyph_blocks[j];
            roo_u8 *cell = font + b->offset;
            if (same_bytes(cell, b->data, b->length < 32u ? b->length : 32u))
                continue;  /* already copied */
            if (fnv1a(cell, b->length) != b->original_fnv)
                continue;  /* not the cells we expect */
            for (k = 0; k < b->length; k++)
                cell[k] = b->data[k];
            wach_glyph_hits++;
        }
    }
}

/* Map info box, weather value. The game copies six 2-glyph names (晴れ 曇り
 * 小雨 豪雨 屋内 砂嵐) to its stack and draws exactly two cells (20, 21) with
 * the glyph-cell routine at 0x06035234 (r4 = glyph index, r5 = cell). The 36
 * bytes at 0x0601151a are replaced by a call to wach_draw_weather, which draws
 * up to 8 cells (row 1, columns 6-13) through the same routine, then the
 * game's code continues at 0x0601153e. */
#define WEATHER_SITE 0x0601151au
#define DRAW_CELL ((void (*)(roo_u32, roo_u32))0x06035234u)
static const char *const weather_names[6] = {"Fair", "Cloudy", "Drizzle", "Downpour", "Indoors", "Sandstrm"};

void wach_draw_weather(roo_u32 index)
{
    const char *p;
    roo_u32 cell = 20, code;
    if (index >= 6)
        return;
    for (p = weather_names[index]; *p && cell < 28; p++, cell++) {
        char c = *p;
        if (c >= 'A' && c <= 'Z')
            code = 0x96u + (roo_u32)(c - 'A');
        else if (c >= 'a' && c <= 'z')
            code = 0xb0u + (roo_u32)(c - 'a');
        else
            code = 0x20u;
        DRAW_CELL(code - 0x20u, cell);
    }
}

int wach_install_weather(void)
{
    static const roo_u8 expected[36] = {
        0x60, 0xc3, 0x01, 0xbc, 0xe5, 0x14, 0x61, 0x1c, 0x41, 0x08, 0x68, 0x13,
        0x60, 0x13, 0x04, 0xed, 0x38, 0xec, 0x64, 0x4d, 0x4a, 0x0b, 0x74, 0xe0,
        0x78, 0x02, 0x64, 0x81, 0xe5, 0x15, 0x64, 0x4d, 0x4a, 0x0b, 0x74, 0xe0};
    roo_u8 r[36];
    roo_u32 target = (roo_u32)wach_draw_weather, i;
    weather_tried = 1;
    for (i = 0; i < 36; i += 2) { r[i] = 0x00; r[i + 1] = 0x09; }  /* nop */
    r[0] = 0x60; r[1] = 0xc3;   /* mov r12,r0 */
    r[2] = 0x04; r[3] = 0xbc;   /* mov.b @(r0,r11),r4 : weather index */
    r[4] = 0xd0; r[5] = 0x02;   /* mov.l @(8,pc),r0 -> literal at +14 */
    r[6] = 0x40; r[7] = 0x0b;   /* jsr @r0 */
    r[8] = 0x64; r[9] = 0x4c;   /* extu.b r4,r4 (delay slot) */
    r[10] = 0xa0; r[11] = 0x0b; /* bra 0x0601153e */
    r[12] = 0x00; r[13] = 0x09; /* nop (delay slot) */
    r[14] = (roo_u8)(target >> 24); r[15] = (roo_u8)(target >> 16);
    r[16] = (roo_u8)(target >> 8); r[17] = (roo_u8)target;
    if (!roo_patch_bytes((volatile void *)WEATHER_SITE, expected, r, 36))
        return 0;
    roo_cache_purge();
    wach_weather_installed = 1;
    return 1;
}

/* Save-memory warning (0x06033450): r10 = 1 and the game's file loader
 * 0x06034578(index, destination) reads BACKUP.PAC (index 1) to 0x00220000,
 * then copies one of its three raw scenes to VDP2. This runs at boot, before
 * any decode, so the decoder hook cannot see it. The loader address is that
 * function's only literal at 0x0603357c; pointing it at this wrapper loads
 * the file as before and then overwrites it with the English scenes when
 * the loaded bytes hash to the original. Found 2026-11-08 by reproducing the
 * "not enough free space" screen in ssrun with full save memory. */
#define FILE_LOADER 0x06034578u
#define BACKUP_LITERAL 0x0603357cu

static roo_u32 wach_load_backup(roo_u32 index, roo_u8 *destination)
{
    roo_u32 result = ((roo_u32 (*)(roo_u32, roo_u8 *))FILE_LOADER)(index, destination);
    roo_u32 k;
    if (wach_raw_backup_length &&
        fnv1a(destination, wach_raw_backup_length) == wach_raw_backup_fnv) {
        for (k = 0; k < wach_raw_backup_length; k++)
            destination[k] = wach_raw_backup[k];
        wach_backup_hits++;
    }
    return result;
}

int wach_install_backup(void)
{
    static const roo_u8 expected[4] = {0x06, 0x03, 0x45, 0x78};
    roo_u8 r[4];
    roo_u32 target = (roo_u32)wach_load_backup;
    if (!wach_raw_backup_length)
        return 0;
    r[0] = (roo_u8)(target >> 24); r[1] = (roo_u8)(target >> 16);
    r[2] = (roo_u8)(target >> 8); r[3] = (roo_u8)target;
    if (!roo_patch_bytes((volatile void *)BACKUP_LITERAL, expected, r, 4))
        return 0;
    roo_cache_purge();
    wach_backup_installed = 1;
    return 1;
}

/* Called from the trampoline with the game's r4 (source) and r5
 * (destination, unchanged so it arrives as the second argument). Returns the pointer the
 * decoder should read from. Lengths are compared first so the hash only
 * runs for sections that could be ours. */
const roo_u8 *wach_select_section(const roo_u8 *source, roo_u8 *destination)
{
    roo_u32 length = be24(source), i, hash = 0;
    int hashed = 0;
    wach_hook_calls++;
    wach_last_source = (roo_u32)source;
    wach_last_length = length;
    if (!weather_tried)
        wach_install_weather();
    apply_glyphs();
    if (wach_glyph_block_count && length == wach_font_trigger_length) {
        hash = fnv1a(source + 3, length);
        hashed = 1;
        if (hash == wach_font_trigger_fnv)
            font_destination = destination;
    }
    apply_sides(source, length, &hash, &hashed);
    for (i = 0; i < wach_section_count; i++) {
        const struct wach_section *s = &wach_sections[i];
        if (s->original_length != length)
            continue;
        if (!hashed) {
            hash = fnv1a(source + 3, length);
            hashed = 1;
        }
        wach_last_fnv = hash;
        if (s->original_fnv == hash) {
            roo_u32 slot = wach_log_next++ % WACH_LOG_SIZE;
            wach_log[slot][0] = (roo_u32)destination;
            wach_log[slot][1] = length;
            wach_log[slot][2] = i;
            wach_hook_hits++;
            return s->data;
        }
    }
    return source;
}

/* Replace the decoder's first six pushes with a jump to the trampoline.
 * mov.l @(disp,pc),r0 at 0x060343a0 loads the literal at 0x060343a8. */
int wach_install_hook(void)
{
    static const roo_u8 expected[12] = {0x2f, 0x86, 0x2f, 0x96, 0x2f, 0xa6,
                                        0x2f, 0xb6, 0x2f, 0xc6, 0x2f, 0xd6};
    roo_u8 replacement[12];
    roo_u32 target = (roo_u32)wach_decoder_entry;
    replacement[0] = 0xd0; replacement[1] = 0x01;   /* mov.l @(4,pc),r0 */
    replacement[2] = 0x40; replacement[3] = 0x2b;   /* jmp @r0 */
    replacement[4] = 0x00; replacement[5] = 0x09;   /* nop (delay slot) */
    replacement[6] = 0x00; replacement[7] = 0x09;   /* nop (never reached) */
    replacement[8] = (roo_u8)(target >> 24);
    replacement[9] = (roo_u8)(target >> 16);
    replacement[10] = (roo_u8)(target >> 8);
    replacement[11] = (roo_u8)target;
    if (!roo_patch_bytes((volatile void *)DECODER, expected, replacement, 12))
        return 0;
    wach_hook_installed = 1;
    return 1;
}
