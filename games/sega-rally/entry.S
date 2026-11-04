/* Required pack entry trampoline. Restore the original 12 bytes, purge the
   master SH-2 cache, and resume. No interrupts, subtitle hooks, or game patches. */
.section .text
.global _start
_start:
 mov.l r0,@-r15
 mov.l r1,@-r15
 mov.l r2,@-r15
 mov.l r3,@-r15
 mov.l entry_address,r1
 mova original_bytes,r0
 mov.l @r0+,r2
 mov.l r2,@r1
 add #4,r1
 mov.l @r0+,r2
 mov.l r2,@r1
 add #4,r1
 mov.l @r0+,r2
 mov.l r2,@r1
 mov.l ccr_address,r0
 mov.b @r0,r1
 mov #16,r2
 or r2,r1
 mov.b r1,@r0
 mov.l @r15+,r3
 mov.l @r15+,r2
 mov.l @r15+,r1
 mov.l entry_address,r0
 jmp @r0
 mov.l @r15+,r0
.align 2
ccr_address:
 .long 0xfffffe92
.global entry_address
entry_address:
 .long 0
.global original_bytes
original_bytes:
 .space 12
