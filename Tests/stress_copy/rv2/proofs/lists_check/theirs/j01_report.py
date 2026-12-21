# --report: what the check of a disk found, in many shapes
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
only = sys.argv[1:]
d = newdir('j01', SCR)
UUID = '2C47B78B-E961-4309-B6F5-A5439E2683A8'
def tree_(s):
    for n in ('a/good.mov', 'a/over.mov', 'a/part.mov', 'a/hit.mov', 'a/doubt.mov', 'b/twin.mov', 'b/over folder/1.txt', 'b/over folder/2.txt', 'café/é.mov', 'top.txt'): put(s, n, (n * 20).encode(), mtime=1_700_000_000)
def rep(s, **kw):
    top = os.path.realpath(s).lstrip('/') + '/'
    r = dict(formatVersion=1, volumeLabel='TEST', volumeBytes=994_662_584_320, volumeUUID=UUID, createdAt='2026-12-10T10:00:00Z', skipForCopy=[], partlyOverwritten=[], doubtful=[], wrapFindings=[], hidden=[], totals=dict(hiddenFiles=0))
    for k, v in kw.items():
        if v is None: r[k] = None; continue
        if k in ('skipForCopy', 'partlyOverwritten', 'doubtful'): v = [top + x for x in v]
        if k == 'hidden': v = [dict(path=top + x[0], isDirectory=len(x) > 3, size=x[1], modified=x[2]) for x in v]
        if k == 'wrapFindings': v = [dict(dirPath='x', dirView='mac', dirCluster=5, verdict=x[1], macEntryNames=[], ownerPath=top + x[0], **(dict(damageOffset=x[2], damageLength=x[3]) if len(x) > 2 else {})) for x in v]
        r[k] = v
    return {k: v for k, v in r.items() if v is not None}
k = 0
def case(what, report, src_sub='', prep=None, then=True):
    """report: dict, bytes (raw file), or None"""
    global k; k += 1
    if only and not any(o in what for o in only): return
    w = newdir('w%02d' % k, d); s = w + '/src'; tree_(s)
    if prep: prep(s)
    r = report(s) if callable(report) else report
    f = w + '/report.json'
    if r is not None: wr(f, r if isinstance(r, bytes) else json.dumps(r, ensure_ascii=False).encode())
    s2 = s + src_sub
    r1 = new(s2, w + '/dst', w + '/log', more=['--report', f])
    ps = [q for q in probs(w + '/log') if q[0] != 'same_disk']
    miss = [x for x in tree(s2) if x not in tree(w + '/dst')] if os.path.exists(w + '/dst') else 'no copy'
    c = r1.last('copied')
    print('%-40s %s' % (what, brief(r1)[:230]))
    if ps: print('      problems (%d) %s' % (len(ps), [(a, b[:110], ascii(c_)[:60]) for a, b, c_ in ps[:6]]))
    print('      left out %s   skippedOverwritten %s notShown %s' % (miss, c.get('skippedOverwritten'), c.get('notShown')))
    v = check(w + '/dst', w + '/log')
    if 'skipForCopy' in what or what == 'only overwritten ones': print('      log:', [l for l in r1.logs()][:8])
    if then:
        r2 = new(s2, w + '/dst', w + '/log'); p2 = [q for q in probs(w + '/log') if q[0] != 'same_disk']
        print('      verify alone rc %s %s | again without --report rc %s%s' % (v.rc, v.out.strip().split('\n')[-1][:140], r2.rc, '' if p2 == ps else ' OTHER PROBLEMS %s' % p2[:5]))
    return w
OK = 1_700_000_000
case('everything in one', lambda s: rep(s, skipForCopy=['a/over.mov', 'b/over folder'], partlyOverwritten=['a/part.mov'], doubtful=['a/doubt.mov', 'a/doubt gone.mov'],
     wrapFindings=[('a/hit.mov', 'fileOverwritten', 40, 32), ('a/hit.mov', 'fileOverwritten', 400, 64), ('a/good.mov', 'fileUntouched')],
     hidden=[('c/hidden.mov', 999, OK), ('b/twin.mov', 5, OK), ('c', 0, OK, 1)], totals=dict(hiddenFiles=2)))
case('only overwritten ones', lambda s: rep(s, skipForCopy=['a/over.mov', 'b/over folder']))
case('nothing found', lambda s: rep(s))
case('1.2.1: no uuid, no doubtful', lambda s: rep(s, volumeUUID=None, doubtful=None))
case('1.1: no partlyOverwritten either', lambda s: rep(s, volumeUUID=None, doubtful=None, partlyOverwritten=None, hidden=None, totals=None))
case('1.2.2, no uuid, size as here', lambda s: rep(s, volumeUUID=None))
case('another disk', lambda s: rep(s, volumeUUID='11111111-2222-3333-4444-555555555555'))
case('another uuid in small letters', lambda s: rep(s, volumeUUID=UUID.lower()))
case('cut', lambda s: json.dumps(rep(s)).encode()[:300])
case('empty', b''); case('not there', None); case('text', b'hello'); case('a list', b'[]')
case('BOM before it', lambda s: b'\xef\xbb\xbf' + json.dumps(rep(s)).encode())
case('utf-16', lambda s: json.dumps(rep(s)).encode('utf-16'))
case('later version, more keys', lambda s: dict(rep(s, doubtful=['a/doubt gone.mov']), formatVersion=9, more={'x': 1}))
case('hiddenFiles 10^18', lambda s: rep(s, totals=dict(hiddenFiles=10**18)))
case('hiddenFiles Int.max, one listed', lambda s: rep(s, hidden=[('c/hidden.mov', 999, OK)], totals=dict(hiddenFiles=2**63 - 1)))
case('hiddenFiles Int.max and doubtful', lambda s: rep(s, doubtful=['x1', 'x2', 'x3'], totals=dict(hiddenFiles=2**63 - 1)))
case('hiddenFiles -5', lambda s: rep(s, totals=dict(hiddenFiles=-5)))
case('hiddenFiles Int.min', lambda s: rep(s, hidden=[('c/hidden.mov', 999, OK)], totals=dict(hiddenFiles=-2**63)))
case('hidden: size 2^64-1, date 1e300', lambda s: rep(s, hidden=[('c/h.mov', 2**64 - 1, 1e300), ('b/twin.mov', 2**64 - 1, -1e300)], totals=dict(hiddenFiles=2)))
case('damageOffset 2^63', lambda s: rep(s, wrapFindings=[('a/hit.mov', 'fileOverwritten', 2**63, 2**40)]))
case('subfolder as the source', lambda s: rep(s, skipForCopy=['a/over.mov', 'b/over folder'], partlyOverwritten=['a/part.mov'], doubtful=['b/x.mov', 'a/y.mov'], hidden=[('a/hidden.mov', 9, OK), ('b/hidden.mov', 9, OK)], totals=dict(hiddenFiles=2)), src_sub='/a')
case('a path that is the source itself', lambda s: rep(s, skipForCopy=['']), src_sub='')
case('composed/decomposed', lambda s: rep(s, skipForCopy=['café/é.mov']))
case('other case', lambda s: rep(s, skipForCopy=['A/OVER.mov'], doubtful=['A/GOOD.mov']))
case('hidden one has the right size and date', lambda s: rep(s, hidden=[('a/good.mov', len('a/good.mov') * 20, OK), ('a/doubt.mov', len('a/doubt.mov') * 20, OK + 3600)], totals=dict(hiddenFiles=2)))
t0 = time.time(); case('6000 hidden, 5000 listed', lambda s: rep(s, hidden=[('h/%03d/hidden clip %05d.mov' % (i // 100, i), i, OK + i) for i in range(5000)], totals=dict(hiddenFiles=6000))); print('      %.1f s' % (time.time() - t0))
print(d)
