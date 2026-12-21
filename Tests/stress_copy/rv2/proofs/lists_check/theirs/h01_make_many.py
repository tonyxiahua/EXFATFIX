# 300 000 small files: 200 folders with 1000 each, and one folder with 100 000 entries
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import os, sys, time
root = sys.argv[1]
assert root.startswith((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/t/'))
t = time.time()
def make(d, n, name):
    os.makedirs(d)
    fd = os.open(d, os.O_RDONLY); os.fchdir(fd)
    for i in range(n):
        f = os.open(name % i, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644); os.write(f, b'%d %s' % (i, d[-12:].encode())); os.close(f)
    os.close(fd)
for k in range(200): make('%s/Tag_%03d/素材' % (root, k), 1000, 'IMG_%05d_图片.JPG')
print('200 x 1000', round(time.time() - t, 1), flush=True)
make(root + '/einOrdner', 100000, 'Frame_%07d.dpx')
print('1 x 100000', round(time.time() - t, 1), flush=True)
