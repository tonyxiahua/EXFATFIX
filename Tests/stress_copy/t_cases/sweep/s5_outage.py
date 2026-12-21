import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/sweep/s.py')).read())
# the source disk is pulled at every single call, and comes back
S = world(False); N = 240
V = dict(a='stale=1.5,gone=2,cached=0', b='stale=1.5,gone=2,cached=1', c='stale=0,gone=2', d='stale=0,gone=0.2,olderr=6', e='stale=0.5,gone=1,cached=1,olderr=9')
for k in sys.argv[1:] or sorted(V):
    sweep('out_' + k, S, [(None, 'root=src,nth=%d,%s' % (n, V[k])) for n in range(1, N + 1)], par=48); sys.stdout.flush()
