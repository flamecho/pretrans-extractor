"""Read the NSAC v2 layout with 0x26 entry table and mirrored named entries.

Usage: nsac.py archive [--output NEW_DIRECTORY]
Offsets in this proven variant are absolute. Other NSAC variants are rejected.
"""
import argparse
import json
from pathlib import Path
import struct

from _lib.safeio import safe_destination, preflight_targets, write_new


def parse(data):
    if len(data) < 0x26 or data[:4] != b"NSAC":
        raise ValueError("Not a complete NSAC header")
    version, count, total, base, table_bytes = struct.unpack_from("<HHIII", data, 4)
    if version != 2 or total != len(data) or table_bytes != count*10:
        raise ValueError("Unsupported NSAC version/size/table shape")
    table_end = 0x26+count*10
    if not table_end <= base <= len(data):
        raise ValueError("NSAC index exceeds dataBase")
    indexed = [struct.unpack_from("<HII", data, 0x26+index*10) for index in range(count)]
    if len({row[0] for row in indexed}) != count:
        raise ValueError("Duplicate NSAC entry ID")
    position = table_end
    records = []
    for row in indexed:
        end = data.find(b"\0", position, base)
        if end < 0 or end+11 > base:
            raise ValueError("Truncated NSAC name table")
        name = data[position:end].decode("cp932", "strict")
        mirrored = struct.unpack_from("<HII", data, end+1)
        if mirrored != row:
            raise ValueError("NSAC named/indexed entry mismatch")
        identity, offset, size = row
        if not name or not base <= offset <= offset+size <= len(data):
            raise ValueError("Invalid NSAC member extent")
        records.append({"id": identity, "name": name, "offset": offset, "bytes": size})
        position = end+11
    if len({row["name"] for row in records}) != count:
        raise ValueError("Duplicate NSAC member name")
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    data = args.archive.read_bytes()
    rows = parse(data)
    if args.output:
        if args.output.exists():
            raise ValueError("Use a new output directory")
        targets = [(safe_destination(args.output, row["name"]), row) for row in rows]
        preflight_targets([target for target, _ in targets], [args.archive])
        for target, row in targets:
            write_new(target, data[row["offset"]:row["offset"]+row["bytes"]])
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
