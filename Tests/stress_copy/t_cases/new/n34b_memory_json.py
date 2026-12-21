import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# the same with --progress-json, the way the app runs it: verify when many files are missing, copy when many files cannot be read
def usage(p): return int([l for l in lines(p) if 'maxfootprint' in l][-1].split('maxfootprint=')[1].split()[0]) / 1e6
W = SCR + '/new/n34_02'; src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=W + '/empty', log=log)
r = run(['verify', W + '/empty', '--log', log, '--progress-json'], env_for(None, None, roots, W + '/mj.log')); print('verify --progress-json of an empty folder, 16000 files: rc=%d %.1f s, %.0f MB' % (r.rc, r.secs, usage(W + '/mj.log')), r.last('verified').get('missing'))
V = newdir('n34b', SCR + '/new'); roots = dict(src=src, dst=V + '/dst', log=V + '/log')
r = run(copy_args(src, V + '/dst', V + '/log'), env_for('op=open,root=src,path=.mov,err=13', None, roots, V + '/c.log')); print('copy, 16000 files cannot be opened (EACCES): rc=%d %.1f s, %.0f MB' % (r.rc, r.secs, usage(V + '/c.log')), r.last('copied').get('filesFailed'))
