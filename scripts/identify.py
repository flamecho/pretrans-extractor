"""Report signature evidence for a file; matches are candidates, not a decoder.

Usage: identify.py FILE_OR_DIRECTORY [--deep]
Directory mode reports bounded immediate file-type counts. It never decrypts,
executes or extracts resources, and does not recommend a title-specific writer.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

SIGNATURES = [
    (b"STCM2L", 0, "STCM2L"), (b"CSR1.00\0", 0, "CSR1.00"),
    (b"SCNE", 0, "SCNE"), (b"scb_", 0, "indexed scb_"),
    (b"LSDARC V.100", 0, "LSDARC index"), (b"LSD\x1a", 0, "LSD packed block"),
    (b"\xc1\xab\xde\xc0KUV ", 0, "KUV"), (b"RSON", 0, "RSON"),
    (b"SPTHEADER0", 0x30, "decoded System-NNN SPT"),
    (b"HLZS", 0, "HLZS"), (b"NSAC", 0, "NSAC"), (b"LIBP", 0, "LIBP"),
    (b"PFS0", 0, "PFS0"), (b"HFS0", 0, "HFS0"),
    (b"HEAD", 0x100, "XCI header candidate"),
    (b"NCA3", 0x200, "clear NCA3 header candidate"),
    (b"DPMX", 0, "DPMX"), (b"ROM2", 0, "ROM2"),
    (b"CPK ", 0, "CPK"), (b"@UTF", 0, "CRI UTF"),
    (b"XP3\r\n \n\x1a\x8b", 0, "XP3"), (b"L7CA", 0, "L7CA"),
    (b"\x1bLua", 0, "Lua bytecode"), (b"SGBDAT\0\x01", 0, "SGBDAT v1"),
    (b"YUKAR", 0, "YUKAR"), (b"PSAR", 0, "PSARC"),
    (b"Entis\x1a", 0, "Entis/ERISA"),
    (b"UnityFS", 0, "Unity AssetBundle"),
    (b"\x7fELF", 0, "ELF executable"), (b"MZ", 0, "PE/SFX executable"),
    (b"PK\x03\x04", 0, "ZIP"), (b"Rar!\x1a\x07", 0, "RAR"),
    (b"CD001", 0x8001, "ISO9660 volume descriptor"),
]


def inspect(path, deep=False):
    path = Path(path)
    if path.is_dir():
        counts = Counter()
        seen = 0
        for item in path.iterdir():
            if item.is_file():
                counts[item.suffix.lower() or "(none)"] += 1
                seen += 1
                if seen >= 5000:
                    break
        return {"kind": "directory", "files_sampled": seen, "extensions": dict(counts.most_common(30))}
    with path.open("rb") as stream:
        data = stream.read(1 << 20)
    hits = [{"format": label, "offset": offset, "magic_hex": magic.hex()}
            for magic, offset, label in SIGNATURES
            if data[offset:offset+len(magic)] == magic]
    if len(data) >= 0x3a and bytes(value ^ 255 for value in data[0x30:0x3a]) == b"SPTHEADER0":
        hits.append({"format": "XOR-FF System-NNN SPT", "offset": 0x30})
    result = {"kind": "file", "bytes": path.stat().st_size, "signature_candidates": hits}
    if deep:
        sample = data[:65536]
        counts = Counter(sample)
        result["entropy_bits_per_byte"] = -sum(n/len(sample)*math.log2(n/len(sample)) for n in counts.values()) if sample else 0.0
        result["entropy_note"] = "Entropy alone does not establish compression or encryption"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--deep", action="store_true")
    args = parser.parse_args()
    print(json.dumps(inspect(args.path, args.deep), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
