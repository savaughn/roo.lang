"""Wachenroeder graphics: 8bpp image sections, VDP2 cell scenes, label drawing.

Formats (see games/wachenroeder/gfx/README.md):

* img8 section: BE u16 w, BE u16 h, 4 bytes (00 00 02 08), 256 BE u16 RGB555
  palette, then w*h 8bpp pixels.
* scene: 32-byte header of 8 BE u32 [charOff, pnOff, palOff, charSize, pnSize,
  palSize, flags, 0x10000], 16x16 cells stored as four 8x8 sub-cells
  (TL, TR, BL, BR), a 32x32 BE u16 name table and a 256 BE u16 palette.
  flags bit 4 (0x10) = 8bpp, else 4bpp.

Colours are Saturn RGB555: bit0-4 R, bit5-9 G, bit10-14 B.
"""
import struct
import numpy as np
from PIL import Image, ImageDraw, ImageFont


# --------------------------------------------------------------------------
# colour helpers
# --------------------------------------------------------------------------

def rgb555_to_rgb(v):
    r, g, b = v & 31, (v >> 5) & 31, (v >> 10) & 31
    return (r * 255 // 31, g * 255 // 31, b * 255 // 31)


def parse_palette(data, off, n=256):
    vals = struct.unpack_from('>%dH' % n, data, off)
    return [rgb555_to_rgb(v) for v in vals]


def _flat_palette(pal):
    flat = []
    for c in pal:
        flat.extend(c)
    return flat + [0] * (768 - len(flat))


# --------------------------------------------------------------------------
# 8bpp image sections
# --------------------------------------------------------------------------

def decode_img8(data):
    """Return (RGB PIL image, meta). meta['indices'] is an (h, w) uint8 array."""
    w, h = struct.unpack_from('>HH', data, 0)
    if len(data) != 8 + 512 + w * h:
        raise ValueError('img8 length %d does not match %dx%d' % (len(data), w, h))
    pal = parse_palette(data, 8)
    idx = np.frombuffer(data, dtype=np.uint8, count=w * h, offset=520).reshape(h, w).copy()
    meta = {'w': w, 'h': h, 'header': bytes(data[:8]), 'palette_raw': bytes(data[8:520]),
            'palette': pal, 'indices': idx}
    return indexed_to_rgb(idx, pal), meta


def encode_img8(indices, meta):
    """Header and palette are copied verbatim from meta."""
    idx = np.asarray(indices, dtype=np.uint8)
    if idx.shape != (meta['h'], meta['w']):
        raise ValueError('shape %r != %r' % (idx.shape, (meta['h'], meta['w'])))
    return meta['header'] + meta['palette_raw'] + idx.tobytes()


def indexed_to_rgb(idx, pal):
    lut = np.array(pal, dtype=np.uint8)
    return Image.fromarray(lut[np.asarray(idx)], 'RGB')


# --------------------------------------------------------------------------
# VDP2 cell scenes
# --------------------------------------------------------------------------

def _char_layout(bpp):
    # (bytes per 16x16 char, bytes per 8x8 subcell)
    return (128, 32) if bpp == 4 else (256, 64)


def _decode_cell(raw, bpp):
    """raw: bytes of one 16x16 char -> (16,16) uint8 indices."""
    out = np.zeros((16, 16), np.uint8)
    sub = len(raw) // 4
    for s, (sy, sx) in enumerate(((0, 0), (0, 8), (8, 0), (8, 8))):
        b = np.frombuffer(raw[s * sub:(s + 1) * sub], dtype=np.uint8)
        if bpp == 4:
            px = np.empty(64, np.uint8)
            px[0::2] = b >> 4
            px[1::2] = b & 15
        else:
            px = b
        out[sy:sy + 8, sx:sx + 8] = px.reshape(8, 8)
    return out


def _encode_cell(cell, bpp):
    parts = []
    for sy, sx in ((0, 0), (0, 8), (8, 0), (8, 8)):
        px = cell[sy:sy + 8, sx:sx + 8].reshape(64)
        if bpp == 4:
            parts.append(((px[0::2] << 4) | px[1::2]).astype(np.uint8).tobytes())
        else:
            parts.append(px.astype(np.uint8).tobytes())
    return b''.join(parts)


def decode_scene(data, visible=True):
    """Return (RGB image, meta).

    The image is the 320x224 visible part (20x14 cells) when visible is true,
    else the whole 512x512 plane. meta holds everything needed to re-encode.
    """
    hdr = struct.unpack_from('>8I', data, 0)
    char_off, pn_off, pal_off, char_size, pn_size, pal_size, flags, _ = hdr
    bpp = 8 if flags & 0x10 else 4
    pn = list(struct.unpack_from('>1024H', data, pn_off))
    pal = parse_palette(data, pal_off)
    cbytes, _ = _char_layout(bpp)
    plane = np.zeros((512, 512), np.uint8)
    bank = np.zeros((32, 32), np.uint8)
    for i, e in enumerate(pn):
        cy, cx = divmod(i, 32)
        cn = e & 0x3FF
        off = char_off + cn * 128
        raw = data[off:off + cbytes]
        if len(raw) < cbytes:
            raw = raw + bytes(cbytes - len(raw))
        cell = _decode_cell(raw, bpp)
        if e & 0x400:
            cell = cell[:, ::-1]
        if e & 0x800:
            cell = cell[::-1, :]
        plane[cy * 16:cy * 16 + 16, cx * 16:cx * 16 + 16] = cell
        bank[cy, cx] = e >> 12
    absolute = plane.astype(np.int32)
    if bpp == 4:
        absolute = absolute + np.kron(bank.astype(np.int32), np.ones((16, 16), np.int32)) * 16
    meta = {'raw': bytes(data), 'header': hdr, 'bpp': bpp, 'pn': pn, 'palette': pal,
            'indices': plane, 'banks': bank, 'abs': absolute.astype(np.uint8),
            'chars': bytes(data[char_off:char_off + char_size])}
    if bpp == 4:
        rgb = np.zeros((512, 512, 3), np.uint8)
        lut = np.array(pal, np.uint8)
        full = plane.astype(np.int32) + np.kron(bank.astype(np.int32), np.ones((16, 16), np.int32)) * 16
        rgb = lut[full & 255]
        img = Image.fromarray(rgb, 'RGB')
    else:
        img = indexed_to_rgb(plane, pal)
    if visible:
        img = img.crop((0, 0, 320, 224))
    return img, meta


def encode_scene(meta, pn=None, chars=None, palette_raw=None):
    """Rebuild scene bytes from meta (optionally with replaced name table,
    char block (bytes of the same size) or raw palette (512 bytes)).
    Unchanged inputs give the original bytes exactly."""
    char_off, pn_off, pal_off, char_size = meta['header'][:4]
    out = bytearray(meta['raw'])
    out[0:32] = struct.pack('>8I', *meta['header'])
    pnv = meta['pn'] if pn is None else pn
    out[pn_off:pn_off + 2048] = struct.pack('>1024H', *pnv)
    if chars is not None:
        if len(chars) != char_size:
            raise ValueError('char block size changed')
        out[char_off:char_off + char_size] = chars
    if palette_raw is not None:
        out[pal_off:pal_off + 512] = palette_raw
    return bytes(out)


# --------------------------------------------------------------------------
# erase + label drawing
# --------------------------------------------------------------------------

def _as_indices(img):
    if isinstance(img, Image.Image):
        return np.array(img.convert('P') if img.mode != 'P' else img, dtype=np.uint8)
    return np.array(img, dtype=np.uint8)


def lettering_mask(idx, pal, box, lum_thresh=170, grow=2):
    """Pixels of the old lettering inside box: bright fill grown by `grow`
    to include the dark outline."""
    x0, y0, x1, y1 = box
    lut = np.array(pal, np.float32)
    lum = lut @ np.array([0.299, 0.587, 0.114], np.float32)
    bright = (lum[idx] >= lum_thresh)
    m = np.zeros(idx.shape, bool)
    m[y0:y1, x0:x1] = bright[y0:y1, x0:x1]
    for _ in range(grow):
        p = np.pad(m, 1)
        m = (p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
             | p[:-2, :-2] | p[:-2, 2:] | p[2:, :-2] | p[2:, 2:])
    full = np.zeros(idx.shape, bool)
    full[y0:y1, x0:x1] = m[y0:y1, x0:x1]
    return full


def inpaint(idx, pal, mask, seed=1):
    """Fill masked pixels from the surrounding background, then snap to the
    existing palette. Pure numpy (no OpenCV).

    Pass 1: onion-peel fill, each new pixel takes the mean of known 8-neighbours
    (a diffusion seed). Pass 2: texture is restored by copying, for each hole
    pixel, the colour of a random unmasked background pixel on the same row
    band whose smooth value is close, which keeps the stone grain instead of a
    flat smear. Final colours are mapped to the nearest palette entry.
    """
    rng = np.random.default_rng(seed)
    lut = np.array(pal, np.float32)
    rgb = lut[idx].copy()
    known = ~mask
    h, w = mask.shape
    smooth = rgb.copy()
    k = known.copy()
    while not k.all():
        p = np.pad(smooth * k[..., None], ((1, 1), (1, 1), (0, 0)))
        pk = np.pad(k.astype(np.float32), 1)
        s = np.zeros_like(smooth)
        c = np.zeros(k.shape, np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy or dx:
                    s += p[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
                    c += pk[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
        new = (~k) & (c > 0)
        if not new.any():
            break
        smooth[new] = s[new] / c[new][:, None]
        k = k | new
    # diffuse hole interior a few iterations for a smooth base
    for _ in range(40):
        p = np.pad(smooth, ((1, 1), (1, 1), (0, 0)), mode='edge')
        avg = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) / 4
        smooth[mask] = avg[mask]
    # texture: sample residuals (pixel - local mean) from known pixels nearby
    ys, xs = np.nonzero(mask)
    out = smooth.copy()
    kn_y, kn_x = np.nonzero(known)
    if len(ys):
        # residual of known pixels vs a 3x3 box mean of known data
        resid = np.zeros_like(rgb)
        p = np.pad(rgb, ((1, 1), (1, 1), (0, 0)), mode='edge')
        box = sum(p[1 + dy:1 + dy + h, 1 + dx:1 + dx + w] for dy in (-1, 0, 1) for dx in (-1, 0, 1)) / 9
        resid = rgb - box
        for y, x in zip(ys, xs):
            # candidate donors: known pixels within 12 px horizontally and same rows +-2
            xa, xb = max(0, x - 14), min(w, x + 15)
            ya, yb = max(0, y - 3), min(h, y + 4)
            sub = known[ya:yb, xa:xb]
            cy, cx = np.nonzero(sub)
            if len(cy) == 0:
                continue
            j = rng.integers(len(cy))
            out[y, x] = smooth[y, x] + resid[ya + cy[j], xa + cx[j]]
    # snap to palette
    res = idx.copy()
    d = ((out[ys, xs][:, None, :] - lut[None, :, :]) ** 2).sum(-1)
    res[ys, xs] = d.argmin(1).astype(np.uint8)
    return res


def scene_indexed(meta, visible=True):
    """Absolute palette indices (bank*16 + index for 4bpp) of the plane.
    Returns a copy; 320x224 visible part by default."""
    a = meta['abs'].copy()
    return a[:224, :320].copy() if visible else a


def render_indexed(idx, pal, meta=None, transparent0=False):
    """RGB image of an absolute-index array. With transparent0 (4bpp scenes),
    index 0 of every bank is drawn as palette[0] (the VDP2 transparent dot)."""
    idx = np.asarray(idx)
    if transparent0:
        idx = np.where((idx & 15) == 0, 0, idx)
    return indexed_to_rgb(idx, pal)


# --------------------------------------------------------------------------
# scene editing: re-cut an edited indexed plane into cells within the size limit
# --------------------------------------------------------------------------

class SceneFitError(ValueError):
    """The edit needs more character slots than the original scene has."""

    def __init__(self, needed, free):
        super().__init__('needs %d new chars, %d slots free' % (needed, free))
        self.needed, self.free = needed, free


def _flips(cell):
    return ((0, cell), (1, cell[:, ::-1]), (2, cell[::-1, :]), (3, cell[::-1, ::-1]))


def _quantize_cell(cell_abs, pal, bank0, bpp):
    """Return (bank, cell indices 0..15 or 0..255). 4bpp: index 0 of any bank is
    transparent; other pixels map to the nearest colour of the chosen bank;
    the original bank wins ties."""
    if bpp == 8:
        return bank0, cell_abs.astype(np.uint8)
    lut = np.array(pal, np.float32)
    nz = (cell_abs & 15) != 0
    if not nz.any():
        return bank0, np.zeros((16, 16), np.uint8)
    best = None
    for b in [bank0] + [x for x in range(16) if x != bank0]:
        cols = lut[b * 16 + 1:b * 16 + 16]
        px = lut[cell_abs[nz]]
        d = ((px[:, None, :] - cols[None, :, :]) ** 2).sum(-1)
        cost = d.min(1).sum()
        if best is None or cost < best[0] - 1e-6:
            best = (cost, b, d.argmin(1) + 1)
            if cost == 0:
                break
    _, b, m = best
    out = np.zeros((16, 16), np.uint8)
    out[nz] = m.astype(np.uint8)
    return b, out


def edit_scene(meta, new_plane, text_mask=None, tol=6.0, quiet=True):
    """Re-cut an edited indexed plane into cells and return (bytes, info).

    new_plane: absolute-index array (as scene_indexed gives), top-left aligned
    in the 512x512 plane. Changed cells are quantised (4bpp: one 16-colour bank
    per cell, palette untouched), deduplicated exactly (incl. flips) against
    every original char and each other. For 8bpp scenes a changed cell that
    holds no lettering (text_mask) may reuse a visually equal existing char
    (4x4 block means within tol per channel). Remaining unique cells take
    char slots that are no longer referenced. The char block never grows:
    SceneFitError is raised if the slots do not suffice.
    """
    bpp = meta['bpp']
    char_off, pn_off, pal_off, char_size = meta['header'][:4]
    cbytes, _ = _char_layout(bpp)
    unit = cbytes // 128
    nslots = char_size // cbytes
    pal = meta['palette']
    lut = np.array(pal, np.float32)
    old = meta['abs']
    new = old.copy()
    H, W = new_plane.shape
    new[:H, :W] = new_plane
    tm = np.zeros((512, 512), bool)
    if text_mask is not None:
        tm[:text_mask.shape[0], :text_mask.shape[1]] = text_mask
    chars = [_decode_cell(meta['chars'][s * cbytes:(s + 1) * cbytes], bpp) for s in range(nslots)]
    pn = list(meta['pn'])
    changed = {}
    for cy in range(32):
        for cx in range(32):
            sl = (slice(cy * 16, cy * 16 + 16), slice(cx * 16, cx * 16 + 16))
            if (new[sl] != old[sl]).any():
                changed[(cy, cx)] = sl
    stable_refs = set()
    for i, e in enumerate(pn):
        if (i // 32, i % 32) not in changed:
            stable_refs.add((e & 0x3FF) // unit)
    # exact lookup over all original chars (displayed form -> slot, flip)
    exact = {}
    for s in range(nslots):
        for f, arr in _flips(chars[s]):
            exact.setdefault(arr.tobytes(), (s, f))
    donors = []
    if bpp == 8 and tol:
        for s in sorted(stable_refs):
            if s < nslots:
                for f, arr in _flips(chars[s]):
                    rgb = lut[arr].reshape(4, 4, 4, 4, 3).mean(axis=(1, 3))  # 4x4 block means
                    donors.append((s, f, rgb))
    new_contents = {}      # bytes -> (array, [cells])
    assign = {}            # cell -> ('old', slot, flip) | ('new', key)
    bank_of = {}
    lossy = 0
    for (cy, cx), sl in changed.items():
        bank0 = pn[cy * 32 + cx] >> 12
        bank, arr = _quantize_cell(new[sl], pal, bank0, bpp)
        bank_of[(cy, cx)] = bank
        key = arr.tobytes()
        if key in exact:
            s, f = exact[key]
            assign[(cy, cx)] = ('old', s, f)
            continue
        if donors and not tm[sl].any():
            rgb = lut[arr].reshape(4, 4, 4, 4, 3).mean(axis=(1, 3))
            bd = min(((np.abs(d[2] - rgb).max(), d[0], d[1]) for d in donors), key=lambda t: t[0])
            if bd[0] <= tol:
                assign[(cy, cx)] = ('old', bd[1], bd[2])
                lossy += 1
                continue
        hit = None
        for f, a2 in _flips(arr):
            if a2.tobytes() in new_contents:
                hit = (a2.tobytes(), f)
                break
        if hit:
            # displayed(cell) = flip_f(stored) where stored is the earlier content; flips are involutions
            assign[(cy, cx)] = ('new', hit[0], hit[1])
        else:
            new_contents[key] = arr
            assign[(cy, cx)] = ('new', key, 0)
    refs = set(stable_refs)
    for v in assign.values():
        if v[0] == 'old':
            refs.add(v[1])
    free = [s for s in range(nslots) if s not in refs]
    if len(new_contents) > len(free):
        raise SceneFitError(len(new_contents), len(free))
    slot_of = {}
    block = bytearray(meta['raw'][char_off:char_off + char_size])
    for key, s in zip(new_contents, free):
        slot_of[key] = s
        block[s * cbytes:(s + 1) * cbytes] = _encode_cell(new_contents[key], bpp)
    for (cy, cx), v in assign.items():
        if v[0] == 'old':
            _, s, f = v
        else:
            s, f = slot_of[v[1]], v[2]
        pn[cy * 32 + cx] = (bank_of[(cy, cx)] << 12) | (f << 10) | (s * unit)
    out = encode_scene(meta, pn=pn, chars=bytes(block))
    info = {'changed_cells': len(changed), 'new_chars': len(new_contents), 'lossy_cells': lossy,
            'slots': nslots, 'slots_referenced_after': len(refs) + len(new_contents)}
    return out, info


def rerender(data):
    """Decode scene bytes again (convenience for review sheets)."""
    return decode_scene(data)


# --------------------------------------------------------------------------
# erase + label drawing
# --------------------------------------------------------------------------

def _as_indices(img):
    if isinstance(img, Image.Image):
        return np.array(img.convert('P') if img.mode != 'P' else img, dtype=np.uint8)
    return np.array(img, dtype=np.uint8)


def _dilate(m, n=1):
    for _ in range(n):
        p = np.pad(m, 1)
        m = (p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
             | p[:-2, :-2] | p[:-2, 2:] | p[2:, :-2] | p[2:, 2:])
    return m


def lettering_mask(idx, pal, box, lum_thresh=170, grow=2):
    """Pixels of the old lettering inside box: bright fill grown by `grow`
    to include the dark outline."""
    x0, y0, x1, y1 = box
    lut = np.array(pal, np.float32)
    lum = lut @ np.array([0.299, 0.587, 0.114], np.float32)
    bright = (lum[idx] >= lum_thresh)
    m = np.zeros(idx.shape, bool)
    m[y0:y1, x0:x1] = bright[y0:y1, x0:x1]
    m = _dilate(m, grow)
    full = np.zeros(idx.shape, bool)
    full[y0:y1, x0:x1] = m[y0:y1, x0:x1]
    return full


def inpaint(idx, pal, mask, seed=1):
    """Fill masked pixels from the surrounding background, then snap to the
    existing palette. Pure numpy (no OpenCV).

    Onion-peel fill gives each hole pixel the mean of its known neighbours,
    the hole is then smoothed by diffusion, and grain is restored by copying
    the high-frequency residual of a random known pixel from the nearby rows.
    Colours are mapped to the nearest palette entry.
    """
    rng = np.random.default_rng(seed)
    lut = np.array(pal, np.float32)
    rgb = lut[idx].copy()
    known = ~mask
    h, w = mask.shape
    smooth = rgb.copy()
    k = known.copy()
    while not k.all():
        p = np.pad(smooth * k[..., None], ((1, 1), (1, 1), (0, 0)))
        pk = np.pad(k.astype(np.float32), 1)
        s = np.zeros_like(smooth)
        c = np.zeros(k.shape, np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy or dx:
                    s += p[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
                    c += pk[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
        new = (~k) & (c > 0)
        if not new.any():
            break
        smooth[new] = s[new] / c[new][:, None]
        k = k | new
    for _ in range(40):
        p = np.pad(smooth, ((1, 1), (1, 1), (0, 0)), mode='edge')
        avg = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) / 4
        smooth[mask] = avg[mask]
    ys, xs = np.nonzero(mask)
    out = smooth.copy()
    if len(ys):
        p = np.pad(rgb, ((1, 1), (1, 1), (0, 0)), mode='edge')
        box = sum(p[1 + dy:1 + dy + h, 1 + dx:1 + dx + w] for dy in (-1, 0, 1) for dx in (-1, 0, 1)) / 9
        resid = rgb - box
        for y, x in zip(ys, xs):
            xa, xb = max(0, x - 14), min(w, x + 15)
            ya, yb = max(0, y - 3), min(h, y + 4)
            cy, cx = np.nonzero(known[ya:yb, xa:xb])
            if len(cy) == 0:
                continue
            j = rng.integers(len(cy))
            out[y, x] = smooth[y, x] + resid[ya + cy[j], xa + cx[j]]
    res = idx.copy()
    res[ys, xs] = _snap(out[ys, xs], lut)
    return res


def _snap(colors, lut, allowed=None):
    """Nearest palette index for each row of colors (n, 3)."""
    ids = np.arange(len(lut)) if allowed is None else np.asarray(allowed)
    d = ((colors[:, None, :] - lut[ids][None, :, :]) ** 2).sum(-1)
    return ids[d.argmin(1)].astype(np.uint8)


def erase_transparent(idx, meta, box):
    """4bpp scenes: set every pixel in box to index 0 of its cell's own bank
    (the transparent dot), keeping the cell's bank."""
    x0, y0, x1, y1 = box
    out = idx.copy()
    bank = meta['banks']
    for y in range(y0, y1):
        for x in range(x0, x1):
            out[y, x] = bank[y // 16, x // 16] * 16
    return out


def _segments(text, fill_index):
    if isinstance(text, str):
        return [(text, fill_index)]
    return list(text)


def draw_label(base, palette, text, box, font_path, size, fill_index, outline_index,
               lum_thresh=170, grow=2, outline=1, align='center', erase=True, dx=0, dy=0,
               antialias=False, outline_rgb_alpha=1.0, return_mask=False, allowed=None):
    """Erase the old lettering in box (x0, y0, x1, y1) and draw `text`.

    base: 2D uint8 index array; returns a new index array using only existing
    palette indices (and, with return_mask, also the boolean mask of drawn
    glyph+outline pixels). text is a string or a list of (string, fill) pieces
    so that a line can mix colours. A fill is one palette index or a sequence
    used as a top-to-bottom gradient over the glyph rows. outline_index None
    draws no outline. Erasing uses inpaint(); pass erase=False when the area
    was already erased (e.g. erase_transparent for 4bpp scenes).

    antialias: blend glyph coverage with the background and snap to the
    palette (`allowed` restricts the candidate indices) instead of
    thresholding; for 8bpp scenes with smooth backgrounds.
    """
    idx = _as_indices(base)
    lut = np.array(palette, np.float32)
    x0, y0, x1, y1 = box
    if erase:
        mask = lettering_mask(idx, palette, box, lum_thresh, grow)
        idx = inpaint(idx, palette, mask)
    font = ImageFont.truetype(font_path, size)
    segs = _segments(text, fill_index)
    bw, bh = x1 - x0, y1 - y0
    pad = outline + 3
    lw, lh = bw + 2 * pad, bh + 2 * pad
    widths = [font.getlength(t) for t, _ in segs]
    total = sum(widths)
    asc, desc = font.getmetrics()
    l0, t0, r0, b0 = ImageFont.truetype(font_path, size).getbbox(''.join(t for t, _ in segs))
    th = b0 - t0
    sx = pad + ((bw - total) / 2 if align == 'center' else 0) + dx
    sy = pad + (bh - th) // 2 - t0 + dy
    layers = []
    x = sx
    for (t, f), wdt in zip(segs, widths):
        lay = Image.new('L', (lw, lh), 0)
        ImageDraw.Draw(lay).text((x, sy), t, font=font, fill=255)
        layers.append((np.array(lay), f))
        x += wdt
    cov = np.zeros((lh, lw), np.uint8)
    for a, _ in layers:
        cov = np.maximum(cov, a)
    solid = cov >= 128
    if antialias:
        solid_any = cov > 20
    else:
        solid_any = solid
    olay = _dilate(solid_any, outline) if outline_index is not None and outline else solid_any
    out = idx.copy()
    tmask = np.zeros(idx.shape, bool)
    rows = np.nonzero((cov > (20 if antialias else 127)).any(1))[0]
    if len(rows) == 0:
        return (out, tmask) if return_mask else out
    r0_, r1_ = rows.min(), rows.max()

    def fill_for(f, yy):
        if np.isscalar(f):
            return int(f)
        f = list(f)
        return f[min(len(f) - 1, (yy - r0_) * len(f) // (r1_ - r0_ + 1))]

    # owner layer per pixel (strongest coverage)
    stack = np.stack([a for a, _ in layers])
    owner = stack.argmax(0)
    ys, xs = np.nonzero(olay)
    for yy, xx in zip(ys, xs):
        Y, X = y0 - pad + yy, x0 - pad + xx
        if not (0 <= Y < out.shape[0] and 0 <= X < out.shape[1]):
            continue
        a = cov[yy, xx] / 255.0
        f = fill_for(layers[owner[yy, xx]][1], yy)
        if antialias:
            res = lut[out[Y, X]]
            if outline_index is not None and outline:
                res = res * (1 - outline_rgb_alpha) + lut[outline_index] * outline_rgb_alpha
            if a > 0:
                res = res * (1 - a) + lut[f] * a
            out[Y, X] = _snap(res[None, :], lut, allowed)[0]
        else:
            out[Y, X] = f if solid[yy, xx] else outline_index
        tmask[Y, X] = True
    return (out, tmask) if return_mask else out


# --------------------------------------------------------------------------
# sprite sheets (MEM01.PAC s1 / MM01.PS s1): raw nested PAC of three BPE streams
# [0] pixel pool, [1] sprite table (n x 8 B: BE u16 w, h, vram addr/8, size word), [2] palette
# --------------------------------------------------------------------------

def parse_sprite_sheet(sec):
    import wachpac
    first = struct.unpack_from('>I', sec)[0]
    n = first // 4
    offs = list(struct.unpack_from('>%dI' % n, sec)) + [len(sec)]
    slots = [bytes(sec[a:b]) for a, b in zip(offs, offs[1:])]
    dec = [wachpac.decode_stream_ex(s)[0] for s in slots]
    pool, tab, pal = dec
    ents = [struct.unpack_from('>4H', tab, i * 8) for i in range(len(tab) // 8)]
    return {'raw': bytes(sec), 'offs': offs, 'slots': slots, 'pool': bytearray(pool), 'table': tab,
            'palette_raw': pal, 'entries': ents}


def sprite_location(sheet, i):
    """(pool offset, w, h, bpp) of sprite i (8bpp when the span to the next
    sprite holds w*h bytes, else 4bpp)."""
    ents = sheet['entries']
    w, h, a, _ = ents[i]
    off = (a - 0x6000) * 8
    nxt = (ents[i + 1][2] - 0x6000) * 8 if i + 1 < len(ents) else len(sheet['pool'])
    bpp = 8 if nxt - off >= w * h else 4
    return off, w, h, bpp


def get_sprite(sheet, i):
    off, w, h, bpp = sprite_location(sheet, i)
    raw = bytes(sheet['pool'][off:off + (w * h if bpp == 8 else w * h // 2)])
    if bpp == 8:
        px = np.frombuffer(raw, np.uint8).copy()
    else:
        b = np.frombuffer(raw, np.uint8)
        px = np.empty(len(b) * 2, np.uint8)
        px[0::2] = b >> 4
        px[1::2] = b & 15
    return px.reshape(h, w)


def put_sprite(sheet, i, px):
    off, w, h, bpp = sprite_location(sheet, i)
    px = np.asarray(px, np.uint8).reshape(h, w)
    if bpp == 8:
        raw = px.tobytes()
    else:
        f = px.reshape(-1)
        raw = ((f[0::2] << 4) | f[1::2]).astype(np.uint8).tobytes()
    sheet['pool'][off:off + len(raw)] = raw


def rebuild_sprite_sheet(sheet):
    """Re-encode only the pixel pool stream into its original slot (zero padded
    after the stream; header N is the true stream length). Table and palette
    slots and the nested offset table stay byte-identical. Raises ValueError
    if the new stream does not fit the slot. Returns (bytes, info)."""
    import wachpac
    slot = len(sheet['slots'][0])
    best = None
    for bs in range(2048, 20000, 256):
        for th in (2, 3, 4):
            try:
                e = wachpac.encode_stream(bytes(sheet['pool']), block_size=bs, threshold=th)
            except Exception:
                continue
            if best is None or len(e) < len(best[0]):
                best = (e, bs, th)
            if len(e) == slot:
                best = (e, bs, th)
                break
        else:
            continue
        break
    e, bs, th = best
    if len(e) > slot:
        raise ValueError('pool stream %d B does not fit its %d B slot' % (len(e), slot))
    assert wachpac.decode_stream_ex(e)[0] == bytes(sheet['pool'])
    new0 = e + bytes(slot - len(e))
    d = bytearray(sheet['raw'])
    a = sheet['offs'][0]
    d[a:a + slot] = new0
    return bytes(d), {'stream_len': len(e), 'slot': slot, 'padding': slot - len(e), 'block': bs, 'threshold': th}
