#!/usr/bin/env python3
"""Build the GS-9051 V1.005 diagnostic or authored movie subtitles."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from toolchain import tool  # noqa: E402

GAME = Path(__file__).resolve().parent
ROOT = GAME.parents[1]
TRANS = ROOT / 'tools' / 'trans'


def trans(*args, **kwargs):
    return subprocess.run([sys.executable, str(TRANS), *map(str, args)], check=True, **kwargs)


def header_key(assets, film):
    path = assets / film['name']
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != film['sha256']:
        raise ValueError(f'{path}: asset hash does not match the catalog')
    key = 2166136261
    for word, in struct.iter_unpack('>I', data[:film['header_bytes']]):
        key = ((key ^ word) * 16777619) & 0xffffffff
    return key


def header_constant(name):
    text = (GAME / 'runtime/subtitles.h').read_text()
    return int(re.search(r'#define\s+' + name + r'\s+(0x[0-9a-fA-F]+|\d+)u?', text).group(1), 0)


SAVE_WORDS = header_constant('EVA_SAVE_WORDS')    # SAVE region budget, words
HOT_ROWS = header_constant('EVA_HOT_ROWS')        # rolling window size (row times); a movie may have any number of rows
ROW_TEXT = header_constant('EVA_ROW_TEXT')        # caption bytes per hot row, with the NUL
HOT_BASE = header_constant('EVA_HOT_BASE')
HOT_SIZE = header_constant('EVA_HOT_SIZE')
SAVE_BASE = header_constant('EVA_SAVE_BASE')
# Telemetry readout worst cases (telemetry.c clamps each field to these digit counts).
TELEMETRY_WORST = ('T99 B9999 A9999 Q999|MB9999 MA9999 MQ999 S9999',
                   'C99 F9999 I9999 O9999|W999 X999 H99999 K999')
largest = [(0, '', 0)]


def latin_font():
    """runtime/font_latin.h as {code: glyph record bytes} (advance, w<<4|h, x<<4|y, bitmap rows)."""
    font = bytes.fromhex(' '.join(re.findall(r'0x([0-9a-f]{2})\b',
                         (ROOT / 'runtime/font_latin.h').read_text())))
    glyphs = {}
    for i in range(int.from_bytes(font[:2], 'big')):
        entry = 2 + i * 5
        code = int.from_bytes(font[entry:entry + 2], 'big')
        offset = int.from_bytes(font[entry + 2:entry + 5], 'big')
        info = font[offset + 1]
        glyphs[code] = font[offset:offset + 3 + (info & 15) * (2 if (info >> 4) > 8 else 1)]
    return glyphs


def hot_font_source():
    """C source of the printable-ASCII font that is linked into the hot image (work RAM), so
    preparing a caption never reads the cartridge."""
    glyphs, offsets, data = latin_font(), [], b''
    for code in range(32, 127):
        if code in glyphs:
            offsets.append(len(data))
            data += glyphs[code]
        else:
            offsets.append(0xffff)
    if len(data) >= 0xffff:
        raise ValueError('hot font too large')
    return '\n'.join((
        '#include ' + json.dumps(str(GAME / 'runtime/subtitles.h')),
        'const unsigned short eva_font_offset[95] = {' + ', '.join(map(str, offsets)) + '};',
        'const unsigned char eva_font_glyphs[] = {' + ', '.join(map(str, data)) + '};', ''))


def subtitle_source(paths, assets=None, idle_polls=8):
    catalog = json.loads((GAME / 'research/movies.json').read_text())['streams']
    films = [entry for entry in catalog if entry['kind'] == 'FILM']
    by_name = {entry['name']: entry for entry in films}
    advances = {code: record[0] for code, record in latin_font().items()}
    digit = max('0123456789', key=lambda c: advances[ord(c)])
    for template in TELEMETRY_WORST:
        worst = template.replace('9', digit)
        words = sum(16 * (sum(advances[ord(c)] for c in part) + 4) for part in worst.split('|'))
        if words > SAVE_WORDS:
            raise ValueError(f'telemetry layout {template!r}: {words} words exceed {SAVE_WORDS}')
    largest[0] = (0, '', 0)
    entries, seen = [], set()
    for path in paths:
        movie = by_name.get(path.stem + '.CPK')
        if not movie or (movie['width'], movie['height']) not in ((320, 176), (192, 144)):
            raise ValueError(f'{path}: requires a catalogued 320x176 or 192x144 movie')
        cue = int(path.stem)
        if cue in seen:
            raise ValueError(f'{path}: duplicate movie CSV')
        seen.add(cue)
        clock, samples = movie['clock_hz'], movie['chunks']
        width = movie['width']
        matching = [m for m in films if (m['width'], m['height'], m['clock_hz'], m['chunks']) ==
                    (width, movie['height'], clock, samples)]
        key = 0
        if width == 192:
            if assets is None:
                raise ValueError(f'{path}: 192x144 subtitles require --assets with extracted movies')
            key = header_key(assets, movie)
            if any(header_key(assets, other) == key for other in matching if other != movie):
                raise ValueError(f'{path}: ambiguous small-movie header fingerprint')
        elif len(matching) != 1:
            raise ValueError(f'{path}: ambiguous runtime FILM signature')
        duration = round(movie['duration_seconds'] * clock)
        with path.open(encoding='utf-8-sig', newline='') as file:
            captions = []
            for line, row in enumerate(csv.DictReader(file), 2):
                try:
                    start, end = int(row['start']), int(row['end'])
                    caption = row['english'].encode('ascii')
                    if int(row['cue']) != cue or not 0 <= start < end <= duration:
                        raise ValueError('cue or time outside the matching movie')
                    lines = caption.split(b'|')
                    if (len(lines) > 2 or any(not part.strip() or len(part) > 28 for part in lines)
                            or any(byte < 32 or byte > 126 for byte in caption)):
                        raise ValueError('expected one or two printable ASCII lines of at most 28 characters')
                    if any(sum(advances[byte] for byte in part) > width - 6 for part in lines):
                        raise ValueError('caption line exceeds the movie bitmap width')
                    if len(caption) > ROW_TEXT - 1:
                        raise ValueError(f'caption text longer than {ROW_TEXT - 1} bytes')
                    if any(byte != 0x7c and not 32 <= byte <= 126 for byte in caption):
                        raise ValueError('caption needs printable ASCII')
                    footprint = sum(16 * (sum(advances[byte] for byte in part) + 4) for part in lines)
                    largest[0] = max(largest[0], (footprint, path.name, line))
                    if footprint > SAVE_WORDS:
                        raise ValueError(f'save footprint {footprint} words exceeds the {SAVE_WORDS}-word SAVE region')
                except (KeyError, TypeError, ValueError) as exc:
                    raise ValueError(f'{path}:{line}: {exc}') from exc
                captions.append((start, end, caption))
        if not captions:
            raise ValueError(f'{path}: contains no English caption rows')
        captions.sort()
        if any(previous[1] > current[0] for previous, current in zip(captions, captions[1:])):
            raise ValueError(f'{path}: overlapping captions')
        entries.append((width == 192, key, cue, samples, clock, width, captions))

    # Movie order the runtime lookup relies on (checked again by eva_install): 320-wide entries
    # first, then the 192-wide ones sorted by header_key for a binary search. Rows follow the
    # same order, one contiguous block per movie; first_row / row_count locate the block.
    entries.sort(key=lambda e: e[:3])
    movies, rows = [], []
    for _small, key, cue, samples, clock, width, captions in entries:
        movies.append(f'{{{samples}u, {clock}u, {cue}u, {width}u, {key}u, {len(rows)}u, {len(captions)}u}}')
        rows.extend(struct.pack('>III64s', cue, start, end, caption) for start, end, caption in captions)
    large = sum(1 for e in entries if not e[0])

    data = struct.pack('>I', len(rows)) + b''.join(rows)
    encoded = ',\n'.join(', '.join(map(str, data[i:i + 24])) for i in range(0, len(data), 24))
    return '\n'.join((
        '#include ' + json.dumps(str(GAME / 'runtime/subtitles.h')),
        'const struct eva_movie eva_movies[] = {' + ', '.join(movies or ['{0, 0, 0, 0, 0, 0, 0}']) + '};',
        f'const unsigned eva_movie_count = {len(movies)}u;',
        f'const unsigned eva_large_count = {large}u;',
        f'const unsigned eva_idle_polls = {idle_polls}u;',
        'const unsigned char eva_subtitle_bytes[] = {\n' + encoded + '\n};',
        'const unsigned eva_subtitle_length = sizeof(eva_subtitle_bytes);',
        '',
    ))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True, type=Path, help='matching local CUE')
    parser.add_argument('--out', required=True, type=Path, help='new build directory')
    parser.add_argument('--subtitles', type=Path, nargs='+', help='authored movie CSVs named by FILM ID')
    parser.add_argument('--assets', type=Path, help='verified local FILM extractions for 192x144 subtitles')
    parser.add_argument('--irq-only', action='store_true',
                        help='test build: no fast-path polls, every restore comes from the DMA0-end interrupt')
    parser.add_argument('--telemetry', action='store_true',
                        help='caption box shows live hook counters (runtime/telemetry.c) instead of the CSV text')
    a = parser.parse_args()
    target = GAME / 'target.json'
    observed = trans('fingerprint', a.image, capture_output=True, text=True)
    if json.loads(observed.stdout) != json.loads(target.read_text()):
        parser.error('disc does not match GS-9051 V1.005 target.json')

    try:
        source = subtitle_source(a.subtitles or [], a.assets, 0 if a.irq_only else 8)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if a.subtitles:
        print(f'largest caption save footprint: {largest[0][0]} words ({largest[0][1]} line {largest[0][2]}) of {SAVE_WORDS}')
    a.out.mkdir(parents=True, exist_ok=False)
    if a.telemetry and not a.subtitles:
        parser.error('--telemetry needs --subtitles (the CSV rows set when the readout is shown)')
    name = ('evangelion-telemetry' if a.telemetry else 'evangelion-subtitles') if a.subtitles else 'evangelion-4013-test'
    elf = a.out / (name + '.elf')
    pack = a.out / (name + '.lang')
    runtime = GAME / 'runtime'
    data = a.out / 'subtitle_data.c'
    data.write_text(source, encoding='ascii')
    hot_sources = ['hook.c', 'subtitles.c', 'movie_hook.S']
    hot_sources.append('telemetry.c' if a.telemetry else 'caption.c' if not a.subtitles else None)
    hot_sources = [runtime / n for n in hot_sources if n]
    hot_font = a.out / 'hot_font.c'
    hot_font.write_text(hot_font_source(), encoding='ascii')
    hot_sources.append(hot_font)
    # the telemetry readout code needs the room of 40 row slots: a 24-row window there
    image = build_hot(a.out, hot_sources, runtime / 'hot.ld', ['-DEVA_HOT_ROWS=24u'] if a.telemetry else [])
    trans('compile', *(runtime / n for n in ('boot.c', 'install.c')),
          ROOT / 'runtime/subtitle_core.c', data, image, '-o', elf)
    trans('pack', '--elf', elf, '--image', a.image, '--target', target,
          '--physical-disc', '-o', pack)
    trans('check', pack, a.image)


CFLAGS = ['-m2', '-Os', '-std=c99', '-ffreestanding', '-fno-builtin', '-Wall', '-Wextra',
          '-I', str(ROOT / 'sdk/include')]


def build_hot(out, sources, linker, defines=()):
    """Compile and link the hot sources at HOT_BASE, extract the loaded bytes, check the image and
    write hot_symbols.h and hot_image.c (the bytes plus entry/address constants) for the cart."""
    gcc, nm, objcopy, size = tool('gcc'), tool('nm'), tool('objcopy'), tool('size')
    elf, binary = out / 'hot.elf', out / 'hot.bin'
    commands = []

    def run(argv, **kwargs):
        commands.append(list(map(str, argv)))
        return subprocess.run(commands[-1], check=True, **kwargs)

    with tempfile.TemporaryDirectory(prefix='hot-', dir=out) as temp:
        objects = []
        for i, source in enumerate(sources):
            obj = Path(temp) / f'{i}.o'
            run([gcc, *CFLAGS, *defines, '-c', source, '-o', obj])
            objects.append(obj)
        run([gcc, '-m2', '-nostartfiles', '-nostdlib', '-T', linker, *objects, '-lgcc', '-o', elf])
    run([objcopy, '-O', 'binary', elf, binary])
    (out / 'hot.map.txt').write_text(run([nm, '-n', '-S', elf], capture_output=True, text=True).stdout)
    symbols = {}
    for line in run([nm, '-n', elf], capture_output=True, text=True).stdout.splitlines():
        parts = line.split()
        if len(parts) == 3:
            symbols[parts[2].lstrip('_') if parts[2].startswith('_') else parts[2]] = int(parts[0], 16)
        elif len(parts) == 2 and parts[0].upper() == 'U':
            raise ValueError(f'hot image has an undefined symbol {parts[1]}')
    undefined = [l for l in run([nm, '-u', elf], capture_output=True, text=True).stdout.splitlines()
                 if l.split() and l.split()[0].upper() == 'U']
    if undefined:
        raise ValueError(f'hot image has undefined symbols: {undefined}')
    data = binary.read_bytes()
    text_bytes = symbols['eva_hot_text_end'] - HOT_BASE
    end = symbols['eva_hot_bss_end']
    if len(data) % 4 or len(data) < text_bytes or end > HOT_BASE + HOT_SIZE or HOT_BASE + HOT_SIZE > SAVE_BASE:
        raise ValueError(f'hot image layout: {len(data)} loaded bytes, text {text_bytes}, end {end:#x}')
    # No cartridge address may be referenced by the hot image: every pc-relative literal load in
    # the disassembly (objdump prints the loaded value after "!") must lie outside the A-bus
    # cartridge space and its uncached mirror, and no symbol may sit there. Calls into the cart
    # would need such a literal, so this also proves there are none.
    listing = run([tool('objdump'), '-d', elf], capture_output=True, text=True).stdout
    literals = [int(m.group(1), 16) for m in re.finditer(r'!\s*(?:0x)?([0-9a-f]+)\s*$', listing, re.M)]
    cart = [hex(v) for v in literals if 0x02000000 <= v < 0x04000000 or 0x22000000 <= v < 0x24000000]
    if cart:
        raise ValueError(f'hot image loads cartridge-space literals {cart}')
    # Functions that load the address of eva_cfg (whose pointers lead to the only cartridge data
    # the hot code reads: movies, cue table) - listed for review in hot.cart-readers.txt.
    cfg_address = symbols['eva_cfg']
    readers, current = [], None
    for line in listing.splitlines():
        header = re.match(r'^[0-9a-f]+ <(\w+)>:', line)
        if header:
            current = header.group(1)
        elif current and re.search(r'!\s*(?:0x)?%x\s*$' % cfg_address, line) and current not in readers:
            readers.append(current)
    (out / 'hot.cart-readers.txt').write_text('\n'.join(readers) + '\n')
    (out / 'hot.literals.txt').write_text('\n'.join(f'{v:#010x}' for v in sorted(set(literals))) + '\n')
    for name, address in symbols.items():
        if 0x02000000 <= address < 0x04000000:
            raise ValueError(f'hot symbol {name} is in cartridge space')
    entries = {'movie': symbols['eva_movie_hook'], 'small': symbols['eva_small_movie_hook'],
               'dma0': symbols['eva_dma0_end_hook']}
    addrs = {'cfg': symbols['eva_cfg'], 'tcr': symbols['eva_frt_tcr'], 'sum': symbols['eva_hot_sum']}
    header = out / 'hot_symbols.h'
    header.write_text('\n'.join([
        '/* generated by build.py from hot.elf: addresses of the relocated hot code */',
        f'#define EVA_HOT_ENTRY_MOVIE {entries["movie"]:#010x}u',
        f'#define EVA_HOT_ENTRY_SMALL {entries["small"]:#010x}u',
        f'#define EVA_HOT_ENTRY_DMA0 {entries["dma0"]:#010x}u',
        f'#define EVA_HOT_ADDR_CFG {addrs["cfg"]:#010x}u',
        f'#define EVA_HOT_ADDR_TCR {addrs["tcr"]:#010x}u',
        f'#define EVA_HOT_ADDR_SUM {addrs["sum"]:#010x}u',
        f'#define EVA_HOT_IMAGE_SIZE {len(data)}u',
        f'#define EVA_HOT_TEXT_BYTES {text_bytes}u',
        f'#define EVA_HOT_END {end:#010x}u', '']), encoding='ascii')
    encoded = ',\n'.join(', '.join(map(str, data[i:i + 24])) for i in range(0, len(data), 24))
    image = out / 'hot_image.c'
    image.write_text('\n'.join((
        '#include ' + json.dumps(str(header.resolve())),
        'const unsigned char eva_hot_image[] = {\n' + encoded + '\n};',
        'const unsigned eva_hot_image_size = EVA_HOT_IMAGE_SIZE;',
        'const unsigned eva_hot_text_bytes = EVA_HOT_TEXT_BYTES;',
        'const unsigned eva_hot_entry_movie = EVA_HOT_ENTRY_MOVIE;',
        'const unsigned eva_hot_entry_small = EVA_HOT_ENTRY_SMALL;',
        'const unsigned eva_hot_entry_dma0 = EVA_HOT_ENTRY_DMA0;',
        'const unsigned eva_hot_addr_cfg = EVA_HOT_ADDR_CFG;',
        'const unsigned eva_hot_addr_tcr = EVA_HOT_ADDR_TCR;',
        'const unsigned eva_hot_addr_sum = EVA_HOT_ADDR_SUM;',
        'const unsigned eva_hot_end = EVA_HOT_END;', '')), encoding='ascii')
    (out / 'hot.build.json').write_text(json.dumps({
        'loaded_bytes': len(data), 'text_rodata_bytes': text_bytes, 'bss_bytes': end - symbols['eva_hot_bss_start'],
        'end': hex(end), 'free_bytes': HOT_BASE + HOT_SIZE - end, 'commands': commands,
        'symbols': {k: hex(v) for k, v in symbols.items()}}, indent=2) + '\n')
    print(f'hot image: {len(data)} loaded bytes (text+rodata {text_bytes}), bss {end - symbols["eva_hot_bss_start"]}, '
          f'ends {end:#x} of {HOT_BASE + HOT_SIZE:#x} ({HOT_BASE + HOT_SIZE - end} bytes free)')
    return image


if __name__ == '__main__':
    main()
