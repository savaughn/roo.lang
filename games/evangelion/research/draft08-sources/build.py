#!/usr/bin/env python3
"""Build the GS-9051 V1.005 diagnostic or authored movie subtitles."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

GAME = Path(__file__).resolve().parent
ROOT = GAME.parents[1]
TRANS = ROOT / 'tools' / 'trans'


def trans(*args, **kwargs):
    return subprocess.run([sys.executable, str(TRANS), *map(str, args)], check=True, **kwargs)


def header_key(assets, film):
    path = assets / film['name']
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != film['sha256']:
        raise ValueError(f'{path}: asset hash does not match the catalog')
    key = 2166136261
    for word, in struct.iter_unpack('>I', data[:film['header_bytes']]):
        key = ((key ^ word) * 16777619) & 0xffffffff
    return key


SAVE_WORDS = 8192  # runtime save window (subtitles.h EVA_SAVE_WORDS)
largest = [(0, '', 0)]


def subtitle_source(paths, assets=None, idle_polls=8):
    catalog = json.loads((GAME / 'research/movies.json').read_text())['streams']
    films = [entry for entry in catalog if entry['kind'] == 'FILM']
    by_name = {entry['name']: entry for entry in films}
    font = bytes.fromhex(' '.join(re.findall(r'0x([0-9a-f]{2})\b',
                         (ROOT / 'runtime/font_latin.h').read_text())))
    advances = {}
    for i in range(int.from_bytes(font[:2], 'big')):
        entry = 2 + i * 5
        code = int.from_bytes(font[entry:entry + 2], 'big')
        glyph_offset = int.from_bytes(font[entry + 2:entry + 5], 'big')
        advances[code] = font[glyph_offset]
    movies, rows, seen = [], [], set()
    largest[0] = (0, '', 0)
    for path in paths:
        movie = by_name.get(path.stem + '.CPK')
        if not movie or (movie['width'], movie['height']) not in ((320, 176), (192, 144)):
            raise ValueError(f'{path}: requires a catalogued 320x176 or 192x144 movie')
        cue = int(path.stem)
        if cue in seen:
            raise ValueError(f'{path}: duplicate movie CSV')
        seen.add(cue)
        clock, samples = movie['clock_hz'], movie['chunks']
        width = movie['width']
        matching = [m for m in films if (m['width'], m['height'], m['clock_hz'], m['chunks']) ==
                    (width, movie['height'], clock, samples)]
        key = 0
        if width == 192:
            if assets is None:
                raise ValueError(f'{path}: 192x144 subtitles require --assets with extracted movies')
            key = header_key(assets, movie)
            if any(header_key(assets, other) == key for other in matching if other != movie):
                raise ValueError(f'{path}: ambiguous small-movie header fingerprint')
        elif len(matching) != 1:
            raise ValueError(f'{path}: ambiguous runtime FILM signature')
        duration = round(movie['duration_seconds'] * clock)
        with path.open(encoding='utf-8-sig', newline='') as file:
            captions = []
            for line, row in enumerate(csv.DictReader(file), 2):
                try:
                    start, end = int(row['start']), int(row['end'])
                    caption = row['english'].encode('ascii')
                    if int(row['cue']) != cue or not 0 <= start < end <= duration:
                        raise ValueError('cue or time outside the matching movie')
                    lines = caption.split(b'|')
                    if (len(lines) > 2 or any(not part.strip() or len(part) > 28 for part in lines)
                            or any(byte < 32 or byte > 126 for byte in caption)):
                        raise ValueError('expected one or two printable ASCII lines of at most 28 characters')
                    if any(sum(advances[byte] for byte in part) > width - 6 for part in lines):
                        raise ValueError('caption line exceeds the movie bitmap width')
                    footprint = sum(16 * (sum(advances[byte] for byte in part) + 4) for part in lines)
                    largest[0] = max(largest[0], (footprint, path.name, line))
                    if footprint > SAVE_WORDS:
                        raise ValueError(f'save footprint {footprint} words exceeds the {SAVE_WORDS}-word save window')
                except (KeyError, TypeError, ValueError) as exc:
                    raise ValueError(f'{path}:{line}: {exc}') from exc
                captions.append((start, end, caption))
        if not captions:
            raise ValueError(f'{path}: contains no English caption rows')
        captions.sort()
        if any(previous[1] > current[0] for previous, current in zip(captions, captions[1:])):
            raise ValueError(f'{path}: overlapping captions')
        movies.append(f'{{{samples}u, {clock}u, {cue}u, {width}u, {key}u}}')
        rows.extend(struct.pack('>III64s', cue, start, end, caption) for start, end, caption in captions)

    data = struct.pack('>I', len(rows)) + b''.join(rows)
    encoded = ',\n'.join(', '.join(map(str, data[i:i + 24])) for i in range(0, len(data), 24))
    return '\n'.join((
        '#include ' + json.dumps(str(GAME / 'runtime/subtitles.h')),
        'const struct eva_movie eva_movies[] = {' + ', '.join(movies or ['{0, 0, 0, 0, 0}']) + '};',
        f'const unsigned eva_movie_count = {len(movies)}u;',
        f'const unsigned eva_idle_polls = {idle_polls}u;',
        'const unsigned char eva_subtitle_bytes[] = {\n' + encoded + '\n};',
        'const unsigned eva_subtitle_length = sizeof(eva_subtitle_bytes);',
        '',
    ))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True, type=Path, help='matching local CUE')
    parser.add_argument('--out', required=True, type=Path, help='new build directory')
    parser.add_argument('--subtitles', type=Path, nargs='+', help='authored movie CSVs named by FILM ID')
    parser.add_argument('--assets', type=Path, help='verified local FILM extractions for 192x144 subtitles')
    parser.add_argument('--irq-only', action='store_true',
                        help='test build: no fast-path polls, every restore comes from the DMA0-end interrupt')
    parser.add_argument('--noop', action='store_true',
                        help='test build: hooks installed, every hook body returns at once (idle polls = 0xffffffff)')
    parser.add_argument('--cartread', type=int, metavar='KB',
                        help='experiment: --noop plus KB kilobytes of uncached cartridge reads per fresh frame')
    parser.add_argument('--telemetry', action='store_true',
                        help='caption box shows live hook counters (runtime/telemetry.c) instead of the CSV text')
    a = parser.parse_args()
    target = GAME / 'target.json'
    observed = trans('fingerprint', a.image, capture_output=True, text=True)
    if json.loads(observed.stdout) != json.loads(target.read_text()):
        parser.error('disc does not match GS-9051 V1.005 target.json')

    try:
        source = subtitle_source(a.subtitles or [], a.assets, (0xc0000000 | a.cartread * 256) if a.cartread else 0xffffffff if a.noop else 0 if a.irq_only else 8)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if a.subtitles:
        print(f'largest caption save footprint: {largest[0][0]} words ({largest[0][1]} line {largest[0][2]}) of {SAVE_WORDS}')
    a.out.mkdir(parents=True, exist_ok=False)
    if a.telemetry and not a.subtitles:
        parser.error('--telemetry needs --subtitles (the CSV rows set when the readout is shown)')
    name = ('evangelion-telemetry' if a.telemetry else 'evangelion-subtitles') if a.subtitles else 'evangelion-4013-test'
    elf = a.out / (name + '.elf')
    pack = a.out / (name + '.eng')
    runtime = GAME / 'runtime'
    data = a.out / 'subtitle_data.c'
    data.write_text(source, encoding='ascii')
    sources = ['boot.c', 'hook.c', 'movie_hook.S', 'caption.c', 'subtitles.c']
    if a.telemetry:
        sources.append('telemetry.c')
    trans('compile', *(runtime / name for name in sources),
          ROOT / 'runtime/subtitle_core.c', data, '-o', elf)
    trans('pack', '--elf', elf, '--image', a.image, '--target', target,
          '--physical-disc', '-o', pack)
    trans('check', pack, a.image)


if __name__ == '__main__':
    main()
