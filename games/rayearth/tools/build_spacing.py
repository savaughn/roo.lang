#!/usr/bin/env python3
"""Add proportional dialogue to a completed GS-9018 V1.007 translation pack."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
from eng_fmap import combine_replacements, parse_pack, serialize_pack, _decode_fmap_runs
from saturn_disc import Disc
from text_rebuild import rebuild
from toolchain import tool

PACK_MARKER = b'GS-9018 V1.007 RVW1'
HOOK = 0x0603be34
ORIGINAL = bytes.fromhex('2fe660532fd66e434f2264e3')


def replacement_sectors(pack):
    version, sections = parse_pack(pack)
    if version != 2 or b'FMAP' not in sections:
        raise ValueError('Spacing requires a completed FMAP v2 text pack')
    return {fad + i: data[i * 2048:(i + 1) * 2048]
            for fad, count, _, data in _decode_fmap_runs(sections[b'FMAP'])
            for i in range(count)}


def install_renderer(pack, disc, out):
    version, sections = parse_pack(pack)
    if b'RVWF' in sections:
        raise ValueError('This pack already contains a text renderer')
    if disc.identity()[0].decode('ascii').split() != ['GS-9018', 'V1.007']:
        raise ValueError('Spacing renderer only supports GS-9018 V1.007')
    _, first_fad, first_size = disc.first()
    executable = disc.file_bytes(first_fad, first_size)
    # Source-verified interpreter callers: cursor remains at caller @r15;
    # short and extended glyph calls return to c028 and c088 respectively.
    for address, expected in (
        (0x0603c004, '2f32'),
        (0x0603c014, '84f469e36503655c859d6703859c6603bf0664e3'),
        (0x0603c064, '84f4600c61f2650375e5451871012f12859d71ff61106703859c611c351c6603bed664e3'),
    ):
        offset = address - 0x06004000
        if executable[offset:offset + len(bytes.fromhex(expected))] != bytes.fromhex(expected):
            raise ValueError('Word-wrap interpreter caller differs from GS-9018 V1.007')
    load, length = struct.unpack_from('<II', sections[b'BLOB'])
    if load != 0x02800000 or length != len(sections[b'BLOB']) - 8:
        raise ValueError('Invalid runtime BLOB')
    runtime = sections[b'BLOB'][8:]
    start = load + (length + 3) // 4 * 4
    linker = out / 'text.ld'
    linker.write_text('OUTPUT_FORMAT("elf32-sh")\nENTRY(_text_glyph)\n'
                      f'SECTIONS {{ . = 0x{start:x}; '
                      '.text : { *(.text*) *(.rodata*) } '
                      '.data : { *(.data*) } .bss : { *(.bss*) } }\n')
    elf, binary = out / 'text.elf', out / 'text.bin'
    subprocess.run([str(tool('gcc')), '-m2', '-Os', '-std=c99', '-fno-builtin',
                    '-nostartfiles', '-nostdlib', '-T', str(linker),
                    str(ROOT / 'games/rayearth/movie-runtime/text.c'),
                    str(ROOT / 'games/rayearth/movie-runtime/text_entry.S'), '-o', str(elf)], check=True)
    subprocess.run([str(tool('objcopy')), '-O', 'binary', str(elf), str(binary)], check=True)
    symbols = subprocess.check_output([str(tool('nm')), '-n', str(elf)], text=True)
    address = int(next(line.split()[0] for line in symbols.splitlines()
                       if line.endswith(' _text_glyph')), 16)
    code = binary.read_bytes()
    if not start <= address < start + len(code):
        raise ValueError('Renderer entry is outside the appended code')
    runtime = runtime.ljust(start - load, b'\0') + code
    if len(runtime) > 0x800000:
        raise ValueError('Renderer exceeds pack RAM')
    # The movie core's independent loaded-region bound must grow when this
    # separately linked module is appended. The subtitle table extent stays put.
    edit = json.loads(sections.get(b'EDIT', b'{}'))
    if 'blob_size_offset' in edit:
        pos = edit['blob_size_offset']
        if not isinstance(pos, int) or pos < 0 or pos % 4 or pos + 4 > length:
            raise ValueError('Invalid movie BLOB size relocation')
        runtime = bytearray(runtime)
        struct.pack_into('>I', runtime, pos, len(runtime))
    sections[b'BLOB'] = struct.pack('<II', load, len(runtime)) + runtime
    sections[b'RVWF'] = PACK_MARKER
    _, first_fad, first_size = disc.first()
    load_address = struct.unpack_from('>I', disc.ip, 0xf0)[0]
    offset = HOOK - load_address
    if not 0 <= offset <= first_size - len(ORIGINAL):
        raise ValueError('Renderer hook is outside the first executable')
    fad, pos = first_fad + offset // 2048, offset % 2048
    sector = bytearray(replacement_sectors(pack).get(fad, disc.read(fad)))
    if sector[pos:pos + len(ORIGINAL)] != ORIGINAL:
        raise ValueError('Renderer hook original bytes differ from GS-9018 V1.007')
    # PC-relative literal, indirect jump, delay-slot NOP, aligned destination.
    sector[pos:pos + 12] = bytes.fromhex('d001402b00090009') + struct.pack('>I', address)
    updated = serialize_pack(sections, version)
    return combine_replacements(updated, {fad: bytes(sector)}, disc), {
        'hook': HOOK, 'entry': address, 'rendererSha256': sha256(code).hexdigest(),
        'runtimeBytes': len(runtime), 'hookFad': fad,
    }


def build(args):
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    destination = out / args.base.name
    if destination.exists():
        raise ValueError(f'Output already exists: {destination}')
    original = args.base.read_bytes()
    project = json.loads(args.project.read_bytes())
    sectors = replacement_sectors(original)
    replacements, audits = {}, []
    selected = set()
    with Disc(args.image) as disc:
        files = {name.upper(): (fad, size) for name, fad, size in disc.files()}
        for source in project['textSources']:
            if source['identity'].split() != ['GS-9018', 'V1.007']:
                raise ValueError('Project text belongs to another revision')
            names = sorted({row['file'] for row in source['rows'] if row.get('text', '').strip()})
            for name in names:
                if name in selected:
                    raise ValueError(f'Duplicate text file: {name}')
                selected.add(name)
                fad, size = files[name]
                data = disc.file_bytes(fad, size)
                packed = b''.join(sectors.get(at, disc.read(at))
                                  for at in range(fad, fad + (size + 2047) // 2048))
                baseline, _ = rebuild(data, source, name)
                if baseline != packed[:size]:
                    raise ValueError(f'{name}: project differs from completed pack')
                fresh, audit = rebuild(data, source, name, proportional=True)
                audits.append(audit)
                for offset in range(0, size, 2048):
                    chunk = fresh[offset:offset + 2048]
                    replacements[fad + offset // 2048] = chunk + packed[offset + len(chunk):offset + 2048]
                print(f'{len(audits)} {name}: {audit["translatedRows"]} rows', flush=True)
        if not audits:
            raise ValueError('Project has no translated game text')
        combined = combine_replacements(original, replacements, disc)
        combined, runtime = install_renderer(combined, disc, out)
    candidate = out / 'candidate.lang'
    with candidate.open('xb') as fp:
        fp.write(combined)
    subprocess.run([sys.executable, str(ROOT / 'tools/trans'), 'check',
                    str(candidate), str(args.image)], check=True)
    candidate.rename(destination)
    audit = {'baseSha256': sha256(original).hexdigest(),
             'projectSha256': sha256(args.project.read_bytes()).hexdigest(),
             'packSha256': sha256(combined).hexdigest(),
             'translatedRows': sum(file['translatedRows'] for file in audits),
             'files': audits, 'renderer': runtime}
    (out / 'audit.json').write_text(json.dumps(audit, indent=2) + '\n')
    print(destination)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--base', type=Path, required=True)
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    build(parser.parse_args())
