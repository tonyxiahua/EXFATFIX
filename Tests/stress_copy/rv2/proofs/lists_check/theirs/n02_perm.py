# no permission: files, folders that can only be listed / only be entered, destination or lists not writable; destination path longer than the source's
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('n02', SCR)
def build(s):
    for n in ('ok/a.txt', 'ok/b.txt', 'x only/in.txt', 'r only/in1.txt', 'r only/in2.txt', 'r only/sub/in3.txt', 'nothing/in.txt', 'file0.txt', 'exec only.sh', 'wo.txt'): put(s, n, n.encode() * 10)
    os.chmod(s + '/file0.txt', 0); os.chmod(s + '/wo.txt', 0o200); os.chmod(s + '/exec only.sh', 0o111); os.chmod(s + '/x only', 0o111); os.chmod(s + '/r only', 0o444); os.chmod(s + '/nothing', 0)
def unlock(s):
    for n in ('x only', 'r only', 'nothing'): os.chmod(s + '/' + n, 0o755)
    for n in ('file0.txt', 'wo.txt', 'exec only.sh'): os.chmod(s + '/' + n, 0o644)
def show(what, r, log, cap=12):
    print('%-50s %s' % (what, brief(r)[:300]))
    for e in [m for m in r.logs() if 'FATAL' in m]: print('       ', e[:250])
    for q in [q for q in probs(log) if q[0] != 'same_disk'][:cap]: print('        ', q[0], '|', q[1][:100], '|', q[2][:60])
s = d + '/src'; build(s)
r = new(s, d + '/dst', d + '/log'); show('source with locked things', r, d + '/log')
v = check(d + '/dst', d + '/log'); print('       verify alone rc', v.rc, v.out.strip().split('\n')[-1][:150])
unlock(s); r = new(s, d + '/dst', d + '/log'); show('unlocked, again', r, d + '/log'); print('       ', truth(s, d + '/dst', d + '/log', r), compare(s, d + '/dst')[:4])
# destination not writable
for what, mode in (('destination r-x', 0o555), ('destination no rights', 0)):
    w = newdir('w', d); os.makedirs(w + '/dst'); os.chmod(w + '/dst', mode); r = new(s, w + '/dst', w + '/log'); show(what, r, w + '/log'); os.chmod(w + '/dst', 0o755)
    r = new(s, w + '/dst', w + '/log'); show('   allowed, again', r, w + '/log'); print('       ', compare(s, w + '/dst')[:4])
w = newdir('w', d); os.makedirs(w + '/up'); os.chmod(w + '/up', 0o555); r = new(s, w + '/up/dst', w + '/log'); show('destination: the folder above is r-x', r, w + '/log'); print('       log made', os.path.exists(w + '/log')); os.chmod(w + '/up', 0o755)
# a folder in the destination is r-x, when the copy goes on
w = newdir('w', d); r = new(s, w + '/dst', w + '/log'); put(s, 'ok/new.txt', b'new'); os.chmod(w + '/dst/ok', 0o555); r = new(s, w + '/dst', w + '/log'); show('a folder of the copy is r-x, one new file for it', r, w + '/log'); print('       ', compare(s, w + '/dst')[:4])
r = new(s, w + '/dst', w + '/log'); show('   again', r, w + '/log'); print('       ', compare(s, w + '/dst')[:4])
# lists not writable
for what, mode in (('log folder r-x', 0o555), ('log folder no rights', 0)):
    w = newdir('w', d); os.makedirs(w + '/log'); os.chmod(w + '/log', mode); r = new(s, w + '/dst', w + '/log'); os.chmod(w + '/log', 0o755); show(what, r, w + '/log'); print('       dst made', os.path.exists(w + '/dst'))
w = newdir('w', d); r = new(s, w + '/dst', w + '/log'); os.chmod(w + '/log/copy.manifest.tsv', 0o444); r = new(s, w + '/dst', w + '/log'); show('the list is read-only', r, w + '/log')
# copy has files without rights
w = newdir('w', d); r = new(s, w + '/dst', w + '/log'); os.chmod(w + '/dst/ok/a.txt', 0); os.chmod(w + '/dst/ok', 0); r = new(s, w + '/dst', w + '/log'); show('a folder of the copy without rights', r, w + '/log'); v = check(w + '/dst', w + '/log'); print('       verify alone rc', v.rc, v.out.strip().split('\n')[-1][:150]); os.chmod(w + '/dst/ok', 0o755)
w = newdir('w', d); r = new(s, w + '/dst', w + '/log'); os.chmod(w + '/dst/ok/a.txt', 0); v = check(w + '/dst', w + '/log', more=['--fresh']); print('a file of the copy without rights: verify --fresh rc', v.rc, v.out.strip().split('\n')[-1][:170]); r = new(s, w + '/dst', w + '/log'); show('   copy again', r, w + '/log')
# the destination's path is longer than the source's
def deep(root, parts, name, data):
    p = root + '/' + '/'.join(parts); os.makedirs(p); put(p, name, data); return len((p + '/' + name).encode())
w = newdir('w', d); s3 = w + '/s'; n = deep(s3, ['o' * 100] * 8, 'f.txt', b'x'); long_ = w + '/' + '/'.join(['Ein sehr langer Name eines Ordners ' + 'z' * 60] * 3)
r = new(s3, long_ + '/dst', w + '/log'); show('source path %d, destination path %d bytes' % (n, n + len(long_) - len(w)), r, w + '/log')
r = new(s3, long_ + '/dst', w + '/log'); show('   again', r, w + '/log')
for r_, ds, fs in os.walk(long_ + '/dst'):
    if fs: print('       got', fs, len((r_ + '/' + fs[0]).encode()))
print(d)
