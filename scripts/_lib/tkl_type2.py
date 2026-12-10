"""Decode the proven TKL flags-low-nibble-2 dictionary-node block variant. Require exact input consumption and optional output size; no native executable bytes are supplied."""
import sys

def decode(src, usize=None, strict=True):
    if len(src) < 4:
        raise ValueError('type2 payload too short')
    t0 = int.from_bytes(src[0:4], 'little')
    p = 4
    out = bytearray()
    blocks = 0
    while True:
        blocks += 1
        tab0 = list(range(256))
        tab1 = [0] * 256
        pos = 0
        while True:
            c = src[p]
            p += 1
            t0 -= 1
            if c >= 128:
                pos += c - 127
                if pos >= 256:
                    break
                n = 0
            else:
                n = c
            for _ in range(n + 1):
                v = src[p]
                p += 1
                t0 -= 1
                tab0[pos] = v
                if v != pos:
                    tab1[pos] = src[p]
                    p += 1
                    t0 -= 1
                pos += 1
            if pos >= 256:
                break
        N = src[p] | src[p + 1] << 8
        p += 2
        t0 -= 2
        stack = []
        while True:
            if not stack:
                if N == 0:
                    break
                N -= 1
                stack.append(src[p])
                p += 1
                t0 -= 1
            s = stack.pop()
            if tab0[s] == s:
                out.append(s)
            else:
                stack.append(tab1[s])
                stack.append(tab0[s])
        if t0 <= 0:
            break
    if strict:
        if t0 != 0:
            raise ValueError('type2: leftover t0=%d (misparse)' % t0)
        if p != len(src):
            raise ValueError('type2: consumed %d of %d' % (p, len(src)))
        if usize is not None and len(out) != usize:
            raise ValueError('type2: usize mismatch %d != %d' % (len(out), usize))
    return bytes(out)
