#include "subtitle_core.h"

static subtitle_u32 be32(const unsigned char *p)
{
    return ((subtitle_u32)p[0]<<24)|((subtitle_u32)p[1]<<16)|((subtitle_u32)p[2]<<8)|p[3];
}
static int same_name(const unsigned char *a, const char *b)
{
    unsigned i;
    if(!b) return 0;
    for(i=0;i<16;i++) {
        if(a[i]!=(unsigned char)b[i]) return 0;
        if(!a[i]) return 1;
    }
    return 0;
}
static int caption_valid(const unsigned char *p)
{
    unsigned i, column=0, lines=1;
    for(i=0;i<64;i++) {
        if(!p[i]) return 1;
        if(p[i]<32 || p[i]>126) return 0;
        if(p[i]=='|') { if(++lines>2) return 0; column=0; }
        else if(++column>28) return 0;
    }
    return 0;
}
int subtitle_table_init(struct subtitle_table *out, const void *blob,
                        subtitle_u32 size, subtitle_u32 offset, subtitle_u32 length, unsigned layout)
{
    const unsigned char *p;
    subtitle_u32 rows, index, movies=0, i, j;
    out->bytes=0; out->length=out->rows=out->movies=out->index=0;
    if(!blob || !size || size>SUBTITLE_BLOB_LIMIT || offset>size ||
       length>size-offset || length<4 || (layout!=1 && layout!=2)) return 0;
    p=(const unsigned char *)blob+offset;
    rows=be32(p);
    if(rows>(length-4)/76) return 0;
    index=4+rows*76;
    if(layout==2) {
        if(length-index<4) return 0;
        movies=be32(p+index);
        if(movies>(length-index-4)/20 || length-index-4!=movies*20) return 0;
    } else if(index!=length) return 0;
    for(i=0;i<rows;i++) {
        const unsigned char *r=p+4+i*76;
        if(!be32(r) || be32(r+8)<=be32(r+4) || !caption_valid(r+12)) return 0;
        for(j=0;j<i;j++) {
            const unsigned char *s=p+4+j*76;
            if(be32(s)==be32(r) && be32(s+4)<be32(r+8) && be32(r+4)<be32(s+8)) return 0;
        }
    }
    for(i=0;i<movies;i++) {
        const unsigned char *r=p+index+4+i*20;
        unsigned n, has_row=0;
        if(!be32(r) || !r[4]) return 0;
        for(n=0;n<16 && r[4+n];n++)
            if(r[4+n]<32 || r[4+n]>126 || r[4+n]=='/' || r[4+n]=='\\' ||
               (r[4+n]>='a' && r[4+n]<='z')) return 0;
        if(n==16) return 0;
        for(j=0;j<rows;j++) if(be32(p+4+j*76)==be32(r)) has_row=1;
        if(!has_row) return 0;
        for(j=0;j<i;j++) {
            const unsigned char *s=p+index+4+j*20;
            if(be32(s)==be32(r) || same_name(s+4,(const char *)r+4)) return 0;
        }
    }
    out->bytes=p; out->length=length; out->rows=rows;
    out->movies=movies; out->index=index;
    return 1;
}
subtitle_u32 subtitle_movie_cue(const struct subtitle_table *t, const char *name)
{
    subtitle_u32 i;
    if(!t || !t->bytes) return 0;
    for(i=0;i<t->movies;i++) {
        const unsigned char *r=t->bytes+t->index+4+i*20;
        if(same_name(r+4,name)) return be32(r);
    }
    return 0;
}
const char *subtitle_row(const struct subtitle_table *t, subtitle_u32 cue, subtitle_u32 frame)
{
    subtitle_u32 i;
    if(!t || !t->bytes || !cue) return 0;
    for(i=0;i<t->rows;i++) {
        const unsigned char *r=t->bytes+4+i*76;
        if(be32(r)==cue && frame>=be32(r+4) && frame<be32(r+8)) return (const char *)r+12;
    }
    return 0;
}
void subtitle_session_init(struct subtitle_session *s, const struct subtitle_table *t,
                           const struct subtitle_renderer *r)
{
    s->table=t; s->renderer=r; s->player=0;
    s->cue=s->previous_clock=s->elapsed=0;
    s->prepared=s->playing=s->drawn=0;
}
void subtitle_end(struct subtitle_session *s)
{
    if(s->prepared) s->renderer->end(s->renderer->context);
    s->prepared=s->playing=s->drawn=0; s->cue=0; s->player=0;
}
void subtitle_abort(struct subtitle_session *s) { subtitle_end(s); }
int subtitle_open(struct subtitle_session *s, const char *name)
{
    const struct subtitle_renderer *r=s->renderer;
    subtitle_abort(s);
    s->cue=subtitle_movie_cue(s->table,name);
    if(!s->cue || !r || r->abi!=SUBTITLE_ADAPTER_ABI || !r->begin || !r->update || !r->end) {
        s->cue=0; return 0;
    }
    /* Even a partial begin must be released on failure. */
    s->prepared=1;
    if(!r->begin(r->context)) { subtitle_abort(s); return 0; }
    return 1;
}
int subtitle_start(struct subtitle_session *s, const void *player, subtitle_u32 clock)
{
    if(!s->prepared || s->playing || !player) { subtitle_abort(s); return 0; }
    s->player=player; s->previous_clock=clock; s->elapsed=0;
    s->playing=1; s->drawn=0; return 1;
}
int subtitle_tick(struct subtitle_session *s, const void *player, subtitle_u32 clock, int paused)
{
    subtitle_u32 delta;
    if(!s->playing) return 0;
    if(s->player!=player) { subtitle_abort(s); return 0; }
    delta=clock-s->previous_clock; s->previous_clock=clock;
    if(delta>=0x80000000u || (!paused && delta>0xffffffffu-s->elapsed)) {
        subtitle_abort(s); return 0;
    }
    if(paused) return 1;
    if(delta || !s->drawn) {
        s->elapsed+=delta; s->drawn=1;
        s->renderer->update(s->renderer->context,subtitle_row(s->table,s->cue,s->elapsed));
    }
    return 1;
}
