"""Read-only bracket/quotation diagnostic for already exported reading text. Findings require source evidence."""
import argparse
import glob
import io
import os
import sys
PAIRS = {'「': '」', '（': '）', '『': '』'}

def scan(s, op, cl):
    stack, pairs, depth_top = ([], [], 0)
    for i, ch in enumerate(s):
        if ch == op:
            if not stack:
                depth_top += 1
            stack.append(i)
        elif ch == cl:
            if stack:
                pairs.append((stack.pop(), i))
    return (pairs, len(stack), depth_top)

def analyse(line):
    pq, uq, tq = scan(line, '「', '」')
    pp, up, tp = scan(line, '（', '）')
    kinds = []
    if uq or line.count('「') != line.count('」'):
        kinds.append('A')
    if up or line.count('（') != line.count('）'):
        kinds.append('B')
    if tq >= 2:
        kinds.append('C')
    if tp >= 2:
        kinds.append('D')
    return kinds

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('paths', nargs='+')
    ap.add_argument('-v', '--verbose', action='store_true')
    ap.add_argument('--limit', type=int, default=8)
    ap.add_argument('--kind', default='')
    a = ap.parse_args()
    paths = []
    for p in a.paths:
        if os.path.exists(p):
            paths.append(p)
        else:
            paths.extend(sorted(glob.glob(p)))
    tot = {'A': 0, 'B': 0, 'C': 0, 'D': 0}
    print('%-40s %5s %5s %5s %5s' % ('作品', 'A失衡「', 'B失衡（', 'C多段「', 'D多段（'))
    for p in paths:
        if not p.endswith('.txt'):
            continue
        L = [x for x in io.open(p, encoding='utf-8-sig').read().split('\n') if x.strip()]
        cnt = {'A': 0, 'B': 0, 'C': 0, 'D': 0}
        samples = []
        for i, x in enumerate(L, 1):
            ks = analyse(x)
            for k in ks:
                cnt[k] += 1
            if ks and a.kind and (a.kind in ks):
                samples.append((i, ks, x))
        for k in cnt:
            tot[k] += cnt[k]
        if any(cnt.values()):
            print('%-40s %5d %5d %5d %5d' % (os.path.basename(p)[:-4][:40], cnt['A'], cnt['B'], cnt['C'], cnt['D']))
        if a.verbose and samples:
            print('  --- 样例（kind=%s）' % a.kind)
            for i, ks, x in samples[:a.limit]:
                print('   L%-6d %s %s' % (i, ''.join(ks), x[:100]))
    print('%-40s %5d %5d %5d %5d' % ('合计', tot['A'], tot['B'], tot['C'], tot['D']))
    return 0
if __name__ == '__main__':
    sys.exit(main())
