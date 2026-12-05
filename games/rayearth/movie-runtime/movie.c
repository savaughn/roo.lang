/* GS-9018 V1.007 only. Hook the movie loop, never the interrupt vector.
 * The builder verifies the four original call-target literals before patching.
 */
#include "../../../runtime/subtitle_core.h"
#include "addresses.h"
typedef unsigned long u32;
extern const struct subtitle_renderer rayearth_renderer;
extern void overlay_register_source(unsigned short (*source)(unsigned));
extern volatile u32 subtitle_table_address, subtitle_table_length, subtitle_blob_size;
static struct subtitle_table table;
static struct subtitle_session session;

/* Incremented by the game's existing CPK_VblIn, in Saturn work RAM. The
 * original player has no separate pause route in these four verified hooks;
 * its VBlank clock is the current adapter clock, as before. Future pause/seek
 * hooks must pass paused samples or abort/reopen explicitly. */
static subtitle_u32 movie_clock(void)
{
    return *(volatile u32 *)RAY_MOVIE_CLOCK;
}

/* entry.S calls this instead of vblank_install. */
/* Exact GS-9018 V1.007 SGL register shadows. The original copy loops at
 * 060a4a18 and 060a4b70 map these RAM blocks to VDP2 000..0df,
 * 0e0..0ef, 0f0..0f7, 0f8..0fd, 100..107, 108..10f, 110..11f.
 * Never read those write-only hardware registers to try to save state. */
static unsigned short movie_register(unsigned off)
{
    if(off<0xe0) return *(volatile unsigned short *)(RAY_VDP2_SHADOW_000+off);
    if(off<0xfe) return *(volatile unsigned short *)(RAY_VDP2_SHADOW_0E0+off-0xe0);
    return *(volatile unsigned short *)(RAY_VDP2_SHADOW_100+off-0x100);
}

void movie_install(void)
{
    subtitle_u32 address=subtitle_table_address, size=subtitle_blob_size;
    /* Numeric window validation precedes conversion and every table read.
     * Builder/editor supply exact runtime and table extents in BLOB slots. */
    if(address>=0x02800000u && size<=SUBTITLE_BLOB_LIMIT)
        subtitle_table_init(&table,(const void *)0x02800000u,size,
                            address-0x02800000u,subtitle_table_length,2);
    subtitle_session_init(&session,&table,&rayearth_renderer);
    overlay_register_source(movie_register);
}

u32 movie_open(const char *name)
{
    subtitle_open(&session,name);
    /* Clear the bitmap before CPK creates/starts the streaming movie. */
    return ((u32 (*)(const char *))RAY_MOVIE_OPEN)(name);
}

void movie_start(void *handle)
{
    ((void (*)(void *))RAY_MOVIE_START)(handle);
    subtitle_start(&session,handle,movie_clock());
}

u32 movie_status(void *handle)
{
    u32 status=((u32 (*)(void *))RAY_MOVIE_STATUS)(handle);
    subtitle_tick(&session,handle,movie_clock(),0);
    return status;
}

void movie_destroy(void *handle)
{
    subtitle_end(&session);
    ((void (*)(void *))RAY_MOVIE_DESTROY)(handle);
}

/* entry.S retains an unused legacy interrupt trampoline. Never installed by
 * this adapter; supply its link target without linking the legacy renderer. */
void vblank_tick(void) {}
