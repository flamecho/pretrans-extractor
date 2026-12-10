"""Read the caller-proven CSR1.00 command-width profile and verify its local labels/choice flow. The caller must provide command widths/string opcodes; no character-name table is included."""
import collections, struct

def parse(data, *, widths, string_ops):
    WIDTHS = dict(widths)
    STRING_OPS = set(string_ops)
    if any(type(width) is not int or width < 0 for width in WIDTHS.values()):
        raise ValueError('invalid CSR command-width profile')
    if data[:8] != b'CSR1.00\x00':
        raise ValueError('not CSR1.00')
    hs = struct.unpack_from('<I', data, 8)[0]
    if hs < 12 or hs > len(data) or (hs - 12) % 8:
        raise ValueError('invalid CSR header')
    labels = dict((struct.unpack_from('<II', data, i) for i in range(12, hs, 8)))
    if len(labels) != (hs - 12) // 8:
        raise ValueError('duplicate header label')
    records = []
    pos = hs
    while pos < len(data):
        start = pos
        op = tuple(data[pos:pos + 2])
        pos += 2
        rec = {'offset': start, 'relative': start - hs, 'op': list(op)}
        if op in STRING_OPS:
            if op == (4, 17):
                rec['flag'] = data[pos]
                pos += 1
            end = data.index(0, pos)
            raw = data[pos:end]
            pos = end + 1
            text = raw.decode('utf-8', 'strict')
            if any((ord(c) < 32 and c != '\x01' for c in text)):
                raise ValueError('unknown inline text control')
            rec['text'] = text
            if op == (4, 17):
                rec['target'] = struct.unpack_from('<I', data, pos)[0]
                pos += 4
        elif op in WIDTHS:
            width = WIDTHS[op]
            payload = data[pos:pos + width]
            pos += width
            if len(payload) != width:
                raise ValueError('truncated command')
            rec['payload'] = payload.hex()
            if op == (6, 0):
                rec['name_id'] = payload[0]
            if op in {(6, 2), (1, 0), (1, 1)}:
                rec['target'] = struct.unpack('<I', payload)[0]
            if op == (7, 2):
                rec['target'] = struct.unpack_from('<I', payload, 7)[0]
        else:
            raise ValueError(f'unknown CSR command {op} at {start:#x}')
        rec['end'] = pos
        records.append(rec)
    boundaries = {r['relative']: r for r in records}
    for key, offset in labels.items():
        rec = boundaries.get(offset)
        if rec is None or rec['op'] != [6, 2] or rec['target'] != key:
            raise ValueError('invalid label table reference')
    for rec in records:
        if tuple(rec['op']) in {(1, 0), (1, 1), (4, 17), (7, 2)} and rec['target'] not in labels:
            raise ValueError('undefined jump/choice target')
    return (records, labels)

def clean_text(text):
    return text.replace('\x01\u3000', '').replace('\x01', '')

def verify_flow(records):
    if not records:
        return {'reachable_texts': 0, 'name_conflicts': 0}
    labels = {r['target']: i for i, r in enumerate(records) if r['op'] == [6, 2]}
    choices = {}
    active = []
    for i, rec in enumerate(records):
        if rec['op'] == [4, 16]:
            active = []
        elif rec['op'] == [4, 17]:
            active.append(labels[rec['target']])
        elif rec['op'] == [4, 18]:
            if not active:
                raise ValueError('selection has no registered options')
            choices[i] = active[:]
    edges = {}
    for i, rec in enumerate(records):
        op = rec['op']
        next_row = [i + 1] if i + 1 < len(records) else []
        if op == [1, 2]:
            targets = []
        elif op == [1, 0]:
            targets = [labels[rec['target']]]
        elif op == [7, 2]:
            targets = [labels[rec['target']]] + next_row
        elif op == [4, 18]:
            targets = choices[i]
        elif op in ([1, 1], [1, 3]):
            raise ValueError('subroutine flow is not verified in this build')
        else:
            targets = next_row
        edges[i] = targets
    states = collections.defaultdict(set)
    states[0].add(None)
    todo = [0]
    while todo:
        i = todo.pop()
        rec = records[i]
        names = {rec['name_id']} if rec['op'] == [6, 0] else states[i]
        for target in edges[i]:
            before = len(states[target])
            states[target] |= names
            if len(states[target]) != before:
                todo.append(target)
    current = None
    for i, rec in enumerate(records):
        if rec['op'] == [6, 0]:
            current = rec['name_id']
        if 'text' in rec and i not in states:
            raise ValueError('unreachable text record')
        if rec['op'] in ([6, 1], [6, 3]) and states[i] != {current}:
            raise ValueError('conflicting message-name states')
    return {'reachable_texts': sum(('text' in r for r in records)), 'name_conflicts': 0}
