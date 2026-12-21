# pick_folders.py MANIFEST FLAGS_TSV : of the finished backup, the top folders with their sizes and how many odd things (links, empty files) each has
import sys, collections
man = sys.argv[1]
tot = collections.defaultdict(lambda: collections.Counter())
with open(man, encoding='utf-8', errors='surrogateescape') as f:
    for l in f:
        c = l.rstrip('\n').split('\t')
        if len(c) < 8 or c[0] == 'status': continue
        p = c[6].split('/'); k = '/'.join(p[:2]) if len(p) > 2 else p[0]
        t = tot[k]; t[c[0]] += 1
        try: t['bytes'] += int(c[1])
        except ValueError: pass
        if c[1] == '0': t['empty'] += 1
rows = sorted(tot.items(), key=lambda x: x[1]['bytes'])
print(len(rows), 'folders')
for k, t in rows: print('%9.2f GB' % (t['bytes'] / 1e9), dict(t), k)
