"""Find bounded candidate ABC method-body headers. Heuristic candidates are not proof of a native method table."""
import sys
import re
import air_abc as A
STARTS = (48, 209, 210, 211, 212, 213, 214, 215, 87, 42)

def abc_bytes(swf_path):
    body = A.load_swf(swf_path)
    pl = [x for c, x in A.swf_tags(body) if c == 82][0]
    off = pl.index(0, 4) + 1 if pl[:4] == b'\x01\x00\x00\x00' else 1
    return pl[off:]

def find_bodies(d, nmeth=4000):
    n = len(d)
    prols = [m.start() for m in re.finditer(b'\xd0', d)]
    out = []
    for q in prols:
        if q + 2 > n:
            break
        if d[q + 1] not in STARTS:
            continue
        for k in range(1, 16):
            p = q - k
            if p < 0:
                break
            try:
                vals = []
                pp = p
                for _ in range(6):
                    v, pp = A.u30(d, pp)
                    vals.append(v)
                if pp != q:
                    continue
                mid, mstack, nlocal, isc, msc, clen = vals
                if not 0 < mid <= nmeth:
                    continue
                if not (0 <= mstack < 300 and 0 <= nlocal < 300):
                    continue
                if not (0 <= isc <= 30 and 0 <= msc <= 60):
                    continue
                if not 2 <= clen < 300000 or q + clen > n:
                    continue
                e = q + clen
                exc, e2 = A.u30(d, e)
                if exc > 200:
                    continue
                e3 = e2 + exc * 8
                if e3 > n:
                    continue
                nt, _ = A.u30(d, e3)
                if nt > 500:
                    continue
            except Exception:
                continue
            out.append((p, q, clen, mid))
            break
    out.sort(key=lambda x: (x[1], -x[2]))
    keep = []
    for r in out:
        if keep and r[1] < keep[-1][1] + keep[-1][2]:
            if r[2] <= keep[-1][2]:
                continue
            keep.pop()
        keep.append(r)
    return keep

def body_of(bodies, off):
    for r in bodies:
        if r[1] <= off < r[1] + r[2]:
            return r
    return None
