# Which single code points does a file system treat as the same name, refuse, or change?  One file "x<c>y" is created per code point (O_EXCL);
# EEXIST means: the same name as an earlier one.
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
import collections
def run(fs, top):
    d = newdir("n1_all", f"{APFS}/mnt/{fs}"); ino = {}; pairs = []; refused = collections.defaultdict(list); t0 = time.time(); n = 0
    dfd = os.open(d, os.O_RDONLY); e = newdir("n1_empty", f"{APFS}/mnt/{fs}"); efd = os.open(e, os.O_RDONLY)      # an illegal name costs a walk through the whole folder on APFS: asked in an empty one
    for c in range(1, top):
        if 0xD800 <= c <= 0xDFFF or c == 0x2F: continue
        nm = b"x" + chr(c).encode() + b"y"
        try: os.stat(nm, dir_fd=efd)
        except OSError as x:
            if x.errno != errno.ENOENT: refused[errno.errorcode.get(x.errno, x.errno)].append(c); continue
        try:
            fd = os.open(nm, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o644, dir_fd=dfd); ino[os.fstat(fd).st_ino] = c; os.close(fd); n += 1
        except FileExistsError:
            i = os.stat(nm, dir_fd=dfd).st_ino; pairs.append((c, ino[i]))
        except OSError as e: refused[errno.errorcode.get(e.errno, e.errno)].append(c)
    ign = []; fd = os.open("xy", os.O_CREAT | os.O_WRONLY, 0o644, dir_fd=dfd); iy = os.fstat(fd).st_ino; os.close(fd)
    listed = os.listdir(os.fsencode(d)); exp = {b"x" + chr(c).encode() + b"y" for c in ino.values()} | {b"xy"}
    changed = [x for x in listed if x not in exp]
    no = set(x for v in refused.values() for x in v)
    for c in list(range(1, 0x10000)) + list(range(0xE0000, 0xE01F0)):
        if 0xD800 <= c <= 0xDFFF or c == 0x2F or c in no: continue
        try:
            if os.stat(b"x" + chr(c).encode() + b"y", dir_fd=dfd).st_ino == iy: ign.append(c)
        except OSError: pass
    out = f"{HFS}/t/n1_{fs}.pairs"; open(out, "w").write("".join(f"{(b'x' + chr(a).encode() + b'y').hex()}\t{(b'x' + chr(b).encode() + b'y').hex()}\n" for a, b in pairs))
    def rng(v):
        o = []
        for x in v:
            if o and o[-1][1] == x - 1: o[-1][1] = x
            else: o.append([x, x])
        return o
    print(f"== {fs}: {n} names created in {time.time() - t0:.0f} s, {len(listed)} listed, {len(pairs)} code points equal to an earlier one, ignored {['%04X-%04X' % tuple(a) for a in rng(ign)]}, names changed by the file system: {len(changed)} {changed[:5]}")
    for k, v in refused.items(): r = rng(v); print("   refused", k, len(v), "code points in", len(r), "ranges", ["%X-%X" % tuple(a) for a in r[:12]]); open(f"{HFS}/t/n1_{fs}.refused_{k}", "w").write("\n".join("%X" % x for x in v))
for a in sys.argv[2:]: run(a, int(sys.argv[1], 16))
