# a good copy from run 1; in run 2 the file is newer on the source, but cannot be read; from run 3 on it is left out (--skip).  Is the good copy still checked?
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('own5', SCR); s, t, l = d + '/src', d + '/dst', d + '/log'
put(s, 'a.mov', b'a' * 5000); put(s, 'work.mov', b'first version ' * 500, mtime=1_700_000_000)
r = new(s, t, l); print('1', brief(r)[:110])
put(s, 'work.mov', b'second version ' * 600, mtime=1_700_100_000); os.chmod(s + '/work.mov', 0)
r = new(s, t, l); print('2', brief(r)[:130], [q for q in probs(l) if q[0] != 'same_disk'])
for k in (3, 4):
    r = new(s, t, l, more=['--skip', 'work.mov']); print(k, brief(r)[:130], [q for q in probs(l) if q[0] != 'same_disk'])
flip(t + '/work.mov', 100); v = check(t, l, more=['--fresh']); print('   a wrong byte in that older copy; a fresh check says rc', v.rc, v.out.strip().splitlines()[-1][:140])
