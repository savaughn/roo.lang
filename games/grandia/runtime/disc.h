/* Shared by disc.c, boot_disc.c and the host test. */
#ifndef GRANDIA_DISC_H
#define GRANDIA_DISC_H

/* Counters at a fixed symbol so an emulator dump can read them. */
struct grandia_stats {
    u32 magic;              /* "GRDS" once the hooks are in; "GRDX" when install refused */
    u32 refused;            /* install: 0, or the check that failed (1 kernel sum, 2 site bytes, 3 tables) */
    u32 opens, vopens;      /* handles opened; of those, virtual English files */
    u32 requests, vrequests;
    u32 en_sectors;         /* English sectors delivered by fetch */
    u32 direct, composed;   /* of those: straight from the drive, rebuilt */
    u32 jp_pulled;          /* Japanese sectors read into windows */
    u32 loads, loads_patched;
    u32 errors, error_mask, last_error, last_arg;
    u32 flushes;            /* partition flushes that dropped a pending virtual request */
    u32 alias_lookups;      /* directory lookups answered for a fan-only file name */
};
extern struct grandia_stats grandia_stats;
extern u32 grandia_disc_mode;

enum { GE_WINDOW = 1, GE_ALIAS, GE_QUEUE, GE_RANGE, GE_POS, GE_ORDER, GE_PEEK, GE_DIRECT, GE_LOAD };

int grandia_tables(const u8 *tables);
s32 grandia_lookup(const char *name);
s32 grandia_open(const char *name);
s32 grandia_request(u32 h, u32 n);
s32 grandia_avail(u32 h);
s32 grandia_fetch(u32 h, u32 pos, u32 max, u8 *dest);
s32 grandia_peek(u32 h, u32 pos, u32 max, u8 *dest);
s32 grandia_direct(u32 h, u32 a, u32 b, u32 c);
s32 grandia_skip(u32 h, u32 a, u32 b, u32 c);
s32 grandia_load(u32 idx, u32 off, u8 *dest, u32 size);

/* Original kernel functions (hooks.S trampolines on the Saturn, mocks on the host). */
s32 k_lookup(const char *name);
s32 k_open(const char *name);
s32 k_request(u32 h, u32 n);
s32 k_avail(u32 h);
s32 k_fetch(u32 h, u32 pos, u32 max, u8 *dest);
s32 k_peek(u32 h, u32 pos, u32 max, u8 *dest);
s32 k_direct(u32 h, u32 a, u32 b, u32 c);
s32 k_skip(u32 h, u32 a, u32 b, u32 c);
s32 k_load(u32 idx, u32 off, u8 *dest, u32 size);

#ifdef GRANDIA_HOST
extern u32 host_fad[20], host_size[20], host_pos[20];
u32 host_dir_fad(u32 idx);
u32 host_dir_size(u32 idx);
#define K_FAD(h) host_fad[h]
#define K_SIZE(h) host_size[h]
#define K_POS(h) host_pos[h]
#define K_DIR_FAD(i) host_dir_fad(i)
#define K_DIR_SIZE(i) host_dir_size(i)
#else
/* Kernel handle tables (20 entries each) and the current directory cache. */
#define K_FAD(h) (((volatile u32 *)0x06006E50u)[h])    /* file FAD | 0x00800000 */
#define K_SIZE(h) (((volatile u32 *)0x06006EA0u)[h])   /* file size in bytes */
#define K_POS(h) (((volatile u32 *)0x06006EF0u)[h])    /* sector offset of the next request */
#define K_DIR_ENTRY(i) ((const volatile u32 *)(((const volatile u32 *)(*(const volatile u32 *)0x06006E28u))[2] + 16u * (i)))
#define K_DIR_FAD(i) (K_DIR_ENTRY(i)[2] & 0x00FFFFFFu)
#define K_DIR_SIZE(i) (K_DIR_ENTRY(i)[3])
#endif
#endif
