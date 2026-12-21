# --tag, one log folder for two copies, two disks of the same name after 1.2.1, lists of another copy, place.json missing
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('l01', SCR)
def say(t, s, dst, log, r, tag='copy'):
    tr = truth(s, dst, log, r, tag=tag); ex = extra(s, dst)
    print('%-66s %s' % (t, brief(r)[:260]))
    if tr: print('       COMPLAINT', str(tr)[:400])
    if ex: print('       EXTRA', [ascii(x) for x in ex[:6]])
    ps = [q for q in probs(log, tag) if q[0] != 'same_disk']
    if ps: print('       problems', [(a, b[:90], c) for a, b, c in ps[:5]])
s1, s2 = d + '/disk1/src', d + '/disk2/src'
for s, x in ((s1, b'one'), (s2, b'two')):
    put(s, 'same/same.mov', b'the same in both' * 100); put(s, 'DCIM/IMG_0001.JPG', x * 1000, mtime=1_700_000_000 + (x == b'two') * 500); put(s, 'DCIM/IMG_0002.JPG', x * 1000, mtime=1_700_000_100)
    put(s, 'only %s.txt' % x.decode(), x); put(s, 'bad.mov', x * 50)
# two sources into one place: the first with 1.2.1 (no source.json), the second with 1.2.2
w = newdir('w_two', d); t, l = w + '/dst', w + '/log'
os.chmod(s1 + '/bad.mov', 0); r = old(s1, t, l); print('1.2.1 first source: rc', r.rc); os.chmod(s1 + '/bad.mov', 0o644)
before = contents(t)
r = new(s2, t, l); say('second source with the place and the lists of the first (1.2.1)', s2, t, l, r)
print('       of the first one lost:', [v for k, v in before.items() if k not in contents(t)])
v = check(t, l); print('       verify alone rc', v.rc, v.out.strip().split('\n')[-1][:150])
r = new(s1, t, l); say('now the first source again there', s1, t, l, r)
# the same with a later version's lists: must be refused
w = newdir('w_two22', d); t, l = w + '/dst', w + '/log'
r = new(s1, t, l); print('1.2.2 first source: rc', r.rc)
r = new(s2, t, l); print('second source, same log:', brief(r)[:250])
r = new(s2, t, w + '/log2'); say('second source, same place, other log', s2, t, w + '/log2', r)
v = check(t, l); print('       verify alone with the first lists rc', v.rc, v.out.strip().split('\n')[-1][:200])
r = new(s1, t, l); say('the first source again', s1, t, l, r)
# other tag
w = newdir('w_tag', d); t, l = w + '/dst', w + '/log'
r = new(s1, t, l); r = new(s1, t, l, more=['--tag', 'zwei']); say('another --tag, same place', s1, t, l, r, tag='zwei')
r = new(s1, w + '/dst2', l, more=['--tag', 'drei']); say('another --tag, other place', s1, w + '/dst2', l, r, tag='drei')
r = new(s2, w + '/dst3', l, more=['--tag', 'vier']); say('another --tag, other source, other place', s2, w + '/dst3', l, r, tag='vier')
v = check(t, l, more=['--tag', 'vier']); print('   verify with the tag of another place: rc', v.rc, v.out.strip().split('\n')[-1][:160])
v = check(t, l, more=['--tag', 'fuenf']); print('   verify with a tag that is not there: rc', v.rc, (v.out + v.err).strip().split('\n')[-1][:160])
r = new(s1, t, l, more=['--tag', 'copy_verify']); say('--tag copy_verify', s1, t, l, r, tag='copy_verify')
v = check(t, l); print('   verify of the first one: rc', v.rc, v.out.strip().split('\n')[-1][:160])
# the same source, the same log folder, two places one after the other; then back
w = newdir('w_places', d); l = w + '/log'
r = new(s1, w + '/A', l); r = new(s1, w + '/B', l); say('same lists, new place B', s1, w + '/B', l, r)
v = check(w + '/A', l); print('   verify A rc', v.rc, v.out.strip().split('\n')[-1][:160])
v = check(w + '/B', l); print('   verify B rc', v.rc, v.out.strip().split('\n')[-1][:160])
flip(w + '/A/DCIM/IMG_0001.JPG', 10)
v = check(w + '/A', l); print('   verify A with a wrong byte rc', v.rc, v.out.strip().split('\n')[-1][:160])
r = new(s1, w + '/A', l); say('back to A, which has a wrong byte', s1, w + '/A', l, r)
r = new(s1, w + '/A', l); say('   again', s1, w + '/A', l, r)
# place.json away: lists of B used with C, that has files of the same size and date and other content
w = newdir('w_noplace', d); l = w + '/log'
r = new(s1, w + '/A', l); cp(w + '/A', w + '/C'); flip(w + '/C/DCIM/IMG_0001.JPG', 10)
for f in ('copy.place.json', 'copy_verify.place.json'):
    if os.path.exists(l + '/' + f): os.rename(l + '/' + f, w + '/' + f)
r = new(s1, w + '/C', l, verify=False); say('place.json is missing, copy C has a wrong byte (no verify)', s1, w + '/C', l, r)
v = check(w + '/C', l); print('   verify C rc', v.rc, v.out.strip().split('\n')[-1][:160])
# at the same time
w = newdir('w_same', d); big = d + '/big'; put(big, 'x.bin', os.urandom(6 * MB)); 
for i in range(300): put(big, 'f%03d' % i, b'x' * 100)
a = start(copy_args(big, w + '/A', w + '/log'), env=PLAIN); time.sleep(0.15); b = run(copy_args(big, w + '/B', w + '/log'), env=PLAIN); c = run(copy_args(big, w + '/A', w + '/log2'), env=PLAIN); ra = finish(a, time.time())
print('two at once: first', brief(ra)[:120], '\n   same log:', brief(b)[:200], '\n   same place:', brief(c)[:200])
print(d)
