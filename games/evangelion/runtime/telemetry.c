#include "roo.h"

/* Telemetry build only. Once per second of movie time (every 600 native
 * ticks) formats two lines of live hook counters into eva_telemetry_buffer;
 * the hook shows them in the caption box in place of the lyrics. Called by
 * the hook before its FRT start stamp, so the formatting is not measured.
 *
 * Layout T (even seconds):  "T<sec> B<b> A<a> Q<q>|MB<b> MA<a> MQ<q> S<s>"
 * Layout C (odd seconds):   "C<sec> F<f> I<i> O<o>|W<w> X<x> H<h> K<k>"
 * Fields are clamped (second 99; B A MB MA S F I O 9999; Q MQ W X K 999; H 99999) so the
 * worst-case text fits the 6144-word SAVE region; build.py checks exactly these templates.
 * Units: FRC ticks (master SH-2 free-running timer, TCR as installed).
 * B/A/Q: last before / after / irq-restore. MB/MA/MQ: per-movie maxima.
 * S: per-movie sum of before+after+irq ticks, divided by 1024 (ticks >> 10),
 * clamped to 99999. F fast restores, I irq restores, O orphan restores,
 * W window busy, X irq absent (session totals), H hook calls this movie, K hot-image
 * checksum failures. */
extern volatile roo_u32 eva_last_frt_before, eva_last_frt_after, eva_last_frt_irq;
extern volatile roo_u32 eva_max_frt_before, eva_max_frt_after, eva_max_frt_irq;
extern volatile roo_u32 eva_frt_total, eva_fast_restores, eva_irq_restores;
extern volatile roo_u32 eva_orphan_restores, eva_window_busy, eva_irq_absent;
extern volatile roo_u32 eva_hook_calls_movie, eva_telemetry_gen, eva_hot_corrupt;

char eva_telemetry_buffer[72];
static unsigned last_second = 0xffffffffu;

static char *put_text(char *p, const char *s)
{
    while (*s) *p++ = *s++;
    return p;
}

static char *put_number(char *p, roo_u32 value, roo_u32 limit)
{
    char digits[10];
    unsigned n = 0;

    if (value > limit) value = limit;
    do {
        digits[n++] = (char)('0' + value % 10u);
        value /= 10u;
    } while (value);
    while (n) *p++ = digits[--n];
    return p;
}

static char *field(char *p, const char *label, roo_u32 value, roo_u32 limit, int space)
{
    if (space) *p++ = ' ';
    p = put_text(p, label);
    return put_number(p, value, limit);
}

void eva_telemetry_refresh(void)
{
    unsigned second;
    char *p = eva_telemetry_buffer;

    if (*(const volatile roo_u8 *)0x06079924u != 1) /* only on a fresh movie frame */
        return;
    second = *(const volatile roo_u32 *)(0x06079a4cu + 0x58u) / 600u;
    if (second == last_second)
        return;
    last_second = second;

    if (!(second & 1u)) {
        p = field(p, "T", second, 99u, 0);
        p = field(p, "B", eva_last_frt_before, 9999u, 1);
        p = field(p, "A", eva_last_frt_after, 9999u, 1);
        p = field(p, "Q", eva_last_frt_irq, 999u, 1);
        *p++ = '|';
        p = field(p, "MB", eva_max_frt_before, 9999u, 0);
        p = field(p, "MA", eva_max_frt_after, 9999u, 1);
        p = field(p, "MQ", eva_max_frt_irq, 999u, 1);
        p = field(p, "S", eva_frt_total >> 10, 9999u, 1);
    } else {
        p = field(p, "C", second, 99u, 0);
        p = field(p, "F", eva_fast_restores, 9999u, 1);
        p = field(p, "I", eva_irq_restores, 9999u, 1);
        p = field(p, "O", eva_orphan_restores, 9999u, 1);
        *p++ = '|';
        p = field(p, "W", eva_window_busy, 999u, 0);
        p = field(p, "X", eva_irq_absent, 999u, 1);
        p = field(p, "H", eva_hook_calls_movie, 99999u, 1);
        p = field(p, "K", eva_hot_corrupt, 999u, 1);
    }
    *p = 0;
    ++eva_telemetry_gen;
}
