#!/usr/bin/env python3
"""Transcribe scenario records to Unicode using the reviewed/aligned glyph map.

Output is a reading aid only. Glyph identities come from shape matching plus
reviewed anchors (see translation/japanese-font-map.json); low-confidence glyphs
are marked in the text and nothing here is a verified translation source.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT.parents[1]
sys.path.insert(0, str(PROJECT / 'translation'))
sys.path.insert(0, str(PROJECT / 'research'))
from build_sd import Disc, fingerprint, read_member

DEFAULT_IMAGE = ROOT / 'build/black-matrix/rerelease/Black-Matrix (Japan) (Rerelease).cue'
DEFAULT_RECORDS = ROOT / 'build/black-matrix/scenario-vm/walk.json'
DEFAULT_MAP = PROJECT / 'translation/japanese-font-map.json'
DEFAULT_OUT = ROOT / 'build/black-matrix/script-ja'
GLYPH_LIMIT = 2048
NEWLINE = 0xf000


def load_scenario(image):
    expected = json.loads((PROJECT / 'research/rerelease-target.json').read_text())
    with Disc(image) as disc:
        if fingerprint(disc) != expected:
            raise ValueError('Disc does not match T-20115G V1.001 target')
        files = {name: (fad, size) for name, fad, size in disc.files()}
        return disc.file_bytes(*files['SCENARIO.DAT'])


def load_rows(path):
    """Normalize a record list: candidate index, walker output, or a plain list."""
    data = json.loads(Path(path).read_text())
    if isinstance(data, dict) and 'members' in data:
        rows = [dict(m, member=block['member']) for block in data['members'] for m in block['messages']]
    elif isinstance(data, dict) and 'candidates' in data:
        rows = list(data['candidates'])
    elif isinstance(data, dict) and 'records' in data:
        rows = list(data['records'])
    else:
        rows = list(data)
    for row in rows:
        if not {'member', 'offset', 'source_sha256'} <= row.keys():
            raise ValueError('Record rows need member, offset and source_sha256')
    return rows


def read_tokens(scenario, row):
    start, end = read_member(scenario, row['member'])
    at = start + row['offset']
    if not start + 16 <= at <= end - 2:
        raise ValueError(f'Record offset outside member {row["member"]}')
    count = struct.unpack_from('>H', scenario, at)[0]
    limit = at + 2 + 2 * count
    if not 0 < count <= 4096 or limit > end:
        raise ValueError(f'Record outside member {row["member"]} at {row["offset"]}')
    if hashlib.sha256(scenario[at:limit]).hexdigest() != row['source_sha256']:
        raise ValueError(f'Hash mismatch for member {row["member"]} offset {row["offset"]}')
    return list(struct.unpack_from(f'>{count}H', scenario, at + 2))


def unique_records(scenario, rows):
    """source_sha256 -> dict(tokens, locations)."""
    result = {}
    for row in rows:
        tokens = read_tokens(scenario, row)
        entry = result.setdefault(row['source_sha256'], dict(tokens=tokens, locations=[]))
        if entry['tokens'] != tokens:
            raise ValueError('Same hash with different tokens')
        entry['locations'].append(dict(member=row['member'], offset=row['offset'],
                                       opcode=row.get('opcode')))
    return result


def split_lines(tokens):
    lines = [[]]
    for token in tokens:
        if token == NEWLINE:
            lines.append([])
        else:
            lines[-1].append(token)
    return lines


def render_token(token, glyphs):
    """Return (text, status) with status in high, low, unknown, control."""
    if token >= GLYPH_LIMIT:
        if token >> 8 in (0xf1, 0xf2):
            kind = 'dynamic name' if token >> 8 == 0xf1 else 'dynamic value'
            return f'【{token:04x} {kind}】', 'control'
        return f'⟦{token:04x}⟧', 'unknown'
    entry = glyphs.get(str(token))
    if entry is None or entry['char'] is None:
        return f'⟦{token:04x}⟧', 'unknown'
    if entry['confidence'] in ('aligned-low', 'shape-low'):
        return f'⟦{token:04x}:{entry["char"]}?⟧', 'low'
    return entry['char'], 'high'


def transcribe(tokens, glyphs):
    lines, cells, counts = [], [], Counter()
    for line in split_lines(tokens):
        text = []
        for token in line:
            piece, status = render_token(token, glyphs)
            text.append(piece)
            counts[status] += 1
        lines.append(''.join(text))
        cells.append(len(line))
    total = sum(counts.values())
    if counts['unknown']:
        level = 'has-unknown'
    elif counts['low']:
        level = 'has-low-confidence'
    else:
        level = 'all-high'
    return lines, cells, dict(level=level, glyph_cells=total, high=counts['high'], low=counts['low'],
                              unknown=counts['unknown'], control=counts['control'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, default=DEFAULT_IMAGE)
    parser.add_argument('--records', type=Path, default=DEFAULT_RECORDS,
                        help='JSON with member/offset/source_sha256 rows (walker or candidate index)')
    parser.add_argument('--map', type=Path, default=DEFAULT_MAP)
    parser.add_argument('--out-dir', type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    font_map = json.loads(args.map.read_text())
    glyphs = font_map['glyphs']
    scenario = load_scenario(args.image)
    rows = load_rows(args.records)
    records = unique_records(scenario, rows)
    out = {}
    summary = Counter()
    by_member = defaultdict(list)
    for digest, entry in sorted(records.items(), key=lambda kv: (kv[1]['locations'][0]['member'],
                                                                kv[1]['locations'][0]['offset'])):
        lines, cells, conf = transcribe(entry['tokens'], glyphs)
        out[digest] = dict(locations=entry['locations'], token_count=len(entry['tokens']),
                           lines=lines, native_line_cells=cells, confidence=conf)
        summary[conf['level']] += 1
        for loc in entry['locations']:
            by_member[loc['member']].append((loc['offset'], digest, lines, conf['level']))
    args.out_dir.mkdir(parents=True, exist_ok=True)
    result = dict(evidence='Shape-matched glyph map transcription. Reading aid only: not listened to, not '
                           'reviewed against the game, low-confidence glyphs are marked with a question mark.',
                  map_font_sha256=font_map['font_sha256'], record_source=str(args.records),
                  operands=len(rows), unique_records=len(out), records_by_confidence=dict(summary),
                  records=out)
    (args.out_dir / 'script.json').write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n')
    members_dir = args.out_dir / 'members'
    members_dir.mkdir(exist_ok=True)
    for member, items in by_member.items():
        with (members_dir / f'member-{member:03d}.txt').open('w') as file:
            for offset, digest, lines, level in sorted(items):
                file.write(f'@{offset:#06x} {digest[:8]} [{level}]\n')
                file.write('\n'.join(f'  {line}' for line in lines) + '\n')
    print(json.dumps(dict(operands=len(rows), unique=len(out), **summary)))


if __name__ == '__main__':
    main()
