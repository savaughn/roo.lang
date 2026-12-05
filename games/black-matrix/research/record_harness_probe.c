/* Record-level message harness for T-20115G V1.001 (rerelease) under the stock emulator.
 *
 * Not a pack component and not hardware code. It is loaded with --load into the
 * expansion-cartridge RAM region the stock trace already uses (0x027cxxxx here, so that
 * no cache line that held the older 0x027e0000 trace probe can be fetched), and hooked
 * through ONE literal-pool word in the game's main loop, exactly like the trace probe
 * hooks the initializer literal.
 *
 * Hooked literal: 0x06008738 (native value 0x0606b016). The main loop at 0x06008614
 * reaches it once per frame, right after the vblank wait (0x0607225e). The hook calls the
 * native function unchanged, then advances a tiny per-frame state machine that drives the
 * game's own message code for one scratch record at a time:
 *   frame 0 of a slot : 0x0604caa4(record, style)       (the initializer the VM calls)
 *   following frames  : 0x0604cbaa(0)                    (the opcode-20 poll)
 * until the poll returns 0, i.e. the exact condition on which the opcode handlers copy
 * *0x0608c130 into the VM cursor. That word is the "end cursor" the harness checks.
 * Between the typewriter reaching the expected end and the slot's hold release, polling
 * pauses so the host screenshot sees the complete window text.
 *
 * Revision-bound addresses (verified against the 1ST.BIN disassembly of fad 174):
 *   0x0604caa4 initializer      0x0604cbaa poll        0x0608c130 message cursor
 *   0x0608c43c poll state       0x06008738 hooked literal -> 0x0606b016
 */
typedef unsigned int u32;

#define NATIVE_FRAME 0x0606b016u
#define NATIVE_INIT 0x0604caa4u
#define NATIVE_POLL 0x0604cbaau
#define NATIVE_OPEN 0x0604cad8u  /* window open operation (VM handler at 0x060636f2), polled until 0 */
#define NATIVE_FREE 0x0604c944u  /* releases window 0's glyph sprite handles (called by 0x0604d85e/0x0604d976) */
#define NATIVE_CLOSE 0x0604cb2eu /* window close operation (VM handler at 0x06063700), polled until 0 */
#define CURSOR (*(volatile u32 *)0x0608c130u)
#define STATE (*(volatile u32 *)0x0608c43cu)

#define MAGIC 0x48524e31u /* HRN1 */
#define DONE 0x444f4e45u
#define TABLE 0x027d0000u
#define LOG_FRAMES 640u

enum { ST_PENDING = 0, ST_OK = 1, ST_END_MISMATCH = 2, ST_TIMEOUT = 3 };

struct entry {
    u32 ptr, style, expect_end, clear_frames; /* clear_frames: result (frames the clear op needed) */
    u32 status, end_cursor, frame_reached, frame_done;
    u32 max_cursor, state_at_init, polls, init_cursor;
};

struct header {
    u32 magic, count, slot, hold_until;  /* host-written */
    u32 frame, index, f, frozen, reached, done, finished, held; /* held below */ /* harness state */
    u32 mode, pre, clear, phase; /* mode: argument for the poll (0 = opcode 20, 1 = opcode 22);
                                  pre: tokens left unconsumed when the hold starts */
    struct entry e[];
};

/* Debug log for the first LOG_FRAMES hook frames: state in the high byte, cursor low 24 bits. */
volatile u32 harness_trace_log[LOG_FRAMES]; /* host finds it through nm */

u32 harness_frame(void)
{
    u32 r = ((u32 (*)(void))NATIVE_FRAME)();
    volatile struct header *h = (volatile struct header *)TABLE;
    volatile struct entry *e;
    u32 f, cur, st;
    if (h->magic != MAGIC || h->finished == DONE)
        return r;
    if (h->index >= h->count) {
        h->finished = DONE;
        return r;
    }
    e = &h->e[h->index];
    f = h->f;
    h->frame++;
    if (f == 0)
        STATE = 0;                       /* a timed-out previous record must not leak state */
    if (h->phase == 0) {
        /* clear: 0 none; 1 release the previous record's glyph sprites (0x0604c944, window 0);
           2 additionally close and re-open the dialogue window (leaks window sprites: ~10 cycles) */
        if (h->clear == 2 && f < 60u && ((u32 (*)(void))NATIVE_CLOSE)() != 0) {
            /* closing */
        } else {
            if (h->clear)
                ((void (*)(u32))NATIVE_FREE)(0);
            h->phase = 1;
        }
    } else if (h->phase == 1) {
        if (h->clear != 2 || (((u32 (*)(void))NATIVE_OPEN)() == 0) || f >= 120u) {
            e->clear_frames = f;
            h->phase = 2;
        }
    } else if (h->phase == 2) {
        e->state_at_init = STATE;
        h->reached = h->done = h->frozen = h->held = 0;
        e->polls = 0;
        e->max_cursor = 0;
        ((void (*)(u32, u32))NATIVE_INIT)(e->ptr, e->style);
        e->init_cursor = CURSOR;
        h->phase = 3;
    } else if (!h->done) {
        if (h->frozen && f < h->hold_until) {
            /* hold: the whole record is on screen, do not run the message code */
        } else {
            h->frozen = 0;
            st = ((u32 (*)(u32))NATIVE_POLL)(h->mode);
            e->polls++;
            cur = CURSOR;
            if (cur > e->max_cursor)
                e->max_cursor = cur;
            if (!h->reached && cur >= e->expect_end) {
                h->reached = 1;
                e->frame_reached = f;
            }
            if (!h->held && st != 0 && cur < e->expect_end && cur + 2 * h->pre >= e->expect_end &&
                f < h->hold_until) {
                h->held = 1;             /* the window shows all but `pre` tokens: hold for the screenshot */
                h->frozen = 1;
            }
            if (st == 0) {
                h->done = 1;
                e->frame_done = f;
                e->end_cursor = cur;
            }
        }
    }
    if (h->frame <= LOG_FRAMES)
        harness_trace_log[h->frame - 1] = (STATE << 24) | (CURSOR & 0xffffffu);
    if (f + 1 >= h->slot) {
        if (!h->done) {
            e->status = ST_TIMEOUT;
            e->end_cursor = CURSOR;
        } else {
            e->status = e->end_cursor == e->expect_end ? ST_OK : ST_END_MISMATCH;
        }
        h->index++;
        h->f = 0;
        h->phase = 0;
        if (h->index >= h->count)
            h->finished = DONE;
    } else {
        h->f = f + 1;
    }
    return r;
}
