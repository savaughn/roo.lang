"""Synthetic disc/archive tests plus loopback API and media-seeking checks."""
import json
from pathlib import Path
import struct
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from subprocess import CompletedProcess
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from game_import import ChooseSource, import_game, unpack_archive
from saturn_disc import Disc
from editor_server import EditorServer


def record(name, lba, size, directory=False):
    raw_name = name if isinstance(name, bytes) else name.encode()
    row = bytearray(33 + len(raw_name) + (len(raw_name) % 2 == 0))
    row[0] = len(row)
    struct.pack_into('<I', row, 2, lba)
    struct.pack_into('<I', row, 10, size)
    row[25] = 2 if directory else 0
    row[32] = len(raw_name)
    row[33:33 + len(raw_name)] = raw_name
    return row


def make_iso():
    data = bytearray(32 * 2048)
    data[:16] = b'SEGA SEGASATURN '
    data[0x20:0x30] = b'TEST     V1.000  '
    data[16 * 2048:16 * 2048 + 7] = b'\1CD001\1'
    root = record(b'\0', 20, 2048, True)
    data[16 * 2048 + 156:16 * 2048 + 156 + len(root)] = root
    rows = root + record(b'\1', 20, 2048, True) + record('SCENE.DAT;1', 21, 16)
    data[20 * 2048:20 * 2048 + len(rows)] = rows
    data[21 * 2048:21 * 2048 + 16] = b'FILM' + bytes(12)
    return bytes(data)


class ImportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache = self.root / 'cache'

    def test_iso_signature_discovery_and_archive(self):
        source = self.root / 'game.iso'
        source.write_bytes(make_iso())
        result = import_game(source, self.cache, convert=False)
        self.assertEqual(result['fileCount'], 1)
        self.assertEqual(result['media'][0]['name'], 'SCENE.DAT')
        self.assertEqual(result['media'][0]['location']['fad'], 171)
        archive = self.root / 'game.zip'
        with zipfile.ZipFile(archive, 'w') as z:
            z.write(source, 'nested/game.iso')
        imported = import_game(archive, self.cache, convert=False)
        self.assertEqual(imported['media'][0]['size'], 16)
        self.assertFalse(imported['media'][0]['previewReady'])

    def test_raw_cue_index_and_source_preservation(self):
        cooked = make_iso()
        raw = bytearray(2352)  # Stored pregap before INDEX 01.
        for at in range(0, len(cooked), 2048):
            sector = bytearray(2352)
            sector[15] = 1
            sector[16:2064] = cooked[at:at + 2048]
            raw.extend(sector)
        source = self.root / 'track.bin'
        source.write_bytes(raw)
        cue = self.root / 'game.cue'
        cue.write_text('FILE "track.bin" BINARY\n TRACK 01 MODE1/2352\n INDEX 01 00:00:01\n')
        with Disc(cue) as disc:
            self.assertEqual(disc.file_bytes(171, 4), b'FILM')
        import_game(cue, self.cache, convert=False)
        self.assertEqual(source.read_bytes(), raw)

    def test_extracted_folder_and_ambiguous_source(self):
        folder = self.root / 'extracted'
        folder.mkdir()
        (folder / 'cutscene.data').write_bytes(b'FILM' + bytes(12))
        self.assertEqual(len(import_game(folder, self.cache, convert=False)['media']), 1)
        (folder / 'one.iso').write_bytes(make_iso())
        (folder / 'two.iso').write_bytes(make_iso())
        with self.assertRaises(ChooseSource) as error:
            import_game(folder, self.cache, convert=False)
        self.assertEqual(len(error.exception.candidates), 2)

    def test_zip_escape_and_invalid_extent_are_rejected(self):
        archive = self.root / 'bad.zip'
        with zipfile.ZipFile(archive, 'w') as z:
            z.writestr('../outside.iso', b'bad')
        with self.assertRaisesRegex(ValueError, 'Unsafe path'):
            unpack_archive(archive, self.cache, lambda s: None)
        self.assertFalse((self.root / 'outside.iso').exists())
        source = self.root / 'game.iso'
        source.write_bytes(make_iso())
        with Disc(source) as disc:
            with self.assertRaisesRegex(ValueError, 'outside'):
                disc.file_bytes(99999, 20)

    def test_loopback_host_origin_token_and_video_ranges(self):
        server = EditorServer(self.cache)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = server.url.rsplit('/', 1)[0] + '/'
        with urlopen(base + 'index.html') as response:
            self.assertIn(b'Import game', response.read())
            self.assertIn("frame-ancestors 'none'", response.headers['Content-Security-Policy'])
        for url, headers in [(server.url.replace(server.token, 'wrong'), {}),
                             (base + 'api/bootstrap', {'Origin': 'https://untrusted.example'}),
                             (base + 'api/bootstrap', {'Host': 'untrusted.example'})]:
            with self.assertRaises(HTTPError):
                urlopen(Request(url, headers=headers))
        previews = self.cache / 'previews'
        previews.mkdir()
        (previews / ('a' * 32 + '.mp4')).write_bytes(b'0123456789')
        with urlopen(Request(base + 'media/' + 'a' * 32 + '.mp4', headers={'Range': 'bytes=3-6'})) as response:
            self.assertEqual(response.status, 206)
            self.assertEqual(response.read(), b'3456')
            self.assertEqual(response.headers['Content-Range'], 'bytes 3-6/10')
        folder = self.root / 'empty'
        folder.mkdir()
        request = Request(base + 'api/import', data=json.dumps({'path': str(folder)}).encode(), headers={'Content-Type': 'application/json'})
        with urlopen(request) as response:
            job_id = json.load(response)['jobId']
        for _ in range(50):
            with urlopen(base + 'api/jobs/' + job_id) as response:
                job = json.load(response)
            if job['state'] == 'complete':
                break
            time.sleep(.01)
        self.assertEqual(job['state'], 'complete')
        self.assertEqual(job['result']['media'], [])

    def test_native_picker_selection_cancel_failure_and_validation(self):
        server = EditorServer(self.cache)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = server.url.rsplit('/', 1)[0] + '/api/pick-game'

        def request(kind, **headers):
            return urlopen(Request(url, data=json.dumps({'kind': kind}).encode(),
                                   headers={'Content-Type': 'application/json', **headers}))

        selected = str(self.root / 'Saturn game (Japan).cue')
        with patch('editor_server.subprocess.run') as picker:
            for kind, path in [('file', selected), ('folder', str(self.root)), ('file', '')]:
                picker.return_value = CompletedProcess([], 0, path, '')
                with request(kind) as response:
                    self.assertEqual(json.load(response), {'path': path})
                self.assertEqual(picker.call_args.args[0][-1], kind)
            picker.reset_mock()
            for kind, headers in [('invalid', {}), ('file', {'Origin': 'https://untrusted.example'})]:
                with self.assertRaises(HTTPError):
                    request(kind, **headers)
            picker.assert_not_called()
            picker.return_value = CompletedProcess([], 1, '', 'GUI unavailable')
            with self.assertRaises(HTTPError) as error:
                request('file')
            self.assertIn('Enter the game path manually', json.load(error.exception)['error'])
        self.assertEqual(server.jobs, {})  # Picking alone never starts an import.


if __name__ == '__main__':
    unittest.main()
