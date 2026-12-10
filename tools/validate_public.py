#!/usr/bin/env python3
"""Validate the public source tree without executing game or third-party code.

Checks textual file types, local Markdown links/anchors, Python syntax, obvious
machine-specific paths, common credential shapes and forbidden bundled payloads.
This is defense in depth, not a guarantee against every possible secret or a
replacement for reviewing the exact files and Git objects before publication.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import json
from pathlib import Path
import re

ALLOWED_SUFFIXES = {".py", ".cs", ".md", ".json", ".csv", ".yaml", ".yml", ".txt"}
ALLOWED_NAMES = {"LICENSE", ".gitignore", ".gitattributes"}
FORBIDDEN_DIRS = {"__pycache__", "dependencies", "vendor", "node_modules", "site-packages", "cases", "private"}
SENSITIVE_PATTERNS = {
    "absolute Windows path": re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]"),
    "absolute user profile": re.compile(r"/(?:Users|home)/[^\s/'\"]+"),
    "private scratch name": re.compile(r"_work_[A-Za-z0-9]"),
    "credential value": re.compile(r"(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{30,})"),
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "private network URL": re.compile(r"https?://(?:localhost|127\.0\.0\.1|192\.168\.[0-9.]+|10\.[0-9.]+)(?=[:/\s]|$)"),
}


def slug(text):
    text = re.sub(r"<[^>]*>", "", text).lower()
    return re.sub(r"[^\w\s-]", "", text).strip().replace(" ", "-")


def markdown(text):
    anchors, counts, lines = set(), Counter(), []
    fence = None
    for line in text.splitlines():
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if marker:
            fence = marker[1][0] if fence is None else None
            continue
        if fence:
            continue
        match = re.match(r"^#{1,6}\s+(.+?)\s*#*\s*$", line)
        if match:
            base = slug(match[1])
            ordinal = counts[base]
            counts[base] += 1
            anchors.add(base + (f"-{ordinal}" if ordinal else ""))
        lines.append(re.sub(r"`+[^`\n]*`+", "", line))
    return anchors, "\n".join(lines), fence


def validate(root):
    root = root.resolve()
    errors, files, docs = [], [], {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if ".git" in relative.parts:
            continue
        if path.is_symlink():
            errors.append((relative.as_posix(), "symlink"))
            continue
        if not path.is_file():
            continue
        files.append(path)
        name = relative.as_posix()
        if any(part in FORBIDDEN_DIRS for part in relative.parts):
            errors.append((name, "forbidden bundled directory"))
        if path.suffix not in ALLOWED_SUFFIXES and path.name not in ALLOWED_NAMES:
            errors.append((name, "unreviewed file type"))
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            errors.append((name, "non-UTF8/binary payload"))
            continue
        if b"\r" in raw or not raw.endswith(b"\n"):
            errors.append((name, "use LF and one terminal newline"))
        for label, pattern in SENSITIVE_PATTERNS.items():
            if pattern.search(text):
                errors.append((name, label))
        if path.suffix == ".py":
            try:
                ast.parse(text, filename=name)
            except SyntaxError as error:
                errors.append((name, f"Python syntax at line {error.lineno}"))
        elif path.suffix == ".json":
            try:
                json.loads(text)
            except json.JSONDecodeError:
                errors.append((name, "invalid JSON"))
        elif path.suffix == ".md":
            docs[path] = markdown(text)
            if docs[path][2]:
                errors.append((name, "unclosed code fence"))
    for path, (_, text, _) in docs.items():
        for target in re.findall(r"!?\[[^\]\n]*\]\(([^\s)]+)\)", text):
            if re.match(r"[a-z][a-z0-9+.-]*:", target, re.I):
                if not target.startswith(("https://", "http://")):
                    errors.append((path.relative_to(root).as_posix(), "non-public URI scheme"))
                continue
            filename, separator, anchor = target.partition("#")
            destination = (path.parent / filename).resolve() if filename else path
            if not destination.is_relative_to(root) or not destination.exists():
                errors.append((path.relative_to(root).as_posix(), f"missing/outside local link: {target}"))
            elif separator and destination in docs and anchor not in docs[destination][0]:
                errors.append((path.relative_to(root).as_posix(), f"missing anchor: {target}"))
    summary = {"status": "PASS" if not errors else "FAIL", "files": len(files),
               "markdown_files": len(docs), "issues": errors}
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    report = validate(args.root)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
