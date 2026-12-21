import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
# R39, R40, R41, R52, R56, R58 on sparse images of 16 TiB + 64 GiB
W = place('r39', True); rnd = random.Random(139); CS = 256 << 10
def Big(n, **k): return Vol('%s/%s.img' % (W, n), size=2 ** 44 + (64 << 30), cs=CS, **k)
def chk(n, md=False):
    p = '%s/%s.prog' % (W, n); r = go(['check', '%s/%s.img' % (W, n), '--json', '%s/%s.json' % (W, n), '--md', '%s/%s.md' % (W, n), '--progress', p]); j = json.loads(rd('%s/%s.json' % (W, n)))
    say('   check rc', r.rc, '|', r.out.split('\n')[0]); [say('       ', x) for x in j['verdict']['points'][1:] if '剩余空间' not in x]
    say('    wrapFindings', [(f['dirPath'], f['verdict'], f.get('ownerPath'), f.get('damageOffset'), f.get('damageLength')) for f in j['wrapFindings']][:4], '| macOnly', [(m['path'], m['status'], m['overwrittenBy']) for m in j['macOnly']][:3], len(j['macOnly']), '| skip', len(j['skipForCopy']), '| partly', j['partlyOverwritten'], '| last progress line', lines(p)[-2]); return j
which = sys.argv[1:]
def on(x): return not which or x in which
if on('A'):
    say('== A (R39) a Mac-only file, half of whose clusters belong to another file now'); v = Big('A'); v.free = 400; H = v.line() + 3000; w = v.mac(H); say('   H', H, 'w', w)
    own, new = rnd.randbytes(2 * CS), rnd.randbytes(2 * CS); c = v.take(4); v.put(c, own); v.put(c + 2, new); v.take(1, H); v.take(1, w); v.put(w, ent('interview.mov', cluster=c, size=4 * CS))
    v.root(ent('Shoot', cluster=H, size=CS, folder=True), ent('newer.mov', cluster=c + 2, size=2 * CS), v.file('a.mov', b'a' * 1000)); v.done(); j = chk('A')
    r = go(['extract', W + '/A.img', W + '/outA', '--log', W + '/logA']); say('   extract rc', r.rc, r.out.strip().split('\n')[-1], problems(W + '/logA', 'extract'), [l for l in logtext(W + '/logA', 'extract') if 'interview' in l]); say('   ', manifest(W + '/logA', 'extract')); x = rd(W + '/outA/Shoot/interview.mov'); say('    first half its own', x[:2 * CS] == own, 'second half = newer.mov', x[2 * CS:] == new)
    v1 = go(['verify', W + '/outA', '--log', W + '/logA', '--tag', 'extract']); say('    verify rc', v1.rc, v1.out.strip())
if on('B'):
    for n, k in (('B16', 15), ('B17', 16), ('B18', 17)):
        say('== %s (R40) folder of 20 clusters beyond the line; entries for its cluster no. %d stand inside a video' % (n, k + 1)); v = Big(n); v.free = 400; H = v.line() + 3000; v.take(20, H); t = v.mac(H + k); vid = rnd.randbytes(3 * CS); v.take(3, t - 1); v.put(t - 1, vid); v.put(t, b''.join(ent('m%02d.txt' % i) for i in range(5)))
        v.root(ent('Photos', cluster=H, size=20 * CS, folder=True), ent('wedding.mov', cluster=t - 1, size=3 * CS)); v.done(); j = chk(n)
if on('D'):
    say('== D (R41) entries of files that were deleted again stand inside a video'); v = Big('D'); v.free = 400; H = v.line() + 3000; v.take(1, H); t = v.mac(H); v.take(3, t - 1); vid = bytearray(rnd.randbytes(CS) + bytes(CS) + rnd.randbytes(CS)); v.put(t - 1, bytes(vid)); left = b''.join(ent('photo%02d.jpg' % i, cluster=v.line() + 5000 + i, size=9000, deleted=True) for i in range(10)); v.put(t, left)
    v.root(ent('New folder', cluster=H, size=CS, folder=True), ent('wedding.mov', cluster=t - 1, size=3 * CS)); v.done(); chk('D'); say('    bytes changed inside the video', len(left))
if on('E'):
    say('== E (R52) 450 files with a broken chain'); v = Big('E'); es = b''
    for i in range(450): c = v.take(2); v.fat(c, 0); es += ent('k%03d.mov' % i, cluster=c, size=2 * CS - 5, chain=True)
    v.root(v.folder('DCIM', es)); v.done(); j = chk('E'); say('    md:', [l for l in lines(W + '/E.md') if '簇链' in l], len(j['consistency']['chainProblems']))
if on('F'):
    say('== F (R56) folder beyond the line shows the content of a healthy folder'); v = Big('F'); v.free = 400; es = b''.join(v.file('c%02d.mov' % i, rnd.randbytes(9000)) for i in range(20)); H = v.line() + 3000; t = v.mac(H); v.take(1, t); v.put(t, es); v.take(1, H)
    v.root(ent('Good', cluster=t, size=CS, folder=True), ent('Other', cluster=H, size=CS, folder=True)); v.done(); chk('F')
if on('G'):
    say('== G (R58) healthy disk; one cluster marked bad'); v = Big('G'); v.root(v.file('a.mov', rnd.randbytes(9000))); b = v.take(1); v.fat(b, 0xFFFFFFF7); v.done(); chk('G')
    say('== G2 (R58) healthy; file with 2 clusters more than its size needs'); v = Big('G2'); c = v.take(3); v.put(c, b'x' * 100); v.link(range(c, c + 3)); v.root(ent('a.mov', cluster=c, size=100, chain=True)); v.done(); chk('G2')
say(W)
