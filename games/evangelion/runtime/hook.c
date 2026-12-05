#include "roo.h"
#include "caption.h"
/* Diagnostic build only (caption.c is linked into the hot image only without --subtitles). */
extern void eva_caption_frame(volatile unsigned int *, unsigned, unsigned, unsigned) __attribute__((weak));
#include "subtitles.h"

/* Everything in this file, subtitles.c, movie_hook.S (and telemetry.c / caption.c when built)
 * is linked at EVA_HOT_BASE by build.py and copied there by eva_install (install.c). It holds
 * no cartridge address: the cartridge inputs arrive through eva_cfg. */
struct eva_hot_config eva_cfg;
volatile roo_u32 eva_hot_corrupt;  /* identity-change checksum mismatches of the hot code */
volatile roo_u32 eva_hot_sum;      /* checksum of text+rodata, written by eva_install */
extern char eva_hot_text_start[], eva_hot_text_end[];

#define CALLBACK_LITERAL 0x06043788u
#define ORIGINAL_CALLBACK 0x06042480u
#define SMALL_CALLBACK_LITERAL 0x0604326cu
#define ORIGINAL_SMALL_CALLBACK 0x060423ccu
#define HANDLE_SLOT 0x06078898u
#define MOVIE_CONTEXT 0x06079a4cu
#define FRESH_FRAME_FLAG 0x06079924u
#define MOVIE_SOURCE 0x06089000u
#define MOVIE_HEADER 0x00280000u
#define MOVIE_WIDTH 320u
#define MOVIE_HEIGHT 176u
#define SMALL_WIDTH 192u
#define SMALL_HEIGHT 144u
#define SMALL_SOURCE 0x060a5000u
#define CAPTION_START_TICK 1200u
#define CAPTION_END_TICK 3000u
#define ORIGINAL_DMA0_HANDLER 0x0601725au
#define DMA0_HANDLER_LITERAL 0x06017948u
#define SCU_DMA_STATUS 0x25fe007cu
#define SCU_DMA_LEVEL0_BUSY 0x00010030u
#define FRT_FRC_HIGH 0xfffffe12u
#define FRT_FRC_LOW 0xfffffe13u
#define FRT_TCR 0xfffffe16u
#define MOVIE_TICK 0x58u

volatile roo_u32 eva_hook_calls;
volatile roo_u32 eva_fresh_frames;
volatile roo_u32 eva_matching_frames;
volatile roo_u32 eva_drawn_frames;  /* frames painted into the source buffer */
volatile roo_u32 eva_dma_timeouts;  /* idle polls that ran out before the restore */
volatile roo_u32 eva_last_tick;
volatile roo_u32 eva_last_draw_tick;
volatile roo_u32 eva_last_pixel_addr; /* source buffer address of the last paint */
volatile roo_u32 eva_render_count;  /* caption prepares (layout per text change) */
volatile roo_u32 eva_box_rows;      /* rows saved/painted by the last draw */
volatile roo_u32 eva_identity_checks; /* full movie_cue() evaluations */
volatile roo_u32 eva_saved;         /* 0 none, 1 saving/painting, 2 caption painted, 3 restoring */
volatile roo_u32 eva_restore_count; /* restores run after a save */
volatile roo_u32 eva_orphan_restores; /* restores run by frame_before or without a consumed flag */
volatile roo_u32 eva_last_frt_before; /* FRC ticks spent in the last timed before */
volatile roo_u32 eva_last_frt_after;
volatile roo_u32 eva_max_frt;       /* largest single before or after, FRC ticks */
volatile roo_u32 eva_frt_tcr;       /* master FRT TCR read once at install */
static const char diagnostic[] = "ROO.LANG TEST";

volatile roo_u32 eva_irq_calls;      /* SCU DMA0-end handler entries */
volatile roo_u32 eva_irq_restores;   /* restores done by the handler */
volatile roo_u32 eva_irq_idle_misses; /* handler saw a pending restore but level 0 busy */
volatile roo_u32 eva_fast_restores;  /* restores done by frame_after's short poll */
volatile roo_u32 eva_last_frt_irq;   /* FRC ticks of the last handler restore */
volatile roo_u32 eva_max_frt_irq;    /* per movie */
volatile roo_u32 eva_max_frt_before; /* per movie */
volatile roo_u32 eva_max_frt_after;  /* per movie */
volatile roo_u32 eva_frt_total;      /* per movie: sum of before+after+irq FRC deltas */
volatile roo_u32 eva_hook_calls_movie; /* per movie: frame_before calls */
volatile roo_u32 eva_telemetry_gen;  /* bumped by the telemetry module when its text changes */
volatile roo_u32 eva_painted_gen;    /* eva_telemetry_gen the painted layout was prepared from */
/* Telemetry build only (runtime/telemetry.c); undefined weak symbols otherwise. */
extern char eva_telemetry_buffer[] __attribute__((weak));
extern void eva_telemetry_refresh(void) __attribute__((weak));
volatile roo_u32 eva_irq_absent;     /* movies latched off: 2 orphan restores and no interrupt restore yet */
volatile roo_u32 eva_window_busy;   /* non-zero window words seen (frame skipped / movie latched off) */
volatile roo_u32 eva_budget_skip;   /* captions over EVA_SAVE_WORDS, not painted */

/* Original source pixels under the caption boxes, packed region after region,
 * row-major, 32-bit words, at EVA_SAVE_BASE. */
#define eva_save_buffer ((roo_u32 *)EVA_SAVE_BASE)
static unsigned window_off; /* latched for the current movie; cleared by identity change */
static unsigned movie_orphans; /* orphan restores in the current movie */

/* Full scan, once per identity change (never while a save is outstanding). */
static void window_scan(void)
{
    const volatile roo_u32 *p = (const volatile roo_u32 *)EVA_SAVE_BASE;
    unsigned i, busy = 0;
    for (i = 0; i < EVA_SAVE_WORDS; ++i)
        busy |= p[i];
    window_off = busy != 0;
    if (busy) ++eva_window_busy;
}

/* Sparse check of the words about to be used: first, last, every 256th. */
static int window_clear(unsigned words)
{
    const volatile roo_u32 *p = (const volatile roo_u32 *)EVA_SAVE_BASE;
    unsigned i;
    if (p[0] | p[words - 1]) return 0;
    for (i = 256; i < words; i += 256)
        if (p[i]) return 0;
    return 1;
}


/* The save currently applied to the source buffer, if any. */
static struct {
    unsigned *pixels;
    unsigned stride;
    unsigned count, words;
    struct eva_region region[EVA_MAX_LINES];
} saved;

void eva_movie_hook(void);
void eva_small_movie_hook(void);
void eva_dma0_end_hook(void);

static roo_u32 read_word(roo_u32 address)
{
    return *(const volatile roo_u32 *)address;
}

static roo_u8 frame_is_fresh(void)
{
    return *(const volatile roo_u8 *)FRESH_FRAME_FLAG == 1;
}

static struct eva_caption cap;
static const char *prepared_text;
static unsigned prepared_width;
static unsigned prepared_gen;

/* Rolling window of the current movie's row times, copied from the cartridge table. A movie
 * may have any number of rows; the {start, end} of at most EVA_HOT_ROWS of them (consecutive,
 * from window_first) are in work RAM. The text of one row is in row_text. Cartridge reads:
 * the row times when the movie is identified, again when the tick passes the last row of a
 * full window (once per EVA_HOT_ROWS captions), and one row's text when a caption starts. */
struct hot_row { unsigned start, end; };
static struct hot_row hot_rows[EVA_HOT_ROWS];
static char row_text[EVA_ROW_TEXT];
static unsigned text_row;      /* table index + 1 of the row whose text is in row_text; 0 = none */
static unsigned hot_row_count, hot_rows_cue;
static unsigned window_first;  /* table index of hot_rows[0] */
static unsigned movie_end_row; /* table index one past the movie's last row */
volatile roo_u32 eva_row_overflow; /* movies whose row range lies outside the cue table (no captions) */
volatile roo_u32 eva_window_reloads; /* mid-movie window reloads (not counting the identification load) */

/* Cartridge read: load the times of up to EVA_HOT_ROWS rows starting at the first row in
 * [first, end) whose end is after the tick. Rows are sorted and non-overlapping, so the ends
 * are sorted too and a binary search finds it (about log2(rows) probes of one word). The table
 * layout is subtitle_core layout 1 (validated by eva_install): count, then
 * {cue, start, end, text[64]}. */
static void load_window(unsigned cue, unsigned first, unsigned end, unsigned tick)
{
    const unsigned char *t = eva_cfg.rows;
    unsigned lo = first, hi = end;

    hot_row_count = 0;
    hot_rows_cue = cue;
    prepared_text = 0;
    window_first = end;
    if (!t) return;
    if (4u + *(const unsigned *)t * 76u > eva_cfg.rows_length ||
        end > *(const unsigned *)t) {
        ++eva_row_overflow;
        return;
    }
    while (lo < hi) {
        unsigned mid = (lo + hi) >> 1;
        if (((const unsigned *)(t + 4u + mid * 76u))[2] > tick) hi = mid;
        else lo = mid + 1;
    }
    window_first = lo;
    for (; lo < end && hot_row_count < EVA_HOT_ROWS; ++lo) {
        const unsigned *row = (const unsigned *)(t + 4u + lo * 76u);
        struct hot_row *h = &hot_rows[hot_row_count];
        if (row[0] != cue) { /* table disagrees with the movie list: stop, show nothing more */
            ++eva_row_overflow;
            window_first = end;
            hot_row_count = 0;
            return;
        }
        h->start = row[1];
        h->end = row[2];
        ++hot_row_count;
    }
}

/* Checksum of the hot code and rodata; same function as eva_install's (hot.h shape). */
static unsigned hot_checksum(void)
{
    const volatile roo_u32 *p = (const volatile roo_u32 *)eva_hot_text_start;
    const volatile roo_u32 *end = (const volatile roo_u32 *)eva_hot_text_end;
    unsigned sum = 0;
    for (; p < end; ++p)
        sum = ((sum << 5) | (sum >> 27)) ^ *p;
    return sum;
}

static unsigned ident_first, ident_count; /* rows of the movie movie_cue() just matched */

/* Full validation and identification. Hashes the FILM header for 192-wide
 * clips, so it must run only when the cheap identity below changes. */
static unsigned movie_cue(unsigned width, unsigned height, unsigned source)
{
    roo_u32 handle = read_word(HANDLE_SLOT);
    const volatile roo_u32 *movie = (const volatile roo_u32 *)MOVIE_HEADER;
    unsigned samples, clock, i, key = 2166136261u;

    ++eva_identity_checks;
    ident_first = ident_count = 0;
    if ((handle & 3u) || handle < 0x06000000u || handle >= 0x06100000u)
        return 0;
    if (read_word(handle) != MOVIE_CONTEXT ||
        read_word(MOVIE_CONTEXT + 0x38) != 4 ||
        read_word(MOVIE_CONTEXT + 0x0c) != source ||
        read_word(MOVIE_CONTEXT + 0x10) != width * 4 ||
        read_word(MOVIE_CONTEXT + 0x140) != MOVIE_HEADER)
        return 0;

    if (movie[0] != 0x46494c4du || movie[4] != 0x46445343u ||
        movie[6] != 0x63766964u || movie[7] != height ||
        movie[8] != width || movie[12] != 0x53544142u)
        return 0;
    samples = movie[15];
    clock = movie[14];
    if (!samples || samples > 4096 || movie[1] != 64 + samples * 16)
        return 0;
    if (!eva_cfg.movie_count)
        return width == MOVIE_WIDTH && samples == 450 && clock == 600 &&
               movie[17] == 0x38e4u ? 4013u : 0;
    if (width == SMALL_WIDTH) {
        /* FILM header hash (work RAM), then a binary search of the 192-wide entries, which
         * build.py sorts by header_key: a few cartridge probes instead of a scan of the list. */
        unsigned lo = eva_cfg.large_count, hi = eva_cfg.movie_count;
        for (i = 0; i < 16 + samples * 4; ++i)
            key = (key ^ movie[i]) * 16777619u;
        while (lo < hi) {
            unsigned mid = (lo + hi) >> 1;
            if (eva_cfg.movies[mid].header_key < key) lo = mid + 1;
            else hi = mid;
        }
        i = lo;
        hi = eva_cfg.movie_count;
        while (i < hi && eva_cfg.movies[i].header_key == key &&
               (eva_cfg.movies[i].samples != samples || eva_cfg.movies[i].clock != clock))
            ++i;
        if (i == hi || eva_cfg.movies[i].header_key != key) return 0;
    } else {
        for (i = 0; i < eva_cfg.large_count; ++i)
            if (eva_cfg.movies[i].width == width && eva_cfg.movies[i].samples == samples &&
                eva_cfg.movies[i].clock == clock) break;
        if (i == eva_cfg.large_count) return 0;
    }
    ident_first = eva_cfg.movies[i].first_row;
    ident_count = eva_cfg.movies[i].row_count;
    return eva_cfg.movies[i].cue;
}

/* Cheap identity: the words movie_cue() validates that can differ between
 * movies (handle, its context pointer, context geometry/source/header
 * pointer) plus FILM header length, clock, sample count and word 17 (first
 * sample descriptor field). Ten reads per fresh frame. A clip with identical
 * words is still told apart by tick regression: native ticks only increase
 * inside a movie and a new movie restarts near zero, so a smaller tick than
 * the previous fresh frame forces full re-identification. */
#define IDENTITY_WORDS 10u
struct movie_cache {
    roo_u32 words[IDENTITY_WORDS];
    roo_u32 last_tick;
    unsigned cue, valid;
    unsigned first_row, row_count; /* the movie's rows in the cue table */
};
static struct movie_cache cache_large, cache_small;

static unsigned cached_cue(struct movie_cache *mc, unsigned width, unsigned height,
                           unsigned source, roo_u32 tick)
{
    const volatile roo_u32 *movie = (const volatile roo_u32 *)MOVIE_HEADER;
    roo_u32 now[IDENTITY_WORDS], handle = read_word(HANDLE_SLOT);
    unsigned i, same = mc->valid && tick >= mc->last_tick;

    if ((handle & 3u) || handle < 0x06000000u || handle >= 0x06100000u) {
        mc->valid = 0;
        return 0;
    }
    now[0] = handle;
    now[1] = read_word(handle);
    now[2] = read_word(MOVIE_CONTEXT + 0x38);
    now[3] = read_word(MOVIE_CONTEXT + 0x0c);
    now[4] = read_word(MOVIE_CONTEXT + 0x10);
    now[5] = read_word(MOVIE_CONTEXT + 0x140);
    now[6] = movie[1];
    now[7] = movie[14];
    now[8] = movie[15];
    now[9] = movie[17];
    for (i = 0; same && i < IDENTITY_WORDS; ++i)
        same = now[i] == mc->words[i];
    mc->last_tick = tick;
    if (same)
        return mc->cue;
    for (i = 0; i < IDENTITY_WORDS; ++i)
        mc->words[i] = now[i];
    mc->cue = movie_cue(width, height, source);
    mc->first_row = ident_first;
    mc->row_count = ident_count;
    hot_rows_cue = 0; /* identity change (also a rewind): reload the window */
    window_scan(); /* new movie: re-evaluate the window */
    if (hot_checksum() != eva_hot_sum) { /* the hot image was modified: latch captions off */
        ++eva_hot_corrupt;
        window_off = 1;
    }
    movie_orphans = 0;
    eva_max_frt_before = 0;
    eva_max_frt_after = 0;
    eva_max_frt_irq = 0;
    eva_frt_total = 0;
    eva_hook_calls_movie = 1; /* this call */
    mc->valid = 1;
    return mc->cue;
}

static const char *frame_caption(const struct movie_cache *mc, unsigned cue, unsigned tick)
{
    unsigned i;
    const char *row = 0;

    if (!eva_cfg.movie_count)
        return cue == 4013 && tick >= CAPTION_START_TICK && tick < CAPTION_END_TICK ? diagnostic : 0;
    if (hot_rows_cue != cue) {
        movie_end_row = mc->first_row + mc->row_count;
        load_window(cue, mc->first_row, movie_end_row, tick);
    } else if (window_first + hot_row_count < movie_end_row &&
               (!hot_row_count || tick >= hot_rows[hot_row_count - 1].end)) {
        /* Past the window and the movie has more rows: roll it forward (rare cartridge read). */
        ++eva_window_reloads;
        load_window(cue, window_first + hot_row_count, movie_end_row, tick);
    }
    for (i = 0; i < hot_row_count; ++i)
        if (tick >= hot_rows[i].start && tick < hot_rows[i].end) {
            unsigned index = window_first + i, k;
            if (text_row != index + 1u) { /* a caption starts: one cartridge read of its text */
                const char *from = (const char *)(eva_cfg.rows + 4u + index * 76u + 12u);
                for (k = 0; k < EVA_ROW_TEXT - 1u && from[k]; ++k)
                    row_text[k] = from[k];
                row_text[k] = 0;
                text_row = index + 1u;
                prepared_text = 0;
            }
            row = row_text;
            break;
        }
    /* Telemetry build: the caption windows are unchanged, the text is the live counter readout. */
    if (row && eva_telemetry_buffer && eva_telemetry_buffer[0])
        return eva_telemetry_buffer;
    return row;
}

static unsigned frt_now(void)
{
    unsigned high = *(const volatile roo_u8 *)FRT_FRC_HIGH;
    unsigned low = *(const volatile roo_u8 *)FRT_FRC_LOW;
    return (high << 8) | low;
}

/* FRC deltas are taken modulo 2^16, so a wrap is harmless. The game's VBlank
 * handler has an FRT delay loop and may reset FRC; a reset landing inside a
 * measured hook would corrupt that one delta (see hook.md). */
static unsigned frt_record(volatile roo_u32 *last, unsigned start)
{
    unsigned delta = (frt_now() - start) & 0xffffu;
    *last = delta;
    if (delta > eva_max_frt) eva_max_frt = delta;
    eva_frt_total += delta;
    return delta;
}

#define BARRIER() __asm__ volatile("" ::: "memory")

/* Put the saved pixels back. Idempotent; a no-op without an outstanding save. */
static void restore_source(void)
{
    if (eva_saved != 2)
        return;
    eva_saved = 3;
    BARRIER();
    eva_restore_regions(saved.region, saved.count, saved.pixels, saved.stride, eva_save_buffer);
    {   /* back to the all-zero invariant: clear exactly the words used */
        volatile roo_u32 *z = (volatile roo_u32 *)EVA_SAVE_BASE;
        unsigned k;
        for (k = 0; k < saved.words; ++k) z[k] = 0;
    }
    BARRIER();
    ++eva_restore_count;
    eva_saved = 0;
}

/* A restore can be requested by frame_after (fast path), by the DMA0-end
 * handler that can nest inside either, and by frame_before as a last resort.
 * Exactly one may run it. The lock is a flag tested and set with interrupts
 * masked (single CPU); tas.b would issue locked bus cycles to cartridge-memory
 * .bss, which this hook avoids after the 2026-11-07 hang. */
static volatile unsigned restore_lock;
static volatile unsigned restore_pending; /* set by frame_after once the frame is consumed */

/* One asm block: ldc to SR also restores the T bit, which the compiler may be
 * holding across a separate restore, so test-and-set runs entirely inside it. */
static int lock_try(void)
{
    unsigned got, sr, tmp;

    __asm__ volatile("stc sr,%1\n\t"
                     "mov %1,%2\n\t"
                     "or #0xf0,%2\n\t"
                     "ldc %2,sr\n\t"
                     "mov.l @%3,%0\n\t"
                     "tst %0,%0\n\t"
                     "movt %0\n\t"
                     "tst %0,%0\n\t"
                     "bt 1f\n\t"
                     "mov #1,%2\n\t"
                     "mov.l %2,@%3\n"
                     "1:\n\t"
                     "ldc %1,sr"
                     : "=&r"(got), "=&r"(sr), "=&z"(tmp)
                     : "r"(&restore_lock)
                     : "memory", "cc");
    return got;
}

/* Returns 1 if this call performed the restore. */
static int try_restore(void)
{
    int did = 0;

    if (!lock_try())
        return 0;
    if (eva_saved == 2) {
        restore_source();
        did = 1;
    }
    restore_pending = 0;
    restore_lock = 0;
    return did;
}

/* Called from movie_hook.S on every SCU DMA0-end interrupt (up to 176 per
 * fresh movie frame), before the game's own handler runs. Fast exit unless a
 * restore is pending. Must not touch SCU registers other than reading DSTA. */
void eva_dma0_irq(void)
{
    if (!restore_pending)   /* fast exit: one cached read, no stores to cartridge .bss */
        return;
    ++eva_irq_calls;        /* counts entries while a restore is pending */
    if (read_word(SCU_DMA_STATUS) & SCU_DMA_LEVEL0_BUSY) {
        ++eva_irq_idle_misses;
        return;
    }
    {
        unsigned start = frt_now();
        if (try_restore()) {
            unsigned delta;
            ++eva_irq_restores;
            delta = (frt_now() - start) & 0xffffu;
            eva_last_frt_irq = delta;
            if (delta > eva_max_frt_irq) eva_max_frt_irq = delta;
            eva_frt_total += delta;
        }
    }
}

static roo_u32 frame_before(struct movie_cache *mc, unsigned width, unsigned height,
                            unsigned source)
{
    roo_u32 cue, tick;
    const char *text;
    unsigned i;

    ++eva_hook_calls;
    ++eva_hook_calls_movie;
    if (eva_saved) { /* should not happen: the handler or frame_after restores first */
        ++eva_orphan_restores;
        try_restore();
        /* No interrupt restore has ever happened and this is the second orphan
         * in this movie: the interrupt is not coming (or not early enough). The
         * decoder may already have decoded over caption pixels, so stop
         * painting for this movie. */
        if (++movie_orphans >= 2 && eva_irq_restores == 0 && !window_off) {
            ++eva_irq_absent;
            window_off = 1;
        }
        if (eva_saved) /* a restore is in progress below us: do not touch the window */
            return 0;
    }
    if (!frame_is_fresh())
        return 0;
    ++eva_fresh_frames;
    tick = read_word(MOVIE_CONTEXT + MOVIE_TICK);
    cue = cached_cue(mc, width, height, source, tick);
    if (!cue)
        return 0;
    ++eva_matching_frames;
    eva_last_tick = tick;
    text = frame_caption(mc, cue, tick);
    if (!text)
        return 0;

    /* Layout once per text change. */
    if (text != prepared_text || width != prepared_width || eva_telemetry_gen != prepared_gen) {
        if (!eva_cfg.movie_count) {
            cap.count = 1;
            cap.region[0].row = height - EVA_CAPTION_HEIGHT - EVA_CAPTION_BOTTOM_MARGIN;
            cap.region[0].x = (width - EVA_CAPTION_WIDTH) / 2u;
            cap.region[0].count = EVA_CAPTION_WIDTH;
            cap.region[0].rows = EVA_CAPTION_HEIGHT;
        } else {
            eva_prepare_caption(&cap, text, width, height);
        }
        prepared_text = text;
        prepared_width = width;
        prepared_gen = eva_telemetry_gen;
        eva_painted_gen = prepared_gen;
        ++eva_render_count;
    }
    if (!cap.count)
        return 0;
    {
        unsigned words = 0;
        for (i = 0; i < cap.count; ++i)
            words += cap.region[i].rows * cap.region[i].count;
        if (words > EVA_SAVE_WORDS) {
            ++eva_budget_skip;
            return 0;
        }
        if (window_off)
            return 0;
        if (!window_clear(words)) { /* something wrote our window: latch off for this movie */
            ++eva_window_busy;
            window_off = 1;
            return 0;
        }
        saved.words = words;
    }

    /* Save the original pixels, then paint straight into the decoder's source
     * buffer in work RAM. The native callback transfers it unchanged. */
    saved.pixels = (unsigned *)source;
    saved.stride = width;
    saved.count = cap.count;
    eva_box_rows = 0;
    for (i = 0; i < cap.count; ++i) {
        saved.region[i] = cap.region[i];
        eva_box_rows += cap.region[i].rows;
    }
    eva_last_draw_tick = tick;
    eva_last_pixel_addr = source;
    eva_saved = 1;
    BARRIER();
    eva_save_regions(saved.region, saved.count, saved.pixels, saved.stride, eva_save_buffer);
    if (!eva_cfg.movie_count)
        eva_caption_frame((volatile unsigned *)source, width * 4u, width, height);
    else
        eva_paint_caption(&cap, saved.pixels, width);
    BARRIER();
    ++eva_drawn_frames;
    eva_saved = 2;
    return 1;
}

/* Runs after the native callback, which clears the fresh flag and kicks 176 row
 * transfers on SCU level 0, the caption rows last. Wait (bounded) for level 0
 * to go idle so the SCU has read the caption rows, then restore the decoder's
 * reference pixels. The restore runs on timeout too: a torn caption is better
 * than a corrupted reference frame that persists until the next keyframe. */
static void frame_after(void)
{
    unsigned polls;

    if (eva_saved != 2)
        return;
    if (frame_is_fresh()) {
        /* The game did not consume the frame: no transfer was started. */
        ++eva_orphan_restores;
        try_restore();
        return;
    }
    /* The native transfers are still running on hardware (milliseconds): do
     * not wait for them inside the interrupt. Request the restore from the
     * DMA0-end handler first, then try a short poll so an already idle SCU
     * (the emulator) restores here. */
    restore_pending = 1;
    BARRIER();
    for (polls = 0; polls < eva_cfg.idle_polls; ++polls)
        if (!(read_word(SCU_DMA_STATUS) & SCU_DMA_LEVEL0_BUSY)) {
            if (try_restore())
                ++eva_fast_restores;
            return;
        }
    if (eva_cfg.idle_polls && eva_saved == 2)
        ++eva_dma_timeouts; /* poll ran out: deferred to the interrupt */
}

static roo_u32 timed_before(struct movie_cache *mc, unsigned width, unsigned height,
                            unsigned source)
{
    unsigned start, delta;
    roo_u32 fresh = eva_fresh_frames, token;

    /* Telemetry text is formatted before the FRT start stamp, so it is not
     * part of the measured before window. */
    if (eva_telemetry_refresh)
        eva_telemetry_refresh();
    start = frt_now();
    token = frame_before(mc, width, height, source);
    if (eva_fresh_frames != fresh) {
        delta = frt_record(&eva_last_frt_before, start);
        if (delta > eva_max_frt_before) eva_max_frt_before = delta;
    }
    return token;
}

static void timed_after(void)
{
    unsigned start = frt_now(), active = eva_saved;

    frame_after();
    if (active) {
        unsigned delta = frt_record(&eva_last_frt_after, start);
        if (delta > eva_max_frt_after) eva_max_frt_after = delta;
    }
}

roo_u32 eva_frame_before(void)
{
    return timed_before(&cache_large, MOVIE_WIDTH, MOVIE_HEIGHT, MOVIE_SOURCE);
}
roo_u32 eva_small_before(void)
{
    return timed_before(&cache_small, SMALL_WIDTH, SMALL_HEIGHT, SMALL_SOURCE);
}

void eva_frame_after(roo_u32 token) { (void)token; timed_after(); }
void eva_small_after(roo_u32 token) { (void)token; timed_after(); }
