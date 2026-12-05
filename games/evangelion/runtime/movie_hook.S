/* Registered game callback. Preserve the original ABI and return value. */
    .section .text
    .align 2
    .macro hook name,before,original,after
    .global \name
\name:
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r4,@-r15
    mov.l r5,@-r15
    mov.l r6,@-r15
    mov.l r7,@-r15
    mov.l 1f,r0
    jsr @r0
     nop
    mov r0,r8
    mov.l @r15+,r7
    mov.l @r15+,r6
    mov.l @r15+,r5
    mov.l @r15+,r4
    mov.l 2f,r0
    jsr @r0
     nop
    tst r8,r8
    bt 4f
    mov.l r0,@-r15
    mov.l 3f,r1
    jsr @r1
     mov r8,r4
    mov.l @r15+,r0
4:
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
     nop
    .align 2
1:  .long \before
2:  .long \original
3:  .long \after
    .endm

    hook _eva_movie_hook,_eva_frame_before,0x06042480,_eva_frame_after
    hook _eva_small_movie_hook,_eva_small_before,0x060423cc,_eva_small_after

/* SCU DMA0-end handler (vector 0x4B), registered through the BIOS, which
 * returns with rte after we return. The game's own handler 0x0601725a uses
 * only r0 and gbr and saves both; save everything C may clobber, run the
 * restore check, then run the original handler, so its flag update still
 * happens. */
    .global _eva_dma0_end_hook
_eva_dma0_end_hook:
    sts.l pr,@-r15
    sts.l mach,@-r15
    sts.l macl,@-r15
    mov.l r7,@-r15
    mov.l r6,@-r15
    mov.l r5,@-r15
    mov.l r4,@-r15
    mov.l r3,@-r15
    mov.l r2,@-r15
    mov.l r1,@-r15
    mov.l r0,@-r15
    mov.l 1f,r0
    jsr @r0
     nop
    mov.l 2f,r0
    jsr @r0
     nop
    mov.l @r15+,r0
    mov.l @r15+,r1
    mov.l @r15+,r2
    mov.l @r15+,r3
    mov.l @r15+,r4
    mov.l @r15+,r5
    mov.l @r15+,r6
    mov.l @r15+,r7
    lds.l @r15+,macl
    lds.l @r15+,mach
    lds.l @r15+,pr
    rts
     nop
    .align 2
1:  .long _eva_dma0_irq
2:  .long 0x0601725a
