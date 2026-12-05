/* Illustrated diary pages on a real disc.
 *
 * A diary page is a compressed 320x224 picture with the writing drawn in
 * (games/rayearth/diary/README.md). The English files are recompressed
 * pictures and differ from the Japanese ones almost everywhere, too much for
 * the difference table. So the Japanese file is left alone, the game
 * decompresses the page it wants, and this code then writes the English
 * pixels of that page over the result.
 *
 * The game loads a whole ENIKKI file to a fixed buffer (0x002c321c: entry
 * count, entry sizes, entries) and decompresses one entry through a jump
 * whose target is a literal (0x0603aee4 in V1.007). disc_install() checks
 * that literal and points it here.
 *
 * Page table, big-endian, built by tools/build_disc.py:
 *   u32 'RDRY', u32 file count
 *   per file: u32 entry count, u32 size of entry 0, u32 size of entry 1,
 *             u32 offset of that file's page offsets
 *   page offsets: entry count x u32, 0 for a page with no change
 *   page: tokens applied to the 71,680 pixel bytes that follow the 16-byte
 *     header and the 512-byte palette:
 *       00..7f        skip n + 1 bytes
 *       80..bf        copy the next n - 0x7f bytes
 *       c0..fe, v     write v, n - 0xbe times
 *       ff, hi, lo    skip hi:lo bytes; 0 ends the page
 * Offsets are from the start of the table. A file is recognised by its entry
 * count and first two entry sizes, which are unique among the diary files.
 */
#include "../movie-runtime/addresses.h"
typedef unsigned char u8;
typedef unsigned int u32;

extern const u8 disc_diary[];

#define DIARY_PIXELS 71680u
#define DIARY_PIXEL_OFFSET 528u
#define DIARY_MAX_ENTRIES 16u

/* Read by emulator checks through a memory dump. */
struct diary_status {
    u32 magic;      /* 'RDRY' */
    u32 calls;      /* decompress calls through the hook */
    u32 pages;      /* pages rewritten */
    u32 bytes;      /* pixel bytes written */
    u32 errors;     /* a token ran past the page */
    u32 last;       /* file index << 8 | entry of the last page rewritten */
};
struct diary_status diary_status = { 0x52445259u, 0, 0, 0, 0, 0 };

static u32 be32(const u8 *p)
{
    return ((u32)p[0] << 24) | ((u32)p[1] << 16) | ((u32)p[2] << 8) | p[3];
}

static void apply(u8 *pixels, const u8 *t)
{
    u32 at = 0;
    for (;;) {
        u32 c = *t++, n;
        if (c < 0x80) {
            at += c + 1;
        } else if (c == 0xff) {
            n = ((u32)t[0] << 8) | t[1];
            t += 2;
            if (!n) return;
            at += n;
        } else if (c < 0xc0) {
            n = c - 0x7f;
            if (at + n > DIARY_PIXELS) break;
            diary_status.bytes += n;
            while (n--) pixels[at++] = *t++;
        } else {
            u8 v = *t++;
            n = c - 0xbe;
            if (at + n > DIARY_PIXELS) break;
            diary_status.bytes += n;
            while (n--) pixels[at++] = v;
        }
        if (at > DIARY_PIXELS) break;
    }
    diary_status.errors++;
}

/* The game's call: r4 destination, r5 compressed entry. The original returns
 * the end of what it wrote; callers get the same value. */
u8 *diary_decompress(u8 *dest, const u8 *src)
{
    typedef u8 *(*decompress_fn)(u8 *, const u8 *);
    u8 *end = ((decompress_fn)RAY_DIARY_DECOMP)(dest, src);
    const u8 *file = (const u8 *)RAY_DIARY_FILE;
    u32 count = be32(file), entry, files, i;
    const u8 *at;

    diary_status.calls++;
    if (count < 2 || count > DIARY_MAX_ENTRIES || be32(disc_diary) != 0x52445259u) return end;
    at = file + 4 + 4 * count;
    for (entry = 0; entry < count && at != src; entry++)
        at += be32(file + 4 + 4 * entry);
    if (entry == count) return end;          /* not an entry of the loaded diary file */
    files = be32(disc_diary + 4);
    for (i = 0; i < files; i++) {
        const u8 *row = disc_diary + 8 + 16 * i;
        if (be32(row) == count && be32(row + 4) == be32(file + 4) && be32(row + 8) == be32(file + 8)) {
            u32 page = be32(disc_diary + be32(row + 12) + 4 * entry);
            if (page) {
                apply(dest + DIARY_PIXEL_OFFSET, disc_diary + page);
                diary_status.pages++;
                diary_status.last = (i << 8) | entry;
            }
            break;
        }
    }
    return end;
}
