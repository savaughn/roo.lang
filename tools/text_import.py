"""Text decoder adapters. Source glyphs and controls remain authoring evidence."""
import hashlib
import importlib.util
import json
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[1]


class RayearthText:
    def __init__(self, identity, source_id):
        spec = importlib.util.spec_from_file_location('rayearth_extract', ROOT / 'games/rayearth/tools/extract_text.py')
        self.parser = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.parser)
        reference = json.loads((ROOT / 'games/rayearth/glyph-map.json').read_text(encoding='utf-8'))
        self.reference = reference['glyphs']
        self.index = {}
        self.data = {'format': 'roo-text', 'version': 1, 'id': source_id, 'identity': identity,
                     'name': 'Rayearth Japanese messages', 'glyphs': [], 'records': [], 'rows': []}

    def accepts(self, head, size):
        return size >= 32 and self.parser.is_message_file(head, size)

    def add(self, name, data):
        p = self.parser
        glyph_off, glyph_end = struct.unpack_from('>2I', data, 4)
        if not self.accepts(data, len(data)):
            raise ValueError('Invalid message header')
        count = (glyph_end - glyph_off) // 128
        first = struct.unpack_from('>I', data, 12)[0]
        offsets = struct.unpack_from(f'>{first // 4}I', data, 12)
        if any(a > b for a, b in zip(offsets, offsets[1:])) or any(o < first or o + 12 > glyph_off for o in offsets):
            raise ValueError('Invalid record offsets')
        seen = set()
        pending_records, pending_rows = [], []
        for record, raw in enumerate(p.records(data)):
            lines, line = [], []
            for kind, value in p.tokens(raw):
                if kind == 'g':
                    if value >= count or value not in seen and value != len(seen):
                        raise ValueError(f'Record {record}: invalid glyph order/index {value}')
                    seen.add(value)
                    bitmap = data[glyph_off + value * 128:glyph_off + (value + 1) * 128]
                    key = hashlib.sha256(bitmap).hexdigest()
                    if key not in self.index:
                        self.index[key] = len(self.data['glyphs'])
                        self.data['glyphs'].append(bitmap.hex())
                    line.append(self.index[key])
                elif kind == 's':
                    line.append(-1)
                elif line:
                    lines.append(line)
                    line = []
            if line:
                lines.append(line)
            pending_records.append({'file': name, 'record': record, 'raw': raw.hex()})
            for number, glyphs in enumerate(lines):
                text, uncertain = '', 0
                for g in glyphs:
                    if g == -1:
                        text += ' '
                        continue
                    key = hashlib.sha256(bytes.fromhex(self.data['glyphs'][g])).hexdigest()
                    votes = self.reference.get(key, {}).get('candidates', [])
                    text += votes[0][0] if votes else '□'
                    if not votes or votes[0][1] < 3 or votes[0][1] < .7 * sum(v[1] for v in votes):
                        uncertain += 1
                pending_rows.append({'id': f'{name}:{record}:{number}', 'file': name, 'record': record,
                                     'line': number, 'glyphs': glyphs, 'original': text,
                                     'text': '', 'note': '', 'uncertain': uncertain,
                                     'readingStatus': 'ocr-draft'})
        self.data['records'].extend(pending_records)
        self.data['rows'].extend(pending_rows)


def decoder_for(identity, source_id):
    # Explicit format adapter; the generic editor has no game runtime presets.
    if identity.split() == ['GS-9018', 'V1.007']:
        return RayearthText(identity, source_id)
    return None
