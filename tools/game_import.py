"""Generic, read-only game discovery and local preview generation."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import stat
import struct
import subprocess
import sys
import zipfile

from saturn_disc import Disc
from text_import import decoder_for

MEDIA_EXTENSIONS = {'.cpk', '.avi', '.mov', '.mp4', '.m4v', '.mpg', '.mpeg', '.webm', '.mkv', '.wav', '.ogg', '.mp3', '.aif', '.aiff', '.flac'}
IMAGE_EXTENSIONS = {'.cue', '.iso', '.bin', '.img'}
MAX_ARCHIVE_BYTES = 2 * 1024 ** 3


class ChooseSource(ValueError):
    def __init__(self, paths):
        super().__init__('This folder contains multiple games/discs. Select one source.')
        self.candidates = [str(p) for p in paths]


def key_for(path):
    info = path.stat()
    return hashlib.sha256(f'{path.resolve()}:{info.st_size}:{info.st_mtime_ns}'.encode()).hexdigest()[:24]


def unpack_archive(path, cache, progress):
    target = cache / 'archives' / key_for(path)
    marker = target / '.complete'
    if marker.is_file():
        return target
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        if len(members) > 20000 or sum(m.file_size for m in members) > MAX_ARCHIVE_BYTES:
            raise ValueError('ZIP exceeds the 2 GiB / 20,000-entry import limit')
        for member in members:
            relative = PurePosixPath(member.filename.replace('\\', '/'))
            if relative.is_absolute() or '..' in relative.parts or ':' in member.filename or stat.S_ISLNK(member.external_attr >> 16):
                raise ValueError('Unsafe path or symlink in ZIP archive')
        for member in members:
            if member.is_dir():
                continue
            relative = PurePosixPath(member.filename.replace('\\', '/'))
            # Do not extract executables, documents, or unrelated archive content.
            if relative.suffix.lower() not in IMAGE_EXTENSIONS | MEDIA_EXTENSIONS:
                continue
            progress(f'Unpacking {relative.name}')
            output = target / str(relative)
            output.parent.mkdir(parents=True, exist_ok=True)
            temporary = output.with_name(output.name + '.partial')
            with archive.open(member) as src, temporary.open('wb') as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
            temporary.replace(output)
    marker.write_text('1\n')
    return target


def folder_files(path):
    files = []
    for item in path.rglob('*'):
        if item.is_symlink():
            continue
        if item.is_file():
            files.append(item)
            if len(files) > 20000:
                raise ValueError('Select one game folder, rather than an entire collection')
    return sorted(files)


def image_choices(files):
    # CUE defines the relationship between BIN tracks; never treat its audio
    # tracks as independent images. Loose BINs are offered only without CUEs.
    for extensions in ({'.cue'}, {'.iso'}, {'.bin', '.img'}, {'.zip'}):
        choices = [p for p in files if p.suffix.lower() in extensions]
        if choices:
            return choices
    return []


def is_media(name, header):
    return (header.startswith((b'FILM', b'OggS', b'fLaC', b'ID3'))
            or header.startswith(b'RIFF') and header[8:12] in (b'AVI ', b'WAVE')
            or header.startswith(b'FORM') and header[8:12] in (b'AIFF', b'AIFC')
            or header[4:8] == b'ftyp'
            or header.startswith(b'\x00\x00\x01\xba')
            or Path(name).suffix.lower() in MEDIA_EXTENSIONS)


def preview(asset, destination, ffmpeg, ffprobe):
    args = [ffprobe, '-v', 'error', '-protocol_whitelist', 'file,pipe',
            '-show_format', '-show_streams', '-of', 'json', str(asset)]
    try:
        probe = subprocess.run(args, check=True, capture_output=True, text=True, timeout=30)
        info = json.loads(probe.stdout)
        streams = info.get('streams', [])
        has_video = any(s.get('codec_type') == 'video' for s in streams)
        has_audio = any(s.get('codec_type') == 'audio' for s in streams)
        if not has_video and not has_audio:
            raise ValueError('No decodable video or audio stream')
        duration = float(info.get('format', {}).get('duration', 0))
        if not duration > 0:
            duration = max((float(s.get('duration', 0)) for s in streams), default=0)
        if not duration > 0:
            raise ValueError('Media has no usable duration')
        if not destination.is_file():
            temporary = destination.with_suffix('.partial.mp4')
            command = [ffmpeg, '-v', 'error', '-nostdin', '-y', '-protocol_whitelist', 'file,pipe', '-i', str(asset)]
            if has_video:
                command += ['-map', '0:v:0', '-c:v', 'libx264', '-preset', 'fast', '-crf', '18', '-pix_fmt', 'yuv420p', '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2']
            if has_audio:
                command += ['-map', '0:a:0', '-c:a', 'aac', '-b:a', '160k']
            command += ['-movflags', '+faststart', str(temporary)]
            try:
                subprocess.run(command, check=True, capture_output=True, timeout=600)
                temporary.replace(destination)
            finally:
                temporary.unlink(missing_ok=True)
        return {'duration': duration, 'kind': 'video' if has_video else 'audio',
                'videoCodec': next((s.get('codec_name') for s in streams if s.get('codec_type') == 'video'), None)}
    except subprocess.CalledProcessError as exc:
        error = exc.stderr.decode(errors='replace') if isinstance(exc.stderr, bytes) else exc.stderr
        raise ValueError((error or 'Preview conversion failed')[-1500:]) from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError('Media probe/conversion timed out') from exc


def import_game(source, cache, progress=lambda text: None, convert=True):
    source = Path(source).expanduser().resolve()
    cache = Path(cache).resolve()
    cache.mkdir(parents=True, exist_ok=True)
    if not source.exists():
        raise ValueError('Game source does not exist')
    origin = source
    if source.suffix.lower() == '.zip':
        source = unpack_archive(source, cache, progress)
    files = folder_files(source) if source.is_dir() else []
    if files:
        choices = image_choices(files)
        if len(choices) > 1:
            raise ChooseSource(choices)
        if choices:
            source = choices[0]
            if source.suffix.lower() == '.zip':
                return import_game(source, cache, progress, convert)
    assets = cache / 'assets'
    previews = cache / 'previews'
    assets.mkdir(exist_ok=True)
    previews.mkdir(exist_ok=True)
    ffmpeg, ffprobe = shutil.which('ffmpeg'), shutil.which('ffprobe')
    result = {'name': origin.stem if origin.is_file() else origin.name, 'source': str(origin),
              'media': [], 'fileCount': 0, 'warnings': [], 'identity': None}

    def add(name, size, header, write, signature, location):
        result['fileCount'] += 1
        if not is_media(name, header):
            return
        media_key = hashlib.sha256(f'{signature}:{name}:{size}'.encode()).hexdigest()[:32]
        asset = assets / (media_key + Path(name).suffix.lower())
        item = {'cacheKey': media_key, 'name': name, 'size': size, 'location': location,
                'previewReady': False, 'duration': 60, 'kind': 'video'}
        result['media'].append(item)
        progress(f'Found {name} ({size:,} bytes)')
        if not asset.is_file() or asset.stat().st_size != size:
            temporary = asset.with_name(asset.name + '.partial')
            with temporary.open('wb') as output:
                write(output)
            temporary.replace(asset)
        if not convert:
            item['error'] = 'Preview conversion was skipped'
        elif not ffmpeg or not ffprobe:
            item['error'] = 'Install FFmpeg (ffmpeg and ffprobe), then import again to generate previews'
        else:
            progress(f'Generating preview: {name}')
            try:
                item.update(preview(asset, previews / (media_key + '.mp4'), ffmpeg, ffprobe))
                item['previewReady'] = True
            except (ValueError, OSError) as exc:
                item['error'] = str(exc)
        if item.get('error'):
            result['warnings'].append(f'{name}: {item["error"]}')

    if source.is_file() and source.suffix.lower() in IMAGE_EXTENSIONS:
        with Disc(source) as disc:
            result['identity'] = disc.ip[0x20:0x30].decode('ascii', 'replace').strip()
            signature = key_for(disc.file) + f':{disc.byte_start}:{disc.sector_size}'
            decoder = decoder_for(result['identity'], hashlib.sha256(signature.encode()).hexdigest())
            for name, fad, size in disc.files():
                if fad - 150 + (size + 2047) // 2048 > disc.sector_count:
                    result['fileCount'] += 1
                    result['warnings'].append(f'{name}: extent is outside the data track (CD audio tracks are not imported)')
                    continue
                head = disc.read(fad)[:32] if size else b''
                if decoder and decoder.accepts(head, size):
                    progress(f'Reading Japanese text: {name}')
                    try:
                        decoder.add(name, disc.file_bytes(fad, size))
                    except (ValueError, IndexError, struct.error) as exc:
                        result['warnings'].append(f'{name}: text extraction failed: {exc}')

                def write(output, fad=fad, size=size):
                    for chunk in disc.chunks(fad, size):
                        output.write(chunk)

                add(name, size, head, write, signature, {'fad': fad, 'size': size})
            if decoder:
                result['textSources'] = [decoder.data]
            else:
                result['warnings'].append('No text decoder for this disc revision. Import a roo-text JSON dataset in the Game text tab.')
    elif source.is_dir():
        for path in files:
            with path.open('rb') as fp:
                header = fp.read(16)
            def write(output, path=path):
                with path.open('rb') as fp:
                    shutil.copyfileobj(fp, output, 1024 * 1024)
            add(path.relative_to(source).as_posix(), path.stat().st_size, header, write, key_for(path), {'file': str(path)})
    else:
        raise ValueError('Unsupported source. Choose a CUE/BIN, ISO, extracted folder, or ZIP')
    if not result['media']:
        result['warnings'].append('No supported media found. Custom archives and game-specific formats need an additional importer.')
    target = cache / 'imports'
    target.mkdir(exist_ok=True)
    output = target / (key_for(origin) + '.json')
    temporary = output.with_suffix('.partial')
    temporary.write_text(json.dumps(result, indent=2), encoding='utf-8')
    temporary.replace(output)
    progress(f'Imported {len(result["media"])} media files from {result["fileCount"]} files')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--cache', type=Path, default=Path(__file__).resolve().parents[1] / 'build/media-cache')
    parser.add_argument('--scan-only', action='store_true')
    args = parser.parse_args()
    try:
        result = import_game(args.source, args.cache, lambda message: print(message, flush=True), not args.scan_only)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
