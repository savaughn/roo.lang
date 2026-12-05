#!/usr/bin/env python3
"""Hash-checked SCL4 sprite-text replacement (Black/Matrix T-20115G V1.001).

Only the 4bpp nibble data of named SCL4 parts changes: same part box (VDP1 size word), same palette, same part
table, same ANP/ANI animation data. Specs (sprite-text.json, bitmap-fonts.json) hold text, font, palette indices
and anchors only; the bitmaps are rendered here at build time from the disc's own bytes plus a font.

  * every replaced part's original nibble data is sha256-checked against the spec (per member: duplicate members
    of an ANP chunk are separate records) before anything is written;
  * state/brightness variants (parts that show the same text with a different palette-index permutation) are
    derived from the originals: variant = f(base) must be a function over the original pixels (ValueError if not)
    and the new base may only use indices that f knows;
  * the replaced byte ranges are returned as extents so build_sd.py can fail when anything else changed;
    replaced ranges must be disjoint and must not overlap any other part of the same SCL4;
  * text must fit the part box (ink inside; outline may be clipped by `outline_clip` px per axis, reported).
"""
import hashlib
import json
from pathlib import Path
import struct
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'research'))
import graphics_text as gt  # noqa: E402

SPEC = HERE / 'sprite-text.json'
FONTS = HERE / 'bitmap-fonts.json'
FONT_DIRS = (Path('/System/Library/Fonts/Supplemental'), Path('/System/Library/Fonts'), Path('/Library/Fonts'))


def sha(data):
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------------------------- pixels
def unpack4(data, width, height):
    arr = np.frombuffer(bytes(data), np.uint8)
    out = np.empty(len(arr) * 2, np.uint8)
    out[0::2], out[1::2] = arr >> 4, arr & 15
    return out[:width * height].reshape(height, width)


def pack4(px):
    flat = np.asarray(px, np.uint8).reshape(-1)
    if len(flat) % 2 or flat.max(initial=0) > 15:
        raise ValueError('pixels do not pack to 4bpp')
    return bytes(flat[0::2] << 4 | flat[1::2])


def derive_map(base, variant, what='variant'):
    """Index map base -> variant; ValueError unless variant is a function of base (pixelwise)."""
    mapping = {}
    for b, v in zip(base.reshape(-1).tolist(), variant.reshape(-1).tolist()):
        if mapping.setdefault(b, v) != v:
            raise ValueError(f'{what} is not a palette-index function of the base part (index {b})')
    return mapping


# ---------------------------------------------------------------------------------------------- masks
_FONT_CACHE = {}


def bitmap_fonts():
    if 'bitmap' not in _FONT_CACHE:
        _FONT_CACHE['bitmap'] = json.loads(FONTS.read_text())['fonts']
    return _FONT_CACHE['bitmap']


def bitmap_mask(font_name, text, yscale=1):
    """Boolean ink mask of `text` (lines split on \\n, centred) in a pixel font."""
    font = bitmap_fonts()[font_name]
    lines = []
    for line in text.split('\n'):
        glyphs = []
        for ch in line:
            if ch == ' ':
                glyphs.append(np.zeros((font['height'], font['space']), bool))
                continue
            if ch not in font['glyphs']:
                raise ValueError(f'font {font_name} has no glyph for {ch!r}')
            rows = font['glyphs'][ch].split('/')
            glyphs.append(np.array([[c == '#' for c in row] for row in rows], bool))
        gap = np.zeros((font['height'], font['gap']), bool)
        parts = []
        for k, glyph in enumerate(glyphs):
            if k:
                parts.append(gap)
            parts.append(glyph)
        lines.append(np.concatenate(parts, axis=1) if parts else np.zeros((font['height'], 0), bool))
    width = max(line.shape[1] for line in lines)
    line_gap = font.get('line_gap', 1)
    rows = []
    for k, line in enumerate(lines):
        if k:
            rows.append(np.zeros((line_gap, width), bool))
        pad = width - line.shape[1]
        rows.append(np.pad(line, ((0, 0), (pad // 2, pad - pad // 2))))
    mask = np.concatenate(rows, axis=0)
    return np.repeat(mask, yscale, axis=0) if yscale > 1 else mask


def load_font(name, size):
    from PIL import ImageFont
    for directory in FONT_DIRS:
        if (directory / name).exists():
            return ImageFont.truetype(str(directory / name), size)
    raise ValueError(f'font {name} not found (looked in {[str(d) for d in FONT_DIRS]})')


def ttf_coverage(name, size, text):
    """(coverage 0..1, reference): ink columns, rows from the cap top (or higher ink) down to the lowest ink.

    reference = (offset of the cap region inside the array, cap height) so every label of a set is centred on
    the same cap band and shares one baseline whatever its descenders."""
    from PIL import Image, ImageDraw
    font = load_font(name, size)
    canvas = Image.new('L', (int(font.getlength(text)) + 40, size * 3), 0)
    draw = ImageDraw.Draw(canvas)
    draw.text((20, size * 2), text, font=font, fill=255, anchor='ls')
    ref = Image.new('L', (size * 2, size * 3), 0)
    ImageDraw.Draw(ref).text((4, size * 2), 'H', font=font, fill=255, anchor='ls')
    ref_rows = np.where(np.asarray(ref) > 127)[0]
    cap_top = int(ref_rows.min())
    arr = np.asarray(canvas, np.float32) / 255
    ys, xs = np.where(arr > 0.02)
    if not len(ys):
        raise ValueError(f'{text!r} rendered empty in {name}')
    top = min(int(ys.min()), cap_top)
    return arr[top:ys.max() + 1, xs.min():xs.max() + 1], (cap_top - top, size * 2 - cap_top)


def candidate_mask(cand, text):
    """(coverage array 0..1, label, reference) of one candidate renderer; reference = (cap offset, cap height)."""
    if 'font' in cand:
        mask = bitmap_mask(cand['font'], text, cand.get('yscale', 1))
        return (mask.astype(np.float32), f'{cand["font"]}' + (f' y{cand["yscale"]}' if cand.get('yscale', 1) > 1 else ''),
                (0, mask.shape[0]))
    cover, ref = ttf_coverage(cand['ttf'], cand['size'], text)
    return cover, f'{cand["ttf"][:-4]} {cand["size"]}', ref


def dilate(ink):
    pad = np.pad(ink, 1)
    near = np.zeros_like(ink)
    h, w = ink.shape
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            near |= pad[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
    return near


def ramp_index(ramp, y, top, bottom):
    t = (y - top) / max(1, bottom - top + 1)
    return ramp[min(int(t * len(ramp)), len(ramp) - 1)]


# ---------------------------------------------------------------------------------------------- one group
def render_group(orig, style, cand, text):
    """New pixel array for one base part, or ValueError when the candidate does not fit.

    orig: original base part (H, W) of palette indices. Returns (pixels, info)."""
    height, width = orig.shape
    erase = style.get('erase', 'all')
    out = orig.copy()
    if erase == 'all':
        gone = orig != 0
        out[:, :] = 0
        bg = 0
    else:
        bg = erase['to']
        gone = np.isin(orig, erase['from'])
        out[gone] = bg
    area = style.get('area') or [0, 0, width - 1, height - 1]
    ax0, ay0, ax1, ay1 = area
    if erase != 'all':  # the area may only hold background and erased text, never frame art
        inside = out[ay0:ay1 + 1, ax0:ax1 + 1]
        if (inside != bg).any():
            raise ValueError(f'area {area} overlaps non-text art (indices {sorted(set(inside[inside != bg].tolist()))})')
    cover, label, (cap_off, cap_h) = candidate_mask(cand, text)
    ink_h, ink_w = cover.shape
    aa = style.get('mode') == 'aa'
    outline = style.get('outline')
    pad = 0 if (aa or outline is None) else 1
    clip = style.get('outline_clip', 1) if pad else 0
    area_w, area_h = ax1 - ax0 + 1, ay1 - ay0 + 1
    if ink_w > area_w or ink_h > area_h or ink_w + 2 * pad > area_w + clip or ink_h + 2 * pad > area_h + clip:
        raise ValueError(f'{text!r}: {ink_w}x{ink_h} ink does not fit {area_w}x{area_h} ({label})')
    # anchor: centre of the erased original text (or of the area when it erased everything / nothing)
    ys, xs = np.where(gone)
    if style.get('anchor'):
        cx, cy = style['anchor']
    elif style.get('anchor_part'):
        cx, cy = width / 2, height / 2
    elif len(ys) and not style.get('anchor_area'):
        cx, cy = (xs.min() + xs.max() + 1) / 2, (ys.min() + ys.max() + 1) / 2
    else:
        cx, cy = (ax0 + ax1 + 1) / 2, (ay0 + ay1 + 1) / 2
    mx = pad if ink_w + 2 * pad <= area_w else 0
    my = pad if ink_h + 2 * pad <= area_h else 0
    if style.get('align') == 'left':
        x0 = ax0 + mx
    else:
        x0 = int(round(cx - ink_w / 2))
    y0 = int(round(cy - cap_h / 2)) - cap_off
    x0 = min(max(x0, ax0 + mx), ax1 + 1 - ink_w - mx)
    y0 = min(max(y0, ay0 + my), ay1 + 1 - ink_h - my)
    canvas = np.zeros((height + 2, width + 2), np.float32)  # 1 px border: outline pixels that fall outside are counted
    canvas[1 + y0:1 + y0 + ink_h, 1 + x0:1 + x0 + ink_w] = cover
    inner = (slice(1, height + 1), slice(1, width + 1))
    if aa:
        ramp = style['ramp']
        level = np.rint(canvas[inner] * (len(ramp) - 1)).astype(int)
        for y, x in zip(*np.where(level > 0)):
            out[y, x] = ramp[level[y, x]]
        return out, dict(candidate=label, ink=[ink_w, ink_h], at=[int(x0), int(y0)])
    ink_full = canvas > 0.5
    clipped = 0
    if outline is not None:
        ring_full = dilate(ink_full) & ~ink_full
        ring = ring_full[inner]
        clipped = int(ring_full.sum() - ring.sum())
        out[ring] = outline
    ink = ink_full[inner]
    rows = np.where(ink.any(axis=1))[0]
    top, bottom = rows.min(), rows.max()
    ramp = style['fill'] if isinstance(style['fill'], list) else [style['fill']]
    for y, x in zip(*np.where(ink)):
        out[y, x] = ramp_index(ramp, y, top, bottom)
    return out, dict(candidate=label, ink=[ink_w, ink_h], at=[int(x0), int(y0)], clipped_outline_px=clipped)


def with_glint(base, ink_fill, glint, frame):
    """Frame k of a shimmer: a slanted band of `glint['index']` over fill pixels (index == ink_fill)."""
    out = base.copy()
    height, width = out.shape
    step, period, band = glint.get('step', 5), glint.get('period', 40), glint.get('width', 4)
    for y in range(height):
        for x in range(width):
            if out[y, x] == ink_fill and (x + (height - y) // 2 - frame * step) % period < band:
                out[y, x] = glint['index']
    return out


# ---------------------------------------------------------------------------------------------- targets
def locate(archive, member, chunk, read_member):
    """(absolute offset of the SCL4, SCL4 bytes, part table, data start) for a member / ANP chunk."""
    start, end = read_member(archive, member)
    base, blob = start, bytes(archive[start:end])
    if chunk is not None:
        offset, size = gt.anp_chunks(blob)[chunk]
        base, blob = start + offset, blob[offset:offset + size]
    if blob[:4] != b'SCL4':
        raise ValueError(f'member {member} chunk {chunk}: not an SCL4')
    pals, ents, data_start = gt.scl4_parse(blob)
    return base, blob, ents, data_start


def part_range(base, ents, data_start, part):
    offset, size = ents[part]
    width, height = (size >> 8) * 8, size & 255
    start = base + data_start + offset
    return start, start + width * height // 2, width, height


def target_groups(target):
    for group in target['groups']:
        yield group, list(group['parts'])


def choose_candidates(target, originals):
    """Candidate renderer per group: uniform targets share the first candidate that fits every group."""
    style = target['style']
    cands = target['candidates']
    texts = {g['english']: originals[g['english']] for g in target['groups']}
    chosen = {}
    if target.get('uniform'):
        errors = []
        for cand in cands:
            try:
                for english, orig in texts.items():
                    render_group(orig, style, cand, english)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            return {english: cand for english in texts}
        raise ValueError(f'{target["id"]}: no shared candidate fits ({errors[-1]})')
    for english, orig in texts.items():
        last = None
        for cand in cands:
            try:
                render_group(orig, style, cand, english)
            except ValueError as exc:
                last = exc
                continue
            chosen[english] = cand
            break
        else:
            raise ValueError(f'{target["id"]}: {english!r} fits no candidate ({last})')
    return chosen


def apply_target(files, target, read_member, report):
    """Apply one spec target to files[target['file']] (bytearray); returns extents."""
    data = files[target['file']]
    extents = []
    for member in target['members']:
        base, blob, ents, data_start = locate(data, member, target.get('chunk'), read_member)
        hashes = target['sha256'][str(member)]
        planned = []  # (part, start, end, w, h, new_bytes)
        originals = {}
        for group in target['groups']:
            parts = group['parts']
            px = []
            for part in parts:
                start, end, width, height = part_range(base, ents, data_start, part)
                original = bytes(data[start:end])
                key = str(part)
                if hashes.get(key) != sha(original):
                    raise ValueError(f'{target["file"]} member {member} chunk {target.get("chunk")} part {part}: '
                                     'original hash mismatch')
                if (width, height) != tuple(group.get('size') or target.get('size') or (width, height)):
                    raise ValueError(f'{target["file"]} member {member} part {part}: box {width}x{height} differs from spec')
                px.append(unpack4(original, width, height))
            originals[group['english']] = px[0]
            group['_px'] = px
        chosen = choose_candidates({**target, 'groups': target['groups']},
                                   {g['english']: g['_px'][0] for g in target['groups']})
        for group in target['groups']:
            parts, px = group['parts'], group.pop('_px')
            cand = chosen[group['english']]
            style = {**target['style'], **group.get('style', {})}
            new_base, info = render_group(px[0], style, cand, group['english'])
            if target.get('frames'):
                news = [with_glint(new_base, style['fill'], target['glint'], k) for k in range(len(parts))]
            else:
                news = [new_base]
                for k, part in enumerate(parts[1:], 1):
                    mapping = derive_map(px[0], px[k], f'{target["id"]} part {part}')
                    used = set(np.unique(new_base).tolist())
                    if not used <= set(mapping):
                        raise ValueError(f'{target["id"]} part {part}: new base uses indices {sorted(used - set(mapping))} '
                                         'absent from the original base-variant pairs')
                    lut = np.zeros(16, np.uint8)
                    for a, b in mapping.items():
                        lut[a] = b
                    news.append(lut[new_base])
            for part, new in zip(parts, news):
                start, end, width, height = part_range(base, ents, data_start, part)
                planned.append((part, start, end, new))
            report.append(dict(target=target['id'], file=target['file'], member=member, chunk=target.get('chunk'),
                               parts=parts, english=group['english'], japanese=group.get('japanese'), **info))
        ranges = sorted((s, e) for _, s, e, _ in planned)
        if any(a[1] > b[0] for a, b in zip(ranges, ranges[1:])):
            raise ValueError(f'{target["id"]} member {member}: replaced parts overlap')
        replaced = {p for p, _, _, _ in planned}
        for part, (offset, size) in enumerate(ents):
            if part in replaced or not (size >> 8) or not (size & 255):
                continue
            s, e, _, _ = part_range(base, ents, data_start, part)
            if any(s < b and a < e for a, b in ranges):
                raise ValueError(f'{target["id"]} member {member}: part {part} shares data with a replaced part')
        for part, start, end, new in planned:
            payload = pack4(new)
            if len(payload) != end - start:
                raise ValueError('replacement size differs from the original part data')
            data[start:end] = payload
            extents.append((start, end))
    return extents


def load_spec():
    return json.loads(SPEC.read_text())


def apply_sprites(archives, read_member, spec=None):
    """archives: {file name: bytes}. Returns ({name: new bytes}, {name: extents}, report)."""
    spec = spec or load_spec()
    work = {name: bytearray(data) for name, data in archives.items()}
    extents = {name: [] for name in archives}
    report = []
    for target in json.loads(json.dumps(spec['targets'])):
        if target['file'] not in work:
            raise ValueError(f'{target["id"]}: {target["file"]} was not supplied')
        extents[target['file']] += apply_target(work, target, read_member, report)
    for name, items in extents.items():
        items.sort()
        if any(a[1] > b[0] for a, b in zip(items, items[1:])):
            raise ValueError(f'{name}: overlapping replaced ranges')
    return {name: bytes(data) for name, data in work.items()}, extents, report


def sprite_files(spec=None):
    return sorted({target['file'] for target in (spec or load_spec())['targets']})


# ---------------------------------------------------------------------------------------------- review
def render_part(blob_archive, read_member, file, member, chunk, part):
    """RGBA image of one part with its own palette bank 0 (review sheet / tests)."""
    from PIL import Image
    base, blob, ents, data_start = locate(blob_archive, member, chunk, read_member)
    pals, _, _ = gt.scl4_parse(blob)
    start, end, width, height = part_range(base, ents, data_start, part)
    px = unpack4(blob_archive[start:end], width, height)
    pal = pals[0]
    im = Image.new('RGBA', (width, height))
    for y in range(height):
        for x in range(width):
            v = int(px[y, x])
            im.putpixel((x, y), pal[v] + (255,) if v else (0, 0, 0, 0))
    return im


def freeze_hashes(archives, read_member):
    """Fill every target's sha256 from the given original archives (run once against the verified disc)."""
    spec = load_spec()
    for target in spec['targets']:
        target['sha256'] = {}
        for member in target['members']:
            base, blob, ents, data_start = locate(archives[target['file']], member, target.get('chunk'), read_member)
            hashes = {}
            for group in target['groups']:
                for part in group['parts']:
                    start, end, _, _ = part_range(base, ents, data_start, part)
                    hashes[str(part)] = sha(archives[target['file']][start:end])
            target['sha256'][str(member)] = hashes
    SPEC.write_text(json.dumps(spec, indent=1, ensure_ascii=False) + '\n')
    return spec
