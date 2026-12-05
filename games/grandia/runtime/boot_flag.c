#include "roo.h"
/* Grandia disc 1 (T-4507G V1.002): replace the fan splash program's one lasting
 * side effect. The fan v1.0.1 splash ends by writing 1 to byte 0x06000D70
 * before it jumps to the Japanese first-read program. The fan map-variant hook
 * in BIN/FDATA.BIN (run at 0x0020FC80 from FIELD.BIN) checks that byte on every
 * map load through that call site and jumps to BIOS 0x186C with a reset stack
 * when it is not 1. The pack keeps the Japanese `0` (no splash), so this
 * runtime sets the byte before the game starts. A normal Japanese boot leaves
 * it 0 and no Japanese file references it. */
#define FAN_SPLASH_FLAG ((volatile roo_u8 *)0x06000D70u)
void roo_main(void)
{
    *FAN_SPLASH_FLAG = 1;
    roo_boot_info.user[0] = 0x47524431u; /* "GRD1": flag set */
}
