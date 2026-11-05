#!/usr/bin/env python3
"""Run the subtitle renderer on host memory across Saturn palette modes.

The MMIO addresses are replaced with buffers; SH-2 interrupt installation is
excluded. This tests the real draw path without changing production accesses.
Run with: python3 tests/test_overlay.py
"""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'runtime/vblank.c'
RAYEARTH_RENDERER = ROOT / 'games/rayearth/movie-runtime/renderer.c'


def main():
    source = SOURCE.read_text().split('void vblank_install(void)')[0]
    source = source.replace('"font_latin.h"',
                            '"' + str(ROOT / 'runtime/font_latin.h') + '"')
    for address, buffer in [('0x25e60000u', 'fake_vram'),
                            ('0x25f00000u', 'fake_cram'),
                            ('0x25f80000u+off', '((unsigned char *)fake_regs)+off')]:
        source = source.replace(address, buffer)
    harness = r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
static unsigned char fake_vram[0x20000];
static unsigned char saved_vram[0x20000];
static unsigned short fake_cram[2048], fake_regs[256], fake_shadow[256], initial_regs[256];
''' + source + r'''
volatile u32 old_vblank, cue_word_address, overlay_enable=1, subtitle_table_address;

static unsigned short test_read(unsigned off)
{
    return fake_shadow[off/2];
}

static void check_colors(unsigned mode)
{
    if (mode == 2) {
        assert(fake_cram[2] == 0x80ff && fake_cram[3] == 0xffff);
        assert(fake_cram[4] == 0x8000 && fake_cram[5] == 0);
    } else {
        assert(fake_cram[1] == 0xffff);
        assert(fake_cram[2] == 0x8000);
    }
    assert(memchr(fake_vram, 1, sizeof(fake_vram)));
    assert(memchr(fake_vram, 2, sizeof(fake_vram)));
}

static void check_registers_restored(void)
{
    for (unsigned i=0; i<256; i++) {
        unsigned off=i*2;
        unsigned expected=initial_regs[i];
        for (unsigned j=0; j<sizeof(changed_registers)/sizeof(changed_registers[0]); j++)
            if (changed_registers[j] == off) expected=fake_shadow[i];
        assert(fake_regs[i] == expected);
    }
}

static void check_unmodified_registers(void)
{
    for (unsigned i=0; i<256; i++) {
        unsigned off=i*2;
        int modified=0;
        for (unsigned j=0; j<sizeof(changed_registers)/sizeof(changed_registers[0]); j++)
            if (changed_registers[j] == off) modified=1;
        if (!modified) assert(fake_regs[i] == initial_regs[i]);
    }
}

static void check_active_layer(void)
{
    check_unmodified_registers();
    assert(fake_regs[0x70/2] == 0 && fake_regs[0x72/2] == 0);
    assert(fake_regs[0x74/2] == 0 && fake_regs[0x76/2] == 0);
    assert(fake_regs[0x78/2] == 1 && fake_regs[0x7a/2] == 0);
    assert(fake_regs[0x7c/2] == 1 && fake_regs[0x7e/2] == 0);
    assert((fake_regs[0x98/2] & 3) == 0); /* No NBG0 line-color offset. */
    assert((fake_regs[0x9a/2] & 0x00ff) == 0); /* NBG0 palette offset. */
    assert((fake_regs[0x110/2] & 1) == 0); /* NBG0 color offset/fade off. */
    assert((fake_regs[0x110/2] & ~1u) == (fake_shadow[0x110/2] & ~1u));
    assert((fake_regs[0x20/2] & ~0x101u) == (fake_shadow[0x20/2] & ~0x101u));
    assert((fake_regs[0x28/2] & 0xff00) == (fake_shadow[0x28/2] & 0xff00));
    assert((fake_regs[0x3c/2] & 0xfff0) == (fake_shadow[0x3c/2] & 0xfff0));
    assert((fake_regs[0x98/2] & 0xfffc) == (fake_shadow[0x98/2] & 0xfffc));
    assert((fake_regs[0x9a/2] & 0xff00) == (fake_shadow[0x9a/2] & 0xff00));
    assert((fake_regs[0xd0/2] & 0xff00) == (fake_shadow[0xd0/2] & 0xff00));
    assert((fake_regs[0xe4/2] & 0xfff0) == (fake_shadow[0xe4/2] & 0xfff0));
    assert((fake_regs[0xe8/2] & ~1u) == (fake_shadow[0xe8/2] & ~1u));
    assert((fake_regs[0xea/2] & ~3u) == (fake_shadow[0xea/2] & ~3u));
    assert((fake_regs[0xec/2] & ~1u) == (fake_shadow[0xec/2] & ~1u));
    assert((fake_regs[0xee/2] & ~3u) == (fake_shadow[0xee/2] & ~3u));
}

static void check_cleared_outside_subtitles(void)
{
    for (unsigned i=0; i<sizeof(fake_vram); i++) {
        unsigned y=i/512, x=i%512;
        if (i>=512*240 || y<188 || y>=232 || x<48 || x>=304)
            assert(fake_vram[i] == 0);
    }
}

static void check_glyphs_visible(void)
{
    int foreground=0, shadow=0;
    for (unsigned y=188; y<232; y++)
        for (unsigned x=48; x<304; x++) {
            unsigned char p=fake_vram[y*512+x];
            if (p==1) foreground=1;
            if (p==2) shadow=1;
        }
    assert(foreground && shadow);
}

static void start_movie(unsigned mode, unsigned seed)
{
    memset(fake_vram, (int)(0x80u+seed), sizeof(fake_vram)); /* Game reuses bitmap VRAM. */
    memcpy(saved_vram, fake_vram, sizeof(fake_vram));
    for (unsigned i=0; i<2048; i++) fake_cram[i]=(unsigned short)(0x5100u+i+seed);
    for (unsigned i=0; i<256; i++) fake_regs[i]=0xcccc;
    fake_regs[0x0e/2]=(unsigned short)((mode<<12)|0x300);
    memcpy(initial_regs, fake_regs, sizeof(fake_regs));
    overlay_prepare();
    for (unsigned i=0; i<sizeof(fake_vram); i++) assert(fake_vram[i] == 0);
}

static void render_and_check(unsigned mode)
{
    overlay_frame(1, 0);
    check_colors(mode);
    check_glyphs_visible();
    check_active_layer();
    memset(fake_cram, 0x66, sizeof(fake_cram));
    overlay_frame(1, 1); /* Same line still configures colors and registers. */
    check_colors(mode);
    check_active_layer();
}

static void check_gap_restored(const unsigned short colors[6])
{
    overlay_frame(0, 0);
    check_registers_restored();
    for (unsigned i=1; i<6; i++) assert(fake_cram[i] == colors[i]);
}

static void check_finish_restored(const unsigned short colors[6])
{
    overlay_finish();
    assert(memcmp(fake_vram, saved_vram, sizeof(fake_vram)) == 0);
    check_registers_restored();
    for (unsigned i=1; i<6; i++) assert(fake_cram[i] == colors[i]);
}

int main(void)
{
    unsigned char table[80] = {0};
    const unsigned modes[] = {2, 0, 0, 1, 2};
    table[3]=1; table[7]=1; table[15]=100;
    memcpy(table+16, "Replay", 7);
    subtitle_table_address=(uintptr_t)table;
    overlay_register_source(test_read);
    for (unsigned run=0; run<sizeof(modes)/sizeof(modes[0]); run++) {
        unsigned mode=modes[run];
        for (unsigned i=0; i<256; i++)
            fake_shadow[i]=(unsigned short)(0xa55au ^ (i*0x0101u));
        fake_shadow[0x110/2]=0x007f; /* Exercise clearing NBG0 only. */
        fake_shadow[0x20/2]=0xfffe;  /* Exercise preserving other BGON layers. */
        unsigned short colors[6];

        start_movie(mode, run+1);
        for (unsigned i=1; i<6; i++) colors[i]=fake_cram[i];
        render_and_check(mode);
        assert(fake_cram[0] == 0x6666 && fake_cram[6] == 0x6666);
        check_gap_restored(colors); /* A caption gap restores display state only. */
        check_finish_restored(colors); /* Movie end returns the full game bitmap. */

        /* The game reuses bitmap VRAM between movies; prepare must save and
         * clear that new content, and finish must put it back byte-for-byte. */
        start_movie(mode, run+9);
        for (unsigned i=1; i<6; i++) colors[i]=fake_cram[i];
        render_and_check(mode);
        check_cleared_outside_subtitles();
        check_finish_restored(colors); /* End directly from an active caption. */
    }
    /* A cue without rows must leave the game display and bitmap untouched. */
    unsigned short untouched_regs[256], untouched_cram[2048];
    memcpy(untouched_regs, fake_regs, sizeof(fake_regs));
    memcpy(untouched_cram, fake_cram, sizeof(fake_cram));
    overlay_frame(16, 0);
    overlay_finish();
    assert(memcmp(fake_vram, saved_vram, sizeof(fake_vram)) == 0);
    assert(memcmp(fake_regs, untouched_regs, sizeof(fake_regs)) == 0);
    assert(memcmp(fake_cram, untouched_cram, sizeof(fake_cram)) == 0);
    overlay_enable=0;
    overlay_frame(1, 0);
    check_registers_restored();
    return 0;
}
'''
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'overlay.c'
        path.write_text(harness)
        binary = path.with_suffix('')
        subprocess.run(['cc', '-std=c99', '-Wall', '-Wextra', str(path),
                        '-o', str(binary)], check=True)
        subprocess.run([str(binary)], check=True)

        # Exercise the production Rayearth renderer backend as a second host
        # build. Replace only its hardware addresses with the same fake memory
        # used above; lifecycle callbacks and draw/update code remain real.
        renderer = RAYEARTH_RENDERER.read_text()
        renderer = renderer.replace('"../../../runtime/font_latin.h"',
                                    '"' + str(ROOT / 'runtime/font_latin.h') + '"')
        renderer = renderer.replace('"../../../runtime/subtitle_core.h"',
                                    '"' + str(ROOT / 'runtime/subtitle_core.h') + '"')
        for address, buffer in [('0x25e60000u', 'fake_vram'),
                                ('0x25f00000u', 'fake_cram'),
                                ('0x25f80000u+off', '((unsigned char *)fake_regs)+off')]:
            renderer = renderer.replace(address, buffer)
        renderer_harness = harness.replace(source, renderer)
        before, after = renderer_harness.split(renderer, 1)
        after = after.replace('    overlay_prepare();',
                              '    assert(rayearth_renderer.begin(0));', 1)
        after = after.replace('    overlay_finish();',
                              '    rayearth_renderer.end(0);', 1)
        renderer_harness = before + renderer + after
        renderer_harness = renderer_harness.replace(
            'volatile u32 old_vblank, cue_word_address, overlay_enable=1, subtitle_table_address;',
            'volatile u32 old_vblank, cue_word_address, overlay_enable=1, subtitle_table_address;\n'
            'static void overlay_frame(unsigned cue, unsigned frame) { (void)frame; '
            'rayearth_renderer.update(0, cue == 1 ? "Replay" : 0); }')
        renderer_harness = renderer_harness.replace(
            '    overlay_enable=0;\n    overlay_frame(1, 0);',
            '    overlay_enable=0;\n    assert(!rayearth_renderer.begin(0));\n    overlay_frame(1, 0);')
        renderer_path = Path(directory) / 'rayearth_renderer_host.c'
        renderer_path.write_text(renderer_harness)
        renderer_binary = renderer_path.with_suffix('')
        subprocess.run(['cc', '-std=c99', '-Wall', '-Wextra', '-Werror',
                        str(renderer_path), '-o', str(renderer_binary)], check=True)
        subprocess.run([str(renderer_binary)], check=True)
    print('PASS: replay across all three palette modes, same-line recovery, cleanup, and disabled overlay')


if __name__ == '__main__':
    main()
