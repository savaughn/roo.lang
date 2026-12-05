/* Run-time movie captions for the Black/Matrix physical-disc pack (T-20115G V1.001).
 *
 * The movie player decodes each TrueMotion frame straight into a 16-bit VDP2 bitmap, 512 pixels a
 * row, alternating between VRAM 0x25e00000 and 0x25e40000. 0x06039020 decodes one frame:
 *
 *   bsr 0x0603919e   wait until the last flip has happened (flag 0x0607a71c == 0), return the back
 *                    buffer (0x0607a714);
 *   ...decode into it...
 *   bsr 0x060391ac   on success, set the flag; the vertical-blank routine 0x0603850a then shows the
 *                    buffer and makes the other one the back buffer.
 *
 * Nothing else calls the two leaves. disc_entry.c turns each into a jump to disc_movie_hook.S, which
 * calls bm_movie_before() and bm_movie_after() here. After a decode the caption for that frame is
 * painted into the back buffer, the pixels under it saved first; before the next decode into the
 * same buffer they are put back, so the decoder always works on its own picture (TrueMotion frames
 * are deltas). A saved caption is put back only while the buffer still shows it (one opaque pixel
 * of every span is compared), so a buffer that was cleared or redrawn in between is left alone.
 *
 * 0x0608697c is the index of the video chunk being decoded and 0x06086954 the movie number (the slot
 * of its name at 0x0607a838). The caption tables come from movie_captions.py (bm_movie_captions). */
#include "roo.h"

#define FLIP_PENDING_CELL 0x0607a71cu
#define BACK_BUFFER_CELL 0x0607a714u
#define MOVIE_INDEX_CELL 0x06086954u
#define MOVIE_FRAME_CELL 0x0608697cu
#define STREAM_WIDTH_CELL 0x060869b8u
#define STREAM_HEIGHT_CELL 0x060869bcu
#define VRAM_A 0x25e00000u
#define VRAM_B 0x25e40000u
#define ROW_PIXELS 512u
#define FRAME_WIDTH 288u
#define CAPTION_MAGIC 0x424d4d43u     /* BMMC */
#define MAX_PIXELS 8192u

struct bm_movie_header { roo_u32 magic, version, clips, largest; };
struct bm_movie_clip { roo_u16 movie, height, cues, pad; roo_u32 offset; };
struct bm_movie_cue { roo_u16 first, end; roo_u32 caption; };

extern const roo_u8 bm_movie_captions[];

/* painted frames, captions put back, captions dropped (buffer changed), fixed on the shown buffer */
volatile roo_u32 bm_movie_stats[5] = {0x424d4d53u, 0, 0, 0, 0};

static const roo_u8 *painted[2] = {(const roo_u8 *)1, (const roo_u8 *)1};  /* reset by bm_movie_reset */
static roo_u16 saved[2][MAX_PIXELS];

static roo_u16 grey(roo_u32 level)
{
    return (roo_u16)(0x8000u | (level * 0x0421u));
}

static const roo_u8 *lookup(void)
{
    const struct bm_movie_header *header = (const struct bm_movie_header *)bm_movie_captions;
    const struct bm_movie_clip *clip = (const struct bm_movie_clip *)(header + 1);
    const roo_u32 movie = *(volatile roo_u32 *)MOVIE_INDEX_CELL;
    const roo_u32 frame = *(volatile roo_u32 *)MOVIE_FRAME_CELL;
    for (roo_u32 i = header->clips; i; --i, ++clip) {
        if (clip->movie != movie)
            continue;
        if (*(volatile roo_u32 *)STREAM_WIDTH_CELL != FRAME_WIDTH
                || *(volatile roo_u32 *)STREAM_HEIGHT_CELL != clip->height)
            return 0;
        const struct bm_movie_cue *cue = (const struct bm_movie_cue *)(bm_movie_captions + clip->offset);
        for (roo_u32 n = clip->cues; n; --n, ++cue)
            if (frame >= cue->first && frame < cue->end)
                return bm_movie_captions + cue->caption;
        return 0;
    }
    return 0;
}

static void paint(roo_u32 side, volatile roo_u16 *buffer, const roo_u8 *caption)
{
    const roo_u16 *words = (const roo_u16 *)caption;
    roo_u32 spans = words[1];
    roo_u16 *keep = saved[side];
    words += 2;
    for (; spans; --spans) {
        volatile roo_u16 *to = buffer + words[0] * ROW_PIXELS + words[1];
        const roo_u32 count = words[2];
        const roo_u8 *code = (const roo_u8 *)(words + 3);
        for (roo_u32 i = 0; i < count; ++i) {
            const roo_u32 old = to[i], kind = code[i];
            *keep++ = (roo_u16)old;
            if (kind < 32u)
                to[i] = grey(kind);
            else if (kind == 33u)
                to[i] = (roo_u16)(0x8000u | ((old & 0x7fffu) - ((old >> 2) & 0x1ce7u)));
            else if (kind == 34u)
                to[i] = (roo_u16)(0x8000u | ((old >> 1) & 0x3defu));
            else
                to[i] = (roo_u16)(0x8000u | ((old >> 2) & 0x1ce7u));
        }
        words = (const roo_u16 *)(code + ((count + 1u) & ~1u));
    }
    painted[side] = caption;
    bm_movie_stats[1]++;
}

/* Puts back the pixels under the caption painted on this buffer, if the buffer still shows it. */
static void unpaint(roo_u32 side, volatile roo_u16 *buffer)
{
    const roo_u8 *caption = painted[side];
    if (!caption)
        return;
    painted[side] = 0;
    const roo_u16 *words = (const roo_u16 *)caption;
    roo_u32 spans = words[1];
    words += 2;
    for (; spans; --spans) {        /* the first opaque pixel of every span must still be ours */
        const volatile roo_u16 *at = buffer + words[0] * ROW_PIXELS + words[1];
        const roo_u32 count = words[2];
        const roo_u8 *code = (const roo_u8 *)(words + 3);
        for (roo_u32 i = 0; i < count; ++i)
            if (code[i] < 32u) {
                if (at[i] != grey(code[i])) {
                    bm_movie_stats[3]++;
                    return;
                }
                break;
            }
        words = (const roo_u16 *)(code + ((count + 1u) & ~1u));
    }
    const roo_u16 *keep = saved[side];
    words = (const roo_u16 *)caption;
    spans = words[1];
    words += 2;
    for (; spans; --spans) {
        volatile roo_u16 *to = buffer + words[0] * ROW_PIXELS + words[1];
        const roo_u32 count = words[2];
        for (roo_u32 i = 0; i < count; ++i)
            to[i] = *keep++;
        words = (const roo_u16 *)((const roo_u8 *)(words + 3) + ((count + 1u) & ~1u));
    }
    bm_movie_stats[2]++;
}

/* Replaces 0x0603919e. Returns the back buffer, as the leaf did. */
roo_u32 bm_movie_before(void)
{
    while (*(volatile roo_u32 *)FLIP_PENDING_CELL)
        ;
    const roo_u32 back = *(volatile roo_u32 *)BACK_BUFFER_CELL;
    if (back == VRAM_A || back == VRAM_B) {
        const roo_u32 side = back == VRAM_B;
        unpaint(side, (volatile roo_u16 *)back);
        /* A held picture is not decoded again, so a caption that starts or ends during the hold is
         * changed on the buffer being shown. */
        const roo_u8 *caption = lookup();
        if (painted[side ^ 1u] != caption) {
            volatile roo_u16 *front = (volatile roo_u16 *)(back ^ (VRAM_A ^ VRAM_B));
            unpaint(side ^ 1u, front);
            if (caption) {
                paint(side ^ 1u, front, caption);
                bm_movie_stats[4]++;
            }
        }
    }
    return back;
}

/* Replaces 0x060391ac: the frame in the back buffer is complete and is about to be shown. */
void bm_movie_after(void)
{
    const roo_u32 back = *(volatile roo_u32 *)BACK_BUFFER_CELL;
    if (back == VRAM_A || back == VRAM_B) {
        const roo_u32 side = back == VRAM_B;
        const roo_u8 *caption = lookup();
        unpaint(side, (volatile roo_u16 *)back);    /* nothing to do unless a decode was abandoned */
        if (caption)
            paint(side, (volatile roo_u16 *)back, caption);
    }
    *(volatile roo_u32 *)FLIP_PENDING_CELL = 1u;
}

/* 0 when the tables are usable. Called once before the hooks are installed. */
roo_u32 bm_movie_reset(void)
{
    const struct bm_movie_header *header = (const struct bm_movie_header *)bm_movie_captions;
    if (header->magic != CAPTION_MAGIC || header->version != 1u || header->largest > MAX_PIXELS)
        return 1u;
    painted[0] = painted[1] = 0;
    return 0;
}
