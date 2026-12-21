# The same numbers against the first cluster that a walk over the raw disk found (made by earlier work): reads lists only, prints counts only.
import os as _os_env; _EXFAT_WORK = _os_env.environ.get("EXFAT_WORK") or _os_env.sys.exit("set EXFAT_WORK first, see Tests/README.md")
import collections
L = (_EXFAT_WORK + '/logs/')
m = {}
with open(L + 'lacie_copy/lacie_copy.manifest.tsv', encoding='utf-8', errors='surrogateescape') as f:
    next(f)
    for l in f:
        c = l.rstrip('\n').split('\t')
        if len(c) >= 8 and c[0] == 'OK' and c[1] != '0': m[c[6].strip('/')] = (int(c[4]), c[1])
for w in ('dualwalk_1208', 'dualwalk_final_1211'):
    diff = collections.Counter(); n = 0
    with open(L + 'lacie/%s/dualwalk.tsv' % w, encoding='utf-8', errors='surrogateescape') as f:
        next(f)
        for l in f:
            c = l.rstrip('\n').split('\t')
            if len(c) >= 12 and c[1] == 'f' and c[11].strip('/') in m and m[c[11].strip('/')][1] == c[3]: n += 1; diff[m[c[11].strip('/')][0] - int(c[2])] += 1
    print('%s: %d files in both; number minus first cluster: %s' % (w, n, diff.most_common(3)))
