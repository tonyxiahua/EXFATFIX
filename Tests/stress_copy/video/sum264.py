import sys, re
from collections import Counter
cur = None; rows = []
for l in open(sys.argv[1]):
    if l.startswith('== '): cur = [l.split()[1], re.search(r'\d+ video (\S+ \S+ ?\S*)', l).group(1) if 'video' in l else '', None, None]; rows.append(cur)
    elif cur and l.strip().startswith(('old', 'new')):
        m = re.search(r'gave up at ([0-9.e+-]+)%', l); v = re.search(r'video (\d+) of (\d+) right, (\d+) wrong', l); a = re.search(r'audio (?:bytes )?(\d+) of (\d+)', l)
        cur[2 if l.strip().startswith('old') else 3] = (float(m.group(1)) if m and m.group(1) != '-' else 100., tuple(map(int, v.groups())) if v else None, tuple(map(int, a.groups())) if a else None)
kinds = Counter(); lists = {}
for n, c, o, w in rows:
    if not o or not w or not o[1] or not w[1]: k = 'incomplete'
    else:
        fo, fw = o[1][0] / max(1, o[1][1]), w[1][0] / max(1, w[1][1])
        k = 'same' if o == w else 'better' if (fw, -w[1][2]) > (fo, -o[1][2]) else 'WORSE' if (fw, -w[1][2]) < (fo, -o[1][2]) else 'same pictures, other sound'
        if k == 'same': k += ': all found' if fw > .97 else ': part' if fw > .02 else ': nothing found'
    kinds[k] += 1; lists.setdefault(k, []).append((n, c, o, w))
print(len(rows), dict(kinds))
for k in lists:
    if k.startswith('same: '): continue
    print('--', k)
    for x in lists[k]: print('   ', x)
