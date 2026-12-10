"""Validate only explicitly selected reading text/report and optional page map.

No discovery, regeneration, skill mutation, private-memory update or cleanup.
Reuse --checked-sha256 only for the exact bytes of a previously passing check.
"""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import sys

from check_text import report_format, validate_layout

HERE = Path(__file__).resolve().parent


def run(script, args):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    process = subprocess.run([sys.executable, "-B", "-X", "utf8", str(HERE/script), *args],
                             capture_output=True, text=True, encoding="utf-8", env=env)
    return process.returncode, process.stdout+process.stderr


def report_rows(text):
    front = re.match(r"\A---\s*\n(.*?)\n---(?:\s*\n|$)", text, re.S)
    if not front:
        return None
    values = re.findall(r"^(?:行数|rows)\s*[:：]\s*['\"]?([\d,]+)['\"]?\s*(?:#.*)?$", front[1], re.M)
    rows = {int(value.replace(",", "")) for value in values}
    if len(rows) > 1:
        raise ValueError("Conflicting report row counts")
    return next(iter(rows), None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--text", type=Path)
    parser.add_argument("--name")
    parser.add_argument("--allow")
    parser.add_argument("--layout-map")
    parser.add_argument("--checked-sha256")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--dual", action="store_const", const=True, dest="dual")
    modes.add_argument("--single", action="store_const", const=False, dest="dual")
    parser.add_argument("--inline-name", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not args.report and not args.text:
        parser.error("Select --report or --text")
    if (args.checked_sha256 or args.layout_map or args.allow or args.dual is not None) and not args.text:
        parser.error("Text check options require explicit --text")
    report = args.report.read_text(encoding="utf-8-sig") if args.report else ""
    if not args.text:
        print("[报告] Read supplied report; no text discovered or generated")
        return 0
    mode, count = report_format(report), report_rows(report)
    dual = args.dual if args.dual is not None else mode == "dual"
    if mode is not None and (mode == "dual") != dual:
        print("[报告] [E] Conflicting layout declarations")
        return 1
    raw = args.text.read_bytes()
    lines = raw.decode("utf-8-sig", "strict").split("\n")
    if lines and not lines[-1]:
        lines.pop()
    failed = False
    if args.checked_sha256:
        if not re.fullmatch(r"[0-9a-fA-F]{64}", args.checked_sha256):
            parser.error("--checked-sha256 needs 64 hexadecimal digits")
        if sha256(raw).hexdigest() != args.checked_sha256.lower() or args.report and mode is None:
            print("[品检] [E] Changed bytes or missing declared layout")
            failed = True
        elif args.layout_map:
            _, issues = validate_layout(args.layout_map, lines, dual, dual)
            failed = bool(issues)
            for issue in issues:
                print("[页映射] [E] " + issue)
    else:
        arguments = [str(args.text)]
        if args.report:
            arguments += ["--report", str(args.report)]
        if args.name:
            arguments += ["--name", args.name]
        if dual:
            arguments += ["--dual", "--expect-dual"]
        if args.allow:
            arguments += ["--allow", args.allow]
        if args.layout_map:
            arguments += ["--layout-map", args.layout_map]
        if args.inline_name:
            arguments += ["--inline-name"]
        code, output = run("check_text.py", arguments)
        failed = bool(code)
        print("[品检] " + ("FAIL" if code else "PASS"))
        if code:
            print(output)
    if count is not None and count != len(lines):
        print("[行数] [E] Report/text row mismatch")
        failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
