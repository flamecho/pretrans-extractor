"""Read ISO9660 primary-volume files from 2048-byte data sectors.

Usage: iso9660.py image.iso [--extract MEMBER --output NEW_FILE]
Reject multi-extent/interleaved files. No Joliet, Rock Ridge, UDF or CUE support.
"""
import argparse
import json
from pathlib import Path
import struct

from _lib.safeio import preflight_targets, write_new

SECTOR = 2048


def _dual(raw, little, big, fmt):
    left = struct.unpack_from("<"+fmt, raw, little)[0]
    right = struct.unpack_from(">"+fmt, raw, big)[0]
    if left != right:
        raise ValueError("ISO endian mirrors differ")
    return left


def parse_record(raw):
    if len(raw) < 34 or raw[0] != len(raw) or 33+raw[32] > len(raw):
        raise ValueError("Malformed ISO directory record")
    if raw[1] or raw[26] or raw[27] or raw[25] & 128:
        raise ValueError("Unsupported ISO extended/interleaved/multi-extent record")
    return {"offset": _dual(raw, 2, 6, "I")*SECTOR,
            "bytes": _dual(raw, 10, 14, "I"), "flags": raw[25],
            "name": raw[33:33+raw[32]]}


class ISO:
    def __init__(self, path):
        self.path = Path(path)
        self.size = self.path.stat().st_size
        with self.path.open("rb") as stream:
            stream.seek(16*SECTOR)
            descriptor = stream.read(SECTOR)
        if len(descriptor) != SECTOR or descriptor[:7] != b"\x01CD001\x01":
            raise ValueError("ISO primary volume descriptor required at sector 16")
        if _dual(descriptor, 128, 130, "H") != SECTOR:
            raise ValueError("Unsupported ISO logical block size")
        self.root = parse_record(descriptor[156:156+descriptor[156]])

    def read_file(self, record):
        offset, size = record["offset"], record["bytes"]
        if not 0 <= offset <= offset+size <= self.size:
            raise ValueError("ISO member extent outside image")
        with self.path.open("rb") as stream:
            stream.seek(offset)
            return stream.read(size)

    def walk(self):
        stack = [("", self.root)]
        visited = set()
        paths = set()
        while stack:
            prefix, directory = stack.pop()
            extent = (directory["offset"], directory["bytes"])
            if extent in visited:
                raise ValueError("Cyclic or repeated ISO directory")
            visited.add(extent)
            data = self.read_file(directory)
            position = 0
            while position < len(data):
                length = data[position]
                if not length:
                    position = (position//SECTOR+1)*SECTOR
                    continue
                if position+length > len(data) or position//SECTOR != (position+length-1)//SECTOR:
                    raise ValueError("ISO record crosses directory/sector extent")
                record = parse_record(data[position:position+length])
                position += length
                if record["name"] in (b"\0", b"\x01"):
                    continue
                name = record["name"].decode("ascii", "strict").split(";", 1)[0]
                if name in ("", ".", "..") or "/" in name or "\\" in name:
                    raise ValueError("Invalid primary-volume file identifier")
                path = prefix+name
                if path in paths:
                    raise ValueError("Duplicate ISO path")
                paths.add(path)
                if record["flags"] & 2:
                    stack.append((path+"/", record))
                else:
                    yield path, record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--extract")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    iso = ISO(args.image)
    rows = list(iso.walk())
    if bool(args.extract) != bool(args.output):
        parser.error("--extract and --output must be supplied together")
    if args.extract:
        selected = [record for name, record in rows if name == args.extract]
        if len(selected) != 1:
            raise ValueError("Exact ISO member not found")
        output = preflight_targets([args.output], [args.image])[0]
        write_new(output, iso.read_file(selected[0]))
    print(json.dumps([{"path": name, "offset": record["offset"], "bytes": record["bytes"]} for name, record in rows], indent=2))


if __name__ == "__main__":
    main()
