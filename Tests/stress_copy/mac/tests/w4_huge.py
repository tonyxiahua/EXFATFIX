# How long does throwing a very large file out of memory take (sparse file on APFS: needs no room), and does the mapping work at all
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
W = newdir("w4_huge", APFS + "/t")
for tib in (0.1, 1, 8):
    n = int(tib * (1 << 40)); p = f"{W}/{tib}.img"; fd = os.open(p, os.O_RDWR | os.O_CREAT); os.ftruncate(fd, n); t0 = time.time(); m = L.mmap(None, n, 1, 1, fd, 0); ok = m not in (None, ctypes.c_void_p(-1).value); a = time.time(); rc = L.msync(m, n, 0x12) if ok else None; b = time.time()
    if ok: L.munmap(m, n)
    os.close(fd); os.unlink(p); print(f"{tib} TiB: mapped {ok}, msync {rc} in {b - a:.2f} s")
