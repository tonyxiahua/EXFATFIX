import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
rnd = random.Random(8); W = place('z4', True)
v = Vol(W + '/a.img', size=64 << 20, cs=32768); v.free = 700
w = v.folder('Wedding', b''.join(v.file('v%d.mov' % i, rnd.randbytes(50000)) for i in range(5))); off = v.at(v.last); v.root(w, v.file('a.mov', rnd.randbytes(1000))); v.done()
for nm, inj in (('healthy', None), ('folder Wedding unreadable (EIO)', 'pread|p=/a.img|a=%d|b=%d|err=5' % (off, off + 32768))):
    j = W + '/r%d.json' % bool(inj); r = go(['check', W + '/a.img', '--json', j], inj); rep = json.loads(rd(j)); say(nm, '| rc', r.rc, r.out.strip().split('\n')[0], rep['verdict']['actions'], '| unreadFolders', rep['unreadFolders'], 'files', rep['totals']['files'])
