/* Physical-disc entry stub, linked at 0x02800000. Restores the 12 entry
   bytes, checks every (address, original, new) record in patch_table, and
   writes only if all originals match. Then purges the master cache and
   resumes. build_disc.py appends the table (zero-address terminated) at
   patch_table. */
.section .text
.global _start
_start:
 mov.l r0,@-r15
 mov.l r1,@-r15
 mov.l r2,@-r15
 mov.l r3,@-r15
 mov.l r4,@-r15
 mov.l r5,@-r15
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
 mov.l table_address,r4
check:
 mov.l @r4+,r1
 tst r1,r1
 bt apply
 mov.l @r4+,r2
 mov.l @r4+,r3
 mov.l @r1,r5
 cmp/eq r2,r5
 bt check
 bra purge
 nop
apply:
 mov.l table_address,r4
write:
 mov.l @r4+,r1
 tst r1,r1
 bt purge
 mov.l @r4+,r2
 mov.l @r4+,r3
 bra write
 mov.l r3,@r1
purge:
 mov.l ccr_address,r0
 mov.b @r0,r1
 mov #16,r2
 or r2,r1
 mov.b r1,@r0
 mov.l @r15+,r5
 mov.l @r15+,r4
 mov.l @r15+,r3
 mov.l @r15+,r2
 mov.l @r15+,r1
 mov.l entry_address,r0
 jmp @r0
 mov.l @r15+,r0
.align 2
ccr_address:
 .long 0xfffffe92
table_address:
 .long patch_table
.global entry_address
entry_address:
 .long 0
.global original_bytes
original_bytes:
 .space 12
.global patch_table
patch_table:
