#ifndef EVA_CAPTION_H
#define EVA_CAPTION_H

#define EVA_CAPTION_WIDTH 160u
#define EVA_CAPTION_HEIGHT 20u
#define EVA_CAPTION_BOTTOM_MARGIN 8u

/* Diagnostic label in a decoded 32-bit RGB buffer (0x80BBGGRR words). The
 * movie hook passes the decoder source buffer in work RAM and restores the
 * saved rectangle after the native transfer, preserving the Cinepak delta
 * reference.
 * The only modified rectangle starts at ((width - WIDTH) / 2,
 * height - HEIGHT - BOTTOM_MARGIN) and has dimensions WIDTH by HEIGHT.
 */
void eva_caption_frame(volatile unsigned int *pixels, unsigned stride_bytes,
                       unsigned width, unsigned height);

#endif
