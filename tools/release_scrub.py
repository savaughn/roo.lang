#!/usr/bin/env python3
"""Keep game scripts, private paths and game files out of commits.

Working copies may hold the games' Japanese source lines: they help local
translation work, and tools fill them in again from a disc. The published
repository leaves those fields blank. This tool blanks them in what is staged,
never in the working copy.

    python3 tools/release_scrub.py check            # every file that would be committed
    python3 tools/release_scrub.py check --index    # what is staged now
    python3 tools/release_scrub.py stage PATH...    # git add, with the fields blanked
    python3 tools/release_scrub.py export DIR       # scrubbed copy of the publishable tree

Blanked: a string containing Japanese script under a JSON key or CSV column named
in SOURCE_KEYS (and ASR text in an `asr` object), in any JSON or CSV file. Fields
that hold glyph codes rather than Japanese characters are left alone. Notes,
glyph maps and Markdown that quote single words are not changed.

Refused by `check`: home, scratch and backup-volume paths; files with a game
file extension (FORBIDDEN_SUFFIXES).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JAPANESE = re.compile('[぀-ヿ一-鿿ｦ-ﾟ]')
SOURCE_KEYS = {'original', 'japanese', 'ja', 'jp', 'asr_ja'}
ASR_KEYS = {'text', 'segments'}
PRIVATE_PATH = re.compile(r'/Users/[A-Za-z0-9._-]+|/Volumes/[A-Za-z0-9._-]+|/private/tmp/|/home/[a-z0-9._-]+/')
FORBIDDEN_SUFFIXES = {'.pac', '.bin', '.cue', '.iso', '.cpk', '.wav', '.lang', '.eng', '.chd', '.img'}
TEXT_SUFFIXES = {'.json', '.csv', '.md', '.txt', '.py', '.c', '.h', '.s', '.S', '.js', '.cjs', '.toml',
                 '.sh', '.ld', '.patch', '.html', '.css', '.swift', '.TXT'}


def blank(value):
    """Blank every Japanese string inside value, keeping its shape."""
    if isinstance(value, str):
        return '' if JAPANESE.search(value) else value
    if isinstance(value, list):
        return [blank(v) for v in value]
    if isinstance(value, dict):
        return {k: blank(v) for k, v in value.items()}
    return value


def scrub_object(value, count):
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if key in SOURCE_KEYS or (key == 'asr' and isinstance(item, dict)):
                new = blank(item) if key in SOURCE_KEYS else {
                    k: blank(v) if k in ASR_KEYS else scrub_object(v, count) for k, v in item.items()}
                if new != item:
                    count[0] += 1
                out[key] = new
            else:
                out[key] = scrub_object(item, count)
        return out
    if isinstance(value, list):
        return [scrub_object(v, count) for v in value]
    return value


def scrub_json(text: str) -> tuple[str, int]:
    data = json.loads(text)
    count = [0]
    new = scrub_object(data, count)
    if not count[0]:
        return text, 0
    match = re.search(r'\n( +)\S', text)
    indent = len(match.group(1)) if match else None
    ascii_only = not JAPANESE.search(text) and '\\u' in text
    out = json.dumps(new, indent=indent, ensure_ascii=ascii_only,
                     separators=(',', ':') if indent is None and '": ' not in text else None)
    return out + ('\n' if text.endswith('\n') else ''), count[0]


def scrub_csv(text: str) -> tuple[str, int]:
    lines = text.splitlines(keepends=True)
    if not lines:
        return text, 0
    header = next(csv.reader([lines[0]]))
    columns = [i for i, name in enumerate(header) if name.strip().lower() in SOURCE_KEYS]
    if not columns:
        return text, 0
    newline = '\r\n' if lines[0].endswith('\r\n') else '\n'
    rows = list(csv.reader(io.StringIO(text)))
    count = 0
    for row in rows[1:]:
        for i in columns:
            if i < len(row) and JAPANESE.search(row[i]):
                row[i] = ''
                count += 1
    if not count:
        return text, 0
    out = io.StringIO()
    csv.writer(out, lineterminator=newline).writerows(rows)
    result = out.getvalue()
    if not text.endswith(('\n', '\r')):
        result = result.rstrip('\r\n')
    return result, count


def scrub(path: str, data: bytes) -> tuple[bytes, int]:
    suffix = Path(path).suffix.lower()
    if suffix not in ('.json', '.csv'):
        return data, 0
    text = data.decode('utf-8')
    new, count = (scrub_json if suffix == '.json' else scrub_csv)(text)
    return new.encode('utf-8'), count


def git(*args, data=None):
    return subprocess.run(['git', *args], cwd=ROOT, input=data, capture_output=True, check=True).stdout


def publishable():
    out = git('ls-files', '-z', '--cached', '--others', '--exclude-standard')
    return sorted(p for p in out.decode().split('\0') if p and (ROOT / p).is_file())


def problems(path: str, data: bytes) -> list[str]:
    found = []
    if Path(path).suffix.lower() in FORBIDDEN_SUFFIXES:
        found.append('game or pack file')
    if Path(path).suffix in TEXT_SUFFIXES or Path(path).suffix.lower() in TEXT_SUFFIXES:
        try:
            text = data.decode('utf-8')
        except UnicodeDecodeError:
            return found
        if path != 'tools/release_scrub.py':
            for match in sorted(set(PRIVATE_PATH.findall(text))):
                found.append(f'private path {match}')
        _, count = scrub(path, data)
        if count:
            found.append(f'{count} Japanese source field(s)')
    return found


def cmd_check(args):
    if args.index:
        entries = git('ls-files', '-z', '--stage').decode().split('\0')
        items = []
        for entry in filter(None, entries):
            meta, path = entry.split('\t', 1)
            items.append((path, git('cat-file', 'blob', meta.split()[1])))
    else:
        paths = args.paths or publishable()
        items = [(p, (ROOT / p).read_bytes()) for p in paths]
    bad = 0
    for path, data in items:
        for problem in problems(path, data):
            print(f'{path}: {problem}')
            bad += 1
    print(f'{len(items)} files, {bad} problem(s)')
    return 1 if bad else 0


def cmd_stage(args):
    for path in args.paths:
        rel = str(Path(path).resolve().relative_to(ROOT))
        data, count = scrub(rel, (ROOT / rel).read_bytes())
        left = [p for p in problems(rel, data) if 'Japanese' not in p]
        if left:
            raise SystemExit(f'{rel}: refusing to stage: {"; ".join(left)}')
        blob = git('hash-object', '-w', '--stdin', data=data).decode().strip()
        mode = '100755' if (ROOT / rel).stat().st_mode & 0o111 else '100644'
        git('update-index', '--add', '--cacheinfo', f'{mode},{blob},{rel}')
        if count:
            print(f'{rel}: staged with {count} field(s) blanked')
    return 0


def cmd_export(args):
    out = Path(args.dir)
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f'{out} is not empty')
    total = 0
    for path in publishable():
        data, count = scrub(path, (ROOT / path).read_bytes())
        total += count
        target = out / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        shutil.copymode(ROOT / path, target)
    print(f'exported to {out}, {total} field(s) blanked')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('check', help='report what must not be committed')
    p.add_argument('--index', action='store_true', help='check staged blobs instead of files')
    p.add_argument('paths', nargs='*')
    p.set_defaults(func=cmd_check)
    p = sub.add_parser('stage', help='git add with Japanese source fields blanked')
    p.add_argument('paths', nargs='+')
    p.set_defaults(func=cmd_stage)
    p = sub.add_parser('export', help='write a scrubbed copy of the publishable tree')
    p.add_argument('dir')
    p.set_defaults(func=cmd_export)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
