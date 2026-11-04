/* GS-9018 V1.007 only. Hook the movie loop, never the interrupt vector.
 * The builder verifies the four original call-target literals before patching.
 */
typedef unsigned long u32;
extern void overlay_prepare(void);
extern void overlay_finish(void);
extern void overlay_register_source(unsigned short (*source)(unsigned));
extern void overlay_frame(u32 id, u32 frame);

/* Set by entry.S from the pack's subtitle table pointer. */
extern volatile u32 subtitle_table_address;

/* Subtitle table layout: u32 row count, rows of 76 bytes, then u32 movie
 * count and movie records of u32 cue ID plus a 16-byte NUL-padded name. */
#define MOVIE_RECORD 20
#define MOVIE_NAME 16

static int opening;
static int playing;
static u32 start_frame;
static u32 last_draw_frame;
static u32 cue;

/* Incremented by the game's existing CPK_VblIn, in Saturn work RAM. */
static u32 movie_clock(void)
{
	return *(volatile u32 *)0x060bc9f8u;
}

static u32 be32(const unsigned char *p)
{
	return ((u32)p[0]<<24)|((u32)p[1]<<16)|((u32)p[2]<<8)|p[3];
}

/* Returns the cue the pack assigns to this movie name, or 0 when the movie
 * has no subtitles. Movies without a track are simply absent from the index. */
u32 movie_cue_in_table(const unsigned char *table, const char *name)
{
	u32 count, movies;
	const unsigned char *index;
	if(!table) return 0;
	count=be32(table);
	index=table+4+count*76;
	movies=be32(index);
	for(u32 i=0; i<movies; i++){
		const unsigned char *record=index+4+i*MOVIE_RECORD;
		const char *want=(const char *)record+4;
		u32 j=0;
		while(j<MOVIE_NAME && name[j] && name[j]==want[j]) j++;
		if(j<MOVIE_NAME && !name[j] && !want[j]) return be32(record);
	}
	return 0;
}

/* entry.S calls this instead of vblank_install. */
/* Exact GS-9018 V1.007 SGL register shadows. The original copy loops at
 * 060a4a18 and 060a4b70 map these RAM blocks to VDP2 000..0df,
 * 0e0..0ef, 0f0..0f7, 0f8..0fd, 100..107, 108..10f, 110..11f.
 * Never read those write-only hardware registers to try to save state. */
static unsigned short movie_register(unsigned off)
{
    if(off<0xe0) return *(volatile unsigned short *)(0x060ba8d0u+off);
    if(off<0xfe) return *(volatile unsigned short *)(0x060bb7ccu+off-0xe0);
    return *(volatile unsigned short *)(0x060bb7eau+off-0x100);
}

void movie_install(void)
{
    overlay_register_source(movie_register);
}

u32 movie_open(const char *name)
{
	if(playing) overlay_finish();
	cue=movie_cue_in_table((const unsigned char *)(u32)subtitle_table_address, name);
	opening=cue!=0;
	playing=0;
	/* Clear the bitmap before CPK creates/starts the streaming movie. */
	if(opening) overlay_prepare();
	return ((u32 (*)(const char *))0x060ac8d4u)(name);
}

void movie_start(void *handle)
{
	((void (*)(void *))0x060ac0d6u)(handle);
	start_frame=movie_clock();
	last_draw_frame=~0u;
	playing=opening;
}

u32 movie_status(void *handle)
{
	u32 status=((u32 (*)(void *))0x060ac3eau)(handle);
	if(playing){
		u32 frame=movie_clock()-start_frame;
		if(frame!=last_draw_frame){
			last_draw_frame=frame;
			overlay_frame(cue, frame);
		}
	}
	return status;
}

void movie_destroy(void *handle)
{
	if(playing) overlay_finish();
	playing=0;
	opening=0;
	((void (*)(void *))0x060abb84u)(handle);
}
