#!/usr/bin/env python3
"""Run-time movie captions for the Black/Matrix physical-disc pack (T-20115G V1.001).

The SD pack burns its English into re-encoded movie sectors, which a real drive cannot serve. This module
turns the same reviewed rows (translation/fmv/*.json) into caption bitmaps that disc_movie.c paints into each
decoded 288-pixel frame in VDP2 VRAM:

  * subtitles.json  speech subtitles of OPENING, PROLOGUE and ENDING_A-F (same font, size and positions as
                    the burned-in ones, but drawn at the full 288-pixel width);
  * opening.json    the four credit cards, as a caption beside each Japanese card;
  * chapters.json   "Chapter N" and the chapter title, at the bottom of CHAP02-10;
  * epilogue.json, endings.json   the text cards, at the bottom.

The Japanese text in the picture stays: nothing here can remove it. Overlapping rows are merged at build
time, so the runtime sees one caption per frame range. Frame numbers are the game's decode index
(0x0608697c), which counts every AVI video chunk, zero-size repeats included.

Blob (big-endian): 'BMMC', version, clip count, largest caption in pixels; per clip: movie index, height,
cue count, pad, cue offset; per cue: first frame, end frame (exclusive), caption offset; per caption: pixel
count, span count, then spans of y, x, n and n palette bytes (padded to even). Palette byte 0-31 is an opaque
grey level; 33, 34, 35 keep 3/4, 1/2, 1/4 of the frame pixel (the soft edge of the outline)."""
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
SPEC = HERE / 'fmv'
MAGIC = 0x424d4d43
WIDTH = 288
MOVIE_NAMES = 0x0607a838          # 16-byte names in 1ST.BIN; the movie index is the slot number
MAX_PIXELS = 8192                 # disc_movie.c keeps this many saved pixels per frame buffer
STYLE = dict(font='/System/Library/Fonts/Supplemental/Tahoma Bold.ttf', size=10, pitch=11, bottom=4, top=4,
             margin=8, outline=1.6, text=31.0, dark=1.0)
SS = 4
KEEP = {1: 33, 2: 34, 3: 35}      # coverage quarters -> palette byte


def movie_indices(executable, load):
    """{'OPENING': 2, ...} from the name table the game indexes with the movie number."""
    found = {}
    for slot in range(1, 32):
        raw = executable[MOVIE_NAMES + 16 * slot - load:MOVIE_NAMES + 16 * slot - load + 16]
        name = raw.split(b'\0')[0].decode('ascii', 'replace')
        if not name.endswith('.AVI'):
            break
        found[name[:-4]] = slot
    return found


def avi_info(path):
    data = Path(path).read_bytes()[:4096]
    at = data.find(b'avih')
    if at < 0:
        raise ValueError(f'{path}: no avih header')
    micro, = struct.unpack_from('<I', data, at + 8)
    frames, = struct.unpack_from('<I', data, at + 24)
    width, height = struct.unpack_from('<II', data, at + 40)
    return dict(spf=micro / 1e6, frames=frames, width=width, height=height)


def _font():
    return ImageFont.truetype(STYLE['font'], STYLE['size'] * SS)


def wrap(text, font):
    """Manual breaks, else one line if it fits, else the most balanced two-line split (as fmv_tools.wrap_sub)."""
    limit = (WIDTH - 2 * STYLE['margin']) * SS
    if '\n' in text:
        lines = text.split('\n')
    elif font.getlength(text) <= limit:
        lines = [text]
    else:
        words, best = text.split(' '), None
        for i in range(1, len(words)):
            a, b = ' '.join(words[:i]), ' '.join(words[i:])
            widest = max(font.getlength(a), font.getlength(b))
            if best is None or widest < best[0]:
                best = (widest, [a, b])
        lines = best[1]
    if max(font.getlength(line) for line in lines) > limit:
        raise ValueError(f'caption line too wide: {text!r}')
    return lines


def render(blocks, height):
    """blocks: [(lines, place)], place = ('bottom',) | ('top',) | ('at', y, 'l' | 'r' | 'c').
    Returns (text alpha, outline alpha) as float arrays of height x WIDTH."""
    font = _font()
    pitch = STYLE['pitch'] * SS
    ascent, descent = font.getmetrics()
    image = Image.new('L', (WIDTH * SS, height * SS), 0)
    draw = ImageDraw.Draw(image)
    for lines, place in blocks:
        block = pitch * (len(lines) - 1) + ascent + descent
        if place[0] == 'bottom':
            y0, align = height * SS - STYLE['bottom'] * SS - block, 'c'
        elif place[0] == 'top':
            y0, align = STYLE['top'] * SS, 'c'
        else:
            y0, align = place[1] * SS, place[2]
        if y0 < 0 or y0 + block > height * SS:
            raise ValueError(f'caption leaves the frame: {lines!r}')
        for i, line in enumerate(lines):
            length = font.getlength(line)
            if align == 'l':
                x = STYLE['margin'] * SS / 2
            elif align == 'r':
                x = WIDTH * SS - STYLE['margin'] * SS / 2 - length
            else:
                x = (WIDTH * SS - length) / 2
            draw.text((x, y0 + i * pitch), line, font=font, fill=255)
    alpha = np.asarray(image.resize((WIDTH, height), Image.BOX), np.float32) / 255.0
    padded = np.pad(alpha, 1)
    widest = np.max([padded[dy:dy + height, dx:dx + WIDTH] for dy in range(3) for dx in range(3)], 0)
    return alpha, np.clip(widest * STYLE['outline'], 0, 1)


def quantize(alpha, outline):
    """Palette-byte map (0xff = leave the frame pixel) for the runtime's two kinds of pixel."""
    cover = 1 - (1 - outline) * (1 - alpha)
    grey = STYLE['dark'] * outline * (1 - alpha) + STYLE['text'] * alpha
    out = np.full(alpha.shape, 0xff, np.uint8)
    solid = cover >= 0.8
    out[solid] = np.clip(np.rint(grey[solid]), 0, 31).astype(np.uint8)
    quarters = np.rint(cover * 4).astype(int)
    for level, code in KEEP.items():
        out[(~solid) & (cover >= 0.125) & (quarters == level)] = code
    out[(~solid) & (quarters >= 4)] = KEEP[3]
    return out


def encode(index_map):
    spans, pixels = bytearray(), 0
    count = 0
    for y in range(index_map.shape[0]):
        row = index_map[y]
        x = 0
        while x < WIDTH:
            if row[x] == 0xff:
                x += 1
                continue
            end = x
            while end < WIDTH and row[end] != 0xff:
                end += 1
            data = row[x:end].tobytes()
            spans += struct.pack('>HHH', y, x, end - x) + data + bytes(len(data) & 1)
            pixels += end - x
            count += 1
            x = end
    if pixels > MAX_PIXELS or count > 0xffff:
        raise ValueError(f'caption too large: {pixels} pixels in {count} spans')
    return struct.pack('>HH', pixels, count) + bytes(spans), pixels


def decode(blob, offset, height):
    """Palette-byte map of the caption at offset (the inverse of encode; used by tests and previews)."""
    pixels, count = struct.unpack_from('>HH', blob, offset)
    at = offset + 4
    out = np.full((height, WIDTH), 0xff, np.uint8)
    for _ in range(count):
        y, x, n = struct.unpack_from('>HHH', blob, at)
        out[y, x:x + n] = np.frombuffer(blob, np.uint8, n, at + 6)
        at += 6 + ((n + 1) & ~1)
    return out


def paint(frame555, index_map):
    """Python model of disc_movie.c paint(): frame555 is a uint16 array of VDP2 pixels (bit 15 set)."""
    out = frame555.copy()
    grey = index_map < 32
    out[grey] = 0x8000 | (index_map[grey].astype(np.uint16) * 0x0421)
    old = frame555
    m = index_map == 33
    out[m] = 0x8000 | ((old[m] & 0x7fff) - ((old[m] >> 2) & 0x1ce7))
    m = index_map == 34
    out[m] = 0x8000 | ((old[m] >> 1) & 0x3def)
    m = index_map == 35
    out[m] = 0x8000 | ((old[m] >> 2) & 0x1ce7)
    return out


def frame_of(seconds, spf):
    return int(math.ceil(seconds / spf - 1e-6))


def clip_rows(infos):
    """{clip: [(first frame, end frame, lines, place, source)]} from the reviewed row files."""
    font = _font()
    rows = {}

    def add(clip, first, end, lines, place, source):
        info = infos[clip]
        first, end = max(0, first), min(end, info['frames'])
        if first < end:
            rows.setdefault(clip, []).append((first, end, tuple(lines), place, source))

    subtitles = json.loads((SPEC / 'subtitles.json').read_text(encoding='utf-8'))['subtitles']
    for clip, cues in subtitles.items():
        spf = infos[clip]['spf']
        for cue in cues:
            add(clip, frame_of(cue['start'], spf), frame_of(cue['end'], spf), wrap(cue['en'], font),
                (cue.get('pos', 'bottom'),), 'subtitle')
    opening = json.loads((SPEC / 'opening.json').read_text(encoding='utf-8'))['clips']['OPENING']
    windows = json.loads((SPEC / 'disc-cards.json').read_text(encoding='utf-8'))['OPENING']
    if set(windows) != {card['id'] for card in opening['cards']}:
        raise ValueError('disc-cards.json does not list exactly the cards of opening.json')
    for card in opening['cards']:
        # Japanese cards sit top-left (rows 0-40) or bottom-right (rows 120-158); the English goes beside them.
        lines = card['lines']
        if card['align'] == 'l':
            place = ('at', 44, 'l')
        else:
            place = ('at', 116 - STYLE['pitch'] * (len(lines) - 1) - 13, 'r')
        first, last = windows[card['id']]['frames']
        add('OPENING', first, last + 1, lines, place, 'credit')
    chapters = json.loads((SPEC / 'chapters.json').read_text(encoding='utf-8'))['clips']
    for clip, spec in chapters.items():
        for phase in spec['phases']:
            # hold_range is where the Japanese title stands still; it is readable a little before and after
            first, last = phase['hold_range']
            add(clip, first - 4, last + 9, phase['lines'], ('bottom',), 'chapter')
    for name in ('epilogue', 'endings'):
        clips = json.loads((SPEC / f'{name}.json').read_text(encoding='utf-8'))['clips']
        for clip, spec in clips.items():
            spf = infos[clip]['spf']
            for card in spec['cards']:
                add(clip, frame_of(card['t'][0], spf), frame_of(card['t'][1], spf), card['lines'], ('bottom',),
                    'card')
    return rows


def merge(rows, height):
    """Non-overlapping [(first, end, blocks, texts)]: rows active together become one caption. Bottom rows
    stack, cards above the subtitle."""
    edges = sorted({edge for first, end, *_ in rows for edge in (first, end)})
    merged = []
    for first, end in zip(edges, edges[1:]):
        active = [row for row in rows if row[0] <= first and end <= row[1]]
        if not active:
            continue
        active.sort(key=lambda row: (row[4] == 'subtitle', row[0]))
        blocks, bottom = [], []
        for _, _, lines, place, _ in active:
            if place == ('bottom',):
                bottom += list(lines)
            else:
                blocks.append((list(lines), place))
        if bottom:
            blocks.append((bottom, ('bottom',)))
        key = json.dumps(blocks)
        if merged and merged[-1][1] == first and merged[-1][4] == key:
            merged[-1] = (merged[-1][0], end, blocks, merged[-1][3], key)
        else:
            merged.append((first, end, blocks, [' / '.join(lines) for lines, _ in blocks], key))
    return [(first, end, blocks, texts) for first, end, blocks, texts, _ in merged]


def build(executable, load, avi_dir, only=None, alias=None):
    """Returns (blob, report). alias maps a clip to the movie slot of another (emulator tests only)."""
    indices = movie_indices(executable, load)
    infos = {}
    for name in indices:
        path = Path(avi_dir) / f'{name}.AVI'
        if path.exists():
            infos[name] = avi_info(path)
    rows = clip_rows(infos)
    clips, captions, offsets, report, largest = [], bytearray(), {}, [], 0
    for clip in sorted(rows, key=lambda name: indices[name]):
        if only and clip not in only:
            continue
        info = infos[clip]
        if info['width'] != WIDTH:
            raise ValueError(f'{clip}: {info["width"]} pixels wide, not {WIDTH}')
        cues = []
        for first, end, blocks, texts in merge(rows[clip], info['height']):
            data, pixels = encode(quantize(*render(blocks, info['height'])))
            largest = max(largest, pixels)
            if data not in offsets:
                offsets[data] = len(captions)
                captions += data
            cues.append((first, end, offsets[data]))
            report.append(dict(clip=clip, first=first, end=end, seconds=[round(first * info['spf'], 2),
                                                                         round(end * info['spf'], 2)],
                               text=texts, pixels=pixels))
        slot = indices[(alias or {}).get(clip, clip)]
        clips.append((slot, info['height'], cues))
    header = 16 + 12 * len(clips)
    cue_bytes = sum(8 * len(cues) for _, _, cues in clips)
    blob = bytearray(struct.pack('>4I', MAGIC, 1, len(clips), largest))
    at = header
    for slot, height, cues in clips:
        blob += struct.pack('>HHHHI', slot, height, len(cues), 0, at)
        at += 8 * len(cues)
    base = header + cue_bytes
    for _, _, cues in clips:
        for first, end, offset in cues:
            blob += struct.pack('>HHI', first, end, base + offset)
    blob += captions
    blob += bytes(-len(blob) % 4)
    summary = dict(clips={clip: sum(1 for row in report if row['clip'] == clip) for clip in rows
                          if not only or clip in only},
                   cues=len(report), captions=len(offsets), largest_pixels=largest, bytes=len(blob))
    return bytes(blob), dict(summary=summary, cues=report, indices=indices,
                             infos={name: infos[name] for name in rows if name in infos})


def lookup(blob, slot, frame):
    """Python model of disc_movie.c lookup(): caption offset or 0."""
    magic, version, count, _ = struct.unpack_from('>4I', blob)
    assert (magic, version) == (MAGIC, 1)
    for i in range(count):
        index, height, cues, _, at = struct.unpack_from('>HHHHI', blob, 16 + 12 * i)
        if index != slot:
            continue
        for j in range(cues):
            first, end, offset = struct.unpack_from('>HHI', blob, at + 8 * j)
            if first <= frame < end:
                return offset
        return 0
    return 0


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--executable', type=Path, required=True, help='original 1ST.BIN')
    parser.add_argument('--load', type=lambda value: int(value, 0), default=0x06008400)
    parser.add_argument('--avi-dir', type=Path, required=True, help='original AVIs (fmv_tools.py extract)')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    blob, report = build(args.executable.read_bytes(), args.load, args.avi_dir)
    args.out.write_bytes(blob)
    args.out.with_suffix('.json').write_text(json.dumps(report, indent=1, ensure_ascii=False) + '\n')
    print(json.dumps(report['summary']))


if __name__ == '__main__':
    sys.exit(main())
