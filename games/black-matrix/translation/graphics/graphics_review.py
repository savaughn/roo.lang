#!/usr/bin/env python3
"""Review sheet: every replaced sprite part / card, original and English, rendered with the project decoders.

Sprites are drawn with their own SCL4 palette (bank 0) on a mid-blue backdrop so transparency is visible;
cards are the decoded 320x240 SCR images. Rows are  label | original | English (1x and 3x for sprites).
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sprite_text as st  # noqa: E402


def sprite_pairs(old, new, read_member, spec=None):
    """[(label, original image, new image)] for every replaced part of the first member of each target."""
    spec = spec or st.load_spec()
    rows = []
    for target in spec['targets']:
        member = target['members'][0]
        for group in target['groups']:
            for part in group['parts']:
                label = f'{target["file"][:-4]} {member}{"" if target.get("chunk") is None else "." + str(target["chunk"])} p{part} {group["english"]!r}'
                rows.append((label.replace('\n', ' '),
                             st.render_part(old[target['file']], read_member, target['file'], member, target.get('chunk'), part),
                             st.render_part(new[target['file']], read_member, target['file'], member, target.get('chunk'), part)))
    return rows


def scr_image(member_bytes):
    return st.gt.render_scr(member_bytes).crop((0, 0, 320, 240)).convert('RGB')


def card_pairs(old_archive, new_archive, read_member, members, prefix):
    rows = []
    for member in members:
        start, end = read_member(old_archive, member)
        rows.append((f'{prefix} {member}', scr_image(old_archive[start:end]), scr_image(new_archive[start:end])))
    return rows


def compose(rows, path, width=1500, scale=3, backdrop=(20, 60, 110), card_rows=()):
    """rows: [(label, old RGBA, new RGBA)] sprites drawn 1x and 3x; card_rows: [(label, old RGB 320x240, new RGB)]
    drawn 1x side by side, two pairs per row."""
    from PIL import Image, ImageDraw
    sprite_h = sum(max(old.height, new.height) * scale + 18 for _, old, new in rows)
    card_h = ((len(card_rows) + 1) // 2) * (240 + 18)
    sheet = Image.new('RGB', (width, sprite_h + card_h + 16), backdrop)
    draw = ImageDraw.Draw(sheet)
    y = 4
    for label, old, new in rows:
        draw.text((6, y), label, fill=(255, 255, 0))
        y += 14
        x = 6
        for im, s in ((old, 1), (old, scale), (new, 1), (new, scale)):
            img = im.resize((im.width * s, im.height * s), Image.NEAREST)
            sheet.paste(img, (x, y), img)
            x += img.width + 12
        y += max(old.height, new.height) * scale + 4
    for k, (label, old, new) in enumerate(card_rows):
        x = 6 + (k % 2) * 750
        if k % 2 == 0 and k:
            y += 240 + 18
        draw.text((x, y), label, fill=(255, 255, 0))
        sheet.paste(old, (x, y + 14))
        sheet.paste(new, (x + 330, y + 14))
    sheet.crop((0, 0, width, y + 240 + 18 if card_rows else y + 4)).save(path)
    return path


def append_battle_cards(path, reports, backdrop=(20, 60, 110)):
    """Append the GRAPHIC.DAT battle-card section to an existing review sheet (or start one).

    Per card: original with the text revealed the way the game shows it | English revealed | English unrevealed
    (must look like the original parchment). One card per row."""
    from PIL import Image, ImageDraw
    import numpy as np
    import battle_cards as bc
    section = Image.new('RGB', (6 + 3 * 330, 20 + len(reports) * (240 + 18)), backdrop)
    draw = ImageDraw.Draw(section)
    draw.text((6, 4), 'GRAPHIC.DAT battle intro cards: original (revealed) | English (revealed) | English (unrevealed)',
              fill=(255, 255, 0))
    for k, info in enumerate(reports):
        x, y = 6, 20 + k * (240 + 18)
        english = info['english']
        title = ' '.join(english['title']) if english.get('title') else '(title kept)'
        draw.text((x, y), f'GRAPHIC.DAT SCR {info["member"]}  {english["chapter"]} / {english["battle"]} / {title} / '
                  f'{" ".join(english["condition"])}', fill=(255, 255, 0))
        pics = (bc.reveal(info['original'], info['rgb']), bc.reveal(info['image'], info['rgb']),
                info['rgb'][info['image']].astype(np.uint8))
        for j, pic in enumerate(pics):
            section.paste(Image.fromarray(pic), (x + j * 330, y + 14))
    path = Path(path)
    if path.exists():
        sheet = Image.open(path).convert('RGB')
        width = max(sheet.width, section.width)
        out = Image.new('RGB', (width, sheet.height + section.height), backdrop)
        out.paste(sheet, (0, 0))
        out.paste(section, (0, sheet.height))
    else:
        out = section
    out.save(path)
    return path


def write_review(path, old, new, read_member, old_map, new_map, old_system, new_system, system_members, map_members):
    """The single review sheet of a build: all sprite parts, SYSTEM.DAT SCR screens and MAP.DAT cards."""
    rows = sprite_pairs(old, new, read_member)
    cards = (card_pairs(old_system, new_system, read_member, system_members, 'SYSTEM.DAT SCR')
             + card_pairs(old_map, new_map, read_member, map_members, 'MAP.DAT SCR'))
    return compose(rows, path, card_rows=cards)
