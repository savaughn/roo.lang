/* GS-9018: wrapper entered by the 12-byte jump at GFS_Fread
 * (0x060acd20 in V1.007). r4 = file handle, r5 = sector count, r6 = buffer,
 * r7 = byte size, pr = the library's caller.
 *
 * The game is built with a compiler that treats MACH and MACL as saved
 * across calls (GFS_Load pushes MACL), so both are preserved here.
 */
#ifndef RAYEARTH_MULTI     /* a multi-pressing build takes no address from here */
#include "../movie-runtime/addresses.h"
#endif
    .text
    .align 2
    .global _fread_hook
_fread_hook:
    sts.l   pr,@-r15
    sts.l   mach,@-r15
    sts.l   macl,@-r15
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r10,@-r15
    mov     r4,r8               ! handle
    mov     r6,r9               ! buffer
    mov.l   r5,@-r15
    mov.l   r7,@-r15
    mov.l   .Ltell,r0
    jsr     @r0                 ! GFS_Tell(handle): sectors from the file start
    nop
    mov     r0,r10
    mov.l   @r15+,r7
    mov.l   @r15+,r5
    mov     r8,r4
    bsr     .Loriginal
    mov     r9,r6
    mov.l   r0,@-r15            ! the library's result goes back unchanged
    mov     r8,r4
    mov     r9,r5
    mov     r10,r6
    mov.l   .Lafter,r1
    jsr     @r1
    mov     r0,r7
    mov.l   @r15+,r0
    mov.l   @r15+,r10
    mov.l   @r15+,r9
    mov.l   @r15+,r8
    lds.l   @r15+,macl
    lds.l   @r15+,mach
    lds.l   @r15+,pr
    rts
    nop

/* The six instructions the jump replaced, then the rest of GFS_Fread. */
.Loriginal:
    mov.l   r14,@-r15
    mov     r4,r14
    mov.l   r13,@-r15
    mov.l   r12,@-r15
    mov.l   r11,@-r15
    mov.l   r10,@-r15
    mov.l   .Lresume,r3
    jmp     @r3
    nop

    .align 2
#ifdef RAYEARTH_MULTI
/* One pack for both pressings: disc_install() stores the selected pressing's
 * two library addresses here before it writes the jump to this wrapper. */
    .global _ray_gfs_tell
    .global _ray_gfs_fread_resume
_ray_gfs_tell:
.Ltell:     .long 0
_ray_gfs_fread_resume:
.Lresume:   .long 0
#else
.Ltell:     .long RAY_GFS_TELL
.Lresume:   .long RAY_GFS_FREAD_RESUME
#endif
.Lafter:    .long _disc_after_read

/* Mode word for the DISC section: the firmware writes 1 here when the pack
 * is loaded for a real disc. The runtime behaves the same either way; the
 * word is kept so a memory dump shows how the pack was started. */
    .global _disc_mode
_disc_mode:
    .long 0

/* Variant word for the VARS section: the firmware writes the index of the
 * pressing it matched (docs/FORMAT.md). Only a RAYEARTH_MULTI build reads it,
 * as the row of ray_table; 0 is the pack's own MTCH, the first image given
 * to the builder. */
    .global _disc_variant
_disc_variant:
    .long 0

    .section .rodata
    .align 2
    .global _disc_diff
_disc_diff:
    .incbin "diff.bin"
    .align 2
/* Diary page table (diary.c). */
    .global _disc_diary
_disc_diary:
    .incbin "diary.bin"
    .align 2
