#!/usr/bin/env python3
"""Replay the rerelease opening and collect RAM evidence without screenshots."""
import argparse
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ssrun', type=Path, required=True)
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--pack', type=Path)
    parser.add_argument('--stock-trace', type=Path, help='probe directory from prepare_stock_trace.py')
    parser.add_argument('--seconds', type=float, default=379.25)
    routes = parser.add_mutually_exclusive_group()
    routes.add_argument('--north-route', action='store_true',
                        help='take the north exit from the opening map in a stock replay')
    routes.add_argument('--guard-route', action='store_true',
                        help='take the north exit and speak to the first guard in a stock replay')
    parser.add_argument('--dump-blob', action='store_true')
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    if args.pack and args.stock_trace:
        raise ValueError('Use a stock cooked test image with the RAM probe')
    north = args.north_route or args.guard_route
    if north and not args.stock_trace:
        raise ValueError('The north and guard routes use the stock replay timings')
    args.out.parent.mkdir(parents=True, exist_ok=True)
    backend = 'stock' if args.stock_trace else 'saroo'
    command = [str(args.ssrun.resolve()), '--cue', str(args.image), '--backend', backend,
               '--out', str(args.out), '--seconds', str(args.seconds)]
    if args.pack:
        command.extend(('--pack', str(args.pack)))
    start_presses = (23, 38, 90, 110, 225)
    advance_presses = (51, 66, 132, 150, 170, 190, 215, 245, 255, 265, 275,
                       285, 300, 315, 325, 335, 345, *range(349, 445, 3))
    inputs = [(time, 'start') for time in start_presses] + [(time, 'a') for time in advance_presses]
    if args.stock_trace:
        inputs = [(time - 4.3, button) for time, button in inputs]
        if north:
            inputs.extend((time, 'a') for time in range(446, 933, 3))
            inputs.extend((time, 'up') for time in (940, 942, 944))
            stop = 1040 if args.guard_route else int(args.seconds) + 1
            inputs.extend((time, 'a') for time in range(952, stop, 3))
            if args.guard_route:
                inputs.append((1042, 'right'))
                inputs.extend((time, 'up') for time in range(1044, 1058, 2))
                inputs.extend((time, 'a') for time in range(1060, int(args.seconds) + 1, 3))
        else:
            inputs.extend((time, 'a') for time in range(446, int(args.seconds) + 1, 3))
    for time, button in sorted(inputs):
        if time < args.seconds:
            duration = ':0.25' if north and time >= 940 else ''
            command.extend(('--press', f'{time:g}:{button}{duration}'))
    command.extend(('--dump', f'0x00200000:262144:{args.out / "lowram.bin"}',
                    '--dump', f'0x0607e000:65536:{args.out / "highram.bin"}'))
    if args.stock_trace:
        command.extend(('--cart', 'extram4',
                        '--load', f'0x027e0000:{args.stock_trace / "trace.bin"}@45',
                        '--load', f'0x06063768:{args.stock_trace / "init-literal.bin"}@45',
                        '--dump', f'0x027e0000:65536:{args.out / "blob.bin"}'))
        paired = args.stock_trace / 'paired.bin'
        if paired.is_file():
            literal = (args.stock_trace / 'font-literal.bin').resolve(strict=True)
            command.extend(('--load', f'0x02700000:{paired}@45',
                            '--load', f'0x0604f4bc:{literal}@45'))
    elif args.dump_blob:
        command.extend(('--dump', f'0x02800000:65536:{args.out / "blob.bin"}'))
    subprocess.run(command, check=True)


if __name__ == '__main__':
    main()
