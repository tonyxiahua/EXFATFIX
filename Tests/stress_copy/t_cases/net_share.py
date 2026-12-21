# The copy goes to a network share, or comes from one: its size is another one at every look, there is no UUID, and macOS names it in different ways
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md"); _EXFAT_STRESS_OLD = _os_env.environ.get("EXFAT_STRESS_OLD") or _os_env.sys.exit("set EXFAT_STRESS_OLD first, see Tests/README.md")
import hashlib, json, os, random, subprocess, sys, time
exec(open((_EXFAT_STRESS_OLD + '/audit2/review/tests/h.py')).read())
LIB = (_EXFAT_STRESS_HOME + '/fault/libfault3.dylib'); rnd = random.Random(7); bad = []
def go(args, net, rules='', frm=None):
    e = dict(os.environ, DYLD_INSERT_LIBRARIES=LIB, NETSHARE=net, FAULTS=rules, NOUUID='1')
    if frm: e['NETFROM'] = frm
    p = subprocess.run([EXE] + args, env=e, capture_output=True, text=True, timeout=200); ev = [json.loads(l) for l in p.stdout.split('\n') if l.startswith('{')]
    return p.returncode, {x['event']: x for x in ev}, [x['message'] for x in ev if x['event'] == 'log'] + [p.stderr.strip()[-200:]]
def check(what, ok, more=''): print(('ok    ' if ok else 'WRONG ') + what, '' if ok else more); ok or bad.append(what)
for side in ('dst', 'src'):
    W = fresh('net_' + side); src, dst, log = W + '/src', W + '/dst', W + '/log'; put(src, 'DCIM/big.mov', rnd.randbytes(60_000_000))
    for i in range(40): put(src, 'A/f%02d.dat' % i, rnd.randbytes(50_000))
    C = ['copy', src, dst, '--log', log, '--speed', 'full', '--verify', '--progress-json']; V = ['verify', dst, '--log', log, '--progress-json']; N = '/' + side
    rc, e, m = go(C, N, 'op=pread,path=/src/A,delay=30,err=0'); check(side + ': first copy', rc == 0 and e['verified']['ok'] == 41 and e['copied']['outages'] == 0, (rc, e.get('copied'), m))
    for f in os.listdir(log):
        if f.endswith('.json') and ' me' in open(log + '/' + f).read().replace('//me@', ' me'): check(side + ': no person in ' + f, False)
    rc, e, m = go(C, N); check(side + ': again: everything is there already', rc == 0 and e['copied']['filesCopied'] == 0 and e['copied']['filesSkipped'] == 41, (rc, e.get('copied'), m))
    time.sleep(2.2); rc, e, m = go(V, N); rc, e, m = go(V, N); check(side + ': verify', rc == 0 and e['verified']['ok'] == 41 and not any('another place' in x for x in m), (rc, e.get('verified'), m))
    rc, e, m = go(C, N, frm='//other@nas.local/Share'); check(side + ': the same share found in another way', rc == 0 and e['copied']['filesSkipped'] == 41 and not any('another place' in x for x in m), (rc, e.get('copied'), m))
    rc, e, m = go(C, N, frm='//me@Nas2._smb._tcp.local/Share')
    if side == 'src': check('src: another server is another source', rc == 2 and 'copied' not in e, (rc, m))
    else: check('dst: another server is another place: compared first, nothing copied', rc == 0 and e['copied']['filesSkipped'] == 41 and any('another place' in x for x in m), (rc, e.get('copied'), m))
    # stopped in the large file, then on
    W2 = fresh('net2_' + side); p = subprocess.Popen([EXE, 'copy', src, W2 + '/dst', '--log', W2 + '/log', '--speed', 'full', '--progress-json'], env=dict(os.environ, DYLD_INSERT_LIBRARIES=LIB, NETSHARE='/dst' if side == 'dst' else W + '/src', NOUUID='1', FAULTS='op=pread,path=/src/DCIM,delay=300,err=0'), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(2.5); p.terminate(); p.communicate()
    rc2, e, m = go(['copy', src, W2 + '/dst', '--log', W2 + '/log', '--speed', 'full', '--verify', '--progress-json'], '/dst' if side == 'dst' else W + '/src')
    check(side + ': stopped (rc %s) and gone on' % p.returncode, p.returncode == 3 and rc2 == 0 and e['verified']['ok'] == 41 and any('resuming' in x for x in open(W2 + '/log/copy.log').read().split('\n')), (p.returncode, rc2, e.get('copied'), m))
    print('  ', W)
print('WRONG: %d' % len(bad)); sys.exit(1 if bad else 0)
