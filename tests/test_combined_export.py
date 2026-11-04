"""Loopback API integration for combined subtitle/text pack export."""
import base64
import json
from pathlib import Path
import struct
import sys
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import eng_fmap
from editor_server import EditorServer
from saturn_disc import Disc
import text_rebuild


def iso_record(name, lba, size, directory=False):
    raw_name = name if isinstance(name, bytes) else name.encode("ascii")
    row = bytearray(33 + len(raw_name) + (len(raw_name) % 2 == 0))
    row[0] = len(row)
    struct.pack_into("<I", row, 2, lba)
    struct.pack_into("<I", row, 10, size)
    row[25] = 2 if directory else 0
    row[32] = len(raw_name)
    row[33:33 + len(raw_name)] = raw_name
    return row


def make_message_file():
    rec = b"\x21\x15\x80\x02\xcc\x22"
    source_bitmaps = [bytes([0x11]) * 128, bytes([0x22]) * 128]
    first, glyph_off, old_end = 16, 128, 3200
    data = bytearray(3300)
    struct.pack_into(">3I", data, 0, 12, glyph_off, old_end)
    struct.pack_into(">I", data, 12, first - 12)
    data[first:first + len(rec)] = rec
    data[glyph_off:glyph_off + len(source_bitmaps) * 128] = b"".join(source_bitmaps)
    data[old_end:] = bytes((i * 7) % 256 for i in range(len(data) - old_end))

    raw = text_rebuild.parser.records(data)[0]
    rows, line, line_index = [], [], 0
    for kind, value in text_rebuild.parser.tokens(raw):
        if kind == "g":
            bitmap = data[glyph_off + value * 128:glyph_off + (value + 1) * 128]
            line.append(source_bitmaps.index(bitmap))
        elif kind == "s":
            line.append(-1)
        elif line:
            rows.append({"id": f"MSG.BIN:0:{line_index}", "file": "MSG.BIN", "record": 0,
                         "line": line_index, "glyphs": line, "original": "源文", "text": "",
                         "note": "", "uncertain": 0, "readingStatus": "ocr-draft"})
            line, line_index = [], line_index + 1
    source = {
        "format": "roo-text", "version": 1, "id": "rayearth-test", "name": "Test text",
        "identity": "GS-9018 V1.007", "glyphs": [bitmap.hex() for bitmap in source_bitmaps],
        "records": [{"file": "MSG.BIN", "record": 0, "raw": raw.hex()}], "rows": rows,
    }
    source["rows"][0]["text"] = "Hello"
    return bytes(data), source


def make_iso(message):
    boot = bytearray(2048)
    boot[:16] = b"ENTRY ORIGINAL!!"
    data = bytearray(40 * 2048)
    data[:16] = b"SEGA SEGASATURN "
    data[0x20:0x30] = b"GS-9018 V1.007  "
    pvd = 16 * 2048
    data[pvd:pvd + 7] = b"\x01CD001\x01"
    root = iso_record(b"\0", 20, 2048, True)
    data[pvd + 156:pvd + 156 + len(root)] = root
    directory = root + iso_record(b"\1", 20, 2048, True)
    directory += iso_record("BOOT.BIN;1", 21, len(boot))
    directory += iso_record("MSG.BIN;1", 22, len(message))
    data[20 * 2048:20 * 2048 + len(directory)] = directory
    data[21 * 2048:22 * 2048] = boot
    data[22 * 2048:22 * 2048 + len(message)] = message
    return bytes(data)


def matching_pack(disc):
    identity, ip_crc = disc.identity()
    first_fad, first_size = 171, 2048
    mtch = identity + struct.pack("<IIII", ip_crc,
                                   zlib.crc32(disc.file_bytes(first_fad, first_size)),
                                   first_fad, first_size)
    entr = struct.pack("<IHHI", first_fad, 0, 0, 0x06000000) + disc.read(first_fad)[:12]
    blob = struct.pack("<II", 0x02800000, 16) + bytes(range(16))
    sections = {b"MTCH": mtch, b"ENTR": entr, b"BLOB": blob,
                b"EDIT": json.dumps({"fixture": "subtitle metadata"}).encode(),
                b"ZZZZ": b"opaque known payload"}
    return eng_fmap.serialize_pack(sections), blob


class CombinedExportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cache = self.root / "cache"
        self.message, self.source = make_message_file()
        self.iso = self.root / "rayearth.iso"
        self.original_iso = make_iso(self.message)
        self.iso.write_bytes(self.original_iso)
        self.disc = Disc(self.iso)
        self.addCleanup(self.disc.close)
        self.pack, self.blob = matching_pack(self.disc)
        self.server = EditorServer(self.cache)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = self.server.url.rsplit("/", 1)[0] + "/"
        self.url = self.base + "api/export"

    def post(self, payload, headers=None):
        request_headers = {"Content-Type": "application/json"}
        request_headers.update(headers or {})
        body = json.dumps(payload).encode()
        request = Request(self.url, data=body, headers=request_headers, method="POST")
        try:
            with urlopen(request) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            body = error.read()
            try:
                body = json.loads(body)
            except (UnicodeDecodeError, json.JSONDecodeError):
                body = body.decode("utf-8", "replace")
            return error.code, body

    def payload(self, text_sources=None):
        return {"pack": base64.b64encode(self.pack).decode(), "source": str(self.iso),
                "textSources": text_sources if text_sources is not None else [self.source]}

    def test_export_combines_text_fmap_and_preserves_known_pack_sections_and_disc(self):
        before = self.iso.read_bytes()
        status, response = self.post(self.payload())
        self.assertEqual(status, 200, response)
        output = base64.b64decode(response["pack"], validate=True)
        version, sections = eng_fmap.parse_pack(output)
        self.assertEqual(version, 2)
        self.assertEqual(sections[b"BLOB"], self.blob)
        self.assertEqual(sections[b"EDIT"], json.dumps({"fixture": "subtitle metadata"}).encode())
        self.assertEqual(sections[b"ZZZZ"], b"opaque known payload")
        self.assertNotIn(b"FILE", sections)
        runs = eng_fmap._decode_fmap_runs(sections[b"FMAP"])
        replacement_sectors = {}
        for fad, count, _, fresh in runs:
            for index in range(count):
                replacement_sectors[fad + index] = fresh[index * 2048:(index + 1) * 2048]
        rebuilt = b"".join(replacement_sectors.get(172 + offset // 2048,
                                                   self.disc.read(172 + offset // 2048))
                            for offset in range(0, len(self.message), 2048))[:len(self.message)]
        rebuilt_records = text_rebuild.parser.records(rebuilt)
        controls = [value for kind, value in text_rebuild.parser.tokens(rebuilt_records[0]) if kind == "c"]
        self.assertIn(b"\x15\x80\x02\xcc", controls)
        self.assertGreater(response["audit"]["translatedRows"], 0)
        self.assertEqual(self.iso.read_bytes(), before)

    def test_route_security_and_export_size_limit(self):
        wrong_token = self.url.replace(self.server.token, "incorrect")
        with self.assertRaises(HTTPError):
            urlopen(Request(wrong_token, data=b"{}", headers={"Content-Type": "application/json"}, method="POST"))
        for headers in ({"Host": "attacker.invalid"}, {"Origin": "https://attacker.invalid"}):
            status, _ = self.post(self.payload(), headers)
            self.assertEqual(status, 403)

        request = Request(self.url, headers={"Content-Type": "application/json",
                                               "Content-Length": str(64 * 1024 * 1024 + 1)}, method="POST")
        try:
            urlopen(request)
            self.fail("oversized export request was accepted")
        except HTTPError as error:
            self.assertEqual(error.code, 400)
            self.assertIn("bounded JSON", error.read().decode())

    def test_disc_and_text_mismatches_fail_without_partial_pack_or_mutating_disc(self):
        original = self.iso.read_bytes()
        altered_disc = bytearray(original)
        altered_disc[21 * 2048 + 100] ^= 1
        self.iso.write_bytes(altered_disc)
        status, response = self.post(self.payload())
        self.assertEqual(status, 400)
        self.assertNotIn("pack", response)
        self.iso.write_bytes(original)

        for mutate in ("raw", "glyph"):
            source = json.loads(json.dumps(self.source))
            if mutate == "raw":
                source["records"][0]["raw"] = "21"
            else:
                source["rows"][0]["glyphs"] = [1]
            status, response = self.post(self.payload([source]))
            self.assertEqual(status, 400, response)
            self.assertNotIn("pack", response)
            self.assertEqual(self.iso.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
