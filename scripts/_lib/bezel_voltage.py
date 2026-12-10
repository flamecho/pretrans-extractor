"""Strict SCNE/ASST0, BIN_ and indexed scb_ record readers. Zstandard is an optional separately installed codec; text consumers and branch semantics require independent proof."""
import struct
import zstandard

def members(data):
    if data[:4] != b'SCNE' or len(data) < 48:
        raise ValueError('invalid SCNE header')
    count = struct.unpack_from('<H', data, 32)[0]
    table = struct.unpack_from('<Q', data, 40)[0]
    if table + count * 8 > len(data):
        raise ValueError('SCNE node table exceeds container')
    result = []
    for off in struct.unpack_from('<%dQ' % count, data, table):
        if off + 16 > len(data):
            raise ValueError('invalid SCNE node')
        if data[off:off + 5] != b'ASST0':
            continue
        if off + 48 > len(data) or struct.unpack_from('<Q', data, off + 8)[0] != 48:
            raise ValueError('invalid ASST0 length')
        compression = struct.unpack_from('<H', data, off + 16)[0]
        csize, usize = struct.unpack_from('<II', data, off + 20)
        doff, noff = struct.unpack_from('<QQ', data, off + 32)
        if noff + 2 > len(data):
            raise ValueError('invalid ASST0 name pointer')
        length = struct.unpack_from('<H', data, noff)[0]
        if noff + 2 + length > len(data) or doff + csize > len(data):
            raise ValueError('ASST0 member exceeds container')
        name = data[noff + 2:noff + 2 + length].decode('utf-8')
        result.append((name, csize, usize, doff, compression))
    result.sort(key=lambda item: item[3])
    if len({r[0] for r in result}) != len(result):
        raise ValueError('duplicate ASST0 paths')
    for left, right in zip(result, result[1:]):
        if left[3] + left[1] > right[3]:
            raise ValueError('overlapping ASST0 members')
    return result

def unpack(data, member):
    name, csize, usize, off, compression = member
    compressed = data[off:off + csize]
    if compression == 2:
        raw = zstandard.ZstdDecompressor().decompress(compressed, max_output_size=usize)
    elif compression == 0:
        raw = compressed
    else:
        raise ValueError('unsupported compression: %s / %d' % (name, compression))
    if len(raw) != usize:
        raise ValueError('uncompressed length mismatch: ' + name)
    return raw

def bin_strings(raw):
    if raw[:4] != b'BIN_' or len(raw) < 28:
        raise ValueError('invalid BIN_')
    count = struct.unpack_from('<I', raw, 12)[0]
    table, base = struct.unpack_from('<II', raw, 20)
    if table < 28 or table + count * 4 != base or base > len(raw):
        raise ValueError('invalid BIN_ string table')
    result = []
    for off in struct.unpack_from('<%dI' % count, raw, table):
        start = base + off
        if start >= len(raw):
            raise ValueError('BIN_ string exceeds pool')
        end = raw.index(b'\x00', start)
        result.append(raw[start:end].decode('utf-8'))
    return result

def scb(raw):
    if raw[:4] != b'scb_' or len(raw) < 40:
        raise ValueError('invalid scb_')
    code, code_len, aux, aux_len, index, index_len, pool, pool_len = struct.unpack_from('<8I', raw, 8)
    if code != 40 or code + code_len != aux or aux + aux_len != index or (index + index_len != pool) or (pool + pool_len != len(raw)):
        raise ValueError('scb_ section gap or overlap')
    count = struct.unpack_from('<I', raw, index)[0]
    if index_len != 4 + count * 4:
        raise ValueError('invalid scb_ string index length')
    strings = []
    starts = set()
    for off in struct.unpack_from('<%dI' % count, raw, index + 4):
        start = pool + off
        if not pool <= start < pool + pool_len:
            raise ValueError('scb_ string exceeds pool')
        end = raw.index(b'\x00', start, pool + pool_len)
        strings.append(raw[start:end].decode('utf-8'))
        starts.add(start)
    pos = pool
    physical = set()
    while pos < len(raw):
        physical.add(pos)
        pos = raw.index(b'\x00', pos) + 1
    if starts != physical:
        raise ValueError('indexed and physical string pools differ')
    commands = []
    pos = code
    while pos < aux:
        if pos + 4 > aux:
            raise ValueError('truncated scb_ command')
        op, wc = struct.unpack_from('<HH', raw, pos)
        if wc < 1 or pos + wc * 4 > aux:
            raise ValueError('invalid command word count')
        args = struct.unpack_from('<%dI' % (wc - 1), raw, pos + 4)
        commands.append((pos, op, args))
        pos += wc * 4
    labels_count = struct.unpack_from('<I', raw, aux)[0]
    if aux_len != 4 + labels_count * 8:
        raise ValueError('invalid scb_ label table length')
    labels = {}
    boundaries = {off for off, _, _ in commands} | {aux}
    for i in range(labels_count):
        si, words = struct.unpack_from('<II', raw, aux + 4 + i * 8)
        target = code + words * 4
        if si >= len(strings) or target not in boundaries or strings[si] in labels:
            raise ValueError('invalid scb_ local label')
        labels[strings[si]] = target
    return (strings, commands, labels)
