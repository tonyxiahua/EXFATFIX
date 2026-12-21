# first a copy without a check, then the check, then the copy goes on with --report: what was copied / had failed before
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
src_txt = open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/j01_report.py')).read()
exec(src_txt[src_txt.index("UUID ="):src_txt.index("k = 0\n")])
d = newdir('j02', SCR)
def say(t, r, s, w, skip=()):
    ps = [q for q in probs(w + '/log') if q[0] != 'same_disk']
    print('  %-44s %s' % (t, brief(r)[:200]))
    for q in ps[:6]: print('        ', q[0], '|', q[1][:150], '|', q[2][:50])
    v = check(w + '/dst', w + '/log'); print('         verify alone rc', v.rc, v.out.strip().split('\n')[-1][:130])
for maker in (new, old):
    print('==', 'first copy with', '1.2.2' if maker is new else '1.2.1')
    w = newdir('w', d); s = w + '/src'; tree_(s)
    os.chmod(s + '/b/over folder/1.txt', 0)                              # could not be read in the first run
    r = maker(s, w + '/dst', w + '/log'); print('  first: rc', r.rc)
    f = w + '/report.json'; wr(f, json.dumps(rep(s, skipForCopy=['a/over.mov', 'b/over folder'], partlyOverwritten=['a/part.mov'])).encode())
    r = new(s, w + '/dst', w + '/log', more=['--report', f]); say('then with the report (over.mov, over folder)', r, s, w)
    r = new(s, w + '/dst', w + '/log', more=['--report', f]); say('again the same', r, s, w)
    r = new(s, w + '/dst', w + '/log'); say('again, without --report', r, s, w)
    print('   in the copy:', tree(w + '/dst'))
    # the person has taken the overwritten ones out of the copy
    os.makedirs(w + '/away'); os.rename(w + '/dst/a/over.mov', w + '/away/over.mov'); os.rename(w + '/dst/b/over folder', w + '/away/over folder')
    r = new(s, w + '/dst', w + '/log', more=['--report', f]); say('the overwritten ones taken out of the copy', r, s, w)
    # a new check says they are fine (or the disk was repaired)
    wr(f, json.dumps(rep(s)).encode()); os.chmod(s + '/b/over folder/1.txt', 0o644)
    r = new(s, w + '/dst', w + '/log', more=['--report', f]); say('a new check finds nothing any more', r, s, w); print('       ', compare(s, w + '/dst'))
# only a failed one, then the check says: overwritten
w = newdir('w', d); s = w + '/src'; tree_(s); os.chmod(s + '/a/over.mov', 0)
r = new(s, w + '/dst', w + '/log'); print('== over.mov could not be read in the first run: rc', r.rc)
f = w + '/report.json'; wr(f, json.dumps(rep(s, skipForCopy=['a/over.mov'])).encode())
r = new(s, w + '/dst', w + '/log', more=['--report', f]); say('then the check says: overwritten', r, s, w)
r = new(s, w + '/dst', w + '/log', more=['--report', f]); say('again', r, s, w)
w2 = newdir('w', d); r = new(s, w2 + '/dst', w2 + '/log', more=['--report', f]); say('the same report from the start, new place', r, s, w2)
print(d)
