# look.py FILE [exe] : plays the steps of FILE and shows after every run the lists and the copy
import os as _os_env; _EXFAT_STRESS_OLD = _os_env.environ.get("EXFAT_STRESS_OLD") or _os_env.sys.exit("set EXFAT_STRESS_OLD first, see Tests/README.md")
exec(open((_EXFAT_STRESS_OLD + '/review2/machine/machine.py')).read().split("if __name__ == '__main__'")[0])
def every(w, o, r):
    print('\n== run %d: %s -> %s   %s' % (len(w.hist) - 1, {k: v for k, v in o.items() if k != 'end'}, r.rc, w.hist[-1][3][:3]))
    for e in ('copied', 'verified'):
        x = r.last(e)
        if x: print('  ', e, {k: v for k, v in x.items() if v and k not in ('event',)})
    for m in r.logs()[-6 if r.rc in (0, 1) else -12:]: print('   log:', m[:260])
    l = Lists(w.log)
    print('   manifest:'); print('     ' + open(w.log + '/copy.manifest.tsv').read().replace('\n', '\n     ')[:2600])
    for p in l.problems: print('   problem:', p)
    for p in l.errors[-8:]: print('   errors:', p)
    for q, i in scan(w.dst, w.blobs).items(): print('   copy: %-50s %s %s %s' % (q, i.k, i.size, (i.sha or i.to or '')[:8]))
    for x in w.bad: print('   !!', x)
j = json.load(open(sys.argv[1])); c = dict(j['conf']); c['name'] = 'k%06d_%d_%d' % (j['seed'], os.getpid(), int(time.time())); 
for k in ('sv', 'dv'): c[k] = c[k].replace('/rv2_machine/mnt/', '/rv2_machine/vol/')
if sys.argv[2:]: c['exe'] = sys.argv[2]; c['T'] = 1 if sys.argv[2] == 'real' else .1
w, done = play(j['steps'], c, every=every); print(w.bs, w.bd)
