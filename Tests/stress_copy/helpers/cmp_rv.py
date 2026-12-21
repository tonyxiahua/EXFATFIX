# cmp_rv.py NEWDIR OLDDIR... : like cmp_out.py, for outputs without a last line "rc"
import sys, os, re, difflib
new, olds = sys.argv[1], sys.argv[2:]
def norm(s):
    out = []
    for l in s.splitlines():
        l = re.sub(r'/(?:private/tmp|Volumes)/\S*?/(?=[^/\s]*$|[^/\s]*\s)', '…/', l)
        l = re.sub(r'\b(ed|mg)_\d+[a-z]?(_more)?', 'ed', l)
        l = re.sub(r'\b\d+(\.\d+)? ?(s|秒|ms|MB/s)\b', 'T', l)
        l = re.sub(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d', 'WHEN', l)
        l = re.sub(r'_(\d\d+)\b', '_NN', l)
        l = re.sub(r"\{([^{}]*)\}", lambda m: '{' + ', '.join(sorted(x.strip() for x in m.group(1).split(', '))) + '}', l)
        out.append(l.rstrip())
    return out
for f in sorted(os.listdir(new)):
    if not f.endswith('.txt'): continue
    a = next((os.path.join(o, f) for o in olds if os.path.exists(os.path.join(o, f))), None)
    n = open(os.path.join(new, f), errors='replace').read()
    if a is None: print('--', f, 'no older one'); continue
    x, y = norm(open(a, errors='replace').read()), norm(n)
    if x == y: print('same', f, len(y)); continue
    d = [l for l in difflib.unified_diff(x, y, lineterm='', n=0) if not l.startswith(('---', '+++', '@@'))]
    print('==', f, '(%s)' % os.path.basename(os.path.dirname(a)), len(x), '->', len(y), 'lines;', len(d), 'different')
    for l in d[:int(os.environ.get('N', 14))]: print('   ', l[:int(os.environ.get('W', 230))])
