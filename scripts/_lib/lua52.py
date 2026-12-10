"""Strict Lua 5.2 little-endian chunk reader: 4-byte int/instruction, 8-byte size_t/number, floating numbers. Reject mismatched headers and unconsumed bytes."""
import struct
OPNAMES = 'MOVE LOADK LOADKX LOADBOOL LOADNIL GETUPVAL GETTABUP GETTABLE SETTABUP SETUPVAL SETTABLE NEWTABLE SELF ADD SUB MUL DIV MOD POW UNM NOT LEN CONCAT JMP EQ LT LE TEST TESTSET CALL TAILCALL RETURN FORLOOP FORPREP TFORCALL TFORLOOP SETLIST CLOSURE VARARG EXTRAARG'.split()

class Reader:

    def __init__(self, data):
        self.data, self.pos = (data, 0)

    def take(self, n):
        if n < 0 or self.pos + n > len(self.data):
            raise ValueError('truncated Lua chunk')
        raw = self.data[self.pos:self.pos + n]
        self.pos += n
        return raw

    def uint(self):
        return struct.unpack('<I', self.take(4))[0]

    def byte(self):
        return self.take(1)[0]

    def string(self):
        n = struct.unpack('<Q', self.take(8))[0]
        if not n:
            return None
        raw = self.take(n)
        if raw[-1] != 0:
            raise ValueError('unterminated Lua string')
        return raw[:-1].decode('utf-8')

    def proto(self):
        p = {'line': self.uint(), 'lastline': self.uint(), 'params': self.byte(), 'vararg': self.byte(), 'stack': self.byte()}
        p['code'] = [self.uint() for _ in range(self.uint())]
        constants = []
        for _ in range(self.uint()):
            tag = self.byte()
            if tag == 0:
                value = None
            elif tag == 1:
                value = bool(self.byte())
            elif tag == 3:
                value = struct.unpack('<d', self.take(8))[0]
            elif tag == 4:
                value = self.string()
            else:
                raise ValueError('invalid Lua constant tag')
            constants.append(value)
        p['consts'] = constants
        p['protos'] = [self.proto() for _ in range(self.uint())]
        p['upvalues'] = [(self.byte(), self.byte()) for _ in range(self.uint())]
        p['source'] = self.string()
        p['lines'] = [self.uint() for _ in range(self.uint())]
        p['locals'] = [(self.string(), self.uint(), self.uint()) for _ in range(self.uint())]
        p['upnames'] = [self.string() for _ in range(self.uint())]
        if p['lines'] and len(p['lines']) != len(p['code']):
            raise ValueError('Lua line table mismatch')
        return p

def parse(data):
    r = Reader(data)
    expected = b'\x1bLuaR\x00\x01\x04\x08\x04\x08\x00\x19\x93\r\n\x1a\n'
    if r.take(len(expected)) != expected:
        raise ValueError('unsupported Lua 5.2 header')
    p = r.proto()
    if r.pos != len(data):
        raise ValueError('unconsumed Lua bytes')
    return p

def walk(p, path='main'):
    yield (path, p)
    for i, child in enumerate(p['protos']):
        yield from walk(child, path + '.' + str(i))

def decode(word):
    op = word & 63
    if op >= len(OPNAMES):
        raise ValueError('invalid Lua opcode')
    return (OPNAMES[op], word >> 6 & 255, word >> 23 & 511, word >> 14 & 511, word >> 14 & 262143)

def dis(p):

    def rk(v):
        return repr(p['consts'][v - 256]) if v >= 256 else 'R' + str(v)
    for pc, word in enumerate(p['code']):
        op, a, b, c, bx = decode(word)
        detail = ''
        if op == 'LOADK':
            detail = repr(p['consts'][bx])
        elif op in ('GETTABUP', 'GETTABLE', 'SELF'):
            detail = rk(c)
        elif op in ('SETTABUP', 'SETTABLE', 'EQ', 'LT', 'LE'):
            detail = rk(b) + ' ' + rk(c)
        elif op in ('JMP', 'FORLOOP', 'FORPREP', 'TFORLOOP'):
            detail = 'target=' + str(pc + 1 + bx - 131071)
        elif op == 'CLOSURE':
            detail = 'proto=' + str(bx)
        yield f'{pc:04} {op:10} {a:3} {b:3} {c:3} {detail}'
