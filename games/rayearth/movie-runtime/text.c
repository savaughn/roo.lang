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
    if (be32(footer) != 0x52565731u && be32(footer) != 0x52565732u) return 0;
    count = be32(footer + 4);
    if (!count || count > 479 || end - font != count * 128 ||
        font < count + 8 || code - 33 >= count) return 0;
    width = footer[(int)(code - 33) - (int)count];
    if (be32(footer) == 0x52565732u)
        return width == 0 || ((width & 31) && (width & 31) <= 16) ? width : 0;
    return width <= 16 ? width : 0;
}

static int scaled_advance(int width, int tile_width)
{
    width = (width * tile_width + 8) / 16;
    return width < 1 ? 1 : width;
}

/* RVW2 bits: 0..4 advance, 7 whitespace. Tiles never span a space.
 * Scan only bounded glyph codes, never through a scene control or font data.
 * Sum each tile after scaling, exactly as the actual pen does. */
static int word_advance(const u8 *message, u32 flags, const u8 *next, int scale)
{
    const u8 *limit;
    int total = scaled_advance(flags & 31, scale);
    u32 count;
    if (!(flags & 31) || (flags & 128) || !next) return 0;
    limit = message + be32(message + 4);
    if (be32(limit - 8) != 0x52565732u) return 0;
    count = be32(limit - 4);
    limit -= count + 8;
    if (next < message + 12 || next >= limit) return 0;
    for (;;) {
        u32 code;
        if (next >= limit) return 0;
        code = *next++;
        if (code == 0x1c) {
            if (next >= limit) return 0;
            code = 256 + *next++;
        } else if (code < 33) return total;
        flags = glyph_advance(message, code);
        if (flags & 128) return total;
        if (!(flags & 31)) return 0;
        total += scaled_advance(flags & 31, scale);
    }
}

void text_glyph_impl(void *window, s16 code, s16 tile_width, s16 tile_height,
                     const u8 *next)
{
    u8 *message = (u8 *)LONG(window, 116);
    int flags = glyph_advance(message, (u16)code);
    int width = flags & 31;
    int word = word_advance(message, (u32)flags, next, tile_width);

    /* RVW1 advances are measured in the 16-pixel source texture. The game
     * stretches that texture for enlarged dialogue, so the pen and wrap test
     * must use the same horizontal scale as the destination bounds. Keep a
     * nonzero advance when a narrow glyph is reduced below one pixel. */
    if (width) {
        width = scaled_advance(width, tile_width);
    }
    /* Trailing spaces never create a line by themselves. Explicit leading
     * spaces still preserve indentation in static labels and source text. */
    if ((flags & 128) &&
        WORD(window, 4) + WORD(window, 20) + width > WORD(window, 8) + 1) return;
    if (word && word <= WORD(window, 8) + 1 - WORD(window, 4) &&
        WORD(window, 20) && WORD(window, 4) + WORD(window, 20) + word > WORD(window, 8) + 1)
        ((void (*)(void *))0x0603bde0u)(window);
    if (WORD(window, 4) + WORD(window, 20) + (width ? width : tile_width) >
        WORD(window, 8) + 1)
        ((void (*)(void *))0x0603bde0u)(window);
    ((void (*)(void *))0x0603bdb2u)(window);

    if (code != 32 && !(flags & 128)) {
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

#ifndef __sh__
/* Host harness compatibility; SH-2 entry obtains the verified caller cursor. */
void text_glyph(void *window, s16 code, s16 tile_width, s16 tile_height)
{
    text_glyph_impl(window, code, tile_width, tile_height, (const u8 *)0);
}
#endif
