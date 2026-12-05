#include "subtitles.h"
#include "../../../runtime/font_latin.h"

/* Rayearth's proportional Latin glyphs, drawn into Evangelion's native
 * 32-bit movie bitmap after its transfer callback. */
static const unsigned char *glyph(unsigned code)
{
    const unsigned char *font = font_latin;
    unsigned lo = 0, hi = (font[0] << 8) | font[1];
    while (lo < hi) {
        unsigned mid = (lo + hi) >> 1;
        const unsigned char *entry = font + 2 + mid * 5;
        unsigned key = (entry[0] << 8) | entry[1];
        if (key < code) lo = mid + 1;
        else if (key > code) hi = mid;
        else return font + ((entry[2] << 16) | (entry[3] << 8) | entry[4]);
    }
    return 0;
}

enum { LINE = EVA_LINE_ROWS, PAD = EVA_PAD };

static void prepare_line(struct eva_caption *c, const char *first, const char *last,
                         unsigned row, unsigned bitmap_width)
{
    const unsigned char **glyphs = c->glyphs[c->count];
    const char *p;
    unsigned count = 0, width = 0, left;

    for (p = first; p != last && count < EVA_MAX_GLYPHS; ++p) {
        const unsigned char *g = glyph((unsigned char)*p);
        if (!g) return;
        glyphs[count++] = g;
        width += g[0];
    }
    if (p != last || !width || width + 2 * PAD + 2 > bitmap_width) return;
    left = (bitmap_width - width) / 2;
    c->region[c->count].row = row;
    c->region[c->count].x = left - PAD;
    c->region[c->count].count = width + 2 * PAD;
    c->region[c->count].rows = LINE;
    c->left[c->count] = left;
    c->nglyphs[c->count] = count;
    ++c->count;
}

unsigned eva_prepare_caption(struct eva_caption *c, const char *text,
                             unsigned width, unsigned height)
{
    const char *end = text, *split = 0;
    unsigned top = height - EVA_BOTTOM_MARGIN - EVA_BAND_ROWS;

    c->count = 0;
    if (width > 320u) return 0;
    for (; *end; ++end)
        if (*end == '|') split = end;
    if (split) {
        prepare_line(c, text, split, top, width);
        prepare_line(c, split + 1, end, top + LINE, width);
    } else {
        prepare_line(c, text, end, top + LINE, width);
    }
    return c->count;
}

void eva_paint_caption(const struct eva_caption *c, unsigned *pixels, unsigned stride)
{
    unsigned n, row, i;

    for (n = 0; n < c->count; ++n) {
        const struct eva_region *r = &c->region[n];
        unsigned right = r->x + r->count, left = c->left[n];

        for (row = 0; row < r->rows; ++row) {
            unsigned *p = pixels + (r->row + row) * stride + r->x;
            unsigned k = r->count;
            do *p++ = 0x80000000u; while (--k);
        }
        for (i = 0; i < c->nglyphs[n]; ++i) {
            const unsigned char *g = c->glyphs[n][i];
            unsigned w = g[1] >> 4, h = g[1] & 15;
            unsigned gx = left + (g[2] >> 4), gy = g[2] & 15;
            unsigned msb = w > 8 ? 15u : 7u;
            for (row = 0; row < h && gy + row < LINE; ++row) {
                unsigned bits = w > 8 ? (g[3 + row * 2] << 8) | g[4 + row * 2] : g[3 + row];
                unsigned *p = pixels + (r->row + gy + row) * stride + gx;
                unsigned col;
                for (col = 0; col < w && gx + col < right; ++col)
                    if (bits & (1u << (msb - col)))
                        p[col] = 0x80ffffffu;
            }
            left += g[0];
        }
    }
}

unsigned eva_save_regions(const struct eva_region *r, unsigned count,
                          const unsigned *pixels, unsigned stride, unsigned *save)
{
    unsigned *start = save, n, row;

    for (n = 0; n < count; ++n)
        for (row = 0; row < r[n].rows; ++row) {
            const unsigned *p = pixels + (r[n].row + row) * stride + r[n].x;
            unsigned k = r[n].count;
            do *save++ = *p++; while (--k);
        }
    return save - start;
}

void eva_restore_regions(const struct eva_region *r, unsigned count,
                         unsigned *pixels, unsigned stride, const unsigned *save)
{
    unsigned n, row;

    for (n = 0; n < count; ++n)
        for (row = 0; row < r[n].rows; ++row) {
            unsigned *p = pixels + (r[n].row + row) * stride + r[n].x;
            unsigned k = r[n].count;
            do *p++ = *save++; while (--k);
        }
}
