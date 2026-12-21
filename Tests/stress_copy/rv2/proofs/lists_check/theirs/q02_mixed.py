# 1.2.1 was killed in a large file, the file was replaced on the source, 1.2.1 went on (it mixes both without noticing); then 1.2.2 goes on
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('q02', BASE)
A = os.urandom(MB) * 72; B = os.urandom(MB) * 72
for what in ('newer date', 'same size and date'):
    for logs in ('whole', 'without copy.log'):
        w = newdir('w', d); s, t, l = w + '/src', w + '/dst', w + '/log'; put(s, 'big.mov', A); put(s, 'small.txt', b'x')
        e = env_for('op=pread,path=/src/big.mov,skip=8,count=1,sig=9', None, dict(src=s, dst=t, log=l)); r1 = run(copy_args(s, t, l, verify=False), env=e, exe=OLD)
        h = [(x, os.path.getsize(t + '/' + x) // MB) for x in tree(t) if 'partial' in x]
        put(s, 'big.mov', B, mtime=1_700_500_000 if what == 'newer date' else 1_700_000_000)
        r2 = old(s, t, l); state = 'right' if get(t + '/big.mov') == B else 'A MIX OF BOTH'
        if logs != 'whole': os.rename(l + '/copy.log', w + '/copy.log.away')
        r = new(s, t, l); ok = 'right' if get(t + '/big.mov') == B else 'STILL WRONG'
        print('%-20s log %-18s killed with %s; 1.2.1 again rc %s: %s %s' % (what, logs, h, r2.rc, state, [m[:80] for m in r2.logs() if 'resuming' in m]))
        print('       then 1.2.2: %s  -> %s %s' % (brief(r)[:170], ok, [(a, b[:80], c) for a, b, c in probs(l) if a != 'same_disk']), flush=True)
print(d)
