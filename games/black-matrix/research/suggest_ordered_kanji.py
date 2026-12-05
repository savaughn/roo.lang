#!/usr/bin/env python3
"""Suggest review candidates from JIS ordering and local font shapes."""
import argparse
import json
from pathlib import Path
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from read_scenario_glyphs import PROJECT, read_native_banks, read_records


def jis_kanji():
    letters = []
    for lead in (*range(0x88, 0xa0), *range(0xe0, 0xeb)):
        for trail in range(0x40, 0xfd):
            try:
                character = bytes((lead, trail)).decode('shift_jis')
            except UnicodeDecodeError:
                continue
            if '\u4e00' <= character <= '\u9fff':
                letters.append(character)
    return letters


def feature(image):
    box = image.getbbox()
    if box is None:
        return np.zeros(256, dtype=np.float32)
    pixels = np.asarray(image.crop(box).resize((16, 16), Image.Resampling.BILINEAR),
                        dtype=np.float32).ravel()
    pixels -= pixels.mean()
    return pixels / max(1.0, np.linalg.norm(pixels))


def ordered_anchors(reviewed, ranks):
    anchors = sorted((int(token), ranks[character]) for token, character in reviewed.items()
                     if character in ranks)
    chains = []
    for current in anchors:
        prior = max((chain for chain in chains if chain[-1][1] < current[1]), key=len, default=[])
        chains.append([*prior, current])
    accepted = max(chains, key=len, default=[])
    return accepted, [token for token, rank in anchors if (token, rank) not in accepted]


def assign_interval(native, templates, left, right):
    first, stop = left[0] + 1, right[0]
    low, high = left[1] + 1, right[1]
    if not 0 < stop - first <= high - low:
        return []
    scores = native[first:stop] @ templates[low:high].T
    parents = np.full(scores.shape, -1, dtype=np.int32)
    values = scores[0].copy()
    columns = np.arange(scores.shape[1])
    for row in range(1, scores.shape[0]):
        best = np.maximum.accumulate(values)
        indices = np.maximum.accumulate(np.where(values == best, columns, -1))
        values = scores[row] + np.r_[-np.inf, best[:-1]]
        parents[row, 1:] = indices[:-1]
    column = int(np.argmax(values))
    results = []
    for row in reversed(range(scores.shape[0])):
        alternatives = np.argsort(scores[row])[-3:][::-1]
        results.append((first + row, low + column, float(scores[row, column]),
                        [low + int(index) for index in alternatives]))
        column = int(parents[row, column])
    return list(reversed(results))


def annotate(index, scenario, reviewed, guesses):
    rows = index['candidates']
    for row, record in zip(rows, read_records(index, scenario), strict=True):
        source_lines, hints = [], []
        unresolved = unhinted = 0
        for tokens, reading in zip(record, row['japanese_lines'], strict=True):
            cells = re.findall(r'⟦[0-9a-f]{4}⟧|.', reading)
            source, hint = [], []
            for token, cell in zip(tokens, cells, strict=True):
                key = str(token)
                actual = reviewed.get(key, cell)
                source.append(actual)
                guess = None
                if token < 2048 and actual.startswith('⟦'):
                    unresolved += 1
                    guess = guesses.get(key)
                    unhinted += guess is None
                hint.append(f'⟦{token:04x}:{guess["suggestion"]}⟧' if guess else actual)
            source_lines.append(''.join(source))
            hints.append(''.join(hint))
        row.update(japanese_lines=source_lines, kanji_hint_lines=hints,
                   unresolved_glyph_cells=unresolved, unhinted_glyph_cells=unhinted)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True, type=Path)
    parser.add_argument('--reference-font', required=True, type=Path)
    parser.add_argument('--review-index', type=Path, help='local OCR index to annotate with hints')
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    scenario, font, mapping = read_native_banks(args.image)
    reviewed = json.loads((PROJECT / 'translation/japanese-extra-glyphs.json').read_text())['glyphs']
    letters = jis_kanji()
    ranks = {character: i for i, character in enumerate(letters)}
    anchors, outliers = ordered_anchors(reviewed, ranks)
    native = np.stack([feature(Image.frombytes('1', (16, 12), font[i:i + 24]).convert('L'))
                       for i in range(0, len(font), 24)])
    face = ImageFont.truetype(str(args.reference_font), 32)
    reference = []
    for character in letters:
        image = Image.new('L', (64, 64))
        ImageDraw.Draw(image).text((8, 8), character, font=face, fill=255)
        reference.append(feature(image))
    templates = np.stack(reference)
    predicted = []
    for left, right in zip(anchors, anchors[1:]):
        predicted.extend(assign_interval(native, templates, left, right))
    checked, correct = 0, 0
    for left, held, right in zip(anchors, anchors[1:], anchors[2:]):
        matches = assign_interval(native, templates, left, right)
        prediction = next((rank for token, rank, _, _ in matches if token == held[0]), None)
        if prediction is not None:
            checked += 1
            correct += prediction == held[1]
    guesses = {str(token): dict(suggestion=letters[rank], score=round(score, 4),
                                closest_shapes=[letters[i] for i in alternatives])
               for token, rank, score, alternatives in predicted if str(token) not in reviewed}
    result = dict(evidence='Ordered shape suggestions. Inspect original bitmaps before using a reading.',
                  font_sha256=mapping['font_sha256'],
                  ordered_anchors=len(anchors), order_outliers=outliers,
                  held_out_checked=checked, held_out_correct=correct, suggestions=guesses)
    if args.review_index:
        result['candidates'] = annotate(json.loads(args.review_index.read_text()), scenario, reviewed, guesses)
    with args.out.open('x') as file:
        json.dump(result, file, ensure_ascii=False, indent=2)
        file.write('\n')
    print(f'{len(guesses)} review suggestions. Held-out anchor accuracy {correct}/{checked}.')


if __name__ == '__main__':
    main()
