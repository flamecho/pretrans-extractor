"""Inspect the DPMX 32-byte entry layout with payload offsets relative to dataBase. Excluded/sentinel records are diagnostics, not a full coverage proof."""
from pathlib import Path
from _lib.safeio import safe_destination, preflight_targets, write_new
import io
import os
import struct
import sys

def parse(path):
    d = Path(path).read_bytes()
    magic = d[:4]
    if magic != b'DPMX':
        raise SystemExit('不是 DPMX: %r' % magic)
    idx, cnt, _ = struct.unpack('<III', d[4:16])
    out = []
    for i in range(cnt):
        o = 16 + 32 * i
        if o + 32 > idx:
            break
        name = d[o:o + 16].split(b'\x00')[0].decode('cp932', 'replace')
        flag, _, off, size = struct.unpack('<IIII', d[o + 16:o + 32])
        if not name:
            continue
        a = idx + off
        if size == 0 or a + size > len(d):
            continue
        out.append((name, a, size, flag))
    return (d, idx, cnt, out)

def main():
    mode = sys.argv[1]
    d, idx, cnt, ents = parse(sys.argv[2])
    if mode == 'list':
        print('index_off=%#x count=%d 有效条目=%d 文件 %d B' % (idx, cnt, len(ents), len(d)))
        for nm, a, s, f in ents:
            print('  %-16s off=%08x size=%8d' % (nm, a, s))
        print('字节和 %d（数据区 %d）' % (sum((s for _, _, s, _ in ents)), len(d) - idx))
        return
    out = sys.argv[3]
    targets = preflight_targets([safe_destination(out, row[0]) for row in ents], [sys.argv[2]])
    for (nm, a, s, f), p in zip(ents, targets):
        write_new(p, d[a:a + s])
    print('解出 %d 个文件 → %s' % (len(ents), out))
if __name__ == '__main__':
    main()
