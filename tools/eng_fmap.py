"""SRTR pack serialization and version-2 FMAP sector replacement support."""
from __future__ import annotations

import struct
import zlib


HEADER_SIZE = 12
SECTION_LIMIT = 16
RUN_LIMIT = 512
SECTOR_SIZE = 2048


def parse_pack(data: bytes) -> tuple[int, dict[bytes, bytes]]:
    if len(data) < HEADER_SIZE or data[:4] != b'SRTR':
        raise ValueError('not an SRTR pack')
    version, count, total = struct.unpack_from('<HHI', data, 4)
    if version not in (1, 2) or total != len(data) or count > SECTION_LIMIT:
        raise ValueError('invalid pack header')
    base = HEADER_SIZE + count * 12
    if base > len(data):
        raise ValueError('invalid section directory')
    sections: dict[bytes, bytes] = {}
    ranges = []
    offsets = {}
    for i in range(count):
        tag, off, size = struct.unpack_from('<4sII', data, HEADER_SIZE + i * 12)
        if (not all(0x20 <= c <= 0x7e for c in tag) or tag in sections or
                size == 0 or off < base or off > len(data) or size > len(data) - off):
            raise ValueError('invalid pack section')
        if any(off < end and off + size > start for start, end in ranges):
            raise ValueError('overlapping pack sections')
        ranges.append((off, off + size))
        sections[tag] = data[off:off + size]
        offsets[tag] = off
    if version == 1 and b'FILE' in sections and b'FMAP' in sections:
        # FMAP is an unknown opaque tag in v1, so retain it; FILE remains active.
        pass
    if version == 2 and b'FILE' in sections:
        raise ValueError('version 2 packs cannot contain FILE')
    if version == 2 and b'FMAP' in sections:
        for _, _, _, _ in _decode_fmap_runs(sections[b'FMAP']):
            pass
        payload = sections[b'FMAP']
        count = struct.unpack_from('<I', payload)[0]
        for i in range(count):
            data_off = struct.unpack_from('<I', payload, 4 + i * 20 + 8)[0]
            if (offsets[b'FMAP'] + data_off) & 511:
                raise ValueError('FMAP replacement data is not 512-byte aligned')
    return version, sections


def parse_pack_with_offsets(data: bytes):
    version, sections = parse_pack(data)
    count = struct.unpack_from('<H', data, 6)[0]
    offsets = {struct.unpack_from('<4s', data, HEADER_SIZE + i * 12)[0]:
               struct.unpack_from('<I', data, HEADER_SIZE + i * 12 + 4)[0]
               for i in range(count)}
    return version, sections, offsets


def _fmap_payload(runs, section_offset: int) -> bytes:
    if not 1 <= len(runs) <= RUN_LIMIT:
        raise ValueError('FMAP run count outside 1..512')
    table_end = 4 + len(runs) * 20
    data_start = ((section_offset + table_end + 511) // 512) * 512 - section_offset
    records = bytearray(struct.pack('<I', len(runs)))
    payloads = bytearray()
    for fad, count, old_crc, replacement in runs:
        data_off = data_start + len(payloads)
        records += struct.pack('<IIIII', fad, count, data_off,
                               old_crc, zlib.crc32(replacement))
        payloads += replacement
    return bytes(records) + bytes(data_start - table_end) + bytes(payloads)


def serialize_pack(sections: dict[bytes, bytes], version: int = 1) -> bytes:
    if version not in (1, 2) or len(sections) > SECTION_LIMIT:
        raise ValueError('invalid pack version or section count')
    if version == 2 and b'FILE' in sections:
        raise ValueError('version 2 packs cannot contain FILE')
    base = HEADER_SIZE + len(sections) * 12
    payloads: list[tuple[bytes, bytes]] = []
    offset = base
    for tag, payload in sections.items():
        if not isinstance(tag, bytes) or len(tag) != 4 or not isinstance(payload, bytes) or not payload:
            raise ValueError('invalid pack section')
        if tag == b'FMAP' and version == 2:
            # Data offsets are relative to FMAP and the firmware requires absolute
            # pack-file 512-byte alignment.
            runs = _decode_fmap_runs(payload) if not payload.startswith(b'FMRAW1\0\0') else _decode_fmap_raw(payload)
            payload = _fmap_payload(runs, offset)
        payloads.append((tag, payload))
        offset += len(payload)
    out = bytearray(struct.pack('<4sHHI', b'SRTR', version, len(payloads), offset))
    cursor = base
    for tag, payload in payloads:
        out += struct.pack('<4sII', tag, cursor, len(payload))
        cursor += len(payload)
    for _, payload in payloads:
        out += payload
    return bytes(out)


def _decode_fmap_runs(payload: bytes):
    if len(payload) < 4:
        raise ValueError('invalid FMAP')
    count = struct.unpack_from('<I', payload)[0]
    table_end = 4 + count * 20
    if not 1 <= count <= RUN_LIMIT or table_end > len(payload):
        raise ValueError('invalid FMAP run table')
    runs = []
    previous_end = None
    for i in range(count):
        fad, sectors, data_off, old_crc, new_crc = struct.unpack_from('<IIIII', payload, 4 + i * 20)
        size = sectors * SECTOR_SIZE
        if (not sectors or data_off < table_end or data_off > len(payload) or
                size > len(payload) - data_off or (previous_end is not None and fad < previous_end)):
            raise ValueError('invalid FMAP run')
        replacement = payload[data_off:data_off + size]
        if zlib.crc32(replacement) != new_crc:
            raise ValueError('FMAP replacement CRC mismatch')
        runs.append((fad, sectors, old_crc, replacement))
        previous_end = fad + sectors
    return runs


def _decode_fmap_raw(payload: bytes):
    count = struct.unpack_from('<I', payload, 8)[0]
    pos = 12
    if not 1 <= count <= RUN_LIMIT:
        raise ValueError('invalid FMAP run count')
    runs = []
    for _ in range(count):
        if pos + 8 > len(payload):
            raise ValueError('invalid internal FMAP data')
        fad, sectors = struct.unpack_from('<II', payload, pos)
        pos += 8
        size = sectors * SECTOR_SIZE
        if not sectors or pos + size * 2 > len(payload):
            raise ValueError('invalid internal FMAP run')
        original, replacement = payload[pos:pos + size], payload[pos + size:pos + size * 2]
        pos += size * 2
        runs.append((fad, sectors, zlib.crc32(original), replacement))
    if pos != len(payload):
        raise ValueError('trailing internal FMAP data')
    return runs


def _decode_file(payload: bytes):
    if len(payload) < 4:
        raise ValueError('invalid FILE')
    count = struct.unpack_from('<I', payload)[0]
    table_end = 4 + count * 16
    if count > 256 or table_end > len(payload):
        raise ValueError('invalid FILE table')
    sectors = {}
    for i in range(count):
        fad, old_crc, new_crc, data_off = struct.unpack_from('<IIII', payload, 4 + i * 16)
        if data_off < table_end or data_off > len(payload) or SECTOR_SIZE > len(payload) - data_off or fad in sectors:
            raise ValueError('invalid FILE record')
        fresh = payload[data_off:data_off + SECTOR_SIZE]
        if zlib.crc32(fresh) != new_crc:
            raise ValueError('FILE replacement CRC mismatch')
        sectors[fad] = (old_crc, fresh)
    return sectors


def _validate_disc(sections: dict[bytes, bytes], disc) -> int:
    if not all(tag in sections for tag in (b'MTCH', b'ENTR', b'BLOB')):
        raise ValueError('missing required section')
    mtch, entr, blob = sections[b'MTCH'], sections[b'ENTR'], sections[b'BLOB']
    if len(mtch) != 32 or len(entr) != 24 or mtch[:16] != disc.identity()[0]:
        raise ValueError('product/version mismatch')
    ip_crc, first_crc, first_fad, first_size = struct.unpack_from('<IIII', mtch, 16)
    if ip_crc != disc.identity()[1] or zlib.crc32(disc.file_bytes(first_fad, first_size)) != first_crc:
        raise ValueError('disc CRC mismatch')
    entry_fad, entry_off, _, entry_addr = struct.unpack_from('<IHHI', entr)
    if (entry_off > 2036 or entry_addr & 1 or not 0x06000000 <= entry_addr < 0x06100000 or
            entry_fad < first_fad or entry_fad >= first_fad + (first_size + 2047) // 2048 or
            disc.read(entry_fad)[entry_off:entry_off + 12] != entr[12:24]):
        raise ValueError('entry original bytes mismatch')
    if len(blob) < 8:
        raise ValueError('invalid BLOB')
    load, blob_size = struct.unpack_from('<II', blob)
    if load != 0x02800000 or blob_size != len(blob) - 8 or blob_size > 0x800000:
        raise ValueError('BLOB layout mismatch')
    return entry_fad


def combine_replacements(source: bytes, replacements: dict[int, bytes], disc) -> bytes:
    """Verify source against disc, merge sector edits, and emit an FMAP v2 pack.

    New replacements intentionally override same-FAD replacements already in the
    source. Every replacement value is exactly one full 2048-byte data sector.
    """
    version, sections = parse_pack(source)
    if version == 1 and b'FMAP' in sections:
        raise ValueError('Cannot activate an opaque v1 FMAP section by upgrading the pack')
    entry_fad = _validate_disc(sections, disc)
    existing: dict[int, tuple[int, bytes]] = {}
    if b'FILE' in sections:
        if version != 1:
            raise ValueError('version 2 packs cannot contain FILE')
        existing.update(_decode_file(sections[b'FILE']))
    if version == 2 and b'FMAP' in sections:
        for fad, count, old_crc, fresh in _decode_fmap_runs(sections[b'FMAP']):
            for index in range(count):
                _validate_sector(disc, fad + index, entry_fad)
            original = b''.join(disc.read(fad + index) for index in range(count))
            if zlib.crc32(original) != old_crc:
                raise ValueError('FMAP source CRC mismatch')
            for index in range(count):
                at = index * SECTOR_SIZE
                sector = fresh[at:at + SECTOR_SIZE]
                existing[fad + index] = (zlib.crc32(disc.read(fad + index)), sector)
    for fad, (old_crc, _) in existing.items():
        if zlib.crc32(disc.read(fad)) != old_crc:
            raise ValueError(f'existing replacement source CRC mismatch at FAD {fad}')
    for fad, data in replacements.items():
        if not isinstance(fad, int) or not isinstance(data, bytes) or len(data) != SECTOR_SIZE:
            raise ValueError('replacement must map FADs to 2048-byte bytes')
        _validate_sector(disc, fad, entry_fad)
        existing[fad] = (zlib.crc32(disc.read(fad)), data)
    if not existing:
        raise ValueError('no sector replacements')
    fads = sorted(existing)
    if entry_fad in existing:
        raise ValueError('replacement overlaps ENTR sector')
    if any(not _in_disc(disc, fad) for fad in fads):
        raise ValueError('replacement sector is outside the disc data track')
    runs = []
    start = previous = fads[0]
    group = [start]
    for fad in fads[1:]:
        if fad == previous + 1:
            group.append(fad)
        else:
            runs.append(_make_run(group, existing, disc))
            group = [fad]
        previous = fad
    runs.append(_make_run(group, existing, disc))
    if len(runs) > RUN_LIMIT:
        raise ValueError('FMAP supports at most 512 runs')
    # Replace FILE/FMAP at its existing slot when present; otherwise append.
    result = dict(sections)
    result.pop(b'FILE', None)
    result[b'FMAP'] = _encode_runs_for_serialization(runs)
    return serialize_pack(result, version=2)


def validate_replacements(sections: dict[bytes, bytes], version: int, disc, entry_fad: int) -> None:
    if version == 2 and b'FILE' in sections:
        raise ValueError('version 2 packs cannot contain FILE')
    if b'FILE' in sections:
        for fad, (old_crc, fresh) in _decode_file(sections[b'FILE']).items():
            _validate_sector(disc, fad, entry_fad)
            if zlib.crc32(disc.read(fad)) != old_crc:
                raise ValueError(f'FILE source CRC mismatch at FAD {fad}')
    if version == 2 and b'FMAP' in sections:
        for fad, count, old_crc, fresh in _decode_fmap_runs(sections[b'FMAP']):
            original = bytearray()
            for index in range(count):
                _validate_sector(disc, fad + index, entry_fad)
                original += disc.read(fad + index)
            if zlib.crc32(original) != old_crc:
                raise ValueError(f'FMAP source CRC mismatch at FAD {fad}')


def _validate_sector(disc, fad: int, entry_fad: int) -> None:
    if fad == entry_fad:
        raise ValueError('replacement overlaps ENTR sector')
    if not _in_disc(disc, fad):
        raise ValueError('replacement sector is outside the disc data track')
    if hasattr(disc, 'is_form1') and not disc.is_form1(fad):
        raise ValueError('replacement sector is not a 2048-byte Form 1/Mode 1 sector')


def _in_disc(disc, fad: int) -> bool:
    """FAD lies in a readable data track. Multi-track discs (Track 2 MODE2 FMV etc.) expose
    contains(); simple/legacy discs only expose the first track's sector_count."""
    if fad < 150:
        return False
    if hasattr(disc, 'contains'):
        return bool(disc.contains(fad))
    return fad - 150 < disc.sector_count


def _make_run(group, existing, disc):
    original = b''.join(disc.read(fad) for fad in group)
    fresh = b''.join(existing[fad][1] for fad in group)
    return (group[0], len(group), original, fresh)


def _encode_runs_for_serialization(runs):
    # Intermediate representation consumed by serialize_pack; CRCs/data offsets
    # are regenerated there once the absolute FMAP section position is known.
    payload = bytearray(b'FMRAW1\0\0')
    payload += struct.pack('<I', len(runs))
    for fad, count, original, fresh in runs:
        payload += struct.pack('<II', fad, count) + original + fresh
    return bytes(payload)



XTND_LIMIT = 0x40000


class ExtendedDisc:
    """A disc whose first (data) track is followed by `extra` appended sectors, as the
    firmware presents it for a pack with an XTND section (SD images only). Appended
    sectors read as zero-filled 2048-byte Mode 1 sectors until an FMAP run replaces
    them; every other read goes to the wrapped disc unchanged."""

    def __init__(self, disc, extra: int):
        if not 0 < extra <= XTND_LIMIT:
            raise ValueError('XTND sector count outside 1..%d' % XTND_LIMIT)
        first = disc.tracks[0] if getattr(disc, 'tracks', None) else None
        if first is not None and not first.is_data:
            raise ValueError('XTND needs a data first track')
        self._disc = disc
        self.extra = extra
        # Firmware: the FAD after the last stored sector of track 1.
        self.extra_start = first.fad_end if first is not None else 150 + disc.sector_count

    def __getattr__(self, name):
        return getattr(self._disc, name)

    def _appended(self, fad: int) -> bool:
        return self.extra_start <= fad < self.extra_start + self.extra

    def _source(self, fad: int) -> int:
        # Later tracks move by `extra`, as the firmware shifts their FADs.
        return fad - self.extra if fad >= self.extra_start + self.extra else fad

    def contains(self, fad: int) -> bool:
        if self._appended(fad):
            return True
        fad = self._source(fad)
        return self._disc.contains(fad) if hasattr(self._disc, 'contains') else 150 <= fad < self.extra_start

    def is_form1(self, fad: int) -> bool:
        return True if self._appended(fad) else self._disc.is_form1(self._source(fad))

    def read(self, fad: int) -> bytes:
        return bytes(SECTOR_SIZE) if self._appended(fad) else self._disc.read(self._source(fad))

    def file_bytes(self, fad: int, size: int) -> bytes:
        out = bytearray()
        while len(out) < size:
            out += self.read(fad)
            fad += 1
        return bytes(out[:size])


def xtnd_count(sections: dict[bytes, bytes], version: int) -> int:
    """Appended sector count from an XTND section, or 0 without one."""
    if b'XTND' not in sections:
        return 0
    payload = sections[b'XTND']
    if version != 2 or len(payload) != 4:
        raise ValueError('XTND needs a version 2 pack and a 4-byte count')
    count = struct.unpack('<I', payload)[0]
    if not 0 < count <= XTND_LIMIT:
        raise ValueError('XTND sector count outside 1..%d' % XTND_LIMIT)
    return count


VARS_LIMIT = 16
VARS_RECORD = 56
NO_WORD = 0xffffffff


def vars_payload(word_offset: int, records) -> bytes:
    """VARS section: u32 variant word offset in BLOB data (0xffffffff none),
    u32 count, then per variant a 32-byte MTCH and a 24-byte ENTR payload."""
    records = list(records)
    if not 1 <= len(records) <= VARS_LIMIT:
        raise ValueError('VARS variant count outside 1..%d' % VARS_LIMIT)
    out = struct.pack('<II', word_offset, len(records))
    for mtch, entr in records:
        if len(mtch) != 32 or len(entr) != 24:
            raise ValueError('VARS record needs a 32-byte MTCH and a 24-byte ENTR')
        out += mtch + entr
    keys = [mtch[:20] for mtch, _ in records]
    if len(set(keys)) != len(keys):
        raise ValueError('VARS variants share a product, version and IP CRC')
    return out


def parse_vars(sections: dict[bytes, bytes]):
    """(word offset, [(MTCH, ENTR), ...]) from a pack's VARS section, or None
    without one. Checks the layout, that record 0 is the pack's own MTCH and
    ENTR, and that the variant word is inside BLOB and still 0."""
    if b'VARS' not in sections:
        return None
    payload = sections[b'VARS']
    if len(payload) < 8:
        raise ValueError('VARS layout mismatch')
    word, count = struct.unpack_from('<II', payload)
    if not 1 <= count <= VARS_LIMIT or len(payload) != 8 + count * VARS_RECORD:
        raise ValueError('VARS layout mismatch')
    records = [(payload[8 + i * VARS_RECORD:40 + i * VARS_RECORD],
                payload[40 + i * VARS_RECORD:64 + i * VARS_RECORD]) for i in range(count)]
    if records[0] != (sections.get(b'MTCH'), sections.get(b'ENTR')):
        raise ValueError('VARS record 0 is not the pack\'s MTCH and ENTR')
    if len({mtch[:20] for mtch, _ in records}) != count:
        raise ValueError('VARS variants share a product, version and IP CRC')
    if b'DISC' not in sections:
        raise ValueError('VARS needs a DISC section (physical-disc packs only)')
    if word != NO_WORD:
        blob = sections.get(b'BLOB', b'')
        if word + 4 > len(blob) - 8:
            raise ValueError('VARS word offset outside BLOB')
        if blob[8 + word:12 + word] != bytes(4):
            raise ValueError('VARS variant word is not 0 in BLOB')
    return word, records
