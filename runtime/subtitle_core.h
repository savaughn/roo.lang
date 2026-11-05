#ifndef ROO_SUBTITLE_CORE_H
#define ROO_SUBTITLE_CORE_H
/* Freestanding SH-2 toolchains may have no C library headers. */
typedef unsigned int subtitle_u32;
typedef char subtitle_u32_must_be_32_bits[sizeof(subtitle_u32)==4 ? 1 : -1];
#define SUBTITLE_ADAPTER_ABI 1u
#define SUBTITLE_BLOB_LIMIT 0x800000u

/* No hardware addresses or file-container assumptions. Caller supplies a loaded
 * memory region; offsets and complete extent are checked before any table read.
 * Layout is independently versioned: 1 rows only, 2 rows plus movie index. */
struct subtitle_table {
    const unsigned char *bytes;
    subtitle_u32 length, rows, movies, index;
};
int subtitle_table_init(struct subtitle_table *, const void *blob,
                        subtitle_u32 blob_length, subtitle_u32 offset,
                        subtitle_u32 table_length, unsigned layout);
subtitle_u32 subtitle_movie_cue(const struct subtitle_table *, const char *name);
const char *subtitle_row(const struct subtitle_table *, subtitle_u32 cue, subtitle_u32 frame);

/* begin reserves resources before the original player starts streaming. update
 * accepts a NUL-terminated validated caption (<=63 bytes), or NULL for a gap.
 * It runs once per changed movie frame, even for unchanged text: a backend may
 * need to reassert display state. end restores all resources, including after
 * a failed start. One player only; opening a replacement aborts the old one. */
struct subtitle_renderer {
    unsigned abi;
    void *context;
    int (*begin)(void *);
    void (*update)(void *, const char *);
    void (*end)(void *);
};
struct subtitle_session {
    const struct subtitle_table *table;
    const struct subtitle_renderer *renderer;
    const void *player;
    subtitle_u32 cue, previous_clock, elapsed;
    unsigned prepared, playing, drawn;
};
void subtitle_session_init(struct subtitle_session *, const struct subtitle_table *,
                           const struct subtitle_renderer *);
int subtitle_open(struct subtitle_session *, const char *movie);
int subtitle_start(struct subtitle_session *, const void *player, subtitle_u32 clock);
/* Counter wraps modulo 2^32; a delta >=2^31 is a reset/backwards sample and
 * aborts. Paused samples advance the origin but freeze elapsed caption time.
 * Adapters must sample through pause/resume, and abort/reopen on seek/skip. */
int subtitle_tick(struct subtitle_session *, const void *player, subtitle_u32 clock, int paused);
void subtitle_end(struct subtitle_session *);
void subtitle_abort(struct subtitle_session *);
#endif
