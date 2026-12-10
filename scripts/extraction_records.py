"""Validate a parsed extraction handoff and optionally export its reading view.

The adapter supplies native identities, tokens and click/page boundaries.
This tool never guesses boundaries, expands macros or writes game resources.
Usage: extraction_records.py records.json [--reading output.txt]
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from _lib.safeio import safe_destination, preflight_targets, write_new

SCHEMA = "pretrans-extraction/1"
KINDS = {"dialogue", "narration", "choice", "name", "glossary", "ui", "control"}


def _integer(value):
    return type(value) is int and value >= 0


def validate(document):
    """Validate explicit parsed contracts and leave every supplied field intact."""
    if not isinstance(document, dict) or document.get("schema") != SCHEMA:
        raise ValueError("Unsupported extraction handoff schema")
    if not re.fullmatch(r"[0-9a-f]{64}", document.get("source_sha256", "")):
        raise ValueError("A lowercase SHA256 must bind the input resource set")
    if not isinstance(document.get("parser_id"), str) or not document["parser_id"]:
        raise ValueError("Parser version/identity is required")
    scope = document.get("scope")
    if not isinstance(scope, list) or not scope or not all(isinstance(item, str) and item for item in scope):
        raise ValueError("Explicit extraction scope is required")
    if len(scope) != len(set(scope)) or not set(scope) <= KINDS:
        raise ValueError("Unknown or duplicate scope kind")
    records = document.get("records")
    if not isinstance(records, list):
        raise ValueError("records must be an ordered array")
    source_members = document.get("source_members")
    if not isinstance(source_members, dict):
        raise ValueError("Per-member byte provenance is required")
    for name, info in source_members.items():
        if not isinstance(name, str) or not name or not isinstance(info, dict):
            raise ValueError("Invalid source member provenance")
        if not _integer(info.get("bytes")) or not re.fullmatch(r"[0-9a-f]{64}", info.get("sha256", "")):
            raise ValueError("Member byte size and SHA256 are required")
    seen, selectors = set(), set()
    for index, record in enumerate(records):
        prefix = f"record {index}"
        if not isinstance(record, dict):
            raise ValueError(prefix + ": expected object")
        identity = record.get("id")
        if not isinstance(identity, str) or not identity or identity in seen:
            raise ValueError(prefix + ": missing/duplicate stable id")
        seen.add(identity)
        member = record.get("source_member")
        if not isinstance(member, str) or not member or "\x00" in member:
            raise ValueError(prefix + ": source member locator is required")
        if member not in source_members:
            raise ValueError(prefix + ": no source member byte provenance")
        offset, end = record.get("offset"), record.get("end")
        if not _integer(offset) or not _integer(end) or end <= offset:
            raise ValueError(prefix + ": invalid half-open native record extent")
        if end > source_members[member]["bytes"]:
            raise ValueError(prefix + ": extent exceeds source member")
        field_path, occurrence = record.get("field_path", ""), record.get("occurrence", 0)
        if not isinstance(field_path, str) or not _integer(occurrence):
            raise ValueError(prefix + ": field_path must be a string and occurrence a nonnegative integer")
        selector = (member, offset, end, field_path, occurrence)
        if selector in selectors:
            raise ValueError(prefix + ": duplicate native selector despite distinct record ids")
        selectors.add(selector)
        raw_hash = record.get("raw_sha256")
        if not isinstance(raw_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", raw_hash):
            raise ValueError(prefix + ": raw native span SHA256 is required")
        if record.get("kind") not in KINDS:
            raise ValueError(prefix + ": unknown record kind")
        if record["kind"] not in scope:
            raise ValueError(prefix + ": record kind not declared in scope")
        for field in ("raw_text", "text"):
            if not isinstance(record.get(field), str):
                raise ValueError(prefix + ": " + field + " must be a string")
        if "display_text" in record and not isinstance(record["display_text"], str):
            raise ValueError(prefix + ": reading projection must be a string")
        for field in ("controls", "branches"):
            if not isinstance(record.get(field), list):
                raise ValueError(prefix + ": ordered " + field + " list is required")
        for field in ("page_id", "click_id"):
            if field not in record or record[field] is not None and not isinstance(record[field], str):
                raise ValueError(prefix + ": explicit " + field + " (or null when not applicable) is required")
        tokens = record.get("tokens")
        if not isinstance(tokens, list):
            raise ValueError(prefix + ": ordered native token stream is required")
        for token in tokens:
            if not isinstance(token, dict) or token.get("kind") not in {"text", "macro", "control"} or not isinstance(token.get("value"), str):
                raise ValueError(prefix + ": invalid native token")
        if "".join(token["value"] for token in tokens) != record["raw_text"]:
            raise ValueError(prefix + ": tokens do not reproduce raw_text")
        if record["controls"] != [token["value"] for token in tokens if token["kind"] == "control"]:
            raise ValueError(prefix + ": ordered controls differ from the native token stream")
        if "raw_bytes_hex" in record:
            raw_hex = record["raw_bytes_hex"]
            if not isinstance(raw_hex, str) or not re.fullmatch(r"(?:[0-9a-f]{2})+", raw_hex) or len(raw_hex) != (end-offset)*2:
                raise ValueError(prefix + ": raw byte span does not match native extent")
            if sha256(bytes.fromhex(raw_hex)).hexdigest() != raw_hash:
                raise ValueError(prefix + ": raw bytes differ from native span SHA256")
    if "reading_rows" in document:
        validate_reading_rows(document)
    return {"schema": SCHEMA, "records": len(records), "source_sha256": document["source_sha256"]}


def validate_reading_rows(document):
    """Validate adapter-authored derived rows without guessing names or pages."""
    rows = document["reading_rows"]
    if not isinstance(rows, list):
        raise ValueError("reading_rows must be an explicit ordered array")
    records = {record["id"]: record for record in document["records"]}
    order = {record["id"]: index for index, record in enumerate(document["records"])}
    known, covered, signatures = {}, set(), set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Reading row must be an object")
        identity, kind, text = row.get("id"), row.get("kind"), row.get("text")
        if not isinstance(identity, str) or not identity or identity in known:
            raise ValueError("Missing or duplicate reading row id")
        if kind not in {"segment", "page", "standalone"}:
            raise ValueError("Unknown derived reading row kind")
        if not isinstance(text, str) or not text or any(ch in text for ch in "\r\n\x00"):
            raise ValueError("Reading row needs a nonempty one-line text projection")
        references = row.get("record_ids")
        if (not isinstance(references, list) or not references
                or any(not isinstance(ref, str) or ref not in records for ref in references)
                or len(set(references)) != len(references)):
            raise ValueError("Invalid or repeated reading record reference")
        if [order[ref] for ref in references] != sorted(order[ref] for ref in references):
            raise ValueError("Reading references must preserve native record order")
        signature = (kind, tuple(references))
        if signature in signatures:
            raise ValueError("Duplicate derived reading projection")
        signatures.add(signature)
        selected = [records[ref] for ref in references]
        if any(record["kind"] == "control" for record in selected):
            raise ValueError("Control-only records cannot become reading rows")
        if kind == "standalone":
            if len(references) != 1:
                raise ValueError("Standalone reading row must reference one native record")
        else:
            page_ids = {record["page_id"] for record in selected}
            if len(page_ids) != 1 or None in page_ids:
                raise ValueError("Reading segment/page needs one explicit native page")
            if kind == "segment":
                click_ids = {record["click_id"] for record in selected}
                if len(click_ids) != 1 or None in click_ids:
                    raise ValueError("Reading segment needs one explicit native click")
            else:
                segment_ids = row.get("segment_ids")
                if (not isinstance(segment_ids, list) or len(segment_ids) < 2
                        or any(not isinstance(ref, str) or ref not in known or known[ref]["kind"] != "segment" for ref in segment_ids)
                        or len(set(segment_ids)) != len(segment_ids)):
                    raise ValueError("Derived page needs at least two earlier explicit segment rows")
                segments = [known[ref] for ref in segment_ids]
                if [ref for segment in segments for ref in segment["record_ids"]] != references:
                    raise ValueError("Derived page record references differ from its ordered segments")
                clicks = {records[segment["record_ids"][0]]["click_id"] for segment in segments}
                if len(clicks) != len(segments):
                    raise ValueError("Derived page must combine distinct native clicks")
        known[identity] = row
        covered.update(references)
    visible = {identity for identity, record in records.items() if record["kind"] != "control"}
    if covered != visible:
        raise ValueError("Explicit reading mapping does not cover the selected visible records")
    return len(rows)


def compare_native_identity(before, after):
    """Protect native identities; this is not a wrap-only flattened-text check."""
    validate(before)
    validate(after)
    def frozen(document):
        result = dict(document)
        result.pop("reading_rows", None)
        result["records"] = [
            {key: value for key, value in record.items() if key not in {"text", "display_text"}}
            for record in document["records"]
        ]
        return result
    if frozen(before) != frozen(after):
        raise ValueError("Native source, identity, record order, tokens, branches or boundaries changed")
    return len(before["records"])


def reading_bytes(document):
    """Return only an explicitly projected reading view; never use for writeback."""
    validate(document)
    if "reading_rows" in document:
        lines = [row["text"] for row in document["reading_rows"]]
        return b"\xef\xbb\xbf" + ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8")
    lines = []
    for record in document["records"]:
        if record["kind"] == "control":
            continue
        text = record.get("display_text", record["text"])
        if not text:
            continue
        if any(ch in text for ch in "\r\n\x00"):
            raise ValueError("Reading projection needs an adapter-proven one-row view: " + record["id"])
        lines.append(text)
    return b"\xef\xbb\xbf" + ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def verify_sources(document, root):
    """Optionally re-open original members and prove both member and span hashes."""
    validate(document)
    payloads = {}
    for member, expected in document["source_members"].items():
        raw = safe_destination(root, member).read_bytes()
        if len(raw) != expected["bytes"] or sha256(raw).hexdigest() != expected["sha256"]:
            raise ValueError("Source member changed: " + member)
        payloads[member] = raw
    for record in document["records"]:
        raw = payloads[record["source_member"]][record["offset"]:record["end"]]
        if sha256(raw).hexdigest() != record["raw_sha256"]:
            raise ValueError("Native record bytes changed: " + record["id"])
    return len(payloads)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records", type=Path)
    parser.add_argument("--reading", type=Path)
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--compare-native", type=Path, help="protect native fields against an earlier handoff; text/display_text and derived reading_rows may differ (not a wrap-only check)")
    args = parser.parse_args()
    document = load(args.records)
    report = validate(document)
    report["handoff_sha256"] = sha256(args.records.read_bytes()).hexdigest()
    report["source_members_reopened"] = verify_sources(document, args.source_root) if args.source_root else False
    if args.compare_native:
        report["native_records_compared"] = compare_native_identity(load(args.compare_native), document)
    if args.reading:
        inputs = [args.records]
        if args.compare_native:
            inputs.append(args.compare_native)
        if args.source_root:
            inputs.extend(safe_destination(args.source_root, member) for member in document["source_members"])
        output = preflight_targets([args.reading], inputs)[0]
        payload = reading_bytes(document)
        write_new(output, payload)
        report["reading_sha256"] = sha256(payload).hexdigest()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
