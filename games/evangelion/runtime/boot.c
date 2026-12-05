#include "roo.h"

int eva_install(void);

void roo_main(void)
{
    /* The same guarded hook is used by image-mode headless verification.
       SDK startup restores the original entry and purges the cache. */
    roo_boot_info.user[0] = (roo_u32)eva_install();
}
