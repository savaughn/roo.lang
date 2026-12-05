/* Sega Rally (USA) hardware timing probe: the log in cart SDRAM. Shared by probe.c, documented for the decoder
 * (re/work/r8/decode_probe.py) and read by the Kangaroo menu (saturn/menu.c, srpb_report). All fields are
 * big-endian, as the SH-2 stores them. The log is at BLOB offset 0x10000, Saturn 0x02810000 (MCU 0x61810000). */
#ifndef PROBE_H
#define PROBE_H
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

#define LOG_ADDR_UNCACHED 0x22810000u     /* the probe's own accesses */
#define LOG_MAGIC   0x53525042u           /* 'SRPB' */
#define LOG_VERSION 2u
#define RING_OFF    0x4000u               /* frame-call ring */
#define RING_CAP    8192u                 /* records (power of two) */
#define ABORT_OFF   0x0400u               /* abort ring */
#define ABORT_CAP   512u                  /* events (power of two) */
#define REC_SIZE    16u
#define LOG_SIZE    (RING_OFF + RING_CAP * REC_SIZE)   /* 0x24000 */
#define NSITES      5

/* flags (u16 at 0x06) */
#define PF_WRITE_OK  0x0001   /* the write/readback test of the pack window passed */
#define PF_PATCHED   0x0002   /* every RAM patch matched its original bytes and was written */
#define PF_PARTIAL   0x0004   /* some patch did not match (nothing was written for that one) */
#define PF_INTM_RAN  0x0010   /* the intm_sync hook ran */
#define PF_SYNC_RAN  0x0020   /* the sync hook ran */
#define PF_CHK_RAN   0x0040   /* a VDP1 check hook ran */
#define PF_ABORTED   0x0080   /* at least one draw was aborted by the game */
#define PF_REPORTED  0x8000   /* set by the menu after it dumped the log */

struct probe_log {
	u32 magic;            /* 0x00 */
	u16 version;          /* 0x04 */
	u16 flags;            /* 0x06 */
	u32 ring_cap;         /* 0x08 frame-call ring capacity (records) */
	u16 recsize;          /* 0x0c */
	u16 pad0e;
	u32 ring_off;         /* 0x10 */
	u32 abort_off;        /* 0x14 */
	u32 abort_cap;        /* 0x18 */
	u32 frames;           /* 0x1c frame-call records written; slot = frames % ring_cap */
	u32 aborts;           /* 0x20 abort events written; slot = aborts % abort_cap */
	u32 overflow;         /* 0x24 bit0: frame ring wrapped, bit1: abort ring wrapped */
	u32 t_enter;          /* 0x28 scratch: SS_TIMER at the current sync entry */
	u32 t_prev;           /* 0x2c scratch: SS_TIMER at the previous sync exit */
	u32 fc_last;          /* 0x30 game frame counter at the last frame boundary */
	u32 t_fc;             /* 0x34 SS_TIMER at the last frame boundary */
	u32 idle_frame;       /* 0x38 spin time of the game frame in progress, us */
	u32 game_frames;      /* 0x3c game frames completed (frame counter changes seen) */
	u32 period_min;       /* 0x40 game frame period, us (0xffffffff before the first) */
	u32 period_max;       /* 0x44 */
	u32 period_sum;       /* 0x48 wraps at 2^32 us */
	u32 period_n;         /* 0x4c */
	u32 period_over;      /* 0x50 periods above 36,700 us: a game frame that took three VBlanks */
	u32 res54;
	u32 idle_min;         /* 0x58 spin time per game frame, us (0xffffffff before the first) */
	u32 idle_max;         /* 0x5c */
	u32 idle_sum;         /* 0x60 */
	u32 res64[3];         /* 0x64 */
	u32 chk_n[NSITES];    /* 0x70 VDP1 end-of-draw tests by the game, per site */
	u32 chk_cef0[NSITES]; /* 0x84 ... with CEF clear (draw not finished): the game aborts the draw */
	u32 abort_n;          /* 0x98 total aborts */
	u32 abort_copr_min;   /* 0x9c COPR (VDP1 command address >> 2) when aborted; 0xffffffff before the first */
	u32 abort_copr_max;   /* 0xa0 */
	u32 abort_copr_sum;   /* 0xa4 */
	u32 applied;          /* 0xa8 RAM patches written */
	u32 skipped;          /* 0xac RAM patches whose original bytes did not match */
	u32 calls_intm;       /* 0xb0 */
	u32 calls_sync;       /* 0xb4 */
	u32 resb8[2];         /* 0xb8 */
	u32 acc_nchk;         /* 0xc0 tests since the previous frame-call record */
	u32 acc_nabort;       /* 0xc4 aborts since the previous record */
	u32 acc_copr;         /* 0xc8 COPR at the last abort since the previous record */
	u32 resc0[13];        /* 0xcc..0xff */
	u32 hist_period[64];  /* 0x100 game frame period, 1.024 ms bins (period >> 10), the last bin saturates */
	u32 hist_idle[64];    /* 0x200 spin time per game frame, 0.512 ms bins (idle >> 9), the last bin saturates */
	u32 test[4];          /* 0x300 write/readback test words */
	u8  pad310[ABORT_OFF - 0x310];
	u8  abortring[ABORT_CAP * REC_SIZE];   /* 0x400 */
	u8  pad2400[RING_OFF - ABORT_OFF - ABORT_CAP * REC_SIZE];
	u8  ring[RING_CAP * REC_SIZE];         /* 0x4000 */
};

/* frame-call record (16 bytes), one per call of the game's wait for the next VBlank:
 *  0 u16 low half of the game frame counter (u32 at 0x060aa168)
 *  2 u16 spin time of this call, us (saturates)
 *  4 u32 SS_TIMER at the exit of the spin, us
 *  8 u8  kind: 0 intm_sync (r4 = request written to the VBlank-in handler), 1 sync (r8 low byte); bit 7: the game frame
 *        counter changed since the previous record (a game frame boundary), bit 6: that frame took > 36,700 us
 *  9 u8  r4 for intm_sync (the VBlank-in handler state requested), r8 low for sync
 * 10 u8  VDP1 end tests since the previous record (saturates)
 * 11 u8  aborts since the previous record
 * 12 u16 COPR at the last abort since the previous record (0: none)
 * 14 u16 low 16 bits of the game frame period in us when bit 7 of kind is set (saturates at 65535), else 0
 * abort event (16 bytes):
 *  0 u32 SS_TIMER us   4 u16 game frame counter low   6 u16 COPR at the abort   8 u8 site   9 u8 EDSR (CEF<<1|BEF)
 * 10 u16 0   12 u32 number of tests so far (including this one) */
#endif
