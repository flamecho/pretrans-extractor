"""Inspect SWF DoABC constant pools and method bodies without executing code. The supported SWF/ABC dialect must be established independently."""
from pathlib import Path
import struct
import sys
import zlib

def load_swf(path):
    d = Path(path).read_bytes()
    sig = d[:3]
    if sig == b'CWS':
        body = zlib.decompress(d[8:])
    elif sig == b'FWS':
        body = d[8:]
    elif sig == b'ZWS':
        import lzma
        body = lzma.decompress(d[12:], format=lzma.FORMAT_ALONE)
    else:
        raise SystemExit('not a swf: %r' % sig)
    return b'FWS' + d[3:8] + body

def u8(b, p):
    return (b[p], p + 1)

def u16(b, p):
    return (struct.unpack_from('<H', b, p)[0], p + 2)

def u32(b, p):
    return (struct.unpack_from('<I', b, p)[0], p + 4)

def u30(b, p):
    r = 0
    for i in range(5):
        c = b[p]
        p += 1
        r |= (c & 127) << 7 * i
        if not c & 128:
            return (r, p)
    raise ValueError('bad u30 at %d' % p)

def s32v(b, p):
    r = 0
    for i in range(5):
        c = b[p]
        p += 1
        r |= (c & 127) << 7 * i
        if not c & 128:
            if c & 64:
                r -= 1 << 7 * (i + 1)
            return (r, p)
    raise ValueError('bad s32 at %d' % p)

def swf_tags(body):
    p = 8
    nbits = body[p] >> 3
    p += (5 + 4 * nbits + 7) // 8
    p += 4
    out = []
    while p + 2 <= len(body):
        cl, p = u16(body, p)
        code, ln = (cl >> 6, cl & 63)
        if ln == 63:
            ln, p = u32(body, p)
        out.append((code, body[p:p + ln]))
        p += ln
        if code == 0:
            break
    return out

class ABC:

    def __init__(self, data):
        self.d = data
        self.ints, self.uints, self.dbls, self.strs = ([], [], [], [])
        self.nss, self.ns_sets, self.mnames = ([], [], [])
        self.methods = []
        self.instances = []
        self.classes = []
        self.scripts = []
        self.bodies = {}
        self._p = 0
        self.parse()

    def parse(self):
        d = self.d
        p = 4
        n, p = self._cnt(p)
        for _ in range(n):
            v, p = s32v(d, p)
            self.ints.append(v)
        n, p = self._cnt(p)
        for _ in range(n):
            v, p = u30(d, p)
            self.uints.append(v)
        n, p = self._cnt(p)
        for _ in range(n):
            self.dbls.append(struct.unpack_from('<d', d, p)[0])
            p += 8
        n, p = self._cnt(p)
        for _ in range(n):
            ln, p = u30(d, p)
            self.strs.append(d[p:p + ln].decode('utf-8', 'replace'))
            p += ln
        n, p = self._cnt(p)
        for _ in range(n):
            k, p = u8(d, p)
            i, p = u30(d, p)
            self.nss.append((k, i))
        n, p = self._cnt(p)
        for _ in range(n):
            c, p = u30(d, p)
            s2 = []
            for _ in range(c):
                x, p = u30(d, p)
                s2.append(x)
            self.ns_sets.append(s2)
        n, p = self._cnt(p)
        for _ in range(n):
            self.mnames.append(self._mn(p))
            p = self._p
        n, p = self._raw(p)
        for _ in range(n):
            pc, p = u30(d, p)
            ret, p = u30(d, p)
            for _ in range(pc):
                p = u30(d, p)[1]
            nm, p = u30(d, p)
            fl, p = u8(d, p)
            if fl & 8:
                c, p = u30(d, p)
                for _ in range(c):
                    p = u30(d, p)[1]
                    p = u8(d, p)[1]
            if fl & 128:
                for _ in range(pc):
                    p = u30(d, p)[1]
            self.methods.append([pc, ret, nm, fl])
        n, p = self._raw(p)
        for _ in range(n):
            p = u30(d, p)[1]
            c, p = u30(d, p)
            for _ in range(c):
                p = u30(d, p)[1]
                p = u30(d, p)[1]
        n, p = self._raw(p)
        for _ in range(n):
            name, p = u30(d, p)
            sup, p = u30(d, p)
            fl, p = u8(d, p)
            if fl & 8:
                p = u30(d, p)[1]
            c, p = u30(d, p)
            for _ in range(c):
                p = u30(d, p)[1]
            iinit, p = u30(d, p)
            ntr, p = u30(d, p)
            tr, p = self._traits(p, ntr)
            self.instances.append((name, sup, iinit, tr))
        for _ in range(n):
            cinit, p = u30(d, p)
            ntr, p = u30(d, p)
            tr2, p = self._traits(p, ntr)
            self.classes.append((cinit, tr2))
        n, p = self._raw(p)
        for _ in range(n):
            sinit, p = u30(d, p)
            ntr, p = u30(d, p)
            tr, p = self._traits(p, ntr)
            self.scripts.append((sinit, tr))
        n, p = self._raw(p)
        for _ in range(n):
            mid, p = u30(d, p)
            p = u30(d, p)[1]
            mx_local, p = u30(d, p)
            init_scope, p = u30(d, p)
            mx_scope, p = u30(d, p)
            clen, p = u30(d, p)
            code = d[p:p + clen]
            p += clen
            ne, p = u30(d, p)
            for _ in range(ne):
                for _ in range(5):
                    _, p = u30(d, p)
            ntr, p = u30(d, p)
            tr, p = self._traits(p, ntr)
            self.bodies[mid] = dict(code=code, locals=mx_local, init=init_scope, maxscope=mx_scope, traits=tr)
        self.end = p

    def _cnt(self, p):
        n, p = u30(self.d, p)
        return (max(n - 1, 0), p)

    def _raw(self, p):
        return u30(self.d, p)

    def _mn(self, p):
        d = self.d
        k, p = u8(d, p)
        if k in (7, 13):
            ns, p = u30(d, p)
            nm, p = u30(d, p)
            rec = (k, ns, nm)
        elif k in (9, 14):
            nm, p = u30(d, p)
            ns, p = u30(d, p)
            rec = (k, ns, nm)
        elif k in (15, 16):
            nm, p = u30(d, p)
            rec = (k, 0, nm)
        elif k in (17, 18):
            rec = (k, 0, 0)
        elif k in (27, 28):
            ns, p = u30(d, p)
            rec = (k, ns, 0)
        elif k == 29:
            nm, p = u30(d, p)
            c, p = u30(d, p)
            for _ in range(c):
                p = u30(d, p)[1]
            rec = (k, 0, nm)
        else:
            raise ValueError('multiname kind %#x at %d' % (k, p))
        self._p = p
        return rec

    def _traits(self, p, ntr):
        d = self.d
        out = []
        for _ in range(ntr):
            nm, p = u30(d, p)
            k, p = u8(d, p)
            kind = k & 15
            info = {}
            if kind in (1, 2, 3):
                sid, p = u30(d, p)
                mid, p = u30(d, p)
                info = dict(slot=sid, mid=mid)
            elif kind in (0, 6):
                sid, p = u30(d, p)
                typ, p = u30(d, p)
                v, p = u30(d, p)
                info = dict(slot=sid, type=typ)
                if v:
                    vk, p = u8(d, p)
                    info.update(vkind=vk, vindex=v)
            elif kind == 4:
                sid, p = u30(d, p)
                class_index, p = u30(d, p)
                info = {'slot': sid, 'class': class_index}
            elif kind == 5:
                sid, p = u30(d, p)
                function_index, p = u30(d, p)
                info = dict(slot=sid, mid=function_index)
            else:
                raise ValueError('trait kind %d at %d' % (kind, p))
            if k & 64:
                c, p = u30(d, p)
                info['meta'] = [u30(d, p)[0] for _ in range(c)]
            out.append((nm, kind, info))
        return (out, p)

    def s(self, i):
        return self.strs[i] if 0 <= i < len(self.strs) else '?%d' % i

    def mn(self, i):
        if i <= 0 or i > len(self.mnames):
            return '*'
        k, ns, nm = self.mnames[i - 1]
        name = self.s(nm) if nm else '*'
        if k == 9:
            return name + '{…}'
        return name
OPS = {1: ('bkpt', 0), 2: ('nop', 0), 3: ('throw', 0), 4: ('getsuper', 'mn'), 5: ('setsuper', 'mn'), 6: ('dxns', 'u30'), 7: ('dxnslate', 0), 8: ('kill', 'u30'), 9: ('label', 0), 12: ('ifnlt', 'br'), 13: ('ifnle', 'br'), 14: ('ifngt', 'br'), 15: ('ifnge', 'br'), 16: ('jump', 'br'), 17: ('iftrue', 'br'), 18: ('iffalse', 'br'), 19: ('ifeq', 'br'), 20: ('ifne', 'br'), 21: ('iflt', 'br'), 22: ('ifle', 'br'), 23: ('ifgt', 'br'), 24: ('ifge', 'br'), 25: ('ifstricteq', 'br'), 26: ('ifstrictne', 'br'), 27: ('lookupswitch', 'sw'), 28: ('pushwith', 0), 29: ('popscope', 0), 30: ('nextname', 0), 31: ('hasnext', 0), 32: ('pushnull', 0), 33: ('pushundefined', 0), 35: ('nextvalue', 0), 36: ('pushbyte', 's8'), 37: ('pushshort', 'u30'), 38: ('pushtrue', 0), 39: ('pushfalse', 0), 40: ('pushnan', 0), 41: ('pop', 0), 42: ('dup', 0), 43: ('swap', 0), 44: ('pushstring', 'str'), 45: ('pushint', 'int'), 46: ('pushuint', 'uint'), 47: ('pushdouble', 'dbl'), 48: ('pushscope', 0), 49: ('pushnamespace', 'u30'), 50: ('hasnext2', 'uu'), 53: ('li8', 0), 54: ('li16', 0), 55: ('li32', 0), 56: ('lf32', 0), 57: ('lf64', 0), 58: ('si8', 0), 59: ('si16', 0), 60: ('si32', 0), 61: ('sf32', 0), 62: ('sf64', 0), 64: ('newfunction', 'u30'), 65: ('call', 'u30'), 66: ('construct', 'u30'), 67: ('callmethod', 'um'), 68: ('callstatic', 'um'), 69: ('callsuper', 'um'), 70: ('callproperty', 'um'), 71: ('returnvoid', 0), 72: ('returnvalue', 0), 73: ('constructsuper', 'u30'), 74: ('constructprop', 'um'), 76: ('callproplex', 'um'), 78: ('callsupervoid', 'um'), 79: ('callpropvoid', 'um'), 80: ('sxi1', 0), 81: ('sxi8', 0), 82: ('sxi16', 0), 83: ('applytype', 'u30'), 85: ('newobject', 'u30'), 86: ('newarray', 'u30'), 87: ('newactivation', 0), 88: ('newclass', 'u30'), 89: ('getdescendants', 'mn'), 90: ('newcatch', 'u30'), 93: ('findpropstrict', 'mn'), 94: ('findproperty', 'mn'), 95: ('finddef', 'mn'), 96: ('getlex', 'mn'), 97: ('setproperty', 'mn'), 98: ('getlocal', 'u30'), 99: ('setlocal', 'u30'), 100: ('getglobalscope', 0), 101: ('getscopeobject', 'u30'), 102: ('getproperty', 'mn'), 103: ('setpropertylate', 'mn'), 104: ('initproperty', 'mn'), 106: ('deleteproperty', 'mn'), 108: ('getslot', 'u30'), 109: ('setslot', 'u30'), 110: ('getglobalslot', 'u30'), 111: ('setglobalslot', 'u30'), 112: ('convert_s', 0), 113: ('esc_xelem', 0), 114: ('esc_xattr', 0), 115: ('convert_i', 0), 116: ('convert_u', 0), 117: ('convert_d', 0), 118: ('convert_b', 0), 119: ('convert_o', 0), 120: ('checkfilter', 0), 128: ('coerce', 'mn'), 129: ('coerce_b', 0), 130: ('coerce_a', 0), 131: ('coerce_i', 0), 132: ('coerce_d', 0), 133: ('coerce_s', 0), 134: ('astype', 'mn'), 135: ('astypelate', 0), 136: ('coerce_u', 0), 137: ('coerce_o', 0), 144: ('negate', 0), 145: ('increment', 0), 146: ('inclocal', 'u30'), 147: ('decrement', 0), 148: ('declocal', 'u30'), 149: ('typeof', 0), 150: ('not', 0), 151: ('bitnot', 0), 160: ('add', 0), 161: ('subtract', 0), 162: ('multiply', 0), 163: ('divide', 0), 164: ('modulo', 0), 165: ('lshift', 0), 166: ('rshift', 0), 167: ('urshift', 0), 168: ('bitand', 0), 169: ('bitor', 0), 170: ('bitxor', 0), 171: ('equals', 0), 172: ('strictequals', 0), 173: ('lessthan', 0), 174: ('lessequals', 0), 175: ('greaterthan', 0), 176: ('greaterequals', 0), 177: ('instanceof', 0), 178: ('istype', 'mn'), 179: ('istypelate', 0), 180: ('in', 0), 192: ('increment_i', 0), 193: ('decrement_i', 0), 194: ('inclocal_i', 'u30'), 195: ('declocal_i', 'u30'), 196: ('negate_i', 0), 197: ('add_i', 0), 198: ('subtract_i', 0), 199: ('multiply_i', 0), 208: ('getlocal0', 0), 209: ('getlocal1', 0), 210: ('getlocal2', 0), 211: ('getlocal3', 0), 212: ('setlocal0', 0), 213: ('setlocal1', 0), 214: ('setlocal2', 0), 215: ('setlocal3', 0), 239: ('debug', 'dbg'), 240: ('debugline', 'u30'), 241: ('debugfile', 'u30'), 242: ('bkptline', 'u30'), 243: ('timestamp', 0)}

def disasm(abc, code):
    try:
        return _disasm(abc, code)
    except (IndexError, ValueError):
        return []

def _disasm(abc, code):
    p = 0
    out = []
    while p < len(code):
        at = p
        op = code[p]
        p += 1
        if op not in OPS:
            out.append((at, 'DBG(%02x)' % op))
            break
        name, kind = OPS[op]
        args = ''
        if kind == 0:
            pass
        elif kind == 'u30':
            v, p = u30(code, p)
            args = str(v)
        elif kind == 's8':
            v = code[p]
            p += 1
            args = str(v - 256 if v > 127 else v)
        elif kind == 'str':
            v, p = u30(code, p)
            args = '"%s"' % abc.s(v)
        elif kind == 'int':
            v, p = u30(code, p)
            args = 'int#%d=%s' % (v, abc.ints[v - 1] if 0 < v <= len(abc.ints) else '?')
        elif kind == 'uint':
            v, p = u30(code, p)
            args = 'uint#%d' % v
        elif kind == 'dbl':
            v, p = u30(code, p)
            args = 'dbl#%d' % v
        elif kind == 'mn':
            v, p = u30(code, p)
            args = abc.mn(v)
        elif kind == 'um':
            v, p = u30(code, p)
            ac, p = u30(code, p)
            args = '%s argc=%d' % (abc.mn(v), ac)
        elif kind == 'dbg':
            v, p = u30(code, p)
            ln2 = code[p]
            p += 1
            rg = code[p]
            p += 1
            args = 'file#%d line=%d reg=%d' % (v, ln2, rg)
        elif kind == 'uu':
            a, p = u30(code, p)
            b, p = u30(code, p)
            args = '%d,%d' % (a, b)
        elif kind == 'br':
            v = int.from_bytes(code[p:p + 3], 'little', signed=True)
            p += 3
            args = '@%04x' % (p + v)
        elif kind == 'sw':
            base = p
            dflt = int.from_bytes(code[p:p + 3], 'little', signed=True)
            p += 3
            cnt, p = u30(code, p)
            cases = []
            for _ in range(cnt + 1):
                v = int.from_bytes(code[p:p + 3], 'little', signed=True)
                p += 3
                cases.append(base + v)
            args = 'default=@%04x cases=%s' % (base + dflt, ','.join(('@%04x' % c for c in cases[:8])))
        out.append((at, ('%-17s %s' % (name, args)).rstrip()))
    return out

def dump_method(abc, mid, indent='  '):
    b = abc.bodies.get(mid)
    if not b:
        print('%s--- method #%d  <无方法体>' % (indent, mid))
        return
    pc, ret, nm, fl = abc.methods[mid]
    print('%s--- method #%d  %s  params=%d locals=%d code=%dB' % (indent, mid, abc.s(nm), pc, b['locals'], len(b['code'])))
    for at, t in disasm(abc, b['code']):
        print('%s%04x  %s' % (indent, at, t))

def main():
    path = sys.argv[1]
    abcs = []
    for c, pl in swf_tags(load_swf(path)):
        if c != 82:
            continue
        off = pl.index(0, 4) + 1 if pl[:4] == b'\x01\x00\x00\x00' else 1
        abcs.append(pl[off:])
    print('DoABC count', len(abcs))
    a = ABC(abcs[0])
    if '--str' in sys.argv:
        key = sys.argv[sys.argv.index('--str') + 1]
        for i, s in enumerate(a.strs):
            if key in s:
                print('[%d] %r' % (i, s[:120]))
        return
    if '--class' in sys.argv:
        key = sys.argv[sys.argv.index('--class') + 1]
        for ci, (name, sup, iinit, tr) in enumerate(a.instances):
            full = a.mn(name)
            if key.lower() not in full.lower():
                continue
            print('=== class %s  (super %s)' % (full, a.mn(sup)))
            print('  traits:', [(a.s(n), k, v.get('mid')) for n, k, v in tr])
            if iinit:
                dump_method(a, iinit)
            for nmidx, kind, info in tr:
                if kind in (1, 2, 3):
                    dump_method(a, info['mid'])
        return
    if '--method' in sys.argv:
        dump_method(a, int(sys.argv[sys.argv.index('--method') + 1]))
        return
    print('strings', len(a.strs), 'methods', len(a.methods), 'classes', len(a.instances), 'bodies', len(a.bodies), 'parsed %d/%d' % (a.end, len(a.d)))
if __name__ == '__main__':
    main()
