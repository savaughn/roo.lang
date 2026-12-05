/* Black/Matrix T-20115G V1.001: completion branch of the archive loader at 0x0603e370.
 *
 * The loader is a polled state machine (state word 0x0608ac88). In state 2 it asks GFS whether the
 * read has finished (0x0606bfdc); on 0 it falls into 0x0603e4bc, which sets the "loaded" halfword
 * at *(0x0607b520)+2 to 1, clears the state and returns. disc_entry.c replaces the six instructions
 * at 0x0603e4bc with a jump here. At that point r12 is the archive descriptor (handle, sector
 * offset, sector count, destination) and r8-r14 are live; r0-r7, PR and MAC are free (PR is
 * reloaded from the loader's frame on return).
 *
 * The overlay runs first, then the replaced instructions, so nothing sees "loaded" before the
 * English bytes are in place. Control returns to the untouched tail at 0x0603e4c8
 * (bra 0x0603e536 / mov.l r3,@r9), which state 1 also branches to. */
    .section .text
    .align 2
    .global _bm_loader_hook
_bm_loader_hook:
    mov.l   overlay, r0
    jsr     @r0
     mov    r12, r4
    mov.l   loaded_cell, r2
    mov     #1, r1
    mov.l   @r2, r3
    add     #2, r3
    mov.w   r1, @r3
    mov.l   resume, r2
    jmp     @r2
     mov    #0, r3
    .align 2
overlay:     .long _bm_disc_loaded
loaded_cell: .long 0x0607b520
resume:      .long 0x0603e4c8
