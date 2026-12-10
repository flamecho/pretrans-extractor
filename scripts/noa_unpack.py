"""Read the uncompressed Entis/ERISA NOA DirEntryA/DirEntry6 record shape with data offsets relative to 0x50. Other compression/encryption variants are not supported."""
from pathlib import Path
from _lib.safeio import safe_destination, preflight_targets, write_new
import os, struct, sys
MAGIC = b'Entis\x1a'
BASE = 80

def parse(path):
    d = Path(path).read_bytes()
    assert d[:6] == MAGIC, 'not a noa archive: %r' % d[:6]
    cnt = struct.unpack_from('<I', d, 80)[0]
    off = 84
    ents = []
    for _ in range(cnt):
        size, z, raw, ft, z2, nl = struct.unpack_from('<QQQQII', d, off)
        nm = d[off + 40:off + 40 + nl].split(b'\x00')[0]
        ents.append({'name': nm.decode('cp932', 'replace'), 'size': size, 'off': raw + BASE})
        off += 40 + nl
    return (d, ents)

def unpack(path, outdir):
    d, ents = parse(path)
    tot = 0
    targets = preflight_targets([safe_destination(outdir, entry['name']) for entry in ents], [path])
    if any(not 0 <= e['off'] <= e['off']+e['size'] <= len(d) for e in ents):
        raise ValueError('NOA member extent exceeds input')
    for e, p in zip(ents, targets):
        if not 0 <= e['off'] <= e['off']+e['size'] <= len(d):
            raise ValueError('NOA member extent exceeds input')
        write_new(p, d[e['off']:e['off'] + e['size']])
        tot += e['size']
    print('%s: %d entries, %d bytes, data %d, filesize %d' % (os.path.basename(path), len(ents), tot, sum((e['size'] for e in ents)), len(d)))
if __name__ == '__main__':
    unpack(sys.argv[1], sys.argv[2])
