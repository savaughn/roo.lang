! Sega Rally (USA) timing probe: entry stub and the hook stubs. Each hook replaces a window of the game's code
! (probe.c has the table) with a jump here, repeats the displaced instructions, and returns into the game.
! Registers: the game's own code leaves r0, r1 and r8 free at each CHK window (they are loaded right after it), and
! intm_sync and sync clobber only r0, r4 and r8, so everything else a C call may change is saved here.

	.section .text.start
	.global _start
	.align 2
_start:
	mov.l	r0,@-r15
	mov.l	r1,@-r15
	mov.l	r2,@-r15
	mov.l	r3,@-r15
	mov.l	r4,@-r15
	mov.l	r5,@-r15
	mov.l	r6,@-r15
	mov.l	r7,@-r15
	sts.l	pr,@-r15
	! restore the game's 12 entry bytes (the firmware replaced them with the jump to us)
	mov.l	entry_address,r1
	mova	original_bytes,r0
	mov.l	@r0+,r2
	mov.l	r2,@r1
	add	#4,r1
	mov.l	@r0+,r2
	mov.l	r2,@r1
	add	#4,r1
	mov.l	@r0+,r2
	mov.l	r2,@r1
	mov.l	c_init,r0
	jsr	@r0
	nop
	! purge the master's cache so the patched code and restored entry are fetched fresh
	mov.l	ccr_address,r0
	mov.b	@r0,r1
	mov	#16,r2
	or	r2,r1
	mov.b	r1,@r0
	lds.l	@r15+,pr
	mov.l	@r15+,r7
	mov.l	@r15+,r6
	mov.l	@r15+,r5
	mov.l	@r15+,r4
	mov.l	@r15+,r3
	mov.l	@r15+,r2
	mov.l	@r15+,r1
	mov.l	entry_address,r0
	jmp	@r0
	mov.l	@r15+,r0
	.align 2
ccr_address:	.long	0xfffffe92
c_init:		.long	_probe_init
entry_address:	.long	0x06004000
original_bytes:	.long	0xe0f0400e, 0xd0296f03, 0xd8296082

	.text
	.align 2

.macro SAVE
	sts.l	pr,@-r15
	mov.l	r2,@-r15
	mov.l	r3,@-r15
	mov.l	r4,@-r15
	mov.l	r5,@-r15
	mov.l	r6,@-r15
	mov.l	r7,@-r15
.endm
.macro RESTORE
	mov.l	@r15+,r7
	mov.l	@r15+,r6
	mov.l	@r15+,r5
	mov.l	@r15+,r4
	mov.l	@r15+,r3
	mov.l	@r15+,r2
	lds.l	@r15+,pr
.endm

! The game's five "is VDP1 done drawing?" tests in its VBlank-in handler (state handlers for the list transfer). Each is
!     r8 = base ; r0 = EDSR ; tst #2,r0 (CEF) ; bf join ; r0 = 0 ; ENDR = r0 ; r0 = COPR ; [abort word] = r0 ; join:
! 18 bytes starting at the "r8 = base" load. We read EDSR the same way, tell C (which returns it unchanged), and then do
! what the game does.
.macro CHK name, site, base, edsr, endr, copr, join
	.global	\name
\name:
	mov.l	\name\()_base,r8
	mov.w	@(\edsr,r8),r0
	extu.w	r0,r0
	SAVE
	mov	r0,r5
	mov	#\site,r4
	mov.l	\name\()_c,r0
	jsr	@r0
	nop
	RESTORE
	tst	#2,r0                   ! r0 = what c_chk returns: the EDSR it was given
	bf	\name\()_join
	mov	#0,r0
	mov.w	r0,@(\endr,r8)
	mov.w	@(\copr,r8),r0
	mov.l	\name\()_abort,r1
	mov.w	r0,@r1
\name\()_join:
	mov.l	\name\()_ret,r0
	jmp	@r0
	nop
	.align 2
\name\()_base:	.long	\base
\name\()_c:	.long	_c_chk
\name\()_abort:	.long	0x060aa87c
\name\()_ret:	.long	\join
.endm

	CHK _hook_chk1, 0, 0x25d0000c, 4, 0, 8, 0x06004d8a
	CHK _hook_chk2, 1, 0x25d0000c, 4, 0, 8, 0x06004dce
	CHK _hook_chk3, 2, 0x25d00004, 12, 8, 16, 0x06004e48
	CHK _hook_chk4, 3, 0x25d00004, 12, 8, 16, 0x06004faa
	CHK _hook_chk5, 4, 0x25d00004, 12, 8, 16, 0x0600501e

! 0x0600521c, intm_sync: r8 = 0x060aa800 ; 1: wait until the byte is 0 ; byte = r4 ; 2: wait until it is 0 ; (rts at 0x0600522c)
! In: r4 = request. Out: r0 = 0, r8 = 0x060aa800, every other register kept, SR as the caller had it.
	.global	_hook_intm
_hook_intm:
	sts.l	pr,@-r15
	mov.l	r1,@-r15
	mov.l	r2,@-r15
	mov.l	r3,@-r15
	mov.l	r4,@-r15
	mov.l	r5,@-r15
	mov.l	r6,@-r15
	mov.l	r7,@-r15
	mov.l	p_intm_enter,r0
	jsr	@r0
	nop
	mov.l	@(12,r15),r4
	mov.l	a_state,r8
1:	mov.b	@r8,r0
	cmp/eq	#0,r0
	bf	1b
	mov.b	r4,@r8
2:	mov.b	@r8,r0
	cmp/eq	#0,r0
	bf	2b
	stc.l	sr,@-r15
	stc	sr,r0
	or	#0xf0,r0
	ldc	r0,sr
	mov.l	p_intm_exit,r0
	jsr	@r0
	nop
	ldc.l	@r15+,sr
	mov.l	@r15+,r7
	mov.l	@r15+,r6
	mov.l	@r15+,r5
	mov.l	@r15+,r4
	mov.l	@r15+,r3
	mov.l	@r15+,r2
	mov.l	@r15+,r1
	lds.l	@r15+,pr
	rts
	mov	#0,r0
	.align 2
p_intm_enter:	.long	_c_intm_enter
p_intm_exit:	.long	_c_intm_exit
a_state:	.long	0x060aa800

! 0x0600520c, sync: mov.b r4,@r8; mov #0,r0; ldc r0,sr; 1: mov.b @r8,r0; cmp/eq #0,r0; bf 1b ; then rts at 0x06005218.
! In: r4 = 2, r8 = state byte address. Out: r0 = 0, T = 1, r4 and r8 unchanged, SR = 0, every other register kept.
	.global	_hook_sync
_hook_sync:
	! Mask interrupts first, as the game's own sequence would before it raises the flag: a VBlank that arrived while
	! our enter-call runs would find the flag still clear and a frame would be lost.
	mov	#-16,r0
	ldc	r0,sr
	sts.l	pr,@-r15
	mov.l	r1,@-r15
	mov.l	r2,@-r15
	mov.l	r3,@-r15
	mov.l	r4,@-r15
	mov.l	r5,@-r15
	mov.l	r6,@-r15
	mov.l	r7,@-r15
	mov.l	p_sync_enter,r0
	jsr	@r0
	nop
	mov.l	@(12,r15),r4
	mov.b	r4,@r8
	mov	#0,r0
	ldc	r0,sr
1:	mov.b	@r8,r0
	cmp/eq	#0,r0
	bf	1b
	mov	#-16,r0
	ldc	r0,sr
	mov	r8,r4
	mov.l	p_sync_exit,r0
	jsr	@r0
	nop
	mov.l	@r15+,r7
	mov.l	@r15+,r6
	mov.l	@r15+,r5
	mov.l	@r15+,r4
	mov.l	@r15+,r3
	mov.l	@r15+,r2
	mov.l	@r15+,r1
	lds.l	@r15+,pr
	mov	#0,r0
	ldc	r0,sr
	cmp/eq	r0,r0
	rts
	nop
	.align 2
p_sync_enter:	.long	_c_sync_enter
p_sync_exit:	.long	_c_sync_exit
