#include "roo.h"
#include "caption.h"
#include "subtitles.h"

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
/* Save window in high work RAM (see hook.md): 32 KB at 0x06080000, used only
 * inside one callback. Invariant: all zero whenever the hook is not inside a
 * callback. 0x06088000 is a movie-owned buffer and is never touched. */
#define EVA_SAVE_BASE 0x06080000u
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
static struct subtitle_table captions;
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

static struct eva_caption cap;
static const char *prepared_text;
static unsigned prepared_width;
static unsigned prepared_gen;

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

/* --noop test build: build.py encodes it as eva_idle_polls == 0xffffffff (the data layout is
 * identical to a normal build). Hooks stay installed; before returns 0 after counting the call,
 * after and the DMA0-end handler return at once: no FRT, window or SCU access. */
#define EVA_NOOP (eva_idle_polls >= 0xc0000000u)
/* --cartread KB experiment (a no-op build plus cartridge-bus reads): eva_idle_polls is
 * 0xc0000000 | words; plain --noop is 0xffffffff (no reads). On each fresh frame the hook reads
 * `words` 32-bit words of the BLOB's own image through the uncached mirror (0x22800000), wrapping
 * inside the first 16 KB, and stores the sum once to eva_cartread_sum. */
volatile roo_u32 eva_cartread_sum;
static void cart_read(void)
{
    unsigned words = eva_idle_polls == 0xffffffffu ? 0 : eva_idle_polls & 0x3fffffffu;
    unsigned i, sum = 0, at = 0;
    const volatile roo_u32 *image = (const volatile roo_u32 *)0x22800000u;

    for (i = 0; i < words; ++i) {
        sum += image[at];
        at = (at + 1) & 4095u;
    }
    eva_cartread_sum = sum;
}

static roo_u32 read_word(roo_u32 address)
{
    return *(const volatile roo_u32 *)address;
}

static roo_u8 frame_is_fresh(void)
{
    return *(const volatile roo_u8 *)FRESH_FRAME_FLAG == 1;
}

/* Full validation and identification. Hashes the FILM header for 192-wide
 * clips, so it must run only when the cheap identity below changes. */
static unsigned movie_cue(unsigned width, unsigned height, unsigned source)
{
    roo_u32 handle = read_word(HANDLE_SLOT);
    const volatile roo_u32 *movie = (const volatile roo_u32 *)MOVIE_HEADER;
    unsigned samples, clock, i, key = 2166136261u;

    ++eva_identity_checks;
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
    if (!eva_movie_count)
        return width == MOVIE_WIDTH && samples == 450 && clock == 600 &&
               movie[17] == 0x38e4u ? 4013u : 0;
    if (width == SMALL_WIDTH) {
        /* Compute only when the catalog has an authored candidate. */
        for (i = 0; i < eva_movie_count; ++i)
            if (eva_movies[i].width == width && eva_movies[i].samples == samples &&
                eva_movies[i].clock == clock) break;
        if (i == eva_movie_count) return 0;
        for (i = 0; i < 16 + samples * 4; ++i)
            key = (key ^ movie[i]) * 16777619u;
    }
    for (i = 0; i < eva_movie_count; ++i)
        if (eva_movies[i].width == width && eva_movies[i].samples == samples &&
            eva_movies[i].clock == clock &&
            (width != SMALL_WIDTH || eva_movies[i].header_key == key))
            return eva_movies[i].cue;
    return 0;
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
    window_scan(); /* new movie: re-evaluate the window */
    movie_orphans = 0;
    eva_max_frt_before = 0;
    eva_max_frt_after = 0;
    eva_max_frt_irq = 0;
    eva_frt_total = 0;
    eva_hook_calls_movie = 1; /* this call */
    mc->valid = 1;
    return mc->cue;
}

static const char *frame_caption(unsigned cue, unsigned tick)
{
    if (!eva_movie_count)
        return cue == 4013 && tick >= CAPTION_START_TICK && tick < CAPTION_END_TICK ? diagnostic : 0;
    {
        const char *row = subtitle_row(&captions, cue, tick);
        /* Telemetry build: the caption windows are unchanged, the text is the
         * live counter readout. */
        if (row && eva_telemetry_buffer && eva_telemetry_buffer[0])
            return eva_telemetry_buffer;
        return row;
    }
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
    if (EVA_NOOP)
        return;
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
    text = frame_caption(cue, tick);
    if (!text)
        return 0;

    /* Layout once per text change. */
    if (text != prepared_text || width != prepared_width || eva_telemetry_gen != prepared_gen) {
        if (!eva_movie_count) {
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
    if (!eva_movie_count)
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
    for (polls = 0; polls < eva_idle_polls; ++polls)
        if (!(read_word(SCU_DMA_STATUS) & SCU_DMA_LEVEL0_BUSY)) {
            if (try_restore())
                ++eva_fast_restores;
            return;
        }
    if (eva_idle_polls && eva_saved == 2)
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
    if (EVA_NOOP) { ++eva_hook_calls; if (frame_is_fresh()) cart_read(); return 0; }
    return timed_before(&cache_large, MOVIE_WIDTH, MOVIE_HEIGHT, MOVIE_SOURCE);
}
roo_u32 eva_small_before(void)
{
    if (EVA_NOOP) { ++eva_hook_calls; if (frame_is_fresh()) cart_read(); return 0; }
    return timed_before(&cache_small, SMALL_WIDTH, SMALL_HEIGHT, SMALL_SOURCE);
}

void eva_frame_after(roo_u32 token) { (void)token; if (EVA_NOOP) return; timed_after(); }
void eva_small_after(roo_u32 token) { (void)token; if (EVA_NOOP) return; timed_after(); }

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
    roo_u32 irq_replacement = (roo_u32)eva_dma0_end_hook;
    roo_u32 expected = ORIGINAL_CALLBACK;
    roo_u32 replacement = (roo_u32)eva_movie_hook;
    roo_u32 small_expected = ORIGINAL_SMALL_CALLBACK;
    roo_u32 small_replacement = (roo_u32)eva_small_movie_hook;
    unsigned i, has_small = 0;

    for (i = 0; i < eva_movie_count; ++i)
        if (eva_movies[i].width == SMALL_WIDTH) has_small = 1;

    if (!subtitle_table_init(&captions, eva_subtitle_bytes, eva_subtitle_length,
                             0, eva_subtitle_length, 1) ||
        !matches(0x060436d8u, register_call, COUNT(register_call)) ||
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

    eva_frt_tcr = *(const volatile roo_u8 *)FRT_TCR; /* read only; never written */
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
