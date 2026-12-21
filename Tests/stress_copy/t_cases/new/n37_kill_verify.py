import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# verify is killed / stopped at random moments again and again: does the last run still name every wrong copy?
R = random.Random(37); bad = 0
for t in range(16):
    W = newdir('n37', SCR + '/new'); src, dst, log = W + '/src', W + '/dst', W + '/log'; sig = (9, 15)[t % 2]
    for i in range(60): put(src, 'Day %d/c%02d.mov' % (i // 20, i), R.randbytes(R.randrange(1000, 60000)))
    r = run(copy_args(src, dst, log, verify=False)); assert r.rc == 0
    F = sorted(tree(dst)); wrong = set(R.sample(F, 5)); gone = set(R.sample(sorted(set(F) - wrong), 2)); short = set(R.sample(sorted(set(F) - wrong - gone), 2))
    for f in wrong: flip(dst + '/' + f, 500)
    for f in gone: os.rename(dst + '/' + f, W + '/' + f.replace('/', '_'))
    for f in short:
        with open(dst + '/' + f, 'r+b') as h: h.truncate(10)
    roots = dict(src=src, dst=dst, log=log); kills = 0
    for k in range(8):
        t0 = time.time(); p = start(['verify', dst, '--log', log, '--progress-json'], env_for('op=pread,root=dst,err=0,delay=20', roots=roots)); time.sleep(R.uniform(0.05, 1.3))
        if p.poll() is None: p.send_signal(sig)
        r = finish(p, t0); kills += r.rc in (-9, 3)
    r = run(['verify', dst, '--log', log, '--progress-json'], env_for(roots=roots)); v = r.last('verified'); V = verified(log); last = {}
    for x in V: last[x[3]] = x[0]
    named = {k for k, s in last.items() if s not in ('OK', 'DAMAGED')}; ok = r.rc == 1 and named == wrong | gone | short and v.get('ok') == 51 and v.get('problems') == 9; bad += not ok
    print('trial %2d signal %2d: %d interruptions; last run rc=%d ok %s mismatch %s size %s missing %s (should be 51, 5, 2, 2); list names exactly the wrong ones: %s%s' % (t, sig, kills, r.rc, v.get('ok'), v.get('mismatch'), v.get('sizeDiff'), v.get('missing'), named == wrong | gone | short, '' if ok else '   <<<<<< ' + W)); sys.stdout.flush()
print('not as they should be:', bad)
