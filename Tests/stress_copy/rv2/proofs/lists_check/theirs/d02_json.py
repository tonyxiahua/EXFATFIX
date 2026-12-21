# source/place/result/check/verified/state files missing, empty, cut, from another copy, from a later version.  Copy goes on; also verify alone before that.
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
only = sys.argv[1:]
d = newdir('d02', SCR)
src = d + '/src'
small_tree(src, n=8)
src2 = d + '/src2'; small_tree(src2, n=5, seed=9)
uuid = json.loads(run(['list', '--json'], env=PLAIN).out or '[]')
dst0, log0 = d + '/dst', d + '/log'
r = new(src, dst0, log0); assert r.rc == 0
r = new(src2, d + '/dstB', d + '/logB'); assert r.rc == 0
def edit(f):
    def g(p):
        j = json.loads(get(p)); f(j); wr(p, json.dumps(j).encode())
    return g
W = {
 'missing': lambda p: os.rename(p, p + '.away'),
 'empty': lambda p: wr(p, b''),
 'cut': lambda p: wr(p, get(p)[:len(get(p)) // 2]),
 'zeros': lambda p: wr(p, b'\0' * len(get(p))),
 'of another copy': lambda p: wr(p, get(d + '/logB/' + os.path.basename(p))),
 'later version': edit(lambda j: j.update({'newKey': {'a': 1}, 'version': 3})),
 'a folder': lambda p: (os.rename(p, p + '.away'), os.mkdir(p)),
 'no permission': lambda p: os.chmod(p, 0),
}
files = ['copy.source.json', 'copy.place.json', 'copy.result.json', 'copy.problems.tsv', 'copy.errors.tsv', 'copy.log', 'copy.progress.json', 'copy_verify.verified.tsv', 'copy_verify.place.json', 'copy_verify.state.json', 'copy.manifest.tsv']
for f in files:
    for what, m in W.items():
        if only and not any(o in f + ' ' + what for o in only): continue
        if what == 'later version' and not f.endswith('.json') or what == 'a folder' and f.endswith('.tsv'): continue
        k = (f + '_' + what).replace(' ', '_')
        dst, log = d + '/dst__' + k, d + '/log__' + k
        cp(dst0, dst); cp(log0, log)
        m(log + '/' + f)
        had = contents(dst)
        v = check(dst, log)
        r = new(src, dst, log)
        t = truth(src, dst, log, r)
        ex, now = extra(src, dst), contents(dst)
        lost = [x for h, x in had.items() if h not in now]
        print('== %-26s %-16s verify alone rc %s | %s' % (f, what, v.rc, brief(r)))
        if v.rc == 2 or (v.rc == 1 and f not in ('copy.result.json', 'copy.manifest.tsv')): print('     verify said:', (v.out.strip() + ' ' + v.err.strip())[-260:])
        if t: print('     COMPLAINT', str(t)[:600])
        if ex: print('     EXTRA', ex[:4])
        if lost: print('     LOST', lost[:4])
        ps = [q for q in probs(log, cap=400) if q[0] != 'same_disk'] if f != 'copy.problems.tsv' or what != 'no permission' else []
        if ps: print('     problems', ps[:4])
        r2 = new(src, dst, log)
        if r2.rc or r2.last('copied').get('filesCopied'): print('     again:', brief(r2))
print(d)
