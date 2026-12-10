"""Read validated uncompressed EVB regular-file records for JSON/JavaScript. Reject compressed records and duplicates; this does not execute the packaged program."""
import argparse
import collections
import json
import mmap
from pathlib import Path
import re
import struct
from _lib.safeio import safe_destination, preflight_targets, write_new
SUFFIX = re.compile(b'\\.\\x00(?:j\\x00s\\x00o\\x00n\\x00|j\\x00s\\x00|h\\x00t\\x00m\\x00l\\x00)\\x00\\x00')
NAME_CHARS = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_. -')

def read_members(executable):
    with Path(executable).open('rb') as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for match in SUFFIX.finditer(data):
            name_start = match.start()
            while name_start >= 2:
                pair = data[name_start - 2:name_start]
                if pair[1] != 0 or chr(pair[0]) not in NAME_CHARS:
                    break
                name_start -= 2
            if name_start < 16:
                continue
            name_end = match.end()
            header_start = name_start - 16
            header_length, file_id, parent, reserved = struct.unpack_from('<4I', data, header_start)
            start = name_end + 50
            if header_length + 4 != start - header_start or reserved != 0:
                continue
            if data[name_end:name_end + 3] != b'\x02\x00\x00':
                continue
            original_size = struct.unpack_from('<Q', data, name_end + 3)[0]
            stored_size = struct.unpack_from('<Q', data, start - 8)[0]
            if original_size != stored_size:
                raise ValueError(f'Compressed record requires another reader: id={file_id}')
            if stored_size > 32000000 or start + stored_size > len(data):
                raise ValueError(f'Invalid record extent: id={file_id}')
            name = data[name_start:name_end - 2].decode('utf-16-le')
            if name.endswith('.json'):
                obj = json.loads(data[start:start + stored_size])
                category = 'data' if isinstance(obj, list) or (isinstance(obj, dict) and ('events' in obj or 'gameTitle' in obj)) else 'other'
            else:
                category = 'js' if name.endswith('.js') else 'other'
            yield ({'name': name, 'id': file_id, 'parent': parent, 'header': header_start, 'start': start, 'size': stored_size, 'category': category}, data[start:start + stored_size])

def unpack(executable, output):
    output = Path(output)
    manifest = []
    names = set()
    members = list(read_members(executable))
    targets = []
    for record, payload in members:
        relative = Path(record['category']) / record['name']
        if str(relative) in names:
            raise ValueError(f'Duplicate basename needs directory resolution: {relative}')
        names.add(str(relative))
        target = safe_destination(output, relative.as_posix())
        targets.append(target)
        record['path'] = relative.as_posix()
        manifest.append(record)
    if not manifest:
        raise ValueError('No matching EVB regular-file records')
    index_path = safe_destination(output, 'members.json')
    preflight_targets(targets+[index_path], [executable])
    for target, (record, payload) in zip(targets, members):
        write_new(target, payload)
    write_new(index_path, (json.dumps(manifest, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    return manifest

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('executable')
    parser.add_argument('output')
    args = parser.parse_args()
    manifest = unpack(args.executable, args.output)
    print(json.dumps({'members': len(manifest), 'categories': dict(collections.Counter((r['category'] for r in manifest))), 'bytes': sum((r['size'] for r in manifest))}, ensure_ascii=False))
if __name__ == '__main__':
    main()
