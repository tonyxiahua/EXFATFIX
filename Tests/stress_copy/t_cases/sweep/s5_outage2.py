import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/sweep/s.py')).read())
# pulled twice in a row: the second time soon after the disk was back
S = world(False); N = 240; jobs = []
for n in range(1, N + 1, 1):
    for m in (25, 32, 45): jobs.append((None, 'root=src,nth=%d,stale=0,gone=1;root=src,nth=%d,stale=1.5,gone=1,cached=0' % (n, n + m)))
sweep('out_twice', S, jobs, par=48); sys.stdout.flush()
# a bad moment (one EIO) just before the disk goes: the 3 s of patience are used up then
jobs = [('op=lstat,path=/a.txt,err=5,count=1', 'root=src,nth=%d,stale=1.5,gone=1,cached=0' % n) for n in range(60, N + 1)]
sweep('out_after_eio', S, jobs, par=48)
