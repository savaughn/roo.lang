#include "roo.h"
#include "subtitles.h"

#define CALLBACK_LITERAL 0x06043788u
#define ORIGINAL_CALLBACK 0x06042480u
#define SMALL_CALLBACK_LITERAL 0x0604326cu
#define ORIGINAL_SMALL_CALLBACK 0x060423ccu
#define SMALL_WIDTH 192u
#define ORIGINAL_DMA0_HANDLER 0x0601725au
#define DMA0_HANDLER_LITERAL 0x06017948u
#define FRT_TCR 0xfffffe16u
#define EVA_REGION_END 0x06088000u /* end of the 32 KB the game never writes: HOT + SAVE */

/* Cartridge-resident data and the hot image, generated or defined at build time. */
extern const struct eva_movie eva_movies[];
extern const unsigned eva_movie_count;
extern const unsigned eva_large_count; /* leading 320-wide entries; the rest are 192-wide, sorted by header_key */
extern const unsigned eva_idle_polls;
extern const unsigned char eva_subtitle_bytes[];
extern const unsigned eva_subtitle_length;
extern const unsigned char eva_hot_image[];
extern const unsigned eva_hot_image_size;  /* loaded bytes: text, rodata, data */
extern const unsigned eva_hot_text_bytes;  /* text + rodata, the checksummed part */
extern const unsigned eva_hot_entry_movie, eva_hot_entry_small, eva_hot_entry_dma0;
extern const unsigned eva_hot_addr_cfg, eva_hot_addr_tcr, eva_hot_addr_sum, eva_hot_end;

static unsigned be32(const unsigned char *p)
{
    return ((unsigned)p[0] << 24) | ((unsigned)p[1] << 16) | ((unsigned)p[2] << 8) | p[3];
}

static roo_u32 read_word(roo_u32 address)
{
    return *(const volatile roo_u32 *)address;
}

static int matches(roo_u32 address, const roo_u16 *expected, roo_size count)
{
    const volatile roo_u16 *actual = (const volatile roo_u16 *)address;
    roo_size i;

    for (i = 0; i < count; ++i) {
        if (actual[i] != expected[i])
            return 0;
    }
    return 1;
}

#define COUNT(values) (sizeof(values) / sizeof((values)[0]))

int eva_install(void)
{
    static const roo_u16 small_register_call[] = {0xd432, 0xd114, 0x410b, 0x0009};
    static const roo_u16 small_transfer[] = {
        0xda1c, 0xd91c, 0xe800, 0x9c2f, 0x9d2f, 0x9b2f, 0x66c3, 0x65a3,
        0xd31a, 0x430b, 0x6493, 0x3acc, 0x7801, 0x38b6, 0x8ff6, 0x39dc,
        0xd213, 0xe100, 0x2210,
    };
    static const roo_u16 small_geometry[] = {
        0x0300, 0x0800, 0x008f, 0x0607, 0x9924, 0x060a, 0x5000,
        0x25e0, 0x0000, 0x0601, 0x0650,
    };
    static const roo_u16 register_call[] = {0xd42b, 0xd12c, 0x410b, 0x0009};
    static const roo_u16 callback_entry[] = {
        0x2f86, 0x2f96, 0x2fa6, 0x2fb6, 0x2fc6, 0x2fe6, 0x4f22, 0x7ff4
    };
    static const roo_u16 fresh_gate[] = {
        0xd239, 0x6120, 0x601c, 0x8801, 0x8d02, 0xe100, 0xa09f, 0x200b, 0x2210
    };
    static const roo_u16 dma_loop[] = {
        0xd435, 0xd536, 0xd636, 0x9760, 0x9360, 0x9260, 0x9160, 0x24b2,
        0x25a2, 0x2672, 0x3b3c, 0x7801, 0x3817, 0x8ff8, 0x3a2c
    };
    static const roo_u16 dma_config[] = {
        0x0101, 0x0500, 0x0800, 0x00af, 0x0000, 0x0607, 0x2a58,
        0x25fe, 0x0000, 0x25fe, 0x0004, 0x25fe, 0x0010
    };
    /* SCU DMA0-end (vector 0x4B) registration: the game installs 0x06017248 and
     * then 0x0601725a for vector 75 through the BIOS pointer at 0x06000300
     * (calls at 0x06017590 and 0x06017598, pool words 0x06017944 and
     * 0x06017948). The second wins; patch its pool word. */
    static const roo_u16 irq_register[] = {
        0xd5ec, 0x400b, 0xe44b, 0x60f2, 0xd5eb, 0x400b, 0xe44b
    };
    static const roo_u16 irq_handler[] = {
        0x2f06, 0xd0b9, 0x4f13, 0x401e, 0xe001, 0xcf06, 0x4f17, 0x000b, 0x60f6
    };
    roo_u32 irq_expected = ORIGINAL_DMA0_HANDLER;
    roo_u32 irq_replacement = eva_hot_entry_dma0;
    roo_u32 expected = ORIGINAL_CALLBACK;
    roo_u32 replacement = eva_hot_entry_movie;
    roo_u32 small_expected = ORIGINAL_SMALL_CALLBACK;
    roo_u32 small_replacement = eva_hot_entry_small;
    unsigned i, has_small = 0;

    /* Cue-table validation, linear in the row count. build.py writes each movie's rows as one
     * contiguous block sorted by start, so the blocks must tile the table exactly and each row
     * must carry its movie's cue, a non-empty range starting at or after the previous row's end,
     * and a printable NUL-terminated text of at most two lines. (The shared
     * subtitle_table_init compares every row pair: about 780,000 cartridge-read pair checks
     * at boot for 1,249 rows.) */
    {
        const unsigned char *table = eva_subtitle_bytes;
        unsigned rows, next = 0;
        if (eva_subtitle_length < 4u) return 0;
        if (eva_large_count > eva_movie_count) return 0;
        rows = be32(table);
        if (rows > (eva_subtitle_length - 4u) / 76u || 4u + rows * 76u != eva_subtitle_length)
            return 0;
        for (i = 0; i < eva_movie_count; ++i) {
            unsigned n, previous_end = 0;
            /* movie order the hot lookup relies on: 320-wide entries first, then the
             * 192-wide ones in non-decreasing header_key order */
            if (i < eva_large_count ? eva_movies[i].width == SMALL_WIDTH
                                    : eva_movies[i].width != SMALL_WIDTH) return 0;
            if (i > eva_large_count && eva_movies[i].header_key < eva_movies[i - 1].header_key)
                return 0;
            if (eva_movies[i].width == SMALL_WIDTH) has_small = 1;
            if (!eva_movies[i].cue || !eva_movies[i].row_count ||
                eva_movies[i].first_row != next || eva_movies[i].row_count > rows - next)
                return 0;
            for (n = 0; n < eva_movies[i].row_count; ++n) {
                const unsigned char *r = table + 4u + (next + n) * 76u;
                unsigned start = be32(r + 4), end = be32(r + 8), k, lines = 1;
                if (be32(r) != eva_movies[i].cue || end <= start || start < previous_end)
                    return 0;
                previous_end = end;
                for (k = 0; k < 64u && r[12u + k]; ++k) {
                    if (r[12u + k] < 32u || r[12u + k] > 126u) return 0;
                    if (r[12u + k] == '|' && ++lines > 2u) return 0;
                }
                if (k == 64u) return 0;
            }
            next += eva_movies[i].row_count;
        }
        if (next != rows) return 0;
    }

    if (!matches(0x060436d8u, register_call, COUNT(register_call)) ||
        !matches(ORIGINAL_CALLBACK, callback_entry, COUNT(callback_entry)) ||
        !matches(0x060424c4u, fresh_gate, COUNT(fresh_gate)) ||
        !matches(0x060425f4u, dma_loop, COUNT(dma_loop)) ||
        !matches(0x060426beu, dma_config, COUNT(dma_config)) ||
        !matches(0x06017590u + 2u * 0, irq_register, COUNT(irq_register)) ||
        !matches(ORIGINAL_DMA0_HANDLER, irq_handler, COUNT(irq_handler)) ||
        read_word(DMA0_HANDLER_LITERAL) != irq_expected)
        return 0;
    if (has_small &&
        (!matches(0x060431a0u, small_register_call, COUNT(small_register_call)) ||
         !matches(0x060423eau, small_transfer, COUNT(small_transfer)) ||
         !matches(0x06042452u, small_geometry, COUNT(small_geometry)) ||
         read_word(SMALL_CALLBACK_LITERAL) != small_expected))
        return 0;

    if (eva_hot_image_size > EVA_HOT_SIZE || eva_hot_end > EVA_SAVE_BASE ||
        eva_hot_text_bytes > eva_hot_image_size || (eva_hot_text_bytes & 3u) ||
        eva_hot_image_size & 3u)
        return 0;
    {   /* Zero the whole 32 KB (HOT + SAVE), copy the hot image, read it back, fill the
         * configuration the hot code reads, checksum the code. */
        volatile roo_u32 *z = (volatile roo_u32 *)EVA_HOT_BASE;
        volatile roo_u32 *dst = (volatile roo_u32 *)EVA_HOT_BASE;
        const roo_u32 *src = (const roo_u32 *)eva_hot_image;
        volatile struct eva_hot_config *cfg = (volatile struct eva_hot_config *)eva_hot_addr_cfg;
        unsigned sum = 0;

        for (i = 0; i < (EVA_REGION_END - EVA_HOT_BASE) / 4u; ++i) z[i] = 0;
        for (i = 0; i < eva_hot_image_size / 4u; ++i) dst[i] = src[i];
        for (i = 0; i < eva_hot_image_size / 4u; ++i)
            if (dst[i] != src[i]) return 0;
        for (i = 0; i < eva_hot_text_bytes / 4u; ++i)
            sum = ((sum << 5) | (sum >> 27)) ^ dst[i];
        cfg->movies = eva_movies;
        cfg->movie_count = eva_movie_count;
        cfg->large_count = eva_large_count;
        cfg->rows = eva_subtitle_bytes;
        cfg->rows_length = eva_subtitle_length;
        cfg->idle_polls = eva_idle_polls;
        *(volatile roo_u32 *)eva_hot_addr_sum = sum;
        /* read only; never written */
        *(volatile roo_u32 *)eva_hot_addr_tcr = *(const volatile roo_u8 *)FRT_TCR;
        roo_cache_purge(); /* the copied code is executed through the cache */
    }
    /* SDK startup purges the SH-2 cache after roo_main returns. roo_main runs
     * from the game's entry trampoline, before 0x0605c96c registers handlers,
     * so patching the pool word is enough. */
    if (!roo_patch_bytes((volatile void *)DMA0_HANDLER_LITERAL, &irq_expected,
                         &irq_replacement, sizeof(irq_replacement)))
        return 0;
    if (!roo_patch_bytes((volatile void *)CALLBACK_LITERAL, &expected,
                         &replacement, sizeof(replacement)))
        return 0;
    return !has_small || roo_patch_bytes((volatile void *)SMALL_CALLBACK_LITERAL,
                                         &small_expected, &small_replacement,
                                         sizeof(small_replacement));
}
