"""Build English WB_01..14 s1 banners.

usage: python3 -I make_banners.py ORIG_DIR OUT_DIR [--font PATH] [--size N]
ORIG_DIR holds the extracted disc files (WB_nn.PAC). Writes WB_nn_s1.bin and
review_WB.png into OUT_DIR. Original banner data is read only.
"""
import argparse
import sys
from pathlib import Path

from PIL import Image, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import wachgfx  # noqa: E402
import wachpac  # noqa: E402

NAMES = ["Art of Noise", "Dragon Ash", "Foggy City", "Moon Flowers", "Color City",
         "Juam Village", "Blue City", "Heavy D", "Smoke City", "Imperial City",
         "Wandering Tower", "Woodsman Forest", "Violent City", "Inspiral Carpets"]
BOX = (2, 6, 206, 26)          # lettering area (old text spans rows 10..21)
FILL_RAMP = [223, 217, 212, 205, 199, 193, 187, 181, 175, 169]  # greys, lum 255 -> ~160
OUTLINE = 9                    # dark grey, lum 8
DEFAULT_FONT = '/System/Library/Fonts/Supplemental/Georgia Bold.ttf'


def build(orig, out, font=DEFAULT_FONT, size=15):
    out.mkdir(parents=True, exist_ok=True)
    sheet = Image.new('RGB', (208, 64 * 14))
    for n in range(1, 15):
        data = wachpac.unpack_ex((orig / ('WB_%02d.PAC' % n)).read_bytes())[1][1]
        img, meta = wachgfx.decode_img8(data)
        sz = size
        while True:  # fit within the plate with a 3 px margin
            l, _, r, _ = ImageFont.truetype(font, sz).getbbox(NAMES[n - 1])
            if r - l <= 198 or sz <= 9:
                break
            sz -= 1
        new = wachgfx.draw_label(meta['indices'], meta['palette'], NAMES[n - 1], BOX, font,
                                 sz, FILL_RAMP, OUTLINE, lum_thresh=140, grow=3, dy=1)
        blob = wachgfx.encode_img8(new, meta)
        assert len(blob) == len(data) and blob[:520] == data[:520]
        (out / ('WB_%02d_s1.bin' % n)).write_bytes(blob)
        sheet.paste(img, (0, 64 * (n - 1)))
        sheet.paste(wachgfx.indexed_to_rgb(new, meta['palette']), (0, 64 * (n - 1) + 32))
        print('WB_%02d %-18s size %d' % (n, NAMES[n - 1], sz))
    sheet.resize((208 * 3, 64 * 14 * 3), Image.NEAREST).save(out / 'review_WB.png')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('orig', type=Path)
    ap.add_argument('out', type=Path)
    ap.add_argument('--font', default=DEFAULT_FONT)
    ap.add_argument('--size', type=int, default=15)
    a = ap.parse_args()
    build(a.orig, a.out, a.font, a.size)
