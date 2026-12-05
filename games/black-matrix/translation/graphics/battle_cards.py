#!/usr/bin/env python3
"""Battle intro cards (GRAPHIC.DAT SCR members 175-224) for the Black/Matrix English pack (T-20115G V1.001).

Each card is a 320x240 8bpp SCR: parchment, quill, wax seal, faint Latin names. The card text is already inside the
picture, drawn with palette indices 192-255 whose disc colours are dark parchment shades, so the text is invisible
until the game rewrites those colour RAM entries (seen in the stock emulator at 3660 s, cp3660 state, CRAM bank 1):

  192-207  chapter line (第2章 戦闘其の弐 and the rule under it)   -> white
  208-223  title in 「」                                           -> white
  224-239  condition text and the 利/条 of the 勝利条件 label       -> white
  240-255  勝/件 of the label                                      -> red

The index inside a group (0-15) only picks the parchment shade the text hides on. The game fades the groups in one
after another, so a group must keep holding exactly its own text.

Replacement, per member (battle-cards.json): sha256 of the whole member must match; every text pixel is turned back
into parchment (the base index 0-191 nearest to its own disc colour, so the unrevealed card looks the same) except
the rule and, when kept, the title brackets; the English is drawn as binary pixels (the game shows a group in one
flat colour, so there is no anti-aliasing) with the group index whose disc colour is nearest to the parchment under
it. Each of the 1200 visible cells has its own cell in these members, so the new pixels go into the same cells:
name table, palette and header stay byte-identical and only the cell section changes (checked).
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

SPEC = HERE / 'battle-cards.json'
FONT_DIRS = (Path('/System/Library/Fonts/Supplemental'), Path('/System/Library/Fonts'), Path('/Library/Fonts'))
GROUPS = {'chapter': 192, 'title': 208, 'text': 224, 'label': 240}
BASE_LIMIT = 192  # indices below are plain parchment
REVEAL = {'chapter': (248, 248, 248), 'title': (248, 248, 248), 'text': (248, 248, 248), 'label': (248, 8, 8)}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load_spec():
    return json.loads(SPEC.read_text())


# ---------------------------------------------------------------------------------------------- palette helpers
def palette_rgb(words):
    """BE16 0x8000|BGR555 words -> int array (n, 3) of 8-bit RGB."""
    return np.array([[(w & 31) << 3, ((w >> 5) & 31) << 3, ((w >> 10) & 31) << 3] for w in words], int)


def group_of(index):
    """Name of the text group of a palette index, or None for parchment."""
    for name, base in GROUPS.items():
        if base <= index < base + 16:
            return name
    return None


def nearest(rgb, colour, lo, hi):
    """Index in [lo, hi) whose colour is nearest to `colour` (squared RGB distance; lowest index on ties)."""
    d = ((rgb[lo:hi] - np.asarray(colour, int)) ** 2).sum(1)
    return lo + int(d.argmin())


def erase_map(rgb):
    """{text index: parchment index} so a removed text pixel keeps its unrevealed colour."""
    return {i: nearest(rgb, rgb[i], 0, BASE_LIMIT) for i in range(BASE_LIMIT, 256)}


def shade_map(rgb, group):
    """{parchment index: index of `group`} for drawing hidden text over that parchment pixel."""
    base = GROUPS[group]
    return {i: nearest(rgb, rgb[i], base, base + 16) for i in range(BASE_LIMIT)}


# ---------------------------------------------------------------------------------------------- masks
_FONTS = {}


def load_font(name, size):
    from PIL import ImageFont
    key = (name, size)
    if key not in _FONTS:
        for directory in FONT_DIRS:
            if (directory / name).exists():
                _FONTS[key] = ImageFont.truetype(str(directory / name), size)
                break
        else:
            raise ValueError(f'font {name} not found (looked in {[str(d) for d in FONT_DIRS]})')
    return _FONTS[key]


def text_mask(font_name, size, text, squeeze=1.0, threshold=128):
    """(bool mask cropped to ink, baseline row inside the mask, left bearing) of one line of text.

    squeeze < 1 narrows the line horizontally (nearest-neighbour on the coverage, then thresholded)."""
    from PIL import Image, ImageDraw
    font = load_font(font_name, size)
    width = int(font.getlength(text)) + 2 * size
    canvas = Image.new('L', (width, size * 3), 0)
    ImageDraw.Draw(canvas).text((size, size * 2), text, font=font, fill=255, anchor='ls')
    if squeeze != 1.0:
        canvas = canvas.resize((max(1, round(width * squeeze)), size * 3), Image.BILINEAR)
    arr = np.asarray(canvas) >= threshold
    ys, xs = np.where(arr)
    if not len(ys):
        raise ValueError(f'{text!r} rendered empty')
    return arr[ys.min():ys.max() + 1, xs.min():xs.max() + 1], size * 2 - ys.min(), xs.min()


def components(mask):
    """8-connected components of a bool mask: list of (x0, y0, x1, y1, [(y, x), ...]) sorted by x0."""
    seen = np.zeros(mask.shape, bool)
    out = []
    h, w = mask.shape
    for y0, x0 in zip(*np.where(mask)):
        if seen[y0, x0]:
            continue
        stack, pixels = [(y0, x0)], []
        seen[y0, x0] = True
        while stack:
            y, x = stack.pop()
            pixels.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        stack.append((ny, nx))
        ys = [p[0] for p in pixels]
        xs = [p[1] for p in pixels]
        out.append((min(xs), min(ys), max(xs), max(ys), pixels))
    return sorted(out, key=lambda c: c[0])


def find_brackets(title_mask, min_height=14, max_width=16):
    """(left, right) corner-bracket components of the title group, or None when the shape is not 「...」."""
    comps = [c for c in components(title_mask) if len(c[4]) >= 20]
    if len(comps) < 3:
        return None
    left, right = comps[0], max(comps, key=lambda c: c[2])
    for c in (left, right):
        if c[2] - c[0] + 1 > max_width or c[3] - c[1] + 1 < min_height:
            return None
    if left is right or left[2] >= right[0]:
        return None
    return left, right


# ---------------------------------------------------------------------------------------------- layout
def fit_line(text, style, max_width, sizes=None):
    """Largest size (then squeeze) at which `text` fits max_width; returns (mask, baseline, size, squeeze)."""
    for size in sizes or style['sizes']:
        for squeeze in style.get('squeeze', [1.0]):
            mask, base, _ = text_mask(style['font'], size, text, squeeze)
            if mask.shape[1] <= max_width:
                return mask, base, size, squeeze
    raise ValueError(f'{text!r} does not fit {max_width} px at sizes {sizes or style["sizes"]}')


def fit_lines(lines, style, max_width, max_height, line_gap):
    """Largest common size/squeeze for a block of lines (each <= max_width, block <= max_height)."""
    for size in style['sizes']:
        for squeeze in style.get('squeeze', [1.0]):
            masks = [text_mask(style['font'], size, line, squeeze) for line in lines]
            if max(m[0].shape[1] for m in masks) > max_width:
                continue
            ascent = max(m[1] for m in masks)
            descent = max(m[0].shape[0] - m[1] for m in masks)
            pitch = ascent + descent + line_gap
            height = pitch * (len(lines) - 1) + ascent + descent
            if height <= max_height:
                return masks, size, squeeze, ascent, pitch, height
    raise ValueError(f'{lines!r} does not fit {max_width}x{max_height} px')


class Canvas:
    """Card pixels plus the group label of every new text pixel (fail closed on overlaps and region overflow)."""

    def __init__(self, img):
        self.img = img
        self.owner = np.full(img.shape, '', object)

    def put(self, mask, left, top, group, region):
        h, w = mask.shape
        x0, y0, x1, y1 = region
        if left < x0 or top < y0 or left + w - 1 > x1 or top + h - 1 > y1:
            raise ValueError(f'{group} text {w}x{h} at ({left},{top}) leaves its region {region}')
        window = self.owner[top:top + h, left:left + w]
        if np.any((window != '') & mask):
            raise ValueError(f'{group} text overlaps other text at ({left},{top})')
        window[mask] = group


def layout_chapter(canvas, style, english):
    """'Chapter 2' (large, left) and 'Battle 2' (small, right-aligned) on the original chapter baseline."""
    reg = style['region']
    big, big_base, big_size, _ = fit_line(english['chapter'], style['big'], reg[2] - reg[0] + 1)
    room = reg[2] - reg[0] + 1 - big.shape[1] - style['gap']
    small, small_base, small_size, small_squeeze = fit_line(english['battle'], style['small'], room)
    baseline = style['baseline']
    canvas.put(big, reg[0], baseline - big_base, 'chapter', reg)
    canvas.put(small, reg[2] - small.shape[1] + 1, baseline - small_base, 'chapter', reg)
    return dict(chapter_size=big_size, battle_size=small_size, battle_squeeze=small_squeeze)


def layout_title(canvas, style, lines, brackets):
    """Title centred between the card's own corner brackets (moved to hug the text)."""
    reg = style['region']
    bracket_w = 0
    if brackets:
        bracket_w = max(b[2] - b[0] + 1 for b in brackets) + style['bracket_gap']
    width = reg[2] - reg[0] + 1 - 2 * bracket_w
    masks, size, squeeze, ascent, pitch, height = fit_lines(lines, style, width, reg[3] - reg[1] + 1,
                                                            style['line_gap'])
    top = reg[1] + (reg[3] - reg[1] + 1 - height) // 2
    centre = (reg[0] + reg[2] + 1) // 2
    block_w = max(m[0].shape[1] for m in masks)
    for k, (mask, base, _) in enumerate(masks):
        canvas.put(mask, centre - mask.shape[1] // 2, top + ascent + k * pitch - base, 'title', reg)
    moved = []
    if brackets:
        left_x = centre - block_w // 2 - style['bracket_gap'] - (brackets[0][2] - brackets[0][0] + 1)
        right_x = centre - block_w // 2 + block_w + style['bracket_gap']
        # 「 hangs from the top of the text block, 」 stands on its bottom (as on the Japanese cards)
        for k, (bracket, new_x) in enumerate(zip(brackets, (left_x, right_x))):
            x0, y0, x1, y1, pixels = bracket
            mask = np.zeros((y1 - y0 + 1, x1 - x0 + 1), bool)
            for y, x in pixels:
                mask[y - y0, x - x0] = True
            new_y = top if k == 0 else top + height - mask.shape[0]
            canvas.put(mask, new_x, new_y, 'title', (0, 0, 319, 239))
            moved.append([int(new_x), int(new_y)])
    return dict(title_size=size, title_squeeze=squeeze, title_lines=len(lines), brackets=moved)


def layout_condition(canvas, label_style, text_style, label, lines):
    """Two-line label (red first line, white second, like 勝/件 red and 利/条 white) and the condition block."""
    reg = label_style['region']
    masks, size, squeeze, ascent, pitch, height = fit_lines(label, label_style, reg[2] - reg[0] + 1,
                                                            reg[3] - reg[1] + 1, label_style['line_gap'])
    top = reg[1] + (reg[3] - reg[1] + 1 - height) // 2
    for k, (mask, base, _) in enumerate(masks):
        group = label_style['groups'][k]
        canvas.put(mask, reg[0] + (reg[2] - reg[0] + 1 - mask.shape[1]) // 2, top + ascent + k * pitch - base,
                   group, reg)
    treg = text_style['region']
    tmasks, tsize, tsqueeze, tascent, tpitch, theight = fit_lines(lines, text_style, treg[2] - treg[0] + 1,
                                                                  treg[3] - treg[1] + 1, text_style['line_gap'])
    ttop = treg[1] + (treg[3] - treg[1] + 1 - theight) // 2
    for k, (mask, base, _) in enumerate(tmasks):
        canvas.put(mask, treg[0] + (treg[2] - treg[0] + 1 - mask.shape[1]) // 2, ttop + tascent + k * tpitch - base,
                   'text', treg)
    return dict(label_size=size, condition_size=tsize, condition_squeeze=tsqueeze, condition_lines=len(lines))


# ---------------------------------------------------------------------------------------------- card
def split_cells(buf):
    """(names, cells, section table, image) with the per-position cell check these members rely on."""
    names, cells, secs, img = gt.decode_scr_indexed(buf)
    used = [(names[r * 64 + c] & 0xfff) // 2 for r in range(30) for c in range(40)]
    if len(set(used)) != 1200 or any(names[r * 64 + c] & 0xf000 for r in range(30) for c in range(40)):
        raise ValueError('card cells are shared or flipped; in-place cell rewrite is not safe')
    return names, cells, secs, img


def write_cells(buf, names, secs, img):
    """Member bytes with every visible cell rewritten in place from img (name table untouched)."""
    out = bytearray(buf)
    base = secs[1][0] + 16
    for r in range(30):
        for c in range(40):
            cell = (names[r * 64 + c] & 0xfff) // 2
            out[base + cell * 64:base + cell * 64 + 64] = img[r * 8:r * 8 + 8, c * 8:c * 8 + 8].astype(np.uint8).tobytes()
    return bytes(out)


def reveal(img, rgb, groups=None):
    """RGB picture of an indexed card with the text groups shown the way the game shows them (None: all)."""
    pal = rgb.copy()
    for name, base in GROUPS.items():
        if groups is None or name in groups:
            pal[base:base + 16] = REVEAL[name]
    return pal[img].astype(np.uint8)


def render_card(buf, spec, style):
    """(new member bytes, info) for one card spec; ValueError on any hash, layout or invariant failure."""
    if sha(buf) != spec['source_sha256']:
        raise ValueError(f'GRAPHIC.DAT member {spec["member"]}: original hash mismatch')
    names, cells, secs, img = split_cells(buf)
    pal_words = struct.unpack_from('>256H', buf, secs[2][0] + 16)
    rgb = palette_rgb(pal_words)
    erase = erase_map(rgb)
    english = spec['english']
    keep_title = english.get('title') is None
    groups = np.vectorize(lambda v: group_of(int(v)) or '', otypes=[object])(img)
    rule_rows = [y for y in range(style['rule_from'], 240) if (groups[y] == 'chapter').sum() >= style['rule_min']]
    if rule_rows != style['rule_rows']:
        raise ValueError(f'member {spec["member"]}: rule rows {rule_rows}, expected {style["rule_rows"]}')
    keep = np.zeros(img.shape, bool)
    keep[rule_rows, :] = groups[rule_rows, :] == 'chapter'
    brackets = None
    if keep_title:
        keep |= groups == 'title'
    elif spec.get('brackets', True):
        brackets = find_brackets(groups == 'title')
        if brackets is None:
            raise ValueError(f'member {spec["member"]}: title brackets not found')
    new = img.copy()
    for y, x in zip(*np.where((img >= BASE_LIMIT) & ~keep)):
        new[y, x] = erase[int(img[y, x])]
    canvas = Canvas(new)
    canvas.owner[keep] = 'kept'
    info = dict(member=spec['member'], japanese=spec['japanese'], english=english)
    info.update(layout_chapter(canvas, style['chapter'], english))
    if not keep_title:
        info.update(layout_title(canvas, style['title'], english['title'], brackets))
    info.update(layout_condition(canvas, style['label'], style['condition'], style['label']['text'],
                                 english['condition']))
    shades = {name: shade_map(rgb, name) for name in GROUPS}
    for y, x in zip(*np.where((canvas.owner != '') & (canvas.owner != 'kept'))):
        new[y, x] = shades[canvas.owner[y, x]][int(new[y, x])]
    out = write_cells(buf, names, secs, new)
    if len(out) != len(buf) or (gt.decode_scr_indexed(out)[3] != new).any():
        raise ValueError(f'member {spec["member"]}: cell round trip failed')
    cell_lo, cell_hi = secs[1][0] + 16, secs[1][0] + secs[1][1]
    if out[:cell_lo] != buf[:cell_lo] or out[cell_hi:] != buf[cell_hi:]:
        raise ValueError(f'member {spec["member"]}: bytes outside the cell section changed')
    # every group keeps text (the game fades each one in) and no parchment index became text by accident
    for name in GROUPS:
        if keep_title and name == 'title':
            continue
        if not np.isin(new, range(GROUPS[name], GROUPS[name] + 16)).any():
            raise ValueError(f'member {spec["member"]}: group {name} is empty after replacement')
    info.update(cells=(cell_lo, cell_hi), image=new, rgb=rgb, original=img)
    return out, info


def apply_graphic(archive, members_of, spec=None):
    """GRAPHIC.DAT with every card of battle-cards.json replaced; returns (bytes, extents, reports)."""
    spec = spec or load_spec()
    out = bytearray(archive)
    extents, reports = [], []
    for card in spec['members']:
        start, end = members_of(archive, card['member'])
        new, info = render_card(archive[start:end], card, spec['style'])
        out[start:end] = new
        lo, hi = info['cells']
        extents.append((start + lo, start + hi))
        reports.append(info)
    return bytes(out), extents, reports


def report_rows(reports):
    """JSON-safe report entries (no images)."""
    keys = ('image', 'rgb', 'original', 'cells')
    return [{k: v for k, v in info.items() if k not in keys} for info in reports]
