"""Build English VDP2 scene sections: SENG00 s1, RAND00..30 s0/s1, OP_02, INTR_00..09.

usage: python3 -I make_scenes.py ORIG_DIR OUT_DIR [family ...]
families: SENG RAND0 RAND1 OP INTR (default all). Writes <FILE>_s<N>.bin (decoded
section bytes, same length as the original; .PS files use s0), review sheets
and scenes_report.json into OUT_DIR. Original data is only read.
"""
import json
import os
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import wachgfx as G  # noqa: E402
import wachpac  # noqa: E402

FD = '/System/Library/Fonts/Supplemental/'
UI = FD + 'Trebuchet MS Bold.ttf'
SERIF_B = FD + 'Georgia Bold.ttf'
SERIF = FD + 'Times New Roman.ttf'

# ---------------------------------------------------------------- text tables
RAND_TITLES = {  # file number -> (JP reading, English title)
    0: ('小道', 'Path'), 1: ('裏路地', 'Back Alley'), 2: ('ドラゴンアシュー', 'Dragon Ash'),
    3: ('ドラゴンアシュー', 'Dragon Ash'), 4: ('処刑場', 'Execution Grounds'),
    5: ('地下水道', 'Underground Waterway'), 6: ('ムーンフラワーズ', 'Moon Flowers'),
    7: ('ジュアム村広場', 'Juam Village Square'), 8: ('採掘場', 'Mine'), 9: ('操車場', 'Rail Yard'),
    10: ('プラットホーム', 'Platform'), 12: ('裁きの塔', 'Tower of Judgment'),
    13: ('城　門', 'Castle Gate'), 14: ('杜人の隠れ里', "Woodsmen's Hideout"),
    15: ('レオーメ宮', 'Leome Palace'), 16: ('制御室', 'Control Room'),
    17: ('砂漠・GG入りロ', 'Desert / GG Entrance'), 18: ('GG・塔内部', 'GG Tower Interior'),
    19: ('GG・塔内部', 'GG Tower Interior'), 20: ('地下水道', 'Underground Waterway'),
    21: ('重水処理施設', 'Heavy Water Plant'), 22: ('レオーメ救出', 'Rescue Leome'),
    23: ('制御室', 'Control Room'), 24: ('飛行船ハンガー', 'Airship Hangar'),
    25: ('列車砲内部', 'Train Cannon Interior'), 26: ('列車砲内部', 'Train Cannon Interior'),
    27: ('城　門', 'Castle Gate'), 28: ('宮殿内部', 'Palace Interior'), 29: ('ラボ', 'Lab'),
    30: ('ヴラド', 'Vlad')}

ALL = ['Defeat [all enemies]']
LUC = ['[Lucian] is killed']
RAND_COND = {  # file -> (JP win lines, win lines, JP lose lines, lose lines); [..] = orange
    'all': ('敵を全滅せよ', ALL, 'ルシアンの死亡', LUC),
    1: ('アート・オブ・ノイズ / から脱出せよ', ['Escape from', '[Art of Noise]'], None, LUC),
    2: ('虜囚を救出せよ', ['Rescue the [prisoners]'], None, LUC),
    3: ('盗賊団の猛攻を / 耐えぬけ', ["Withstand the [thieves']", 'fierce assault'], None, LUC),
    4: ('ターン内に / スラップを倒せ', ['Within the turn limit,', 'defeat [Slapp]'],
        '全ての杜人の死亡 / ルシアンの死亡', ['All [woodsmen] are killed', '[Lucian] is killed']),
    5: ('地下水道から / 脱出せよ', ['Escape from the', '[Underground Waterway]'], None, LUC),
    8: ('採掘場から / 脱出せよ', ['Escape from the', '[Mine]'], None, LUC),
    9: ('ターン内に列車 / に乗れ', ['Board the [train]', 'within the turn limit'],
        '規定ターンオーバー / ルシアンの死亡', ['Turn limit exceeded', '[Lucian] is killed']),
    12: ('デュレンを救出せよ', ['Rescue [Durrenmatt]'], None, LUC),
    13: ('城門を突破せよ', ['Break through the [gate]'], None, LUC),
    16: ('オレンジを守り / 敵を全滅せよ', ['Protect [Orange] and', 'defeat [all enemies]'],
         'オレンジの死亡 / ルシアンの死亡', ['[Orange] is killed', '[Lucian] is killed']),
    18: ('最上階をめざし / 虜囚を救出せよ', ['Reach the top floor and', 'rescue the [prisoners]'], None, LUC),
    19: ('国王、キャロルを / 救出せよ', ['Rescue [the King]', 'and [Carrol]'], None, LUC),
    20: ('重水処理施設へ / 進入せよ', ['Enter the [Heavy Water]', '[Treatment Facility]'], None, LUC),
    21: ('重水処理施設を / 破壊せよ', ['Destroy the [Heavy Water]', '[Treatment Facility]'],
         'オレンジの死亡 / ルシアンの死亡', ['[Orange] is killed', '[Lucian] is killed']),
    22: ('レオーメを救出せよ', ['Rescue [Leome]'], None, LUC),
    24: ('飛行艇に乗船せよ', ['Board the [airship]'], None, LUC),
    25: ('先頭車両に到達し / ヘルダーを倒せ', ['Reach the lead car and', 'defeat [Holder]'], None, LUC),
    26: ('ヘルダーを倒せ', ['Defeat [Holder]'], None, LUC),
    29: ('ヴラドを倒せ', ['Defeat [Vlad]'], None, LUC),
    30: ('ヴラドを倒せ', ['Defeat [Vlad]'], None, LUC),
}
INTR = [('面影', 'Remnants'), ('盗賊', 'Thieves'), ('逃走', 'Escape'), ('故郷', 'Hometown'),
        ('虚塔', 'Hollow Tower'), ('狂貴', 'Mad Noble'), ('散華', 'Fallen Petals'),
        ('残光', 'Afterglow'), ('仲間', 'Comrades'), ('残光', 'Afterglow')]


def pieces(line, white, orange):
    """'a [b] c' -> [(a, white), (b, orange), (c, white)]"""
    out = []
    for i, part in enumerate(re.split(r'\[|\]', line)):
        if part:
            out.append((part, orange if i % 2 else white))
    return out


# ---------------------------------------------------------------- helpers
def load_pac(orig, name, sec):
    return wachpac.unpack_ex((orig / (name + '.PAC')).read_bytes())[sec][1]


def load_ps(orig, name):
    return wachpac.decode_stream_ex((orig / (name + '.PS')).read_bytes())[0]


def best_fit(meta, attempts):
    """attempts: iterable of (label, plane, mask). First attempt group... returns
    the fitting attempt (in order of generation) with the fewest new chars among
    the first size that fits. attempts yields (size, label, plane, mask)."""
    best = None
    cur_size = None
    for size, label, plane, mask in attempts:
        if best is not None and size != cur_size:
            break
        try:
            data, info = G.edit_scene(meta, plane, mask)
        except G.SceneFitError:
            continue
        info = dict(info, size=size, label=label)
        if best is None or info['new_chars'] < best[1]['new_chars']:
            best = (data, info)
            cur_size = size
    return best


def width_ok(font_path, size, text, limit):
    from PIL import ImageFont
    f = ImageFont.truetype(font_path, size)
    return f.getlength(text) <= limit


# ---------------------------------------------------------------- SENG
def make_seng(orig):
    d = load_pac(orig, 'SENG00', 1)
    img, meta = G.decode_scene(d)
    base = G.scene_indexed(meta)
    for box in [(32, 16, 160, 48), (32, 48, 144, 80), (32, 144, 112, 176),
                (160, 144, 288, 176), (208, 176, 288, 208)]:
        base = G.erase_transparent(base, meta, box)
    WHITE = [16 + 15, 16 + 15, 16 + 14, 16 + 14, 16 + 13, 16 + 13]
    ORANGE = [16 + 8, 16 + 8, 16 + 7, 16 + 7, 16 + 6, 16 + 5]
    OUT = 16 + 1
    pal = meta['palette']

    def attempts():
        for size in range(30, 13, -1):
            for dy in (0, -2, 2):
                idx = base
                mask = np.zeros(base.shape, bool)
                ok = True
                for text, box, fill, sz, al in [
                        ('Victory!', (32, 16, 160, 48), WHITE, size, 'left'),
                        ('Items', (32, 48, 144, 80), ORANGE, max(12, size - 12), 'left'),
                        ('Money', (32, 144, 112, 176), ORANGE, max(12, size - 12), 'left'),
                        ('Turns Taken', (160, 144, 288, 176), ORANGE, max(12, size - 12), 'left'),
                        ('Turns', (208, 176, 288, 208), WHITE, max(12, size - 8), 'left')]:
                    if not width_ok(UI, sz, text, box[2] - box[0] - 4):
                        ok = False
                        break
                    idx, m = G.draw_label(idx, pal, text, box, UI, sz, fill, OUT, erase=False,
                                          dx=2, dy=dy, align=al, return_mask=True)
                    mask |= m
                if ok:
                    yield size, 'dy%d' % dy, idx, mask
    res = best_fit(meta, attempts())
    return [('SENG00', 1, d, res, meta, 'Victory! / Items / Money / Turns Taken / Turns')]


# ---------------------------------------------------------------- RAND s0
def make_rand0(orig, nums):
    jobs = []
    for n in nums:
        d = load_pac(orig, 'RAND%02d' % n, 0)
        img, meta = G.decode_scene(d)
        base = G.scene_indexed(meta)
        pal = meta['palette']
        box = (20, 92, 300, 127)
        mask0 = G.lettering_mask(base, pal, box, lum_thresh=170, grow=3)
        clean = G.inpaint(base, pal, mask0)
        white = int(np.argmax(np.array(pal).sum(1)))
        dark = int(np.argmin(np.array(pal).sum(1)))
        text = RAND_TITLES[n][1]

        def attempts(text=text, clean=clean, mask0=mask0, pal=pal, white=white, dark=dark):
            for size in range(34, 11, -1):
                if not width_ok(SERIF_B, size, text, 268):
                    continue
                for dy in (0, -4, 4, -8, 8):
                    idx, m = G.draw_label(clean, pal, text, box, SERIF_B, size, white, dark, erase=False,
                                          antialias=True, outline=1, outline_rgb_alpha=0.8, dy=dy,
                                          return_mask=True)
                    yield size, 'dy%d' % dy, idx, m
        # text_mask only protects lettering; erased-only cells may use donors
        res = best_fit(meta, attempts())
        jobs.append(('RAND%02d' % n, 0, d, res, meta, text))
    return jobs


# ---------------------------------------------------------------- RAND s1
def make_rand1(orig, nums):
    jobs = []
    for n in nums:
        d = load_pac(orig, 'RAND%02d' % n, 1)
        img, meta = G.decode_scene(d)
        pal = meta['palette']
        jw, win, jl, lose = RAND_COND.get(n, RAND_COND['all'])
        base = G.scene_indexed(meta)
        for box in [(16, 16, 96, 48), (16, 128, 96, 160), (16, 48, 320, 128), (16, 160, 320, 224)]:
            base = G.erase_transparent(base, meta, box)
        WHITE = [8, 8, 8, 7, 6]
        ORANGE = [15, 15, 14, 14, 13]
        VIC = [16 + i for i in (8, 7, 6, 5, 4, 3, 2, 2)]
        DEF = [16 + i for i in (15, 14, 13, 12, 11, 10, 9, 9)]

        def attempts(win=win, lose=lose, base=base, pal=pal):
            for size in range(26, 11, -1):
                lines = [(l, 48 + 32 * k) for k, l in enumerate(win)] + \
                        [(l, 160 + 32 * k) for k, l in enumerate(lose)]
                if any(not width_ok(UI, size, l.replace('[', '').replace(']', ''), 296)
                       for l, _ in lines):
                    continue
                for dy in (0, -3, 3):
                    idx = base
                    mask = np.zeros(base.shape, bool)
                    for head, y, ramp in (('Victory', 16, VIC), ('Defeat', 128, DEF)):
                        idx, m = G.draw_label(idx, pal, head, (16, y + 4, 96, y + 32), UI, 19, ramp, 17,
                                              erase=False, dy=dy, return_mask=True)
                        mask |= m
                    for line, y in lines:
                        idx, m = G.draw_label(idx, pal, pieces(line, WHITE, ORANGE), (16, y, 304, y + 32),
                                              UI, size, WHITE, 3, erase=False, dx=2, align='left', dy=dy,
                                              return_mask=True)
                        mask |= m
                    yield size, 'dy%d' % dy, idx, mask
        res = best_fit(meta, attempts())
        jobs.append(('RAND%02d' % n, 1, d, res, meta, ' / '.join(win) + ' || ' + ' / '.join(lose)))
    return jobs


# ---------------------------------------------------------------- OP / INTR
def make_big(orig, name, text, box, font, sizes, white_thresh=150):
    d = load_ps(orig, name)
    img, meta = G.decode_scene(d)
    base = G.scene_indexed(meta)
    pal = meta['palette']
    mask0 = G.lettering_mask(base, pal, box, lum_thresh=white_thresh, grow=3)
    clean = G.inpaint(base, pal, mask0)
    white = int(np.argmax(np.array(pal).sum(1)))

    def attempts():
        for size in sizes:
            if not width_ok(font, size, text, 280):
                continue
            for dy in (0, -6, 6, -12, 12, -3, 3):
                idx, m = G.draw_label(clean, pal, text, box, font, size, white, None, erase=False,
                                      antialias=True, outline=0, dy=dy, return_mask=True)
                yield size, 'dy%d' % dy, idx, m
    res = best_fit(meta, attempts())
    return (name, 0, d, res, meta, text)


def make_op(orig):
    return [make_big(orig, 'OP_02', 'Bird', (110, 78, 210, 146), SERIF, range(52, 20, -1))]


def make_intr(orig):
    return [make_big(orig, 'INTR_%02d' % i, INTR[i][1], (20, 76, 300, 152), SERIF, range(52, 20, -1))
            for i in range(10)]


# ---------------------------------------------------------------- main
def write(jobs, out, report):
    rows = []
    for name, sec, d, res, meta, text in jobs:
        if res is None:
            report.append({'file': name, 'section': sec, 'text': text, 'status': 'DID NOT FIT',
                           'orig_len': len(d)})
            print(name, 's%d' % sec, 'DID NOT FIT', text)
            rows.append((name, sec, d, None, text))
            continue
        data, info = res
        assert len(data) == len(d) <= len(d)
        (out / ('%s_s%d.bin' % (name, sec))).write_bytes(data)
        report.append({'file': name, 'section': sec, 'text': text, 'status': 'ok',
                       'orig_len': len(d), 'new_len': len(data), **info})
        print(name, 's%d' % sec, 'ok', info['size'], 'new chars', info['new_chars'], 'lossy', info['lossy_cells'],
              'slots', info['slots'], '|', text)
        rows.append((name, sec, d, data, text))
    return rows


def sheet(rows, path, crop, scale=2, cols=1, side=True):
    pairs = []
    for name, sec, d, data, text in rows:
        a = G.decode_scene(d)[0].crop(crop)
        b = G.decode_scene(data)[0].crop(crop) if data else Image.new('RGB', a.size, (90, 0, 0))
        pairs.append((name, a, b))
    w, h = pairs[0][1].size
    pw, ph = (2 * w + 4, h + 12) if side else (w, 2 * h + 16)
    nrows = (len(pairs) + cols - 1) // cols
    S = Image.new('RGB', (cols * (pw + 6), nrows * (ph + 4)), (50, 0, 50))
    dr = ImageDraw.Draw(S)
    for k, (name, a, b) in enumerate(pairs):
        x, y = (k % cols) * (pw + 6), (k // cols) * (ph + 4)
        dr.text((x + 2, y), name, fill=(255, 255, 0))
        if side:
            S.paste(a, (x, y + 12))
            S.paste(b, (x + w + 4, y + 12))
        else:
            S.paste(a, (x, y + 12))
            S.paste(b, (x, y + 16 + h))
    S = S.resize((S.width * scale, S.height * scale), Image.NEAREST)
    S.save(path)


def contact_jp(orig, out, nums):
    """RAND_s0_jp.png: the original title cards (title region), labelled."""
    ims = [(n, G.decode_scene(load_pac(orig, 'RAND%02d' % n, 0))[0].crop((40, 84, 280, 150))) for n in nums]
    w, h = ims[0][1].size
    cols = 5
    rows = (len(ims) + cols - 1) // cols
    S = Image.new('RGB', (cols * (w + 4), rows * (h + 14)), (60, 0, 60))
    dr = ImageDraw.Draw(S)
    for k, (n, im) in enumerate(ims):
        x, y = (k % cols) * (w + 4), (k // cols) * (h + 14)
        S.paste(im, (x, y + 14))
        dr.text((x + 2, y + 1), 'RAND%02d' % n, fill=(255, 255, 0))
    S = S.resize((S.width * 2, S.height * 2), Image.NEAREST)
    S.save(out / 'RAND_s0_jp.png')


def main(orig, out, fams):
    out.mkdir(parents=True, exist_ok=True)
    report = []
    rand_nums = [n for n in range(31) if (orig / ('RAND%02d.PAC' % n)).exists()]
    if 'JP' in fams:
        contact_jp(orig, out, rand_nums)
    if 'SENG' in fams:
        rows = write(make_seng(orig), out, report)
        sheet(rows, out / 'review_SENG.png', (0, 0, 320, 224), 2, 1, side=True)
    if 'RAND0' in fams:
        rows = write(make_rand0(orig, rand_nums), out, report)
        sheet(rows, out / 'review_RAND_s0.png', (40, 84, 280, 150), 2, 2, side=False)
    if 'RAND1' in fams:
        rows = write(make_rand1(orig, rand_nums), out, report)
        sheet(rows, out / 'review_RAND_s1.png', (0, 0, 320, 224), 1, 2, side=True)
    if 'OP' in fams:
        rows = write(make_op(orig), out, report)
        sheet(rows, out / 'review_OP_02.png', (0, 0, 320, 224), 2, 1, side=True)
    if 'INTR' in fams:
        rows = write(make_intr(orig), out, report)
        sheet(rows, out / 'review_INTR.png', (0, 60, 320, 170), 2, 1, side=False)
    p = out / 'scenes_report.json'
    old = json.loads(p.read_text()) if p.exists() else []
    keep = {(r['file'], r['section']) for r in report}
    old = [r for r in old if (r['file'], r['section']) not in keep]
    p.write_text(json.dumps(old + report, indent=1, ensure_ascii=False))


if __name__ == '__main__':
    fams = sys.argv[3:] or ['SENG', 'RAND0', 'RAND1', 'OP', 'INTR']
    main(Path(sys.argv[1]), Path(sys.argv[2]), fams)
