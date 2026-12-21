# cmp_norm.py NEW OLD… : like cmp_out.py, but counts of the check that depend on the moment are left out
import os, re, sys, difflib
new, olds = sys.argv[1], sys.argv[2:]
def norm(t):
    t = re.sub(r', alreadyVerified \d+|alreadyVerified \d+, |alreadyVerified \d+|, filesTotal \d+|filesTotal \d+', '', t)
    t = re.sub(r'\d\d:\d\d:\d\d|\d{4}-\d\d-\d\d', 'T', t); t = re.sub(r'\b\d+(\.\d+)? ?(s|ms|MB/s)\b', 'N s', t)
    t = re.sub(r'(me_rv2|proofs)/[\w/]+?_\d\d\b', 'DIR', t); t = re.sub(r'\b[a-z]+\d+[a-z]?_\d\d\b', 'DIR', t); t = re.sub(r'/dev/disk\d+(s\d+)?', 'DISK', t)
    t = re.sub(r'\b\d{9,}\b', 'BIG', t); t = re.sub(r'\b[0-9a-f]{12,}\b', 'HEX', t); t = re.sub(r'pid \d+', 'pid', t)
    return t.split('\n')
n = 0
for f in sorted(os.listdir(new)):
    if not f.endswith('.txt'): continue
    a = norm(open(os.path.join(new, f), encoding='utf-8', errors='replace').read()); best = None
    for o in olds:
        p = os.path.join(o, f)
        if not os.path.exists(p): continue
        b = norm(open(p, encoding='utf-8', errors='replace').read())
        d = [l for l in difflib.unified_diff(b, a, lineterm='', n=0) if l[:1] in '+-' and l[:3] not in ('+++', '---')]
        if best is None or len(d) < len(best[0]): best = (d, o)
    if best is None: print('== only new:', f); continue
    if best[0]:
        n += 1; print('==', f, '(%s)' % os.path.basename(best[1]), len(best[0]), 'lines')
        for l in best[0][:int(os.environ.get('N', 6))]: print('    ' + l[:int(os.environ.get('W', 200))])
print(n, 'files differ')
