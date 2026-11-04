#!/usr/bin/env python3
"""Vote each unique glyph to a character by OCRing whole lines that use it.

Reads records.json and glyphs.bin from extract_text.py, renders lines, runs
tools/vision_ocr.swift, and counts a vote only where the OCR text has exactly
as many characters as the line has glyphs. Writes glyph_votes.json to --dir.
"""
import argparse
import collections
import json
from pathlib import Path
import subprocess
import tempfile
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
SCALE = 3


def glyph_image(bitmap):
    im = Image.new('L', (16, 16), 255)
    for y in range(16):
        for x in range(16):
            if (bitmap[y * 8 + x // 2] >> (0 if x & 1 else 4)) & 15:
                im.putpixel((x, y), 0)
    return im


def line_image(line, glyphs):
    im = Image.new('L', (16 * len(line) + 32, 48), 255)
    for i, g in enumerate(line):
        if g >= 0:
            im.paste(glyphs[g], (16 + i * 16, 16))
    return im.resize((im.width * SCALE, im.height * SCALE), Image.LANCZOS)


def choose_lines(lines, per_glyph):
    """Greedy cover: keep lines that add votes to glyphs still short of them."""
    need = collections.Counter()
    chosen = []
    for line in sorted(lines, key=len, reverse=True):
        used = {g for g in line if g >= 0}
        if len(used) >= 3 and any(need[g] < per_glyph for g in used):
            chosen.append(line)
            need.update(used)
    return chosen


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--dir', type=Path, required=True)
    ap.add_argument('--per-glyph', type=int, default=8)
    args = ap.parse_args()
    data = (args.dir / 'glyphs.bin').read_bytes()
    glyphs = [glyph_image(data[i:i + 128]) for i in range(0, len(data), 128)]
    files = json.loads((args.dir / 'records.json').read_text())
    lines = {tuple(l) for f in files for r in f['records'] for l in r['lines']}
    chosen = choose_lines(sorted(lines), args.per_glyph)
    print(f'{len(lines)} distinct lines, OCRing {len(chosen)}')

    tool = ROOT / 'build/vision_ocr'
    if not tool.exists():
        subprocess.run(['swiftc', '-O', str(ROOT / 'tools/vision_ocr.swift'), '-o', str(tool)], check=True)
    votes = collections.defaultdict(collections.Counter)
    matched = 0
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for i, line in enumerate(chosen):
            path = Path(tmp) / f'{i}.png'
            line_image(line, glyphs).save(path)
            paths.append(str(path))
        out = subprocess.run([str(tool)], input='\n'.join(paths) + '\n', capture_output=True, text=True, check=True).stdout
    samples = []
    for row in out.splitlines():
        path, _, text = row.partition('\t')
        line = chosen[int(Path(path).stem)]
        real = [g for g in line if g >= 0]
        text = text.replace(' ', '').replace('　', '')
        if len(samples) < 12:
            samples.append(text)
        if len(text) == len(real):
            matched += 1
            for g, ch in zip(real, text):
                votes[g][ch] += 1
    print(f'{matched}/{len(chosen)} lines aligned; samples: {samples}')
    result = {str(g): votes[g].most_common(4) for g in range(len(glyphs)) if g in votes}
    (args.dir / 'glyph_votes.json').write_text(json.dumps(result, ensure_ascii=False))
    strong = sum(1 for v in votes.values() if v.most_common(1)[0][1] >= 3 and v.most_common(1)[0][1] >= 0.7 * sum(v.values()))
    print(f'glyphs with votes {len(votes)}/{len(glyphs)}; strong majority {strong}')


if __name__ == '__main__':
    main()
