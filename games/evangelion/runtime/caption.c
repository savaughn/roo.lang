#include "caption.h"

enum {
    GLYPH_WIDTH = 5,
    GLYPH_HEIGHT = 7,
    GLYPH_ADVANCE = 6,
    SCALE = 2,
    PADDING = 3
};

/* Independently drawn 5 by 7 glyphs, in display order: ROO.LANG TEST. */
static const unsigned char label[][GLYPH_HEIGHT] = {
    {30, 17, 17, 30, 20, 18, 17}, /* R */
    {14, 17, 17, 17, 17, 17, 14}, /* O */
    {14, 17, 17, 17, 17, 17, 14}, /* O */
    { 0,  0,  0,  0,  0,  0,  4}, /* . */
    {16, 16, 16, 16, 16, 16, 31}, /* L */
    {14, 17, 17, 31, 17, 17, 17}, /* A */
    {17, 25, 25, 21, 19, 19, 17}, /* N */
    {14, 17, 16, 23, 17, 17, 14}, /* G */
    { 0,  0,  0,  0,  0,  0,  0}, /* space */
    {31,  4,  4,  4,  4,  4,  4}, /* T */
    {31, 16, 16, 30, 16, 16, 31}, /* E */
    {15, 16, 16, 14,  1,  1, 30}, /* S */
    {31,  4,  4,  4,  4,  4,  4}, /* T */
};

#define LABEL_LENGTH (sizeof(label) / sizeof(label[0]))

typedef char caption_width_check[
    EVA_CAPTION_WIDTH == ((LABEL_LENGTH - 1) * GLYPH_ADVANCE + GLYPH_WIDTH) * SCALE + 2 * PADDING ? 1 : -1];
typedef char caption_height_check[
    EVA_CAPTION_HEIGHT == GLYPH_HEIGHT * SCALE + 2 * PADDING ? 1 : -1];

void eva_caption_frame(volatile unsigned int *pixels, unsigned stride_bytes,
                       unsigned width, unsigned height)
{
    unsigned stride, x, y, character, row, column;
    volatile unsigned int *rect;

    /* Limit addresses to the 512 by 512 native bitmap layout. */
    if (!pixels || (stride_bytes & 3u) || stride_bytes > 512u * 4u ||
        width < EVA_CAPTION_WIDTH || width > stride_bytes / 4u ||
        height < EVA_CAPTION_HEIGHT + EVA_CAPTION_BOTTOM_MARGIN || height > 512u)
        return;

    stride = stride_bytes / 4u;
    x = (width - EVA_CAPTION_WIDTH) / 2u;
    y = height - EVA_CAPTION_HEIGHT - EVA_CAPTION_BOTTOM_MARGIN;
    rect = pixels + y * stride + x;

    for (row = 0; row < EVA_CAPTION_HEIGHT; ++row) {
        volatile unsigned int *line = rect + row * stride;
        for (column = 0; column < EVA_CAPTION_WIDTH; ++column)
            line[column] = 0x80000000u;
    }

    for (row = 0; row < GLYPH_HEIGHT; ++row) {
        volatile unsigned int *line = rect + (PADDING + row * SCALE) * stride + PADDING;
        for (character = 0; character < LABEL_LENGTH; ++character) {
            unsigned bits = label[character][row];
            volatile unsigned int *glyph = line + character * GLYPH_ADVANCE * SCALE;
            for (column = 0; column < GLYPH_WIDTH; ++column) {
                if (bits & 16u) {
                    glyph[column * SCALE] = 0x80ffffffu;
                    glyph[column * SCALE + 1] = 0x80ffffffu;
                    glyph[stride + column * SCALE] = 0x80ffffffu;
                    glyph[stride + column * SCALE + 1] = 0x80ffffffu;
                }
                bits <<= 1;
            }
        }
    }
}
