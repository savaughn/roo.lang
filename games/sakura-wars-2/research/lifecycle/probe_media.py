"""Read-only inventory and FFprobe metadata for the extracted Sakura Taisen 2 discs.

Usage from the repo root:
    python3 games/sakura-wars-2/research/lifecycle/probe_media.py

Uses tools.saturn_disc.Disc; sends CAK bytes to ffprobe over stdin, so it does not
write extracted media. The output is a reproducible structural inventory, not a
dialogue transcript or runtime hook trace.
"""
from collections import Counter, defaultdict
import json
from pathlib import Path
import subprocess
import sys

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))
from tools.saturn_disc import Disc


ROOT = REPO / "build/sakura-wars-2"
OUT = ROOT / "lifecycle" / "media-inventory.json"


def probe_cak(data):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "format=duration,size,format_name",
         "-show_entries",
         "stream=codec_name,codec_type,width,height,avg_frame_rate,sample_rate,channels",
         "-of", "json", "-i", "pipe:0"],
        input=data, capture_output=True, check=True)
    return json.loads(result.stdout)


report = {"method": "ISO9660 inventory via tools.saturn_disc.Disc; CAK streams via ffprobe stdin",
          "discs": [], "movies": []}
movie_occurrences = defaultdict(list)
for disc_dir in sorted(ROOT.glob("disc[123]")):
    cue = next(disc_dir.glob("*.cue"))
    with Disc(cue) as disc:
        entries = list(disc.files())
        extensions = Counter(p.rsplit(".", 1)[-1].upper() if "." in p else "[none]"
                             for p, _, _ in entries)
        d = {"folder": disc_dir.name, "iso_file_count": len(entries),
             "iso_file_bytes": sum(size for _, _, size in entries),
             "extension_counts": dict(sorted(extensions.items())),
             "movie_paths": [], "event_voice_banks": [], "voice_index_files": []}
        for path, fad, size in entries:
            up = path.upper()
            if up.startswith("SAKURA1/SK2MV_") and up.endswith(".CAK"):
                data = disc.file_bytes(fad, size)
                metadata = probe_cak(data)
                stem = Path(path).stem
                movie_occurrences[stem].append({"disc": disc_dir.name, "path": path,
                                                "size": size,
                                                "format": metadata.get("format", {}),
                                                "streams": metadata.get("streams", [])})
                d["movie_paths"].append(path)
            if up.startswith("SAKURA2/VCESEVT") and up.endswith(".ADX"):
                d["event_voice_banks"].append({"path": path, "size": size})
            if up == "SAKURA2/VCETBL.BIN":
                d["voice_index_files"].append({"path": path, "size": size})
        d["movie_paths"].sort()
        d["event_voice_banks"].sort(key=lambda row: row["path"])
        report["discs"].append(d)

for stem, occurrences in sorted(movie_occurrences.items()):
    report["movies"].append({"id": stem.rsplit("_", 1)[-1], "occurrences": occurrences})
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"Wrote {OUT}: {len(report['discs'])} discs, {len(report['movies'])} unique movie names")
