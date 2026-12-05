#!/usr/bin/env python3
"""Run the original and the revision-bound pack through the same headless CD backend."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
from eng_fmap import parse_pack
from executable_sdk import BASE, read_elf

HIGH = 0x06000000
LOW = 0x00200000
VDP2 = 0x25E00000
MOVIE_SOURCE = 0x06089000  # the hook paints the decoder source buffer; the native callback copies to VDP2
CALLBACK_LITERAL = 0x06043788
ORIGINAL_CALLBACK = 0x06042480
MOVIE_HANDLE = 0x06078898
FILM_4013_SHA256 = 'c3bbaf37a523948beed857b9e9943c1371118a0679388571a99dd65b0fe975e2'
# Host-rendered authored glyphs in the 160x20 RGB32 destination rectangle.
CAPTION_SHA256 = '3fe381cb098d6bae540369f7e24570127ad721c93dedca3fff7f2ac911226c67'
BOOT_DONE = 0x444f4e45
DIAGNOSTICS = (
    'eva_hook_calls', 'eva_fresh_frames', 'eva_matching_frames', 'eva_drawn_frames',
    'eva_dma_timeouts', 'eva_last_tick', 'eva_last_draw_tick', 'eva_last_pixel_addr',
    'eva_window_busy', 'eva_budget_skip', 'eva_orphan_restores', 'eva_irq_calls', 'eva_irq_restores',
    'eva_fast_restores', 'eva_irq_idle_misses', 'eva_max_frt_irq', 'eva_irq_absent',
)
DUMPS = {'high': (HIGH, 0x100000), 'low': (LOW, 0x100000), 'vdp2': (VDP2, 0x80000)}


def require(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def u32(data, base, address):
    offset = address - base
    require(0 <= offset <= len(data) - 4, f'address {address:#010x} outside dump at {base:#010x}')
    return struct.unpack_from('>I', data, offset)[0]


def movie_state(high, low):
    handle = u32(high, HIGH, MOVIE_HANDLE)
    context = u32(high, HIGH, handle) if HIGH <= handle < HIGH + len(high) - 3 else 0
    if not HIGH <= context < HIGH + len(high) - 0x143:
        return None
    header = u32(high, HIGH, context + 0x140)
    offset = header - LOW
    if not 0 <= offset <= len(low) - 64 or low[offset:offset + 4] != b'FILM':
        return None
    length = u32(low, LOW, header + 4)
    require(64 <= length <= len(low) - offset, 'FILM header outside low work RAM')
    return {
        'header_sha256': digest(low[offset:offset + length]),
        'timebase': u32(low, LOW, header + 56),
        'sample': u32(high, HIGH, context + 0x40),
        'tick': u32(high, HIGH, context + 0x58),
    }


def frame_crcs(path):
    rows = {}
    for line in path.read_text().splitlines():
        if line.startswith('#'):
            continue
        time, frame, geometry, crc, *_ = line.split()
        rows[int(frame)] = {'seconds': float(time), 'geometry': geometry, 'crc32': crc}
    require(bool(rows), f'no frame CRCs in {path}')
    return rows


def compare_crcs(control, translated):
    changed = []
    for frame, original in control.items():
        packed = translated.get(frame)
        if packed is not None and original != packed:
            changed.append({'frame': frame, 'control': original, 'pack': packed})
    return changed


def run(config, label, seconds, pack, blob_length):
    folder = config.out / label
    folder.mkdir()
    command = [str(config.ssrun), '--backend', 'saroo', '--bios-jp', str(config.bios_jp),
               '--cue', str(config.cue), '--out', str(folder), '--pack', str(pack),
               '--seconds', str(seconds), '--vdp2']
    dumps = dict(DUMPS)
    if blob_length:
        dumps['blob'] = (BASE, blob_length)
    for name, (base, size) in dumps.items():
        command.extend(('--dump', f'{base:#x}:{size:#x}:{folder / (name + ".bin")}'))
    (folder / 'command.json').write_text(json.dumps(command, indent=2) + '\n')
    env = {key: value for key, value in os.environ.items()
           if not key.startswith('MDFN_SS_CDB') and key != 'SSRUN_PC'}
    with (folder / 'ssrun.log').open('wb') as log:
        subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=300)
    data = {}
    for name, (_, size) in dumps.items():
        data[name] = (folder / (name + '.bin')).read_bytes()
        require(len(data[name]) == size, f'{folder}: short {name} dump')
    data['crcs'] = frame_crcs(folder / 'frames.txt')
    data['log'] = (folder / 'ssrun.log').read_text()
    return data


def symbol_address(symbols, name):
    found = {symbols[key][0] for key in (name, '_' + name) if key in symbols}
    require(len(found) == 1, f'ELF missing unambiguous symbol {name}')
    return found.pop()


def merge_hot(symbols, elf_path):
    """The per-frame code and counters live in the hot image (hot.elf, linked at 0x06080000):
    add its symbols (from hot.build.json beside the cart ELF) to the cart ELF's, hot ones winning."""
    info = Path(elf_path).with_name('hot.build.json')
    if not info.is_file():
        return None
    for name, address in json.loads(info.read_text())['symbols'].items():
        symbols[name] = (int(address, 16), 0)
    return json.loads(info.read_text())


def read_symbol(data, symbols, name):
    """Value of a 32-bit variable from the dump that holds it (hot image in high RAM, else BLOB)."""
    address = symbol_address(symbols, name)
    if HIGH <= address < HIGH + len(data['high']) - 3:
        return u32(data['high'], HIGH, address)
    return u32(data['blob'], BASE, address)


def hot_checksum(words):
    total = 0
    for (word,) in struct.iter_unpack('>I', words):
        total = (((total << 5) | (total >> 27)) & 0xffffffff) ^ word
    return total


def check_hot(data, symbols, elf_path):
    """The hot region must still equal hot.bin (text+rodata+data as loaded), the checksum the
    install stored must match it, and the hook must not have flagged corruption."""
    folder = Path(elf_path).parent
    image = (folder / 'hot.bin').read_bytes()
    base = symbol_address(symbols, 'eva_hot_text_start')
    text = symbol_address(symbols, 'eva_hot_text_end') - base
    require(base == HIGH + 0x80000, 'hot image is not linked at 0x06080000')
    image = image[:text]  # text+rodata only: initialized data (if any) is mutable state
    dumped = data['high'][0x80000:0x80000 + len(image)]
    if dumped != image:
        raise ValueError('hot region differs from hot.bin (first difference at +%#x)' %
                         next(i for i, (a, b) in enumerate(zip(dumped, image)) if a != b))
    expected = hot_checksum(image)
    stored = read_symbol(data, symbols, 'eva_hot_sum')
    require(stored == expected, f'stored hot checksum {stored:#x} != {expected:#x}')
    require(read_symbol(data, symbols, 'eva_hot_corrupt') == 0, 'eva_hot_corrupt set')
    return {'hot_bytes_compared': len(image), 'hot_checksum': hex(stored)}


def parse_diagnostics(data, symbols, boot_address):
    blob = data['blob']
    mode = u32(blob, BASE, boot_address + 28)
    status = u32(blob, BASE, boot_address + 32)
    installed = u32(blob, BASE, boot_address + 36)
    require(mode == 0 and status == BOOT_DONE and installed == 1,
            f'expected SDK image-mode boot and hook, got {mode=} {status=:#x} {installed=}')
    return {name: read_symbol(data, symbols, name) for name in DIAGNOSTICS}


def caption_rect(vram):
    rows = [0x800 * y + 80 * 4 for y in range(148, 168)]
    pixels = b''.join(vram[start:start + 160 * 4] for start in rows)
    return pixels


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--ssrun', type=Path, required=True)
    parser.add_argument('--bios-jp', type=Path, required=True)
    parser.add_argument('--cue', type=Path, required=True)
    parser.add_argument('--pack', type=Path, required=True)
    parser.add_argument('--elf', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True, help='fresh ignored output directory')
    parser.add_argument('--during', type=float, default=23.04)
    parser.add_argument('--after', type=float, default=30)
    parser.add_argument('--transition', type=float, default=52)
    parser.add_argument('--start-tick', type=int, default=1200)
    parser.add_argument('--end-tick', type=int, default=3000)
    args = parser.parse_args()
    for name in ('ssrun', 'bios_jp', 'cue', 'pack', 'elf', 'out'):
        setattr(args, name, getattr(args, name).resolve())
    require(0 < args.during < args.after < args.transition and 0 <= args.start_tick < args.end_tick,
            'checkpoint times and caption ticks must be ordered')
    pack_bytes = args.pack.read_bytes()
    elf_bytes = args.elf.read_bytes()
    _, sections = parse_pack(pack_bytes)
    require(b'DISC' in sections and not ({b'FILE', b'FMAP', b'CUES'} & sections.keys()),
            'expected a physical-disc pack with no sector replacements or MCU cues')
    elf_blob, symbols = read_elf(elf_bytes)
    merge_hot(symbols, args.elf)
    blob = sections[b'BLOB'][8:]
    boot_address = symbol_address(symbols, 'roo_boot_info')
    boot_offset = boot_address - BASE
    disc_offset, = struct.unpack('<I', sections[b'DISC'])
    require(disc_offset == boot_offset + 28, 'DISC mode word does not match ELF boot info')
    require(len(elf_blob) == len(blob) and elf_blob[:boot_offset + 8] == blob[:boot_offset + 8]
            and elf_blob[boot_offset + 48:] == blob[boot_offset + 48:],
            'pack BLOB does not match ELF outside SDK-generated boot information')
    subprocess.run([sys.executable, str(ROOT / 'tools/trans'), 'check', str(args.pack), str(args.cue)],
                   check=True)
    args.out.mkdir(parents=True)
    missing_pack = args.out / 'no-control-pack.lang'
    snapshots = {}
    expected_hook = symbol_address(symbols, 'eva_movie_hook')
    with ThreadPoolExecutor(max_workers=2) as executor:
        checkpoints = [('during', args.during), ('after', args.after), ('transition', args.transition)]
        for label, seconds in checkpoints:
            control_job = executor.submit(run, args, f'{label}-control', seconds, missing_pack, 0)
            pack_job = executor.submit(run, args, f'{label}-pack', seconds, args.pack, len(blob))
            control = control_job.result()
            translated = pack_job.result()
            require('trans: loaded ' in translated['log'] and 'trans: loaded ' not in control['log'],
                    f'{label}: pack-load log disagrees with test case')
            control_literal = u32(control['high'], HIGH, CALLBACK_LITERAL)
            packed_literal = u32(translated['high'], HIGH, CALLBACK_LITERAL)
            require(control_literal == ORIGINAL_CALLBACK and packed_literal == expected_hook,
                    f'{label}: callback literal does not indicate expected hook installation')
            diagnostics = parse_diagnostics(translated, symbols, boot_address)
            control_movie = movie_state(control['high'], control['low'])
            packed_movie = movie_state(translated['high'], translated['low'])
            require(packed_movie and control_movie == packed_movie,
                    f'{label}: control and pack movie states diverged: {control_movie}, {packed_movie}')
            is_target = packed_movie['header_sha256'] == FILM_4013_SHA256
            require(is_target == (label != 'transition'), f'{label}: unexpected FILM header')
            if is_target:
                require(packed_movie['timebase'] == 600, f'{label}: wrong native movie timebase')
                source = slice(0x89000, 0x89000 + 320 * 176 * 4)
                require(control['high'][source] == translated['high'][source],
                        f'{label}: original Cinepak output buffer changed')
            require(diagnostics['eva_hook_calls'] >= diagnostics['eva_fresh_frames'] >=
                    diagnostics['eva_matching_frames'] >= diagnostics['eva_drawn_frames'] > 0,
                    f'{label}: hook counters do not show matched and drawn frames: {diagnostics}')
            require(diagnostics['eva_orphan_restores'] == 0, f'{label}: orphan restores {diagnostics}')
            require(not (diagnostics['eva_window_busy'] or diagnostics['eva_budget_skip']),
                    f'{label}: save window busy or budget skip')
            require(not any(translated['high'][0x82000:0x88000]),
                    f'{label}: SAVE region 0x06082000-0x06088000 not all zero')
            hot_check = check_hot(translated, symbols, args.elf)
            require(args.start_tick <= diagnostics['eva_last_draw_tick'] < args.end_tick,
                    f'{label}: last draw outside caption window: {diagnostics}')
            require(diagnostics['eva_last_pixel_addr'] == MOVIE_SOURCE and diagnostics['eva_dma_timeouts'] == 0,
                    f'{label}: unexpected VRAM destination or DMA timeout: {diagnostics}')
            tick = diagnostics['eva_last_tick']
            control_rect = digest(caption_rect(control['vdp2']))
            pack_rect = digest(caption_rect(translated['vdp2']))
            if label == 'during':
                require(args.start_tick <= tick < args.end_tick, f'during: outside active caption ticks: {tick}')
                require(pack_rect == CAPTION_SHA256 and pack_rect != control_rect,
                        'during: exact caption bitmap absent from VDP2 VRAM at this phase')
            else:
                require(tick >= args.end_tick, f'after: did not pass caption end: {tick}')
                require(control['vdp2'] == translated['vdp2'],
                        f'{label}: VDP2 VRAM did not return to the control state')
            if label == 'transition':
                after = snapshots['after']['diagnostics']
                for key in ('eva_drawn_frames', 'eva_last_draw_tick'):
                    require(diagnostics[key] == after[key], f'transition: {key} changed after caption end')
            changed = compare_crcs(control['crcs'], translated['crcs'])
            snapshots[label] = {
                'seconds': seconds,
                'control_movie': control_movie,
                'pack_movie': packed_movie,
                'callback_literal': {'control': hex(control_literal), 'pack': hex(packed_literal)},
                'diagnostics': diagnostics,
                'hot_image': hot_check,
                'caption_rect_sha256': {'control': control_rect, 'pack': pack_rect},
                'changed_frame_crcs': changed,
                'vdp2_sha256': {'control': digest(control['vdp2']), 'pack': digest(translated['vdp2'])},
                'vdp2_changed_bytes': sum(a != b for a, b in zip(control['vdp2'], translated['vdp2'])),
            }
    require(snapshots['during']['changed_frame_crcs'], 'no displayed-frame CRC diverged during caption run')
    summary = {
        'test_mode': 'SAROO image backend with physical-declared pack, SDK physical_disc=0',
        'ssrun_sha256': digest(args.ssrun.read_bytes()),
        'bios_jp_sha256': digest(args.bios_jp.read_bytes()),
        'pack_sha256': digest(pack_bytes),
        'elf_sha256': digest(elf_bytes),
        'snapshots': snapshots,
    }
    result = args.out / 'result.json'
    result.write_text(json.dumps(summary, indent=2) + '\n')
    print(result)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc))
