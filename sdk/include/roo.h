#ifndef ROO_TRANSLATION_SDK_H
#define ROO_TRANSLATION_SDK_H
/* Freestanding SH-2 headers: no firmware checkout or C library is required. */
typedef unsigned char roo_u8;
typedef unsigned short roo_u16;
typedef unsigned int roo_u32;
typedef __SIZE_TYPE__ roo_size;
typedef char roo_requires_32_bit_words[sizeof(roo_u32)==4 ? 1 : -1];

#define ROO_BLOB_BASE 0x02800000u
#define ROO_BLOB_LIMIT 0x00800000u
#define ROO_BOOT_STARTED 0x53545254u
#define ROO_BOOT_DONE 0x444f4e45u

/* Filled by the ELF packager only when the optional SDK startup is linked.
 * All fields are native big-endian SH-2 data, not container byte order.
 * user[] is available for a contributor's own diagnostics. */
struct roo_boot_info {
    roo_u32 magic, size;
    roo_u32 game_entry, blob_size;
    roo_u8 original_entry[12];
    roo_u32 physical_disc;
    volatile roo_u32 status;
    volatile roo_u32 user[3];
};
typedef char roo_boot_info_requires_48_bytes[sizeof(struct roo_boot_info)==48 ? 1 : -1];
extern struct roo_boot_info roo_boot_info;

/* Optional SDK startup calls your program once before the original game entry.
 * Own all game-specific code/data in your project. Return to resume the game;
 * install hooks here if your translation needs to run later in the session. */
void roo_main(void);

/* Optional helpers. A mismatch writes nothing; no game addresses are assumed.
 * Later code patches must purge the master SH-2 cache before executing them.
 * Startup purges it automatically after roo_main returns. */
int roo_patch_bytes(volatile void *destination, const void *expected,
                    const void *replacement, roo_size size);
void roo_cache_purge(void);
#endif
