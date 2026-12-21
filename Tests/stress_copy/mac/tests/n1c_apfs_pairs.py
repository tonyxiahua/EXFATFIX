# Reads the classes off the folder that n1_classes.py filled on APFS: every code point whose name is not listed was the same as an earlier one, or refused.
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
fs, d = sys.argv[1], sys.argv[2]
dfd = os.open(d, os.O_RDONLY); e = newdir("n1_empty", f"{APFS}/mnt/{fs}"); efd = os.open(e, os.O_RDONLY)
t0 = time.time(); listed = {}; 
with os.scandir(dfd) as it:
    for x in it: listed[os.fsencode(x.name)] = x.inode()
print(len(listed), "names listed in %.1f s" % (time.time() - t0), flush=True)
byino = {i: n for n, i in listed.items()}; pairs = []; refused = []; odd = []; why = set()
for c in range(1, 0x20000):
    if 0xD800 <= c <= 0xDFFF or c == 0x2F: continue
    nm = b"x" + chr(c).encode() + b"y"
    if nm in listed: continue
    try: os.close(os.open(nm, os.O_CREAT | os.O_WRONLY, 0o644, dir_fd=efd))      # (APFS: an illegal name is ENOENT when it is looked up, EILSEQ when it is created)
    except OSError as x: refused.append(c); why.add(errno.errorcode[x.errno]); continue
    a = time.time()
    try: pairs.append((c, byino[os.stat(nm, dir_fd=dfd).st_ino]))
    except OSError as x: odd.append((c, errno.errorcode[x.errno], round(time.time() - a, 3)))
    if len(odd) > 50: print("too many odd ones", odd); break
open(f"{HFS}/t/n1_{fs}.pairs", "w").write("".join(f"{(b'x' + chr(a).encode() + b'y').hex()}\t{b.hex()}\n" for a, b in pairs))
open(f"{HFS}/t/n1_{fs}.refused", "w").write("\n".join("%X" % c for c in refused))
print(len(pairs), "code points equal to an earlier name;", len(refused), "refused", why, "; neither:", odd[:20], "%.1f s" % (time.time() - t0))
ig = [c for c, b in pairs if b == b"xy"]; print("same as nothing at all:", ["%X" % c for c in ig][:40])
un = [c for c in refused if unicodedata.category(chr(c)) not in ("Cn",)]; print("refused although Python 3.9's Unicode 13 knows them:", len(un), ["%X" % c for c in un][:40])
