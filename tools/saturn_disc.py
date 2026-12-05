"""Read-only Saturn ISO9660 access for cooked and raw data tracks."""
from pathlib import Path, PurePosixPath
import re
import struct
import zlib


class Track:
    """One CUE track: file span plus the FAD of its first file sector."""

    def __init__(self, number, mode, sector_size, file, byte_start, fad_start, sectors):
        self.number = number
        self.mode = mode
        self.sector_size = sector_size
        self.file = file
        self.byte_start = byte_start      # file offset of the first sector mapped to fad_start
        self.fad_start = fad_start        # FAD of that first sector
        self.sectors = sectors
        self.is_data = mode in ('MODE1/2048', 'MODE1/2352', 'MODE2/2352')
        self.fp = None

    @property
    def fad_end(self):
        return self.fad_start + self.sectors

    def __repr__(self):
        return f'Track({self.number}, {self.mode}, FAD {self.fad_start}..{self.fad_end - 1})'


def _msf(minute, second, frame):
    minute, second, frame = int(minute), int(second), int(frame)
    if second >= 60 or frame >= 75:
        raise ValueError('Invalid CUE INDEX time')
    return (minute * 60 + second) * 75 + frame


class Disc:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.byte_start = 0
        self.base_fad = 150
        self.tracks = []
        if self.path.suffix.lower() == '.cue':
            self._parse_cue()
        elif self.path.suffix.lower() in ('.iso', '.bin', '.img'):
            file = self.path
            with file.open('rb') as fp:
                head = fp.read(32)
            size = 2048 if head.startswith(b'SEGA SEGASATURN ') else 2352
            self.tracks = [Track(1, 'MODE1/%d' % size, size, file, 0, 150, file.stat().st_size // size)]
        else:
            raise ValueError('Choose a CUE/BIN, ISO, extracted folder, or ZIP archive')
        first = self.tracks[0]
        self.file = first.file
        self.sector_size = first.sector_size
        self.byte_start = first.byte_start
        # sector_count (legacy): sectors of the first data track only, FADs 150..150+count-1
        self.sector_count = first.sectors
        self._files = {}
        try:
            for track in self.tracks:
                if track.is_data and track.file not in self._files:
                    self._files[track.file] = track.file.open('rb')
            self.fp = self._files[first.file]
            self.ip = self.read(150)
            if not self.ip.startswith(b'SEGA SEGASATURN '):
                raise ValueError('No Saturn IP header in the selected data track')
        except Exception:
            self.close()
            raise

    def _parse_cue(self):
        # records: file -> list of dicts(number, mode, index00, index01)
        entries = []
        current_file = None
        for line in self.path.read_text(encoding='utf-8-sig').splitlines():
            match = re.match(r'\s*FILE\s+"([^"]+)"\s+BINARY', line, re.I)
            if match:
                current_file = match[1]
            match = re.match(r'\s*TRACK\s+(\d+)\s+(\S+)', line, re.I)
            if match:
                mode = match[2].upper()
                if not entries and (int(match[1]) != 1 or mode not in ('MODE1/2352', 'MODE1/2048', 'MODE2/2352')
                                    or not current_file):
                    raise ValueError('CUE must begin with a supported Saturn data track')
                if not current_file:
                    raise ValueError('CUE track without FILE')
                relative = PurePosixPath(current_file.replace('\\', '/'))
                if relative.is_absolute() or '..' in relative.parts or ':' in current_file:
                    raise ValueError('CUE track path must stay beside the CUE file')
                file = (self.path.parent / str(relative)).resolve()
                if not file.is_relative_to(self.path.parent):
                    raise ValueError('CUE track path escapes its folder')
                entries.append(dict(number=int(match[1]), mode=mode, file=file, i0=None, i1=None))
                continue
            match = re.match(r'\s*INDEX\s+(00|01)\s+(\d+):(\d+):(\d+)', line, re.I)
            if match and entries:
                entries[-1]['i0' if match[1] == '00' else 'i1'] = _msf(*match.groups()[1:])
        if not entries:
            raise ValueError('CUE has no data track')
        running = 150
        file_fad0 = {}
        for i, e in enumerate(entries):
            e['sector_size'] = int(e['mode'].split('/')[-1]) if e['mode'] != 'AUDIO' else 2352
            if e['i1'] is None:
                raise ValueError('CUE track without INDEX 01')
            first_index = e['i0'] if e['i0'] is not None else e['i1']
            if e['file'] not in file_fad0:
                if not file_fad0:
                    # Track 1: INDEX 01 sits at FAD 150 (legacy behaviour)
                    file_fad0[e['file']] = 150 - e['i1']
                else:
                    file_fad0[e['file']] = running - first_index
            e['first_index'] = first_index
            e['fad_start'] = file_fad0[e['file']] + first_index
            same = [n for n in entries[i + 1:] if n['file'] == e['file']]
            if same:
                end_index = same[0]['i0'] if same[0]['i0'] is not None else same[0]['i1']
            else:
                try:
                    end_index = e['file'].stat().st_size // e['sector_size']
                except OSError:
                    if e['mode'] in ('MODE1/2048', 'MODE1/2352', 'MODE2/2352'):
                        raise
                    end_index = first_index  # missing trailing audio file: no sectors
                running = file_fad0[e['file']] + end_index
            e['sectors'] = end_index - first_index
        for e in entries:
            self.tracks.append(Track(e['number'], e['mode'], e['sector_size'], e['file'],
                                     e['first_index'] * e['sector_size'], e['fad_start'], e['sectors']))
        if self.tracks[0].fad_start > 150:
            raise ValueError('Invalid first track layout')
        # legacy: first track's data begins at INDEX 01 == FAD 150
        t = self.tracks[0]
        skip = 150 - t.fad_start
        t.byte_start += skip * t.sector_size
        t.fad_start = 150
        t.sectors -= skip

    def close(self):
        for fp in getattr(self, '_files', {}).values():
            fp.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def track_for(self, fad):
        for track in self.tracks:
            if track.is_data and track.fad_start <= fad < track.fad_end:
                return track
        return None

    def contains(self, fad):
        """True when fad lies in a readable data track (any track, not only the first)."""
        return self.track_for(fad) is not None

    def _raw(self, fad):
        track = self.track_for(fad)
        if track is None:
            raise ValueError('Sector is outside the disc image')
        fp = self._files[track.file]
        fp.seek(track.byte_start + (fad - track.fad_start) * track.sector_size)
        raw = fp.read(track.sector_size)
        if len(raw) != track.sector_size:
            raise ValueError('Short disc sector')
        return track, raw

    def read(self, fad):
        track, raw = self._raw(fad)
        offset = 0 if track.sector_size == 2048 else 24 if raw[15] == 2 else 16
        return raw[offset:offset + 2048]

    def is_form1(self, fad):
        """True when fad is a cooked/Mode 1 sector or a Mode 2 Form 1 sector (2048 user bytes)."""
        track, raw = self._raw(fad)
        if track.sector_size == 2048 or raw[15] != 2:
            return True
        return not raw[18] & 0x20

    def chunks(self, fad, size):
        if size < 0 or fad < 150 or not self.contains(fad) or (
                size > 0 and not self.contains(fad + (size + 2047) // 2048 - 1)):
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


# ---- CD-ROM Mode 2 Form 1 sector rebuild (EDC/ECC), for cooked test images -----------------------------
_ECC_F = [0] * 256
_ECC_B = [0] * 256
for _i in range(256):
    _j = (_i << 1) ^ (0x11D if _i & 0x80 else 0)
    _ECC_F[_i] = _j & 0xFF
    _ECC_B[_i ^ _j] = _i
_EDC = []
for _i in range(256):
    _e = _i
    for _ in range(8):
        _e = (_e >> 1) ^ (0xD8018001 if _e & 1 else 0)
    _EDC.append(_e)


def _ecc_block(src, major_count, minor_count, major_mult, minor_inc, dest):
    size = major_count * minor_count
    for major in range(major_count):
        index = (major >> 1) * major_mult + (major & 1)
        a = b = 0
        for _ in range(minor_count):
            t = src[index]
            index += minor_inc
            if index >= size:
                index -= size
            a ^= t
            b ^= t
            a = _ECC_F[a]
        a = _ECC_B[_ECC_F[a] ^ b]
        dest[major] = a
        dest[major + major_count] = a ^ b


def mode2_form1_sector(raw: bytes, data: bytes) -> bytes:
    """Return `raw` (2352-byte MODE2 Form 1 sector) with its 2048 user bytes replaced and EDC/ECC rebuilt.
    Sync, header and subheader are kept. Raises for non-Mode 2 or Form 2 sectors."""
    if len(raw) != 2352 or len(data) != 2048 or raw[15] != 2 or raw[18] & 0x20:
        raise ValueError('not a Mode 2 Form 1 sector')
    s = bytearray(raw)
    s[24:2072] = data
    edc = 0
    for byte in s[16:2072]:
        edc = (edc >> 8) ^ _EDC[(edc ^ byte) & 0xFF]
    s[2072:2076] = struct.pack('<I', edc)
    # ECC treats the 4 header bytes as zero
    work = bytearray(s[12:2352])
    work[0:4] = bytes(4)
    p = bytearray(172)
    q = bytearray(104)
    _ecc_block(work, 86, 24, 2, 86, p)
    work[2064:2236] = p          # offset 0x81C - 0xC
    _ecc_block(work, 52, 43, 86, 88, q)
    s[2076:2248] = p
    s[2248:2352] = q
    return bytes(s)
