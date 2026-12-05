#ifndef WACH_HOOK_H
#define WACH_HOOK_H
#include "roo.h"
/* One translated PAC section. data points at a complete section image
 * (BE24 stream length followed by the stream) linked into the BLOB.
 * length/fnv identify the ORIGINAL section's stream so the hook can match
 * it wherever the game decodes it from. */
struct wach_section {
    roo_u32 original_length;   /* BE24 value of the original section */
    roo_u32 original_fnv;      /* FNV-1a 32 of the original stream bytes */
    const roo_u8 *data;        /* replacement section image */
    roo_u32 data_length;       /* bytes in the replacement image */
};
extern const struct wach_section wach_sections[];
extern const roo_u32 wach_section_count;
/* Raw (not BPE) data that sits just before a decoded section in the same
 * loaded file. When the trigger section is decoded, the region_length bytes
 * that end back_offset bytes before its source are checked against
 * region_fnv and, if they match, overwritten in place with data. */
struct wach_side {
    roo_u32 trigger_length;    /* BE24 value of the trigger section */
    roo_u32 trigger_fnv;       /* FNV-1a 32 of its stream */
    roo_u32 back_offset;       /* region starts this many bytes before the source */
    roo_u32 region_length;     /* bytes replaced (== data length) */
    roo_u32 region_fnv;        /* FNV-1a 32 of the original region */
    const roo_u8 *data;
};
extern const struct wach_side wach_sides[];
extern const roo_u32 wach_side_count;
/* Extra 16x16 glyphs copied into the decoded font (ASCII.PAC section 0):
 * each block replaces length bytes at byte offset `offset` while those bytes
 * still hash to original_fnv (blank cells for the shop labels, unused kanji
 * for the half-width caption pairs). The font buffer is the destination
 * recorded when the font section is decoded, or WACH_FONT_FIXED; either is
 * used only when its first font_check_length bytes hash to font_check_fnv. */
struct wach_glyph_block {
    roo_u32 offset;
    roo_u32 length;
    const roo_u8 *data;
    roo_u32 original_fnv;
};
/* English BACKUP.PAC (save-memory warnings, raw scenes the decoder never
 * sees): copied over the loaded file when the whole original hashes to
 * raw_backup_fnv. length 0 = none. */
extern const roo_u8 wach_raw_backup[];
extern const roo_u32 wach_raw_backup_length;
extern const roo_u32 wach_raw_backup_fnv;
int wach_install_backup(void);
extern const struct wach_glyph_block wach_glyph_blocks[];
extern const roo_u32 wach_glyph_block_count;   /* 0 = none */
extern const roo_u32 wach_font_trigger_length;
extern const roo_u32 wach_font_trigger_fnv;
extern const roo_u32 wach_font_check_length;
extern const roo_u32 wach_font_check_fnv;
const roo_u8 *wach_select_section(const roo_u8 *source, roo_u8 *destination);
int wach_install_hook(void);
int wach_install_weather(void);
void wach_draw_weather(roo_u32 index);
#endif
