#!/usr/bin/env python3
"""Record-level message "unit test" for the T-20115G V1.001 rerelease (stock emulator only).

Restores one saved game state (message system initialised, VM idle in the first battle
placement mode), loads a batch of scratch scenario records into cartridge RAM, and lets the
game's own message code consume each one (see record_harness_probe.c). For every record it
checks that the native parser's end cursor equals scratch record + 2 + 2*count, where count
is the ORIGINAL (Japanese) record's token count, and screenshots the rendered window.

This does not replay a route and does not run the scenario VM. See the notes printed in
the summary JSON ("proves" / "does_not_prove").
"""
import argparse
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PROJECT = HERE.parent
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(PROJECT / 'translation'))
from build_sd import Disc, fingerprint, read_member  # noqa: E402
from toolchain import tool  # noqa: E402

RUNNER = ROOT / 'build/black-matrix/checkpoint-runner'
ORIG_CUE = ROOT / 'build/black-matrix/rerelease/Black-Matrix (Japan) (Rerelease).cue'
V16 = ROOT / 'build/black-matrix/sd-opening-v16'
VARIANTS = {
    'ja': dict(cue=ORIG_CUE, checkpoint=RUNNER / 'story-after-town/story.mcs', scenario=None),
    'en': dict(cue=V16 / 'stock-test/stock-test.cue', checkpoint=RUNNER / 'harness-en1220/scene.mcs',
               scenario=V16 / 'SCENARIO.DAT'),
}
CODE_BASE = 0x027c0000
TABLE = 0x027d0000
TABLE_BYTES = 0x10000
RECORDS = 0x027d8000
HEADER = 64
ENTRY = 48
HOOK_LITERAL = 0x06008738
HOOK_NATIVE = 0x0606b016
FONT_BASE = 0x02700000  # paired renderer + tile table of prepare_stock_trace.py --paired-font
FONT_LITERAL = 0x0604f4bc
SCENARIO_FIRST_RECORD_OFFSET = 16
CLOCK_HZ = 1746834000.0  # master cycles per emulated second used by the .clock file (approx)
FPS = 94227 / 1575.01  # 330-wide NTSC frames per emulated second (frames.txt of the v16 run)
STATUS = {0: 'pending', 1: 'ok', 2: 'end_mismatch', 3: 'timeout'}
GUARD_TRACE = HERE / 'member9-guard-trace.json'
MEMBER114 = (540, 740, 784, 862, 900, 1122, 1178)


def sh(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def compile_probe(out):
    """Compile record_harness_probe.c at CODE_BASE with no CRT; return (binary, symbols)."""
    out.mkdir(parents=True, exist_ok=True)
    linker = out / 'harness.ld'
    linker.write_text(
        'OUTPUT_FORMAT("elf32-sh")\nENTRY(_harness_frame)\nSECTIONS {\n'
        f'  . = {CODE_BASE:#x};\n'
        '  .text : { *(.text.harness_frame) *(.text*) *(.rodata*) }\n'
        '  .data : { *(.data*) }\n  .bss : { *(.bss*) *(COMMON) }\n  __end = .;\n'
        '  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }\n}\n')
    gcc = tool('gcc')
    obj, elf, binary = out / 'harness.o', out / 'harness.elf', out / 'harness.bin'
    sh([gcc, '-m2', '-Os', '-std=c99', '-ffreestanding', '-fno-builtin', '-ffunction-sections',
        '-c', HERE / 'record_harness_probe.c', '-o', obj])
    sh([gcc, '-m2', '-nostartfiles', '-nostdlib', '-T', linker, obj, '-lgcc', '-o', elf])
    sh([tool('objcopy'), '-O', 'binary', elf, binary])
    symbols = {name.lstrip('_') if name.startswith('_h') else name: int(address, 16) for address, _, name in map(str.split,
               subprocess.check_output([str(tool('nm')), '-n', str(elf)], text=True).splitlines())}
    blob = binary.read_bytes().ljust(symbols['__end'] - CODE_BASE, b'\0')
    if CODE_BASE + len(blob) > TABLE:
        raise ValueError('Harness code overlaps the table region')
    binary.write_bytes(blob)
    return binary, symbols


def scenario_archive(cue):
    with Disc(cue) as disc:
        expected = json.loads((HERE / 'rerelease-target.json').read_text())
        if fingerprint(disc) != expected:
            raise ValueError(f'{cue} does not match the T-20115G V1.001 target')
        first = expected['first_read']
        executable = disc.file_bytes(first['fad'], first['size'])
        fad, size = next((fad, size) for name, fad, size in disc.files() if name == 'SCENARIO.DAT')
        return disc.file_bytes(fad, size), executable, first['load_address']


def style_table():
    """(member, offset) -> style from the checked-in original traces."""
    styles = {}
    sources = []
    verification = json.loads((HERE / 'sd-opening-v16-verification.json').read_text())
    sources.extend(verification['original_trace'])
    for path in sorted(HERE.glob('*trace*.json')):
        data = json.loads(path.read_text())
        if isinstance(data, dict):
            for value in data.values():
                if isinstance(value, list) and value and isinstance(value[0], dict) and 'style' in value[0]:
                    sources.extend(value)
        elif isinstance(data, list):
            sources.extend(row for row in data if isinstance(row, dict) and 'style' in row)
    for row in sources:
        for member in row.get('members', []):
            styles.setdefault((member, row['offset']), row['style'])
    return styles


def parse_records(args, styles):
    specs = []
    if args.preset == 'acceptance':
        specs += [f'114:{o}' for o in MEMBER114]
        guard = json.loads(GUARD_TRACE.read_text())['calls']
        specs += [f'9:{row["offset"]}:{row["style"]}' for row in guard if 9 in row['members']][:3]
    if args.preset == 'v16':
        # All 56 scenario message calls traced in the v16 route (first member of each record's alias list).
        trace = json.loads((HERE / 'sd-opening-v16-verification.json').read_text())['original_trace']
        specs += [f'{row["members"][0]}:{row["offset"]}:{row["style"]}' for row in trace]
    for item in args.record:
        specs += [s for s in item.split(',') if s]
    records = []
    for spec in specs:
        parts = spec.split(':')
        member, offset = int(parts[0]), int(parts[1])
        style = int(parts[2]) if len(parts) > 2 and parts[2] != '' else styles.get((member, offset))
        if style is None:
            style = 1
            print(f'warning: no traced style for {member}:{offset}, assuming 1', file=sys.stderr)
        records.append(dict(member=member, offset=offset, style=style, corrupt=None))
    for item in args.corrupt:
        member, offset, kind = item.split(':', 2)
        hit = [r for r in records if r['member'] == int(member) and r['offset'] == int(offset)]
        if not hit:
            raise ValueError(f'--corrupt {item} names a record that is not in the batch')
        hit[0]['corrupt'] = kind
    if not records:
        raise ValueError('No records: pass --record MEMBER:OFFSET[:STYLE] or --preset acceptance|v16')
    return records


def corrupt(raw, kind):
    """Scratch-copy mutations of one record's bytes (the archive itself is never modified)."""
    count = struct.unpack_from('>H', raw)[0]
    tokens = [raw[2 + 2 * i:4 + 2 * i] for i in range(count)]
    if kind == 'count+1':
        return struct.pack('>H', count + 1) + b''.join(tokens) + b'\x00\x20'
    if kind == 'count-1':
        return struct.pack('>H', count - 1) + b''.join(tokens[:-1])
    if kind.startswith('drop:'):  # remove a token and keep the count consistent
        n = int(kind[5:])
        del tokens[n]
        return struct.pack('>H', count - 1) + b''.join(tokens)
    if kind.startswith('dropkeep:'):  # remove a token but leave the count field alone
        n = int(kind[9:])
        del tokens[n]
        return struct.pack('>H', count) + b''.join(tokens) + b'\x00\x20'
    raise ValueError(f'Unknown corruption {kind}')


def build_batch(args, records, out):
    orig, executable, load = scenario_archive(ORIG_CUE)
    literal_at = HOOK_LITERAL - load
    if struct.unpack_from('>I', executable, literal_at)[0] != HOOK_NATIVE:
        raise ValueError('Hook literal differs from the verified target')
    variant = VARIANTS[args.variant]
    cue = Path(args.image or variant['cue'])
    scenario_path = Path(args.scenario) if args.scenario else variant['scenario']
    target = scenario_path.read_bytes() if scenario_path else orig
    binary, symbols = compile_probe(out)
    table = bytearray(TABLE_BYTES)
    cursor = RECORDS
    entries = []
    for index, rec in enumerate(records):
        lo_t, hi_t = read_member(target, rec['member'])
        lo_o, hi_o = read_member(orig, rec['member'])
        o = lo_t + rec['offset']
        count = struct.unpack_from('>H', target, o)[0]
        raw = target[o:o + 2 + 2 * count]
        original_count = struct.unpack_from('>H', orig, lo_o + rec['offset'])[0]
        if args.expect_own_count:
            original_count = count  # synthetic scratch records: the target record defines its own end
        original = orig[lo_o + rec['offset']:lo_o + rec['offset'] + 2 + 2 * original_count]
        if rec['corrupt']:
            raw = corrupt(raw, rec['corrupt'])
        # The scratch copy carries 8 bytes of the following archive bytes so a record whose
        # count was corrupted upward reads real data, as it would in the member.
        tail = target[o + 2 + 2 * count:o + 2 + 2 * count + 16].ljust(16, b'\0')
        blob = raw + tail
        if cursor - RECORDS + len(blob) > TABLE + TABLE_BYTES - RECORDS:
            raise ValueError('Batch does not fit the record region')
        table[cursor - TABLE:cursor - TABLE + len(blob)] = blob
        entry = dict(index=index, **rec, ptr=cursor, count_in_record=struct.unpack_from('>H', raw)[0],
                     original_count=original_count,
                     expect_end=cursor + 2 + 2 * original_count,
                     differs_from_japanese=raw[:2 + 2 * count] != original)
        entries.append(entry)
        cursor = (cursor + len(blob) + 3) & ~3
    if len(entries) > (RECORDS - TABLE - HEADER) // ENTRY:
        raise ValueError('Too many records for the table')
    hold_until = args.slot - args.hold_margin
    struct.pack_into('>IIII', table, 0, 0x48524e31, len(entries), args.slot, hold_until)
    struct.pack_into('>III', table, 48, args.mode, args.pre, args.clear)
    for entry in entries:
        struct.pack_into('>IIII', table, HEADER + ENTRY * entry['index'],
                         entry['ptr'], entry['style'], entry['expect_end'], 0)
    (out / 'table.bin').write_bytes(bytes(table[:cursor - TABLE]))
    (out / 'hook-literal.bin').write_bytes(struct.pack('>I', symbols['harness_frame']))
    # The v16/original chapter checkpoints still hook the trace probe at 0x06063768. Put the
    # native initializer back so the VM path cannot jump into the (now overwritten) trace blob.
    (out / 'init-literal-native.bin').write_bytes(struct.pack('>I', 0x0604caa4))
    return cue, entries, symbols, binary


def checkpoint_seconds(path):
    cycles, _frame = open(str(path) + '.clock').read().split()
    return int(cycles) / CLOCK_HZ


def run_emulator(args, cue, out, symbols, entries, binary):
    start = checkpoint_seconds(args.checkpoint or VARIANTS[args.variant]['checkpoint'])
    t_load = round(start + 1.0, 2)
    t0 = t_load + 1.0 / FPS
    frames = len(entries) * args.slot
    seconds = t0 + (frames + 180) / FPS
    shots = []
    for k in range(len(entries)):
        shots.append(t0 + (k * args.slot + args.slot - args.shot_offset + args.shot_trim) / FPS)
    shots = [round(x, 2) for x in shots]  # the runner parses %.2f; keep file names predictable
    if args.dense:
        shots = [t0 + x * args.dense for x in range(1, int((seconds - t0) / args.dense))]
    checkpoint = Path(args.checkpoint or VARIANTS[args.variant]['checkpoint'])
    shots = [round(x, 2) for x in shots]
    cmd = [RUNNER / 'ssrun', '--cue', cue, '--backend', 'stock', '--out', out / 'run',
           '--seconds', f'{seconds:.2f}', '--cart', 'extram4', '--restore', checkpoint,
           '--load', f'{CODE_BASE:#x}:{binary}@{t_load}',
           '--load', f'{TABLE:#x}:{out / "table.bin"}@{t_load}',
           '--load', f'0x06063768:{out / "init-literal-native.bin"}@{t_load}',
           '--load', f'{HOOK_LITERAL:#x}:{out / "hook-literal.bin"}@{t_load}',
           '--dump', f'{TABLE:#x}:{TABLE_BYTES}:{out / "result.bin"}',
           '--dump', f'{symbols["harness_trace_log"]:#x}:2560:{out / "log.bin"}',
           '--shot', ','.join(f'{s:.2f}' for s in shots)]
    if args.font_probe:  # replace the paired renderer + tile table that the checkpoint carries in RAM
        probe = Path(args.font_probe)
        renderer = probe / 'paired.bin'
        meta = probe / 'probe.json'  # written by prepare_stock_trace.py; older probes sit at the default base
        font_base = json.loads(meta.read_text())['font_base'] if meta.exists() else FONT_BASE
        font_end = font_base + renderer.stat().st_size
        if not (0x02400000 <= font_base and font_end <= 0x02800000):
            raise ValueError(f'{renderer} lies outside the extram4 window')
        if font_base < TABLE + TABLE_BYTES and font_end > CODE_BASE:
            raise ValueError(f'{renderer} ({font_base:#x}..{font_end:#x}) overlaps the harness code/table '
                             f'({CODE_BASE:#x}..{TABLE + TABLE_BYTES:#x})')
        cmd[cmd.index('--dump'):cmd.index('--dump')] = [
            '--load', f'{font_base:#x}:{renderer}@{t_load}',
            '--load', f'{FONT_LITERAL:#x}:{probe / "font-literal.bin"}@{t_load}',
            '--dump', f'{font_base:#x}:{(renderer.stat().st_size + 15) & ~15}:{out / "font-region.bin"}']
    if args.vdp1_dump:  # VDP1 texture area after the last record (the bulk glyph builder uploads at 0x25c0a000)
        cmd[cmd.index('--shot'):cmd.index('--shot')] = ['--dump', f'{args.vdp1_base:#x}:{args.vdp1_dump}:{out / "vdp1.bin"}']
    (out / 'command.json').write_text(json.dumps([str(c) for c in cmd], indent=2) + '\n')
    began = time.time()
    sh(cmd, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return dict(start=start, t_load=t_load, t0=t0, seconds=seconds, shots=shots,
                wall_seconds=time.time() - began)


def collect(args, out, entries, timing, symbols):
    data = (out / 'result.bin').read_bytes()
    magic, count, slot, hold, frame, index, f, frozen, reached, done, finished = \
        struct.unpack_from('>11I', data, 0)
    header = dict(magic=f'{magic:#x}', count=count, frames_run=frame, finished=finished == 0x444f4e45)
    rows = []
    shot_files = sorted((out / 'run').glob('shot_*.png'))
    names = {f'{s:05.1f}': s for s in timing['shots']}
    for entry in entries:
        base = HEADER + ENTRY * entry['index']
        (ptr, style, expect, flags, status, end, f_reached, f_done, max_cur, st_init, polls,
         init_cursor) = struct.unpack_from('>12I', data, base)
        shot = out / 'run' / f'shot_{timing["shots"][entry["index"]]:05.1f}.png'
        rows.append(dict(
            index=entry['index'], member=entry['member'], clear_frames=flags, offset=entry['offset'], style=entry['style'],
            corrupt=entry['corrupt'], differs_from_japanese=entry['differs_from_japanese'],
            count=entry['count_in_record'], original_count=entry['original_count'],
            expected_end=f'{expect:#x}', end_cursor=f'{end:#x}', end_delta_tokens=(end - expect) // 2,
            status=STATUS.get(status, str(status)),
            frames_to_expected_end=f_reached, frames_to_done=f_done, polls=polls,
            max_cursor=f'{max_cur:#x}' if max_cur else None,
            poll_state_at_init=st_init, init_cursor_ok=init_cursor == ptr,
            screenshot=str(shot.relative_to(ROOT)) if shot.exists() else None))
    font_check = None
    if args.font_probe and (out / 'font-region.bin').exists():
        loaded = (Path(args.font_probe) / 'paired.bin').read_bytes()
        after = (out / 'font-region.bin').read_bytes()
        font_check = dict(bytes=len(loaded), unchanged_after_run=after[:len(loaded)] == loaded,
                          tail_zero=not any(after[len(loaded):]))
        header['font_region'] = font_check
    raw_log = (out / 'log.bin').read_bytes()
    log = [struct.unpack_from('>I', raw_log, 4 * i)[0] for i in range(min(640, frame))]
    return header, rows, log


def mosaics(out, rows, label):
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print('Pillow missing: mosaics skipped', file=sys.stderr)
        return []
    paths = []
    for page in range(0, len(rows), 9):
        chunk = rows[page:page + 9]
        cell_w, cell_h, bar = 330, 240, 16
        sheet = Image.new('RGB', (cell_w * 3, (cell_h + bar) * 3), (20, 20, 20))
        draw = ImageDraw.Draw(sheet)
        for i, row in enumerate(chunk):
            x, y = (i % 3) * cell_w, (i // 3) * (cell_h + bar)
            color = (120, 255, 120) if row['status'] == 'ok' else (255, 90, 90)
            text = f'{label} {row["member"]}:{row["offset"]} {row["status"]}'
            if row['corrupt']:
                text += f' [{row["corrupt"]}]'
            draw.text((x + 3, y + 2), text, fill=color)
            if row['screenshot']:
                img = Image.open(ROOT / row['screenshot']).convert('RGB')
                sheet.paste(img.crop((0, 0, cell_w, cell_h)), (x, y + bar))
        path = out / f'mosaic-{label}-{page // 9 + 1}.png'
        sheet.save(path)
        paths.append(str(path.relative_to(ROOT)))
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--variant', choices=sorted(VARIANTS), required=True,
                        help='ja: original image + Japanese checkpoint; en: localized v16 image + checkpoint')
    parser.add_argument('--image', help='override the CUE for the variant')
    parser.add_argument('--checkpoint', type=Path, help='override the .mcs (keep its .clock beside it)')
    parser.add_argument('--scenario', help='SCENARIO.DAT supplying the records (default: variant)')
    parser.add_argument('--record', action='append', default=[],
                        help='MEMBER:OFFSET[:STYLE], repeatable or comma separated')
    parser.add_argument('--preset', choices=['acceptance', 'v16'],
                        help='acceptance: member 114 + guard records; v16: all 56 traced v16 calls')
    parser.add_argument('--expect-own-count', action='store_true',
                        help='use the target record\'s own token count as the expected end (scratch '
                             'SCENARIO.DAT with synthetic records that have no Japanese counterpart)')
    parser.add_argument('--corrupt', action='append', default=[],
                        help='MEMBER:OFFSET:KIND, KIND in count+1, count-1, drop:N, dropkeep:N (scratch copy)')
    parser.add_argument('--mode', type=int, choices=[0, 1], default=0,
                        help='argument for the native poll 0x0604cbaa (0: opcode 20, 1: opcode 22)')
    parser.add_argument('--pre', type=int, default=0,
                        help='tokens still unconsumed when the screenshot hold starts (0 disables the hold)')
    parser.add_argument('--clear', type=int, choices=[0, 1, 2], default=1,
                        help='between records: 0 nothing, 1 release glyph sprites (default), 2 also close/re-open the window')
    parser.add_argument('--slot', type=int, default=180, help='hook frames per record')
    parser.add_argument('--shot-offset', type=int, default=12, help='screenshot this many hook frames before the slot ends')
    parser.add_argument('--hold-margin', type=int, default=40,
                        help='with --pre: frames before slot end at which a held record resumes')
    parser.add_argument('--shot-trim', type=int, default=0, help='frames added to the screenshot time')
    parser.add_argument('--vdp1-dump', type=int, default=0, metavar='BYTES',
                        help='also dump BYTES of VDP1 VRAM from 0x25c0a000 to OUT/vdp1.bin after the run')
    parser.add_argument('--font-probe', type=Path,
                        help='stock-probe directory from prepare_stock_trace.py --paired-font (paired.bin, font-literal.bin): '
                             'its renderer and tile table replace the one in the checkpoint RAM (needed for any pack '
                             'other than v16, whose tiles the checkpoint carries). Must match --scenario.')
    parser.add_argument('--vdp1-base', type=lambda v: int(v, 0), default=0x05c0a000,
                        help='start address of the --vdp1-dump window (default 0x05c0a000; 0x05c00000 includes the command table)')
    parser.add_argument('--dense', type=float, default=0, help='debug: screenshot every N emulated seconds')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    out = args.out if args.out.is_absolute() else ROOT / args.out
    out.mkdir(parents=True, exist_ok=False)
    styles = style_table()
    records = parse_records(args, styles)
    cue, entries, symbols, binary = build_batch(args, records, out)
    timing = run_emulator(args, cue, out, symbols, entries, binary)
    header, rows, log = collect(args, out, entries, timing, symbols)
    summary = dict(
        variant=args.variant, image=str(cue), records=len(rows), slot_frames=args.slot,
        passed=sum(r['status'] == 'ok' for r in rows), header=header, timing=timing, results=rows,
        mosaics=mosaics(out, rows, args.variant),
        proves='The game native message initializer and per-frame message poll consume each scratch record '
               'to the same end cursor as the Japanese record would, and render it, from one saved state.',
        does_not_prove='Route reachability, record order, VM cursor/branch sync beyond the message, '
                       'opcode 21/22 key-wait states, nested dynamic-name contents beyond the saved '
                       'state, hardware or SAROO behaviour.')
    (out / 'results.json').write_text(json.dumps(summary, indent=2) + '\n')
    (out / 'state-log.json').write_text(json.dumps([[v >> 24, f'{v & 0xffffff | 0x20000000:#x}'] for v in log]) + '\n')
    for row in rows:
        print(f'{args.variant} {row["member"]}:{row["offset"]:<5} style {row["style"]} {row["status"]:<12} '
              f'end {row["end_cursor"]} expect {row["expected_end"]} (delta {row["end_delta_tokens"]} tokens) '
              f'reached@{row["frames_to_expected_end"]} done@{row["frames_to_done"]}')
    print(f'{summary["passed"]}/{len(rows)} ok, wall {timing["wall_seconds"]:.1f}s, '
          f'{summary["records"] / timing["wall_seconds"]:.2f} records/s; {out / "results.json"}')


if __name__ == '__main__':
    main()
