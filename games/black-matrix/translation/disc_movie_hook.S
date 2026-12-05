/* Black/Matrix T-20115G V1.001: the two leaves of the movie frame decoder (0x06039020).
 *
 * disc_entry.c rewrites 0x0603919e as "mov.l 0x060391f4,r3 ; jmp @r3 ; nop" and 0x060391ac as
 * "mov.l 0x060391f8,r1 ; jmp @r1 ; nop", and stores these two entry points in the literals the
 * leaves used (0x060391f4, 0x060391f8). PR still holds the decoder's return address.
 *
 * The first leaf returned the back buffer in r0 and used r1-r3; the second used r1 and r3. The
 * decoder reloads r0-r7 after both calls, but r4-r7 and MAC are kept anyway. */
    .section .text
    .align 2
    .global _bm_movie_before_hook
_bm_movie_before_hook:
    mov.l   before, r0
    bra     call
     nop
    .global _bm_movie_after_hook
_bm_movie_after_hook:
    mov.l   after, r0
call:
    sts.l   pr, @-r15
    mov.l   r4, @-r15
    mov.l   r5, @-r15
    mov.l   r6, @-r15
    mov.l   r7, @-r15
    sts.l   mach, @-r15
    sts.l   macl, @-r15
    jsr     @r0
     nop
    lds.l   @r15+, macl
    lds.l   @r15+, mach
    mov.l   @r15+, r7
    mov.l   @r15+, r6
    mov.l   @r15+, r5
    mov.l   @r15+, r4
    lds.l   @r15+, pr
    rts
     nop
    .align 2
before: .long _bm_movie_before
after:  .long _bm_movie_after
