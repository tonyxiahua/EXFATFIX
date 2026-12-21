# a copy begun with 1.2.1 (the app's names), stopped half way; then the app 1.2.2 is asked to go on: what its dialog finds out (JobPlace), and what the copier does
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
PROBE = SCR + '/place_build2/placeprobe'
def probe(folder, name, src): return subprocess.run([PROBE, folder, name, src], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd='/').stdout.decode()
d = newdir('p01', SCR)
for who, exe in (('1.2.1', OLD), ('1.2.2', EXE)):
    w = newdir('w', d); src = w + '/DISK'
    for i in range(60): put(src, 'film/clip %03d.mov' % i, os.urandom(1 << 17))
    folder = w + '/Backup'; os.makedirs(folder); t, l = folder + '/DISK', folder + '/DISK_拷贝记录'
    p = start(copy_args(src, t, l, more=['--speed', 'full'][:0]), env=PLAIN, exe=exe)
    while len(tree(t) if os.path.exists(t) else []) < 30: time.sleep(0.002)
    p.send_signal(signal.SIGINT); r = finish(p, time.time())
    done = sum(os.path.getsize(t + '/' + x) for x in tree(t)); all_ = sum(os.path.getsize(src + '/' + x) for x in tree(src))
    print('begun with %s, stopped (rc %s): %.1f of %.1f MB are in the copy' % (who, r.rc, done / 1e6, all_ / 1e6))
    print('   the app 1.2.2 finds:', probe(folder, 'DISK', src).strip().split('\n')[0])
    r = new(src, t, l); print('   and the copier then:', brief(r)[:150]); print('   afterwards the app finds:', probe(folder, 'DISK', src).strip())
print(d)
