#!/usr/bin/env python3
"""Extract Sakura Wars 2 disc 1 movie audio and run local Japanese ASR (faster-whisper medium).

Per movie: extract SAKURA1/SK2MV_NN.CAK from the disc (read-only), extract original-rate PCM
and a mono 16 kHz recognition copy with ffmpeg, then write asr-ja.json. Movies whose
asr-ja.json already exists are skipped, so an interrupted run can resume.

--vad runs one retry pass with vad_filter=True and writes asr-ja-vad.json instead.
--validate checks the draft subtitle CSVs without loading any model or disc.
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SUBTITLE_DIR = Path(__file__).resolve().parents[1] / 'subtitles'
FFMPEG = '/opt/homebrew/bin/ffmpeg'
FFPROBE = '/opt/homebrew/bin/ffprobe'
MOVIE_RE = re.compile(r'^SAKURA1/(SK2MV_(\d{2}))\.CAK$')
HEADER = ['id', 'japanese', 'english', 'note', 'cue', 'start', 'end']
FPS = 30
MODEL_DESC = 'faster-whisper medium, CPU int8, cpu_threads={threads}, local_files_only, language ja, task transcribe, word_timestamps, condition_on_previous_text=False'


def load_saturn_disc():
    spec = importlib.util.spec_from_file_location('saturn_disc', ROOT / 'tools' / 'saturn_disc.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as fp:
        for block in iter(lambda: fp.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def probe(path):
    proc = subprocess.run([FFPROBE, '-v', 'error', '-print_format', 'json', '-show_format', '-show_streams', str(path)],
                          capture_output=True, text=True, check=True)
    info = json.loads(proc.stdout)
    audio = [s for s in info.get('streams', []) if s.get('codec_type') == 'audio']
    duration = info.get('format', {}).get('duration')
    if duration is None:
        durations = [float(s['duration']) for s in info.get('streams', []) if s.get('duration')]
        duration = max(durations) if durations else None
    return audio, (float(duration) if duration is not None else None)


def extract_cak(disc, name, fad, size, folder):
    """Copy the disc movie into folder unless an identical copy is already there."""
    movie = name.rsplit('/', 1)[1]
    target = folder / movie
    data = disc.file_bytes(fad, size)
    if len(data) != size:
        raise RuntimeError(f'{name}: short read ({len(data)} of {size} bytes)')
    digest = sha256_bytes(data)
    if target.exists() and sha256_file(target) == digest:
        return target, digest, len(data), 'reused'
    tmp = target.with_name(target.name + '.part')
    tmp.write_bytes(data)
    tmp.replace(target)
    return target, digest, len(data), 'extracted'


def extract_audio(cak, folder):
    original, speech = folder / 'original.wav', folder / 'speech.wav'
    if not original.exists():
        subprocess.run([FFMPEG, '-v', 'error', '-nostdin', '-n', '-i', str(cak), '-map', '0:a:0', '-vn',
                        '-c:a', 'pcm_s16le', str(original)], check=True)
    if not speech.exists():
        subprocess.run([FFMPEG, '-v', 'error', '-nostdin', '-n', '-i', str(original), '-ac', '1', '-ar', '16000',
                        str(speech)], check=True)
    return original, speech


def round_float(value):
    return None if value is None else round(float(value), 4)


def transcribe(model, speech, vad):
    segments, info = model.transcribe(str(speech), language='ja', task='transcribe', word_timestamps=True,
                                      condition_on_previous_text=False, vad_filter=vad)
    rows = []
    for seg in segments:
        words = [{'start': round_float(w.start), 'end': round_float(w.end), 'word': w.word,
                  'probability': round_float(w.probability)} for w in (seg.words or [])]
        rows.append({'start': round_float(seg.start), 'end': round_float(seg.end), 'text': seg.text,
                     'avg_logprob': round_float(seg.avg_logprob), 'no_speech_prob': round_float(seg.no_speech_prob),
                     'words': words})
    return rows, info


def run_movies(args):
    from faster_whisper import WhisperModel
    disc_mod = load_saturn_disc()
    out_root = args.out.resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    with disc_mod.Disc(args.image) as disc:
        entries = {}
        for name, fad, size in disc.files():
            match = MOVIE_RE.match(name)
            if match:
                entries[int(match[2])] = (name, fad, size)
        wanted = sorted(entries) if not args.ids else sorted({int(i) for i in args.ids})
        missing = [i for i in wanted if i not in entries]
        if missing:
            raise SystemExit(f'not on this disc: {["SK2MV_%02d" % i for i in missing]}')
        print(f'{len(wanted)} movie(s) selected from {len(entries)} SK2MV movies on disc', flush=True)

        model = None
        if any(not (out_root / f'SK2MV_{i:02d}' / ('asr-ja-vad.json' if args.vad else 'asr-ja.json')).exists()
               for i in wanted):
            model = WhisperModel('medium', device='cpu', compute_type='int8', cpu_threads=args.threads,
                                 download_root=str(args.models), local_files_only=True)
        for number in wanted:
            name, fad, size = entries[number]
            movie = f'SK2MV_{number:02d}'
            folder = out_root / movie
            result_path = folder / ('asr-ja-vad.json' if args.vad else 'asr-ja.json')
            if result_path.exists():
                print(f'{movie}: skip, {result_path.name} exists', flush=True)
                continue
            started = time.time()
            folder.mkdir(parents=True, exist_ok=True)
            cak, cak_sha, cak_size, state = extract_cak(disc, name, fad, size, folder)
            audio_streams, duration = probe(cak)
            result = {'movie': movie, 'source': name, 'cak_sha256': cak_sha, 'cak_bytes': cak_size,
                      'duration_seconds': round_float(duration), 'has_audio': bool(audio_streams),
                      'audio_stream': None, 'model': MODEL_DESC.format(threads=args.threads) + (
                          ', vad_filter=True (retry pass)' if args.vad else ', vad_filter=False'),
                      'segments': []}
            if not audio_streams:
                result['note'] = 'no audio stream in CAK; no recognition run'
                print(f'{movie}: no audio stream, recorded and continuing', flush=True)
            else:
                first = audio_streams[0]
                result['audio_stream'] = {k: first.get(k) for k in ('codec_name', 'sample_rate', 'channels')}
                original, speech = extract_audio(cak, folder)
                result['speech_sha256'] = sha256_file(speech)
                result['speech_file'] = 'speech.wav'
                segments, info = transcribe(model, speech, args.vad)
                result['language'] = info.language
                result['language_probability'] = round_float(info.language_probability)
                result['segments'] = segments
            result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            logprobs = [s['avg_logprob'] for s in result['segments'] if s['avg_logprob'] is not None]
            low = f'{min(logprobs):.3f}' if logprobs else 'n/a'
            print(f'{movie}: cak {state} dur={result["duration_seconds"]}s segments={len(result["segments"])} '
                  f'min_avg_logprob={low} elapsed={time.time() - started:.0f}s -> {result_path}', flush=True)


def validate_csvs(args):
    problems = []
    report = []
    paths = sorted(SUBTITLE_DIR.glob('SK2MV_*.csv'))
    if not paths:
        raise SystemExit(f'no CSVs in {SUBTITLE_DIR}')
    for path in paths:
        number = int(re.search(r'SK2MV_(\d{2})', path.name)[1])
        prefix = f'{path.name}:'
        raw = path.read_bytes()
        if raw.startswith(b'\xef\xbb\xbf'):
            problems.append(f'{prefix} has a UTF-8 BOM')
        if b'\r' in raw:
            problems.append(f'{prefix} contains CR characters (use LF)')
        text = raw.decode('utf-8')
        lines = text.splitlines()
        if not lines or lines[0] != ','.join(HEADER):
            problems.append(f'{prefix} header is not exactly {",".join(HEADER)}')
            continue
        duration_frames = None
        asr = ROOT / 'build' / 'sakura-wars-2' / 'movies' / path.stem / 'asr-ja.json'
        if asr.exists():
            seconds = json.loads(asr.read_text(encoding='utf-8')).get('duration_seconds')
            duration_frames = None if seconds is None else int(seconds * FPS) + 2
        rows = list(csv.DictReader(text.splitlines()))
        spans = []
        for row_number, row in enumerate(rows, start=2):
            where = f'{prefix}{row_number}'
            if list(row.keys()) != HEADER:
                problems.append(f'{where} wrong column set')
                continue
            if not re.fullmatch(rf'mv{number:02d}_\d{{2}}', row['id']):
                problems.append(f'{where} id {row["id"]!r} does not match movie')
            if not row['japanese'].strip():
                problems.append(f'{where} empty japanese')
            if not row['note'].startswith('ASR-draft; no human listening'):
                problems.append(f'{where} note must start with "ASR-draft; no human listening"')
            if row['cue'] != str(number + 1):
                problems.append(f'{where} cue {row["cue"]!r} != {number + 1}')
            english = row['english']
            if not english:
                problems.append(f'{where} empty english')
            if any(not (32 <= ord(c) <= 126) for c in english):
                problems.append(f'{where} english has non-printable-ASCII characters')
            lines_en = english.split('|')
            if len(lines_en) > 2:
                problems.append(f'{where} english has {len(lines_en)} lines (max 2)')
            for line in lines_en:
                if len(line) > 28:
                    problems.append(f'{where} english line {len(line)} chars > 28: {line!r}')
            if len(english.encode('ascii', 'replace')) > 63:
                problems.append(f'{where} english {len(english)} bytes > 63')
            try:
                start, end = int(row['start']), int(row['end'])
            except ValueError:
                problems.append(f'{where} start/end not integers')
                continue
            if start < 0 or end <= start:
                problems.append(f'{where} bad span {start}-{end}')
            if duration_frames is not None and end > duration_frames:
                problems.append(f'{where} end {end} past movie duration ({duration_frames} frames)')
            spans.append((start, end, row['id']))
        for (s1, e1, id1), (s2, e2, id2) in zip(sorted(spans), sorted(spans)[1:]):
            if s2 < e1:
                problems.append(f'{prefix} overlap {id1} [{s1},{e1}) and {id2} [{s2},{e2})')
        uncertain = sum('UNCERTAIN' in r['note'] for r in rows)
        report.append((path.name, len(rows), uncertain))
    for name, count, uncertain in report:
        print(f'{name}: rows={count} uncertain={uncertain}')
    print(f'checked {len(paths)} file(s), problems={len(problems)}')
    for problem in problems:
        print('PROBLEM', problem)
    return 1 if problems else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('ids', nargs='*', help='movie numbers, e.g. 00 03 or SK2MV_03 (default: all on disc)')
    parser.add_argument('--image', type=Path, help='disc 1 CUE file')
    parser.add_argument('--models', type=Path, help='faster-whisper model cache directory')
    parser.add_argument('--out', type=Path, help='output root, one folder per movie')
    parser.add_argument('--threads', type=int, default=4)
    parser.add_argument('--vad', action='store_true', help='one retry pass with vad_filter=True (asr-ja-vad.json)')
    parser.add_argument('--validate', action='store_true', help='validate draft CSVs only')
    args = parser.parse_args()
    if args.validate:
        sys.exit(validate_csvs(args))
    missing = [name for name in ('image', 'models', 'out') if getattr(args, name) is None]
    if missing:
        parser.error('--image, --models and --out are required for transcription')
    run_movies(args)


if __name__ == '__main__':
    main()
