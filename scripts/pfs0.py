"""Read PFS0/HFS0 directory entries; no decryption or game keys are provided.

Usage: pfs0.py archive [--extract MEMBER --output NEW_FILE]
HFS0 hashes are retained as metadata; this reader does not claim hash validation.
"""
import argparse
import json
from pathlib import Path
import struct

from _lib.safeio import preflight_targets, write_new


def entries(path):
    path = Path(path)
    size = path.stat().st_size
    with path.open("rb") as stream:
        header = stream.read(16)
        if len(header) != 16:
            raise ValueError("Truncated filesystem header")
        magic, count, string_size, reserved = struct.unpack("<4sIII", header)
        if magic not in (b"PFS0", b"HFS0") or reserved:
            raise ValueError("Unsupported filesystem header")
        stride = 24 if magic == b"PFS0" else 64
        base = 16 + count * stride + string_size
        if base > size:
            raise ValueError("Filesystem index exceeds input")
        table = stream.read(count * stride)
        names = stream.read(string_size)
    result = []
    for index in range(count):
        row = table[index*stride:(index+1)*stride]
        offset, length, name_offset, extra = struct.unpack_from("<QQII", row)
        if name_offset >= string_size:
            raise ValueError("Invalid filesystem name reference")
        end = names.find(b"\0", name_offset)
        if end < 0:
            raise ValueError("Unterminated filesystem member name")
        name = names[name_offset:end].decode("utf-8", errors="strict")
        if not name or base+offset+length > size:
            raise ValueError("Invalid filesystem member extent")
        if magic == b"PFS0" and extra:
            raise ValueError("Unsupported PFS0 entry flags")
        result.append({"name": name, "offset": base+offset, "bytes": length})
    if len({item["name"] for item in result}) != len(result):
        raise ValueError("Duplicate filesystem names")
    ordered = sorted(result, key=lambda item: item["offset"])
    for left, right in zip(ordered, ordered[1:]):
        if left["offset"]+left["bytes"] > right["offset"]:
            raise ValueError("Overlapping filesystem members")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--extract")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rows = entries(args.archive)
    if bool(args.extract) != bool(args.output):
        parser.error("--extract and --output must be supplied together")
    if args.extract:
        selected = [item for item in rows if item["name"] == args.extract]
        if len(selected) != 1:
            raise ValueError("Exact member name not found")
        item = selected[0]
        output = preflight_targets([args.output], [args.archive])[0]
        with args.archive.open("rb") as stream:
            stream.seek(item["offset"])
            raw = stream.read(item["bytes"])
        write_new(output, raw)
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
