#!/usr/bin/env python3
"""Read candidate Japanese records with local glyph OCR for human review."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

from PIL import Image

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / 'translation'))
from build_sd import Disc, fingerprint, read_member


def split_lines(tokens):
    lines = [[]]
    for token in tokens:
        if token == 0xf000:
            lines.append([])
        else:
            lines[-1].append(token)
    return lines


def read_records(index, scenario):
    records = []
    for row in index['candidates']:
        start, end = read_member(scenario, row['member'])
        at = start + row['offset']
        if not start + 16 <= at <= end - 2:
            raise ValueError('Candidate offset outside its member')
        count = struct.unpack_from('>H', scenario, at)[0]
        limit = at + 2 + 2 * count
        if not 0 < count <= 64 or limit > end:
            raise ValueError('Candidate record outside its member')
        if hashlib.sha256(scenario[at:limit]).hexdigest() != row['source_sha256']:
            raise ValueError('Candidate hash does not match the disc record')
        records.append(split_lines(struct.unpack_from(f'>{count}H', scenario, at + 2)))
    return records


def ocr_votes(records, font, tessdata):
    glyphs = [Image.frombytes('1', (16, 12), font[i:i + 24]).convert('L').point(lambda pixel: 255 - pixel)
              for i in range(0, len(font), 24)]
    lines = {tuple(token for token in line if token < len(glyphs) and token != 0x20)
             for record in records for line in record}
    samples, coverage = [], Counter()
    for line in sorted(lines, key=lambda line: (-len(line), line)):
        used = set(line)
        if len(used) >= 3 and any(coverage[glyph] < 8 for glyph in used):
            samples.append(line)
            coverage.update(used)
    votes = defaultdict(Counter)
    with tempfile.TemporaryDirectory(prefix='bm-glyphs-') as directory:
        paths = []
        for i, sample in enumerate(samples):
            image = Image.new('L', (16 * len(sample) + 32, 44), 255)
            for cell, token in enumerate(sample):
                image.paste(glyphs[token], (16 + 16 * cell, 16))
            path = Path(directory) / f'{i}.png'
            image.resize((image.width * 4, image.height * 4), Image.Resampling.NEAREST).save(path)
            paths.append(str(path))
        manifest = Path(directory) / 'images.txt'
        manifest.write_text('\n'.join(paths) + '\n')
        output = subprocess.run(['tesseract', str(manifest), 'stdout', '--tessdata-dir',
                                 str(tessdata.resolve()), '-l', 'jpn', '--psm', '7'],
                                env=dict(os.environ, OMP_THREAD_LIMIT='1'),
                                capture_output=True, text=True, check=True).stdout
    pages = output.split('\f')
    if len(pages) != len(samples):
        raise ValueError(f'OCR returned {len(pages)} pages for {len(samples)} samples')
    aligned = 0
    for glyph_ids, recognized in zip(samples, pages):
        recognized = ''.join(recognized.split())
        if len(recognized) == len(glyph_ids):
            aligned += 1
            for glyph_id, character in zip(glyph_ids, recognized):
                votes[glyph_id][character] += 1
    return votes, len(samples), aligned


def read_native_banks(image):
    expected = json.loads((PROJECT / 'research' / 'rerelease-target.json').read_text())
    with Disc(image) as disc:
        if fingerprint(disc) != expected:
            raise ValueError('Disc does not match T-20115G V1.001 target')
        files = {name: (fad, size) for name, fad, size in disc.files()}
        scenario = disc.file_bytes(*files['SCENARIO.DAT'])
        system = disc.file_bytes(*files['SYSTEM.DAT'])
    start, end = read_member(system, 5)
    font = system[start:end]
    mapping = json.loads((PROJECT / 'translation' / 'latin-glyphs.json').read_text())
    if hashlib.sha256(font).hexdigest() != mapping['font_sha256']:
        raise ValueError('Font does not match reviewed glyph mapping')
    return scenario, font, mapping


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True, type=Path)
    parser.add_argument('--index', required=True, type=Path)
    parser.add_argument('--tessdata', required=True, type=Path, help='directory containing jpn.traineddata')
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    index = json.loads(args.index.read_text())
    scenario, font, mapping = read_native_banks(args.image)
    records = read_records(index, scenario)
    votes, sampled, aligned = ocr_votes(records, font, args.tessdata)
    if not aligned:
        raise ValueError('Japanese OCR produced no aligned lines')
    strong = {token: best[0][0] for token, counts in votes.items() if (best := counts.most_common(1))
              and best[0][1] >= 3 and best[0][1] * 10 >= 8 * counts.total()}
    reviewed = {token: character for character, token in mapping['glyphs'].items()}
    for basename in ('japanese-kana.json', 'japanese-extra-glyphs.json'):
        path = PROJECT / 'translation' / basename
        if not path.exists():
            continue
        japanese = json.loads(path.read_text())
        if japanese['font_sha256'] != mapping['font_sha256']:
            raise ValueError(f'{basename} refers to a different font')
        for token, character in japanese['glyphs'].items():
            glyph_id = int(token)
            if not 0 <= glyph_id < len(font) // 24 or len(character) != 1 or glyph_id in reviewed:
                raise ValueError(f'Invalid or conflicting glyph {token} in {basename}')
            reviewed[glyph_id] = character
    readable = strong | reviewed
    candidates = []
    for row, lines in zip(index['candidates'], records):
        japanese = [''.join(readable.get(token, f'⟦{token:04x}⟧') for token in line) for line in lines]
        unresolved = sum(token not in readable and token < 2048 for line in lines for token in line)
        candidates.append(dict(row, japanese_lines=japanese, unresolved_glyph_cells=unresolved))
    result = dict(evidence='Local OCR votes on heuristic records. Check Japanese against glyphs before translation.',
                  sampled_lines=sampled, aligned_lines=aligned, strongly_voted_glyphs=len(strong),
                  reviewed_glyphs=len(reviewed),
                  glyph_votes={token: counts.most_common(4) for token, counts in sorted(votes.items())},
                  candidates=candidates)
    with args.out.open('x') as file:
        json.dump(result, file, ensure_ascii=False, indent=2)
        file.write('\n')
    print(f'{aligned}/{sampled} OCR lines aligned. {len(strong)} glyphs met the vote threshold.')


if __name__ == '__main__':
    main()
