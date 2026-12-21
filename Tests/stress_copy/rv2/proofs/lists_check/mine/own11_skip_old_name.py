# failed, then renamed on the source: does --skip OLDNAME settle it once the cure of M1 is in?
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('own11', SCR); s, t, l = d + '/src', d + '/dst', d + '/log'
put(s, 'film/a.mov', b'a' * 5000); put(s, 'film/noopen.mov', b'b' * 5000); put(s, 'noread/in.mov', b'c' * 5000)
os.chmod(s + '/film/noopen.mov', 0); os.chmod(s + '/noread', 0)
r = new(s, t, l); print('1', brief(r)[:110])
os.chmod(s + '/film/noopen.mov', 0o644); os.chmod(s + '/noread', 0o755)
os.rename(s + '/film/noopen.mov', s + '/film/opened.mov'); os.rename(s + '/noread', s + '/read')
r = new(s, t, l); print('2 renamed', brief(r)[:110], [q for q in probs(l) if q[0] != 'same_disk'])
for k in (3, 4): r = new(s, t, l, more=['--skip', 'film/noopen.mov', '--skip', 'noread']); print(k, '--skip the old names', brief(r)[:110], [q for q in probs(l) if q[0] != 'same_disk'])
print('   right:', compare(s, t) == [])
