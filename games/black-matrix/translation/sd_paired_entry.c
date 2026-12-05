#include "roo.h"

#define NATIVE_RENDERER 0x0603ead2u
#define SCENARIO_RENDERER_LITERAL_UNCACHED 0x2604f4bcu
#define FIRST_PAIRED_TOKEN 0x0800u

extern const roo_u32 bm_paired_tiles[][24];
extern const roo_u32 bm_paired_count;

typedef void (*GlyphRenderer)(volatile roo_u32 *destination, roo_u32 token);

static void render_scenario_glyph(volatile roo_u32 *destination, roo_u32 token)
{
    const roo_u32 index = (roo_u16)token - FIRST_PAIRED_TOKEN;
    if (index < bm_paired_count) {
        for (roo_u32 word = 0; word < 24u; ++word)
            destination[word] = bm_paired_tiles[index][word];
        return;
    }
    ((GlyphRenderer)NATIVE_RENDERER)(destination, token);
}

void roo_main(void)
{
    const roo_u32 original = NATIVE_RENDERER;
    const roo_u32 replacement = (roo_u32)render_scenario_glyph;
    roo_boot_info.user[0] = roo_patch_bytes(
        (volatile void *)SCENARIO_RENDERER_LITERAL_UNCACHED,
        &original, &replacement, sizeof(original));
}
