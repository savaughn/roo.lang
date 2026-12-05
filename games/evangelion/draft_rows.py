#!/usr/bin/env python3
"""Subtitle drafting helpers: ASR skeleton rows and the build's caption checks.

skeleton: write build/evangelion/translation/NNNN/skeleton.csv for every movie
          that has ASR segments and no games/evangelion/subtitles/NNNN.csv.
check:    run build.py's caption validation on the given CSVs, one by one.
          Movies longer than the hot window are fine (the runtime rolls the window).
"""
import argparse
import csv
import json
from pathlib import Path
import sys

GAME = Path(__file__).resolve().parent
ROOT = GAME.parents[1]
sys.path.insert(0, str(GAME))
import build  # noqa: E402

TRANSLATION = ROOT / 'build/evangelion/translation'
ASSETS = ROOT / 'build/evangelion/movies/assets'
SUBTITLES = GAME / 'subtitles'


def skeleton():
    films = {e['name']: e for e in json.loads((GAME / 'research/movies.json').read_text())['streams']
             if e['kind'] == 'FILM'}
    made = 0
    for folder in sorted(TRANSLATION.iterdir()):
        asr = folder / 'asr-ja.json'
        film = films.get(folder.name + '.CPK')
        if not asr.exists() or not film or (SUBTITLES / (folder.name + '.csv')).exists():
            continue
        data = json.loads(asr.read_text())
        segments = data['segments'] if isinstance(data, dict) else data
        if not segments:
            continue
        clock = film['clock_hz']
        duration = round(film['duration_seconds'] * clock)
        rows, floor = [], 0
        for n, seg in enumerate(segments, 1):
            start = max(floor, min(duration - 1, round(seg['start'] * clock)))
            end = max(start + 1, min(duration, round(seg['end'] * clock)))
            floor = end
            rows.append({'id': f'{folder.name}_{n:02}', 'japanese': seg['text'].strip(), 'english': '',
                         'note': '', 'cue': int(folder.name), 'start': start, 'end': end,
                         'seconds': f"{seg['start']:.2f}-{seg['end']:.2f}",
                         'avg_logprob': f"{seg['avg_logprob']:.2f}",
                         'no_speech_prob': f"{seg['no_speech_prob']:.2f}",
                         'clock_hz': clock, 'movie_ticks': duration, 'width': film['width']})
        with (folder / 'skeleton.csv').open('w', encoding='utf-8', newline='') as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        made += 1
    print(f'{made} skeletons written under {TRANSLATION}')


def check(paths):
    limit = build.HOT_ROWS
    failed = 0
    for path in paths:
        try:
            build.subtitle_source([path], ASSETS)
            with path.open(encoding='utf-8-sig', newline='') as file:
                rows = list(csv.DictReader(file))
            if list(rows[0]) != ['id', 'japanese', 'english', 'note', 'cue', 'start', 'end']:
                raise ValueError(f'{path}: columns must be id,japanese,english,note,cue,start,end')
            extra = f' (rolling window: {len(rows)} rows, {limit} resident)' if len(rows) > limit else ''
            print(f'ok   {path.name}: {len(rows)} rows{extra}')
        except (OSError, ValueError) as exc:
            failed += 1
            print(f'FAIL {exc}')
    return failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('skeleton')
    sub.add_parser('check').add_argument('csv', type=Path, nargs='+')
    args = parser.parse_args()
    if args.command == 'skeleton':
        skeleton()
    else:
        sys.exit(1 if check(args.csv) else 0)


if __name__ == '__main__':
    main()
