"""Verified BACKUP.DAT save-warning artwork, cumulative with SELECT GAME.

The map records stay unchanged. Highlighting uses palette bits, so the same
YES/NO tiles cover both cursor states. Only dedicated text tiles are redrawn.
"""
import csv
import hashlib
import json
from pathlib import Path

from PIL import Image
from bpe import dec, replace_blocks, stream_stack_depth

HERE = Path(__file__).resolve().parent


def build_asset(source, face, out, write_grid, neighbours):
    spec = json.loads((HERE.parent / 'save-warning-map.json').read_text())
    asset = spec['asset']
    if len(source) != asset['size'] or hashlib.sha256(source).hexdigest() != asset['sha256']:
        raise ValueError('save-warning source revision mismatch')
    block = spec['block']
    off, stored = block['file_offset'], block['stored']
    stream = source[off:off + 4 + stored]
    if int.from_bytes(stream[:4], 'big') != stored:
        raise ValueError('save-warning stored length changed')
    original = dec(stream)[0]
    if len(original) != block['decoded']:
        raise ValueError('save-warning decoded length changed')
    raw = bytearray(original)
    with (HERE.parent / 'save-warning.csv').open(newline='', encoding='utf-8') as f:
        words = {r['id']: r['english'] for r in csv.DictReader(f)}
    touched = set()
    art = {}
    for label, layout in spec['layouts'].items():
        text = words[label]
        h, w = len(layout['tiles']) * 8, len(layout['tiles'][0]) * 8
        if face.width(text) + 4 > w:
            raise ValueError('%s English exceeds artwork width' % label)
        x = (w - face.width(text)) / 2 if label in ('yes', 'no') else 2
        mask = face.mask(w, h, [(text, x, 12)])
        edge = neighbours(mask, h, w, True)
        # Existing indexed palette: bright face with a dark edge. No palette,
        # layout, selection, logo or save-behaviour bytes are changed.
        img = [[37 if mask[y][x] else 1 if edge[y][x] else 0
                for x in range(w)] for y in range(h)]
        tiles = write_grid(raw, layout, img, 0)
        if touched & tiles:
            raise ValueError('save-warning regions share a writable tile')
        touched |= tiles
        preview = Image.frombytes('L', (w, h), bytes(
            255 if v == 37 else 60 if v == 1 else 0 for row in img for v in row))
        preview.resize((w * 4, h * 4), Image.Resampling.NEAREST).save(out / (label + '-preview.png'))
        art[label] = {'english': text, 'text_tiles': len(tiles)}
    for t in range(len(raw) // 64):
        if t not in touched and raw[t*64:(t+1)*64] != original[t*64:(t+1)*64]:
            raise ValueError('unrelated BACKUP.DAT tile changed')
    # One untouched original sub-block needs 33 pending symbols; normalize it
    # to the encoder's 16-symbol bound while preserving its decoded bytes.
    original_depth = stream_stack_depth(stream)
    encoded = replace_blocks(stream, bytes(raw), span=stored, normalize_depth=True)
    if len(encoded) != len(stream) or dec(encoded)[0] != raw:
        raise ValueError('save-warning BPE round trip failed')
    replacement = source[:off] + encoded + source[off + len(stream):]
    assert len(replacement) == len(source)
    (out / asset['name']).write_bytes(replacement)
    return replacement, {
        'asset': asset['name'], 'source_sha256': asset['sha256'],
        'edited_file_sha256': hashlib.sha256(replacement).hexdigest(),
        'block': block, 'original_max_stack': original_depth,
        'max_stack': stream_stack_depth(encoded), 'art': art,
        'unchanged_outside_bpe_block': True, 'unchanged_nontext_tiles': True,
    }
