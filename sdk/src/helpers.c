#include "roo.h"
int roo_patch_bytes(volatile void *destination, const void *expected,
                    const void *replacement, roo_size size)
{
    volatile roo_u8 *d=destination;
    const roo_u8 *e=expected, *r=replacement;
    roo_size i;
    for(i=0;i<size;i++) if(d[i]!=e[i]) return 0;
    for(i=0;i<size;i++) d[i]=r[i];
    return 1;
}
void roo_cache_purge(void)
{
    volatile roo_u8 *ccr=(volatile roo_u8 *)0xfffffe92u;
    *ccr|=0x10;
}
/* GCC may emit these for structure copies/initializers even in freestanding
 * code. Link this small library optionally; projects may supply their own. */
void *memcpy(void *destination, const void *source, roo_size size)
{
    roo_u8 *d=destination;
    const roo_u8 *s=source;
    roo_size i;
    for(i=0;i<size;i++) d[i]=s[i];
    return destination;
}
void *memset(void *destination, int value, roo_size size)
{
    roo_u8 *d=destination;
    roo_size i;
    for(i=0;i<size;i++) d[i]=(roo_u8)value;
    return destination;
}
void *memmove(void *destination, const void *source, roo_size size)
{
    roo_u8 *d=destination;
    const roo_u8 *s=source;
    roo_size i;
    if((roo_size)d<(roo_size)s) for(i=0;i<size;i++) d[i]=s[i];
    else for(i=size;i>0;i--) d[i-1]=s[i-1];
    return destination;
}
