"""Validation and packaging contract for contributor localization inputs."""
import hashlib
import json
from pathlib import Path
import runpy
import struct
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import localization as loc
import eng_fmap
from saturn_disc import Disc
from test_combined_export import iso_record, make_iso


def sha(data):
    return hashlib.sha256(data).hexdigest()


class LocalizationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "adapter.toml").write_text(self.adapter_text(), encoding="utf-8")
        (self.root / "sub.csv").write_text("id,japanese,english,note,cue,start,end,movie\nline1,原文,Hello,,1,0,20,MOVIE.BIN\n", encoding="utf-8")
        (self.root / "asset.bin").write_bytes(b"0123456789")
        (self.root / "replacement.bin").write_bytes(b"DATA")
        self.manifest_path = self.root / "localization.toml"
        self.write_manifest()

    def adapter_text(self, extra="", game="TEST GAME       ", version=1, media='["image"]'):
        first = b"ENTRY ORIGINAL!!" + bytes(2032)
        return f'''format = "roo-game-adapter"
version = {version}
[game]
id = "test-game"
identity = "{game}"
ip_crc32 = 0
first_read_sha256 = "{sha(first)}"
[runtime]
sources = []
install = "install"
[target]
media = {media}
 [subtitles]
abi = 1
renderer = "fixture"
clock_hz = 60
max_active_players = 1
movies = ["MOVIE.BIN"]
{extra}'''

    def write_adapter(self, text=None):
        (self.root / "adapter.toml").write_text(text if text is not None else self.adapter_text(), encoding="utf-8")

    def write_manifest(self, extra="", version=1):
        self.manifest_path.write_text(f'''format = "roo-localization"
version = {version}
adapter = "adapter.toml"
subtitles = "sub.csv"
{extra}''', encoding="utf-8")

    def test_two_file_toml_schema_and_optional_subtitles(self):
        _, _, spec = loc.load_manifest(self.manifest_path)
        self.assertEqual(Path(spec["subtitles"]["script"]), (self.root / "sub.csv").resolve())
        self.write_adapter(self.adapter_text().replace(' [subtitles]\nabi = 1\nrenderer = "fixture"\nclock_hz = 60\nmax_active_players = 1\nmovies = ["MOVIE.BIN"]\n', ''))
        self.write_manifest(extra="", version=1)
        self.manifest_path.write_text('format="roo-localization"\nversion=1\nadapter="adapter.toml"\n', encoding="utf-8")
        _, _, spec = loc.load_manifest(self.manifest_path)
        self.assertNotIn("subtitles", spec)

    def test_contributor_schema_rejects_runtime_firmware_and_hook_fields(self):
        for field in ("runtime = {}", "firmware = {}", "firmware_target = \"rom\"", "hook = []", "hooks = []", "address = 123", "target = {}"):
            with self.subTest(field=field):
                self.write_manifest(extra=field + "\n")
                with self.assertRaises(ValueError):
                    loc.load_manifest(self.manifest_path)

    def test_unknown_localized_ids_and_duplicates_rejected(self):
        self.write_manifest('[[asset]]\nid="missing"\npath="asset.bin"\n')
        with self.assertRaisesRegex(ValueError, "undeclared"):
            loc.load_manifest(self.manifest_path)
        self.write_adapter(self.adapter_text(extra='[[asset]]\nid="asset1"\noffset=0\nlength=5\n'))
        for block in ('[[asset]]\nid="asset1"\npath="asset.bin"\n[[asset]]\nid="asset1"\npath="asset.bin"\n',
                      '[[replacement]]\nid="missing"\npath="replacement.bin"\n'):
            self.write_manifest(block)
            with self.assertRaises(ValueError):
                loc.load_manifest(self.manifest_path)

    def test_wrong_versions_identity_and_subtitle_abi_rejected(self):
        self.write_manifest(version=2)
        with self.assertRaises(ValueError): loc.load_manifest(self.manifest_path)
        self.write_manifest()
        self.write_adapter(self.adapter_text(version=2))
        with self.assertRaises(ValueError): loc.load_manifest(self.manifest_path)
        self.write_adapter(self.adapter_text().replace("abi = 1", "abi = 2"))
        with self.assertRaises(ValueError): loc.load_manifest(self.manifest_path)
        self.write_adapter(self.adapter_text(game="SHORT"))
        with self.assertRaises(ValueError): loc.load_manifest(self.manifest_path)

    def test_localized_asset_and_replacement_inputs_only_supply_id_and_path(self):
        self.write_adapter(self.adapter_text(extra='[[asset]]\nid="art"\noffset=0\nlength=5\n[[replacement]]\nid="strings"\nfile="DATA.BIN"\nsource_sha256="' + sha(b"DATA") + '"\n'))
        self.manifest_path.write_text('''format="roo-localization"
version=1
adapter="adapter.toml"
[[asset]]
id="art"
path="asset.bin"
[[replacement]]
id="strings"
path="replacement.bin"
''', encoding="utf-8")
        _, _, spec = loc.load_manifest(self.manifest_path)
        self.assertEqual(Path(spec["asset"][0]["path"]), (self.root / "asset.bin").resolve())
        self.assertEqual(Path(spec["replacement"][0]["path"]), (self.root / "replacement.bin").resolve())
        self.write_adapter(self.adapter_text(extra='[[asset]]\nid="art"\npath="adapter-owned.bin"\n'))
        with self.assertRaisesRegex(ValueError, "adapter asset"):
            loc.load_manifest(self.manifest_path)

    def test_track_inputs_resolve_adapter_capability_and_reject_mixing(self):
        self.manifest_path.write_text('''format="roo-localization"
version=1
adapter="adapter.toml"
[[track]]
id="opening"
movie="OPENING.BIN"
path="sub.csv"
''', encoding="utf-8")
        _, _, spec = loc.load_manifest(self.manifest_path)
        self.assertEqual(spec["subtitles"]["tracks"][0]["id"], "opening")
        self.manifest_path.write_text('''format="roo-localization"
version=1
adapter="adapter.toml"
subtitles="sub.csv"
[[track]]
id="opening"
movie="OPENING.BIN"
path="sub.csv"
''', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "track inputs"):
            loc.load_manifest(self.manifest_path)
        (self.root / "track.csv").write_text("id,english,start,end\nline1,Hello,0,20\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "track IDs"):
            loc.track_script({"input_directory": str(self.root), "tracks":[
                {"id":"same","movie":"OPENING.BIN","path":"track.csv"},
                {"id":"same","movie":"OTHER.BIN","path":"track.csv"}]}, self.root / "compiled.csv")

    def test_physical_disc_cannot_use_sector_replacements(self):
        self.write_adapter(self.adapter_text(extra='[[replacement]]\nid="strings"\nfile="DATA.BIN"\npath="replacement.bin"\nsource_sha256="' + sha(b"DATA") + '"\n', media='["physical-disc"]'))
        with self.assertRaisesRegex(ValueError, "physical-disc"):
            loc.load_manifest(self.manifest_path)

    def test_hook_original_mismatch_missing_symbol_asset_overlap_and_delta(self):
        base = {"hook": []}
        first = bytes(range(64))
        symbols = {"present": (0x02800020, "T")}
        good = {"name":"one", "address":0x06000010, "expected_hex":first[16:20].hex(), "bytes_hex":"01020304"}
        with self.assertRaisesRegex(ValueError, "mismatch"):
            loc.prepare_hooks({"hook":[{**good, "expected_hex":"ffffffff"}]}, first, 0x06000000, symbols, {})
        for target, assets in (({"symbol":"missing"}, {}), ({"asset":"missing"}, {})):
            with self.assertRaisesRegex(ValueError, "missing"):
                loc.prepare_hooks({"hook":[{k:v for k,v in good.items() if k != "bytes_hex"} | target]}, first, 0x06000000, symbols, assets)
        second = {"name":"two", "address":0x06000012, "expected_hex":first[18:22].hex(), "bytes_hex":"01020304"}
        with self.assertRaisesRegex(ValueError, "overlaps"):
            loc.prepare_hooks({"hook":[good, second]}, first, 0x06000000, symbols, {})
        patches, _ = loc.prepare_hooks({"hook":[{"name":"reloc", "address":0x06000020, "expected_hex":first[32:36].hex(), "symbol":"present", "addend":4}]}, first, 0x06000000, symbols, {})
        self.assertEqual(patches[0]["new_hex"], "02800024")

    def test_assets_alignment_slice_limit_and_replacement_guards(self):
        binary = self.root / "runtime.bin"; binary.write_bytes(b"R" * 17)
        with self.assertRaisesRegex(ValueError, "power of two"):
            loc.prepare_assets({"asset":[{"id":"a","path":"asset.bin","alignment":3}]}, self.root, binary, {})
        with self.assertRaisesRegex(ValueError, "length"):
            loc.prepare_assets({"asset":[{"id":"a","path":"asset.bin","offset":9,"length":2}]}, self.root, binary, {})
        with mock.patch.object(loc, "LIMIT", 24):
            with self.assertRaisesRegex(ValueError, "exceed"):
                loc.prepare_assets({"asset":[{"id":"a","path":"asset.bin","alignment":16}]}, self.root, binary, {})
        with Disc(self.make_disc()) as disc:
            with self.assertRaisesRegex(ValueError, "source mismatch"):
                loc.replacements({"replacement":[{"id":"r","file":"BOOT.BIN","path":"replacement.bin","source_sha256":"0"*64}]}, self.root, disc)
            with self.assertRaisesRegex(ValueError, "preserve file size"):
                loc.replacements({"replacement":[{"id":"r","file":"BOOT.BIN","path":"replacement.bin","source_sha256":sha(disc.file_bytes(171,2048))}]}, self.root, disc)

    def test_requirements_expose_contributor_inputs_without_integration_fields(self):
        report = loc.requirements(self.root / "adapter.toml")
        self.assertEqual(report["game"]["id"], "test-game")
        self.assertEqual(report["subtitles"]["required_csv_fields"], ["id", "english", "start", "end"])
        self.assertEqual(report["subtitles"]["movies"], ["MOVIE.BIN"])
        self.assertFalse({"runtime", "firmware", "hooks", "hook", "address", "ip_crc32"} & set(report))

    def test_localized_asset_relocation_recovers_the_exact_selected_bytes(self):
        binary = self.root / "runtime.bin"
        binary.write_bytes(b"R" * 17)
        assets, _ = loc.prepare_assets({"asset": [{"id": "menu", "path": "asset.bin",
                "offset": 2, "length": 5, "alignment": 16}]}, self.root, binary, {})
        self.assertEqual(assets["menu"], loc.BASE + 32)
        self.assertEqual(binary.read_bytes()[32:37], b"23456")
        first = bytes(range(64))
        delta = 0xfde40200
        patches, _ = loc.prepare_hooks({"hook": [{"name": "menu_pointer", "address": 0x06000020,
            "expected_hex": first[32:36].hex(), "asset": "menu", "addend": -delta}]},
            first, 0x06000000, {}, assets)
        stored = int(patches[0]["new_hex"], 16)
        self.assertEqual((stored + delta) & 0xffffffff, assets["menu"])

    def make_disc(self):
        data = bytearray(make_iso(bytes(3300)))
        # Fix the IP header to expose a 16-byte exact first-read file and retain the
        # small combined-export fixture's ISO directory structure.
        boot = b"ENTRY ORIGINAL!!" + bytes(2032)
        data[21*2048:22*2048] = boot
        ip = memoryview(data)[:2048]
        ip[0x20:0x30] = b"TEST GAME       "
        struct.pack_into(">I", ip, 0xf0, 0x06000000)
        return self.root / "disc.iso" if not (self.root / "disc.iso").write_bytes(data) else self.root / "disc.iso"

    def test_end_to_end_synthetic_disc_package_and_l10n_metadata(self):
        image = self.make_disc()
        with Disc(image) as disc:
            identity, crc = disc.identity(); first_name, fad, size = disc.first()
            raw_first = disc.file_bytes(fad, size)
        adapter = self.adapter_text().replace('identity = "TEST GAME       "', f'identity = "{identity.decode()}"').replace('ip_crc32 = 0', f'ip_crc32 = {crc}').replace(f'first_read_sha256 = "{sha(b"ENTRY ORIGINAL!!"+bytes(2032))}"', f'first_read_sha256 = "{sha(raw_first)}"')
        self.write_adapter(adapter)
        self.write_manifest()
        output = self.root / "out.lang"
        class Args: pass
        args = Args(); args.manifest=str(self.manifest_path); args.output=str(output); args.image=str(image); args.asset=[]; args.script=None
        def fake_compile(spec, directory, out):
            elf=out/"runtime.elf"; binary=out/"runtime.bin"
            elf.write_bytes(b"elf"); binary.write_bytes(b"\0"*64)
            return elf,binary,{"install":(0x02800010,"T")}
        trans = runpy.run_path(str(ROOT / "tools" / "trans"))
        symbols = {
            "entry_address": 0, "original_bytes": 4, "patch_table_address": 16,
            "overlay_enable": 20, "subtitle_table_address": 24,
            "subtitle_table_length": 28, "subtitle_blob_size": 32,
            "install": 40, "runtime_end": 64,
        }
        nm = "".join(f"{loc.BASE + offset:08x} T {name}\n" for name, offset in symbols.items())
        with mock.patch.object(loc, "compile_runtime", fake_compile), \
             mock.patch.dict(trans["build"].__globals__, {"tool": lambda _name: Path("/usr/bin/true")}), \
             mock.patch("subprocess.check_output", return_value=nm):
            result = loc.build_package(args, trans["build"], trans["check"])
        self.assertTrue(output.is_file())
        _, sections = eng_fmap.parse_pack(output.read_bytes())
        contract = json.loads(sections[b"L10N"])
        self.assertEqual(contract["game_id"], "test-game")
        self.assertTrue(contract["features"]["subtitles"])
        self.assertEqual(result["verification"], {"disc_check": True, "emulator": False, "hardware": False})

        # Contributor file replacements travel through the same interface and
        # shared FMAP serializer, without touching the boot sector or BLOB.
        localized = bytearray(3300)
        localized[100:107] = b"English"
        (self.root / "messages.bin").write_bytes(localized)
        with (self.root / "adapter.toml").open("a") as stream:
            stream.write('\n[[replacement]]\nid="messages"\nfile="MSG.BIN"\nsource_sha256="' + sha(bytes(3300)) + '"\n')
        with self.manifest_path.open("a") as stream:
            stream.write('\n[[replacement]]\nid="messages"\npath="messages.bin"\n')
        args.output = str(self.root / "files.lang")
        with mock.patch.object(loc, "compile_runtime", fake_compile), \
             mock.patch.dict(trans["build"].__globals__, {"tool": lambda _name: Path("/usr/bin/true")}), \
             mock.patch("subprocess.check_output", return_value=nm):
            files_result = loc.build_package(args, trans["build"], trans["check"])
        file_version, file_sections = eng_fmap.parse_pack(Path(args.output).read_bytes())
        self.assertEqual(file_version, 2)
        self.assertEqual(file_sections[b"BLOB"], sections[b"BLOB"])
        self.assertTrue(files_result["contract"]["features"]["sector_replacements"])
        runs = eng_fmap._decode_fmap_runs(file_sections[b"FMAP"])
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0][0:2], (172, 1))
        self.assertEqual(runs[0][3][100:107], b"English")

        # Revision mismatch is rejected before either package or audit output is written.
        wrong = self.root / "wrong.iso"
        changed = bytearray(image.read_bytes()); changed[21 * 2048 + 100] ^= 1; wrong.write_bytes(changed)
        args.image = str(wrong); args.output = str(self.root / "wrong.lang")
        with mock.patch.object(loc, "compile_runtime", fake_compile), \
             mock.patch.dict(trans["build"].__globals__, {"tool": lambda _name: Path("/usr/bin/true")}), \
             mock.patch("subprocess.check_output", return_value=nm):
            with self.assertRaisesRegex(ValueError, "revision mismatch"):
                loc.build_package(args, trans["build"], trans["check"])
        self.assertFalse(Path(args.output).exists())
        self.assertFalse(Path(args.output).with_suffix(".audit.json").exists())


if __name__ == "__main__":
    unittest.main()
