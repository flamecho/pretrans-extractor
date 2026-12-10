"""Read SGBDAT v1 and YUKAR v9 typed records. Event tail and resource-catalog versions are explicit build contracts. No game archive or source font is shipped."""
from collections import Counter
from pathlib import Path
import io
import struct
import uuid
import zipfile

def unscramble(data, multiplier):
    codes = list(range(16))
    for i in range(16):
        j = (i * multiplier + 1) % 16
        codes[i], codes[j] = (codes[j], codes[i])
    result = bytearray(data)
    for i, value in enumerate(codes):
        result[i::16] = result[i::16].translate(bytes(((byte - value * i) % 256 for byte in range(256))))
    return bytes(result)

class Archive:

    def __init__(self, path):
        raw = Path(path).read_bytes()
        if raw[:8] != b'SGBDAT\x00\x01':
            raise ValueError('Only the verified SGBDAT v1 envelope is supported')
        decoded = unscramble(raw, 7)
        decoded = b'PK\x03\x04\x14\x00\x00\x00' + decoded[8:]
        self.zip = zipfile.ZipFile(io.BytesIO(decoded))

    def read(self, name):
        raw = self.zip.read(name)
        if name.endswith('.sgr') or name == 'font.ttf':
            return unscramble(raw, 13)
        return raw

class Reader:

    def __init__(self, data):
        self.data, self.pos = (data, 0)

    def take(self, size):
        if not 0 <= size <= len(self.data) - self.pos:
            raise ValueError(f'Record exceeds payload: {self.pos}, {size}')
        result = self.data[self.pos:self.pos + size]
        self.pos += size
        return result

    def integer(self):
        return struct.unpack('<i', self.take(4))[0]

    def short(self):
        return struct.unpack('<h', self.take(2))[0]

    def guid(self):
        return str(uuid.UUID(bytes_le=self.take(16)))

    def string(self):
        size = 0
        for i in range(5):
            value = self.take(1)[0]
            size |= (value & 127) << 7 * i
            if value < 128:
                return self.take(size).decode('utf-8', errors='strict')
        raise ValueError('Invalid BinaryReader string length')

    def finish(self):
        if self.pos != len(self.data):
            raise ValueError(f'Unconsumed payload: {len(self.data) - self.pos}')

    def attrs(self):
        types, continuation = ([], True)
        while continuation:
            continuation = False
            word = struct.unpack('<I', self.take(4))[0]
            i = 0
            while word:
                if i == 15:
                    continuation = True
                else:
                    types.insert(i, word & 3)
                word >>= 2
                i += 1
        result = []
        for kind in types:
            if kind == 0:
                continue
            if kind not in (1, 2, 3):
                raise ValueError(f'Invalid attribute type {kind}')
            value = self.integer() if kind == 1 else self.guid() if kind == 2 else self.string()
            result.append({'t': kind, 'v': value})
        return result

def chunks(data, *, versions=(9,)):
    reader = Reader(data)
    if reader.take(5) != b'YUKAR':
        raise ValueError('Missing YUKAR signature')
    first = True
    while reader.pos < len(data):
        offset = reader.pos
        size, tag = (reader.integer(), reader.short())
        payload = reader.take(size)
        if first:
            if tag != 1 or struct.unpack_from('<h', payload)[0] not in versions:
                raise ValueError(f'Unsupported YUKAR record version; expected {versions}')
            first = False
        yield (offset, tag, payload)
    reader.finish()

def read_sheet(data):
    reader = Reader(data)
    conditions = []
    for _ in range(reader.integer()):
        conditions.append(dict(zip(('type', 'cond', 'index', 'option'), [reader.integer() for _ in range(4)]), guid=reader.guid()))
    name = reader.string()
    reader.guid()
    reader.take(4 + 4 + 1 + 4 + 1 + 4 + 4)
    script = reader.guid()
    reader.string()
    reader.take(16)
    reader.finish()
    return {'name': name, 'script': script, 'conditions': conditions}

def parse_archive(archive, *, event_direction=True, resource_versions=(9,)):
    scripts, events, maps, heroes = ([], [], [], [])
    tags, commands = (Counter(), Counter())
    files = [it.filename for it in archive.zip.infolist() if it.filename.endswith('.sgr')]
    for filename in files:
        versions = resource_versions if filename.endswith('ResourceItem.sgr') else (9,)
        for offset, tag, payload in chunks(archive.read(filename), versions=versions):
            if versions != (9,) and tag in (512, 768, 1792, 1808):
                raise ValueError('Older resource catalogs cannot contain narrative records')
            tags[tag] += 1
            if tag not in (512, 768, 1792, 1808):
                continue
            reader = Reader(payload)
            entry = {'file': filename, 'offset': offset, 'guid': reader.guid(), 'name': reader.string()}
            if tag == 512:
                heroes.append(entry)
            elif tag == 768:
                maps.append(entry)
            elif tag == 1792:
                entry['sheets'] = [read_sheet(reader.take(reader.integer())) for _ in range(reader.integer())]
                reader.guid()
                reader.string()
                if event_direction:
                    reader.integer()
                reader.finish()
                events.append(entry)
            else:
                entry['trigger'] = reader.integer()
                count = reader.integer()
                entry['commands'] = []
                for index in range(count):
                    position = reader.pos
                    op, indent = (reader.integer(), reader.integer())
                    entry['commands'].append({'index': index, 'offset': offset + 6 + position, 'op': op, 'indent': indent, 'attrs': reader.attrs()})
                    commands[op] += 1
                entry['ignoreHeight'], entry['expandArea'] = reader.take(2)
                reader.finish()
                scripts.append(entry)
    return {'scripts': scripts, 'events': events, 'maps': maps, 'heroes': heroes, 'files': files, 'tags': dict(tags), 'command_counts': dict(commands)}
