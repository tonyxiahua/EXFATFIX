# Are the numbers (st_ino) that the Mac gives on an exFAT disk the same on different days?  Compares two lists of the same disk that earlier work has left
# (inventory, made by a walk; copy manifest, made by the copier).  Reads lists only, touches no disk; prints counts only.
import os as _os_env; _EXFAT_WORK = _os_env.environ.get("EXFAT_WORK") or _os_env.sys.exit("set EXFAT_WORK first, see Tests/README.md")
import sys
L = (_EXFAT_WORK + '/logs/')
def inv(p):
    d = {}
    with open(p, encoding='utf-8', errors='surrogateescape') as f:
        next(f)
        for l in f:
            c = l.rstrip('\n').split('\t')
            if len(c) >= 6 and c[0].lower().startswith('f'): d[c[5].strip('/')] = (c[1], c[2], c[3])
    return d
def man(p):
    d = {}
    with open(p, encoding='utf-8', errors='surrogateescape') as f:
        next(f)
        for l in f:
            c = l.rstrip('\n').split('\t')
            if len(c) >= 8 and c[0] == 'OK': d[c[6].strip('/')] = (c[4], c[1], c[2])
    return d
for name, a, b in (('disk A', 'lacie/inventory_1207.tsv', 'lacie_copy/lacie_copy.manifest.tsv'), ('disk B', 'inventory_pass1.tsv', 'copy_main.manifest.tsv')):
    x, y = inv(L + a), man(L + b); both = [k for k in x if k in y and x[k][1] == y[k][1]]
    nonempty = [k for k in both if x[k][1] not in ('0', '')]
    same = sum(x[k][0] == y[k][0] for k in nonempty)
    print('%s: %d and %d files, in both with the same size and not empty: %d; same number in both lists: %d; another number: %d' % (name, len(x), len(y), len(nonempty), same, len(nonempty) - same))
    import collections
    n = collections.Counter(v[0] for v in y.values() if v[1] != '0'); print('    numbers that two or more non-empty files share in the manifest: %d' % sum(1 for c in n.values() if c > 1))
