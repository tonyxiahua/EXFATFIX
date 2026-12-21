# Small ones: report of another disk (m1c), destination inside the source in other spellings (m6), German sharp s on HFS+, paths near the limit, deep trees, many kept-aside names
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
which = sys.argv[1:]; t = 1760000000
def want(n): return not which or n in which
def uuid(p):
    import plistlib; return plistlib.loads(subprocess.run(["diskutil", "info", "-plist", p], capture_output=True).stdout).get("VolumeUUID")
if want("report"):
    W = newdir("p3_report"); S, D, LG = W + "/src", W + "/dst", W + "/log"; put(S + "/a.mov", b"a", t); put(S + "/lost.mov", b"overwritten by another", t); put(S + "/b.mov", b"b", t); u = uuid(APFS + "/mnt/hfs"); top = os.path.relpath(S, os.path.realpath(APFS + "/mnt/hfs")); print("== report; this disk is", u)
    def rep(**k): d = dict(volumeLabel="X", skipForCopy=[top + "/lost.mov"], partlyOverwritten=[top + "/b.mov"], doubtful=[top + "/not there.mov"]); d.update(k); p = f"{W}/r{len(os.listdir(W))}.json"; json.dump(d, open(p, "w")); return p
    print("  another disk's :", brief(copy(S, D, LG, "--report", rep(volumeUUID="11111111-2222-3333-4444-555555555555")))); print("  without a UUID :", brief(copy(S, D, LG, "--report", rep())))
    print("  old version's  :", brief(copy(S, D, LG, "--report", (lambda p: (json.dump(dict(volumeUUID=u, volumeLabel="X", skipForCopy=["a.mov"]), open(p, "w")), p)[1])(W + "/old.json")))); print("  old option name:", brief(copy(S, D, LG, "--skip-from", rep(volumeUUID="11111111-2222-3333-4444-555555555555")))); print("  its own        :", brief(copy(S, D, LG, "--report", rep(volumeUUID=u)))); print("    in the copy", list(files(D)), problems(LG), errs(LG)); print("  unknown option :", brief(copy(S, D, LG, "--skipfrom", "x")))
if want("inside"):
    print("== destination inside the source")
    for how in ("same spelling", "other case", "symlink", "with ..", "//", "NFD", "firmlink"):
        V = newdir("p3_inside"); S = V + "/Old Diésk"; put(S + "/a.mov", b"a" * 1000, t); put(S + "/sub/b.mov", b"b" * 1000, t)
        if how == "symlink": os.symlink(S, V + "/shortcut")
        D = {"same spelling": S, "other case": V + "/OLD DIÉSK", "symlink": V + "/shortcut", "with ..": V + "/new/../Old Diésk", "//": V + "//Old Diésk//", "NFD": V + "/Old Diésk", "firmlink": S.replace("/private/tmp", "/tmp")}[how] + "/Backup"
        if how == "with ..": os.makedirs(V + "/new")
        print(f"  {how}:", brief(copy(S, D, V + "/log")), "| source now:", list(files(S)))
        if how in ("same spelling", "other case"): print("     log inside:", brief(copy(S, V + "/dst", os.path.dirname(D) + "/log")), "| source now:", list(files(S)))
if want("sharp"):
    print("== names that HFS+ keeps apart and the copier does not"); W = newdir("p3_sharp"); S, D, LG = W + "/src", W + "/dst", W + "/log"
    for n in ("Straße.mov", "Strasse.mov", "Maße", "Masse", "oﬃce.mov", "office.mov"): put(f"{S}/{n}" + ("/x.mov" if "." not in n else ""), n.encode(), t)
    print("  run 1", brief(copy(S, D, LG))); print("   source:", list(files(S)), "\n   copy  :", list(files(D)))
if want("length"):
    print("== paths near the limit of 1024 bytes"); W = newdir("p3_length"); D, LG = W + "/dst" + "t" * 90, W + "/log"; S = newdir("p3_len", APFS + "/mnt/hfsx")
    base = len(os.fsencode(D)) + 1; room = 1023 - base; dirs = []; k = room
    while k > 300: dirs.append("d" * 200); k -= 201
    rel = "/".join(dirs)
    for free in (0, 1, 5, 20, 21, 22, 23, 30): n = "f" * (k - free - 5) + "%02d" % free + ".mo"; put(f"{S}/{rel}/{n}", b"free %d" % free, t)
    print("  destination's own path is", base, "bytes; the files' paths there are 1023 - free bytes long"); r = copy(S, D, LG); print("  run 1", brief(r)); print("   copied:", sorted(x[-5:-3] for x in files(D))); print("   problems:", [(a, b[:60], c[-5:-3]) for a, b, c in problems(LG)])
    ok = []
    for p in files(S).values():
        q = D + "/" + os.path.relpath(p, S)
        try: shutil.copyfile(p, q + "x"[:0]) if not os.path.exists(q) else None; ok.append(p[-5:-3])
        except OSError as e: pass
    print("   what plain cp could store there:", sorted(ok))
if want("deep"):
    print("== a tree deeper than any path can be"); W = newdir("p3_deep"); S, D, LG = W + "/src", W + "/dst", W + "/log"; put(S + "/top.mov", b"top", t); here = os.getcwd(); os.chdir(S); n = 0
    for i in range(40): os.mkdir("deep" * 20); os.chdir("deep" * 20); open(f"f{i:02d}.mov", "w").write(f"deep {i}"); n += 1
    os.chdir(here)
    for i in (1, 2): r = copy(S, D, LG); print("  run", i, brief(r), "seconds %.1f" % r["secs"])
    print("   files on the source:", n + 1, "in the copy:", sum(len(fs) for _, _, fs in os.walk(D))); print("   problems:", [(a, b[:90], len(c)) for a, b, c in problems(LG)])
if want("aside"):
    print("== more than 999 kept-aside files of one name"); W = newdir("p3_aside"); S, D, LG = W + "/src", W + "/dst", W + "/log"; put(S + "/a.mov", b"from the source", t); put(D + "/a.mov", b"somebody's file", t - 5)
    for i in range(1, 1000): put(f"{D}/a (原来就在这里的 {i}).mov", b"kept %d" % i, t - 9)
    r = copy(S, D, LG); print("  run 1", brief(r)); c = {open(p, "rb").read() for p in files(D).values()}; print("   contents that are gone:", [b"kept %d" % i for i in range(1, 1000) if b"kept %d" % i not in c], "somebody's file is there:", b"somebody's file" in c); print("   problems:", problems(LG))

if want("sensitive"):
    print("== a destination that can tell upper and lower case apart")
    for fs in ("hfsx", "apfscs"):
        S = newdir("p3_sens_src", APFS + "/mnt/apfscs"); W = newdir("p3_sens", f"{APFS}/mnt/{fs}/t"); D, LG = W + "/dst", W + "/log"
        for n in ("Clip.mov", "clip.mov", "README", "readme", "Photos/a.jpg", "photos/a.jpg"): put(f"{S}/{n}", n.encode(), t)
        print("  ", fs, brief(copy(S, D, LG))); print("     source:", list(files(S)), "| copy:", list(files(D)))
