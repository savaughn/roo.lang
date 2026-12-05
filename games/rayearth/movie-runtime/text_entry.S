/* GS-9018 V1.007: the message interpreter keeps its next-byte cursor at
 * @r15 when calling the glyph renderer from 0603c024 and 0603c084.
 * Other callers supply no cursor and retain glyph-at-a-time wrapping.
 */
#ifndef RAYEARTH_MULTI     /* a multi-pressing build takes no address from here */
#include "addresses.h"
#endif
    .text
    .align 2
    .global _text_glyph
_text_glyph:
    sts pr,r0
    mov.l .Lshort_return,r1
    cmp/eq r1,r0
    bt .Lcursor
    mov.l .Llong_return,r1
    cmp/eq r1,r0
    bt .Lcursor
    bra .Lcall
    mov #0,r0
.Lcursor:
    mov.l @r15,r0
.Lcall:
    sts.l pr,@-r15
    mov.l r0,@-r15
    mov.l .Limplementation,r0
    jsr @r0
    nop
    add #4,r15
    lds.l @r15+,pr
    rts
    nop
    .align 2
#ifdef RAYEARTH_MULTI
/* One pack for both pressings: disc_install() stores the selected pressing's
 * two return addresses here before it writes the jump to this routine. */
    .global _ray_text_return_short
    .global _ray_text_return_long
_ray_text_return_short:
.Lshort_return: .long 0
_ray_text_return_long:
.Llong_return: .long 0
#else
.Lshort_return: .long RAY_TEXT_RETURN_SHORT
.Llong_return: .long RAY_TEXT_RETURN_LONG
#endif
.Limplementation: .long _text_glyph_impl
