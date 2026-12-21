import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
# R11-R14: copy with the report of the check. The source is a folder on the Rescue disk that shows what the Mac shows; the report of the image gets that volume's UUID and the folder's path in front.
rnd = random.Random(111); CS = 256 << 10
def Big(W, n): v = Vol('%s/%s.img' % (W, n), size=2 ** 44 + (64 << 30), cs=CS); v.free = 400; return v
def check(W, n):
    r = go(['check', '%s/%s.img' % (W, n), '--json', '%s/%s.json' % (W, n)]); j = json.loads(rd('%s/%s.json' % (W, n))); say('   check rc', r.rc, '|', j['verdict']['title'], '|', [p for p in j['verdict']['points'] if '剩余空间' not in p]); return j
def prep(j, src, out, T):
    'the report with paths from the top of the volume on which src lies'
    r = go(['copy', src, T + '/probe', '--log', T + '/probelog', '--speed', 'full']); rec = json.loads(rd(T + '/probelog/copy.source.json')); top = rec['folder'] + '/'
    j = json.loads(json.dumps(j)); j['volumeUUID'] = rec['uuid']
    for k in ('skipForCopy', 'partlyOverwritten', 'doubtful'): j[k] = [top + p for p in j[k]]
    for k in ('hidden', 'macOnly'):
        for x in j[k]: x['path'] = top + x['path']
    for x in j.get('wrapFindings', []):
        for q in ('ownerPath', 'directory', 'folder', 'path'):
            if isinstance(x.get(q), str) and x[q] and not x[q].startswith('（'): x[q] = top + x[q]
    json.dump(j, open(out, 'w')); return rec
which = sys.argv[1:]
def on(x): return not which or x in which
if on('11'):
    say('== R11 a long folder whose 2nd cluster lies beyond the line; its place in the Mac view is the folder of another card with the same names')
    W = place('r11', True); T = place('r11'); v = Big(W, 'a'); H = v.line() + 3000; y = v.mac(H)
    one = {'C%04d.MP4' % i: rnd.randbytes(30_000) for i in range(1, 21)}; two = {n: rnd.randbytes(31_000) for n in one}
    v.take(1, y); v.put(y, b''.join(v.file(n, d) for n, d in two.items())); a = v.take(1); v.take(1, H)
    own = b''.join(v.file(n, d) for n, d in one.items()); k = 0
    while len(own) + 96 <= CS: own += ent('E%04d.TXT' % k); k += 1
    own += b'\x05'.ljust(32, b'\0') * ((CS - len(own)) // 32); v.put(a, own); v.link([a, H])
    v.root(ent('Card1', cluster=a, size=2 * CS, folder=True, chain=True), ent('Card2', cluster=y, size=CS, folder=True)); v.done(); j = check(W, 'a')
    say('   skipForCopy', len(j['skipForCopy']), j['skipForCopy'][:2], '| doubtful of Card1/C*:', sum(p.startswith('Card1/C') for p in j['doubtful']))
    src, dst, log = T + '/src', T + '/dst', T + '/log'
    for n in one: wr(src + '/Card1/' + n, one[n]); wr(src + '/Card2/' + n, two[n])
    for i in range(k): wr(src + '/Card1/E%04d.TXT' % i, b'')
    prep(j, src, T + '/report.json', T); r = copy(src, dst, log, extra=['--report', T + '/report.json']); say('   copy --report', brief(r), '| skippedOverwritten', r.copied['skippedOverwritten'])
    say('   clips of Card1 in the copy:', len([f for f in os.listdir(dst + '/Card1') if f.startswith('C')]), 'of 20; of Card2:', len(os.listdir(dst + '/Card2')), '| problems.tsv', [p for p in problems(log) if 'same_disk' not in p], '| result', result(log)['code']); f = verify(dst, log, True); say('   verify --fresh rc', f.rc, f.out.strip())
    say('   errors.tsv about C0001', [l[20:] for l in errors(log) if 'C0001' in l])
    # would extract --copied fetch them afterwards?
    s = json.loads(rd(log + '/copy.source.json')); L = T + '/log_top'; shutil.copytree(log, L); s['folder'] = '.'; s.pop('uuid', None); json.dump(s, open(L + '/copy.source.json', 'w'))
    e = go(['extract', W + '/a.img', T + '/ex', '--log', T + '/exlog', '--copied', L + '/copy.manifest.tsv']); say('   extract --copied afterwards: rc', e.rc, e.out.strip().split('\n')[-1], '| Card1 clips read out right:', sum(os.path.exists(T + '/ex/Card1/' + n) and rd(T + '/ex/Card1/' + n) == one[n] for n in one))
    e = go(['extract', W + '/a.img', T + '/ex2', '--log', T + '/ex2log']); say('   extract without --copied (as the app does): rc', e.rc, e.out.strip().split('\n')[-1], '| Card1 clips read out right:', sum(os.path.exists(T + '/ex2/Card1/' + n) and rd(T + '/ex2/Card1/' + n) == one[n] for n in one))
if on('12'):
    say('== R12 30 files that the Mac cannot see (hidden); copy with that report')
    W = place('r12', True); T = place('r12'); v = Big(W, 'b'); H = v.line() + 3000; v.take(1, H); v.put(H, b''.join(v.file('wed%02d.mov' % i, rnd.randbytes(20_000)) for i in range(30))); v.root(ent('Wedding', cluster=H, size=CS, folder=True), v.file('a.mov', b'a' * 50_000)); v.done(); j = check(W, 'b'); say('   hidden', j['totals']['hiddenFiles'], 'doubtful', len(j['doubtful']))
    src, dst, log = T + '/src', T + '/dst', T + '/log'; wr(src + '/a.mov', b'a' * 50_000); os.makedirs(src + '/Wedding'); prep(j, src, T + '/report.json', T)
    r = copy(src, dst, log, extra=['--report', T + '/report.json']); say('   copy --report', brief(r), [p for p in problems(log) if 'same_disk' not in p], 'result', result(log)); say('   mentions in the log folder:', [f for f in os.listdir(log) if b'wed' in rd(log + '/' + f).lower()] if all(os.path.isfile(log + '/' + f) for f in os.listdir(log)) else os.listdir(log))
    r = go(['copy', src, dst + '_x', '--log', log + '_x', '--speed', 'full', '--report', T + '/report.json']); say('   what a person reads (no JSON):', [l for l in r.out.split('\n') if l][-4:])
if on('13'):
    say('== R13 entries written into a video; copy with that report')
    W = place('r13', True); T = place('r13'); v = Big(W, 'c'); H = v.line() + 3000; t = v.mac(H); v.take(1, H); v.take(3, t - 1); vid = bytearray(rnd.randbytes(3 * CS)); e = b''.join(ent('m%02d.txt' % i) for i in range(5)); vid[CS:CS + len(e)] = e; v.put(t - 1, bytes(vid)); v.root(ent('Photos', cluster=H, size=CS, folder=True), ent('wedding.mov', cluster=t - 1, size=3 * CS)); v.done(); j = check(W, 'c')
    say('   wrapFindings', [(f['verdict'], f['ownerPath'], f['damageOffset'], f['damageLength']) for f in j['wrapFindings']], 'partly', j['partlyOverwritten'])
    src, dst, log = T + '/src', T + '/dst', T + '/log'; wr(src + '/wedding.mov', bytes(vid)); [wr(src + '/Photos/m%02d.txt' % i, b'') for i in range(5)]; prep(j, src, T + '/report.json', T)
    r = copy(src, dst, log, extra=['--report', T + '/report.json']); say('   copy --report', brief(r), [p for p in problems(log) if 'same_disk' not in p]); say('   wedding.mov named in', [f for f in os.listdir(log) if os.path.isfile(log + '/' + f) and b'wedding' in rd(log + '/' + f)])
if on('14'):
    say('== R14 a file the Mac does not show: copy says NOT_SHOWN; then verify')
    T = place('r14'); src, dst, log = T + '/src', T + '/dst', T + '/log'; wr(src + '/Shoot/a.mov', rnd.randbytes(100_000)); r = go(['copy', src, T + '/probe', '--log', T + '/probelog', '--speed', 'full']); rec = json.loads(rd(T + '/probelog/copy.source.json')); top = rec['folder'] + '/'
    W = place('r14', True); v = Big(W, 'h'); v.root(v.file('only.mov', b'x' * 1000)); v.done(); j = check(W, 'h')
    j.update(volumeUUID=rec['uuid'], doubtful=[top + 'Shoot/a.mov', top + 'Shoot/wedding.mov']); json.dump(j, open(T + '/report.json', 'w'))
    r = copy(src, dst, log, extra=['--report', T + '/report.json']); say('   copy --report --verify', brief(r), [p for p in problems(log) if 'same_disk' not in p], result(log)); f = verify(dst, log); say('   verify rc', f.rc, f.out.strip()); f = verify(dst, log, True); say('   verify --fresh rc', f.rc, f.out.strip())
    r = copy(src, dst, log); say('   the next copy without --report', brief(r), [p for p in problems(log) if 'same_disk' not in p], result(log))
    # other ways in which the copy ended with code 1 and verify says 0: empty source / a vanished one
    src2, dst2, log2 = T + '/src2', T + '/dst2', T + '/log2'; os.makedirs(src2); r = copy(src2, dst2, log2); say('   empty source: copy', brief(r), [p for p in problems(log2) if 'same_disk' not in p]); f = verify(dst2, log2); say('   verify rc', f.rc, f.out.strip())
