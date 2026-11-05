"""Host regression tests for the Rayearth movie glyph renderer."""

import pathlib
import struct
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / "games/rayearth/movie-runtime/text.c"


class RayearthTextRendererTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="rayearth-text-")
        directory = pathlib.Path(cls.temp.name)
        source = SOURCE.read_text()
        source = source.replace(
            "#define LONG(p, offset) (*(volatile u32 *)((u8 *)(p) + (offset)))",
            "#define LONG(p, offset) ((uintptr_t)test_message)",
        )
        source = source.replace(
            "((void (*)(void *))0x0603bde0u)", "host_wrap"
        ).replace("((void (*)(void *))0x0603bdb2u)", "host_prepare")
        source = source.replace(
            "(volatile u8 **)0x0609ef7cu", "&host_free_glyphs"
        ).replace("*(volatile s16 *)0x0609ef72u", "host_atlas_base")
        source = source.replace(
            "(volatile s16 *)(0x0609e8e0u + id * 8)",
            "(volatile s16 *)((unsigned char *)host_bounds + id * 8)",
        ).replace(
            "((void (*)(int, int, int, int, int, const void *))0x060a79fau)",
            "host_upload",
        ).replace(
            "((void (*)(void *, int))0x0603bc5eu)", "host_palette"
        )
        prelude = r'''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
'''
        stubs = r'''
static unsigned char message[65536];
static volatile unsigned char *host_free_glyphs;
static unsigned char free_stack[16];
static int host_atlas_base = 100;
static short host_bounds[256 * 4];
static int uploads, upload_w, upload_h, upload_x, wraps, prepares, wrap_resets;
static const unsigned char *test_message = message;
static void host_wrap(void *p) {
  wraps++;
  if (wrap_resets) *(short *)((unsigned char *)p+20)=0;
}
static void host_prepare(void *p) { (void)p; prepares++; }
static void host_upload(int x, int y, int f, int w, int h, const void *p) {
  (void)y; (void)f; (void)p; uploads++; upload_x=x; upload_w=w; upload_h=h;
}
static void host_palette(void *p, int n) { (void)p; (void)n; }
'''
        # Inject host state after the renderer's type declarations and before its code.
        marker = "#define WORD(p, offset)"
        harness = prelude + source.replace(marker, stubs + "\n" + marker, 1)
        main = r'''
static void put32(unsigned char *p, unsigned int n) {
  p[0]=n>>24; p[1]=n>>16; p[2]=n>>8; p[3]=n;
}
static void reset(short pen, short box_right, unsigned char adv) {
  memset(message, 0, sizeof message); memset(host_bounds, 0, sizeof host_bounds);
  memset(free_stack, 0, sizeof free_stack); free_stack[14]=7;
  host_free_glyphs=free_stack+15; uploads=wraps=prepares=wrap_resets=0;
  put32(message+4, 64); put32(message+8, 64+128);
  /* One-byte advance table immediately before the eight-byte RVW1 footer. */
  message[55]=adv; put32(message+56, 0x52565731); put32(message+60, 1);
  static unsigned char win[128]; memset(win,0,sizeof win);
  *(short *)(win+4)=0; *(short *)(win+8)=box_right;
  *(short *)(win+20)=pen; *(short *)(win+22)=20;
  *(short *)(win+28)=0; *(short *)(win+30)=40;
  *(short *)(win+32)=16; win[0]=4;
  test_window=win;
}
static int run(short adv, short tilew, short tileh, short pen, short box,
               int code) {
  reset(pen,box,(unsigned char)adv);
  text_glyph(test_window,(s16)code,tilew,tileh);
  return *(short *)(test_window+20);
}
static int check_paragraph(const char *path) {
  for (int scale=16; scale<=32; scale+=8) {
    for (int box=144; box<=320; box+=8) {
      reset(0,box-1,8); wrap_resets=1;
      FILE *file=fopen(path,"rb"); if (!file) return 30;
      size_t size=fread(message,1,sizeof message,file); fclose(file);
      if (size<32) return 31;
      const unsigned char *cursor=message+12+be32(message+12);
      int count=0, in_word=0;
      while (cursor < message+be32(message+4)) {
        unsigned int code=*cursor++;
        if (code==0x1c) code=256+*cursor++;
        else if (code<33) break;
        unsigned int flags=glyph_advance(message,code);
        int previous=wraps;
        host_free_glyphs=free_stack+15;
        text_glyph_impl(test_window,code,scale,scale,cursor);
        if (wraps!=previous && in_word) return 32;
        if (*(short *)((unsigned char *)test_window+20)>box) return 33;
        in_word=!(flags & 128);
        count++;
      }
      if (count<10) return 34;
    }
  }
  return 0;
}
int main(int argc, char **argv) {
  if (argc>1) return check_paragraph(argv[1]);
  /* Scale RVW1 advance with requested tile width, nearest integer. */
  if (run(8,32,32,0,200,33)!=16) return 1;
  if (run(16,64,64,0,200,33)!=64) return 2;
  if (run(7,48,48,0,200,33)!=21) return 3;
  if (run(8,16,16,0,200,33)!=8) return 4;
  if (run(8,16,32,0,200,33)!=8) return 5; /* height-only scale */
  if (run(8,8,8,0,200,33)!=4) return 11; /* half scale */
  if (run(1,1,1,0,200,33)!=1) return 12; /* positive minimum */
  /* Wrap decision uses scaled advance; geometry and upload stay tile sized. */
  reset(10,24,8); text_glyph(test_window,33,32,32);
  if (wraps!=1) return 6;
  if (upload_w!=16 || upload_h!=16) return 7;
  if (host_bounds[28]!=10 || host_bounds[29]!=28 ||
      host_bounds[30]!=41 || host_bounds[31]!=59) return 8;
  /* Width zero retains the Japanese fixed-width pen and wrapping behavior. */
  reset(0,16,0); text_glyph(test_window,33,16,16);
  if (*(short *)(test_window+20)!=16 || wraps!=0) return 9;
  /* A space has no bitmap upload, but retains the legacy fixed pen advance. */
  reset(0,16,0); text_glyph(test_window,32,16,16);
  if (*(short *)(test_window+20)!=16 || uploads!=0) return 10;
  reset(10,24,0); text_glyph(test_window,33,32,32);
  if (wraps!=1 || *(short *)(test_window+20)!=26) return 13;
  /* The old glyph-only path fits the first chunk and splits this word later.
   * RVW2 must wrap BEFORE it starts, at normal and doubled sizes. */
  for (int scale=16; scale<=32; scale+=16) {
    reset(10*scale/16,26*scale/16-1,8); wrap_resets=1;
    put32(message+8,64+3*128); put32(message+56,0x52565732); put32(message+60,3);
    message[53]=8; message[54]=8; message[55]=8;
    message[16]=34; message[17]=35; message[18]=2;
    text_glyph_impl(test_window,33,scale,scale,message+16);
    if (wraps!=1 || *(short *)(test_window+20)!=8*scale/16) return 14;
    text_glyph_impl(test_window,34,scale,scale,message+17);
    text_glyph_impl(test_window,35,scale,scale,message+18);
    if (wraps!=1 || *(short *)(test_window+20)!=24*scale/16) return 15;
  }
  /* Exact fit stays on the current line. */
  *(short *)((unsigned char *)test_window+20)=4; wraps=0;
  text_glyph_impl(test_window,33,32,32,message+16);
  if (wraps) return 16;
  /* Never look through a wait, even when malformed metadata lacks an end. */
  message[16]=2; *(short *)((unsigned char *)test_window+20)=20;
  text_glyph_impl(test_window,33,32,32,message+16);
  if (wraps) return 17;
  /* Whitespace is invisible and cannot wrap to a line by itself. */
  message[53]=128|6; *(short *)((unsigned char *)test_window+20)=50;
  int before_uploads=uploads;
  text_glyph_impl(test_window,33,32,32,message+16);
  if (wraps || uploads!=before_uploads || *(short *)(test_window+20)!=50) return 18;
  *(short *)((unsigned char *)test_window+20)=0;
  text_glyph_impl(test_window,33,32,32,message+16);
  if (wraps || uploads!=before_uploads || *(short *)(test_window+20)!=12) return 20;
  /* Extended 1c codes participate in lookahead, with checked font bounds. */
  reset(10,25,8); wrap_resets=1;
  put32(message+4,512); put32(message+8,512+224*128);
  put32(message+504,0x52565732); put32(message+508,224);
  message[280]=8; message[503]=8; message[281]=8;
  message[16]=0x1c; message[17]=0; message[18]=34;
  text_glyph_impl(test_window,33,16,16,message+16);
  if (wraps!=1 || *(short *)(test_window+20)!=8) return 19;
  return 0;
}
'''
        # Host-side test window pointer and the upload call are declared by this
        # translation unit; function definitions can follow text_glyph.
        harness = harness.replace(
            "static const unsigned char *test_message = message;",
            "static const unsigned char *test_message = message;\nstatic void *test_window;",
        )
        harness += main
        cfile = directory / "renderer_test.c"
        binary = directory / "renderer_test"
        cfile.write_text(harness)
        subprocess.run(["cc", "-std=c99", "-Wno-int-to-pointer-cast", str(cfile), "-o", str(binary)], check=True)
        cls.binary = binary

        # Feed the user's exact paragraph through the real encoder and C
        # renderer across 1x, 1.5x and 2x sizes and 23 live window widths.
        from test_text_rebuild import make_message, text_rebuild
        data, source = make_message()
        data = bytearray(data)
        data.extend(bytes(8292 - len(data)))
        struct.pack_into('>I', data, 8, 8192)
        source['rows'][0]['text'] = "You look like you're having fun. Watching you makes me happy, too."
        output, _ = text_rebuild.rebuild(bytes(data), source, 'MSG.BIN', proportional=True, word_wrap=True)
        cls.paragraph = directory / 'reported-paragraph.msg'
        cls.paragraph.write_bytes(output)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_renderer_scaling_and_legacy_behavior(self):
        result = subprocess.run([str(self.binary)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr or f"host check {result.returncode} failed")

    def test_reported_paragraph_wraps_only_before_words(self):
        result = subprocess.run([str(self.binary), str(self.paragraph)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr or f"paragraph check {result.returncode} failed")


if __name__ == "__main__":
    unittest.main()
