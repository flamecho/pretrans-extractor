"""Non-executing Lua literal assignments/tables with source order. Reject executable expressions and duplicate keys. This is a restricted literal grammar, not a Lua interpreter."""
import re

class T:

    def __init__(self):
        self.arr = []
        self.map = {}

class Parser:
    ident = re.compile('[A-Za-z_][A-Za-z_0-9]*')
    number = re.compile('-?(?:0[xX][0-9a-fA-F]+|\\d+(?:\\.\\d+)?(?:[eE][+-]?\\d+)?)')

    def __init__(self, s):
        self.s = s
        self.i = 0

    def fail(self, msg):
        raise ValueError(f'{msg} at {self.i}: {self.s[max(0, self.i - 60):self.i + 100]!r}')

    def skip(self):
        while self.i < len(self.s):
            if self.s[self.i].isspace():
                self.i += 1
                continue
            if self.s.startswith('--', self.i):
                self.i += 2
                if self.s.startswith('[[', self.i):
                    end = self.s.find(']]', self.i + 2)
                    if end < 0:
                        self.fail('unterminated comment')
                    self.i = end + 2
                else:
                    end = self.s.find('\n', self.i)
                    self.i = len(self.s) if end < 0 else end + 1
                continue
            break

    def take(self, c):
        self.skip()
        if not self.s.startswith(c, self.i):
            self.fail('expected ' + c)
        self.i += len(c)

    def string(self):
        q = self.s[self.i]
        self.i += 1
        out = []
        while self.i < len(self.s):
            c = self.s[self.i]
            self.i += 1
            if c == q:
                return ''.join(out)
            if c != '\\':
                out.append(c)
                continue
            if self.i >= len(self.s):
                self.fail('truncated escape')
            c = self.s[self.i]
            self.i += 1
            if c in {'a': '\x07', 'b': '\x08', 'f': '\x0c', 'n': '\n', 'r': '\r', 't': '\t', 'v': '\x0b', '\\': '\\', '"': '"', "'": "'"}:
                out.append({'a': '\x07', 'b': '\x08', 'f': '\x0c', 'n': '\n', 'r': '\r', 't': '\t', 'v': '\x0b', '\\': '\\', '"': '"', "'": "'"}[c])
            elif c.isdigit():
                z = c
                while len(z) < 3 and self.i < len(self.s) and self.s[self.i].isdigit():
                    z += self.s[self.i]
                    self.i += 1
                n = int(z)
                if n > 255:
                    self.fail('byte escape outside range')
                out.append(chr(n))
            elif c == 'x':
                z = self.s[self.i:self.i + 2]
                if not re.fullmatch('[0-9A-Fa-f]{2}', z):
                    self.fail('bad hex escape')
                out.append(chr(int(z, 16)))
                self.i += 2
            elif c == 'z':
                while self.i < len(self.s) and self.s[self.i].isspace():
                    self.i += 1
            elif c in '\n\r':
                if c == '\r' and self.s.startswith('\n', self.i):
                    self.i += 1
                out.append('\n')
            else:
                self.fail('unknown escape ' + c)
        self.fail('unterminated string')

    def longstring(self):
        m = re.compile('\\[(=*)\\[').match(self.s, self.i)
        if not m:
            self.fail('bad long string')
        start = m.end()
        end = self.s.find(']' + m[1] + ']', start)
        if end < 0:
            self.fail('unterminated long string')
        self.i = end + len(m[1]) + 2
        v = self.s[start:end]
        return v[1:] if v.startswith('\n') else v

    def value(self):
        self.skip()
        if self.i >= len(self.s):
            self.fail('unexpected EOF')
        c = self.s[self.i]
        if c == '{':
            return self.table()
        if c == '[' and re.compile('\\[=*\\[').match(self.s, self.i):
            return self.longstring()
        if c in '"\'':
            return self.string()
        m = self.number.match(self.s, self.i)
        if m:
            self.i = m.end()
            v = m[0]
            return float(v) if any((c in v for c in '.eE')) and 'x' not in v.lower() else int(v, 0) if 'x' in v.lower() else int(v)
        m = self.ident.match(self.s, self.i)
        if m and m[0] in ('true', 'false', 'nil'):
            self.i = m.end()
            return {'true': True, 'false': False, 'nil': None}[m[0]]
        self.fail('unsupported literal')

    def table(self):
        self.take('{')
        t = T()
        while True:
            self.skip()
            if self.s.startswith('}', self.i):
                self.i += 1
                return t
            key = None
            start = self.i
            if self.s.startswith('[', self.i) and (not re.compile('\\[=*\\[').match(self.s, self.i)):
                self.i += 1
                key = self.value()
                self.take(']')
                self.take('=')
            else:
                m = self.ident.match(self.s, self.i)
                if m:
                    self.i = m.end()
                    self.skip()
                    if self.s.startswith('=', self.i):
                        key = m[0]
                        self.i += 1
                    else:
                        self.i = start
            v = self.value()
            if key is None:
                t.arr.append(v)
            else:
                if key in t.map:
                    self.fail('duplicate key ' + str(key))
                t.map[key] = v
            self.skip()
            if self.s[self.i:self.i + 1] in (',', ';'):
                self.i += 1
            elif not self.s.startswith('}', self.i):
                self.fail('expected table separator')

    def parse(self):
        out = {}
        while True:
            self.skip()
            if self.i == len(self.s):
                return out
            m = self.ident.match(self.s, self.i)
            if not m:
                self.fail('expected assignment')
            key = m[0]
            self.i = m.end()
            self.take('=')
            if key in out:
                self.fail('duplicate assignment')
            out[key] = self.value()
            self.skip()
            if self.s.startswith(';', self.i):
                self.i += 1

def parse(s):
    return Parser(s).parse()
