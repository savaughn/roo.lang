#!/usr/bin/env python3
"""Hash-checked graphics replacement for the Black/Matrix English pack (T-20115G V1.001).

Specs (text, font, size, position) live next to this file; no game art or rendered derivative is stored in the
repository. Replacement bitmaps are generated here at build time from the disc's own bytes plus a system font.

  * SYSTEM.DAT SCR members (27, 0, 1, 2): decode to the 320x240 indexed image, clear the Japanese rows, draw the
    English text with the member's own grey ramp, then retile into the SAME name table / cell area (same palette,
    same cell capacity; ValueError when the unique tiles exceed it).
  * MAP.DAT SCR cards (chapter ends, time skips, game-show end card, minigame help pages; map-cards.json): erase the
    Japanese text (only pixels of the allowed colour classes inside the spec boxes), draw English in the card's own
    palette (nearest palette entries on the black-to-text ray), retile into the same name table / cell area.
  * SCL4 sprite text (CHAR/SYSTEM/EVENT/MINIGAME.DAT, sprite-text.json): see sprite_text.py.

Every source region is sha256-checked against the spec before it is touched (fail closed).
"""
import hashlib
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'research'))
import graphics_text as gt  # noqa: E402
import sprite_text  # noqa: E402

FONT_DIRS = (Path('/System/Library/Fonts/Supplemental'), Path('/System/Library/Fonts'), Path('/Library/Fonts'))
SCR_SPEC = HERE / 'system-scr.json'
CARD_SPEC = HERE / 'map-cards.json'
MARGIN = (22, 298)  # usable x range of the warning screens (the Japanese text spans 22..298)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load_font(name, size):
    from PIL import ImageFont
    for directory in FONT_DIRS:
        if (directory / name).exists():
            return ImageFont.truetype(str(directory / name), size)
    raise ValueError(f'font {name} not found (looked in {[str(d) for d in FONT_DIRS]})')


def grey_levels(buf, secs, bg):
    """8-bit grey -> lowest palette index with exactly that grey; level 0 is the member's background index."""
    pal = buf[secs[2][0] + 16:secs[2][0] + secs[2][1]]
    level = {0: bg}
    for i in range(1, 256):
        r, g, b = gt.bgr555(struct.unpack_from('>H', pal, 2 * i)[0])
        if r == g == b and r and r not in level:
            level[r] = i
    return level


def _draw(img, buf, secs, bg, lines, clear_rows):
    import numpy as np
    from PIL import Image, ImageDraw
    level = grey_levels(buf, secs, bg)
    lv = np.array(sorted(level))
    new = img.copy()
    if clear_rows == 'all':
        new[:, :] = bg
    else:
        new[clear_rows[0]:clear_rows[1], :] = bg
    for line in lines:
        mask = Image.new('L', (320, 240), 0)
        draw = ImageDraw.Draw(mask)
        font = line['_font']
        width = draw.textlength(line['text'], font=font)
        left = (320 - width) / 2 if line.get('align') == 'center' else line.get('x', MARGIN[0])
        if left < MARGIN[0] - 4 or left + width > MARGIN[1] + 4:
            raise ValueError(f'{line["text"]!r}: {width:.0f} px does not fit the screen margins')
        draw.text((left, line['baseline']), line['text'], font=font, fill=255, anchor='ls')
        arr = np.array(mask)
        ys, xs = np.where(arr > 0)
        for y, x in zip(ys, xs):
            new[y, x] = level[int(lv[np.abs(lv - arr[y, x] * 248 / 255).argmin()])]
    return new


def render_scr_member(buf, spec):
    """Retile one SCR member with the English text of `spec`; returns the new member bytes."""
    if sha(buf) != spec['source_sha256']:
        raise ValueError(f'SYSTEM.DAT member {spec["member"]}: original hash mismatch')
    names, cells, secs, img = gt.decode_scr_indexed(buf)
    bg = int(img[239, 319])
    sizes = [line['size'] if isinstance(line['size'], list) else [line['size']] for line in spec['lines']]
    last = None
    for step in range(max(map(len, sizes))):
        lines = []
        for line, options in zip(spec['lines'], sizes):
            size = options[min(step, len(options) - 1)]
            lines.append({**line, 'size': size, '_font': load_font(line['font'], size)})
        try:
            new = _draw(img, buf, secs, bg, lines, spec['clear_rows'])
            out = gt.retile_scr(buf, new)
        except ValueError as exc:
            last = exc
            continue
        if not (gt.decode_scr_indexed(out)[3] == new).all() or len(out) != len(buf):
            raise ValueError(f'member {spec["member"]}: retile round trip failed')
        return out
    raise ValueError(f'SYSTEM.DAT member {spec["member"]}: no size fits ({last})')


def scr_specs():
    return json.loads(SCR_SPEC.read_text())['members']


def scr_extents(start, member):
    """Exact byte ranges a retile may change: the name table and the cell data (header, palette and misc stay)."""
    secs = gt.parse_scr(member)
    return [(start + secs[i][0] + 16, start + secs[i][0] + secs[i][1]) for i in (0, 1)]


def apply_system(system, members_of):
    """Return a SYSTEM.DAT with the replaced SCR members; `members_of(archive, i)` gives (start, end)."""
    out = bytearray(system)
    extents = []
    for spec in scr_specs():
        start, end = members_of(system, spec['member'])
        out[start:end] = render_scr_member(system[start:end], spec)
        extents += scr_extents(start, system[start:end])
    return bytes(out), extents


# ----------------------------------------------------------------------------------------------------------
# MAP.DAT SCR cards
# ----------------------------------------------------------------------------------------------------------
def palette_rgb(buf, secs):
    pal = buf[secs[2][0] + 16:secs[2][0] + secs[2][1]]
    return [gt.bgr555(struct.unpack_from('>H', pal, 2 * i)[0]) for i in range(len(pal) // 2)]


def colour_class(rgb):
    """'dark' (near black), 'grey', or a hue name; used to erase only text-coloured pixels inside a box."""
    import colorsys
    r, g, b = rgb
    if max(rgb) < 36:
        return 'dark'
    if max(rgb) - min(rgb) < 28:
        return 'grey'
    h = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)[0] * 360
    for name, lo, hi in (('red', 0, 18), ('orange', 18, 45), ('yellow', 45, 70), ('green', 70, 170), ('cyan', 170, 205),
                         ('blue', 205, 265), ('purple', 265, 340), ('red', 340, 361)):
        if lo <= h < hi:
            return name


def erase_text(img, rgb, bg, spec):
    """Copy of img with the Japanese text removed; returns (image, text pixel mask, sampled colours).

    spec['erase'] == 'all': every pixel must be dark or grey (a pure text card). Otherwise a list of
    {box: [x0, y0, x1, y1] inclusive, classes: [...]}; dark pixels and pixels of the listed classes become bg."""
    import numpy as np
    classes = [colour_class(c) for c in rgb]
    out = img.copy()
    mask = np.zeros(img.shape, bool)
    if spec['erase'] == 'all':
        for i in np.unique(img).tolist():
            if classes[i] not in ('dark', 'grey'):
                raise ValueError(f'member {spec["member"]}: card holds coloured art ({classes[i]} index {i}); not a pure text card')
        mask[:, :] = True
        out[:, :] = bg
        return out, mask
    for item in spec['erase']:
        x0, y0, x1, y1 = item['box']
        allowed = {'dark', *item['classes']}
        window = (slice(y0, y1 + 1), slice(x0, x1 + 1))
        hit = np.isin(img[window], [i for i, c in enumerate(classes) if c in allowed])
        mask[window] |= hit
        out[window][hit] = bg
    return out, mask


def sample_colour(img, rgb, bg, box, classes):
    import numpy as np
    x0, y0, x1, y1 = box
    classes_all = [colour_class(c) for c in rgb]
    window = img[y0:y1 + 1, x0:x1 + 1].reshape(-1)
    keep = [v for v in window.tolist() if v != bg and classes_all[v] in classes]
    if not keep:
        raise ValueError(f'no text colour to sample in {box}')
    counts = np.bincount(keep)
    return rgb[int(counts.argmax())]  # the dominant text colour (not the anti-aliasing shades)


def ramp_lut(rgb, bg, colour, levels=6):
    """Palette index for coverage level k/levels on the ray bg colour -> text colour (nearest entry)."""
    lut = [bg]
    bg_rgb = rgb[bg]
    for k in range(1, levels + 1):
        want = [bg_rgb[j] + (colour[j] - bg_rgb[j]) * k / levels for j in range(3)]
        best = min(range(len(rgb)), key=lambda i: (sum((rgb[i][j] - want[j]) ** 2 for j in range(3)), i))
        lut.append(best)
    return lut


def draw_card_lines(new, rgb, bg, lines, spec, sizes, offset, colour_default):
    import numpy as np
    from PIL import Image, ImageDraw
    levels = 6
    for line, size in zip(lines, sizes):
        font = load_font(line.get('font', spec.get('font', 'Georgia Bold.ttf')), size)
        text = line['text']
        layer = Image.new('L', (320, 240), 0)
        draw = ImageDraw.Draw(layer)
        width = draw.textlength(text, font=font)
        x, y = line['x'] + offset[0], line['y'] + offset[1]  # y = baseline
        left = x if line.get('align', 'l') == 'l' else x - width if line['align'] == 'r' else x - width / 2
        if left < 0 or left + width > line.get('limit', 320):
            raise ValueError(f'{text!r}: {width:.0f} px at size {size} leaves the allowed width')
        draw.text((left, y), text, font=font, fill=255, anchor='ls')
        colour = line['colour'] if isinstance(line.get('colour'), list) else colour_default[line.get('colour_from', 0)]
        lut = ramp_lut(rgb, bg, colour, levels)
        cover = np.asarray(layer)
        ys, xs = np.where(cover > 0)
        for yy, xx in zip(ys, xs):
            new[yy, xx] = lut[max(1, int(round(cover[yy, xx] / 255 * levels)))]


def render_card(buf, spec):
    """Retile one MAP.DAT SCR member with English text; returns (member bytes, info)."""
    import numpy as np
    if sha(buf) != spec['source_sha256']:
        raise ValueError(f'MAP.DAT member {spec["member"]}: original hash mismatch')
    names, cells, secs, img = gt.decode_scr_indexed(buf)
    rgb = palette_rgb(buf, secs)
    bg = int(img[239, 319])
    base, _ = erase_text(img, rgb, bg, spec)
    if isinstance(spec.get('colour'), list):
        default_colour = [spec['colour']]
    else:  # sampled from the original text of each erase box (colour_from picks the box)
        default_colour = [sample_colour(img, rgb, bg, item['box'], item['classes']) for item in spec['erase']]
    last = None
    for vi, variant in enumerate(spec['variants']):
        lines = variant['lines']
        sizes = [line['size'] if isinstance(line['size'], list) else [line['size']] for line in lines]
        for step in range(max(map(len, sizes))):
            picked = [options[min(step, len(options) - 1)] for options in sizes]
            for offset in [(0, 0)] + [(dx, dy) for d in range(1, 4) for dx in range(d + 1) for dy in range(d + 1)
                                       if max(dx, dy) == d]:
                new = base.copy()
                try:
                    draw_card_lines(new, rgb, bg, lines, spec, picked, offset, default_colour)
                    out = gt.retile_scr(buf, new)
                except ValueError as exc:
                    last = exc
                    continue
                if not (gt.decode_scr_indexed(out)[3] == new).all() or len(out) != len(buf):
                    raise ValueError(f'MAP.DAT member {spec["member"]}: retile round trip failed')
                tiles = len({new[r * 8:r * 8 + 8, c * 8:c * 8 + 8].tobytes() for r in range(30) for c in range(40)})
                return out, dict(member=spec['member'], variant=variant.get('label', vi), sizes=picked, offset=list(offset),
                                 tiles=tiles, capacity=len(cells) // 64, text=[line['text'] for line in lines],
                                 english=spec['english'], image=new)
    raise ValueError(f'MAP.DAT member {spec["member"]}: no size fits ({last})')


def card_specs():
    return json.loads(CARD_SPEC.read_text())['members']


def apply_map(archive, members_of):
    """MAP.DAT with the cards replaced; returns (bytes, extents, reports)."""
    out = bytearray(archive)
    extents, reports = [], []
    for spec in card_specs():
        start, end = members_of(archive, spec['member'])
        new, info = render_card(archive[start:end], spec)
        out[start:end] = new
        extents += scr_extents(start, archive[start:end])
        reports.append(info)
    return bytes(out), extents, reports
