import sys, re, os
a, b, n, w = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
def norm(p):
    out = []
    for l in open(p, encoding='utf-8', errors='replace'):
        l = l.rstrip('\n')
        l = re.sub(r'py_py\w+', 'py_X', l); l = re.sub(r'/private/tmp\S*?scratchpad', 'S', l); l = re.sub(r'ft on device|t on device|left on device', 'ft on device', l)
        l = re.sub(r'n\d+\w*_\d+', 'nN', l); l = re.sub(r'\d+\.\d+ FIRED', 'FIRED', l); l = re.sub(r'\d+(\.\d+)? s\b', 'T s', l); l = re.sub(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d', 'WHEN', l)
        l = re.sub(r"'(uuid|bytes|when|ino)': '?[\w-]+'?", r"'\1': X", l); l = re.sub(r'\b1[67]\d{8}(\.\d+)?', 'DATE', l); l = re.sub(r'\b\d{7,}\b', 'BIG', l); l = re.sub(r'[0-9a-f]{12,}', 'HEX', l); l = re.sub(r'call \d+', 'call K', l)
        l = re.sub(r"stderr='.{0,60}?(FATAL|WARN)", r"stderr='\1", l)
        out.append(l)
    return out
fa = {f for f in os.listdir(a) if f.endswith('.out')}; fb = {f for f in os.listdir(b) if f.endswith('.out')}
print(len(fa & fb), 'in both', 'only old', sorted(fa - fb), 'only new', sorted(fb - fa))
for f in sorted(fa & fb):
    x, y = norm(a + '/' + f), norm(b + '/' + f)
    p = [l for l in x if l not in set(y)]; q = [l for l in y if l not in set(x)]
    if p or q:
        print('####', f, len(p), len(q))
        for l in p[:n]: print('  -', l[:w])
        for l in q[:n]: print('  +', l[:w])
