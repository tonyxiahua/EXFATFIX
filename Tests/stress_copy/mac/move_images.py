# Moves my detached test images from the startup disk to my folder on Rescue: big plain blocks, compared by SHA-256, only then taken away here
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md"); _EXFAT_TEST_SCRATCH = _os_env.environ.get("EXFAT_TEST_SCRATCH") or _os_env.sys.exit("set EXFAT_TEST_SCRATCH first, see Tests/README.md")
import hashlib, os, sys, time
P = (_EXFAT_TEST_SCRATCH + "/me_mac/img"); M = (_EXFAT_STRESS_HOME + "/mac/") + sys.argv[1]; os.makedirs(M, exist_ok=True)
for n in sorted(os.listdir(P)):
    s = P + "/" + n; st = os.stat(s)
    if not n.endswith((".sparseimage", ".dmg")) or st.st_size > 5 << 30: continue
    d = M + "/" + n; h = hashlib.sha256(); t = time.time()
    with open(s, "rb", buffering=0) as a, open(d, "wb", buffering=0) as b:
        while True:
            x = a.read(16 << 20)
            if not x: break
            h.update(x); b.write(x)
        os.fsync(b.fileno())
    g = hashlib.sha256()
    with open(d, "rb", buffering=0) as b:
        while True:
            x = b.read(16 << 20)
            if not x: break
            g.update(x)
    same = g.digest() == h.digest() and os.path.getsize(d) == st.st_size
    if same: os.unlink(s)
    print(n, st.st_size, "moved" if same else "NOT THE SAME, kept", "%.0f s" % (time.time() - t), flush=True)
