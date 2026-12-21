# Attributes, locks, hidden marks, permissions; three runs each way
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
which = sys.argv[1:]; t = 1760000000; rnd = random.Random(4)
def want(n): return not which or n in which
def mk(S):
    note = {}
    def a(p, n, v): note[(p, n)] = xset(S + "/" + p, n, v)
    put(S + "/plain.mov", b"plain", t); put(S + "/tagged.mov", b"tagged", t); a("tagged.mov", "com.apple.metadata:_kMDItemUserTags", b"bplist00\xa1\x01" + b"red"); a("tagged.mov", "com.apple.FinderInfo", b"\0" * 8 + b"\x00\x0e" + b"\0" * 22)
    put(S + "/rsrc.mov", b"data fork", t); a("rsrc.mov", "com.apple.ResourceFork", rnd.randbytes(300_000)); put(S + "/font with everything in the resource fork", b"", t); a("font with everything in the resource fork", "com.apple.ResourceFork", rnd.randbytes(50_000))
    for k in (3_000, 4_000, 60_000, 127_000, 131_072, 200_000, 1_000_000): put(f"{S}/attr {k}.mov", b"x%d" % k, t); a(f"attr {k}.mov", "user.big", rnd.randbytes(k))
    put(S + "/empty attr.mov", b"e", t); a("empty attr.mov", "user.empty", b""); put(S + "/long name.mov", b"l", t); a("long name.mov", "user." + "n" * 122, b"v"); a("long name.mov", "user.名字é", b"unicode name")
    put(S + "/many.mov", b"m", t)
    for i in range(60): a("many.mov", f"user.n{i:02d}", rnd.randbytes(500))
    put(S + "/folder/in.mov", b"in", t); a("folder", "user.folder", b"on a folder"); a("folder", "com.apple.FinderInfo", b"\0" * 8 + b"\x00\x04" + b"\0" * 22); a("folder", "user.bigfolder", rnd.randbytes(50_000)); settimes(S + "/folder", t - 900, t - 800)
    put(S + "/locked file.mov", b"locked", t); a("locked file.mov", "user.x", b"on a locked file"); put(S + "/locked folder/in.mov", b"in a locked folder", t); a("locked folder", "user.x", b"on a locked folder"); put(S + "/locked folder/sub/deep.mov", b"deep", t)
    put(S + "/hidden.mov", b"hidden", t); os.chflags(S + "/hidden.mov", stat.UF_HIDDEN); put(S + "/hidden folder/in.mov", b"in hidden", t); os.chflags(S + "/hidden folder", stat.UF_HIDDEN)
    put(S + "/read only folder/in.mov", b"in ro", t); put(S + "/read only file.mov", b"ro", t, 0o444); put(S + "/script.sh", b"#!/bin/sh\necho hi\n", t, 0o755); put(S + "/nobody may read.mov", b"secret", t, 0o000); put(S + "/closed folder/in.mov", b"closed", t)
    os.symlink("tagged.mov", S + "/link with attr"); note[("link with attr", "user.l")] = xset(S + "/link with attr", "user.l", b"on a link")
    for p in ("folder", "locked folder", "locked folder/sub", "hidden folder", "read only folder", "closed folder"): settimes(S + "/" + p, t - 900, t - 800)
    os.chflags(S + "/locked file.mov", stat.UF_IMMUTABLE); os.chflags(S + "/locked folder", stat.UF_IMMUTABLE); os.chmod(S + "/read only folder", 0o555); os.chmod(S + "/closed folder", 0o000)
    print("  could not be set on the source:", {k: v for k, v in note.items() if v != "ok"})
def diff(S, D):
    os.chmod(S + "/closed folder", 0o755); os.chmod(S + "/nobody may read.mov", 0o600); a, b = tree(S), tree(D); os.chmod(S + "/closed folder", 0); os.chmod(S + "/nobody may read.mov", 0)
    for k in a:
        if k not in b: print("     NOT IN THE COPY:", ascii(k)); continue
        d = {}
        for f in ("c", "m", "b", "fl"):
            if a[k][f] != b[k][f]: d[f] = (a[k][f], b[k][f])
        miss = [n for n in a[k]["x"] if a[k]["x"][n] != b[k]["x"].get(n)]; more = [n for n in b[k]["x"] if n not in a[k]["x"]]
        if d or miss or more: print("     different:", ascii(k), d, "attributes lacking:", [m[:40] for m in miss], "too many:", more)
    print("     only in the copy:", [ascii(k) for k in b if k not in a])
for frm, to, name in ((AT, HT, "apfs to hfs"), (HT, AT, "hfs to apfs"), (AT, AT, "apfs to apfs")):
    if not want(name.replace(" ", "-")): continue
    print("==", name); S = newdir("h1_src", frm); W = newdir("h1", to); D, LG = W + "/dst", W + "/log"; mk(S)
    for i in (1, 2, 3):
        r = copy(S, D, LG); print("  run", i, brief(r)); print("     problems.tsv:", problems(LG)); 
        if i != 2: diff(S, D)
    r = verify(D, LG, "--fresh"); print("  verify --fresh", brief(r)); print("     modes in the copy:", {k: oct(os.lstat(D + "/" + k).st_mode & 0o7777) for k in ("read only folder", "read only file.mov", "script.sh", "plain.mov", "locked folder")})
