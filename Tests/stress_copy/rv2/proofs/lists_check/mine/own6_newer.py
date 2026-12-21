# does an ordinary newer version still take the place of the older copy?  (edited in place; saved by way of a temporary file; a chain of versions)
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('own6', SCR)
def newest(p, b):                                        # as an editor writes: in place, the creation date stays
    with open(p, 'r+b') as f: f.write(b); f.truncate()
for how in ('in place', 'safe save', 'renamed chain'):
    w = newdir('w', d); s, t, l = w + '/src', w + '/dst', w + '/log'; os.makedirs(s)
    for n in 'abcdef':
        with open(s + '/%s.drp' % n, 'wb') as f: f.write((n.encode() + b' version 1 ') * 400)
    r = new(s, t, l); time.sleep(1.1)
    if how == 'in place': newest(s + '/c.drp', b'c version 2 ' * 500)
    if how == 'safe save':                               # exchange keeps the creation date, the number is a new one
        with open(s + '/tmp', 'wb') as f: f.write(b'c version 2 ' * 500)
        b = os.stat(s + '/c.drp').st_birthtime; os.rename(s + '/tmp', s + '/c.drp')
        subprocess.run(['/usr/bin/SetFile', '-d', time.strftime('%m/%d/%Y %H:%M:%S', time.localtime(b)), s + '/c.drp'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if how == 'renamed chain':                           # the person keeps versions: c -> c old, a copy of it is worked on as c
        os.rename(s + '/c.drp', s + '/c old.drp')
        with open(s + '/c.drp', 'wb') as f: f.write(b'c version 2 ' * 500)
    r = new(s, t, l)
    print('%-14s %s  aside: %s  right: %s' % (how, brief(r)[:110], [x for x in tree(t) if '旧的' in x], compare(s, t) == []))
