#include "roo.h"
#include "paired_tiles.h"

/* Diagnostic for the T-20115G scenario glyph call at 0x0604f432. */
volatile roo_u32 paired_calls;

void paired_glyph(volatile roo_u32 *destination, roo_u32 token)
{
    const roo_u32 index = (roo_u16)token - 0x0800u;
    if (index < sizeof(paired_tiles) / sizeof(paired_tiles[0])) {
        for (roo_u32 word = 0; word < 24u; ++word)
            destination[word] = paired_tiles[index][word];
        ++paired_calls;
        return;
    }
    ((void (*)(volatile roo_u32 *, roo_u32))0x0603ead2u)(destination, token);
}
