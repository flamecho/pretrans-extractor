"""Read-only adjacent-concatenation and repeated-reading-row diagnostic. Text similarity does not establish native pages."""
import argparse
import glob
import io
import os
import re
import sys

def norm(s, lits):
    for lit in sorted(lits, key=len, reverse=True):
        s = s.replace(lit, '@')
    return re.sub('[\\s\\u3000]', '', s)

def first_dup(t, n):
    seen = set()
    for i in range(len(t) - n + 1):
        g = t[i:i + n]
        if g in seen:
            return g
        seen.add(g)
    return None

def probe(path, lits, n, verbose=False, limit=0):
    lines = [x for x in io.open(path, encoding='utf-8-sig').read().split('\n') if x.strip()]
    hits = []
    for i, x in enumerate(lines, 1):
        if len(x) < n * 2:
            continue
        d = first_dup(norm(x, lits), n)
        if d:
            hits.append((i, d, x))
    print('=== %s  行数 %d  疑似双版 %d' % (os.path.basename(path)[:-4][:44], len(lines), len(hits)))
    if verbose:
        for i, d, x in hits[:limit or len(hits)]:
            print('  L%-6d 重复[%s]\n        %s' % (i, d, x[:110]))
    return (len(lines), hits)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('paths', nargs='+')
    ap.add_argument('--alias', default='', help='已知名字，逗号分隔（替换成占位符后再比）')
    ap.add_argument('--min', type=int, default=10, help='重复片段最小长度')
    ap.add_argument('-v', '--verbose', action='store_true')
    ap.add_argument('--limit', type=int, default=0)
    a = ap.parse_args()
    lits = [x for x in a.alias.split(',') if x]
    paths = []
    for p in a.paths:
        if os.path.exists(p):
            paths.append(p)
        else:
            paths.extend(sorted(glob.glob(p)))
    total = 0
    for p in paths:
        if not p.endswith('.txt'):
            continue
        _, hits = probe(p, lits, a.min, a.verbose, a.limit)
        total += len(hits)
    print('\n合计疑似双版行 %d（%d 部）' % (total, len(paths)))
    return 0
if __name__ == '__main__':
    sys.exit(main())
