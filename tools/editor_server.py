"""Loopback-only editor host, import jobs, and seekable cached previews."""
from concurrent.futures import ThreadPoolExecutor
import base64
import binascii
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import secrets
import struct
import subprocess
import sys
import threading
from urllib.parse import unquote, urlsplit

from game_import import ChooseSource, import_game
from game_text_export import export_game_text

ROOT = Path(__file__).resolve().parents[1]


class EditorServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, cache, port=0, initial_source=None, initial_project=None):
        self.cache = Path(cache).resolve()
        self.cache.mkdir(parents=True, exist_ok=True)
        self.token = secrets.token_urlsafe(24)
        self.jobs = {}
        self.lock = threading.Lock()
        self.picker_lock = threading.Lock()
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.initial_project = json.loads(Path(initial_project).read_text(encoding='utf-8')) if initial_project else None
        super().__init__(('127.0.0.1', port), EditorHandler)
        self.url = f'http://127.0.0.1:{self.server_port}/{self.token}/index.html'
        self.initial_job = self.submit(initial_source) if initial_source else None

    def submit(self, source):
        with self.lock:
            if any(job['state'] in ('queued', 'running') for job in self.jobs.values()):
                raise ValueError('An import is already running. Wait for it to finish.')
            job_id = secrets.token_hex(12)
            self.jobs[job_id] = {'state': 'queued', 'message': 'Waiting to import'}

        def update(**values):
            with self.lock:
                self.jobs[job_id].update(values)

        def work():
            update(state='running')
            try:
                result = import_game(source, self.cache, lambda message: update(message=message))
                update(state='complete', result=result)
            except ChooseSource as exc:
                update(state='choose', message=str(exc), candidates=exc.candidates)
            except Exception as exc:
                update(state='failed', message=str(exc))

        self.worker.submit(work)
        return job_id

    def server_close(self):
        super().server_close()
        self.worker.shutdown(wait=True, cancel_futures=True)


class EditorHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def authorized_route(self):
        # Host validation also rejects DNS rebinding. No CORS headers are sent.
        expected = f'127.0.0.1:{self.server.server_port}'
        if self.headers.get('Host') != expected:
            self.send_error(403)
            return None
        origin = self.headers.get('Origin')
        if origin and origin != 'http://' + expected:
            self.send_error(403)
            return None
        prefix = '/' + self.server.token + '/'
        path = unquote(urlsplit(self.path).path)
        if not path.startswith(prefix):
            self.send_error(404)
            return None
        return path[len(prefix):]

    def common_headers(self):
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy', "default-src 'self'; connect-src 'self'; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")

    def json_response(self, data, status=200):
        raw = json.dumps(data).encode()
        self.send_response(status)
        self.common_headers()
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        route = self.authorized_route()
        if route is None:
            return
        if route == 'api/bootstrap':
            recent = []
            for path in sorted((self.server.cache / 'imports').glob('*.json'), key=lambda p: p.stat().st_mtime, reverse=True)[:12]:
                try:
                    result = json.loads(path.read_text())
                    recent.append({'name': result['name'], 'source': result['source']})
                except (ValueError, OSError, KeyError):
                    continue
            self.json_response({'jobId': self.server.initial_job, 'recent': recent, 'project': self.server.initial_project})
        elif re.fullmatch(r'api/jobs/[a-f0-9]{24}', route):
            with self.server.lock:
                job = self.server.jobs.get(route.rsplit('/', 1)[1])
                data = dict(job) if job else None
            self.json_response(data or {'error': 'Import job not found'}, 200 if job else 404)
        elif re.fullmatch(r'media/[a-f0-9]{32}\.mp4', route):
            self.send_file(self.server.cache / 'previews' / route.split('/')[1], 'video/mp4', ranges=True)
        elif route in ('index.html', 'editor.js', 'editor.css', 'pack.js', 'text-data.js', 'text-editor.js', 'tokens.css'):
            path = ROOT / 'tokens.css' if route == 'tokens.css' else ROOT / 'tools/editor' / route
            self.send_file(path, mimetypes.guess_type(str(path))[0] or 'application/octet-stream')
        else:
            self.send_error(404)

    def do_POST(self):
        route = self.authorized_route()
        if route is None:
            return
        if route not in ('api/import', 'api/export', 'api/pick-game'):
            self.send_error(404)
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            limit = 64 * 1024 * 1024 if route == 'api/export' else 16384
            if not 0 < length <= limit or self.headers.get('Content-Type') != 'application/json':
                raise ValueError('Expected a bounded JSON request')
            data = json.loads(self.rfile.read(length))
            if route == 'api/pick-game':
                if not isinstance(data, dict) or data.get('kind') not in ('file', 'folder'):
                    raise ValueError('Choose a file or folder')
                if not self.server.picker_lock.acquire(blocking=False):
                    raise ValueError('A game picker is already open')
                try:
                    result = subprocess.run(
                        [sys.executable, str(ROOT / 'tools/game_picker.py'), data['kind']],
                        capture_output=True, text=True)
                    if result.returncode:
                        raise ValueError('Could not open the file picker. Enter the game path manually.')
                    self.json_response({'path': result.stdout})
                finally:
                    self.server.picker_lock.release()
                return
            if route == 'api/export':
                if (not isinstance(data, dict) or not isinstance(data.get('pack'), str) or
                        not isinstance(data.get('source'), str) or not data['source'].strip() or
                        not isinstance(data.get('textSources'), list) or len(data['textSources']) > 100):
                    raise ValueError('Text export needs a runtime pack, text sources, and matching game image.')
                pack = base64.b64decode(data['pack'], validate=True)
                result, audit = export_game_text(pack, data['textSources'], data['source'], self.server.cache)
                self.json_response({'pack': base64.b64encode(result).decode('ascii'), 'audit': audit})
                return
            if not isinstance(data.get('path'), str) or not data['path'].strip():
                raise ValueError('Choose a game path')
            self.json_response({'jobId': self.server.submit(data['path'])}, 202)
        except (ValueError, OSError, binascii.Error) as exc:
            self.json_response({'error': str(exc)}, 400)
        except (KeyError, TypeError, IndexError, struct.error) as exc:
            self.json_response({'error': 'Invalid text export data: ' + str(exc)}, 400)

    def send_file(self, path, content_type, ranges=False):
        if not path.is_file():
            self.send_error(404)
            return
        size = path.stat().st_size
        start, end = 0, size - 1
        partial = False
        if ranges and self.headers.get('Range'):
            match = re.fullmatch(r'bytes=(\d*)-(\d*)', self.headers['Range'])
            if not match or not any(match.groups()):
                self.send_error(416)
                return
            a, b = match.groups()
            start = int(a) if a else max(0, size - int(b))
            end = min(size - 1, int(b)) if a and b else size - 1
            if start >= size or end < start:
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{size}')
                self.end_headers()
                return
            partial = True
        self.send_response(206 if partial else 200)
        self.common_headers()
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(end - start + 1))
        if ranges:
            self.send_header('Accept-Ranges', 'bytes')
        if partial:
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self.end_headers()
        try:
            with path.open('rb') as fp:
                fp.seek(start)
                remaining = end - start + 1
                while remaining:
                    data = fp.read(min(1024 * 1024, remaining))
                    if not data:
                        break
                    self.wfile.write(data)
                    remaining -= len(data)
        except (BrokenPipeError, ConnectionResetError):
            pass
