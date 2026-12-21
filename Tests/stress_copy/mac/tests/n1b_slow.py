# Which name made APFS so slow?  Times single operations; stops after 20 s in all.
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
signal.alarm(60)
d = f"{APFS}/mnt/apfs/n1_all"; dfd = os.open(d, os.O_RDONLY)
def t(c, create=False):
    nm = b"x" + chr(c).encode() + b"y"; a = time.time()
    try:
        if create: os.close(os.open(nm, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o644, dir_fd=dfd)); r = "created"
        else: os.stat(nm, dir_fd=dfd); r = "there"
    except OSError as e: r = errno.errorcode.get(e.errno, e.errno)
    return r, time.time() - a
lo, hi = 0x10000, 0x1FFFF
last = None
for c in range(0x10000, 0x20000, 0x100):
    r, s = t(c)
    if s > 0.05: print("%X" % c, r, "%.3f s" % s, flush=True)
    if r == "there": last = c
print("highest that is there (steps of 256): %X" % last)
for c in range(last, last + 0x200):
    r, s = t(c)
    if r == "there": last = c
    if s > 0.05: print("%X" % c, r, "%.3f s" % s, flush=True)
print("last one created: %X" % last)
for c in range(last + 1, last + 12): print("%X" % c, *t(c, True), flush=True)
