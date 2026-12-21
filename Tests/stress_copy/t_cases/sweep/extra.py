# after the second (clean) run: is there anything in DEST that does not belong there?  Files of the person: one "(原来就在这里的 1)" each
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import collections, json, os, sys
B = (_EXFAT_STRESS_HOME + '/t_cases/sweep/')
ok = {'Reel/clip2 (原来就在这里的 1).mov', 'notes (原来就在这里的 1).txt', 'Reel/Day 2 (原来就在这里的 1)', 'Reel/link (原来就在这里的 1)', 'other/kept.txt'}
for name in sys.argv[1:]:
    c = collections.Counter(); eg = {}
    recs = {json.loads(l)['n']: json.loads(l) for l in open(B + name + '.jsonl')}
    for d in sorted(os.listdir(B + name)):
        dst = B + name + '/' + d + '/dst'
        for r, ds, fs in os.walk(dst):
            for f in fs:
                rel = os.path.relpath(os.path.join(r, f), dst)
                if ('partial' in rel or '(' in rel) and rel not in ok: c[rel] += 1; eg.setdefault(rel, (d, recs[int(d)]['fx'] or recs[int(d)]['out'], recs[int(d)]['rc']))
    print(name, dict(recs=len(recs)), 'extra files:', sum(c.values()))
    for k, v in c.most_common(12): print('   %4d x %s   e.g. %s' % (v, k, eg[k]))
