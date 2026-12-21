import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
rnd = random.Random(7); W = place('z3', True)
v = Vol(W + '/big.img', size=17660000000000 // 262144 * 262144, cs=262144); T = {}
# a folder at the front, then one file at the front and one far behind (its content lies beyond the cut)
n = v.need(3000000); c1 = v.take(n); c2 = v.take(n, at=2_000_000); d1, d2 = rnd.randbytes(3000000), rnd.randbytes(3000000); v.put(c1, d1); v.put(c2, d2)
v.root(v.folder('DCIM', ent('front.mov', cluster=c1, size=3000000) + ent('behind.mov', cluster=c2, size=3000000))); v.done()
def check(nm):
    j = W + '/' + nm + '.json'; r = go(['check', W + '/big.img', '--json', j]); say(nm, '| rc', r.rc, r.out.strip().split('\n')[0]); rep = json.loads(rd(j)); say('     ', rep['verdict']['points'][:4]); say('      size of the image', os.path.getsize(W + '/big.img'), 'of', rep['volumeBytes'], '| mentions', [k for k in ('unreadFolders', 'unclaimedBytes') if rep[k]])
check('whole')
os.truncate(W + '/big.img', v.at(1_500_000)); check('cut_before_behind.mov')
D = W + '/o'; e = go(['extract', W + '/big.img', D, '--log', W + '/l', '--path', 'DCIM']); say('extract rc', e.rc, e.out.strip().split('\n')[-1], problems(W + '/l', 'extract'))
say('disk use', subprocess.run(['du', '-sh', W], capture_output=True, text=True).stdout.strip())
