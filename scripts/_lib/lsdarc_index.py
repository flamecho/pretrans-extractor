"""Read LSDARC V.100 index records without bundling third-party compression implementations. Packed member decoding must be supplied separately."""
from pathlib import Path
import struct, sys, os, zlib
MAGIC = b'LSDARC V.100'

def read_index(path):
    d = Path(path).read_bytes()
    assert d[:12] == MAGIC, d[:12]
    count = struct.unpack_from('<I', d, 12)[0]
    off = 16
    entries = []
    for i in range(count):
        isp, ofs, usz, sz = struct.unpack_from('<IIII', d, off)
        off += 16
        e = d.index(b'\x00', off)
        name = d[off:e].decode('cp932', 'replace')
        off = e + 1
        entries.append(dict(idx=i, isp=isp, off=ofs, usz=usz, sz=sz, name=name))
    return (entries, off)

def dump_arc(arcpath, entries, outdir):
    d = Path(arcpath).read_bytes()
    os.makedirs(outdir, exist_ok=True)
    for e in entries:
        blob = d[e['off']:e['off'] + e['sz']]
        e['_blob'] = blob
    return d
