#include "roo.h"
/* This builds a boot smoke test, not a translation of an unknown game.
 * Replace it with your own game-specific code and translated assets.
 * Arrays/fonts/binary objects linked into this ELF remain in cartridge RAM.
 * No renderer, movie lifecycle, asset format or adapter framework is required. */
static const char translation[]="Hello from a translation pack";
static volatile roo_u32 initialized_data=0x12345678u;
static volatile roo_u32 zeroed_data[4];
void roo_main(void)
{
    /* Prove linked read-only data, initialized data and BSS are available. */
    const volatile char *text=translation;
    roo_boot_info.user[0]=(roo_u8)text[0];
    roo_boot_info.user[1]=initialized_data;
    roo_boot_info.user[2]=zeroed_data[0];
    /* Install this game's verified text/graphics/asset hooks here. */
}
