# A folder with 100 000 entries (and names that collide in it), three runs, verify
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
import resource
N = int(sys.argv[1]); t = 1760000000; S = newdir("k1_src", APFS + "/mnt/apfscs"); W = newdir("k1_many"); D, LG = W + "/dst", W + "/log"; big = S + "/one folder"; os.makedirs(big); d = os.open(big, os.O_RDONLY); t0 = time.time()
for i in range(N):
    fd = os.open(f"IMG_{i:06d}.JPG" if i % 10 else f"img_{i + 1:06d}.jpg", os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o644, dir_fd=d)      # every tenth is a twin, in small letters, of the next one
    if i % 5 < 2: os.write(fd, b"picture %d" % i)
    os.close(fd)
print("made", len(os.listdir(big)), "files in %.0f s" % (time.time() - t0), flush=True)
for i in (1, 2, 3):
    r = copy(S, D, LG, timeout=500); print("run", i, "%.0f s" % r["secs"], brief(r), flush=True)
    if i == 1: src = {os.path.join(big, n) for n in os.listdir(big)}; c = {}; [c.setdefault(open(p, "rb").read(), []).append(p) for p in files(D).values()]; print("   files in the copy:", len(files(D)), "| contents lacking:", sum(1 for p in src if open(p, "rb").read() not in c), "| empty files:", len(c.get(b"", [])), "of", sum(1 for p in src if os.path.getsize(p) == 0), flush=True)
print("peak memory of the tool: %.0f MB" % (resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1e6)); r = verify(D, LG, "--fresh"); print("verify --fresh %.0f s" % r["secs"], brief(r))
