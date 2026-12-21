# do the numbers of every run add up?  (first run that ended with 0, and the clean second run, against the numbers of a run without any fault)
import collections, json, os, sys
B = '/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/t_cases/sweep/'
def fin(p):
    out = []
    try:
        for l in open(p, errors='replace'):
            if ' FINISHED {' in l or ' FAILED {' in l or ' STOPPED {' in l:
                a = l.index('{'); b = l.rindex('}'); out.append((l[20:a].strip(), json.loads(l[a:b + 1])))
    except OSError: pass
    return out
FILES = {'small': 11, 'big': 12}
for name in sys.argv[1:]:
    recs = [json.loads(l) for l in open(B + name + '.jsonl')]; base = B + name if os.path.isdir(B + name) else '/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad/me_cases/sweep_dst/' + name; c = collections.Counter(); eg = {}; ref = None
    for r in recs:
        f = fin('%s/%05d/log/copy.log' % (base, r['n']))
        if not f: c['no FINISHED line'] += 1; continue
        for k, (w, d) in enumerate(f):
            n = {x: d[x] for x in ('filesCopied', 'filesSkipped', 'filesFailed', 'filesDamaged', 'symlinks', 'dirs')}
            tot = d['filesCopied'] + d['filesSkipped'] + d['filesFailed'] + d['filesDamaged']
            if w == 'FINISHED': key = 'run %d: files %d (copied+skipped+failed+damaged), symlinks %d, bytes of copied files %s' % (min(k + 1, 2), tot, d['symlinks'], d['bytesCopied'] if d['filesSkipped'] == 0 and tot == d['filesCopied'] else '-')
            else: key = w
            c[key] += 1; eg.setdefault(key, (r['n'], r['fx'] or r['out'], r['rc']))
    print(name, len(recs))
    for k, v in c.most_common(14): print('   %5d x %s   e.g. %s' % (v, k, eg.get(k)))
