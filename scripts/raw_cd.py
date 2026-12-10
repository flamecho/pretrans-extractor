"""Convert data-only 2352-byte MODE1/MODE2 Form1 sectors to 2048-byte data.

Usage: raw_cd.py input.bin output.iso
Reject audio/Form2/partial sectors and existing outputs. This does not parse CUE.
"""
import argparse
from pathlib import Path

from _lib.safeio import preflight_targets

SYNC = b"\0" + b"\xff" * 10 + b"\0"


def sector_data(raw):
    if len(raw) != 2352 or raw[:12] != SYNC:
        raise ValueError("Not a complete data sector")
    mode = raw[15]
    if mode == 1:
        return raw[16:2064]
    if mode == 2:
        if raw[16:20] != raw[20:24] or raw[18] & 0x20:
            raise ValueError("Unsupported MODE2 subheader or Form2 sector")
        return raw[24:2072]
    raise ValueError("Unsupported sector mode")


def convert(source, destination):
    source, destination = Path(source), Path(destination)
    size = source.stat().st_size
    if size == 0 or size % 2352:
        raise ValueError("Input must contain whole data sectors")
    destination = preflight_targets([destination], [source])[0]
    # Validate the source before creating an output; an exception leaves no partial ISO.
    with source.open("rb") as stream:
        for _ in range(size // 2352):
            sector_data(stream.read(2352))
    destination.parent.mkdir(parents=True, exist_ok=True)
    with source.open("rb") as stream, destination.open("xb") as output:
        for _ in range(size // 2352):
            output.write(sector_data(stream.read(2352)))
    return size // 2352


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print("sectors=" + str(convert(args.source, args.output)))


if __name__ == "__main__":
    main()
