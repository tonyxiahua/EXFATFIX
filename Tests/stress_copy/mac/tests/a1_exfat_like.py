# A source that says it is exFAT (statfs faked; the files lie on HFS+): "._" files beside the files, as macOS keeps attributes there; dates that move with the time zone
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
import struct
which = sys.argv[1:]; t = 1760000000
def want(n): return not which or n in which
def double(finder=b"\0" * 32, rsrc=b""): return struct.pack(">II16sH", 0x00051607, 0x00020000, b"Mac OS X        ", 2) + struct.pack(">III", 9, 50, 32) + struct.pack(">III", 2, 82, len(rsrc)) + finder + rsrc
def state(S, D):
    a, b = tree(S), tree(D); print("     not in the copy:", [k for k in a if k not in b], "| only there:", [k for k in b if k not in a], "\n     different:", [(k, {f: (a[k][f], b[k][f]) for f in ("c", "m", "b", "fl", "x") if a[k][f] != b[k][f]}) for k in a if k in b and any(a[k][f] != b[k][f] for f in ("c", "m", "b", "fl", "x"))], "\n     modes:", {k: oct(b[k]["mode"]) for k in b if b[k]["c"][0] == "file" and b[k]["mode"] != 0o644})
if want("double"):
    W = newdir("a1_double"); S, D, LG = W + "/src", W + "/dst", W + "/log"; env = {"DYLD_INSERT_LIBRARIES": LIBF, "FSTYPE_PATH": S, "FSTYPE_NAME": "exfat"}; print("== ._ files")
    def f(n, x=None, d=None, data=None, mode=0o777):
        put(f"{S}/{n}", data or n.encode(), t, mode)
        if x: xset(f"{S}/{n}", "user.tag", x)
        if d: put(f"{S}/{os.path.dirname(n)}/{d}".replace("//", "/"), double(rsrc=b"r" * 100), t, 0o777)
    f("a film.mov", b"red", "._a film.mov"); f("Other Case.mov", b"blue", "._other case.mov"); f("café.mov", b"green", "._café.mov"); f("no double.mov"); put(S + "/._orphan.mov", double(), t, 0o777); f("folder/in.mov", b"in", "._in.mov"); xset(S + "/folder", "user.folder", b"f"); put(S + "/._folder", double(), t, 0o777); put(S + "/folder 2/x.mov", b"x", t, 0o777)
    f("run.command", data=b"echo hi\n"); f("script", data=b"#!/bin/sh\necho\n"); f("App.app/Contents/MacOS/App", data=bytes([0xCF, 0xFA, 0xED, 0xFE]) + b"\0" * 100); f("App.app/Contents/Info.plist", data=b"<plist/>"); os.chflags(S + "/no double.mov", stat.UF_IMMUTABLE)
    for i in (1, 2, 3): print("  run", i, brief(copy(S, D, LG, env=env)))
    state(S, D); print("     problems:", problems(LG)); r = verify(D, LG, "--fresh"); print("  verify --fresh", brief(r))
if want("zone"):
    W = newdir("a1_zone"); S, D, LG = W + "/src", W + "/dst", W + "/log"; print("== the dates on the disk move between the runs, as exFAT dates without a zone do when the Mac is taken to another time zone")
    for i in range(20): put(f"{S}/f{i:02d}.mov", b"%d" % i * 100, t + i); settimes(f"{S}/f{i:02d}.mov", t + i - 100 * 86400, t + i)
    env = lambda m, b: {"DYLD_INSERT_LIBRARIES": LIBF, "FSTYPE_PATH": S, "FSTYPE_NAME": "exfat", "SHIFT_PATH": S, "SHIFT_M": str(m), "SHIFT_B": str(b)}
    for what, m, b in (("at home", 0, 0), ("13 hours off", -46800, -46800), ("back home", 0, 0), ("15 minutes", 900, 900), ("summer time: modified 12 h, created 13 h off", -43200, -46800), ("the same again", -43200, -46800)): print(f"  {what:46}", brief(copy(S, D, LG, env=env(m, b))))
    for tz in ("Asia/Shanghai", "America/New_York"): print("  TZ =", tz, brief(copy(S, D, LG, env={"TZ": tz})))
if want("destzone"):
    W = newdir("a1_destzone"); S, D, LG = W + "/src", W + "/dst", W + "/log"; print("== the dates of the COPY move by an hour between two runs, as on a FAT disk when summer time begins (faked; the tool itself shifts nothing)")
    for i in range(20): put(f"{S}/f{i:02d}.mov", b"%d" % i * 100, t + i)
    print("  run 1", brief(copy(S, D, LG))); r = copy(S, D, LG, env={"DYLD_INSERT_LIBRARIES": LIBF, "SHIFT_PATH": D, "SHIFT_M": "3600", "SHIFT_B": "3600"}); print("  run 2, an hour off", brief(r)); print("     notes:", len(problems(LG)), problems(LG)[:2])
    W = newdir("a1_destzone_unverified"); S, D, LG = W + "/src", W + "/dst", W + "/log"
    for i in range(20): put(f"{S}/f{i:02d}.mov", b"%d" % i * 100, t + i)
    print("  without --verify: run 1", brief(copy(S, D, LG, verify=False))); r = copy(S, D, LG, verify=False, env={"DYLD_INSERT_LIBRARIES": LIBF, "SHIFT_PATH": D, "SHIFT_M": "3600", "SHIFT_B": "3600"}); print("  run 2, an hour off", brief(r)); print("     notes:", len(problems(LG)), "| files in the copy:", len(files(D)))
