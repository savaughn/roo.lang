#!/usr/bin/env python3
"""Rolling-window check: a movie with more rows than the hot window (EVA_HOT_ROWS).

Takes a 4001 test CSV (consecutive rows from tick 0, kept outside games/evangelion/subtitles/)
and the pack built from it. A probe run finds the emulated time at which 4001 reaches a given
tick, then the verify_subtitles checkpoint logic (clean and mid-callback dumps, host-rendered
caption words, no byte outside the caption changed, SAVE region zero, hot image intact) runs in
the middle of the first rows of each window and just after each reload, and the
eva_window_reloads counter is compared with the expected number of reloads.
"""
from argparse import ArgumentParser
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify_headless as vh  # noqa: E402
import verify_subtitles as vs  # noqa: E402
from verify_headless import require  # noqa: E402

HOT_ROWS = 64  # EVA_HOT_ROWS
# A caption on every frame for up to 90 s makes the emulated pack drift behind the no-pack control by
# about 1 sample per 12 s (measured: 3 samples at 34 s; draft-09 without a caption does not drift).
# The checks pick controls at the pack's exact sample, so drift only needs a wider allowance.
vs.LAG_LIMIT = 12
vs.DRAW_TOLERANCE = 24  # the cadence estimate (40 ticks per frame) loses about 1 draw per 5 s over a minute of captions


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ('ssrun', 'bios-jp', 'cue', 'pack', 'elf', 'out', 'csv'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--rows', type=int, nargs='+', required=True, help='0-based row indexes to check')
    parser.add_argument('--probe', type=float, default=125.0, help='emulated second used to calibrate the tick')
    args = parser.parse_args()
    for name in ('ssrun', 'bios_jp', 'cue', 'pack', 'elf', 'out', 'csv'):
        setattr(args, name, getattr(args, name).resolve())
    args.irq_only = False
    with args.csv.open(encoding='utf-8-sig', newline='') as file:
        table = [(int(r['start']), int(r['end']), r['english']) for r in csv.DictReader(file)]
    vs.load_rows = lambda cue: table if cue == 4001 else []
    pack_bytes = args.pack.read_bytes()
    _, sections = vh.parse_pack(pack_bytes)
    elf_blob, symbols = vh.read_elf(args.elf.read_bytes())
    vh.merge_hot(symbols, args.elf)
    blob = sections[b'BLOB'][8:]
    boot = vh.symbol_address(symbols, 'roo_boot_info')
    subprocess.run([sys.executable, str(vh.ROOT / 'tools/trans'), 'check', str(args.pack), str(args.cue)], check=True)
    args.out.mkdir(parents=True)
    probe = vh.run(args, 'probe', args.probe, args.pack, len(blob))
    c = vs.counters(probe, symbols, boot)
    origin = args.probe - c['eva_last_tick'] / 600
    print(f'probe: {args.probe}s is tick {c["eva_last_tick"]}; tick 0 at about {origin:.2f}s')
    summary, films = {}, vs.catalog()
    with tempfile.TemporaryDirectory() as tmp:
        binary = vs.build_host_renderer(Path(tmp))
        for index in args.rows:
            start, end, text = table[index]
            seconds = round(origin + start / 600 + 0.15, 2)
            label = f'row{index + 1:02}'
            vs.check(args, label, seconds, [], binary, films, args.pack, len(blob), symbols, boot, summary)
            for kind in ('clean', 'callback_dump'):
                counters = summary[label]['counters'] if kind == 'clean' else summary[label]['callback_dump']['counters']
                tick = counters['eva_last_draw_tick']
                row = next(i for i, r in enumerate(table) if r[0] <= tick < r[1])
                require(row == index, f'{label} {kind}: caption row {row + 1} painted, expected {index + 1}')
                expected = row // HOT_ROWS
                require(counters['eva_window_reloads'] == expected,
                        f'{label} {kind}: window reloads {counters["eva_window_reloads"]}, expected {expected}')
            print(f'{label}: caption {text!r} painted at ticks {summary[label]["tick"]}, '
                  f'reloads {summary[label]["counters"]["eva_window_reloads"]}')
    summary['pack_sha256'] = vh.digest(pack_bytes)
    (args.out / 'result.json').write_text(json.dumps(summary, indent=2) + '\n')
    print('WINDOW PASS rows', [i + 1 for i in args.rows])


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc))
