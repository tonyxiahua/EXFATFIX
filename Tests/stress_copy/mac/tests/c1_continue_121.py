# A copy begun (or finished) by version 1.2.1 is continued by 1.2.2 with the same log folder
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
mode = sys.argv[1] if len(sys.argv) > 1 else "hfs"
CS = APFS + "/mnt/apfscs"; t = 1760000000
S = newdir("c1_src", CS); W = newdir("c1_121", HFS + "/t" if mode == "hfs" else APFS + "/mnt/apfs"); D, LG = W + "/dst", newdir("c1_121_log") + "/log"
rnd = random.Random(5)
def mk(rel, data=None, dt=0): put(f"{S}/{rel}", data if data is not None else rnd.randbytes(rnd.randrange(1, 60000)), t + dt)
for i in range(30): mk(f"plain/f{i:03d}.mov", dt=i)
mk("case/Clip.mov", b"big C"); mk("case/clip.mov", b"small c, longer"); mk("case/CLIP.mov", b"all big, longer still")
mk("folders/Card/C0001.MP4", b"one " * 500); mk("folders/card/C0001.MP4", b"two " * 500)
mk("invisible/clip.mov", b"without a mark"); mk("invisible/clip‎.mov", b"with a mark here")
mk("odd/tab\there.mov", b"tab"); mk("odd/tab\t́accent.mov", b"tab and accent"); mk("odd/new\nline.mov", b"nl"); mk("odd/back\\slash\\n.mov", b"bs"); mk("odd/cr\r\nlf.mov", b"crlf"); mk("odd/emoji \U0001F468‍\U0001F469‍\U0001F467.mov", b"family")
mk("odd/café.mov", b"e acute"); mk("odd/가나.mov", b"hangul"); mk("odd/ leading and trailing .mov ", b"blank"); mk("odd/.hidden", b"dot"); mk("empty.txt", b"")
os.makedirs(S + "/empty folder/inside it"); os.symlink("plain/f000.mov", S + "/link"); os.symlink("/nowhere", S + "/broken link"); os.symlink("folders", S + "/link to folder")
mk("locked/l.mov", b"locked"); xset(S + "/plain/f001.mov", "com.apple.metadata:_kMDItemUserTags", b"bplist-red"); xset(S + "/plain", "user.folder", b"folder attribute"); os.chflags(S + "/locked/l.mov", stat.UF_IMMUTABLE)
mk("film.fcpbundle/CurrentVersion.plist", b"<plist/>"); mk("film.fcpbundle/Media/a.mov", rnd.randbytes(100000))
big = rnd.randbytes(1 << 20); put(S + "/big/b40.mov", b"".join(hashlib.sha256(b"%d" % i).digest() * (1 << 15) for i in range(40)), t + 7)
for d in ("plain", "odd", "folders"): settimes(S + "/" + d, t - 5000, t - 400)
print("source:", len(files(S)), "files;  destination on", mode)
for i in (1, 2): print("1.2.1 run", i, brief(copy(S, D, LG, exe=OLD)))
m = manifest(LG); print("   1.2.1 manifest: columns", set(len(x) for x in m), "rows", len(m)); print("   lost with 1.2.1:", [ascii(x) for x in lost(S, D)])
before = tree(D)
for i in (1, 2, 3):
    r = copy(S, D, LG); print("1.2.2 run", i, brief(r)); print("     lost:", [ascii(x) for x in lost(S, D)]); print("     problems:", [ascii(p) for p in problems(LG)])
r = verify(D, LG, "--fresh"); print("1.2.2 verify --fresh", brief(r)); print("    not OK:", [ascii(v) for v in vrows(LG) if v[0] != "OK"])
after = tree(D); print("   names in the copy that 1.2.1 had not:", [ascii(k) for k in after if k not in before]); print("   names that were there and are gone:", [ascii(k) for k in before if k not in after]); print("   content or dates changed:", [(ascii(k), before[k]["c"], after[k]["c"]) for k in before if k in after and {a: before[k][a] for a in ("c", "m", "b", "fl")} != {a: after[k][a] for a in ("c", "m", "b", "fl")}])
s = tree(S); print("   in the source, but not under its own name in the copy:", [ascii(k) for k in s if k not in after]); print("   under its own name, but different:", [(ascii(k), {a: (s[k][a], after[k][a]) for a in ("c", "m", "b", "fl", "x") if s[k][a] != after[k][a]}) for k in s if k in after and any(s[k][a] != after[k][a] for a in ("c", "m", "b", "fl", "x"))])
print("log:", D, LG)
