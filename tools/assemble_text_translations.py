#!/usr/bin/env python3
"""Assemble reviewed text translation batches into importable roo-text JSON."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def read_json(path: Path) -> Any:
    try:
        with path.open(encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read JSON from {path}: {exc}") from exc


def assemble(project: Any, batches: list[Any]) -> list[dict[str, Any]]:
    if not isinstance(project, dict) or project.get("format") != "roo-project" or project.get("version") != 1:
        raise ValueError("Project must be a roo-project version 1 JSON object.")
    sources = project.get("textSources", [])
    if not isinstance(sources, list):
        raise ValueError("Project textSources must be an array.")
    by_id: dict[str, dict[str, Any]] = {}
    for source in sources:
        if not isinstance(source, dict) or not isinstance(source.get("id"), str) or source["id"] in by_id:
            raise ValueError("Project contains an invalid or duplicate text source ID.")
        if (not isinstance(source.get("name"), str) or not isinstance(source.get("identity"), str) or
                not isinstance(source.get("glyphs"), list) or not isinstance(source.get("rows"), list) or
                not isinstance(source.get("records"), list)):
            raise ValueError(f"Project source {source['id']!r} has invalid text data.")
        by_id[source["id"]] = source

    seen_batches: set[tuple[str, str]] = set()
    seen_rows: set[str] = set()
    grouped: dict[str, list[dict[str, Any]]] = {}
    grouped_record_keys: dict[str, set[tuple[str, int]]] = {}
    for batch in batches:
        if not isinstance(batch, dict) or batch.get("format") != "roo-translation-batch" or batch.get("version") != 1:
            raise ValueError("Each batch must be a roo-translation-batch version 1 object.")
        source_id, file_name, rows = batch.get("sourceId"), batch.get("file"), batch.get("rows")
        if not isinstance(source_id, str) or source_id not in by_id:
            raise ValueError(f"Batch sourceId does not match a project text source: {source_id!r}.")
        if not isinstance(file_name, str) or not file_name:
            raise ValueError("Batch file must be a nonempty string.")
        batch_key = (source_id, file_name)
        if batch_key in seen_batches:
            raise ValueError(f"Duplicate batch for source {source_id!r}, file {file_name!r}.")
        seen_batches.add(batch_key)
        if not isinstance(rows, list) or not rows:
            raise ValueError(f"Batch {file_name!r} must contain at least one row.")

        source = by_id[source_id]
        source_rows: dict[str, dict[str, Any]] = {}
        for source_row in source["rows"]:
            if not isinstance(source_row, dict) or not isinstance(source_row.get("id"), str) or source_row["id"] in source_rows:
                raise ValueError(f"Project source {source_id!r} has an invalid or duplicate row ID.")
            source_rows[source_row["id"]] = source_row
        raw_records: dict[tuple[str, int], dict[str, Any]] = {}
        for record in source["records"]:
            if (not isinstance(record, dict) or not isinstance(record.get("file"), str) or
                    not isinstance(record.get("record"), int) or isinstance(record.get("record"), bool) or
                    not isinstance(record.get("raw"), str)):
                raise ValueError(f"Project source {source_id!r} has an invalid raw record.")
            key = (record["file"], record["record"])
            if key in raw_records:
                raise ValueError(f"Project source {source_id!r} has duplicate raw records.")
            raw_records[key] = record
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Batch rows must be objects.")
            row_id = row.get("id")
            if not isinstance(row_id, str) or not row_id:
                raise ValueError("Every batch row must have a nonempty string id.")
            if row_id in seen_rows:
                raise ValueError(f"Duplicate row ID across batches: {row_id!r}.")
            seen_rows.add(row_id)
            source_row = source_rows.get(row_id)
            if source_row is None:
                raise ValueError(f"Batch row ID is not in source {source_id!r}: {row_id!r}.")
            if source_row.get("file") != file_name:
                raise ValueError(f"Batch row {row_id!r} does not belong to file {file_name!r}.")
            record_key = (source_row.get("file"), source_row.get("record"))
            if record_key not in raw_records:
                raise ValueError(f"Project source is missing raw bytes for batch row {row_id!r}.")
            for field in ("original", "text", "note", "readingStatus"):
                if not isinstance(row.get(field), str):
                    raise ValueError(f"Batch row {row_id!r} field {field!r} must be a string.")
            if not row["text"].strip():
                raise ValueError(f"Batch row {row_id!r} has empty English text.")
            merged = dict(source_row)
            for field in ("original", "text", "note", "readingStatus"):
                merged[field] = row[field]
            grouped.setdefault(source_id, []).append(merged)
            grouped_record_keys.setdefault(source_id, set()).add((source_row["file"], source_row["record"]))

    result = []
    for source_id, rows in grouped.items():
        source = by_id[source_id]
        needed = grouped_record_keys[source_id]
        records = [dict(record) for record in source["records"]
                   if (record.get("file"), record.get("record")) in needed]
        result.append({
            "format": "roo-text", "version": 1,
            "id": source["id"], "name": source["name"], "identity": source["identity"],
            "glyphs": source["glyphs"], "records": records, "rows": rows,
        })
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path, help="roo-project.json input")
    parser.add_argument("--batch", required=True, action="append", type=Path, help="translation batch JSON (repeatable)")
    parser.add_argument("--out", required=True, type=Path, help="new edits.text.json output")
    args = parser.parse_args(argv)
    try:
        project = read_json(args.project)
        batches = [read_json(path) for path in args.batch]
        edits = assemble(project, batches)
        with args.out.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(edits, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"Wrote {sum(len(source['rows']) for source in edits)} translated rows to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
