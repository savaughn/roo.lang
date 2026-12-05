#include "hook.h"
/* SDK startup calls this once before the game's first-read entry runs. The
 * startup purges the master SH-2 cache after it returns. */
void roo_main(void)
{
    roo_boot_info.user[0] = (roo_u32)wach_install_hook();
    roo_boot_info.user[1] = wach_section_count;
    roo_boot_info.user[2] = (roo_u32)wach_install_weather();
    wach_install_backup();  /* result in wach_backup_installed */
}
