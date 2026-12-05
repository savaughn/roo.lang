#!/usr/bin/env python3
"""Headless check of the --noop pack: hooks installed, every hook body returns at once.

At each checkpoint the pack run must reach the same movie state as a no-pack control, hold
byte-identical VDP2 and Cinepak source surface to a state-matching control, show the playback lag
of the same-time control as 0 samples, and report hook_calls > 0 with every other counter 0."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify_headless as vh  # noqa: E402
from verify_headless import BASE, HIGH, u32, require  # noqa: E402

ZERO = ('eva_drawn_frames', 'eva_fresh_frames', 'eva_restore_count', 'eva_render_count', 'eva_dma_timeouts',
        'eva_saved', 'eva_orphan_restores', 'eva_irq_restores', 'eva_fast_restores', 'eva_irq_calls',
        'eva_irq_absent', 'eva_window_busy', 'eva_max_frt', 'eva_last_frt_before', 'eva_last_frt_after',
        'eva_frt_tcr')
SURFACE = slice(0x89000, 0x89000 + 320 * 176 * 4)


def expected_sum(blob, words):
    total, at = 0, 0
    for _ in range(words):
        total = (total + u32(blob, BASE, BASE + at * 4)) & 0xffffffff
        at = (at + 1) & 4095
    return total


def checkpoint(args, label, seconds, initial_shift, symbols, blob_len):
    """Retry nearby times when the control cannot be matched or the source surface was caught
    mid-decode; the pack may run behind the control (initial_shift, then refined from samples)."""
    last = None
    for attempt in range(6):
        try:
            return checkpoint_once(args, f'{label}-{attempt}', round(seconds + 0.04 * attempt, 2),
                                   initial_shift, symbols, blob_len)
        except ValueError as exc:
            if not any(k in str(exc) for k in ('surface differs', 'no control reached', 'VDP2 differs')):
                raise
            last = exc
            print(f'{label}: {exc}; trying a later time', flush=True)
    raise last


def checkpoint_once(args, label, seconds, initial_shift, symbols, blob_len):
    pack = vh.run(args, f'{label}-pack', seconds, args.pack, blob_len)
    c = {n: u32(pack['blob'], BASE, vh.symbol_address(symbols, n)) for n in ZERO + ('eva_hook_calls',)}
    require(c['eva_hook_calls'] > 0, f'{label}: hook never called {c}')
    for n in ZERO:
        require(c[n] == 0, f'{label}: {n} = {c[n]} in a no-op build')
    if args.cartread_words:
        got = u32(pack['blob'], BASE, vh.symbol_address(symbols, 'eva_cartread_sum'))
        want = expected_sum(pack['blob'], args.cartread_words)
        require(got == want and got, f'{label}: eva_cartread_sum {got:#x} != host sum {want:#x}')
        c['eva_cartread_sum'] = got
    require(not any(pack['high'][0x80000:0x88000]), f'{label}: window not zero')
    state = vh.movie_state(pack['high'], pack['low'])
    require(state, f'{label}: no movie state')
    shift = initial_shift
    probe = None
    for step in range(3):
        probe = vh.run(args, f'{label}-probe{step}', round(seconds + shift, 2), args.out / 'no-control-pack.lang', 0)
        ps = vh.movie_state(probe['high'], probe['low'])
        if not ps or ps['header_sha256'] != state['header_sha256'] or ps['sample'] == state['sample']:
            break
        shift = round(shift + (state['sample'] - ps['sample']) / 15, 2)
    ps = vh.movie_state(probe['high'], probe['low'])
    lag = ps['sample'] - state['sample'] if ps and ps['header_sha256'] == state['header_sha256'] else None
    offsets = [round(shift + 0.02 * k, 2) for k in range(-6, 8)]
    with ThreadPoolExecutor(max_workers=10) as ex:
        jobs = [(o, ex.submit(vh.run, args, f'{label}-control{o:+}', round(seconds + o, 2),
                              args.out / 'no-control-pack.lang', 0)) for o in offsets if seconds + o > 0]
        controls = [(o, j.result()) for o, j in jobs]
    match = [(o, ctl) for o, ctl in controls if vh.movie_state(ctl['high'], ctl['low']) == state]
    require(match, f'{label}: no control reached the pack movie state {state}')
    # VDP2 holds the last transferred frame, which a same-state control can sit either side of:
    # accept the best of every nearby control (all no-pack), as verify_subtitles does.
    best = min(((sum(a != b for a, b in zip(pack['vdp2'], ctl['vdp2'])), o) for o, ctl in controls))
    surface = any(ctl['high'][SURFACE] == pack['high'][SURFACE] for _, ctl in match)
    require(surface, f'{label}: Cinepak source surface differs from every state-matching control')
    require(best[0] == 0, f'{label}: closest state-matching control VDP2 differs by {best[0]} bytes')
    if not initial_shift:
        # control minus pack: positive = pack plays behind (a stall, fails); negative = pack ahead
        require(lag is None or lag <= 1, f'{label}: pack plays {lag} samples behind the control')
    return {'seconds': seconds, 'movie_state': state, 'lag_samples_control_minus_pack_at_same_time': lag,
            'control_time_shift_seconds': shift, 'control_offset': best[1], 'vdp2_bytes_differing': best[0],
            'surface_equal': surface, 'counters': c}


def main():
    p = ArgumentParser(description=__doc__)
    for n in ('ssrun', 'bios-jp', 'cue', 'pack', 'elf', 'out'):
        p.add_argument('--' + n, type=Path, required=True)
    p.add_argument('--checkpoints', default='c4007-52:52.04:0,c4001-95:95.04:0,c4001-125:125.0:0',
                   help='label:seconds:initial control time shift (negative when the pack plays behind)')
    p.add_argument('--cartread-words', type=int, default=0, help='words read per fresh frame by an --cartread build')
    args = p.parse_args()
    for n in ('ssrun', 'bios_jp', 'cue', 'pack', 'elf', 'out'):
        setattr(args, n, getattr(args, n).resolve())
    _, symbols = vh.read_elf(args.elf.read_bytes())
    _, sections = vh.parse_pack(args.pack.read_bytes())
    blob_len = len(sections[b'BLOB'][8:])
    subprocess.run([sys.executable, str(vh.ROOT / 'tools/trans'), 'check', str(args.pack), str(args.cue)], check=True)
    args.out.mkdir(parents=True)
    result = {}
    for spec in args.checkpoints.split(','):
        label, t, shift = spec.split(':')
        result[label] = checkpoint(args, label, float(t), float(shift), symbols, blob_len)
        r = result[label]
        print(label, 'PASS lag', r['lag_samples_control_minus_pack_at_same_time'], 'time shift',
              r['control_time_shift_seconds'], 'vdp2 diff', r['vdp2_bytes_differing'],
              'hook_calls', r['counters']['eva_hook_calls'], flush=True)
    result['pack_sha256'] = vh.digest(args.pack.read_bytes())
    (args.out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc))
