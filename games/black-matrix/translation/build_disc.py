#!/usr/bin/env python3
"""Physical-disc pack for Black/Matrix (T-20115G V1.001) from a finished SD build directory.

The SD pack replaces sectors of 1ST.BIN and of the game's archives through FMAP. With the real disc in the
drive nothing can replace sectors, so this builder moves the same bytes into the program (BLOB):

  * 1ST.BIN: byte ranges (address, original, new) that disc_entry.c writes into RAM before the game starts;
  * *.DAT: for every changed sector of an archive, a checksum of the original sector and the byte runs that
    differ. disc_hook.S / disc_entry.c hook the completion of the game's one archive loader (0x0603e370) and
    rewrite the member that was just read.

Inputs are the localized files, paired-font.c and voice-subtitles.c of --base (default: sd-full-v17, the
non-movie base of the v21 SD pack). Every file is compared with the hashes in the base pack's audit, and the
changed sectors must equal the base pack's FMAP sector for sector. The build fails if a changed sector lies
outside every archive member (the hook would never see it) or a 1ST.BIN range touches a word a hook checks.

Movie sectors are not carried: the SD pack's English movies are re-encoded sectors (about 111 MB). The movies
play from the disc and disc_movie.c paints English captions into each decoded frame instead; the caption
tables come from movie_captions.py and the reviewed rows in translation/fmv/. The Japanese text in the
picture (credit cards, chapter titles, ending cards) stays, with the English beside or below it. The pack has
no FILE/FMAP and declares DISC, so the firmware applies it to the real disc from
/SAROO/TRANS/T-20115G_V1.001.lang.

Also written: emu/blob.bin and emu/entry.bin for `ssrun --backend stock --cart saroo` (see the README)."""
import argparse
import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(HERE))
from saturn_disc import Disc  # noqa: E402
from executable_sdk import fingerprint  # noqa: E402
import eng_fmap  # noqa: E402
import build_sd  # noqa: E402
import movie_captions  # noqa: E402

IMAGE = ROOT / 'build/black-matrix/rerelease/Black-Matrix (Japan) (Rerelease).cue'
BASE = ROOT / 'build/black-matrix/sd-full-v17'
TARGET = HERE.parent / 'research' / 'rerelease-target.json'
SECTOR = 2048
BLOB_BASE = 0x02800000
# Descriptor order of the loader's table at 0x0608abc8 (names at 0x06079080 in 1ST.BIN). PCM1/PCM2 are
# streamed by a second reader (0x06056820) that the hook does not cover.
ARCHIVES = ('SYSTEM.DAT', 'SCENARIO.DAT', 'PARAMETA.DAT', 'SOUND.DAT', 'MAP.DAT', 'FACE.DAT', 'GRAPHIC.DAT',
            'CHAR.DAT', 'EVENT.DAT', 'MINIGAME.DAT', 'PCM1.DAT', 'PCM2.DAT')
HOOKED = ARCHIVES[:10]
ARCHIVE_NAMES = 0x06079080
# 1ST.BIN words that disc_entry.c compares or replaces; no label range may touch them.
LOADER_SPANS = ((0x0603e370, 8), (0x0603e4b0, 28), (0x0603e4d0, 4))
LOADER_CHECK = bytes.fromhex('d30c430b64c2640324488b15d204e101632273022311e300a0352932')
LOADER_ENTRY = bytes.fromhex('2fe62fd62fc62fb6')
# Movie frame decoder 0x06039020: its two leaves, their literals and the two calls (disc_entry.c, disc_movie.c).
MOVIE_SPANS = ((0x0603919e, 22), (0x060391f4, 8), (0x06039052, 4), (0x060390f6, 4))
MOVIE_CHECK = (bytes.fromhex('d315613221188bfbd214000b6022d111e301000b2132'), bytes.fromhex('0607a71c0607a714'),
               bytes.fromhex('b0a42f16'), bytes.fromhex('b0590009'))
AVI_DIR = ROOT / 'build/black-matrix/graphics/fmv'
RENDERER_LITERAL = 0x0604f4bc
RUN_GAP = 4  # unchanged bytes worth carrying to save a 4-byte run header
OVERLAY_MAGIC, EXEC_MAGIC = 0x424d4f56, 0x424d4558


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sector_sum(data):
    """The runtime's checksum of one 2048-byte sector (disc_entry.c sector_sum)."""
    total = 0
    for (word,) in struct.iter_unpack('>I', data):
        total = ((((total << 1) | (total >> 31)) & 0xffffffff) + word) & 0xffffffff
    return total


def byte_runs(old, new, gap=RUN_GAP):
    """[(offset, new bytes)] covering every differing byte; runs closer than gap are joined."""
    runs, start, last = [], None, None
    for i, (a, b) in enumerate(zip(old, new)):
        if a == b:
            continue
        if start is not None and i - last - 1 > gap:
            runs.append((start, new[start:last + 1]))
            start = None
        if start is None:
            start = i
        last = i
    if start is not None:
        runs.append((start, new[start:last + 1]))
    return runs


def members(archive, name):
    if archive[:4] != b'CMP ':
        raise ValueError(f'{name}: not a CMP archive')
    count = struct.unpack_from('>H', archive, 8)[0]
    header = max(1, struct.unpack_from('>H', archive, 10)[0])
    if 16 + 4 * count > header * SECTOR:
        raise ValueError(f'{name}: member table past its header sectors')
    table = [struct.unpack_from('>HH', archive, 16 + 4 * i) for i in range(count)]
    return header, table


def build_overlay(changed, originals, localized):
    """changed: {archive index: sorted sector numbers}. Returns (blob, rows) of the runtime tables."""
    table, runs_blob, directory, rows = bytearray(), bytearray(), [], 0
    for index in range(len(ARCHIVES)):
        sectors = changed.get(index, [])
        directory.append((rows, len(sectors)))
        name = ARCHIVES[index]
        for sector in sectors:
            old = originals[name][sector * SECTOR:(sector + 1) * SECTOR]
            new = localized[name][sector * SECTOR:(sector + 1) * SECTOR]
            runs = byte_runs(old, new)
            table += struct.pack('>HHII', sector, len(runs), sector_sum(old), len(runs_blob))
            for offset, data in runs:
                runs_blob += struct.pack('>HH', offset, len(data)) + data + bytes(len(data) & 1)
        rows += len(sectors)
    if rows > 0xffff:
        raise ValueError('too many changed sectors for the 16-bit directory')
    table_offset = 24 + 4 * len(ARCHIVES)
    runs_offset = table_offset + len(table)
    header = struct.pack('>6I', OVERLAY_MAGIC, 1, rows, table_offset, runs_offset, runs_offset + len(runs_blob))
    header += b''.join(struct.pack('>HH', first, count) for first, count in directory)
    return header + bytes(table) + bytes(runs_blob), rows


def apply_overlay(blob, index, first, count, buffer):
    """Python model of bm_disc_loaded(): returns (written, skipped) and edits buffer in place."""
    magic, version, _, table_offset, runs_offset, _ = struct.unpack_from('>6I', blob)
    assert (magic, version) == (OVERLAY_MAGIC, 1)
    low, rows = struct.unpack_from('>HH', blob, 24 + 4 * index)
    written = skipped = 0
    for row in range(low, low + rows):
        sector, runs, total, offset = struct.unpack_from('>HHII', blob, table_offset + 12 * row)
        if not first <= sector < first + count:
            continue
        at = (sector - first) * SECTOR
        if sector_sum(bytes(buffer[at:at + SECTOR])) != total:
            skipped += 1
            continue
        position = runs_offset + offset
        for _ in range(runs):
            start, length = struct.unpack_from('>HH', blob, position)
            buffer[at + start:at + start + length] = blob[position + 4:position + 4 + length]
            position += 4 + ((length + 1) & ~1)
        written += 1
    return written, skipped


def build_exec(original, localized, load, reserved):
    ranges = byte_runs(original, localized)
    blob = bytearray(struct.pack('>II', EXEC_MAGIC, len(ranges)))
    for offset, data in ranges:
        address = load + offset
        for start, length in reserved:
            if address < start + length and start < address + len(data):
                raise ValueError(f'1ST.BIN range {address:#x}+{len(data)} touches a hook word at {start:#x}')
        pad = bytes(-len(data) % 4)
        blob += struct.pack('>II', address, len(data)) + original[offset:offset + len(data)] + pad + data + pad
    return bytes(blob), ranges


def fmap_sectors(pack_path):
    version, sections = eng_fmap.parse_pack(pack_path.read_bytes())
    if b'FMAP' not in sections:
        raise ValueError(f'{pack_path}: no FMAP section')
    sectors = {}
    for fad, count, _, replacement in eng_fmap._decode_fmap_runs(sections[b'FMAP']):
        for i in range(count):
            sectors[fad + i] = replacement[i * SECTOR:(i + 1) * SECTOR]
    return sectors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out', type=Path, required=True, help='fresh output directory')
    parser.add_argument('--base', type=Path, default=BASE, help='finished SD build directory (no movies)')
    parser.add_argument('--image', type=Path, default=IMAGE)
    parser.add_argument('--movie-pack', type=Path, help='SD pack with movies built on --base; its extra FMAP '
                        'sectors must all lie in .AVI files (reported, not carried)')
    parser.add_argument('--avi-dir', type=Path, default=AVI_DIR, help='original AVIs, for their frame counts '
                        'and sizes (research/fmv_tools.py extract)')
    parser.add_argument('--caption-alias', action='append', default=[], metavar='CLIP=SLOT',
                        help='emulator test only: show CLIP\'s captions while the movie SLOT plays (e.g. '
                        'ENDING_A=OPENING for an image whose OPENING.AVI entry points at ENDING_A)')
    args = parser.parse_args(argv)
    alias = dict(item.split('=', 1) for item in args.caption_alias)
    if args.out.exists():
        raise SystemExit(f'{args.out} already exists; give a fresh output directory')
    base_pack = args.base / (args.image.stem + '.lang')
    if not base_pack.exists() and base_pack.with_suffix('.eng').exists():
        base_pack = base_pack.with_suffix('.eng')   # an SD build from before the .lang extension
    audit = json.loads(base_pack.with_suffix('.audit.json').read_text())
    target = json.loads(TARGET.read_text())
    if audit['target'] != target or sha(base_pack.read_bytes()) != audit['pack_sha256']:
        raise ValueError('base pack does not match its audit or the T-20115G V1.001 target')
    originals, localized, extents = {}, {}, {}
    with Disc(args.image) as disc:
        if fingerprint(disc) != target:
            raise ValueError('Disc does not match T-20115G V1.001 target')
        files = {name: (fad, size) for name, fad, size in disc.files()}
        for item in audit['replacements']:
            name = item['file']
            originals[name] = disc.file_bytes(*files[name])
            localized[name] = (args.base / name).read_bytes()
            if sha(originals[name]) != item['source_sha256'] or sha(localized[name]) != item['localized_sha256']:
                raise ValueError(f'{name}: disc or localized file differs from the base pack audit')
            if len(originals[name]) != len(localized[name]) or len(originals[name]) % SECTOR and name != '1ST.BIN':
                raise ValueError(f'{name}: size changed or not whole sectors')
        movie_extents = [(fad, fad + (size + SECTOR - 1) // SECTOR) for name, (fad, size) in files.items()
                         if name.upper().endswith('.AVI')]
        all_extents = {name: (fad, fad + (size + SECTOR - 1) // SECTOR) for name, (fad, size) in files.items()}
    load = target['first_read']['load_address']
    executable = originals['1ST.BIN']
    names = executable[ARCHIVE_NAMES - load:ARCHIVE_NAMES - load + 0xd0]
    position = 0
    for name in ARCHIVES:  # the descriptor order the runtime's archive index relies on
        position = names.find(name.encode() + b'\0', position)
        if position < 0:
            raise ValueError(f'1ST.BIN: archive name table does not list {name} in descriptor order')
        position += len(name)
    for address, expected in ((0x0603e4b0, LOADER_CHECK), (0x0603e370, LOADER_ENTRY),
                              (0x0603e4d0, struct.pack('>I', 0x0607b520)),
                              (RENDERER_LITERAL, struct.pack('>I', 0x0603ead2)),
                              *((address, expected) for (address, _), expected in zip(MOVIE_SPANS, MOVIE_CHECK))):
        if executable[address - load:address - load + len(expected)] != expected:
            raise ValueError(f'1ST.BIN: bytes at {address:#x} differ from T-20115G V1.001')

    # Changed sectors per file; they must be exactly what the base pack replaces.
    ours, changed, per_file = {}, {}, {}
    for name in sorted(localized):
        fad = files[name][0]
        padded_old = originals[name] + bytes(-len(originals[name]) % SECTOR)
        padded_new = localized[name] + bytes(-len(localized[name]) % SECTOR)
        sectors = [i for i in range(len(padded_old) // SECTOR)
                   if padded_old[i * SECTOR:(i + 1) * SECTOR] != padded_new[i * SECTOR:(i + 1) * SECTOR]]
        for i in sectors:
            ours[fad + i] = padded_new[i * SECTOR:(i + 1) * SECTOR]
        per_file[name] = dict(changed_sectors=len(sectors),
                              changed_bytes=sum(a != b for a, b in zip(originals[name], localized[name])))
        if name == '1ST.BIN':
            continue
        if name not in HOOKED:
            raise ValueError(f'{name}: replaced by the SD pack but not read through the hooked loader')
        header, table = members(originals[name], name)
        if members(localized[name], name) != (header, table):
            raise ValueError(f'{name}: member table changed')
        covered = set()
        for offset, count in table:
            covered.update(range(offset, offset + count))
        outside = [i for i in sectors if i not in covered or i < header]
        if outside:
            raise ValueError(f'{name}: changed sectors {outside[:8]} are in no member; the loader hook cannot '
                             'deliver them')
        hit = sorted({m for m, (offset, count) in enumerate(table) if any(offset <= i < offset + count
                                                                         for i in sectors)})
        per_file[name].update(changed_members=len(hit), members=len(table))
        changed[ARCHIVES.index(name)] = sectors
    base_fmap = fmap_sectors(base_pack)
    if base_fmap != ours:
        raise ValueError('changed sectors differ from the base pack FMAP '
                         f'({len(base_fmap)} FMAP sectors, {len(ours)} computed)')
    movie_report = None
    if args.movie_pack:
        movie = fmap_sectors(args.movie_pack)
        if any(movie.get(fad) != data for fad, data in ours.items()):
            raise ValueError('--movie-pack does not carry the base pack sectors unchanged')
        extra = sorted(set(movie) - set(ours))
        stray = [fad for fad in extra if not any(a <= fad < b for a, b in movie_extents)]
        if stray:
            raise ValueError(f'--movie-pack replaces non-movie sectors the base does not: {stray[:8]}')
        clips = sorted(name for name, (a, b) in all_extents.items() if any(a <= fad < b for fad in extra))
        movie_report = dict(pack=str(args.movie_pack), sha256=sha(args.movie_pack.read_bytes()),
                            movie_sectors_not_carried=len(extra), clips=clips)

    overlay, rows = build_overlay(changed, originals, localized)
    # Model the runtime over every member of every archive: the result must be the localized file.
    for index, name in enumerate(HOOKED):
        if name not in originals:
            continue
        _, table = members(originals[name], name)
        for offset, count in table:
            buffer = bytearray(originals[name][offset * SECTOR:(offset + count) * SECTOR])
            written, skipped = apply_overlay(overlay, index, offset, count, buffer)
            if skipped or bytes(buffer) != localized[name][offset * SECTOR:(offset + count) * SECTOR]:
                raise ValueError(f'{name}: overlay model does not reproduce the member at sector {offset}')
            again = apply_overlay(overlay, index, offset, count, buffer)  # a second pass must write nothing
            if again != (0, written):
                raise ValueError(f'{name}: overlay is not idempotent at sector {offset}')
    reserved = [(load, 12), (RENDERER_LITERAL, 4), (0x0607b260, 4), (0x0607b268, 4), *LOADER_SPANS, *MOVIE_SPANS,
                *((address, 4) for address, _ in build_sd.VOICE_CHECKS)]
    exec_blob, exec_ranges = build_exec(originals['1ST.BIN'], localized['1ST.BIN'], load, reserved)
    patched = bytearray(originals['1ST.BIN'])
    for offset, data in exec_ranges:
        patched[offset:offset + len(data)] = data
    if bytes(patched) != localized['1ST.BIN']:
        raise ValueError('1ST.BIN ranges do not reproduce the localized executable')
    build_sd.check_voice_executable(localized['1ST.BIN'], load, 'localized 1ST.BIN')

    # Movie captions: every clip's slot, size and length must be what the runtime will see on the disc.
    captions, caption_report = movie_captions.build(executable, load, args.avi_dir, only=set(alias) or None,
                                                    alias=alias)
    with Disc(args.image) as disc:
        for name, info in caption_report['infos'].items():
            head = disc.file_bytes(*files[f'{name}.AVI'])[:4096]
            if head != (args.avi_dir / f'{name}.AVI').read_bytes()[:4096]:
                raise ValueError(f'{name}.AVI in --avi-dir is not the disc\'s movie')
    for row in caption_report['cues']:
        slot = caption_report['indices'][alias.get(row['clip'], row['clip'])]
        found = movie_captions.lookup(captions, slot, row['first'])
        if not found or movie_captions.lookup(captions, slot, row['end'] - 1) != found:
            raise ValueError(f'caption table does not return {row["clip"]} frame {row["first"]}')

    args.out.mkdir(parents=True)
    out = args.out.resolve()
    (out / 'overlay.bin').write_bytes(overlay)
    (out / 'movie-captions.bin').write_bytes(captions)
    (out / 'movie-captions.json').write_text(json.dumps(caption_report, indent=1, ensure_ascii=False) + '\n')
    (out / 'exec-ranges.bin').write_bytes(exec_blob)
    data_source = out / 'disc-data.S'
    data_source.write_text(
        '/* Written by build_disc.py: tables for disc_entry.c. */\n'
        '    .section .rodata\n    .align 2\n    .global _bm_disc_overlay\n_bm_disc_overlay:\n'
        f'    .incbin "{out / "overlay.bin"}"\n    .align 2\n    .global _bm_disc_exec\n_bm_disc_exec:\n'
        f'    .incbin "{out / "exec-ranges.bin"}"\n    .align 2\n    .global _bm_movie_captions\n'
        f'_bm_movie_captions:\n    .incbin "{out / "movie-captions.bin"}"\n    .align 2\n')
    font, voice = args.base / 'paired-font.c', args.base / 'voice-subtitles.c'
    elf = out / 'disc-entry.elf'
    pack = out / ('T-20115G_V1.001.lang' if not alias else 'caption-alias-test.lang')
    trans = [sys.executable, str(ROOT / 'tools' / 'trans')]
    subprocess.run([*trans, 'compile', str(HERE / 'disc_entry.c'), str(HERE / 'disc_hook.S'),
                    str(HERE / 'disc_movie.c'), str(HERE / 'disc_movie_hook.S'), str(font), str(voice),
                    str(data_source), '-o', str(elf)], check=True)
    subprocess.run([*trans, 'pack', '--elf', str(elf), '--image', str(args.image), '--target', str(TARGET),
                    '--physical-disc', '-o', str(pack)], check=True)
    subprocess.run([*trans, 'check', str(pack), str(args.image)], check=True)

    # Emulator aid: the pack's BLOB as the MCU leaves it on a disc boot (DISC word = 1) and the 12-byte
    # entry jump the Saturn-side firmware writes over the first-read entry.
    version, sections = eng_fmap.parse_pack(pack.read_bytes())
    if set(sections) != {b'MTCH', b'ENTR', b'BLOB', b'DISC'}:
        raise ValueError(f'unexpected pack sections {sorted(sections)}')
    address, size = struct.unpack_from('<II', sections[b'BLOB'])
    blob = bytearray(sections[b'BLOB'][8:])
    word = struct.unpack('<I', sections[b'DISC'])[0]
    if address != BLOB_BASE or size != len(blob) or word + 4 > len(blob):
        raise ValueError('unexpected BLOB or DISC layout')
    struct.pack_into('>I', blob, word, 1)
    emu = out / 'emu'
    emu.mkdir()
    (emu / 'blob.bin').write_bytes(blob)
    (emu / 'entry.bin').write_bytes(bytes.fromhex('d001402b00090009') + struct.pack('>I', BLOB_BASE))
    pack_audit = json.loads(pack.with_suffix('.audit.json').read_text())
    summary = dict(
        pack=str(pack), pack_bytes=pack.stat().st_size, pack_sha256=sha(pack.read_bytes()),
        blob_bytes=len(blob), boot_info_offset=pack_audit['sdk_boot_info_offset'],
        sections=sorted(tag.decode() for tag in sections), base_pack=str(base_pack),
        base_pack_sha256=audit['pack_sha256'], overlay=dict(bytes=len(overlay), sectors=rows, sha256=sha(overlay)),
        executable=dict(ranges=len(exec_ranges), changed_bytes=per_file['1ST.BIN']['changed_bytes'],
                        table_bytes=len(exec_blob)),
        files=per_file, movies=movie_report,
        movie_captions=dict(caption_report['summary'], sha256=sha(captions), alias=alias or None,
                            decoder=0x06039020, leaves=[0x0603919e, 0x060391ac], frame_cell=0x0608697c,
                            movie_cell=0x06086954),
        hook=dict(loader=0x0603e370, site=0x0603e4bc, resume=0x0603e4c8, descriptors=0x0608abc8))
    (out / 'build-summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(f'Overlay: {rows} sectors of {len(changed)} archives in {len(overlay)} bytes; '
          f'1ST.BIN: {len(exec_ranges)} ranges; BLOB {len(blob)} bytes')
    print(f'Movie captions: {caption_report["summary"]["cues"]} cues in {len(captions)} bytes')
    print(f'Pack: {pack} ({summary["pack_bytes"]} bytes, sha256 {summary["pack_sha256"]})')
    return summary


if __name__ == '__main__':
    main()
