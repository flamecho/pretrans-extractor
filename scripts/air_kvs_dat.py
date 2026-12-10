"""Read the simplified AIR KVS/DAT raw-deflate member layout. Raw member fallback is reported and must be classified by the caller."""
from pathlib import Path
from _lib.safeio import safe_destination, preflight_targets, write_new
import os, sys, zlib

def u29(b, o):
    v = 0
    for i in range(4):
        x = b[o]
        o += 1
        if i < 3:
            v = v << 7 | x & 127
            if not x & 128:
                return (v, o)
        else:
            return (v << 8 | x, o)
    return (v, o)

def load_kvs(path):
    raw = Path(path).read_bytes()
    d = zlib.decompress(raw, -15)
    o = 3
    ents = []
    while o < len(d) and d[o] != 1:
        ln, o = u29(d, o)
        ln >>= 1
        name = d[o:o + ln].decode('utf-8', 'replace')
        o += ln
        assert d[o] == 9, 'kvs 结构异常 @%d' % o
        o += 1
        _, o = u29(d, o)
        _, o = u29(d, o)
        vals = []
        for _ in range(2):
            assert d[o] == 4, 'kvs 结构异常 @%d' % o
            v, o = u29(d, o + 1)
            vals.append(v)
        ents.append((name, vals[0], vals[1]))
    return ents

def unpack_one(kvs_path, dat_path, out_dir):
    ents = load_kvs(kvs_path)
    blob = Path(dat_path).read_bytes()
    targets = preflight_targets([safe_destination(out_dir, row[0]) for row in ents], [kvs_path, dat_path])
    if any(off < 0 or size < 0 or off+size > len(blob) for _, off, size in ents):
        raise ValueError('KVS member extent exceeds DAT')
    ok = raw_copy = 0
    for (name, off, size), dst in zip(ents, targets):
        if off < 0 or size < 0 or off+size > len(blob):
            raise ValueError('KVS member extent exceeds DAT')
        chunk = blob[off:off + size]
        try:
            data = zlib.decompress(chunk, -15)
            ok += 1
        except zlib.error:
            data = chunk
            raw_copy += 1
        write_new(dst, data)
    return (len(ents), ok, raw_copy)

def main():
    src = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(src, '_unpack')
    pairs = [f[:-4] for f in os.listdir(src) if f.lower().endswith('.kvs')]
    if not pairs:
        print('未找到 *.kvs')
        return 1
    for base in sorted(pairs):
        kvs = os.path.join(src, base + '.kvs')
        dat = os.path.join(src, base + '.dat')
        if not os.path.exists(dat):
            print('%-24s 缺 %s.dat，跳过' % (base, base))
            continue
        n, ok, raw = unpack_one(kvs, dat, os.path.join(out, base))
        print('%-24s %5d 条（解压 %d / 原样 %d）→ %s' % (base, n, ok, raw, os.path.join(out, base)))
    return 0
if __name__ == '__main__':
    sys.exit(main())
