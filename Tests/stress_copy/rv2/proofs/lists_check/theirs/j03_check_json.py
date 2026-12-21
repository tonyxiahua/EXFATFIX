# T.check.json (what the check found, kept for later runs without --report): missing, empty, cut, of another copy, of a later version
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
src_txt = open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/j01_report.py')).read()
exec(src_txt[src_txt.index("UUID ="):src_txt.index("k = 0\n")])
d = newdir('j03', SCR)
OK = 1_700_000_000
w0 = newdir('w', d); s = d + '/src'; tree_(s); f = d + '/report.json'
wr(f, json.dumps(rep(s, skipForCopy=['a/over.mov'], partlyOverwritten=['a/part.mov'], doubtful=['a/gone.mov'], hidden=[('c/hidden.mov', 999, OK)], totals=dict(hiddenFiles=1))).encode())
r = new(s, w0 + '/dst', w0 + '/log', more=['--report', f]); print('first with --report:', brief(r)[:150]); CJ = get(w0 + '/log/copy.check.json'); J = json.loads(CJ)
print('keys:', sorted(J), len(CJ), 'bytes')
def case(what, change):
    w = newdir('w', d); cp(w0 + '/dst', w + '/dst'); cp(w0 + '/log', w + '/log'); p = w + '/log/copy.check.json'
    x = change(p)
    if x is not None: wr(p, x)
    out = []
    for i in (1, 2):
        r = new(s, w + '/dst', w + '/log'); ps = [q for q in probs(w + '/log') if q[0] != 'same_disk']
        out.append('rc %s %s %s%s' % (r.rc, [(a, c) for a, b, c in ps][:5], 'OVER.MOV IS IN THE COPY ' if os.path.exists(w + '/dst/a/over.mov') else '', [m[:200] for m in r.logs() if 'FATAL' in m or 'check' in m] + ([r.err.strip()[:200]] if r.err.strip() else [])))
    v = check(w + '/dst', w + '/log'); r3 = new(s, w + '/dst', w + '/log', more=['--report', f]); ps = [(a, c) for a, b, c in probs(w + '/log') if a != 'same_disk']
    print('%-26s 1st: %s\n%-26s 2nd: %s\n%-26s verify alone rc %s; with --report again: rc %s %s' % (what, out[0], '', out[1] if out[1] != out[0] else 'the same', '', v.rc, r3.rc, ps[:5]))
def away(p): os.rename(p, p + '.away')
case('as it was', lambda p: None)
case('missing', away)
case('empty', lambda p: b'')
case('cut', lambda p: CJ[:len(CJ) // 2])
case('zeros', lambda p: b'\0' * len(CJ))
case('{}', lambda p: b'{}')
case('later version: more keys', lambda p: json.dumps(dict(J, more=[1], version=3)).encode())
case('one key missing', lambda p: json.dumps({k: v for k, v in J.items() if k != 'hiddenMore'}).encode())
case('of another copy', lambda p: json.dumps(dict(J, overwritten=['x/y.mov'], expected=['x/z.mov'], hidden=[], partlyOverwritten=[])).encode())
case('no permission', lambda p: os.chmod(p, 0))
print(d)
