"""Versioned, game-independent localization package compiler.

Adapters supply checked revision facts and source callbacks; localized files,
subtitles and relocated assets feed the existing firmware SRTR container.
No executable commands or game registry are embedded in the manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import tomllib

from eng_fmap import combine_replacements, parse_pack, serialize_pack
from saturn_disc import Disc
from toolchain import tool

ROOT = Path(__file__).resolve().parents[1]
BASE = 0x02800000
LIMIT = 0x800000


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def integer(value, label, minimum=0, maximum=0xffffffff):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f'{label} must be an integer in {minimum}..{maximum}')
    return value


def digest(value, label):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9a-f]{64}', value):
        raise ValueError(f'{label} must be a lowercase SHA-256 digest')
    return value


def identifier(value, label):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', value):
        raise ValueError(f'{label} must be a C identifier')
    return value


def fields(table, allowed, required, label):
    if not isinstance(table, dict) or set(table) - set(allowed) or set(required) - set(table):
        raise ValueError(f'invalid {label} fields (allowed: {", ".join(allowed)})')


def load_adapter(path):
    path = Path(path).resolve()
    spec = tomllib.loads(path.read_text(encoding='utf-8'))
    fields(spec, ('format', 'version', 'game', 'runtime', 'target', 'subtitles',
                  'asset', 'hook', 'replacement'),
           ('format', 'version', 'game', 'runtime', 'target'), 'game adapter')
    if spec['format'] != 'roo-game-adapter' or type(spec['version']) is not int or spec['version'] != 1:
        raise ValueError('unsupported game adapter format/version')
    game = spec['game']
    fields(game, ('id', 'identity', 'ip_crc32', 'first_read_sha256'),
           ('id', 'identity', 'ip_crc32', 'first_read_sha256'), 'game')
    if not isinstance(game['id'], str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]*', game['id']):
        raise ValueError('game.id must be a stable lowercase source ID')
    if not isinstance(game['identity'], str) or len(game['identity'].encode('ascii')) != 16:
        raise ValueError('game.identity must be the exact 16 ASCII product/version bytes')
    integer(game['ip_crc32'], 'game.ip_crc32')
    digest(game['first_read_sha256'], 'game.first_read_sha256')
    runtime = spec['runtime']
    fields(runtime, ('sources', 'install'), ('sources', 'install'), 'runtime')
    if not isinstance(runtime['sources'], list) or not all(isinstance(s, str) and s for s in runtime['sources']):
        raise ValueError('runtime.sources must be a list of local C/assembly paths')
    identifier(runtime['install'], 'runtime.install')
    target = spec['target']
    fields(target, ('media',), ('media',), 'target')
    modes = target['media']
    if (not isinstance(modes, list) or not modes
            or any(not isinstance(m, str) or m not in ('image', 'physical-disc') for m in modes)
            or len(set(modes)) != len(modes)):
        raise ValueError('target.media must contain image and/or physical-disc')
    if 'physical-disc' in modes and spec.get('replacement'):
        raise ValueError('physical-disc packages cannot depend on sector replacements')
    if 'subtitles' in spec:
        sub = spec['subtitles']
        fields(sub, ('abi', 'renderer', 'clock_hz', 'max_active_players', 'movies'),
               ('abi', 'renderer', 'clock_hz', 'max_active_players', 'movies'), 'subtitles')
        if type(sub['abi']) is not int or sub['abi'] != 1 or type(sub['max_active_players']) is not int or sub['max_active_players'] != 1:
            raise ValueError('only subtitle adapter ABI 1 with one active player is supported')
        if not isinstance(sub['renderer'], str) or not sub['renderer']:
            raise ValueError('subtitles.renderer must identify the backend contract')
        movies = sub['movies']
        if (not isinstance(movies, list) or not movies
                or not all(isinstance(m, str) and re.fullmatch(r'[A-Z0-9_.-]{1,15}', m) for m in movies)
                or len(set(movies)) != len(movies)):
            raise ValueError('subtitles.movies must declare unique exact runtime movie names')
        if type(sub['clock_hz']) not in (int, float) or not 0 < sub['clock_hz'] <= 1000:
            raise ValueError('subtitles.clock_hz outside 0..1000')
    for key in ('asset', 'hook', 'replacement'):
        if key in spec and (not isinstance(spec[key], list) or not all(isinstance(x, dict) for x in spec[key])):
            raise ValueError(f'{key} must be an array of tables')
    asset_ids, replacement_ids = set(), set()
    for asset in spec.get('asset', []):
        fields(asset, ('id', 'offset', 'length', 'alignment', 'sha256'), ('id',), 'adapter asset')
        identifier(asset['id'], 'asset.id')
        if asset['id'] in asset_ids:
            raise ValueError('duplicate adapter asset ID')
        asset_ids.add(asset['id'])
        integer(asset.get('offset', 0), 'asset.offset')
        if 'length' in asset:
            integer(asset['length'], 'asset.length', 1, LIMIT)
        alignment = integer(asset.get('alignment', 4), 'asset.alignment', 1, 2048)
        if alignment & (alignment - 1):
            raise ValueError('asset alignment must be a power of two')
        if 'sha256' in asset:
            digest(asset['sha256'], 'asset.sha256')
    for replacement in spec.get('replacement', []):
        fields(replacement, ('id', 'file', 'source_sha256'),
               ('id', 'file', 'source_sha256'), 'adapter replacement')
        identifier(replacement['id'], 'replacement.id')
        if replacement['id'] in replacement_ids:
            raise ValueError('duplicate adapter replacement ID')
        replacement_ids.add(replacement['id'])
        if not isinstance(replacement['file'], str) or not replacement['file']:
            raise ValueError('replacement.file must identify an exact disc file')
        digest(replacement['source_sha256'], 'replacement.source_sha256')
    return path, spec


def load_manifest(path):
    """Contributors reference an adapter and provide data; integration stays there."""
    path = Path(path).resolve()
    inputs = tomllib.loads(path.read_text(encoding='utf-8'))
    fields(inputs, ('format', 'version', 'adapter', 'subtitles', 'track', 'asset', 'replacement'),
           ('format', 'version', 'adapter'), 'localization input')
    if inputs['format'] != 'roo-localization' or type(inputs['version']) is not int or inputs['version'] != 1:
        raise ValueError('unsupported localization input format/version')
    if not isinstance(inputs['adapter'], str) or not inputs['adapter']:
        raise ValueError('localization input needs a game adapter path')
    adapter, spec = load_adapter(path.parent / inputs['adapter'])
    for key in ('asset', 'replacement'):
        supplied = inputs.get(key, [])
        if not isinstance(supplied, list):
            raise ValueError(f'localization {key} must be an array of tables')
        paths = {}
        for item in supplied:
            fields(item, ('id', 'path'), ('id', 'path'), f'localized {key}')
            name = identifier(item['id'], f'{key}.id')
            if name in paths or not isinstance(item['path'], str) or not item['path']:
                raise ValueError(f'duplicate ID or invalid path for localized {key}')
            paths[name] = str((path.parent / item['path']).resolve())
        declared = spec.get(key, [])
        declared_ids = [identifier(item.get('id'), f'adapter {key}.id') for item in declared]
        if len(set(declared_ids)) != len(declared_ids) or set(paths) - set(declared_ids):
            raise ValueError(f'duplicate adapter ID or undeclared localized {key}')
        for item in declared:
            if item['id'] in paths:
                item['path'] = paths[item['id']]
    if 'track' in inputs and 'subtitles' in inputs:
        raise ValueError('use track inputs or a combined subtitles CSV, not both')
    if 'track' in inputs:
        if 'subtitles' not in spec or not isinstance(inputs['track'], list) or not inputs['track']:
            raise ValueError('tracks need an adapter subtitle capability')
        for track in inputs['track']:
            fields(track, ('id', 'movie', 'path'), ('id', 'movie', 'path'), 'subtitle track')
            if not isinstance(track['path'], str) or not track['path']:
                raise ValueError('track.path must be a CSV file path')
        spec['subtitles']['tracks'] = inputs['track']
        spec['subtitles']['input_directory'] = str(path.parent)
    if 'subtitles' in inputs:
        if 'subtitles' not in spec or not isinstance(inputs['subtitles'], str) or not inputs['subtitles']:
            raise ValueError('localization subtitles require an adapter subtitle capability and CSV path')
        spec['subtitles']['script'] = str((path.parent / inputs['subtitles']).resolve())
    return path, adapter, spec


def requirements(path):
    """Public contributor contract; no firmware addresses or hook internals."""
    _, spec = load_adapter(path)
    result = {'format': 'roo-localization-requirements', 'version': 1,
              'game': {'id': spec['game']['id'], 'identity': spec['game']['identity']},
              'media': spec['target']['media'],
              'assets': [{'id': a['id'],
                          'minimum_file_bytes': a.get('offset', 0) + a.get('length', 0)}
                         for a in spec.get('asset', [])],
              'replacements': [{'id': r['id'], 'file': r['file']}
                               for r in spec.get('replacement', [])]}
    if 'subtitles' in spec:
        result['subtitles'] = {'clock_hz': spec['subtitles']['clock_hz'],
                               'movies': spec['subtitles']['movies'],
                               'track_fields': ['id', 'movie', 'path'],
                               'required_csv_fields': ['id', 'english', 'start', 'end'],
                               'optional_csv_fields': ['japanese', 'note'],
                               'caption': {'encoding': 'printable ASCII', 'lines': 2,
                                           'characters_per_line': 28, 'line_separator': '|'},
                               'timing': 'clock frames; end is exclusive; no overlapping rows'}
    return result


def show_requirements(args):
    result = requirements(args.adapter)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return result
    print(f"{result['game']['id']}: {result['game']['identity']}")
    print('Media: ' + ', '.join(result['media']))
    for asset in result['assets']:
        print(f"Localized asset: {asset['id']} (file at least {asset['minimum_file_bytes']} bytes)")
    for replacement in result['replacements']:
        print(f"Localized file: {replacement['id']} ({replacement['file']}, preserve original file size)")
    if 'subtitles' in result:
        sub = result['subtitles']
        print(f"Subtitle tracks: id, exact movie name, CSV path; {sub['clock_hz']} clock frames/second")
        print('Accepted movies: ' + ', '.join(sub['movies']))
        print('CSV: id, english, start, end; optional japanese, note')
        print('Captions: printable ASCII, two lines of 28 characters; | separates lines')
    print('Provide these inputs in a roo-localization version 1 file referencing this adapter.')
    return result


def compile_runtime(spec, directory, output):
    runtime = spec['runtime']
    flags = ['-m2', '-Os', '-std=c99', '-fno-builtin']
    entry_flags = ['-DROO_NO_VBLANK', '-DROO_INSTALL_SYMBOL=_' + runtime['install']]
    if 'subtitles' in spec:
        entry_flags.append('-DROO_SUBTITLE_BOUNDED')
    sources = [(ROOT / 'runtime/entry.S', entry_flags), (ROOT / 'runtime/patch.c', [])]
    if 'subtitles' in spec:
        sources.append((ROOT / 'runtime/subtitle_core.c', []))
    sources += [((directory / p).resolve(), []) for p in runtime['sources']]
    seen = set()
    objects = []
    for i, (source, extra) in enumerate(sources):
        if source in seen or source.suffix not in ('.c', '.S') or not source.is_file():
            raise ValueError(f'duplicate, missing or unsupported runtime source: {source}')
        seen.add(source)
        obj = output / f'source-{i}.o'
        subprocess.run([str(tool('gcc')), *flags, *extra, '-c', str(source), '-o', str(obj)], check=True)
        objects.append(obj)
    elf, binary = output / 'runtime.elf', output / 'runtime.bin'
    subprocess.run([str(tool('gcc')), '-m2', '-nostartfiles', '-nostdlib', '-T',
                    str(ROOT / 'runtime/ldscript'), *map(str, objects), '-lgcc', '-o', str(elf)], check=True)
    subprocess.run([str(tool('objcopy')), '-O', 'binary', str(elf), str(binary)], check=True)
    lines = subprocess.check_output([str(tool('nm')), '-n', str(elf)], text=True)
    symbols = {r[2].lstrip('_'): (int(r[0], 16), r[1]) for line in lines.splitlines()
               if len(r := line.split()) == 3}
    # objcopy omits BSS. Reserve it before placing any translated asset/table.
    end = symbols.get('runtime_end', (BASE + binary.stat().st_size, ''))[0] - BASE
    if not 0 < end <= LIMIT:
        raise ValueError('linked runtime exceeds firmware BLOB window')
    data = binary.read_bytes()
    if len(data) > end:
        raise ValueError('runtime end symbol precedes loadable data')
    binary.write_bytes(data.ljust(end, b'\0'))
    return elf, binary, symbols


def override_assets(values):
    result = {}
    for item in values or []:
        name, sep, path = item.partition('=')
        if not sep or not name or not path or name in result:
            raise ValueError('--asset must be a unique ID=PATH assignment')
        result[name] = Path(path).resolve()
    return result


def prepare_assets(spec, directory, binary, overrides):
    blob = bytearray(binary.read_bytes())
    locations, audit = {}, []
    for asset in spec.get('asset', []):
        fields(asset, ('id', 'path', 'offset', 'length', 'alignment', 'sha256'), ('id',), 'asset')
        name = identifier(asset['id'], 'asset.id')
        if name in locations:
            raise ValueError(f'duplicate asset ID: {name}')
        path = overrides.get(name)
        if path is None:
            if not isinstance(asset.get('path'), str) or not asset['path']:
                raise ValueError(f'asset {name} needs a path or --asset override')
            path = (directory / asset['path']).resolve()
        data = path.read_bytes()
        if 'sha256' in asset and sha256(data) != digest(asset['sha256'], 'asset.sha256'):
            raise ValueError(f'asset hash mismatch: {name}')
        offset = integer(asset.get('offset', 0), 'asset.offset', 0, len(data))
        length = integer(asset.get('length', len(data) - offset), 'asset.length', 1, len(data) - offset)
        alignment = integer(asset.get('alignment', 4), 'asset.alignment', 1, 2048)
        if alignment & (alignment - 1):
            raise ValueError('asset alignment must be a power of two')
        start = (len(blob) + alignment - 1) & -alignment
        if start + length > LIMIT:
            raise ValueError('localized assets exceed firmware BLOB window')
        blob.extend(bytes(start - len(blob)))
        blob.extend(data[offset:offset + length])
        locations[name] = BASE + start
        audit.append({'id': name, 'path': str(path), 'sha256': sha256(data),
                      'source_offset': offset, 'length': length, 'runtime_address': BASE + start})
    if set(overrides) - set(locations):
        raise ValueError('asset override refers to an undeclared asset')
    # All runtime tables contain u32 values and must start aligned.
    blob.extend(bytes(-len(blob) % 4))
    binary.write_bytes(blob)
    return locations, audit


def prepare_hooks(spec, first, load, symbols, assets):
    patches, audit, ranges, names = [], [], [], set()
    for hook in spec.get('hook', []):
        fields(hook, ('name', 'address', 'expected_hex', 'symbol', 'asset', 'bytes_hex', 'addend'),
               ('name', 'address', 'expected_hex'), 'hook')
        name = identifier(hook['name'], 'hook.name')
        if name in names:
            raise ValueError(f'duplicate hook name: {name}')
        names.add(name)
        address = integer(hook['address'], 'hook.address', 0x06000000, 0x060fffff)
        targets = [k for k in ('symbol', 'asset', 'bytes_hex') if k in hook]
        if len(targets) != 1:
            raise ValueError(f'hook {name} needs exactly one replacement target')
        target = targets[0]
        if target == 'bytes_hex':
            replacement = bytes.fromhex(hook[target])
            if 'addend' in hook:
                raise ValueError('literal replacement cannot have an addend')
        else:
            key = identifier(hook[target], 'hook target')
            if target == 'symbol':
                if key not in symbols or symbols[key][1].lower() != 't':
                    raise ValueError(f'hook function symbol missing: {key}')
                value = symbols[key][0]
            else:
                if key not in assets:
                    raise ValueError(f'hook asset missing: {key}')
                value = assets[key]
            addend = integer(hook.get('addend', 0), 'hook.addend', -0xffffffff, 0xffffffff)
            replacement = struct.pack('>I', (value + addend) & 0xffffffff)
        expected = bytes.fromhex(hook['expected_hex'])
        offset = address - load
        if not 1 <= len(replacement) <= 16 or len(expected) != len(replacement):
            raise ValueError(f'hook {name} expected/replacement lengths must agree in 1..16')
        if offset < 12 or offset + len(expected) > len(first):
            raise ValueError(f'hook {name} is outside first read or overlaps the entry restore')
        if first[offset:offset + len(expected)] != expected:
            raise ValueError(f'hook {name} original bytes mismatch at {address:#x}')
        if any(address < end and address + len(expected) > start for start, end in ranges):
            raise ValueError(f'hook {name} overlaps another hook')
        ranges.append((address, address + len(expected)))
        patches.append({'address': address, 'original_hex': expected.hex(), 'new_hex': replacement.hex()})
        audit.append({'name': name, **patches[-1], 'target': target, 'source': hook[target]})
    if len(patches) > 128:
        raise ValueError('at most 128 boot hooks')
    return patches, audit


def replacements(spec, directory, disc):
    sectors, audit, names = {}, [], set()
    files = {name: (fad, size) for name, fad, size in disc.files()} if spec.get('replacement') else {}
    for replacement in spec.get('replacement', []):
        fields(replacement, ('id', 'file', 'path', 'source_sha256'), ('id', 'file', 'path', 'source_sha256'), 'replacement')
        name = replacement['file']
        if name not in files or name in names:
            raise ValueError(f'duplicate or absent disc file replacement: {name}')
        names.add(name)
        fad, size = files[name]
        original = disc.file_bytes(fad, size)
        if sha256(original) != digest(replacement['source_sha256'], 'replacement.source_sha256'):
            raise ValueError(f'disc file source mismatch: {name}')
        path = (directory / replacement['path']).resolve()
        data = path.read_bytes()
        if len(data) != size:
            raise ValueError(f'replacement must preserve file size and allocation: {name}')
        for i in range((size + 2047) // 2048):
            old = disc.read(fad + i)
            new = bytearray(old)
            count = min(2048, size - i * 2048)
            new[:count] = data[i * 2048:i * 2048 + count]
            if new != old:
                if fad + i in sectors:
                    raise ValueError('overlapping localized file sectors')
                sectors[fad + i] = bytes(new)
        audit.append({'file': name, 'source_sha256': sha256(original), 'localized_sha256': sha256(data)})
    return sectors, audit


def track_script(subtitles, output):
    """Compile contributor tracks; cue IDs are internal pack identifiers."""
    import csv
    tracks = subtitles['tracks']
    directory = Path(subtitles['input_directory'])
    rows, ids, movies, audit = [], set(), set(), []
    for cue, track in enumerate(sorted(tracks, key=lambda t: t.get('id', '')), 1):
        fields(track, ('id', 'movie', 'path'), ('id', 'movie', 'path'), 'subtitle track')
        name = identifier(track['id'], 'track.id')
        movie = track['movie']
        if (not isinstance(movie, str) or not re.fullmatch(r'[A-Z0-9_.-]{1,15}', movie)
                or movie in movies or name in ids):
            raise ValueError('track IDs and runtime movie names must be unique; use exact uppercase filenames')
        ids.add(name); movies.add(movie)
        path = (directory / track['path']).resolve()
        with path.open(encoding='utf-8', newline='') as stream:
            reader = csv.DictReader(stream)
            if not {'id', 'english', 'start', 'end'} <= set(reader.fieldnames or []):
                raise ValueError('track CSV needs id, english, start and end fields')
            seen = set()
            for row in reader:
                if not row['id'] or row['id'] in seen:
                    raise ValueError('subtitle source row IDs must be nonempty and unique within a track')
                seen.add(row['id'])
                rows.append({**row, 'id': name + ':' + row['id'], 'cue': cue, 'movie': movie})
        audit.append({'id': name, 'movie': movie, 'path': str(path), 'sha256': sha256(path.read_bytes())})
    fields_out = ['id', 'japanese', 'english', 'note', 'cue', 'start', 'end', 'movie']
    with output.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields_out, extrasaction='ignore')
        writer.writeheader(); writer.writerows(rows)
    return output, audit


def manifest_text(values, patches):
    text = '\n'.join(f'{k} = {json.dumps(v)}' for k, v in values.items()) + '\n'
    for patch in patches:
        text += '\n[[patch]]\n' + '\n'.join(f'{k} = {json.dumps(v)}' for k, v in patch.items()) + '\n'
    return text


def build_package(args, build_pack, check_pack):
    manifest, adapter, spec = load_manifest(args.manifest)
    directory = adapter.parent
    target = Path(args.output).resolve()
    if target.exists() or target.with_suffix('.audit.json').exists():
        raise FileExistsError('package or audit output already exists')
    target.parent.mkdir(parents=True, exist_ok=True)
    image = Path(args.image).resolve()
    overrides = override_assets(getattr(args, 'asset', []))
    with Disc(image) as disc:
        identity, ip_crc = disc.identity()
        first_name, fad, size = disc.first()
        if not 12 <= size <= 0x2000000:
            raise ValueError('first read exceeds adapter/loader bounds')
        first = disc.file_bytes(fad, size)
        load = struct.unpack_from('>I', disc.ip, 0xf0)[0]
        game = spec['game']
        if (identity != game['identity'].encode('ascii') or ip_crc != game['ip_crc32']
                or sha256(first) != game['first_read_sha256']):
            raise ValueError('game identity, IP checksum or first-read revision mismatch')
        if not 0x06000000 <= load <= 0x060ffff4 or load % 2 or not 12 <= size <= 0x2000000:
            raise ValueError('entry outside firmware contract')
        with tempfile.TemporaryDirectory(prefix='roo-package-', dir=target.parent) as temp:
            temp = Path(temp)
            elf, binary, symbols = compile_runtime(spec, directory, temp)
            install = spec['runtime']['install']
            if install not in symbols or symbols[install][1].lower() != 't':
                raise ValueError(f'runtime install callback missing: {install}')
            asset_locations, asset_audit = prepare_assets(spec, directory, binary, overrides)
            patches, hook_audit = prepare_hooks(spec, first, load, symbols, asset_locations)
            values = {'image': str(image), 'blob': str(binary), 'symbol_elf': str(elf)}
            script = getattr(args, 'script', None)
            track_audit = []
            if 'subtitles' in spec:
                sub = spec['subtitles']
                if 'tracks' in sub and not script:
                    script, track_audit = track_script(sub, temp / 'tracks.csv')
                script = Path(script).resolve() if script else (directory / sub.get('script', '')).resolve()
                if not script.is_file():
                    raise ValueError('subtitle adapter needs an explicit reviewed --script CSV')
                # V2 identity assignments are required; a cue alone cannot add a hook.
                import csv
                with script.open(encoding='utf-8', newline='') as stream:
                    reader = csv.DictReader(stream)
                    if 'movie' not in (reader.fieldnames or []):
                        raise ValueError('subtitle CSV needs exact runtime movie assignments')
                    for row in reader:
                        if row.get('movie') not in sub['movies']:
                            raise ValueError(f"subtitle movie {row.get('movie')!r} is not declared by this adapter")
                values.update(script=str(script), overlay_test=True)
            elif script:
                raise ValueError('runtime has no subtitle capability')
            if 'physical-disc' in spec['target']['media']:
                values['disc_word_offset'] = 'none'
            config = temp / 'runtime.toml'
            config.write_text(manifest_text(values, patches), encoding='utf-8')
            intermediate = temp / 'compiled.lang'
            build_pack(argparse.Namespace(manifest=config, image=None, output=intermediate, disc=disc))
            data = intermediate.read_bytes()
            sectors, replacement_audit = replacements(spec, directory, disc)
            if sectors:
                data = combine_replacements(data, sectors, disc)
            version, sections = parse_pack(data)
            contract = {'version': 1, 'game_id': game['id'], 'disc_identity': game['identity'],
                        'manifest_sha256': sha256(manifest.read_bytes()),
                        'adapter_sha256': sha256(adapter.read_bytes()),
                        'firmware': {'protocol': 'SRTR', 'container_version': version,
                                     'modes': spec['target']['media'], 'blob_limit': LIMIT},
                        'features': {'boot_patches': bool(patches), 'assets': bool(asset_locations),
                                     'sector_replacements': bool(sectors), 'subtitles': 'subtitles' in spec},
                        'hooks': hook_audit}
            if 'subtitles' in spec:
                sub = spec['subtitles']
                contract['subtitles'] = {k: sub[k] for k in ('abi', 'renderer', 'clock_hz', 'max_active_players', 'movies')}
                contract['subtitles']['layout'] = 'roo-subtitles-v2'
                edit = json.loads(sections[b'EDIT'])
                edit['clock_hz'] = sub['clock_hz']
                edit['runtime_contract'] = contract['subtitles']
                sections[b'EDIT'] = json.dumps(edit, ensure_ascii=False).encode('utf-8')
            # Firmware ignores this metadata; executable hooks and MTCH remain
            # authoritative. Consumers can inspect capabilities without presets.
            sections[b'L10N'] = json.dumps(contract, ensure_ascii=False, sort_keys=True).encode('utf-8')
            data = serialize_pack(sections, version)
            candidate = temp / 'candidate.lang'
            candidate.write_bytes(data)
            check_pack(argparse.Namespace(pack=candidate, image=image, disc=disc))
            audit = {'manifest': str(manifest), 'adapter': str(adapter),
                     'adapter_sha256': sha256(adapter.read_bytes()), 'manifest_sha256': sha256(manifest.read_bytes()),
                     'image': str(image), 'identity': game['identity'],
                     'first_read': {'name': first_name, 'fad': fad, 'size': size, 'sha256': sha256(first)},
                     'assets': asset_audit, 'replacements': replacement_audit, 'hooks': hook_audit,
                     'tracks': track_audit,
                     'output_sha256': sha256(data), 'contract': contract,
                     'verification': {'disc_check': True, 'emulator': False, 'hardware': False}}
            if script:
                audit['script'] = {'sha256': sha256(Path(script).read_bytes())}
                if not track_audit:
                    audit['script']['path'] = str(script)
            with target.open('xb') as fp:
                fp.write(data)
            with target.with_suffix('.audit.json').open('x', encoding='utf-8') as fp:
                json.dump(audit, fp, ensure_ascii=False, indent=2)
                fp.write('\n')
    print(f'{target}: {sha256(data)}')
    return audit
