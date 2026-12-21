# cmp_out.py NEWDIR OLDDIR... : what is different from the newest older output of the same script (times, numbers of folders and the like left aside)
import sys, os, re, difflib
new, olds = sys.argv[1], sys.argv[2:]
only = None
def norm(s):
    out = []
    for l in s.splitlines():
        l = re.sub(r'/(?:private/tmp|Volumes)/\S*?/(?=[^/\s]*$|[^/\s]*\s)', '…/', l)
        l = re.sub(r'ed_\d+[a-z]?(_more)?', 'ed', l)
        l = re.sub(r'\b\d+(\.\d+)? ?(s|秒|ms|MB/s)\b', 'T', l)
        l = re.sub(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d', 'WHEN', l)
        l = re.sub(r'_(\d\d)\b', '_NN', l)
        # dictionaries printed in any order
        l = re.sub(r"\{([^{}]*)\}", lambda m: '{' + ', '.join(sorted(x.strip() for x in m.group(1).split(', '))) + '}', l)
        out.append(l.rstrip())
    return out
for f in sorted(os.listdir(new)):
    if not f.endswith('.txt'): continue
    a = None
    for o in olds:
        p = os.path.join(o, f)
        if os.path.exists(p): a = p; break
    n = open(os.path.join(new, f), errors='replace').read()
    if not n.strip().splitlines() or not n.strip().splitlines()[-1].startswith('rc'): print('--', f, 'not finished'); continue
    if a is None: print('--', f, 'no older one;', n.strip().splitlines()[-1]); continue
    x, y = norm(open(a, errors='replace').read()), norm(n)
    if x == y: continue
    d = [l for l in difflib.unified_diff(x, y, lineterm='', n=0) if not l.startswith(('---', '+++', '@@'))]
    print('==', f, '(%s)' % os.path.basename(os.path.dirname(a)), len(d), 'lines')
    for l in d[:int(os.environ.get('N', 14))]: print('   ', l[:int(os.environ.get('W', 230))])
