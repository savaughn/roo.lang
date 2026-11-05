/* Legacy VBlank/cue experiment only. Production Rayearth movie builds link
 * runtime/subtitle_core.c and games/rayearth/movie-runtime/renderer.c instead.
 * This legacy path retains its original unbounded table contract; it must not
 * be advertised as an ABI 1 adapter or reused as a generic renderer backend. */
typedef unsigned long u32;
#include "font_latin.h"

extern volatile u32 old_vblank, cue_word_address, overlay_enable, subtitle_table_address;
extern void vblank_handler(void);

static volatile unsigned short *reg(unsigned off)
{
	return (volatile unsigned short *)(0x25f80000u+off);
}

static const unsigned char *glyph(unsigned ch)
{
	const unsigned char *f=font_latin;
	unsigned count=((unsigned)f[0]<<8)|f[1];
	unsigned lo=0, hi=count;
	while(lo<hi){
		unsigned mid=(lo+hi)>>1;
		const unsigned char *p=f+2+mid*5;
		unsigned code=((unsigned)p[0]<<8)|p[1];
		if(code<ch) lo=mid+1; else hi=mid;
	}
	if(lo>=count) return 0;
	const unsigned char *p=f+2+lo*5;
	if((((unsigned)p[0]<<8)|p[1])!=ch) return 0;
	return f+((unsigned)p[2]<<16)+((unsigned)p[3]<<8)+p[4];
}

static void draw_text(const char *text)
{
	volatile unsigned char *vram=(volatile unsigned char *)0x25e60000u;
	unsigned x=56, y=190;
	for(; *text; text++){
		if(*text=='|'){
			x=56; y+=16;
			if(y>208) break;
			continue;
		}
		if(x>=300) continue;
		const unsigned char *g=glyph((unsigned char)*text);
		if(!g){ x+=6; continue; }
		unsigned advance=g[0], w=g[1]>>4, h=g[1]&15;
		unsigned gx=x+(g[2]>>4), gy=y+(g[2]&15);
		for(unsigned row=0; row<h; row++){
			unsigned bits=(w>8)? (((unsigned)g[3+row*2]<<8)|g[4+row*2]) : g[3+row];
			for(unsigned col=0; col<w; col++)
				if(bits & (1u<<((w>8?16:8)-1-col))){
					unsigned p=(gy+row)*512+gx+col;
					vram[p+513]=2;
					vram[p]=1;
				}
		}
		x+=advance;
	}
}

static u32 be32(const unsigned char *p)
{
	return ((u32)p[0]<<24)|((u32)p[1]<<16)|((u32)p[2]<<8)|p[3];
}

static const char *current_subtitle(u32 id, u32 frame)
{
	if(!id || !subtitle_table_address) return 0;
	const unsigned char *table=(const unsigned char *)subtitle_table_address;
	u32 count=be32(table);
	for(u32 i=0; i<count; i++){
		const unsigned char *row=table+4+i*76;
		if(be32(row)==id && frame>=be32(row+4) && frame<be32(row+8))
			return (const char *)(row+12);
	}
	return 0;
}

/* The game supplies RAM shadows: VDP2 display registers are write-only. */
static unsigned short (*original_register)(unsigned);
static const unsigned short changed_registers[]={
    0x18,0x1a,0x1c,0x1e,0x20,0x22,0x28,0x2c,0x3c,
    0x70,0x72,0x74,0x76,0x78,0x7a,0x7c,0x7e,0x98,0x9a,
    0xd0,0xe4,0xe8,0xea,0xec,0xee,
    0xf0,0xf2,0xf4,0xf6,0xf8,0x110
};
static unsigned char saved_bitmap[0x20000];
static unsigned short saved_colors[6];
static int prepared, active;
static const char *last;

void overlay_register_source(unsigned short (*source)(unsigned))
{
    original_register=source;
}

static unsigned short original(unsigned off)
{
    return original_register ? original_register(off) : 0;
}

static void restore_display(void)
{
    volatile unsigned short *cram=(volatile unsigned short *)0x25f00000u;
    /* Disable our layer before restoring its format and palette. Restore
     * BGON last so the game's layers never see a half-restored setup. */
    *reg(0x20)=original(0x20)&~1u;
    for(unsigned i=0;i<sizeof(changed_registers)/sizeof(changed_registers[0]);i++){
        unsigned off=changed_registers[i];
        if(off!=0x20) *reg(off)=original(off);
    }
    for(unsigned i=1;i<6;i++) cram[i]=saved_colors[i];
    *reg(0x20)=original(0x20);
    active=0;
    last=0;
}

/* Reserve and clear the entire bitmap for EACH movie, before streaming.
 * Gameplay/title screens can reuse this VRAM between movies. */
void overlay_prepare(void)
{
    if(prepared || !overlay_enable) return;
    volatile unsigned char *vram=(volatile unsigned char *)0x25e60000u;
    for(unsigned i=0;i<0x20000;i++){
        saved_bitmap[i]=vram[i];
        vram[i]=0;
    }
    prepared=1;
}

void overlay_finish(void)
{
    if(active) restore_display();
    if(prepared){
        volatile unsigned char *vram=(volatile unsigned char *)0x25e60000u;
        for(unsigned i=0;i<0x20000;i++) vram[i]=saved_bitmap[i];
    }
    prepared=0;
    last=0;
}

void overlay_frame(u32 id, u32 frame)
{
    if(!overlay_enable) return;
    const char *line=current_subtitle(id, frame);
    volatile unsigned char *vram=(volatile unsigned char *)0x25e60000u;
    if(!line){
        if(active){
            for(unsigned y=188;y<232;y++)
                for(unsigned x=48;x<304;x++) vram[y*512+x]=0;
            restore_display();
        }
        return;
    }
    overlay_prepare();
    volatile unsigned short *cram=(volatile unsigned short *)0x25f00000u;
    if(!active){
        for(unsigned i=1;i<6;i++) saved_colors[i]=cram[i];
        active=1;
    }
    if((*reg(0x0e)&0x3000)==0x2000){
        cram[2]=0x80ff; cram[3]=0xffff;
        cram[4]=0x8000; cram[5]=0;
    }else{
        cram[1]=0xffff; cram[2]=0x8000;
    }
    if(line!=last){
        for(unsigned y=188;y<232;y++)
            for(unsigned x=48;x<304;x++) vram[y*512+x]=0;
        draw_text(line);
        last=line;
    }
    /* Configure every inherited NBG0 setting that affects bitmap display.
     * In-game scroll, palette offsets, windows and fades must not move or
     * black out the caption layer. Preserve the other layers' fields. */
    *reg(0x18)=0x4444; *reg(0x1a)=0x4444;
    *reg(0x1c)=0x4444; *reg(0x1e)=0x4444;
    *reg(0x22)=original(0x22)&~1u;
    *reg(0x28)=(original(0x28)&0xff00)|0x12;
    *reg(0x2c)=original(0x2c)&0xff00;
    *reg(0x3c)=(original(0x3c)&0xfff0)|3;
    for(unsigned off=0x70;off<0x80;off+=2)
        *reg(off)=(off==0x78 || off==0x7c)?1:0;
    *reg(0x98)=original(0x98)&~3u;
    *reg(0x9a)=original(0x9a)&0xff00;
    *reg(0xd0)=original(0xd0)&0xff00;
    *reg(0xe4)=original(0xe4)&0xfff0;
    *reg(0xe8)=original(0xe8)&~1u;
    *reg(0xea)=original(0xea)&~3u;
    *reg(0xec)=original(0xec)&~1u;
    *reg(0xee)=original(0xee)&~3u;
    for(unsigned off=0xf0;off<=0xf6;off+=2) *reg(off)=0x0606;
    *reg(0xf8)=(original(0xf8)&0xff00)|7;
    *reg(0x110)=original(0x110)&~1u;
    *reg(0x20)=(original(0x20)&~0x101u)|1;
}

void overlay_late_tick(void)
{
	u32 id=0, frame=0;
	if(cue_word_address){
		volatile u32 *cue=(volatile u32 *)cue_word_address;
		id=cue[0]; frame=cue[1];
	}
	overlay_frame(id, frame);
}

void vblank_install(void)
{
	u32 vbr;
	__asm__ volatile ("stc vbr,%0" : "=r" (vbr));
	volatile u32 *slot=(volatile u32 *)(vbr+0x41*4);
	u32 prior=*slot;
	if(prior && prior!=(u32)vblank_handler){
		old_vblank=prior;
		*slot=(u32)vblank_handler;
	}
}

void vblank_tick(void)
{
	if(overlay_enable) overlay_late_tick();
	if(cue_word_address){
		volatile u32 *cue=(volatile u32 *)cue_word_address;
		if(cue[0]) cue[1]++;
	}
}
