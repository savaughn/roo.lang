"""CSV document model and build command for the translation editor UI.

This module deliberately contains no GUI code so it can be used and tested
independently by a desktop frontend.
"""

import csv
import os
from pathlib import Path
import tempfile
import sys


REQUIRED_FIELDS = ("id", "japanese", "english", "note")
SUBTITLE_FIELDS = ("cue", "start", "end")
UINT32_MAX = 0xFFFFFFFF


class ScriptDocument:
    """An editable CSV script with optimistic concurrency protection."""

    def __init__(self, path, fields, rows, saved_bytes):
        self.path = Path(path)
        self.fields = list(fields)
        self.rows = [dict(row) for row in rows]
        self._saved_snapshot = self._snapshot()
        self._saved_bytes = saved_bytes

    @classmethod
    def load(cls, path):
        path = Path(path)
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError(f"CSV must be UTF-8: {exc}") from exc
        try:
            reader = csv.DictReader(text.splitlines(keepends=True), strict=True)
            fields = reader.fieldnames
            if not fields or any(field is None or field == "" for field in fields):
                raise ValueError("CSV must have a non-empty header row")
            if len(fields) != len(set(fields)):
                raise ValueError("CSV contains duplicate column names")
            missing = [field for field in REQUIRED_FIELDS if field not in fields]
            if missing:
                raise ValueError("CSV is missing required columns: " + ", ".join(missing))
            subtitle_headers = [field for field in SUBTITLE_FIELDS if field in fields]
            if subtitle_headers and len(subtitle_headers) != len(SUBTITLE_FIELDS):
                missing = [field for field in SUBTITLE_FIELDS if field not in fields]
                raise ValueError("Subtitle CSV must include cue, start, and end columns; missing " + ", ".join(missing))
            rows = []
            for line_number, row in enumerate(reader, start=2):
                if None in row:
                    raise ValueError(f"row {line_number}: too many cells for the header")
                if any(value is None for value in row.values()):
                    raise ValueError(f"row {line_number}: too few cells for the header")
                rows.append(row)
        except csv.Error as exc:
            raise ValueError(f"invalid CSV: {exc}") from exc
        return cls(path, fields, rows, raw)

    @property
    def is_subtitle(self):
        return all(field in self.fields for field in SUBTITLE_FIELDS)

    def _snapshot(self):
        return (tuple(self.fields), tuple(tuple(row.get(field, "") for field in self.fields)
                                          for row in self.rows))

    @property
    def dirty(self):
        return self._snapshot() != self._saved_snapshot

    def validate(self):
        """Return actionable validation errors; drafts may still be saved."""
        errors = []
        seen_ids = set()

        def label(index, row):
            identifier = (row.get("id") or "").strip()
            return f"row {index} (id {identifier})" if identifier else f"row {index}"

        def uint32(value, field, where):
            value = (value or "").strip()
            if not value or not value.isascii() or not value.isdecimal():
                errors.append(f"{where}: {field} must be an unsigned 32-bit integer")
                return None
            # Avoid int's digit limit when a contributor pastes a long value.
            digits = value.lstrip("0") or "0"
            if len(digits) > 10:
                errors.append(f"{where}: {field} must be at most {UINT32_MAX}")
                return None
            number = int(digits)
            if number > UINT32_MAX:
                errors.append(f"{where}: {field} must be at most {UINT32_MAX}")
                return None
            return number

        subtitle_count = 0
        for index, row in enumerate(self.rows, start=1):
            where = label(index, row)
            identifier = (row.get("id") or "").strip()
            if not identifier:
                errors.append(f"{where}: id is required")
            elif identifier in seen_ids:
                errors.append(f"{where}: id {identifier!r} is duplicated")
            else:
                seen_ids.add(identifier)

            if not self.is_subtitle:
                continue
            english = row.get("english") or ""
            cue_text = (row.get("cue") or "").strip()
            if not cue_text:
                if row.get("cue") or english.strip():
                    errors.append(f"{where}: English text needs a cue ID or it will not appear in the subtitle pack")
                continue
            subtitle_count += 1
            cue = uint32(cue_text, "cue", where)
            if cue == 0:
                errors.append(f"{where}: cue must be greater than zero")
            start = uint32(row.get("start"), "start", where)
            end = uint32(row.get("end"), "end", where)
            if start is not None and end is not None and end <= start:
                errors.append(f"{where}: end must be greater than start")
            try:
                encoded = english.encode("ascii")
            except UnicodeEncodeError:
                errors.append(f"{where}: English text must contain ASCII characters only")
                continue
            if any(byte < 32 or byte > 126 for byte in encoded):
                errors.append(f"{where}: English text must use printable ASCII characters")
            if len(encoded) > 63:
                errors.append(f"{where}: English text must be at most 63 bytes")
            lines = english.split("|")
            if len(lines) > 2:
                errors.append(f"{where}: English text may contain at most two lines separated by |")
            if any(len(line.encode("ascii", "ignore")) > 28 for line in lines):
                errors.append(f"{where}: each English line must be at most 28 characters")
        if self.is_subtitle and subtitle_count > 128:
            errors.append(f"subtitle script has {subtitle_count} rows; the maximum is 128")
        return errors

    def save(self, path=None):
        """Atomically save, refusing external edits and save-as replacement."""
        target = Path(path) if path is not None else self.path
        current = self.path
        same_path = target.resolve() == current.resolve()
        if not same_path and target.exists():
            raise ValueError(f"save-as target already exists: {target}")
        try:
            current_bytes = current.read_bytes()
        except OSError as exc:
            raise ValueError(f"source file changed or was removed since it was loaded: {current}") from exc
        if current_bytes != self._saved_bytes:
            raise ValueError(f"file changed outside the editor since it was loaded/saved: {current}")

        target.parent.mkdir(parents=True, exist_ok=True)
        temp_name = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="",
                                             dir=target.parent, prefix=f".{target.name}.",
                                             suffix=".tmp", delete=False) as fp:
                temp_name = fp.name
                writer = csv.DictWriter(fp, fieldnames=self.fields, extrasaction="raise",
                                        lineterminator="\n")
                writer.writeheader()
                for row in self.rows:
                    writer.writerow({field: row.get(field, "") for field in self.fields})
                fp.flush()
                os.fsync(fp.fileno())
            os.replace(temp_name, target)
            temp_name = None
        finally:
            if temp_name is not None:
                try:
                    os.unlink(temp_name)
                except FileNotFoundError:
                    pass
        self.path = target
        self._saved_bytes = target.read_bytes()
        self._saved_snapshot = self._snapshot()


def build_command(root, image, out):
    """Return the subprocess argv for the production Rayearth builder."""
    root = Path(root)
    return [sys.executable,
            str(root / "games/rayearth/movie-runtime/build.py"),
            "--image", str(image), "--out", str(out)]
