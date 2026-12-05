/* Program addresses for the two Japanese pressings of GS-9018.
 *
 * V1.007 (Redump "(4M)") is the default. V1.006 (Redump "(Genteiban) (1M)"
 * and "(2M, 3M)", one data track for both) is selected with -DRAYEARTH_V1006.
 * The two programs hold the same code at shifted addresses: every routine
 * named here was compared word for word (build/rayearth/realdisc/research/
 * cmp_rev.py) and differs only in the literals that moved with it. Game code
 * near the movie loop moved by -192, the message renderer by -104, and the
 * SGL/SBL libraries and their data by -108. Never derive one revision's
 * address from the other's by a delta in a build; list it here.
 *
 * Plain numbers, so the file serves C and preprocessed assembly alike.
 * text.c does not include this file: a host test rewrites its V1.007
 * literals, so tools/build_disc.py compiles a retargeted copy for V1.006.
 *
 * One pack for both pressings (docs/MULTI_REVISION_PACKS.md) is built with
 * -DRAYEARTH_MULTI. tools/build_disc.py then writes ray_multi.h and
 * ray_table.c from the two blocks below: each RAY_* name becomes a read of
 * the row the firmware's variant word selects, and RAYF_* its column. The
 * blocks below stay the only place an address is written down.
 */
#ifndef RAYEARTH_ADDRESSES_H
#define RAYEARTH_ADDRESSES_H

#ifdef RAYEARTH_MULTI
#include "ray_multi.h"
#else
#ifdef RAYEARTH_V1006

/* Movie loop: four call-target literals and the routines they name. */
#define RAY_SITE_MOVIE_OPEN     0x0602d0e0
#define RAY_SITE_MOVIE_START    0x0602d218
#define RAY_SITE_MOVIE_STATUS   0x0602d230
#define RAY_SITE_MOVIE_DESTROY  0x0602d23c
#define RAY_MOVIE_OPEN          0x060ac868
#define RAY_MOVIE_START         0x060ac06a
#define RAY_MOVIE_STATUS        0x060ac37e
#define RAY_MOVIE_DESTROY       0x060abb18
#define RAY_MOVIE_CLOCK         0x060bc98c
#define RAY_VDP2_SHADOW_000     0x060ba864
#define RAY_VDP2_SHADOW_0E0     0x060bb760
#define RAY_VDP2_SHADOW_100     0x060bb77e

/* Message glyph renderer, the routines it calls and the data it uses. */
#define RAY_SITE_TEXT_GLYPH     0x0603bdcc
#define RAY_TEXT_NEW_LINE       0x0603bd78
#define RAY_TEXT_PREPARE        0x0603bd4a
#define RAY_TEXT_PLACE          0x0603bbf6
#define RAY_SPRITE_LOAD         0x060a798e
#define RAY_FREE_GLYPHS         0x0609ef10
#define RAY_GLYPH_BASE          0x0609ef06
#define RAY_GLYPH_BOUNDS        0x0609e874
#define RAY_TEXT_RETURN_SHORT   0x0603bfc0
#define RAY_TEXT_RETURN_LONG    0x0603c020
#define RAY_SITE_TEXT_PUSH      0x0603bf9c
#define RAY_SITE_TEXT_SHORT     0x0603bfac
#define RAY_SITE_TEXT_LONG      0x0603bffc

/* SBL file library. */
#define RAY_GFS_FREAD           0x060accb4
#define RAY_GFS_FREAD_RESUME    0x060accc0
#define RAY_GFS_TELL            0x060aca6c
#define RAY_SITE_GFS_LOAD_INFO  0x060acc4a
#define RAY_SITE_GFS_LOAD_CALL  0x060acc86

/* Diary page decompressor: its call-target literal, the routine, the literal
 * beside it that names the loaded file's size table, and the file buffer. */
#define RAY_SITE_DIARY_DECOMP   0x0603ae7c
#define RAY_DIARY_DECOMP        0x060a1c82
#define RAY_SITE_DIARY_TABLE    0x0603ae70
#define RAY_DIARY_FILE          0x002c321c

#else /* GS-9018 V1.007 */

#define RAY_SITE_MOVIE_OPEN     0x0602d1a0
#define RAY_SITE_MOVIE_START    0x0602d2d8
#define RAY_SITE_MOVIE_STATUS   0x0602d2f0
#define RAY_SITE_MOVIE_DESTROY  0x0602d2fc
#define RAY_MOVIE_OPEN          0x060ac8d4
#define RAY_MOVIE_START         0x060ac0d6
#define RAY_MOVIE_STATUS        0x060ac3ea
#define RAY_MOVIE_DESTROY       0x060abb84
#define RAY_MOVIE_CLOCK         0x060bc9f8
#define RAY_VDP2_SHADOW_000     0x060ba8d0
#define RAY_VDP2_SHADOW_0E0     0x060bb7cc
#define RAY_VDP2_SHADOW_100     0x060bb7ea

#define RAY_SITE_TEXT_GLYPH     0x0603be34
#define RAY_TEXT_NEW_LINE       0x0603bde0
#define RAY_TEXT_PREPARE        0x0603bdb2
#define RAY_TEXT_PLACE          0x0603bc5e
#define RAY_SPRITE_LOAD         0x060a79fa
#define RAY_FREE_GLYPHS         0x0609ef7c
#define RAY_GLYPH_BASE          0x0609ef72
#define RAY_GLYPH_BOUNDS        0x0609e8e0
#define RAY_TEXT_RETURN_SHORT   0x0603c028
#define RAY_TEXT_RETURN_LONG    0x0603c088
#define RAY_SITE_TEXT_PUSH      0x0603c004
#define RAY_SITE_TEXT_SHORT     0x0603c014
#define RAY_SITE_TEXT_LONG      0x0603c064

#define RAY_GFS_FREAD           0x060acd20
#define RAY_GFS_FREAD_RESUME    0x060acd2c
#define RAY_GFS_TELL            0x060acad8
#define RAY_SITE_GFS_LOAD_INFO  0x060accb6
#define RAY_SITE_GFS_LOAD_CALL  0x060accf2

#define RAY_SITE_DIARY_DECOMP   0x0603aee4
#define RAY_DIARY_DECOMP        0x060a1cee
#define RAY_SITE_DIARY_TABLE    0x0603aed8
#define RAY_DIARY_FILE          0x002c321c

#endif
#endif /* RAYEARTH_MULTI */
#endif
