# two disks of the same name into the same folder, as the app does it: JobPlace chooses the places, then the copier runs there
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
import re
PROBE = os.environ['PROBE']
d = newdir('own9', SCR); folder = d + '/Backup'; os.makedirs(folder); s1, s2 = d + '/one/LaCie', d + '/two/LaCie'
for s, x in ((s1, b'1'), (s2, b'2')):
    for i in range(6): put(s, 'clips %s/%d.mov' % (x.decode(), i), x * (3000 + i), mtime=1_700_000_000 + i)
    put(s, 'notes.txt', b'notes of disk ' + x, mtime=1_700_000_000 + int(x) * 1000)
def place(s):
    o = subprocess.run([PROBE, folder, 'LaCie', s], stdout=subprocess.PIPE, cwd='/', env=PLAIN).stdout.decode().splitlines()[0]
    m = re.match(r'files=(.*) log=(.*) goesOn', o); return folder + '/' + m.group(1), folder + '/' + m.group(2), o
t, l, o = place(s1); r = old(s1, t, l); print('disk one with 1.2.1:', o, '| rc', r.rc)
t, l, o = place(s2); r = new(s2, t, l); print('disk two with 1.2.2:', o, '\n    ', brief(r)[:140], truth(s2, t, l, r))
t, l, o = place(s1); r = new(s1, t, l); print('disk one again, 1.2.2:', o, '\n    ', brief(r)[:140], truth(s1, t, l, r))
for x in sorted(os.listdir(folder)): print('    ', x, tree(folder + '/' + x)[:12] if '记录' not in x else '')
