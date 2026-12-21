# Compares what the file system takes for one name (n1_*.pairs) with the copier's nameKey (the sources of 1.2.2 plus a probe command, audit2/macos/pkg)
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
P = HFS + "/pkg/.build/release/exfat-doctor"
def probe(d, lines):
    f = f"{HFS}/t/n2_probe_{os.getpid()}_{time.time_ns()}.txt"; open(f, "w").write("\n".join(lines) + "\n")
    r = tool(["probe-names", d, f], exe=P); assert r["rc"] == 0, r
    return [l.split("\t") for l in r["out"].splitlines()]
if __name__ == "__main__":
    for fs in ("hfs", "apfs"):
        d = newdir("n2", f"{APFS}/mnt/{fs}"); l = open(f"{HFS}/t/n1_{fs}.pairs").read().splitlines(); out = probe(d, l)
        bad = [(bytes.fromhex(a).decode(), bytes.fromhex(b).decode()) for a, b, r in out if r != "SAME"]
        print(f"{fs}: {len(out)} pairs that are one name on this file system; the copier takes {len(bad)} of them for two names")
        r = []
        for a, b in bad:
            c = ord(a[1])
            if r and r[-1][1] == c - 1: r[-1][1] = c; r[-1][3] += 1
            else: r.append([c, c, b[1:-1], 1])
        for x in r: print("   U+%04X..U+%04X (%d) = %s...  %s" % (x[0], x[1], x[3], "+".join("U+%04X" % ord(c) for c in x[2]), unicodedata.name(chr(x[0]), "?")))
