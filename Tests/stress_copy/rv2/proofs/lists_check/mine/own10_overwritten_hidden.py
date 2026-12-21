# a copy made before the check holds another file's data (OVERWRITTEN_IN_COPY, exit 1); then the Mac does not show that path any more
# (its folder was renamed, or the damaged folder shows less today).  The wrong copy still lies there: is it still said?
exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv2/proofs/lists_check/theirs/lib.py').read())
src_txt = open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv2/proofs/lists_check/theirs/j01_report.py').read()
exec(src_txt[src_txt.index("UUID ="):src_txt.index("k = 0\n")])
d = newdir('own10', SCR)
w = newdir('w', d); s = w + '/src'; tree_(s)
r = new(s, w + '/dst', w + '/log'); print('1 without a check:', brief(r)[:100])
f = w + '/report.json'; wr(f, json.dumps(rep(s, skipForCopy=['a/over.mov'])).encode())
def show(k, r): print(k, brief(r)[:130], [q for q in probs(w + '/log') if q[0] != 'same_disk'], '| the wrong copy lies there:', os.path.exists(w + '/dst/a/over.mov'))
r = new(s, w + '/dst', w + '/log', more=['--report', f]); show('2 with the check:', r)
os.rename(s + '/a/over.mov', w + '/over.away')
for k in (3, 4): r = new(s, w + '/dst', w + '/log', more=['--report', f]); show('%d not shown by the Mac any more:' % k, r)
v = check(w + '/dst', w + '/log', more=['--fresh']); print('   verify alone rc', v.rc, v.out.strip().splitlines()[-1][:120])
