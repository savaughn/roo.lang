/* Grandia physical-disc pack: install the kernel hooks at the game's entry.
 *
 * Runs once before the Japanese first-read program `0`. The game's CD kernel
 * is the IP, already in RAM at 0x06002000. Nothing is patched unless all of
 * these hold: the table image is the expected format, the kernel's code
 * regions have the recorded checksum, and every hook site still holds the
 * Japanese bytes. Then each site gets a jump to its stub in cartridge RAM.
 * If any check fails the game runs as the untouched Japanese disc.
 *
 * It also sets byte 0x06000D70 to 1, the one lasting effect of the fan splash
 * program that the pack leaves out: the fan map hook in BIN/FDATA.BIN resets
 * the console when it is not 1 (see ../README.md). No Japanese file reads it. */
#include "roo.h"
typedef roo_u8 u8;
typedef roo_u32 u32;
typedef int s32;
#include "disc.h"
#include "gen.h"

extern const u8 grandia_table_image[];
extern const u8 grandia_sites[];    /* per site: u32 address, u32 length, u32 stub, 12 original bytes; ends with 0 */
#define FAN_SPLASH_FLAG ((volatile u8 *)0x06000D70u)
#define UNCACHED 0x20000000u

static u32 kernel_sum(void)
{
    static const u32 ranges[] = { KERNEL_RANGES };
    u32 s = 0, i;
    const u32 *p;
    for (i = 0; i < sizeof ranges / sizeof ranges[0]; i += 2)
        for (p = (const u32 *)ranges[i]; p < (const u32 *)ranges[i + 1]; p++)
            s = (s << 1 | s >> 31) ^ *p;
    return s;
}

void roo_main(void)
{
    const u8 *s;
    u32 i;
    grandia_stats.magic = 0x47524458u;          /* "GRDX": refused, until proven otherwise */
    roo_boot_info.user[0] = grandia_stats.magic;
    if (!grandia_tables(grandia_table_image)) {
        grandia_stats.refused = 3;
        return;
    }
    if (kernel_sum() != KERNEL_SUM) {
        grandia_stats.refused = 1;
        return;
    }
    for (s = grandia_sites; *(const u32 *)s; s += 24) {
        const volatile u8 *at = (const volatile u8 *)*(const u32 *)s;
        for (i = 0; i < ((const u32 *)s)[1]; i++)
            if (at[i] != s[12 + i]) {
                grandia_stats.refused = 2;
                grandia_stats.last_arg = (u32)at;
                return;
            }
    }
    for (s = grandia_sites; *(const u32 *)s; s += 24) {
        u32 addr = *(const u32 *)s, stub = ((const u32 *)s)[2];
        volatile roo_u16 *w = (volatile roo_u16 *)(addr | UNCACHED);
        *w++ = 0xD001;                          /* mov.l @(4,pc),r0 */
        *w++ = 0x402B;                          /* jmp @r0 */
        *w++ = 0x0009;                          /* nop (delay slot) */
        if (!(addr & 2))
            *w++ = 0x0009;                      /* pad so the literal is long-aligned */
        *w++ = (roo_u16)(stub >> 16);
        *w = (roo_u16)stub;
    }
    *FAN_SPLASH_FLAG = 1;
    grandia_stats.magic = 0x47524453u;          /* "GRDS": hooks installed */
    roo_boot_info.user[0] = grandia_stats.magic;
    roo_boot_info.user[1] = GRANDIA_DISC;
}
