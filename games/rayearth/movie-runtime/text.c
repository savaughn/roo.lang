/* GS-9018 V1.007 message glyph renderer, at 0x0603be34 in the original.
 * RVW1 fonts carry one advance byte per glyph immediately before an eight-byte
 * footer at the font offset. Zero means the original fixed-width behavior.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed short s16;

#define WORD(p, offset) (*(volatile s16 *)((u8 *)(p) + (offset)))
#define LONG(p, offset) (*(volatile u32 *)((u8 *)(p) + (offset)))
#define BYTE(p, offset) (*(volatile signed char *)((u8 *)(p) + (offset)))

static u32 be32(const u8 *p)
{
    return ((u32)p[0] << 24) | ((u32)p[1] << 16) | ((u32)p[2] << 8) | p[3];
}

static u32 glyph_advance(const u8 *message, u32 code)
{
    u32 font = be32(message + 4);
    u32 end = be32(message + 8);
    const u8 *footer;
    u32 count, width;
    if (code < 33 || font < 8 || end < font) return 0;
    footer = message + font - 8;
    if (be32(footer) != 0x52565731u) return 0;
    count = be32(footer + 4);
    if (!count || count > 479 || end - font != count * 128 ||
        font < count + 8 || code - 33 >= count) return 0;
    width = footer[(int)(code - 33) - (int)count];
    return width <= 16 ? width : 0;
}

void text_glyph(void *window, s16 code, s16 tile_width, s16 tile_height)
{
    u8 *message = (u8 *)LONG(window, 116);
    int width = glyph_advance(message, (u16)code);

    /* Keep the original texture dimensions. Only the pen and the wrap test
     * use the English advance, so narrow glyphs are drawn without scaling. */
    if (WORD(window, 4) + WORD(window, 20) + (width ? width : tile_width) >
        WORD(window, 8) + 1)
        ((void (*)(void *))0x0603bde0u)(window);
    ((void (*)(void *))0x0603bdb2u)(window);

    if (code != 32) {
        volatile u8 **free_glyphs = (volatile u8 **)0x0609ef7cu;
        u8 id;
        volatile s16 *bounds;
        s16 x, y;
        const u8 *bitmap = message + be32(message + 4) + (code - 33) * 128;
        *free_glyphs -= 1;
        id = **free_glyphs;
        ((u8 *)window)[35 + WORD(window, 28)] = id;
        WORD(window, 28) += 1;
        ((void (*)(int, int, int, int, int, const void *))0x060a79fau)(
            *(volatile s16 *)0x0609ef72u + id, 0, 0x52e0, 16, 16, bitmap);
        bounds = (volatile s16 *)(0x0609e8e0u + id * 8);
        x = WORD(window, 20);
        y = WORD(window, 30) + WORD(window, 22) - tile_height;
        bounds[0] = x;
        bounds[1] = y;
        bounds[2] = x + tile_width - 1;
        bounds[3] = y + tile_height - 1;
        if (BYTE(window, 0) < 4)
            ((void (*)(void *, int))0x0603bc5eu)(window, BYTE(window, 1));
    }
    WORD(window, 20) += width ? width : WORD(window, 32);
}
