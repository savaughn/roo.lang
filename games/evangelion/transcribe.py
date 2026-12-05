#!/usr/bin/env python3
"""Decode matching local ADP streams and retain offline Japanese ASR evidence."""
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('movies', type=int, nargs='+', help='numeric FILM IDs')
    parser.add_argument('--assets', type=Path, required=True)
    parser.add_argument('--models', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True, help='local output root')
    parser.add_argument('--threads', type=int, default=4)
    args = parser.parse_args()
    catalog = Path(__file__).resolve().parent / 'research/movies.json'
    streams = {row['name']: row for row in json.loads(catalog.read_text())['streams']}
    jobs = []
    for cue in args.movies:
        video = streams.get(f'{cue:04}.CPK')
        audio = streams.get(f'{cue - 1:04}.ADP')
        if not video or video['kind'] != 'FILM' or not audio or audio['kind'] != 'AIFF/APCM':
            parser.error(f'{cue}: no matching FILM/ADP pair')
        source = args.assets / audio['name']
        if hashlib.sha256(source.read_bytes()).hexdigest() != audio['sha256']:
            parser.error(f'{source}: hash does not match the revision catalog')
        folder = args.out / f'{cue:04}'
        if folder.exists() or any(job[0] == folder for job in jobs):
            parser.error(f'{folder}: choose a new output path')
        jobs.append((folder, source, audio, video))

    from faster_whisper import WhisperModel
    model = WhisperModel('medium', device='cpu', compute_type='int8', cpu_threads=args.threads,
                         download_root=str(args.models), local_files_only=True)
    for folder, source, audio, video in jobs:
        folder.mkdir(parents=True, exist_ok=False)
        original, speech = folder / 'original.wav', folder / 'speech.wav'
        subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-n', '-i', str(source),
                        '-map', '0:a:0', '-c:a', 'pcm_s16le', str(original)], check=True)
        subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-n', '-i', str(original),
                        '-ac', '1', '-ar', '16000', str(speech)], check=True)
        segments, info = model.transcribe(str(speech), language='ja', task='transcribe',
                                          word_timestamps=True, condition_on_previous_text=False,
                                          vad_filter=False)
        result = {'movie': video['name'], 'movie_sha256': video['sha256'],
                  'clock_hz': video['clock_hz'], 'movie_seconds': video['duration_seconds'],
                  'audio': audio['name'], 'audio_sha256': audio['sha256'],
                  'speech_sha256': hashlib.sha256(speech.read_bytes()).hexdigest(),
                  'model': 'faster-whisper medium, CPU int8, local-only',
                  'language': info.language, 'segments': [asdict(segment) for segment in segments]}
        (folder / 'asr-ja.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        print(f'{video["name"]}: {len(result["segments"])} ASR segments in {folder}', flush=True)


if __name__ == '__main__':
    main()
