/* SD entry with voice-only subtitles: the paired-tile renderer hook of sd_paired_entry.c plus a hook on
 * scenario opcode 55. build_sd.py compiles this file (with paired-font.c and voice-subtitles.c) instead of
 * sd_paired_entry.c when --voice-subtitle-rows is given. */
#define roo_main bm_paired_main
#include "sd_paired_entry.c"
#undef roo_main

/* Voice-only subtitles (T-20115G V1.001). Some script cues play a voice clip with no message:
 * "54 index flag; 55; <next>". Opcode 55 (handler 0x06063b60) waits for the loaded clip and starts it.
 * The hook replaces table slot 55; when the clip index that opcode 54 stored at 0x06097ea4 and the
 * opcode byte after the 55 match a cue, it saves the VM cursor (0x0607e270) and points it at a side
 * script in this program: 55; 21|22 skip=1 pad <record>; 56|23; 24; 53. Inside the side script the
 * native 55 runs. Opcode 53 (an empty table slot) restores the saved cursor, so the dispatcher reads
 * <next> as if nothing had happened. Voice on: auto message (21), wait for the clip (56), close (24),
 * the native shape of an auto-closing voiced line. Voice off (config halfword @(*0x0607e264 + 4) == 0;
 * the loader then skips the clip and leaves status 16): the side script starts one byte later and runs
 * 22 <record>; 23; 24; 53, the native "54; 22; 23; 24" message shape, so the text waits for a button. (22
 * after 55 would wait forever: 55 turns status 16 into 1.) Member 118 itself skips its flashback lines
 * when VOICE is off (branch on variable 0x9002 at member offset 0x167).
 * The tables come from voice-subtitles.c, written by build_sd.py --voice-subtitle-rows, which compiles this file instead of sd_paired_entry.c. */
#define VM_CURSOR_CELL 0x0607e270u
#define VOICE_INDEX_CELL 0x06097ea4u
#define VOICE_CONFIG_CELL 0x0607e264u
#define NATIVE_VOICE_PLAY 0x06063b60u
#define OPCODE_53_SLOT_UNCACHED 0x2607b260u
#define OPCODE_55_SLOT_UNCACHED 0x2607b268u
#define OP_MESSAGE_AUTO 21u
#define OP_MESSAGE_WAIT 22u
#define OP_BUTTON_WAIT 23u
#define OP_VOICE_WAIT 56u

struct bm_voice_cue {
    roo_u16 voice;
    roo_u8 next_opcode;
    roo_u8 reserved;
    roo_u16 offset;
    roo_u16 length;
};

extern const struct bm_voice_cue bm_voice_cues[];
extern const roo_u32 bm_voice_cue_count;
extern roo_u8 bm_voice_scripts[];
extern const roo_u32 bm_voice_script_bytes;
extern const roo_u32 bm_voice_checks[][2];
extern const roo_u32 bm_voice_check_count;

static roo_u32 voice_return_cursor;

static int in_side_script(roo_u32 address)
{
    return address - (roo_u32)bm_voice_scripts < bm_voice_script_bytes;
}

static roo_u32 voice_play(void)
{
    volatile roo_u32 *cursor = (volatile roo_u32 *)VM_CURSOR_CELL;
    const roo_u32 at = *cursor;
    if (!in_side_script(at)) {
        const roo_u32 voice = *(volatile roo_u32 *)VOICE_INDEX_CELL;
        const roo_u8 next = *(volatile roo_u8 *)at;
        for (roo_u32 i = 0; i < bm_voice_cue_count; ++i) {
            const struct bm_voice_cue *cue = &bm_voice_cues[i];
            if (cue->voice != voice || cue->next_opcode != next)
                continue;
            roo_u8 *script = bm_voice_scripts + cue->offset;
            const roo_u32 config = *(volatile roo_u32 *)VOICE_CONFIG_CELL;
            const int spoken = *(volatile roo_u16 *)(config + 4u) != 0;
            script[1] = spoken ? OP_MESSAGE_AUTO : OP_MESSAGE_WAIT;
            script[cue->length - 3u] = spoken ? OP_VOICE_WAIT : OP_BUTTON_WAIT;
            voice_return_cursor = at;
            *cursor = (roo_u32)script + (spoken ? 0u : 1u);
            return 0;
        }
    }
    return ((roo_u32 (*)(void))NATIVE_VOICE_PLAY)();
}

static roo_u32 voice_return(void)
{
    volatile roo_u32 *cursor = (volatile roo_u32 *)VM_CURSOR_CELL;
    if (voice_return_cursor && in_side_script(*cursor)) {
        *cursor = voice_return_cursor;
        voice_return_cursor = 0;
    }
    return 0;
}

/* Returns the cue count when installed, else 0 (no tables) or an 0xbad0xxxx code; nothing is patched
 * unless every checked word of the executable and both table slots hold their V1.001 values. */
static roo_u32 install_voice_subtitles(void)
{
    if (!bm_voice_cue_count)
        return 0;
    for (roo_u32 i = 0; i < bm_voice_check_count; ++i)
        if (*(volatile roo_u32 *)(bm_voice_checks[i][0] | 0x20000000u) != bm_voice_checks[i][1])
            return 0xbad00000u | i;
    const roo_u32 empty = 0, restore = (roo_u32)voice_return;
    const roo_u32 native = NATIVE_VOICE_PLAY, hook = (roo_u32)voice_play;
    if (!roo_patch_bytes((volatile void *)OPCODE_53_SLOT_UNCACHED, &empty, &restore, sizeof(empty)))
        return 0xbad10053u;
    if (!roo_patch_bytes((volatile void *)OPCODE_55_SLOT_UNCACHED, &native, &hook, sizeof(native))) {
        roo_patch_bytes((volatile void *)OPCODE_53_SLOT_UNCACHED, &restore, &empty, sizeof(empty));
        return 0xbad10055u;
    }
    return bm_voice_cue_count;
}

/* disc_entry.c includes this file with BM_VOICE_MAIN set to its own name and supplies roo_main itself. */
#ifndef BM_VOICE_MAIN
#define BM_VOICE_MAIN roo_main
#endif
void BM_VOICE_MAIN(void)
{
    bm_paired_main();
    roo_boot_info.user[1] = install_voice_subtitles();
}
