#!/usr/bin/env python3
"""Decode Black/Matrix (Saturn) GRAPHIC.DAT 'SEGA SATURN SCR' images, FACE/CHAR sprite banks, and render contact sheets.

Format notes (verified by rendering; see graphic-text-inventory.json):
  CMP archive: 'CMP ' header, BE16 count@8, BE16 header sectors@10, (sector,count) BE16 pairs @16.
  SCR member (GRAPHIC.DAT 120-224 and the 'SEGA SATURN SCR' member of each SCM/SCR/SCS/AND group):
    0x00 'SEGA SATURN SCR\\0', 4 section records at 0x20+16*i: BE32 offset, BE32 size (sizes include a 16-byte header).
    sec0 = pattern-name map (64x64 BE16 words), sec1 = 8bpp cell data (8x8 tiles, 64 bytes), sec2 = 256x15-bit palette
    (BE16, 0x8000|BGR555), sec3 = misc.
Local-only: reads the disc image, writes PNG/contact sheets to build/black-matrix/graphics/.
"""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
OUT = ROOT / 'build' / 'black-matrix' / 'graphics'
CUE = ROOT / 'build' / 'black-matrix' / 'rerelease' / 'Black-Matrix (Japan) (Rerelease).cue'


def archive(name):
    cache = OUT / name
    if cache.exists():
        return cache.read_bytes()
    from saturn_disc import Disc
    with Disc(CUE) as d:
        files = {n: (f, s) for n, f, s in d.files()}
        data = d.file_bytes(*files[name])
    OUT.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(data)
    return data


def members(a):
    count = struct.unpack_from('>H', a, 8)[0]
    out = []
    for i in range(count):
        s, c = struct.unpack_from('>HH', a, 16 + 4 * i)
        out.append((s * 2048, c * 2048))
    return out


def bgr555(w):
    return ((w & 31) << 3, ((w >> 5) & 31) << 3, ((w >> 10) & 31) << 3)


def parse_scr(buf):
    """Return dict of sections (payload after the 16-byte section header) or None."""
    if buf[:15] != b'SEGA SATURN SCR':
        return None
    secs = []
    for i in range(4):
        off, size = struct.unpack_from('>II', buf, 0x20 + 16 * i)
        secs.append((off, size) if size else None)
    return secs


def render_scr(buf, w=None, h=None):
    from PIL import Image
    secs = parse_scr(buf)
    names = buf[secs[0][0] + 16:secs[0][0] + secs[0][1]]
    cells = buf[secs[1][0] + 16:secs[1][0] + secs[1][1]]
    pal = buf[secs[2][0] + 16:secs[2][0] + secs[2][1]]
    colors = [bgr555(struct.unpack_from('>H', pal, 2 * i)[0]) for i in range(min(256, len(pal) // 2))]
    colors += [(0, 0, 0)] * (256 - len(colors))
    ncells = len(cells) // 64
    wide = len(names) > 0x2000  # 0x4000-byte maps use 32-bit pattern-name words (char number in low half)
    mw, mh = 64, 64
    img = Image.new('P', (mw * 8, mh * 8))
    img.putpalette([c for rgb in colors for c in rgb])
    px = bytearray(mw * mh * 64)
    for ty in range(mh):
        for tx in range(mw):
            n = (struct.unpack_from('>I', names, 4 * (ty * mw + tx))[0] & 0xffff) if wide else struct.unpack_from('>H', names, 2 * (ty * mw + tx))[0]
            idx = (n & 0xfff) // 2
            if idx >= ncells:
                continue
            tile = cells[idx * 64:idx * 64 + 64]
            for y in range(8):
                px[(ty * 8 + y) * mw * 8 + tx * 8:(ty * 8 + y) * mw * 8 + tx * 8 + 8] = tile[y * 8:y * 8 + 8]
    img.frombytes(bytes(px))
    return img.convert('RGB')


def contact_sheet(items, path, cols=6, thumb=(213, 160)):
    """items: [(label, PIL image)]."""
    from PIL import Image, ImageDraw
    rows = (len(items) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * thumb[0], rows * (thumb[1] + 12)), (40, 40, 40))
    draw = ImageDraw.Draw(sheet)
    for n, (label, im) in enumerate(items):
        im = im.copy()
        im.thumbnail(thumb)
        x, y = (n % cols) * thumb[0], (n // cols) * (thumb[1] + 12)
        sheet.paste(im, (x, y + 12))
        draw.text((x + 2, y), str(label), fill=(255, 255, 0))
    sheet.save(path)


def scl4_palette(buf):
    return [bgr555(struct.unpack_from('>H', buf, 0x20 + 2 * i)[0]) for i in range(16)]


def render_scl4(buf, tiles_wide=16, data_start=0x40, tile_bytes=32):
    """SCL4 member: 0x40-byte header (palette of 16 BGR555 words at 0x20), then 8x8 4bpp cells (32 bytes each)."""
    from PIL import Image
    pal = scl4_palette(buf)
    data = buf[data_start:]
    n = len(data) // tile_bytes
    rows = max(1, (n + tiles_wide - 1) // tiles_wide)
    im = Image.new('RGB', (tiles_wide * 8, rows * 8))
    px = im.load()
    for t in range(n):
        tx, ty = (t % tiles_wide) * 8, (t // tiles_wide) * 8
        for y in range(8):
            for x in range(0, 8, 2):
                byte = data[t * 32 + y * 4 + x // 2]
                px[tx + x, ty + y] = pal[byte >> 4] if byte >> 4 else (0, 0, 0)
                px[tx + x + 1, ty + y] = pal[byte & 15] if byte & 15 else (0, 0, 0)
    return im


def render_linear4(buf, width, data_start=0x40, palette=None):
    """Linear 4bpp bitmap (row-major, high nibble first), colour 0 transparent->black."""
    from PIL import Image
    pal = palette or scl4_palette(buf)
    data = buf[data_start:]
    h = len(data) * 2 // width
    im = Image.new('RGB', (width, h))
    px = im.load()
    for y in range(h):
        for x in range(width):
            k = y * width + x
            byte = data[k // 2]
            v = byte >> 4 if k % 2 == 0 else byte & 15
            px[x, y] = pal[v] if v else (0, 0, 0)
    return im


def decode_scr_indexed(buf):
    """Return (names, cells, palette words bytes, section table, indexed 8bpp image for the visible 40x30 tiles)."""
    import numpy as np
    secs = parse_scr(buf)
    wide = secs[0][1] > 0x2010
    ent = 4 if wide else 2
    raw = buf[secs[0][0] + 16:secs[0][0] + secs[0][1]]
    names = [(struct.unpack_from('>I', raw, 4 * i)[0] & 0xffff) if wide else struct.unpack_from('>H', raw, 2 * i)[0]
             for i in range(len(raw) // ent)]
    cells = buf[secs[1][0] + 16:secs[1][0] + secs[1][1]]
    img = np.zeros((240, 320), np.uint8)
    for r in range(30):
        for c in range(40):
            t = (names[r * 64 + c] & 0xfff) // 2
            img[r * 8:r * 8 + 8, c * 8:c * 8 + 8] = np.frombuffer(cells[t * 64:t * 64 + 64], np.uint8).reshape(8, 8)
    return names, cells, secs, img


def retile_scr(buf, img, tile_rows=range(30), keep_first=2):
    """Re-encode `img` (240x320 indexed) into the member's own name table + cell data, same sizes.

    Tile 0 (blank) and tile 1 (solid background) of the original are kept; new unique tiles fill the cell
    area. Raises ValueError when the unique tile count exceeds the member's cell capacity.
    Returns new member bytes (identical length, sections 2/3 and header untouched)."""
    names, cells, secs, _ = decode_scr_indexed(buf)
    cap = len(cells) // 64
    new_cells = bytearray(cells[:keep_first * 64])
    table = {bytes(cells[i * 64:(i + 1) * 64]): i for i in range(keep_first)}
    new_names = list(names)
    for r in tile_rows:
        for c in range(40):
            t = bytes(img[r * 8:r * 8 + 8, c * 8:c * 8 + 8].tobytes())
            if t not in table:
                table[t] = len(new_cells) // 64
                new_cells += t
                if len(new_cells) // 64 > cap:
                    raise ValueError(f'needs more than {cap} cells')
            new_names[r * 64 + c] = (names[r * 64 + c] & 0xf000) | (table[t] * 2)
    out = bytearray(buf)
    ns = secs[0][0] + 16
    wide = secs[0][1] > 0x2010
    for i, v in enumerate(new_names):
        if wide:
            struct.pack_into('>I', out, ns + 4 * i, (struct.unpack_from('>I', buf, ns + 4 * i)[0] & 0xffff0000) | v)
        else:
            struct.pack_into('>H', out, ns + 2 * i, v)
    cs = secs[1][0] + 16
    out[cs:cs + len(cells)] = bytes(new_cells).ljust(len(cells), b'\0')
    assert len(out) == len(buf)
    return bytes(out)


def gray_levels(buf, secs):
    """Map 8-bit grey level -> lowest palette index with that exact grey (index >= 10; 0/11 are black)."""
    pal = buf[secs[2][0] + 16:secs[2][1] + secs[2][0]]
    level = {}
    for i in range(10, 256):
        r, gg, b = bgr555(struct.unpack_from('>H', pal, 2 * i)[0])
        if r == gg == b and r not in level:
            level[r] = i
    return level


def prototype_system27():
    """SYSTEM.DAT member 27: replace the Japanese 'choose your master' caption with English, same size/palette."""
    import hashlib
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    a = archive('SYSTEM.DAT')
    o, n = members(a)[27]
    b = a[o:o + n]
    names, cells, secs, img = decode_scr_indexed(b)
    level = gray_levels(b, secs)
    lv = np.array(sorted(level))
    text = 'Choose your master'
    for size in (24, 22, 20, 18):
        font = ImageFont.truetype('/System/Library/Fonts/Supplemental/Georgia Bold.ttf', size)
        im = Image.new('L', (320, 240), 0)
        d = ImageDraw.Draw(im)
        d.text(((320 - d.textlength(text, font=font)) / 2, 104), text, font=font, fill=255)
        arr = np.array(im)
        new = img.copy()
        new[96:136, :] = 11
        ys, xs = np.where(arr > 0)
        for y, x in zip(ys, xs):
            new[y, x] = level[int(lv[np.abs(lv - arr[y, x] * 248 / 255).argmin()])]
        try:
            nb = retile_scr(b, new)
            break
        except ValueError as exc:
            print(size, exc)
    else:
        raise SystemExit('does not fit')
    assert (decode_scr_indexed(nb)[3] == new).all() and len(nb) == n
    proto = OUT / 'proto'
    proto.mkdir(parents=True, exist_ok=True)
    (proto / 'SYSTEM_member27.bin').write_bytes(nb)
    render_scr(nb).crop((0, 0, 320, 240)).save(proto / 'SYSTEM_member27_english.png')
    full = bytearray(a)
    full[o:o + n] = nb
    (proto / 'SYSTEM.DAT').write_bytes(full)
    diff = sum(x != y for x, y in zip(a, full))
    print('font size', size, 'member bytes changed', sum(x != y for x, y in zip(b, nb)), 'archive bytes changed', diff,
          'sha256', hashlib.sha256(nb).hexdigest())


# ---------------------------------------------------------------------------------------------------------
# SCL4 sprite banks (decoded): header + palette(s) + part table + linear 4bpp parts.
#   0x00 'SCL4', 0x04 BE32 flags (0x11800048), 0x08 BE32 0x0c, 0x0c BE32 (unknown, varies), 0x10 BE32 (header words),
#   0x18 BE16 palette-block count, 0x1c BE16 colours per block (16 or 32; 32 = two 16-colour banks).
#   0x20: block 0 palette (BE16 0x8000|BGR555, colour 0 transparent). Each further block = 4-byte tag (BE16 ncol,
#   BE16 index) + palette. Then BE16 part count N, then N+1 8-byte entries {BE16 pad, BE32 data offset, BE16 VDP1
#   size word (width/8<<8 | height)}; the last entry is a terminator (size 0, offset = end). Pixel data starts 2 bytes
#   after the table; part i = rows of width/2 bytes, high nibble first (VDP1 4bpp bank mode), starting at data+offset.
# ---------------------------------------------------------------------------------------------------------
def scl4_parse(b):
    npal = struct.unpack_from('>H', b, 0x18)[0]
    ncol = struct.unpack_from('>H', b, 0x1c)[0]
    pals, p = [], 0x20
    for k in range(npal):
        if k:
            p += 4
        allc = [bgr555(struct.unpack_from('>H', b, p + 2 * i)[0]) for i in range(ncol)]
        pals += [allc[j:j + 16] for j in range(0, ncol, 16)]
        p += 2 * ncol
    cnt = struct.unpack_from('>H', b, p)[0]
    q = p + 2
    ents = []
    for _ in range(cnt + 1):
        ents.append((struct.unpack_from('>I', b, q + 2)[0], struct.unpack_from('>H', b, q + 6)[0]))
        q += 8
    return pals, ents[:cnt], q + 2


def scl4_part(b, pal, off, size, data_start):
    from PIL import Image
    w, h = (size >> 8) * 8, size & 255
    im = Image.new('RGBA', (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            k = y * w + x
            byte = b[data_start + off + k // 2]
            v = byte >> 4 if k % 2 == 0 else byte & 15
            px[x, y] = pal[v] + (255,) if v else (0, 0, 0, 0)
    return im


def scl4_parts(b, bank=0):
    pals, ents, d = scl4_parse(b)
    out = []
    for off, sz in ents:
        w, h = (sz >> 8) * 8, sz & 255
        out.append(scl4_part(b, pals[min(bank, len(pals) - 1)], off, sz, d) if w and h and d + off + w * h // 2 <= len(b) else None)
    return out


def scl4_sheet(b, path, scale=2, maxw=640, bank=0):
    from PIL import Image, ImageDraw
    parts = scl4_parts(b, bank)
    x = y = rh = 0
    pos = []
    for i, im in enumerate(parts):
        if im is None:
            continue
        if x + im.width * scale > maxw:
            x, y, rh = 0, y + rh + 12, 0
        pos.append((i, im, x, y))
        x += im.width * scale + 4
        rh = max(rh, im.height * scale)
    sh = Image.new('RGB', (maxw, y + rh + 12), (70, 70, 90))
    d = ImageDraw.Draw(sh)
    for i, im, x, y in pos:
        sh.paste(im.resize((im.width * scale, im.height * scale), Image.NEAREST).convert('RGB'), (x, y + 10))
        d.text((x, y), str(i), fill=(255, 255, 0))
    sh.save(path)


def scl4_survey():
    """Contact sheets of every SCL4 member of SYSTEM.DAT and CHAR.DAT into build/black-matrix/graphics/scl4/."""
    d = OUT / 'scl4'
    d.mkdir(parents=True, exist_ok=True)
    for name in ('SYSTEM.DAT', 'CHAR.DAT'):
        a = archive(name)
        for mi, (o, n) in enumerate(members(a)):
            if a[o:o + 4] == b'SCL4':
                scl4_sheet(a[o:o + n], d / f'{name[:-4]}_{mi}.png', scale=3 if name == 'SYSTEM.DAT' else 2)


# ---------------------------------------------------------------------------------------------------------
# MAP.DAT text cards (SCR members 690-693 time-skip cards, 719-728 chapter-end cards): feasibility prototypes.
# Tile 0 = solid background, tile 1 = all-zero (transparent) tile; the cell area has exactly (unique tiles + 0)
# capacity, so an English card must not need more unique 8x8 tiles than the Japanese one.
# ---------------------------------------------------------------------------------------------------------
CARD_FONT = '/System/Library/Fonts/Supplemental/Georgia Bold.ttf'


def scr_english(buf, bg, items, sizes=(22, 20, 18, 16, 15, 14, 13, 12, 11, 10)):
    """items: [(erase_box (x0,y0,x1,y1), text_x, text_y, text, align)]; returns (new member bytes, size, tiles used, cap)."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    names, cells, secs, img = decode_scr_indexed(buf)
    cap = len(cells) // 64
    used = sorted({int(v) for v in np.unique(img)} - {bg})
    pal = buf[secs[2][0] + 16:secs[2][0] + secs[2][1]]
    grey = {}
    for i in used:
        r, gg, b = bgr555(struct.unpack_from('>H', pal, 2 * i)[0])
        if r == gg == b:
            grey.setdefault(r, i)
    lv = np.array(sorted(grey))
    for size in sizes:
        font = ImageFont.truetype(CARD_FONT, size)
        new = img.copy()
        for box, tx, ty, text, align in items:
            x0, y0, x1, y1 = box
            new[y0:y1 + 1, x0:x1 + 1] = bg
        layer = Image.new('L', (320, 240), 0)
        d = ImageDraw.Draw(layer)
        for box, tx, ty, text, align in items:
            w = d.textlength(text, font=font)
            x = tx if align == 'l' else tx - w if align == 'r' else tx - w / 2
            d.text((x, ty), text, font=font, fill=255)
        arr = np.array(layer)
        ys, xs = np.where(arr > 0)
        for y, x in zip(ys, xs):
            new[y, x] = grey[int(lv[np.abs(lv - arr[y, x] * lv.max() / 255).argmin()])]
        try:
            nb = retile_scr(buf, new)
            assert (decode_scr_indexed(nb)[3] == new).all()
            tiles = len({new[r * 8:r * 8 + 8, c * 8:c * 8 + 8].tobytes() for r in range(30) for c in range(40)})
            return nb, size, tiles, cap, new
        except ValueError:
            continue
    return None


CARDS = {  # member: (bg, [(erase box, x, y, english, align)])  y = PIL text top
    690: (11, [((122, 106, 191, 128), 160, 104, 'Next Day', 'c')]),
    691: (11, [((122, 106, 192, 128), 160, 104, '3 Days Later', 'c')]),
    692: (11, [((73, 106, 240, 128), 160, 104, 'Three Days Later', 'c')]),
    693: (11, [((110, 106, 205, 128), 160, 104, '1 Week Later', 'c')]),
}
CH_TITLES = {719: None, 720: 'Golgotha Prison', 721: 'Temple of the Sun', 722: 'City of Greed', 723: 'Canaan, City of Gluttony',
             724: ['Beyond the Hills of', 'Narcis Tezzeta...'], 725: 'City of Two Equals', 726: 'Noah, Land of Slaves',
             727: 'Soul of Revival', 728: 'Road to the End...'}
for _m, _t in CH_TITLES.items():
    _items = [((16, 20, 100, 41), 16, 18, 'Ch. %d' % (_m - 718) if _m < 728 else 'Final', 'l')]
    for _k, _line in enumerate([] if _t is None else [_t] if isinstance(_t, str) else _t):
        _items.append(((30, 44 + 24 * _k, 278, 65 + 24 * _k), 30, 42 + 24 * _k, '\u201c%s\u201d' % _line if False else _line, 'l'))
    _items.append(((278, 201, 298, 222), 298, 200, 'End', 'r'))
    CARDS[_m] = (17, _items)


def map_cards():
    a = archive('MAP.DAT')
    ms = members(a)
    d = OUT / 'map-cards'
    d.mkdir(parents=True, exist_ok=True)
    for m, (bg, items) in sorted(CARDS.items()):
        o, n = ms[m]
        res = scr_english(a[o:o + n], bg, items)
        if res is None:
            print(m, 'DOES NOT FIT at any size')
            continue
        nb, size, tiles, cap, new = res
        from PIL import Image
        render_scr(nb).crop((0, 0, 320, 240)).save(d / f'MAP_{m}_english.png')
        (d / f'MAP_{m}.bin').write_bytes(nb)
        print(m, 'fits at font', size, 'unique tiles', tiles, '/ cap', cap, 'len', len(nb), '==', n)


# ---------------------------------------------------------------------------------------------------------
# ANP archives (EVENT.DAT, MINIGAME.DAT; also CHAR/SYSTEM ANP use separate SCL4): BE32 'ANP\\0', BE32 version,
# BE32 chunk count, BE32 chunk offsets; chunks are SCL4 / 'ANP\\0' / 'ANI ' blobs. EVENT/MINIGAME chunk 0,3,6,.. are SCL4.
# ---------------------------------------------------------------------------------------------------------
def anp_chunks(b):
    n = struct.unpack_from('>I', b, 8)[0]
    offs = [struct.unpack_from('>I', b, 12 + 4 * i)[0] for i in range(n)]
    return [(o, (offs[i + 1] if i + 1 < n else len(b)) - o) for i, o in enumerate(offs)]


HOME_LABELS = [('\u91e3\u308a', 'FISH'), ('\u7761\u7720', 'SLEEP'), ('\u7551\u4ed5\u4e8b', 'FARMING'), ('\u6599\u7406', 'COOK'),
               ('\u6563\u6b69', 'WALK'), ('\u5730\u56f3', 'MAP'), ('\u307e\u304d\u5272\u308a', 'CHOP WOOD'), ('\u6383\u9664', 'CLEAN'),
               ('\u8aad\u66f8', 'READ'), ('\u8857\u306b\u884c\u304f', 'TO TOWN')]  # box px: 32,40,56,40,40,40,64,40,40,64


# (archive, member, anp chunk or None, [(first part, last part, japanese, english proposal, note)])
SPRITE_TEXT = [
    ('CHAR.DAT', 0, None, [
        (28, 28, '\u30ac\u30fc\u30c9', 'GUARD', 'damage popup; 24x8 box = 6 chars at 4 px pitch (3x5 font)'),
        (29, 29, '\u30df\u30b9!', 'MISS', 'damage popup; 16x8 box = 4 chars only (drop the !)'),
        (30, 30, '\u77f3\u5316', 'STON', 'status popup; 16x8 box = 4 chars; STONE does not fit, alternatives PETR/ROCK'),
        (31, 31, '\u30c8\u30a6\u30b1\u30c4', 'FREEZE', 'status popup (freeze)'),
        (32, 32, '\u30de\u30d2', 'PARA', 'status popup (paralysis); 16x8 box = 4 chars'),
        (33, 33, '\u3069\u304f', 'PSN', 'status popup; 16x8 box = 4 chars; POISON does not fit'),
        (34, 34, '\u30b9\u30c6\u30fc\u30bf\u30b9', 'STATUS', 'status popup'),
        (37, 37, '\u306d\u3080\u308a', 'SLEEP', 'status popup'),
        (56, 56, '\u901a\u5e38', 'NORMAL', 'mode label (normal / latent pair)'),
        (57, 57, '\u6f5c\u5728', 'LATENT', 'mode label'),
        (87, 89, '\u5f85\u6a5f\u578b\u5909\u66f4\u30e2\u30fc\u30c9', 'STANDBY TYPE MODE', 'three states (bright/bright/grey) of the banner shown while editing standby type; screenshot chapter-advance-5 t=1708 shows the placement-change variant'),
        (90, 92, '\u521d\u671f\u4f4d\u7f6e\u5909\u66f4\u30e2\u30fc\u30c9', 'START POSITION MODE', 'three states of the initial-position edit banner'),
        (103, 105, '\u601d\u8003\u4e2d', 'THINKING', 'enemy AI thinking indicator, three states; 40x16 box = 8 chars only with a 3x5 font (4 px pitch)'),
    ]),
    ('CHAR.DAT', 8, None, [
        (14, 21, '\u601d\u8003\u4e2d', 'THINKING', 'red 8-frame glow animation of the same indicator'),
    ]),
    ('SYSTEM.DAT', 8, None, [
        (0, 0, '\u6b7b\u3057\u3066\u5c4d\u62fe\u3046\u3082\u306e\u306a\u3057 (vertical)', 'None shall gather the corpses of the dead (tentative)', 'white card with blue vertical script; purpose unknown, not located on screen')]),
    ('SYSTEM.DAT', 11, None, [
        (7, 7, '\u3058\u3063\u304f\u308a\u3068\u904a\u3073\u305f\u3044\u4eba', 'For a leisurely play-through', 'difficulty description plaque (NORMAL)'),
        (8, 8, '\u3068\u306b\u304b\u304f\u5148\u306b\u9032\u307f\u305f\u3044\u4eba', 'For pushing straight ahead', 'difficulty description plaque (ADVANCED)')]),
    ('SYSTEM.DAT', 17, None, [
        (0, 0, '\u30ed\u30fc\u30c9', 'LOAD', 'save-manager button'),
        (1, 1, '\u30bb\u30fc\u30d6', 'SAVE', 'save-manager button'),
        (2, 2, '\u672c\u4f53RAM', 'SYSTEM RAM', 'internal backup RAM label'),
        (3, 3, '\u30ab\u30fc\u30c8\u30ea\u30c3\u30b8RAM', 'CARTRIDGE RAM', 'cartridge RAM label; 104x16 box = 13 chars at 8 px pitch, fits')]),
    ('MINIGAME.DAT', 0, 0, [(3, 4, '\u958b\u59cb / \u8aac\u660e', 'BEGIN / HELP', 'START: begin / explanation prompt; also in member 3 chunk 0, member 9 chunk 0')]),
    ('MINIGAME.DAT', 3, 0, [(3, 4, '\u958b\u59cb / \u8aac\u660e', 'BEGIN / HELP', 'duplicate of member 0 chunk 0 text')]),
    ('MINIGAME.DAT', 9, 0, [(3, 4, '\u958b\u59cb / \u8aac\u660e', 'BEGIN / HELP', 'duplicate')]),
    ('MINIGAME.DAT', 6, 8, [
        (0, 0, ':\u6570\u5024\u9078\u629e', ':SELECT NO.', 'rat-count minigame prompt; 64x16 box'),
        (1, 1, ':\u6c7a\u5b9a', ':ENTER', 'rat-count minigame prompt')]),
    ('EVENT.DAT', 2, 12, [(base + k, base + k, jp, en, 'home daily-activity menu label, state %d of 3 (parts 0-9, 10-19, 20-29); chunk also in EVENT members 7,12,17,22,27' % st)
                          for st, base in enumerate((0, 10, 20)) for k, (jp, en) in enumerate(HOME_LABELS)] +
     [(31, 33, '\u65e5\u8a18 (3 states)', 'DIARY', 'home menu label, 32 px box')]),
]


def sprite_text_rows(write_png=True):
    import hashlib
    rows = []
    png = OUT / 'text-sprites'
    png.mkdir(parents=True, exist_ok=True)
    for name, mi, ci, groups in SPRITE_TEXT:
        a = archive(name)
        o, n = members(a)[mi]
        b = a[o:o + n]
        base = o
        if ci is not None:
            co, cn = anp_chunks(b)[ci]
            b = b[co:co + cn]
            base = o + co
        pals, ents, d = scl4_parse(b)
        parts = scl4_parts(b)
        for first, last, jp, en, note in groups:
            sizes = sorted({(ents[i][1] >> 8) * 8 for i in range(first, last + 1)})
            hs = sorted({ents[i][1] & 255 for i in range(first, last + 1)})
            for i in range(first, last + 1):
                w, h = (ents[i][1] >> 8) * 8, ents[i][1] & 255
                if write_png and parts[i] is not None:
                    parts[i].save(png / f'{name[:-4]}_{mi}{"" if ci is None else "." + str(ci)}_{i}.png')
            rows.append({
                'file': name, 'member': mi, 'anp_chunk': ci, 'parts': [first, last],
                'archive_member_offset': hex(o), 'scl4_offset_in_archive': hex(base),
                'part_data_offset_in_archive': [hex(base + d + ents[i][0]) for i in range(first, last + 1)][:3] + (['...'] if last - first > 2 else []),
                'format': 'SCL4 4bpp linear part, VDP1 size word %s' % ','.join('%04x' % ents[i][1] for i in range(first, min(last, first + 2) + 1)),
                'size_px': {'w': sizes, 'h': hs},
                'palette': 'bank0 of %d x16 colours: %s' % (len(pals), ' '.join('%04x' % struct.unpack_from('>H', b, 0x20 + 2 * k)[0] for k in range(16))),
                'says': jp, 'english': en, 'note': note,
                'in_place': 'yes: same part box w x h, same 15-colour palette, same part table (only the nibble data of part %d..%d changes)' % (first, last),
            })
    return rows


MAP_TEXT = [  # (member, says, english, kind)
    (690, '\u6b21\u306e\u65e5', 'Next Day', 'card'),
    (691, '\u4e09\u65e5\u5f8c', '3 Days Later', 'card'),
    (692, '\u305d\u308c\u304b\u3089\u4e09\u65e5\u5f8c', 'Three Days Later', 'card'),
    (693, '\u4e00\u9031\u9593\u5f8c', '1 Week Later', 'card'),
    (719, '\u7b2c1\u7ae0 / \u5b8c', 'Ch. 1 / End', 'card'),
    (720, '\u7b2c2\u7ae0\u300c\u30b4\u30eb\u30b4\u30c0\u306e\u7262\u7344\u300d / \u5b8c', 'Ch. 2 Golgotha Prison / End', 'card'),
    (721, '\u7b2c3\u7ae0\u300c\u592a\u967d\u306e\u795e\u6bbf\u300d / \u5b8c', 'Ch. 3 Temple of the Sun / End', 'card'),
    (722, '\u7b2c4\u7ae0\u300c\u5f37\u6b32\u306e\u8857\u300d / \u5b8c', 'Ch. 4 City of Greed / End', 'card'),
    (723, '\u7b2c5\u7ae0\u300c\u66b4\u98df\u306e\u8857\u30ab\u30ca\u30f3\u300d / \u5b8c', 'Ch. 5 Canaan, City of Gluttony / End', 'card'),
    (724, '\u7b2c6\u7ae0\u300c\u30ca\u30eb\u30b7\u30b9\u30fb\u30c6\u30fc\u30bc\u30c3\u30bf\u306e\u4e18\u3092\u8d8a\u3048\u3066\u30fb\u30fb\u30fb\u300d / \u5b8c', 'Ch. 6 Beyond the Hills of Narcis Tezzeta... / End (name romanisation tentative)', 'card'),
    (725, '\u7b2c7\u7ae0\u300c\u4e8c\u3064\u306e\u5e73\u7b49\u306e\u8857\u300d / \u5b8c', 'Ch. 7 City of Two Equals / End', 'card'),
    (726, '\u7b2c8\u7ae0\u300c\u5974\u96b7\u306e\u5730\u30fb\u30ce\u30a2\u300d / \u5b8c', 'Ch. 8 Noah, Land of Slaves / End', 'card'),
    (727, '\u7b2c9\u7ae0\u300c\u5fa9\u6d3b\u306e\u9b42\u300d / \u5b8c', 'Ch. 9 Soul of Revival / End', 'card'),
    (728, '\u7d42\u7ae0\u300c\u7d42\u672b\u3078\u306e\u5c0e\u304d\u30fb\u30fb\u30fb\u300d / \u5b8c', 'Final Chapter: Road to the End... / End', 'card'),
    (689, '\u30b2\u30fc\u30e0\u30b7\u30e7\u30fc\u30d0\u30fc\u30b8\u30e7\u30f3\u306f\u3053\u308c\u3067\u7d42\u4e86\u3067\u3059\u3002/ \u672c\u4f5c\u306f\u30d1\u30ef\u30fc\u30a2\u30c3\u30d7\u3057\u3066\u8fd1\u65e5\u767a\u58f2\u4e88\u5b9a\uff01\uff01 \u3054\u671f\u5f85\u4e0b\u3055\u3044\uff01\uff01', 'The Game Show version ends here. / This title will be powered up and released soon!! Please look forward to it!!', 'illustration'),
    (695, '\u307e\u304d\u5272\u308a\u3000\u64cd\u4f5c\u8aac\u660e (+ 5 callouts, 2 numbered rules)', 'Wood Chopping: Controls', 'help page'),
    (701, '\u91e3\u308a\u30b2\u30fc\u30e0\u64cd\u4f5c\u8aac\u660e (+ callouts, 2 rules)', 'Fishing Game: Controls', 'help page'),
    (707, '\u30cd\u30ba\u30df\u6570\u5f53\u3066\u30b2\u30fc\u30e0\u64cd\u4f5c\u8aac\u660e (+ callouts, caption)', 'Rat Counting Game: Controls', 'help page'),
    (713, '\u30e2\u30b0\u30e9\u53e9\u304d\u3000\u64cd\u4f5c\u8aac\u660e (+ callouts, 2 paragraphs)', 'Whack-a-Mole: Controls', 'help page'),
]


def update_inventory():
    import json
    p = Path(__file__).with_name('graphic-text-inventory.json')
    inv = json.loads(p.read_text())
    inv['formats']['SCL4'] = ('decoded: 0x40-byte-class header; BE16 palette-block count @0x18, BE16 colours per block @0x1c (16, or 32 = two banks); palette(s) from 0x20 '
                              '(extra blocks have a 4-byte tag); BE16 part count N; N+1 entries {BE16 0, BE32 data offset, BE16 VDP1 size word (w/8<<8|h)}, last = terminator; '
                              'pixel data 2 bytes after the table; each part is w x h linear 4bpp rows, high nibble first, colour 0 transparent. '
                              'Placement/animation of parts is in ANP/ANI (not decoded) so position and part-to-frame mapping stay untouched when only nibbles change')
    inv['formats']['ANP'] = ('BE32 magic, BE32 version, BE32 chunk count, BE32 chunk offsets. EVENT.DAT / MINIGAME.DAT members are ANP archives whose chunks 0,3,6,.. are embedded SCL4 and the following chunks ANP/ANI '
                             'animation data. CHAR.DAT/SYSTEM.DAT ANP members hold ANI chunks only and pair with the preceding standalone SCL4 member.')
    inv['formats']['PAC'] = "FACE.DAT: BE32 'PAC ', BE32 2, BE32 count, then (offset, id) pairs from 0x10; each element is an SCL4 (flags 0x118000c8) with one 48x56 4bpp portrait. 210 packs, 1352 portraits, no text"
    inv['formats']['MAP.DAT'] = 'groups of MHD/CLA/CSP/SCL4 (isometric occlusion silhouettes, one colour, no text) + 196 SCR members (backgrounds; members 674-731 are UI/text screens)'
    inv['survey_results'] = {
        'CHAR.DAT SCL4 (273 members, rendered)': 'only members 0 and 8 contain Japanese sprites (see sprite_text). PLAYER TURN banner = member 0 parts 93-102 (letters P L A Y E R U N T, ENGLISH already), LEADER letters parts 106-120 English, Lv/Hp/Bp/digits/UP/DOWN English, member 80 summon names romanised, runic glyphs in spell circles (members 580-604) are decorative, remaining members are character/enemy/effect sprites',
        'battle command menu (idou/dougu/joutai/taiki...) and placement-end prompt': 'NOT sprites: drawn with the message font (screenshots chapter-advance-5 t=1708,1718,1723); translation belongs to the executable/font-string work, not this survey',
        'SYSTEM.DAT': 'SCL4 26 (options), 13/14 (MONEY/PRICE/TOTAL BP, stat labels, digits) English; 34 = master name plates Dominna/Pulicca/Courreges/Michette/Plagh/Zero in yellow script, already Latin; members 6,7,15,20,35 no text. The name-entry typed-name plate seen in full-v5-name6 is font text. The kana grid is also drawn with the message font, not a SCR/SCL4 image (no kana art found in SYSTEM/CHAR/EVENT/MAP SCL4 or SCR)',
        'EVENT.DAT': '149 ANP members, 1962 SCL4 chunks (299 unique, all rendered): only chunk 12 of members 2,7,12,17,22,27 has text (home activity menu)',
        'MINIGAME.DAT': '10 ANP members, 48 SCL4 chunks (41 unique, rendered): START/keyboard prompts Japanese, READY / TIME UP / GO / Nice / Miss / MAX / HiT are English',
        'FACE.DAT': '1352 portraits, no text',
        'MAP.DAT': 'see map_images',
        'runtime mapping': '2 restores of chapter-advance-4 (to 1713 s and 1714 s) dumped VDP1 (build/black-matrix/checkpoint-runner/gfx-dump1,2/vdp1.bin). The captured command table held only 19 normal sprites (8x8..32x32 font-like glyphs at 0x10a00..0x13520, none byte-identical to any SCL4 part) so on-screen to source mapping by data match FAILED; PLAYER TURN banner is not in that command list (timing mismatch with the original shot). Text-sprite identification above is by rendering, not by runtime trace',
    }
    inv['sprite_text'] = sprite_text_rows()
    a = archive('MAP.DAT')
    ms = members(a)
    rows = []
    for m, jp, en, kind in MAP_TEXT:
        o, n = ms[m]
        b = a[o:o + n]
        secs = parse_scr(b)
        names, cells, _, img = decode_scr_indexed(b)
        used_end = secs[3][0] + secs[3][1]
        row = {'file': 'MAP.DAT', 'member': m, 'archive_member_offset': hex(o), 'size': n, 'format': 'SCR 8bpp, 40x30 visible, 64x64 BE16 name map, %d cells' % (len(cells) // 64),
               'says': jp, 'english': en, 'kind': kind, 'cell_capacity': len(cells) // 64, 'member_slack_bytes': n - used_end}
        if m in CARDS:
            res = scr_english(b, CARDS[m][0], CARDS[m][1])
            row['in_place'] = ('yes, prototype retiled into same-size member: unique tiles %d / capacity %d (font %d, Georgia Bold, preview in build/black-matrix/graphics/map-cards/)' % (res[2], res[3], res[1])) if res else 'no at tried sizes'
        else:
            row['in_place'] = 'not prototyped: text overlays art; in-place needs tiles <= capacity (retile_scr) with %d spare bytes in the sector-padded member' % (n - used_end)
        rows.append(row)
    rows.append({'file': 'MAP.DAT', 'member': [675, 676, 677, 678], 'says': 'season icons already English (spring/summer/autumn/winter)', 'in_place': 'n/a'})
    rows.append({'file': 'MAP.DAT', 'member': [688, 729], 'says': 'Limit over / thanks playing, GAME OVER: already English', 'in_place': 'n/a'})
    rows.append({'file': 'MAP.DAT', 'member': 694, 'says': 'parchment world map with tiny location pictograms; labels not legible at 320x240, needs zoom check', 'in_place': 'unknown'})
    rows.append({'file': 'MAP.DAT', 'member': 'many (e.g. 260,265,330,335,490,660,665,674,679,680-687,698-700,704-706,709-712,714-718)',
                 'says': "placeholder 'dummy 2D' (\u30c0\u30df\u30fc 2D) cards, development leftovers, not expected to be shown", 'in_place': 'ignore'})
    inv['map_images'] = rows
    inv['not_decoded_or_not_found'] = [
        'ANP/ANI animation tables (part placement/timing) still undecoded; sprite text boxes above are from part sizes only',
        'which in-game screen draws CHAR 0 popups (GUARD/MISS/status) and mode banners: identified by sprite content, not traced at runtime',
        'SCM/SCS/AND GRAPHIC.DAT 4-member groups and CHAR.DAT SCS/AND (character art packs, byte-RLE) not decoded; 4 groups in CHAR.DAT (members 6-7,10-11,14-15,18-19) and 3 SCR members in CHAR.DAT not rendered',
        'SYSTEM.DAT members 5, 9, 18, 22-24 (headerless raw 4bpp/data) not interpreted',
        'MAP.DAT 694 world map labels, ENDING_B-F / CHAP03-09 / PROLOGUE FMV text',
        'name-entry kana grid and typed-name plate: font text, not graphics (see survey_results)',
    ]
    p.write_text(json.dumps(inv, indent=1, ensure_ascii=False) + '\n')
    print(len(inv['sprite_text']), 'sprite rows,', len(rows), 'map rows written')


if __name__ == '__main__':
    if sys.argv[1:] == ['proto']:
        prototype_system27()
    elif sys.argv[1:] == ['map-cards']:
        map_cards()
    elif sys.argv[1:] == ['inventory']:
        update_inventory()
    elif sys.argv[1:] == ['scl4']:
        scl4_survey()
    else:
        a = archive('GRAPHIC.DAT')
        ms = members(a)
        items = [(i, render_scr(a[o:o + n]).crop((0, 0, 320, 240))) for i, (o, n) in enumerate(ms)
                 if a[o:o + 15] == b'SEGA SATURN SCR']
        for k in range(0, len(items), 48):
            contact_sheet(items[k:k + 48], OUT / f'graphic-scr-{k // 48}.png', cols=8, thumb=(160, 120))
