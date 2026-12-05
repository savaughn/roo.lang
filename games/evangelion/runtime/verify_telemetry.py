#!/usr/bin/env python3
"""Headless check of the --telemetry pack: the caption box shows the live hook counters.

At each checkpoint it takes a clean dump (hook idle, telemetry text painted), decodes the text from
the dumped eva_telemetry_buffer, host-renders it with the shipped subtitles.c, and requires the
VDP2 caption words to equal that render, no VDP2 byte outside the boxes to differ from a no-pack
control, and the save window to be all zero. It prints every counter as a baseline for comparing
against a photograph of the Saturn screen.
"""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify_headless as vh  # noqa: E402
import verify_subtitles as vs  # noqa: E402
from verify_headless import BASE, HIGH, u32, require  # noqa: E402

NAMES = ('eva_hook_calls', 'eva_hook_calls_movie', 'eva_fresh_frames', 'eva_drawn_frames', 'eva_restore_count',
         'eva_render_count', 'eva_dma_timeouts', 'eva_window_busy', 'eva_budget_skip', 'eva_irq_absent',
         'eva_orphan_restores', 'eva_irq_restores', 'eva_fast_restores', 'eva_irq_calls', 'eva_saved',
         'eva_last_tick', 'eva_last_draw_tick', 'eva_last_frt_before', 'eva_last_frt_after',
         'eva_last_frt_irq', 'eva_max_frt_before', 'eva_max_frt_after', 'eva_max_frt_irq', 'eva_max_frt',
         'eva_frt_total', 'eva_frt_tcr', 'eva_telemetry_gen', 'eva_painted_gen', 'eva_box_rows', 'eva_hot_corrupt')


def check(args, label, seconds, binary, symbols, blob_len):
    for attempt in range(14):
        at = round(seconds + 0.04 * attempt, 2)
        pack = vh.run(args, f'{label}-{at}-pack', at, args.pack, blob_len)
        blob = pack['blob']
        c = {n: vh.read_symbol(pack, symbols, n) for n in NAMES}
        text_at = vh.symbol_address(symbols, 'eva_telemetry_buffer') - vh.HIGH
        high = pack['high']
        text = high[text_at:high.index(b'\0', text_at)].decode('ascii')
        hot = vh.check_hot(pack, symbols, args.elf)
        clean = (c['eva_saved'] == 0 and c['eva_last_tick'] == c['eva_last_draw_tick'] and
                 c['eva_telemetry_gen'] == c['eva_painted_gen'] and text)
        if not clean:
            print(f'{label}: {at}s not a clean dump (saved {c["eva_saved"]}, gen {c["eva_telemetry_gen"]}/'
                  f'{c["eva_painted_gen"]}); trying later')
            continue
        require(not any(pack['high'][0x82000:0x88000]), f'{label}: SAVE region not zero')
        regions = vs.host_render(binary, text, 320, 176)
        require(len(regions) == 2, f'{label}: telemetry text did not lay out as two lines: {text!r}')
        spans = vs.spans_of(regions)
        words = [w for *_, rows in regions for w in rows]
        masked = bytearray(len(pack['vdp2']))
        for (row, x, count), line in zip(spans, words):
            start = row * 0x800 + x * 4
            got = pack['vdp2'][start:start + count * 4]
            if got != b''.join(struct.pack('>I', w) for w in line):
                break
            masked[start:start + count * 4] = b'\xff' * (count * 4)
        else:
            pack_state = vh.movie_state(pack['high'], pack['low'])
            probe = vh.run(args, f'{label}-{at}-probe', at, args.out / 'no-control-pack.lang', 0)
            probe_state = vh.movie_state(probe['high'], probe['low'])
            shift = 0.0
            if probe_state and pack_state and probe_state['header_sha256'] == pack_state['header_sha256']:
                shift = round(round(-(probe_state['sample'] - pack_state['sample']) / 15 / 0.04) * 0.04, 2)
            offsets = [round(shift + 0.02 * k, 2) for k in range(-6, 8)]
            with ThreadPoolExecutor(max_workers=10) as ex:
                jobs = [(o, ex.submit(vh.run, args, f'{label}-{at}-control{o:+}', round(at + o, 2),
                                      args.out / 'no-control-pack.lang', 0)) for o in offsets if at + o > 0]
                controls = [(o, j.result()) for o, j in jobs]
            controls = [(o, c_) for o, c_ in controls if vh.movie_state(c_['high'], c_['low']) == pack_state]
            if not controls:
                print(f'{label}: {at}s no control reached the pack movie state; trying later')
                continue
            best = None
            for o, ctl in controls:
                outside = sum(a != b and not m for a, b, m in zip(pack['vdp2'], ctl['vdp2'], masked))
                if best is None or outside < best[0]:
                    best = (outside, o)
                if not outside:
                    break
            if best[0]:
                print(f'{label}: {at}s closest control differs outside the caption by {best[0]} bytes; trying later')
                continue
            white = sum(w == 0x80ffffff for line in words for w in line)
            require(white > 0, f'{label}: no white pixels')
            divider = vh.FRT_DIVIDER if hasattr(vh, 'FRT_DIVIDER') else {0: 8, 1: 32, 2: 128}
            return {'seconds': at, 'text': text, 'white_pixels': white, 'footprint_words': len(spans) and
                    sum(count for _, _, count in spans), 'regions': [(r[0], r[1], r[2]) for r in regions],
                    'counters': c, 'tcr_divider': divider.get(c['eva_frt_tcr'] & 3),
                    'control_offset': best[1], 'vdp2_bytes_outside_caption_differing': 0}
        print(f'{label}: {at}s caption words differ from the host render of {text!r}; trying later')
    raise ValueError(f'{label}: no checkpoint passed')


def main():
    p = ArgumentParser(description=__doc__)
    for n in ('ssrun', 'bios-jp', 'cue', 'pack', 'elf', 'out'):
        p.add_argument('--' + n, type=Path, required=True)
    args = p.parse_args()
    for n in ('ssrun', 'bios_jp', 'cue', 'pack', 'elf', 'out'):
        setattr(args, n, getattr(args, n).resolve())
    _, symbols = vh.read_elf(args.elf.read_bytes())
    vh.merge_hot(symbols, args.elf)
    _, sections = vh.parse_pack(args.pack.read_bytes())
    blob_len = len(sections[b'BLOB'][8:])
    subprocess.run([sys.executable, str(vh.ROOT / 'tools/trans'), 'check', str(args.pack), str(args.cue)], check=True)
    args.out.mkdir(parents=True)
    result = {}
    with tempfile.TemporaryDirectory() as tmp:
        binary = vs.build_host_renderer(Path(tmp))
        for label, t in (('t125', 125.0), ('t135', 135.0)):
            result[label] = check(args, label, t, binary, symbols, blob_len)
            r = result[label]
            print(label, 'PASS', r['seconds'], repr(r['text']), 'white', r['white_pixels'])
            print('   ', json.dumps(r['counters']))
    result['pack_sha256'] = vh.digest(args.pack.read_bytes())
    (args.out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc))
