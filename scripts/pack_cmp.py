"""Read the VividColor GameSystem PACK-footer, UTF16 member-index and bounded LZSS variant. The XML reading view is conditional on the proven native resource grammar."""
from pathlib import Path
from _lib.safeio import safe_destination, preflight_targets, write_new
import argparse
import os
import struct
import sys
PAYLOAD_BASE = 25600
ENTRY_HDR = 10

def decompress(src, out_len=None, limit=None):
    out = bytearray()
    p = 0
    n = len(src) if limit is None else min(limit, len(src))
    target = float('inf') if out_len is None else out_len
    while p < n and len(out) < target:
        b = src[p]
        p += 1
        if b < 128:
            ln = b + 1
            take = min(ln, n - p)
            if out_len is not None:
                take = min(take, out_len - len(out))
            out += src[p:p + take]
            p += ln
            if take < ln:
                break
        else:
            if p >= n:
                break
            v = b << 8 | src[p]
            p += 1
            ln = (v >> 10 & 30) + 2
            dist = (v & 2047) + 1
            st = len(out) - dist
            if st < 0:
                raise ValueError('dist 越界 @src 0x%X（out=%d, dist=%d）' % (p - 2, len(out), dist))
            for k in range(ln):
                out.append(out[st + k])
                if len(out) >= target:
                    break
    return (bytes(out), p)

def parse_index(data):
    if len(data) < 12 or data[-8:-4] != b'PACK':
        raise ValueError('尾部 "PACK" 标记缺失，不是本引擎的 .cmp')
    idx = struct.unpack_from('<I', data, len(data) - 4)[0]
    if not 0 < idx < len(data) - 8:
        raise ValueError('索引偏移越界 0x%X' % idx)
    ireg = data[idx:len(data) - 8]
    declared = struct.unpack_from('<I', ireg, 0)[0]
    raw, _ = decompress(ireg[4:], declared)
    if len(raw) != declared:
        raise ValueError('索引解出 %d != 声明 %d' % (len(raw), declared))
    members = []
    p = 0
    while p + ENTRY_HDR <= len(raw):
        off = struct.unpack_from('<I', raw, p)[0]
        nlen = raw[p + 4]
        p += ENTRY_HDR
        if nlen == 0:
            break
        if p + nlen * 2 > len(raw):
            raise ValueError('名字越界 @0x%X' % p)
        name = raw[p:p + nlen * 2].decode('utf-16le')
        p += nlen * 2
        members.append((off, name))
    return (members, idx, len(ireg))

def member_bytes(data, off, nxt):
    span = nxt - off
    if span <= 0:
        return (b'', 'empty')
    if span > 4:
        raw_len = struct.unpack_from('<I', data, off)[0]
        if 0 < raw_len <= 512 * 1024 * 1024 and span - 4 != raw_len:
            try:
                buf, used = decompress(data[off + 4:nxt], raw_len)
                if len(buf) == raw_len and used == span - 4:
                    return (buf, 'comp')
            except ValueError:
                pass
        elif span - 4 == raw_len:
            return (data[off + 4:nxt], 'raw+hdr')
    return (data[off:nxt], 'raw')

def iter_members(cmp_path):
    data = Path(cmp_path).read_bytes()
    members, idx, ilen = parse_index(data)
    for i, (off, name) in enumerate(members):
        nxt = members[i + 1][0] if i + 1 < len(members) else idx
        buf, kind = member_bytes(data, off, nxt)
        yield (name, buf, kind, off)

def script_lines(cmp_path):
    import xml.etree.ElementTree as ET
    lines = []
    for name, buf, kind, off in iter_members(cmp_path):
        if kind == 'raw' and (not buf.lstrip().startswith(b'<?xml')):
            continue
        try:
            root = ET.fromstring(buf)
        except ET.ParseError:
            continue
        for res in root.iter('RESOURCE'):
            kids = list(res)
            if not kids:
                continue
            if kids[0].text == '0':
                txt = kids[2].text if len(kids) > 2 else ''
                if txt and txt.strip():
                    lines.append(txt.replace('\t', ''))
            else:
                for k in kids:
                    if k.get('type') == 'STR' and k.text and k.text.strip():
                        lines.append(k.text.replace('\t', ''))
    return lines

def main():
    ap = argparse.ArgumentParser(description='VividColor GameSystem *.cmp PACK 工具')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('list', help='列出索引成员')
    p.add_argument('cmp')
    p = sub.add_parser('extract', help='全部成员解包到目录')
    p.add_argument('cmp')
    p.add_argument('-o', '--out', required=True)
    p = sub.add_parser('raw', help='取单个成员到 stdout')
    p.add_argument('cmp')
    p.add_argument('name')
    p = sub.add_parser('text', help='SCRIPT.cmp → 一行一次点击的文本')
    p.add_argument('cmp')
    p.add_argument('-o', '--out', required=True)
    a = ap.parse_args()
    if a.cmd == 'list':
        members, idx, ilen = parse_index(Path(a.cmp).read_bytes())
        data = Path(a.cmp).read_bytes()
        print('%s  索引区 %d B  idx=0x%X  成员 %d' % (os.path.basename(a.cmp), ilen, idx, len(members)))
        for i, (off, name) in enumerate(members):
            nxt = members[i + 1][0] if i + 1 < len(members) else idx
            buf, kind = member_bytes(data, off, nxt)
            print('  [%4d] 0x%08X %-46s %-7s %9d B' % (i, off, name, kind, len(buf)))
    elif a.cmd == 'extract':
        extracted = list(iter_members(a.cmp))
        targets = preflight_targets([safe_destination(a.out, row[0]) for row in extracted], [a.cmp])
        n = 0
        for (name, buf, kind, off), path in zip(extracted, targets):
            write_new(path, buf)
            n += 1
        print('解包 %d 个成员 → %s' % (n, a.out))
    elif a.cmd == 'raw':
        for name, buf, kind, off in iter_members(a.cmp):
            if name.lower() == a.name.lower():
                sys.stdout.buffer.write(buf)
                return 0
        print('未找到成员 %s' % a.name, file=sys.stderr)
        return 1
    elif a.cmd == 'text':
        lines = script_lines(a.cmp)
        preflight_targets([a.out], [a.cmp])
        write_new(a.out, b'\xef\xbb\xbf'+('\n'.join(lines)+'\n').encode('utf-8'))
        print('产出 %d 行 → %s' % (len(lines), a.out))
    return 0
if __name__ == '__main__':
    sys.exit(main())
