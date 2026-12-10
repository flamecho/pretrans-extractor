"""Read RPG Maker Scripts.rxdata through separately installed rubymarshal, then inflate script bodies. Do not execute exported Ruby code."""
import sys, os, zlib
from rubymarshal.reader import load
from _lib.safeio import safe_destination, preflight_targets, write_new

def main():
    src, out = (sys.argv[1], sys.argv[2])
    obj = load(open(src, 'rb'))
    outputs = []
    for row in obj:
        sid, name, code = (row[0], row[1], row[2])
        nm = name.decode('utf-8', 'replace') if isinstance(name, bytes) else str(name)
        try:
            text = zlib.decompress(code).decode('utf-8', 'replace')
        except Exception as e:
            print('ERR', nm, e)
            continue
        outputs.append((safe_destination(out, '%05d_%s.rb' % (sid, nm)), text.encode('utf-8')))
    preflight_targets([path for path, _ in outputs], [src])
    for path, payload in outputs:
        write_new(path, payload)
    print('dumped', len(obj))
if __name__ == '__main__':
    main()
