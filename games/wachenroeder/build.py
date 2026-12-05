#!/usr/bin/env python3
"""Build the Wachenröder GS-9183 V1.005 physical-disc translation pack.

The runtime hooks the game's PAC section decoder and substitutes English
sections linked into the BLOB. By default the section table is generated from
games/wachenroeder/text/*.json by tools/build_sections.py into the output
directory (with a JSON report). `--sections` links a pre-generated C file
instead; `--empty` installs the hook with no sections (diagnostic only).
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

GAME = Path(__file__).resolve().parent
ROO = Path(os.environ.get('ROO_LANG', GAME.parent.parent))
RUNTIME = GAME / 'runtime'


def trans(*args, **kw):
    return subprocess.run([sys.executable, str(ROO / 'tools/trans'), *map(str, args)], check=True, **kw)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image', required=True, type=Path, help='exact matching local CUE')
    p.add_argument('--out', required=True, type=Path, help='new build directory')
    p.add_argument('--sections', type=Path, help='pre-generated C file with the English section table')
    p.add_argument('--empty', action='store_true', help='hook only, no English sections')
    p.add_argument('--files', nargs='*', help='text/*.json stems to include (default: all dialogue/subtitle files)')
    p.add_argument('--name', default='wachenroeder')
    a = p.parse_args()
    target = GAME / 'target.json'
    observed = trans('fingerprint', a.image, capture_output=True, text=True)
    if json.loads(observed.stdout) != json.loads(target.read_text()):
        p.error('disc does not match GS-9183 V1.005 target.json')
    a.out.mkdir(parents=True, exist_ok=False)
    if a.sections:
        sections = a.sections
    elif a.empty:
        sections = a.out / 'empty_sections.c'
        sections.write_text('#include "%s"\nconst struct wach_section wach_sections[1];\n'
                            'const roo_u32 wach_section_count = 0;\n' % (RUNTIME / 'hook.h'))
    else:
        sections = a.out / 'sections.c'
        extra = ['--files', *a.files] if a.files else []
        subprocess.run([sys.executable, str(GAME / 'tools/build_sections.py'), '--cue', str(a.image),
                        '--out', str(sections), '--report', str(a.out / 'sections.json'), *extra], check=True)
    elf = a.out / (a.name + '.elf')
    pack = a.out / (a.name + '.lang')
    trans('compile', RUNTIME / 'boot.c', RUNTIME / 'hook.c', RUNTIME / 'hook.S', sections, '-o', elf)
    trans('pack', '--elf', elf, '--image', a.image, '--target', target, '--physical-disc', '-o', pack)
    trans('check', pack, a.image)
    print('pack', pack)


if __name__ == '__main__':
    main()
