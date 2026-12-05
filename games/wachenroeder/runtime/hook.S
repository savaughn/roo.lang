/* Wachenröder GS-9183 V1.005: entry trampoline for the PAC section decoder.
 *
 * The game's decoder at 0x060343a0 takes r4 = compressed section (BE24 length
 * then stream) and r5 = destination. Its first 12 bytes (six register pushes)
 * are replaced by a jump here. We ask C which section this is; if it is one we
 * translate, r4 is redirected to the English section in cartridge memory.
 * Then the six pushes are re-executed and control continues at 0x060343ac.
 * Only r0-r3, mach and macl are clobbered beyond what the original clobbers;
 * they are saved anyway because the game was not built with GCC's ABI. */
    .section .text
    .align 2
    .global _wach_decoder_entry
_wach_decoder_entry:
    sts.l pr,@-r15
    sts.l mach,@-r15
    sts.l macl,@-r15
    mov.l r1,@-r15
    mov.l r2,@-r15
    mov.l r3,@-r15
    mov.l r5,@-r15
    mov.l r6,@-r15
    mov.l r7,@-r15
    mov.l 1f,r0
    jsr @r0
     nop
    mov r0,r4
    mov.l @r15+,r7
    mov.l @r15+,r6
    mov.l @r15+,r5
    mov.l @r15+,r3
    mov.l @r15+,r2
    mov.l @r15+,r1
    lds.l @r15+,macl
    lds.l @r15+,mach
    lds.l @r15+,pr
    /* original prologue, displaced by the jump */
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l 2f,r0
    jmp @r0
     nop
    .align 2
1:  .long _wach_select_section
2:  .long 0x060343ac
