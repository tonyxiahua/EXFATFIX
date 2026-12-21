import os as _os_env; _EXFAT_REPO = _os_env.environ.get("EXFAT_REPO") or _os_env.sys.exit("set EXFAT_REPO first, see Tests/README.md"); _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# v1: the two helpers of "修截断的视频" when the disk with the broken video fails in the middle, or the output disk is full
import json, subprocess
P = (_EXFAT_REPO + '/VideoTools/bin/'); V = sys.argv[1]
W = newdir('v1'); os.makedirs(W + '/in'); os.makedirs(W + '/out'); shutil.copy(V + '/参照.mp4', W + '/in/ref.mp4'); shutil.copy(V + '/断掉的.mp4', W + '/in/broken.mp4')
n = os.path.getsize(W + '/in/broken.mp4'); roots = dict(src=W + '/in', dst=W + '/out', log=W + '/out')
def go(tag, fx):
    o = W + '/out/%s.mp4' % tag; e = env_for(fx, roots=roots, log=W + '/fx_%s.log' % tag) if fx else dict(os.environ)
    r = subprocess.run([P + 'untrunc', '-n', '-dst', o, W + '/in/ref.mp4', W + '/in/broken.mp4'], capture_output=True, env=e); said = r.stdout.decode(errors='replace') + r.stderr.decode(errors='replace')
    c = subprocess.run([P + 'framecheck', o], capture_output=True) if os.path.exists(o) else None
    d = json.loads(c.stdout.decode().strip().split('\n')[-1]) if c and c.stdout else {}
    fired = [l.strip()[:110] for l in open(W + '/fx_%s.log' % tag)] if fx and os.path.exists(W + '/fx_%s.log' % tag) else []
    print('%-22s rc=%s size %s | framecheck ok %s opened %s until %s frames %s' % (tag, r.returncode, os.path.getsize(o) if os.path.exists(o) else None, d.get('ok'), d.get('opened'), d.get('decoded_until'), [s['frames'] for s in d.get('streams', [])]))
    for l in said.replace('\r', '\n').split('\n'):
        if 'rror' in l or 'packets' in l or 'atal' in l: print('        ', l[:200])
    for l in [x for x in fired if 'FIRED' in x][:3]: print('         ', l)
go('healthy', None)
for op in ('pread', 'read'):
    for at in (0.2, 0.5, 0.8): go('%s_%d' % (op, at * 100), 'op=%s,path=/src/broken.mp4,from=%d,to=%d,err=5' % (op, n * at, n))
    go(op + '_short', 'op=%s,path=/src/broken.mp4,from=%d,to=%d,short=0' % (op, n // 2, n))
