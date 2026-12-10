"""Read-only bounded kana-run locations within a caller-selected resource."""
from pathlib import Path
import sys, re, collections
p = sys.argv[1]
d = Path(p).read_bytes()
print(p, len(d))
n = len(d)
i = 0
runs = []
while i < n - 1:
    b = d[i]
    if 129 <= b <= 159 or 224 <= b <= 239:
        j = i
        while j < n - 1:
            c = d[j]
            if 129 <= c <= 159 or 224 <= c <= 239:
                if 64 <= d[j + 1] <= 252 and d[j + 1] != 127:
                    j += 2
                else:
                    break
            elif 32 <= c <= 126 or 161 <= c <= 223:
                j += 1
            else:
                break
        if j - i >= 10:
            try:
                s = d[i:j].decode('cp932')
                jp = sum((1 for c in s if 'ぁ' <= c <= 'ゟ' or 'ァ' <= c <= 'ヿ' or '一' <= c <= '鿿'))
                if jp >= 6:
                    runs.append((i, jp, s))
            except Exception:
                pass
        i = j if j > i else i + 2
    else:
        i += 1
print('runs', len(runs), 'total jp', sum((r[1] for r in runs)))
runs.sort(key=lambda r: -r[1])
for o, jp, s in runs[:40]:
    print('%08x' % o, jp, repr(s[:70]))
