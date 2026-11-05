/* Optional CRT for a translation executable linked at the firmware BLOB base.
 * Firmware jumps here through the game's 12-byte entry trampoline. Restore
 * that entry, call the contributor's program, purge cache, resume the game. */
.section .text.start,"ax"
.global _start
_start:
 mov.l r0,@-r15
 mov.l r1,@-r15
 mov.l r2,@-r15
 mov.l r3,@-r15
 mov.l r4,@-r15
 mov.l r5,@-r15
 mov.l r6,@-r15
 mov.l r7,@-r15
 sts.l pr,@-r15
 sts.l mach,@-r15
 sts.l macl,@-r15
 stc.l sr,@-r15
 stc sr,r0
 or #0xf0,r0
 ldc r0,sr
 mov.l boot_info,r4
 mov.l started,r0
 mov.l r0,@(32,r4)
 mov.l @(8,r4),r1
 mov.l uncached,r0
 or r0,r1
 mov r4,r2
 add #16,r2
 mov.l @r2+,r0
 mov.l r0,@r1
 add #4,r1
 mov.l @r2+,r0
 mov.l r0,@r1
 add #4,r1
 mov.l @r2+,r0
 mov.l r0,@r1
 mov.l program,r0
 jsr @r0
 nop
 mov.l boot_info,r4
 mov.l done,r0
 mov.l r0,@(32,r4)
 mov.l cache_control,r0
 mov.b @r0,r1
 mov #16,r2
 or r2,r1
 mov.b r1,@r0
 ldc.l @r15+,sr
 lds.l @r15+,macl
 lds.l @r15+,mach
 lds.l @r15+,pr
 mov.l @r15+,r7
 mov.l @r15+,r6
 mov.l @r15+,r5
 mov.l @r15+,r4
 mov.l @r15+,r3
 mov.l @r15+,r2
 mov.l @r15+,r1
 /* Keep r0's original value until the jump's delay slot. */
 mov.l boot_info,r0
 mov.l @(8,r0),r0
 jmp @r0
 mov.l @r15+,r0
.align 2
boot_info: .long _roo_boot_info
program: .long _roo_main
started: .long 0x53545254
done: .long 0x444f4e45
uncached: .long 0x20000000
cache_control: .long 0xfffffe92

.section .data
.align 2
.global _roo_boot_info
_roo_boot_info:
 .long 0x524f4f31
 .long 48
 .long 0
 .long 0
 .space 12
 .long 0
 .long 0
 .space 12
