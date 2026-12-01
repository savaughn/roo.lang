"""Executable translation packs: contributors own the entire SH-2 program.

No game registry, adapter schema, renderer or localization layout is required.
ELF loading and packaging implement only the existing firmware boot boundary.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile

from eng_fmap import combine_replacements, parse_pack, serialize_pack, validate_replacements
from saturn_disc import Disc
from toolchain import tool

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / 'sdk'
BASE = 0x02800000
LIMIT = 0x800000
BOOT_MAGIC = 0x524f4f31
BOOT_SIZE = 48


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def _span(data, offset, size, label):
    if offset < 0 or size < 0 or offset > len(data) or size > len(data) - offset:
        raise ValueError(f'ELF {label} outside file')
    return data[offset:offset + size]


def read_elf(data):
    """Flatten a fully linked big-endian SH-2 ELF, including zeroed BSS.

    Program headers define loaded bytes. Section/symbol information is optional;
    stripped custom executables work without any SDK-defined symbol. Firmware
    always jumps to BASE, so relocated/shared executables are not supported.
    """
    if len(data) < 52 or data[:7] != b'\x7fELF\x01\x02\x01':
        raise ValueError('expected a 32-bit big-endian ELF executable')
    (kind, machine, version, entry, phoff, shoff, flags, ehsize, phentsize,
     phnum, shentsize, shnum, shstr) = struct.unpack_from('>HHIIIIIHHHHHH', data, 16)
    if kind != 2 or machine != 42 or version != 1 or entry != BASE or ehsize != 52:
        raise ValueError('ELF must be an SH executable with entry at 0x02800000')
    # GAS can mark assembly that uses only the SH-1 subset as EF_SH1 (1),
    # even with -m2. Both SH-1 and SH-2 instructions execute on Saturn.
    if flags & 31 not in (1, 2):
        raise ValueError('ELF instruction set must be SH-1/SH-2 compatible')
    if phentsize != 32 or not 1 <= phnum <= 128:
        raise ValueError('invalid ELF program headers')
    _span(data, phoff, phnum * phentsize, 'program headers')
    segments, end, executable_entry = [], BASE, False
    for i in range(phnum):
        typ, offset, address, physical, filesz, memsz, perms, align = struct.unpack_from('>IIIIIIII', data, phoff + i * 32)
        if typ in (2, 3):
            raise ValueError('dynamic ELF loading is unsupported; link a freestanding executable')
        if typ != 1:
            continue
        if filesz > memsz or address != physical:
            raise ValueError('invalid ELF load segment')
        source = _span(data, offset, filesz, 'load segment')
        if not memsz:
            continue
        if address < BASE or address > BASE + LIMIT or memsz > BASE + LIMIT - address:
            raise ValueError('ELF load segment exceeds the 8 MiB firmware BLOB window')
        if align not in (0, 1) and (align & (align - 1) or address % align != offset % align):
            raise ValueError('invalid ELF segment alignment')
        if any(address < a + n and address + memsz > a for a, n, _ in segments):
            raise ValueError('overlapping ELF load segments')
        segments.append((address, memsz, source))
        end = max(end, address + memsz)
        if perms & 1 and address <= entry < address + filesz:
            executable_entry = True
    if not segments or not executable_entry:
        raise ValueError('ELF entry is not in executable file-backed memory')
    blob = bytearray(end - BASE)
    for address, _, source in segments:
        blob[address - BASE:address - BASE + len(source)] = source
    symbols = {}
    if shoff or shnum:
        if not shoff or not 1 <= shnum <= 65535 or shentsize != 40 or shstr >= shnum:
            raise ValueError('invalid ELF section headers')
        _span(data, shoff, shnum * 40, 'section headers')
        sections = [struct.unpack_from('>IIIIIIIIII', data, shoff + i * 40) for i in range(shnum)]
        for section in sections:
            _, typ, attrs, address, offset, size, link, info, _, entsize = section
            if typ != 8:
                _span(data, offset, size, 'section')
            if attrs & 2 and size and not any(a <= address and address + size <= a + n for a, n, _ in segments):
                raise ValueError('allocated ELF section is outside load segments')
            if typ in (4, 9) and (info == 0 or info >= shnum or sections[info][2] & 2):
                raise ValueError('unresolved ELF relocations; fully link the program first')
            if typ not in (2, 11):
                continue
            if entsize != 16 or size % 16 or link >= shnum or sections[link][1] != 3:
                raise ValueError('invalid ELF symbol table')
            strings = _span(data, sections[link][4], sections[link][5], 'symbol strings')
            for at in range(offset, offset + size, 16):
                name, value, symbol_size, binding, _, section_index = struct.unpack_from('>IIIBBH', data, at)
                if name >= len(strings):
                    raise ValueError('ELF symbol name outside string table')
                nul = strings.find(b'\0', name)
                if nul < 0:
                    raise ValueError('unterminated ELF symbol name')
                text = strings[name:nul].decode('utf-8')
                if section_index == 0:
                    if text and binding >> 4 == 1:
                        raise ValueError(f'unresolved ELF symbol: {text}')
                    continue
                if text and binding >> 4 in (1, 2):
                    if text in symbols and symbols[text] != (value, symbol_size):
                        raise ValueError('ambiguous ELF global symbol')
                    symbols[text] = value, symbol_size
    return blob, symbols


def fingerprint(disc):
    identity, ip_crc = disc.identity()
    name, fad, size = disc.first()
    if not 12 <= size <= 0x2000000:
        raise ValueError('first-read size outside firmware bounds')
    load = struct.unpack_from('>I', disc.ip, 0xf0)[0]
    return {'format': 'roo-disc-target', 'version': 1,
            'identity_hex': identity.hex(), 'ip_crc32': ip_crc,
            'first_read': {'name': name, 'fad': fad, 'size': size,
                           'sha256': sha256(disc.file_bytes(fad, size)), 'load_address': load}}


def identify(args):
    with Disc(args.image) as disc:
        result = fingerprint(disc)
    text = json.dumps(result, indent=2) + '\n'
    if args.output:
        with Path(args.output).open('x', encoding='utf-8') as fp:
            fp.write(text)
    else:
        print(text, end='')
    return result


def compile_program(args):
    """Optional build convenience. Any other compiler may produce the input ELF."""
    target = Path(args.output).resolve()
    if target.exists() or target.with_suffix('.build.json').exists():
        raise FileExistsError('ELF or build audit already exists')
    target.parent.mkdir(parents=True, exist_ok=True)
    sources = [Path(p).resolve() for p in args.sources]
    if not sources or len(set(sources)) != len(sources):
        raise ValueError('provide unique C/assembly source files')
    if not args.no_startup:
        sources = [SDK / 'src/start.S', SDK / 'src/helpers.c', *sources]
    linker = Path(args.linker).resolve() if args.linker else SDK / 'roo.ld'
    if not linker.is_file():
        raise ValueError('linker script does not exist')
    for source in sources:
        if source.suffix not in ('.c', '.S', '.s') or not source.is_file():
            raise ValueError(f'missing/unsupported source file: {source}')
    cc = tool('gcc')
    commands = []
    def run(argv):
        commands.append(list(map(str, argv)))
        subprocess.run(commands[-1], check=True)
    with tempfile.TemporaryDirectory(prefix='roo-compile-', dir=target.parent) as temp:
        temp = Path(temp)
        objects = []
        for i, source in enumerate(sources):
            obj = temp / f'{i}.o'
            run([cc, '-m2', '-Os', '-std=c99', '-ffreestanding', '-fno-builtin',
                 '-Wall', '-Wextra', '-I', SDK / 'include', '-c', source, '-o', obj])
            objects.append(obj)
        elf = temp / 'program.elf'
        run([cc, '-m2', '-nostartfiles', '-nostdlib', '-T', linker,
             *objects, '-lgcc', '-o', elf])
        data = elf.read_bytes()
        blob, _ = read_elf(data)
        with target.open('xb') as fp:
            fp.write(data)
    audit = {'format': 'roo-executable-build', 'version': 1,
             'elf_sha256': sha256(data), 'blob_size': len(blob),
             'sdk_startup': not args.no_startup,
             'sources': [{'path': str(p), 'sha256': sha256(p.read_bytes())} for p in sources],
             'linker': {'path': str(linker), 'sha256': sha256(linker.read_bytes())},
             'commands': commands}
    with target.with_suffix('.build.json').open('x', encoding='utf-8') as fp:
        json.dump(audit, fp, indent=2); fp.write('\n')
    print(f'{target}: SH-2 ELF, {len(blob)} BLOB bytes, SHA256 {sha256(data)}')
    return audit


def init_project(args):
    destination = Path(args.directory).resolve()
    if destination.exists():
        raise FileExistsError('project directory already exists')
    # Read/validate the source before creating any project output.
    with Disc(args.image) as disc:
        target = fingerprint(disc)
    destination.mkdir(parents=True)
    (destination / 'translation.c').write_bytes((SDK / 'examples/translation.c').read_bytes())
    (destination / 'target.json').write_text(json.dumps(target, indent=2) + '\n')
    (destination / 'build.py').write_text('''#!/usr/bin/env python3
"""Build this contributor-owned translation executable; no adapter required."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

p = argparse.ArgumentParser()
p.add_argument('--image', required=True, help='exact matching local game image')
p.add_argument('--out', type=Path, default=Path('build'))
a = p.parse_args()
project = Path(__file__).resolve().parent
# ROO_LANG can point at another SDK checkout after moving this project.
roo = Path(os.environ.get('ROO_LANG', ''' + repr(str(ROOT)) + '''))
out = a.out.resolve()
out.mkdir(parents=True, exist_ok=True)
subprocess.run([sys.executable, str(roo / 'tools/trans'), 'compile',
                str(project / 'translation.c'), '-o', str(out / 'translation.elf')], check=True)
subprocess.run([sys.executable, str(roo / 'tools/trans'), 'pack',
                '--elf', str(out / 'translation.elf'), '--image', a.image,
                '--target', str(project / 'target.json'),
                '-o', str(out / 'translation.lang')], check=True)
''')
    (destination / 'README.md').write_text('''# Translation executable project

This is a boot smoke test until you implement your game's translation.
Own the C/assembly, translated assets and build process in this directory.
Use the SDK startup or supply your own executable entry; no adapter or renderer
schema is required. Firmware code does not need to change for this game.

Set CROSS_COMPILE to your SH-2 toolchain prefix, then run from this directory:

    python3 build.py --image '/path/to/exact-game.cue' --out build

Existing outputs are never overwritten. Use a new --out directory to rebuild.
Replace translation.c with your verified game-specific implementation; extend
build.py or use your own build system to compile/link any required assets.
ROO_LANG can select another SDK checkout after moving this project.
Read sdk/README.md in that checkout for boot rules and optional helpers.
Record source evidence, exact pack hashes, and host/emulator/hardware results.
''')
    print(destination)


def _assignments(values, label):
    result = {}
    for value in values or []:
        key, sep, path = value.partition('=')
        if not key or not sep or not path or key in result:
            raise ValueError(f'{label} expects unique NAME=PATH values')
        result[key] = Path(path).resolve()
    return result


def _replacements(disc, values):
    files = {name: (fad, size) for name, fad, size in disc.files()} if values else {}
    sectors, audit = {}, []
    for name, path in values.items():
        if name not in files:
            raise ValueError(f'replacement file not on disc: {name}')
        fad, size = files[name]
        data = path.read_bytes()
        if len(data) != size:
            raise ValueError(f'replacement must preserve allocation/size: {name}')
        original = disc.file_bytes(fad, size)
        for i in range((size + 2047) // 2048):
            old = disc.read(fad + i)
            new = bytearray(old)
            n = min(2048, size - i * 2048)
            new[:n] = data[i * 2048:i * 2048 + n]
            if new != old:
                if fad + i in sectors:
                    raise ValueError('overlapping replacement allocations')
                sectors[fad + i] = bytes(new)
        audit.append({'file': name, 'path': str(path), 'source_sha256': sha256(original), 'localized_sha256': sha256(data)})
    return sectors, audit


def pack_program(args, check_pack):
    target = Path(args.output).resolve()
    if target.exists() or target.with_suffix('.audit.json').exists():
        raise FileExistsError('pack or audit output already exists')
    elf = Path(args.elf).resolve()
    elf_data = elf.read_bytes()
    blob, symbols = read_elf(elf_data)
    boot_symbols = [symbols[n][0] for n in ('_roo_boot_info', 'roo_boot_info') if n in symbols]
    if len(set(boot_symbols)) > 1:
        raise ValueError('ambiguous SDK boot-info symbol')
    boot = boot_symbols[0] - BASE if boot_symbols else None
    if boot is not None:
        if (boot < 0 or boot % 4 or boot + BOOT_SIZE > len(blob)
                or struct.unpack_from('>II', blob, boot) != (BOOT_MAGIC, BOOT_SIZE)):
            raise ValueError('invalid SDK boot-info object')
    extra = _assignments(getattr(args, 'section', []), '--section')
    files = _assignments(getattr(args, 'file', []), '--file')
    if any(len(tag) != 4 or not all(32 <= ord(c) <= 126 for c in tag) or tag in ('MTCH', 'ENTR', 'BLOB', 'DISC') for tag in extra):
        raise ValueError('extra sections need unique printable four-byte tags; boot sections are reserved')
    physical = getattr(args, 'physical_disc', False)
    if physical and (files or any(tag in extra for tag in ('FILE', 'FMAP', 'CUES'))):
        raise ValueError('physical-disc packs cannot depend on sector replacements or MCU cues')
    with Disc(args.image) as disc:
        observed = fingerprint(disc)
        if getattr(args, 'target', None):
            expected = json.loads(Path(args.target).read_text())
            if expected != observed:
                raise ValueError('disc does not match recorded target fingerprint')
        first = observed['first_read']
        fad, size, address = first['fad'], first['size'], first['load_address']
        offset = getattr(args, 'entry_offset', 0)
        if (type(offset) is not int or offset < 0 or offset + 12 > size or offset % 2
                or offset % 2048 > 2036 or not 0x06000000 <= address + offset <= 0x060ffff4):
            raise ValueError('game entry outside firmware boot bounds')
        original = disc.file_bytes(fad, size)
        if boot is not None:
            struct.pack_into('>II', blob, boot + 8, address + offset, len(blob))
            blob[boot + 16:boot + 28] = original[offset:offset + 12]
            struct.pack_into('>I', blob, boot + 28, 0)
            blob[boot + 32:boot + 48] = bytes(16)
        import zlib
        identity = bytes.fromhex(observed['identity_hex'])
        parts = {b'MTCH': identity + struct.pack('<IIII', observed['ip_crc32'], zlib.crc32(original), fad, size),
                 b'ENTR': struct.pack('<IHHI', fad + offset // 2048, offset % 2048, 0, address + offset) + original[offset:offset + 12],
                 b'BLOB': struct.pack('<II', BASE, len(blob)) + bytes(blob)}
        for tag, path in extra.items():
            parts[tag.encode('ascii')] = path.read_bytes()
        version = 2 if b'FMAP' in parts else 1
        if b'FMAP' in parts and b'FILE' in parts:
            raise ValueError('cannot combine FILE and FMAP')
        if physical:
            parts[b'DISC'] = struct.pack('<I', boot + 28 if boot is not None else 0xffffffff)
        data = serialize_pack(parts, version)
        sectors, file_audit = _replacements(disc, files)
        if sectors:
            data = combine_replacements(data, sectors, disc)
        version, sections = parse_pack(data)
        if b'CUES' in sections:
            cues = sections[b'CUES']
            if len(cues) < 8:
                raise ValueError('invalid firmware CUES header')
            cue_offset, count = struct.unpack_from('<II', cues)
            if (count > 64 or len(cues) != 8 + count * 12 or len(blob) < 8
                    or cue_offset > len(blob) - 8):
                raise ValueError('invalid firmware CUES bounds')
            for i in range(count):
                start, end, cue = struct.unpack_from('<III', cues, 8 + i * 12)
                if start >= end or not cue:
                    raise ValueError('invalid firmware CUES range')
        validate_replacements(sections, version, disc, fad + offset // 2048)
        # The compiler's code/data are opaque: no required subtitle, hook,
        # adapter, translation table, or SDK symbol is interpreted here.
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='roo-pack-', dir=target.parent) as temp:
            candidate = Path(temp) / 'candidate.lang'
            candidate.write_bytes(data)
            check_pack(argparse.Namespace(pack=candidate, image=args.image, disc=disc))
        audit = {'format': 'roo-executable-pack', 'version': 1,
                 'elf': str(elf), 'elf_sha256': sha256(elf_data), 'target': observed,
                 'pack_sha256': sha256(data), 'blob_size': len(blob),
                 'sdk_boot_info_offset': boot, 'entry_offset': offset,
                 'physical_disc_declared': physical, 'replacements': file_audit,
                 'sections': {tag.decode('ascii'): sha256(payload) for tag, payload in sections.items()},
                 'verification': {'disc_check': True, 'emulator': False, 'hardware': False}}
        with target.open('xb') as fp:
            fp.write(data)
        with target.with_suffix('.audit.json').open('x', encoding='utf-8') as fp:
            json.dump(audit, fp, indent=2); fp.write('\n')
    print(f'{target}: SHA256 {sha256(data)}')
    return audit
