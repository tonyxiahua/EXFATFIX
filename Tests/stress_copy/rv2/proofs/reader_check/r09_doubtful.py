import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# A large file that version 1.2.1 went on with after a stop can have zeros in it ("resuming ..."): 1.2.2 copies it again.  Is that doubt ever lost before it has done so?
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
W = newdir('r09', SCR); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log)
film = random.Random(9).randbytes(40 * MB); put(src, 'Reel/film.mov', film); put(src, 'a.txt', b'a')
# what 1.2.1 left: a film with a hole, its line says OK, with the hash of what it wrote (that is how the hole got in)
holed = film[:16 * MB] + bytes(8 * MB) + film[24 * MB:]; put(dst, 'Reel/film.mov', holed); put(dst, 'a.txt', b'a'); os.makedirs(log)
st = os.stat(src + '/Reel/film.mov'); sa = os.stat(src + '/a.txt')
H = lambda b: hashlib.sha256(b).hexdigest()
open(log + '/copy.manifest.tsv', 'w').write('status\tsize\tmtime\tbirthtime\tsrc_ino\tsha256\trelpath\tdst_relpath\n' + 'OK\t%d\t%d\t%d\t%d\t%s\tReel/film.mov\tReel/film.mov\n' % (st.st_size, st.st_mtime, st.st_birthtime, st.st_ino, H(holed)) + 'OK\t%d\t%d\t%d\t%d\t%s\ta.txt\ta.txt\n' % (sa.st_size, sa.st_mtime, sa.st_birthtime, sa.st_ino, H(b'a')))
open(log + '/copy.log', 'w').write('2026-12-01 10:00:00 START\n2026-12-01 10:00:01 resuming Reel/film.mov at 16777216 of %d\n' % st.st_size)
def state(): b = get(dst + '/Reel/film.mov'); return 'the film in the copy is %s' % ('RIGHT' if b == film else 'WITH THE HOLE' if b == holed else 'something else')
import shutil
shutil.copytree(W, W + '_control', symlinks=True, copy_function=shutil.copy2) if False else None
print('before:', state())
# the source cannot be read at the first run with 1.2.2 (open fails), and the film is empty / the disk has no room ...
r = run(copy_args(src, dst, log), env_for('op=open,path=/src/Reel/film.mov,err=5', None, roots)); print('run 1, the film cannot be opened:', brief(r), P(log), state()); print('   ', [m[:1] + m[6:8] + [len(m)] for m in manifest(log)])
r = run(copy_args(src, dst, log)); print('run 2, all is readable:', brief(r), P(log), state()); print('   ', [m[:1] + m[6:8] + [len(m)] for m in manifest(log)], r.logs()[:3])
