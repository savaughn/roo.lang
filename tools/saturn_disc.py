"""Read-only Saturn ISO9660 access for cooked and raw data tracks."""
from pathlib import Path, PurePosixPath
import re
import struct
import zlib


class Disc:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.byte_start = 0
        self.base_fad = 150
        if self.path.suffix.lower() == '.cue':
            current_file = None
            first_track = None
            for line in self.path.read_text(encoding='utf-8-sig').splitlines():
                match = re.match(r'\s*FILE\s+"([^"]+)"\s+BINARY', line, re.I)
                if match:
                    current_file = match[1]
                match = re.match(r'\s*TRACK\s+(\d+)\s+(\S+)', line, re.I)
                if match:
                    if first_track is not None:
                        break
                    first_track = match[2].upper()
                    if int(match[1]) != 1 or first_track not in ('MODE1/2352', 'MODE1/2048', 'MODE2/2352') or not current_file:
                        raise ValueError('CUE must begin with a supported Saturn data track')
                    relative = PurePosixPath(current_file.replace('\\', '/'))
                    if relative.is_absolute() or '..' in relative.parts or ':' in current_file:
                        raise ValueError('CUE track path must stay beside the CUE file')
                    self.file = (self.path.parent / str(relative)).resolve()
                    if not self.file.is_relative_to(self.path.parent):
                        raise ValueError('CUE track path escapes its folder')
                    self.sector_size = int(first_track.split('/')[-1])
                match = re.match(r'\s*INDEX\s+01\s+(\d+):(\d+):(\d+)', line, re.I)
                if match and first_track:
                    minute, second, frame = map(int, match.groups())
                    if second >= 60 or frame >= 75:
                        raise ValueError('Invalid CUE INDEX time')
                    self.byte_start = ((minute * 60 + second) * 75 + frame) * self.sector_size
            if first_track is None:
                raise ValueError('CUE has no data track')
        elif self.path.suffix.lower() in ('.iso', '.bin', '.img'):
            self.file = self.path
            with self.file.open('rb') as fp:
                head = fp.read(32)
            self.sector_size = 2048 if head.startswith(b'SEGA SEGASATURN ') else 2352
        else:
            raise ValueError('Choose a CUE/BIN, ISO, extracted folder, or ZIP archive')
        self.fp = self.file.open('rb')
        self.sector_count = (self.file.stat().st_size - self.byte_start) // self.sector_size
        try:
            self.ip = self.read(150)
            if not self.ip.startswith(b'SEGA SEGASATURN '):
                raise ValueError('No Saturn IP header in the selected data track')
        except Exception:
            self.close()
            raise

    def close(self):
        self.fp.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def read(self, fad):
        sector = fad - self.base_fad
        if not 0 <= sector < self.sector_count:
            raise ValueError('Sector is outside the disc image')
        self.fp.seek(self.byte_start + sector * self.sector_size)
        raw = self.fp.read(self.sector_size)
        if len(raw) != self.sector_size:
            raise ValueError('Short disc sector')
        offset = 0 if self.sector_size == 2048 else 24 if raw[15] == 2 else 16
        return raw[offset:offset + 2048]

    def chunks(self, fad, size):
        if size < 0 or fad < 150 or fad - 150 + (size + 2047) // 2048 > self.sector_count:
            raise ValueError('File extent is outside the disc image')
        remaining = size
        for current in range(fad, fad + (size + 2047) // 2048):
            chunk = self.read(current)[:remaining]
            yield chunk
            remaining -= len(chunk)

    def file_bytes(self, fad, size):
        return b''.join(self.chunks(fad, size))

    def files(self):
        pvd = self.read(166)
        if pvd[:7] != b'\x01CD001\x01':
            raise ValueError('No ISO9660 primary volume descriptor')
        root = pvd[156:190]
        todo = [('', struct.unpack_from('<I', root, 2)[0], struct.unpack_from('<I', root, 10)[0])]
        visited = set()
        entries = 0
        while todo:
            prefix, lba, size = todo.pop(0)
            if (lba, size) in visited:
                raise ValueError('Repeated/cyclic ISO directory extent')
            visited.add((lba, size))
            if size > 16 * 1024 * 1024 or len(visited) > 10000:
                raise ValueError('ISO directory exceeds supported bounds')
            data = self.file_bytes(lba + 150, size)
            offset = 0
            while offset < len(data):
                length = data[offset]
                if not length:
                    offset = (offset // 2048 + 1) * 2048
                    continue
                row = data[offset:offset + length]
                if len(row) != length or length < 34 or 33 + row[32] > length:
                    raise ValueError('Invalid ISO directory record')
                raw_name = row[33:33 + row[32]]
                offset += length
                if raw_name in (b'\0', b'\1'):
                    continue
                name = raw_name.decode('ascii', 'replace').split(';')[0]
                if not name or name in ('.', '..') or '/' in name or '\\' in name:
                    raise ValueError('Invalid ISO file name')
                entries += 1
                if entries > 100000:
                    raise ValueError('Too many ISO directory entries')
                extent = struct.unpack_from('<I', row, 2)[0]
                count = struct.unpack_from('<I', row, 10)[0]
                if row[25] & 0x80:
                    raise ValueError('Multi-extent ISO files are not supported')
                full = prefix + name
                if row[25] & 2:
                    todo.append((full + '/', extent, count))
                else:
                    yield full, extent + 150, count

    def first(self):
        return next(self.files())

    def identity(self):
        return self.ip[0x20:0x30], zlib.crc32(b''.join(self.read(f) for f in range(150, 166)))
