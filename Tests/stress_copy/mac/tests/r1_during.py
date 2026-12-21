# The source changes while it is being copied: grows, shrinks, vanishes, is replaced, renamed, in the same second, with the date set back
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
which = sys.argv[1:]; t = 1760000000; BIG = 40 << 20
blk = lambda c, n: (c * 4096)[:4096] * (n // 4096) + (c * 4096)[:n % 4096]
def case(name, size, cmd, after=None, n=3, runs=2, expect=""):
    if which and name not in which: return
    W = newdir("r1_" + name); S, D, LG = W + "/src", W + "/dst", W + "/log"; f = S + "/film.mov"; put(f, blk(b"A", size), t); put(S + "/zz last.mov", b"z", t)
    env = {"DYLD_INSERT_LIBRARIES": LIBF, "HOOK_OP": "pread", "HOOK_PATH": "src/film.mov", "HOOK_N": str(n), "HOOK_CMD": cmd.replace("@", f).replace("DIR", S)}
    r = copy(S, D, LG, env=env); print(f"== {name} ({size >> 10} KB){' - ' + expect if expect else ''}\n  run 1", brief(r))
    def state():
        c = files(D); s = files(S)
        for k in sorted(set(c) | set(s)): a = open(s[k], "rb").read() if k in s else None; b = open(c[k], "rb").read() if k in c else None; print("     ", k, "| source", None if a is None else (len(a), a[:1], a[-1:]), "| copy", None if b is None else (len(b), b[:1], b[-1:]), "SAME" if a == b else "DIFFERENT" if a is not None and b is not None else "")
        if problems(LG): print("      problems:", problems(LG))
    state()
    for i in range(2, runs + 1): print("  run", i, brief(copy(S, D, LG)))
    if runs > 1: state()
PY = "/usr/bin/python3 -I -c "
grow = PY + "'import os; f=open(\"@\",\"ab\"); f.write(b\"B\"*1000000); f.close()'"; growback = PY + "'import os; s=os.stat(\"@\"); f=open(\"@\",\"ab\"); f.write(b\"B\"*1000000); f.close(); os.utime(\"@\",(s.st_mtime,s.st_mtime))'"
shrink = PY + "'import os; os.truncate(\"@\", os.path.getsize(\"@\")//2)'"; shrinkback = PY + "'import os; s=os.stat(\"@\"); os.truncate(\"@\", os.path.getsize(\"@\")//2); os.utime(\"@\",(s.st_mtime,s.st_mtime))'"
inplace = PY + "'import os; f=open(\"@\",\"r+b\"); f.seek(0); f.write(b\"C\"*os.path.getsize(\"@\")); f.close()'"; inplaceback = PY + "'import os; s=os.stat(\"@\"); f=open(\"@\",\"r+b\"); f.seek(0); f.write(b\"C\"*os.path.getsize(\"@\")); f.close(); os.utime(\"@\",(s.st_mtime,s.st_mtime))'"
replace = PY + "'import os; s=os.stat(\"@\"); f=open(\"@.new\",\"wb\"); f.write(b\"D\"*s.st_size); f.close(); os.utime(\"@.new\",(s.st_mtime,s.st_mtime)); os.rename(\"@.new\",\"@\")'"
for size, tag in ((3 << 20, "small"), (BIG, "big")):
    k = 1 if tag == "small" else 4
    case("grow_" + tag, size, grow, n=k); case("growback_" + tag, size, growback, n=k, expect="grows, date set back"); case("shrink_" + tag, size, shrink, n=k); case("shrinkback_" + tag, size, shrinkback, n=k, expect="cut to half, date set back"); case("vanish_" + tag, size, "mv @ DIR/../gone.mov", n=k); case("renamed_" + tag, size, "mv @ DIR/zzz.mov", n=k)
    case("inplace_" + tag, size, inplace, n=k, expect="other content, same size"); case("inplaceback_" + tag, size, inplaceback, n=k, expect="other content, same size, date set back"); case("replaced_" + tag, size, replace, n=k, expect="another file with the same size and date takes its place")
