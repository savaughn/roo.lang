#!/usr/bin/env python3
"""Host tests for the actual shared subtitle core implementation."""
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


HARNESS = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "subtitle_core.h"

static unsigned char blob[2048];
static struct subtitle_table table;
static int begins, updates, ends, begin_result=1;
static const char *last_text;
static int touched;
static int fake_begin(void *p) { (void)p; begins++; touched++; return begin_result; }
static void fake_update(void *p, const char *s) { (void)p; updates++; touched++; last_text=s; }
static void fake_end(void *p) { (void)p; ends++; touched++; }
static struct subtitle_renderer renderer={SUBTITLE_ADAPTER_ABI,0,fake_begin,fake_update,fake_end};
static int player_a, player_b;

static void put32(unsigned char *p, uint32_t n) {
    p[0]=(unsigned char)(n>>24); p[1]=(unsigned char)(n>>16);
    p[2]=(unsigned char)(n>>8); p[3]=(unsigned char)n;
}
static void row(unsigned char *p, uint32_t cue, uint32_t start, uint32_t end, const char *text) {
    memset(p,0,76); put32(p,cue); put32(p+4,start); put32(p+8,end);
    memcpy(p+12,text,strlen(text));
}
static uint32_t make_v2(void) {
    unsigned char *p=blob+8;
    memset(blob,0,sizeof(blob)); put32(p,4);
    row(p+4,1,0,3,"hello"); row(p+80,1,5,7,"world");
    row(p+156,2,2,4,"other"); row(p+232,1,7,9,"again");
    put32(p+308,2); put32(p+312,1); memcpy(p+316,"MOVIE_A.CPK",12);
    put32(p+332,2); memcpy(p+336,"MOVIE_B.CPK",12);
    return 352;
}
static uint32_t make_v1(void) {
    unsigned char *p=blob+8;
    memset(blob,0,sizeof(blob)); put32(p,1); row(p+4,1,0,3,"v1 caption");
    return 80;
}
static void parser_tests(void) {
    uint32_t n=make_v2();
    assert(subtitle_table_init(&table,blob,sizeof(blob),8,n,2));
    assert(table.rows==4 && table.movies==2);
    assert(subtitle_movie_cue(&table,"MOVIE_A.CPK")==1);
    assert(subtitle_movie_cue(&table,"MOVIE_B.CPK")==2);
    assert(subtitle_movie_cue(&table,"MISSING.CPK")==0);
    assert(strcmp(subtitle_row(&table,1,0),"hello")==0);
    assert(subtitle_row(&table,1,3)==NULL); /* end is exclusive */
    assert(subtitle_row(&table,1,4)==NULL); /* gap */
    assert(strcmp(subtitle_row(&table,1,5),"world")==0);
    assert(strcmp(subtitle_row(&table,1,7),"again")==0); /* adjacent boundary */
    assert(subtitle_row(&table,0,0)==NULL);

    n=make_v1();
    assert(subtitle_table_init(&table,blob,sizeof(blob),8,n,1));
    assert(table.rows==1 && table.movies==0);
    assert(strcmp(subtitle_row(&table,1,2),"v1 caption")==0);
    assert(!subtitle_table_init(&table,blob,sizeof(blob),8,n,2)); /* missing v2 movie count */
    assert(!subtitle_table_init(&table,blob,sizeof(blob),8,n,0));

    /* Complete table extent must fit the declared BLOB; offset and length
       arithmetic is checked before reading the count. */
    assert(!subtitle_table_init(&table,blob,sizeof(blob),UINT32_MAX,4,1));
    assert(!subtitle_table_init(&table,blob,sizeof(blob),sizeof(blob)-2,4,1));
    assert(!subtitle_table_init(&table,blob,sizeof(blob),8,UINT32_MAX,1));
    assert(!subtitle_table_init(&table,blob,sizeof(blob),8,3,1));
    assert(!subtitle_table_init(&table,blob,0,8,n,1));
    assert(!subtitle_table_init(&table,NULL,sizeof(blob),8,n,1));
    assert(!subtitle_table_init(&table,blob,SUBTITLE_BLOB_LIMIT+1u,8,n,1));

    n=make_v2(); put32(blob+8,UINT32_MAX); /* hostile row count */
    assert(!subtitle_table_init(&table,blob,sizeof(blob),8,n,2));
    n=make_v2(); put32(blob+8+308,UINT32_MAX); /* hostile movie count */
    assert(!subtitle_table_init(&table,blob,sizeof(blob),8,n,2));
    n=make_v2(); assert(!subtitle_table_init(&table,blob,sizeof(blob),8,n-1,2));

    n=make_v2(); put32(blob+8+4+8,0); /* invalid timing */
    assert(!subtitle_table_init(&table,blob,sizeof(blob),8,n,2));
    n=make_v2(); put32(blob+8+4,0); /* cue zero */
    assert(!subtitle_table_init(&table,blob,sizeof(blob),8,n,2));
    n=make_v2(); memcpy(blob+8+4+12,"bad\001",4); /* non-printable ASCII */
    assert(!subtitle_table_init(&table,blob,sizeof(blob),8,n,2));
    n=make_v2(); memset(blob+8+4+12,'A',29); blob[8+4+12+29]=0; /* >28 cols */
    assert(!subtitle_table_init(&table,blob,sizeof(blob),8,n,2));
    n=make_v2(); memcpy(blob+8+4+12,"a|b|c",6); /* >2 lines */
    assert(!subtitle_table_init(&table,blob,sizeof(blob),8,n,2));
    n=make_v2(); put32(blob+8+80+4,2); put32(blob+8+80+8,6); /* overlap same cue */
    assert(!subtitle_table_init(&table,blob,sizeof(blob),8,n,2));
    n=make_v2(); put32(blob+8+80,3); put32(blob+8+80+4,2); put32(blob+8+80+8,6);
    assert(subtitle_table_init(&table,blob,sizeof(blob),8,n,2)); /* overlap other cue allowed */

    n=make_v2(); blob[8+312]='m'; /* lowercase name */
    assert(!subtitle_table_init(&table,blob,sizeof(blob),8,n,2));
    n=make_v2(); blob[8+312]='/';
    assert(!subtitle_table_init(&table,blob,sizeof(blob),8,n,2));
    n=make_v2(); put32(blob+8+312,0); /* empty movie name */
    assert(!subtitle_table_init(&table,blob,sizeof(blob),8,n,2));
    n=make_v2(); put32(blob+8+308+4,3); /* no NUL in 16-byte name */
    memset(blob+8+316,'A',16);
    assert(!subtitle_table_init(&table,blob,sizeof(blob),8,n,2));
    n=make_v2(); put32(blob+8+332,1); /* duplicate cue/name mapping */
    assert(!subtitle_table_init(&table,blob,sizeof(blob),8,n,2));
}

static void session_tests(void) {
    struct subtitle_session s;
    const int *a=&player_a, *b=&player_b;
    uint32_t n=make_v2();
    assert(subtitle_table_init(&table,blob,sizeof(blob),8,n,2));
    begins=updates=ends=touched=0; begin_result=1;
    subtitle_session_init(&s,&table,&renderer);
    /* Unsupported lookup invokes no backend callbacks and changes no display. */
    assert(!subtitle_open(&s,"NOPE.CPK"));
    assert(touched==0 && begins==0 && updates==0 && ends==0);

    assert(subtitle_open(&s,"MOVIE_A.CPK"));
    assert(begins==1 && ends==0 && s.prepared && !s.playing);
    assert(subtitle_start(&s,a,100));
    assert(subtitle_tick(&s,a,100,0) && updates==1 && strcmp(last_text,"hello")==0);
    assert(subtitle_tick(&s,a,102,0) && updates==2 && strcmp(last_text,"hello")==0);
    assert(subtitle_tick(&s,a,103,0) && updates==3 && last_text==NULL); /* gap */
    assert(subtitle_tick(&s,a,105,0) && updates==4 && strcmp(last_text,"world")==0);
    assert(subtitle_tick(&s,a,107,0) && updates==5 && strcmp(last_text,"again")==0);
    assert(subtitle_tick(&s,a,109,0) && updates==6 && last_text==NULL); /* end */
    subtitle_end(&s); assert(ends==1 && !s.prepared && !s.playing);

    /* Failed begin still releases partially acquired backend state. */
    begin_result=0;
    assert(!subtitle_open(&s,"MOVIE_A.CPK"));
    assert(begins==2 && ends==2 && !s.prepared);
    begin_result=1;
    assert(subtitle_open(&s,"MOVIE_A.CPK"));
    assert(!subtitle_start(&s,NULL,0)); /* rejected start cleans preparation */
    assert(ends==3 && !s.prepared);
    assert(subtitle_open(&s,"MOVIE_A.CPK"));
    assert(subtitle_start(&s,a,0));
    assert(subtitle_open(&s,"MOVIE_B.CPK")); /* replacement ends first session */
    assert(ends==4 && s.prepared && !s.playing && s.cue==2);
    assert(subtitle_start(&s,b,50));
    assert(!subtitle_tick(&s,a,51,0)); /* wrong player aborts */
    assert(ends==5 && !s.prepared);

    assert(subtitle_open(&s,"MOVIE_A.CPK"));
    subtitle_abort(&s); /* abort before start releases begin */
    assert(ends==6 && !s.prepared);

    /* Unsigned wrap is valid when the modular delta is small. */
    assert(subtitle_open(&s,"MOVIE_A.CPK"));
    assert(subtitle_start(&s,a,UINT32_MAX-1));
    assert(subtitle_tick(&s,a,0,0)); /* delta 2 */
    assert(s.elapsed==2);
    subtitle_abort(&s);

    /* A backwards/reset sample is a large modular delta and aborts. */
    assert(subtitle_open(&s,"MOVIE_A.CPK")); assert(subtitle_start(&s,a,100));
    assert(!subtitle_tick(&s,a,99,0));
    assert(!s.prepared && !s.playing);

    /* Even monotonic half-range samples must not wrap elapsed caption time. */
    assert(subtitle_open(&s,"MOVIE_A.CPK")); assert(subtitle_start(&s,a,0));
    assert(subtitle_tick(&s,a,0x7fffffffu,0));
    assert(subtitle_tick(&s,a,0xfffffffeu,0));
    assert(!subtitle_tick(&s,a,0,0)); /* elapsed would overflow by one */
    assert(!s.prepared && !s.playing);

    /* Pause samples advance clock origin but freeze elapsed, so resume has no jump. */
    assert(subtitle_open(&s,"MOVIE_A.CPK")); assert(subtitle_start(&s,a,0));
    assert(subtitle_tick(&s,a,2,0) && s.elapsed==2);
    int before=updates;
    assert(subtitle_tick(&s,a,100,1) && s.elapsed==2 && updates==before);
    assert(subtitle_tick(&s,a,100,0) && s.elapsed==2);
    assert(strcmp(last_text,"hello")==0);
    subtitle_end(&s);
}

int main(void) { parser_tests(); session_tests(); puts("subtitle core host harness passed"); return 0; }
'''


class SubtitleCoreHostTests(unittest.TestCase):
    def test_core_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "subtitle_core_host.c"
            binary = Path(directory) / "subtitle_core_host"
            source.write_text(HARNESS)
            subprocess.run(
                ["cc", "-std=c99", "-Wall", "-Wextra", "-Werror",
                 "-I", str(ROOT / "runtime"), str(source),
                 str(ROOT / "runtime/subtitle_core.c"), "-o", str(binary)],
                check=True,
            )
            subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    unittest.main()
