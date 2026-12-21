# version 1.2.1 stopped in good order (as its Stop button does) inside a 40 MB file: does its log name the half file?
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('own4', BASE); s, t, l = d + '/src', d + '/dst', d + '/log'
put(s, 'big.mov', os.urandom(MB) * 40); put(s, 'small.txt', b'x')
e = env_for('op=pread,path=/src/big.mov,skip=3,count=1,sig=2', None, dict(src=s, dst=t, log=l))
r = run(copy_args(s, t, l, verify=False), env=e, exe=OLD); print('1.2.1 stopped: rc', r.rc, [x for x in tree(t)])
print('   its log:', [x for x in get(l + '/copy.log').decode().splitlines() if 'big.mov' in x])
os.rename(s + '/big.mov', d + '/big.away')
r = new(s, t, l); print('gone on the source, 1.2.2:', brief(r)[:120], [q for q in probs(l) if q[0] != 'same_disk'], [x for x in tree(t)])
print(d)
