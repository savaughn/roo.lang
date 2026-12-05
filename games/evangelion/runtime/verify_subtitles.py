#!/usr/bin/env python3
"""Headless checks for the authored-subtitle pack (save / paint-in-source / restore runtime).

Each checkpoint runs the same SAROO image backend twice, once with no pack (control) and once
with the pack, and compares RAM/VDP2 dumps. The expected caption pixels are rendered on the host
from the shipped subtitles.c and the source CSVs, independently of the SH-2 build. The runtime
paints captions into the decoder source buffer (work RAM) and restores it after the native
transfer, so a dump is only meaningful outside the callback (eva_saved == 0).
"""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify_headless as vh  # noqa: E402
from verify_headless import BASE, HIGH, LOW, VDP2, u32, digest, require  # noqa: E402

GAME = HERE.parent
COUNTERS = (
    'eva_hook_calls', 'eva_fresh_frames', 'eva_matching_frames', 'eva_drawn_frames',
    'eva_dma_timeouts', 'eva_last_tick', 'eva_last_draw_tick', 'eva_last_pixel_addr',
    'eva_render_count', 'eva_box_rows', 'eva_identity_checks', 'eva_saved',
    'eva_restore_count', 'eva_orphan_restores', 'eva_last_frt_before', 'eva_last_frt_after',
    'eva_max_frt', 'eva_frt_tcr', 'eva_window_busy', 'eva_budget_skip', 'eva_irq_calls', 'eva_irq_restores', 'eva_irq_idle_misses',
    'eva_fast_restores', 'eva_last_frt_irq', 'eva_max_frt_irq', 'eva_irq_absent',
    'eva_hot_corrupt', 'eva_glyph_overflow', 'eva_row_overflow', 'eva_window_reloads',
)
SAVE_BASE = 0x06082000  # SAVE region in high work RAM, 6144 words (HOT region is 0x06080000..0x06082000)
SAVE_WORDS = 6144
# Master SH-2 clock is 26.8741 MHz in the 320-wide modes and 28.6364 MHz in the 352-wide modes
# (NTSC). The FRT divides phi by 8, 32 or 128 (TCR CKS = 0, 1, 2); the game's mode is not read
# here, so both clocks are reported.
PHI_MHZ = (26.8741, 28.6364)
FRT_DIVIDER = {0: 8, 1: 32, 2: 128}
# Samples the emulated pack may play behind the same-time control. 1 for the short checkpoints;
# verify_window.py raises it because it paints a caption on every frame for a minute or more.
LAG_LIMIT = 1
DRAW_TOLERANCE = 4  # draws above the cadence estimate that are tolerated; verify_window.py widens it
HARNESS = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "subtitles.h"
#include "FONT_HEADER"
struct eva_hot_config eva_cfg;
/* The hot image's ASCII font, rebuilt here from font_latin.h independently of build.py. */
unsigned short eva_font_offset[95];
unsigned char eva_font_glyphs[4096];
int main(int argc, char **argv)
{
    {
        unsigned code, used = 0, count = (font_latin[0] << 8) | font_latin[1], e, k;
        for (code = 32; code < 127; ++code) {
            eva_font_offset[code - 32] = 0xffff;
            for (e = 0; e < count; ++e) {
                const unsigned char *entry = font_latin + 2 + e * 5;
                if ((unsigned)((entry[0] << 8) | entry[1]) == code) {
                    const unsigned char *g = font_latin + ((entry[2] << 16) | (entry[3] << 8) | entry[4]);
                    unsigned size = 3 + (g[1] & 15) * ((g[1] >> 4) > 8 ? 2 : 1);
                    eva_font_offset[code - 32] = used;
                    for (k = 0; k < size; ++k) eva_font_glyphs[used++] = g[k];
                }
            }
        }
    }
    static unsigned buffer[320 * 176];
    struct eva_caption cap;
    unsigned n, r, i, width = atoi(argv[2]), height = atoi(argv[3]);
    memset(buffer, 0x55, sizeof(buffer));
    eva_prepare_caption(&cap, argv[1], width, height);
    eva_paint_caption(&cap, buffer, width);
    printf("%u\n", cap.count);
    for (n = 0; n < cap.count; ++n) {
        const struct eva_region *g = &cap.region[n];
        printf("%u %u %u %u\n", g->row, g->x, g->count, g->rows);
        for (r = 0; r < g->rows; ++r) {
            for (i = 0; i < g->count; ++i)
                printf("%s%08x", i ? " " : "", buffer[(g->row + r) * width + g->x + i]);
            printf("\n");
        }
    }
    /* painting must not touch a pixel outside the boxes */
    {
        unsigned bad = 0, in;
        for (r = 0; r < height; ++r)
            for (i = 0; i < width; ++i) {
                in = 0;
                for (n = 0; n < cap.count; ++n)
                    if (r >= cap.region[n].row && r < cap.region[n].row + cap.region[n].rows &&
                        i >= cap.region[n].x && i < cap.region[n].x + cap.region[n].count) in = 1;
                if (!in && buffer[r * width + i] != 0x55555555u) ++bad;
            }
        printf("%u\n", bad);
    }
    return 0;
}
'''


def build_host_renderer(folder):
    source = folder / 'render_ref.c'
    source.write_text(HARNESS.replace('FONT_HEADER', str(GAME.parents[1] / 'runtime/font_latin.h')))
    binary = folder / 'render_ref'
    subprocess.run(['cc', '-O1', '-Wall', '-DEVA_FONT_QUAL=', '-I', str(HERE), str(source), str(HERE / 'subtitles.c'),
                    '-o', str(binary)], check=True)
    return binary


def host_render(binary, text, width, height):
    """Returns [(row, x, count, rows, [row words...])] for each drawn line."""
    out = subprocess.run([str(binary), text, str(width), str(height)], check=True,
                         capture_output=True, text=True).stdout.splitlines()
    count, regions, at = int(out[0]), [], 1
    for _ in range(count):
        row, x, n, rows = map(int, out[at].split())
        words = []
        for r in range(rows):
            line = [int(w, 16) for w in out[at + 1 + r].split()]
            require(len(line) == n, 'host renderer row length mismatch')
            words.append(line)
        regions.append((row, x, n, rows, words))
        at += 1 + rows
    require(int(out[at]) == 0, 'host painter wrote outside the caption boxes')
    return regions


def catalog():
    streams = json.loads((GAME / 'research/movies.json').read_text())['streams']
    return [s for s in streams if s['kind'] == 'FILM']


def load_rows(cue):
    path = GAME / 'subtitles' / f'{cue}.csv'
    with path.open(encoding='utf-8-sig', newline='') as file:
        return [(int(r['start']), int(r['end']), r['english']) for r in csv.DictReader(file)]


def frames_in(start, end, step=40):
    return (end - 1) // step - (start - 1) // step if start > 0 else (end - 1) // step + 1


def identify(films, header):
    clock, samples = header['clock'], header['samples']
    found = [f for f in films if (f['width'], f['height'], f['clock_hz'], f['chunks']) ==
             (320, 176, clock, samples)]
    require(len(found) == 1, f'no unique 320x176 catalog movie for clock {clock}, samples {samples}')
    return int(found[0]['name'].split('.')[0])


def counters(data, symbols, boot):
    blob = data['blob']
    require(u32(blob, BASE, boot + 28) == 0 and u32(blob, BASE, boot + 32) == vh.BOOT_DONE and
            u32(blob, BASE, boot + 36) == 1, 'SDK image boot or hook install not reported')
    return {n: vh.read_symbol(data, symbols, n) for n in COUNTERS}


def spans_of(regions):
    return [(row0 + r, x, count) for row0, x, count, nrows, _ in regions for r in range(nrows)]


def check(args, label, seconds, played, binary, films, pack, blob_length, symbols, boot, summary):
    """Try checkpoints seconds, seconds + 0.04, ... until both kinds of dump have passed.

    The native callback occupies a large share of each 15 fps frame, so many dumps land inside
    it. Two kinds are usable, anything else is skipped as inconclusive:
      clean     eva_saved == 0, last tick == last draw tick: the hook is idle. The source buffer
                must equal the control (restore worked), VDP2 must hold the caption, counters
                must match the CSVs.
      callback  eva_saved == 2: the caption is painted into the source buffer and not yet
                restored. The source rows in the boxes must equal the host render, every other
                source byte must equal a control dump of the same movie state, and the save
                buffer must equal that control's pixels at the box spans. (A clean dump cannot
                prove the save buffer: the decoder may already have written the next frame.)"""
    done = {}
    for attempt in range(24):
        at = round(seconds + 0.04 * attempt, 2)
        packed = vh.run(args, f'{label}-{at}-pack', at, pack, blob_length)
        c = counters(packed, symbols, boot)
        if c['eva_last_tick'] != c['eva_last_draw_tick']:
            kind = None
        elif c['eva_saved'] == 0:
            kind = 'clean'
        elif c['eva_saved'] == 2:
            kind = 'callback'
        else:
            kind = None
        if kind is None or kind in done:
            if kind is None:
                print(f'{label}: {at}s dump landed mid-frame (last tick {c["eva_last_tick"]}, last draw '
                      f'{c["eva_last_draw_tick"]}, saved {c["eva_saved"]}); trying a later checkpoint')
            if len(done) == 2:
                break
            continue
        # A no-pack boot can sit a frame away from a pack boot at the same emulated time, so
        # the control runs at nearby times and must land on the pack's exact sample and tick.
        pack_state = vh.movie_state(packed['high'], packed['low'])
        # A probe control at the same emulated time gives the playback lag of the pack. With a
        # cartridge-memory save buffer the emulated pack plays behind the control (see README),
        # so later controls are shifted by the sample difference at 15 samples per second.
        probe = vh.run(args, f'{label}-{at}-control-probe', at, args.out / 'no-control-pack.lang', 0)
        probe_state = vh.movie_state(probe['high'], probe['low'])
        shift = 0.0
        if probe_state and probe_state['header_sha256'] == pack_state['header_sha256']:
            shift = round(round(-(probe_state['sample'] - pack_state['sample']) / 15 / 0.04) * 0.04, 2)
        summary[label + '-control-shift-seconds'] = shift
        if probe_state and probe_state['header_sha256'] == pack_state['header_sha256']:
            summary.setdefault(label + '-probe-sample-lag', []).append(
                {'seconds': at, 'control_minus_pack_samples': probe_state['sample'] - pack_state['sample']})
        offsets = [round(shift + 0.02 * k, 2) for k in range(-6, 8)]
        with ThreadPoolExecutor(max_workers=10) as executor:
            jobs = [(off, executor.submit(vh.run, args, f'{label}-{at}-control{off:+}', round(at + off, 2),
                                          args.out / 'no-control-pack.lang', 0))
                    for off in offsets if at + off > 0]
            controls = [(off, job.result()) for off, job in jobs]
        match = [(off, ctl) for off, ctl in controls
                 if vh.movie_state(ctl['high'], ctl['low']) == pack_state]
        if not match:
            print(f'{label}: {at}s no control offset reached the pack movie state {pack_state}')
            continue
        try:
            result = compare(args, label, at, played, binary, films, symbols, match, controls, packed, c, kind, summary)
        except ValueError as exc:
            summary.setdefault(label + '-rejected', []).append({'seconds': at, 'kind': kind, 'reason': str(exc)})
            print(f'{label}: {at}s {kind} dump rejected: {exc}')
            continue
        done[kind] = result
        print(f'{label}: {at}s {kind} dump PASS')
        if len(done) == 2:
            break
    lags = [x['control_minus_pack_samples'] for x in summary.get(label + '-probe-sample-lag', [])]
    # control minus pack: positive means the pack plays behind (a stall); negative means ahead.
    require(not lags or max(lags) <= LAG_LIMIT,
            f'{label}: pack plays {lags} samples behind the same-time control (limit {LAG_LIMIT})')
    if len(done) != 2:
        raise ValueError(f'{label}: needed a clean and a callback dump, passed {sorted(done)}')
    summary[label] = done['clean']
    summary[label]['callback_dump'] = done['callback']


def frt_summary(label, c):
    """Convert FRC ticks of the hook alone (trampoline and native callback excluded)."""
    divider = FRT_DIVIDER.get(c['eva_frt_tcr'] & 3)
    require(divider is not None, f'{label}: FRT clocked externally (TCR {c["eva_frt_tcr"]:#x})')

    def us(ticks):
        return {f'phi_{phi}MHz': round(ticks * divider / phi, 1) for phi in PHI_MHZ}
    frt = {'tcr': c['eva_frt_tcr'], 'divider': divider, 'last_before_ticks': c['eva_last_frt_before'],
           'last_after_ticks': c['eva_last_frt_after'], 'max_ticks': c['eva_max_frt'],
           'max_us': us(c['eva_max_frt']), 'last_before_us': us(c['eva_last_frt_before']),
           'last_after_us': us(c['eva_last_frt_after'])}
    require(c['eva_max_frt'] > 0 and c['eva_max_frt'] >= max(c['eva_last_frt_before'], c['eva_last_frt_after']),
            f'{label}: FRT counters not populated {c}')
    return frt


def compare(args, label, seconds, played, binary, films, symbols, matches, controls, packed, c, kind, summary):
    require('trans: loaded ' in packed['log'], f'{label}: pack was not loaded')
    require(u32(packed['high'], HIGH, vh.CALLBACK_LITERAL) ==
            vh.symbol_address(symbols, 'eva_movie_hook'), f'{label}: callback literal wrong')
    state = vh.movie_state(packed['high'], packed['low'])
    require(state, f'{label}: no movie state')
    header = {'clock': state['timebase'],
              'samples': u32(packed['low'], LOW, 0x280000 + 60)}
    cue = identify(films, header)
    require(cue not in played, f'{label}: current movie listed as played')
    require(c['eva_dma_timeouts'] == 0, f'{label}: DMA timeouts {c}')
    require(c['eva_hook_calls'] >= c['eva_fresh_frames'] >= c['eva_matching_frames'] >=
            c['eva_drawn_frames'] > 0, f'{label}: counters inconsistent {c}')
    require(c['eva_last_pixel_addr'] == 0x06089000, f'{label}: wrong source buffer base')
    tick = c['eva_last_draw_tick']
    rows_now = [r for r in load_rows(cue) if r[0] <= tick]
    current = [r for r in rows_now if r[0] <= tick < r[1]]
    require(len(current) == 1, f'{label}: no caption row covers tick {tick}')
    regions = host_render(binary, current[0][2], 320, 176)
    spans = spans_of(regions)
    require(c['eva_box_rows'] == len(spans), f'{label}: box rows {c["eva_box_rows"]} != {len(spans)}')
    frt = frt_summary(label, c)
    surface = slice(0x89000, 0x89000 + 320 * 176 * 4)
    save_at = SAVE_BASE - HIGH
    require(c['eva_window_busy'] == 0 and c['eva_budget_skip'] == 0,
            f'{label}: window busy or budget skip {c}')
    window = packed['high'][save_at:save_at + SAVE_WORDS * 4]
    hot = vh.check_hot(packed, symbols, args.elf)
    require(c['eva_hot_corrupt'] == 0 and c['eva_glyph_overflow'] == 0 and c['eva_row_overflow'] == 0,
            f'{label}: hot corrupt / glyph or row overflow {c}')
    if kind == 'clean':  # zero invariant whenever the hook is outside a callback
        require(not any(window), f'{label}: save window not all zero outside the callback')
    else:
        used = sum(count for _, _, count in spans) * 4
        require(not any(window[used:]), f'{label}: save window non-zero beyond the words in use')

    def span_bytes(buf, row, x, count):
        at = 0x89000 + (row * 320 + x) * 4
        return buf[at:at + count * 4]

    expected_save = b''.join(span_bytes((matches[0][1])['high'], *s) for s in spans)
    white = sum(w == 0x80ffffff for _, _, _, _, rows in regions for line in rows for w in line)
    result = {'seconds': seconds, 'cue': cue, 'tick': tick, 'caption': current[0][2], 'counters': c, 'hot_image': hot,
              'box_rows': len(spans), 'white_pixels': white, 'frt': frt, 'movie': state}
    print(f'{label}: irq calls {c["eva_irq_calls"]} restores {c["eva_irq_restores"]} idle misses {c["eva_irq_idle_misses"]} fast {c["eva_fast_restores"]} max irq-restore ticks {c["eva_max_frt_irq"]}')
    print(f'{label}: {seconds}s {kind}: eva_max_frt {c["eva_max_frt"]} ticks (TCR {c["eva_frt_tcr"]:#x}, '
          f'phi/{frt["divider"]}) = {frt["max_us"]} us; last before {frt["last_before_us"]} us, '
          f'last after {frt["last_after_us"]} us')

    if kind == 'callback':
        require(c['eva_restore_count'] + 1 == c['eva_drawn_frames'],
                f'{label}: draws/restores inconsistent mid-callback {c}')
        # Source buffer: boxes hold the caption, everything else equals a control of this state.
        mask = bytearray(320 * 176 * 4)
        for (row, x, count), words in zip(spans, [w for *_, rows in regions for w in rows]):
            at = (row * 320 + x) * 4
            require(span_bytes(packed['high'], row, x, count) ==
                    b''.join(struct.pack('>I', w) for w in words),
                    f'{label}: source row {row} does not hold the host-rendered caption')
            mask[at:at + count * 4] = b'\xff' * (count * 4)
        chosen = None
        for off, ctl in matches:
            diff = sum(a != b and not m for a, b, m in
                       zip(ctl['high'][surface], packed['high'][surface], mask))
            if diff == 0:
                chosen = (off, ctl)
                break
        require(chosen, f'{label}: no control matches the pack source buffer outside the boxes')
        off, control = chosen
        expected_save = b''.join(span_bytes(control['high'], *s) for s in spans)
        require(packed['high'][save_at:save_at + len(expected_save)] == expected_save,
                f'{label}: save buffer differs from the control source pixels at the caption spans')
        changed = sum(a != b for a, b, m in zip(control['high'][surface], packed['high'][surface], mask) if m)
        require(changed > 0, f'{label}: caption identical to control')
        result.update({'control_offset_seconds': off, 'save_buffer_checked_bytes': len(expected_save),
                       'source_bytes_changed_inside_caption': changed,
                       'source_bytes_outside_caption_differing': 0})
        return result

    # clean dump: the hook is idle. Every restore came from the fast path or the DMA0-end
    # handler, none from the frame_before last-resort path.
    require(c['eva_orphan_restores'] == 0, f'{label}: orphan restores {c}')
    require(c['eva_irq_absent'] == 0, f'{label}: movie latched off, no interrupt restores {c}')
    require(c['eva_fast_restores'] + c['eva_irq_restores'] == c['eva_drawn_frames'],
            f'{label}: restore accounting {c}')
    if args.irq_only:
        require(c['eva_irq_calls'] > 0, f'{label}: IRQ-only build but the DMA0-end handler never ran '
                                        f'(the emulator does not raise the interrupt) {c}')
        require(c['eva_irq_restores'] == c['eva_drawn_frames'] and c['eva_fast_restores'] == 0,
                f'{label}: IRQ-only build restored outside the interrupt {c}')
    require(c['eva_saved'] == 0 and c['eva_restore_count'] == c['eva_drawn_frames'],
            f'{label}: save outstanding or restores != draws {c}')
    # Source surface: a control run with the pack's exact sample and tick must hold the same
    # Cinepak surface (the restore worked). VDP2: with the hook idle the pack's VRAM holds the
    # last transferred frame, but a control with the same sample and tick can sit before or after
    # its own transfer, so the VRAM comparison uses every control run of this checkpoint (same
    # clip, nearby times, no pack) and requires one whose VRAM outside the caption is identical.
    # The caption words themselves are checked against the host render, never a control.
    vram = packed['vdp2']
    masked = bytearray(len(vram))
    for (row, x, count), words in zip(spans, [w for *_, rows in regions for w in rows]):
        start = row * 0x800 + x * 4
        require(vram[start:start + count * 4] == b''.join(struct.pack('>I', w) for w in words),
                f'{label}: VDP2 row {row} pixels differ')
        masked[start:start + count * 4] = b'\xff' * (count * 4)
    for off, ctl in controls:
        require(u32(ctl['high'], HIGH, vh.CALLBACK_LITERAL) == vh.ORIGINAL_CALLBACK and
                'trans: loaded ' not in ctl['log'], f'{label}: control is not a no-pack run')
    same = [(off, ctl) for off, ctl in matches if ctl['high'][surface] == packed['high'][surface]]
    require(same, f'{label}: Cinepak surface differs from every same-state control')
    best = None
    for off, ctl in controls:
        outside = sum(a != b and not m for a, b, m in zip(vram, ctl['vdp2'], masked))
        if best is None or outside < best[0]:
            best = (outside, off, ctl)
        if not outside:
            break
    require(best[0] == 0, f'{label}: closest control VDP2 (offset {best[1]}) still differs by '
                          f'{best[0]} bytes outside the caption')
    off, control = same[0][0], best[2]
    vdp2_offset = best[1]
    expected_renders = len(rows_now)
    expected_drawn = 0
    for other in played:
        for start, end, _ in load_rows(other):
            expected_renders += 1
            expected_drawn += frames_in(start, end)
    for start, end, _ in rows_now:
        expected_drawn += frames_in(start, min(end, tick + 1))
    require(c['eva_render_count'] == expected_renders,
            f'{label}: prepare count {c["eva_render_count"]} != distinct captions {expected_renders}')
    # Frames land every 40 native ticks; a few more draws than the estimate are tolerated and
    # reported (the surplus is not explained), but a per-clip mix-up would be off by hundreds.
    require(0 <= c['eva_drawn_frames'] - expected_drawn <= DRAW_TOLERANCE,
            f'{label}: drawn frames {c["eva_drawn_frames"]} vs cadence estimate {expected_drawn}')
    require(c['eva_render_count'] < c['eva_drawn_frames'], f'{label}: preparing per frame')
    require(c['eva_identity_checks'] < c['eva_fresh_frames'] // 4 + 8,
            f'{label}: identity re-evaluated too often {c}')

    base = control['vdp2']
    outside = 0
    inside = sum(a != b for a, b, m in zip(vram, base, masked) if m)
    require(inside > 0, f'{label}: caption identical to control')
    # Informational: the decoder may already have written the next frame over the spans.
    saved_now = packed['high'][save_at:save_at + len(expected_save)] == \
        b''.join(span_bytes(packed['high'], *s) for s in spans)
    result.update({
        'control_offset_seconds': off, 'vdp2_control_offset_seconds': vdp2_offset, 'expected_renders': expected_renders,
        'expected_drawn': expected_drawn, 'changed_bytes_inside_caption': inside,
        'bytes_outside_caption_differing': outside,
        'save_equals_current_surface_informational': saved_now,
        'vdp2_sha256': {'control': digest(base), 'pack': digest(vram)},
        'control_frame_crc_changed': vh.compare_crcs(control['crcs'], packed['crcs']),
    })
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--ssrun', type=Path, required=True)
    parser.add_argument('--bios-jp', type=Path, required=True)
    parser.add_argument('--cue', type=Path, required=True)
    parser.add_argument('--pack', type=Path, required=True)
    parser.add_argument('--elf', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--irq-only', action='store_true',
                        help='pack was built with --irq-only: require every restore from the interrupt')
    parser.add_argument('--only', choices=('4007', '4001'), help='run one checkpoint')
    args = parser.parse_args()
    for name in ('ssrun', 'bios_jp', 'cue', 'pack', 'elf', 'out'):
        setattr(args, name, getattr(args, name).resolve())
    pack_bytes, elf_bytes = args.pack.read_bytes(), args.elf.read_bytes()
    _, sections = vh.parse_pack(pack_bytes)
    elf_blob, symbols = vh.read_elf(elf_bytes)
    vh.merge_hot(symbols, args.elf)
    blob = sections[b'BLOB'][8:]
    require(len(blob) == len(elf_blob), 'BLOB/ELF length mismatch')
    boot = vh.symbol_address(symbols, 'roo_boot_info')
    subprocess.run([sys.executable, str(vh.ROOT / 'tools/trans'), 'check', str(args.pack),
                    str(args.cue)], check=True)
    args.out.mkdir(parents=True)
    films = catalog()
    summary = {}
    with tempfile.TemporaryDirectory() as tmp:
        binary = build_host_renderer(Path(tmp))
        # 4007 first caption at 52 s. 4007 plays through, then 4001 starts shortly before 95 s.
        if args.only in (None, '4007'):
            check(args, 'c4007-52', 52, [], binary, films, args.pack, len(blob), symbols, boot, summary)
        if args.only in (None, '4001'):
            check(args, 'c4001-95.04', 95.04, [4007], binary, films, args.pack, len(blob),
                  symbols, boot, summary)
    summary['pack_sha256'] = digest(pack_bytes)
    summary['elf_sha256'] = digest(elf_bytes)
    summary['blob_bytes'] = len(blob)
    (args.out / 'result.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({k: v for k, v in summary.items()
                      if k in ('pack_sha256', 'blob_bytes')}, indent=2))
    for label in [k for k in ('c4007-52', 'c4001-95.04') if k in summary]:
        s = summary[label]
        print(label, 'PASS', s['counters'], 'rows', s['box_rows'], 'save buffer checked bytes',
              s['callback_dump']['save_buffer_checked_bytes'])


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc))
