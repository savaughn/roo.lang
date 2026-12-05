#!/usr/bin/env python3
"""Check that every Japanese text section on the disc is swapped by a build.

Walks every PAC/PS section, keeps those that parse as a message section
(wachmsg) or an offset-table string section (wachstr) and hold real Japanese
(at least 3 kana/kanji tokens, at least 10% of them common particles such as
の/に/を/は, which binary data that happens to parse does not have), and looks
up each section's decoder key (stream length, FNV-1a of the stream) in the
build's sections.c table. Prints covered/missing counts and the misses.

The tall-font name tables (make_names.py, make_equip.py) and graphics are not
token text and are not checked here.

usage: python3 audit_coverage.py CUE BUILD_DIR
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2] / 'tools'))
import wachfont  # noqa: E402
import wachmsg  # noqa: E402
import wachpac  # noqa: E402
import wachstr  # noqa: E402
from build_sections import file_sections, fnv1a  # noqa: E402
from saturn_disc import Disc  # noqa: E402

# Battle data sections that happen to parse as string tables and contain
# token-range words (decoded samples read as nonsense, e.g. 閲閲閲肝煙み閲閲閲園).
# The 2021 fan patch, which translated the game's text, changed none of these
# files. Listed so the audit can exit clean; review if the list grows.
KNOWN_DATA = re.compile(r'^(BP10\.(PAC|BAK):1|EBP01\.PAC:1|EBP02C\.PAC:0|EP(06|13|17)\.PAC:1|'
                        r'EPP(02A|02B|06|06B|08|10|11|15B|15C)\.PAC:1|EX(19|20A|20B|21|22)\.PAC:1|'
                        r'EZP1[67]\.PAC:1|SANIKO\.PAC:1|ZP(01|02|11)\.PAC:1)$')
PARTICLES = set(wachfont.encode_text('のにをはがでとたするいてなかしもこれ'))


def section_words(decoded):
    try:
        obj = wachmsg.parse_section(decoded)
        return [w for r in obj['records'] for w in wachmsg.build_record_words(r)]
    except Exception:
        try:
            return [w for s in wachstr.parse_strings(decoded)['strings'] for w in s]
        except Exception:
            return None


def main(cue, build):
    table = (Path(build) / 'sections.c').read_text()
    table = table[table.index('wach_sections[] = {'):]
    keys = {(int(a), int(b, 16)) for a, b in re.findall(r'\{(\d+)u, 0x([0-9a-f]+)u, \w+, \d+u\}', table)}
    covered, missing, known = 0, [], 0
    with Disc(cue) as disc:
        for name, fad, size in disc.files():
            if name.endswith(('.CAK', '.ACX')) or name.startswith(('CDDA', 'SE_ALL')):
                continue
            try:
                data = disc.file_bytes(fad, size)
                spans = file_sections(data, name)
            except Exception:
                continue
            for index, (a, b) in enumerate(spans):
                image = data[a:b]
                try:
                    kind, decoded = wachpac.classify_section(image)
                except Exception:
                    continue
                words = section_words(decoded)
                if not words:
                    continue
                jp = [w for w in words if 0xca <= w < 0xd08]
                if len(jp) < 3 or sum(w in PARTICLES for w in jp) / len(jp) < 0.1:
                    continue
                length = int.from_bytes(image[:3], 'big')
                if kind in ('stream', 'padded') and (length, fnv1a(image[3:3 + length])) in keys:
                    covered += 1
                elif KNOWN_DATA.match('%s:%d' % (name, index)):
                    known += 1
                else:
                    missing.append((name, index, kind, wachfont.decode_tokens(jp[:20])))
    print('covered %d, known non-text %d, missing %d' % (covered, known, len(missing)))
    for m in missing:
        print(*m)
    return 0 if not missing else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2]))
