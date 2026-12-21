# Strange names in the top folder of an exFAT disk (image file, cloned from the self-test's, never attached): extract them all, twice, then verify
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac")); sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac/tests"))
import struct
from lib import *
import importlib.util
sp = importlib.util.spec_from_file_location("z4", HFS + "/tests/z4_double_names.py"); z4 = importlib.util.module_from_spec(sp); sp.loader.exec_module(z4)
IMG = APFS + "/img/names_%d.img" % (time.time_ns() // 1000000); subprocess.run(["cp", "-c", z4.SRC, IMG], check=True)
U = lambda s: list(struct.unpack(f"<{len(s.encode('utf-16-le', 'surrogatepass')) // 2}H", s.encode("utf-16-le", "surrogatepass")))
names = [("question", "qu?est.mov"), ("colon", "co:lon.mov"), ("slash", "sl/ash.mov"), ("path up", "../../up.mov"), ("absolute", "/abs.mov"), ("NUL", "nu\0l.mov"), ("NUL 2", "nu\0other.mov"), ("newline", "new\nline.mov"), ("tab", "t\tab.mov"), ("backslash", "back\\slash n.mov"), ("CR", "c\rr.mov"), ("high surrogate", "hi\ud83d.mov"), ("low surrogate", "lo\ude00.mov"), ("other high surrogate", "hi\ud83e.mov"),
         ("private F022", "pri.mov"), ("real quote", "pri\".mov"), ("private F03F", "quest.mov"), ("trailing dot", "end."), ("trailing space", "end "), ("plain end", "end"), ("lower", "case.mov"), ("UPPER", "CASE.MOV"), ("NFC", "café.mov"), ("NFD", "café.mov"), ("255 Chinese", "中" * 251 + ".mov"), ("255 Korean", "각" * 251 + ".mov"), ("255 Korean, other end", "각" * 250 + "갂.mov"),
         ("dot", "."), ("dot dot", ".."), ("U+FFFF", "ff￿.mov"), ("U+FFFE", "ff￾.mov"), ("invisible", "case‎.mov"), ("empty name", ""), ("partial of case.mov", "case.mov.exfatdoctor_partial"), ("unassigned", "un͸.mov"), ("replacement character", "hi�.mov"), ("%", "100%.mov")]
if "nul" in sys.argv: names = [("a clip", "clip.mov"), ("the same with NUL at the end", "clip.mov\0\0"), ("NUL first", "\0first.mov"), ("after it", "zz last.mov")]
if "nul1" in sys.argv: names = [("a clip", "clip.mov"), ("the same with NUL at the end", "clip.mov\0\0"), ("after it", "zz last.mov")]
v = z4.V(IMG, "r+b"); root = v.read(v.off(v.root), v.cs); bmc = [struct.unpack_from("<IQ", root, i + 20) for i in range(0, 256, 32) if root[i] == 0x81][0]
first = v.count - 4000; lo = (first - 2) // 8; bits = bytearray(v.read(v.off(bmc[0]) + lo, 400)); free = [2 + 8 * lo + i for i in range(3200) if not bits[i >> 3] >> (i & 7) & 1]
end = next(i for i in range(0, v.cs, 32) if root[i] == 0); t = 1760000000; tm = time.gmtime(t); ts = ((tm.tm_year - 1980) << 25) | (tm.tm_mon << 21) | (tm.tm_mday << 16) | (tm.tm_hour << 11) | (tm.tm_min << 5) | (tm.tm_sec // 2); add = b""; want = {}
for c, (what, n) in zip(free, names):
    data = (what + " | ").encode() * 300; want[what] = hashlib.sha256(data).hexdigest(); v.f.seek(v.off(c)); v.f.write(data); i = c - 2 - 8 * lo; bits[i >> 3] |= 1 << (i & 7); u = U(n); k = max((len(u) + 14) // 15, 1)
    s = bytearray(32 * (2 + k)); s[0] = 0x85; s[1] = 1 + k; struct.pack_into("<HHIII", s, 4, 0x20, 0, ts, ts, ts); s[22] = s[23] = s[24] = 0x80; s[32] = 0xC0; s[33] = 3; s[35] = len(u); h = 0
    for x in u:
        y = x - 32 if 97 <= x <= 122 else x
        for b in (y & 255, y >> 8): h = (((h & 1) << 15) | (h >> 1)) + b & 0xFFFF
    struct.pack_into("<H", s, 36, h); struct.pack_into("<Q", s, 40, len(data)); struct.pack_into("<I", s, 52, c); struct.pack_into("<Q", s, 56, len(data))
    for j in range(k): s[64 + 32 * j] = 0xC1; part = u[15 * j:15 * j + 15]; s[64 + 32 * j + 2:64 + 32 * j + 2 + 2 * len(part)] = struct.pack(f"<{len(part)}H", *part)
    q = 0
    for i, b in enumerate(s):
        if i not in (2, 3): q = (((q & 1) << 15) | (q >> 1)) + b & 0xFFFF
    struct.pack_into("<H", s, 2, q); add += s
assert end + len(add) < v.cs; v.f.seek(v.off(v.root) + end); v.f.write(add); v.f.seek(v.off(bmc[0]) + lo); v.f.write(bits); v.f.close()
W = newdir("z5_names"); CL = W + "/copylog"; os.makedirs(CL); box = W + "/a/b/c"; os.makedirs(box)
open(CL + "/copy.manifest.tsv", "w").write("status\tsize\tmtime\tbirthtime\tsrc_ino\tsha256\trelpath\tdst_relpath\tdst_mtime\tbad_bytes\n" + "".join(f"OK\t{k}\t0\t0\t0\t-\t{n}\t{n}\t0\t0\n" for n, k in (("filler1.bin", 17591973969920), ("filler2.bin", 204472320)))); json.dump(dict(finished=True, code=0, problems=0, when="2026-12-11 12:00:00"), open(CL + "/copy.result.json", "w"))
r = tool(["check", IMG, "--md", W + "/r.md"], timeout=100); print("check: exit", r["rc"], [l for l in open(W + "/r.md", encoding="utf-8", errors="replace").read().splitlines() if "读文件夹时" in l][:2])
for k in (1, 2, 3):
    r = tool(["extract", IMG, box + "/out", "--log", W + "/log", "--copied", CL + "/copy.manifest.tsv"], timeout=100); fin = [l for l in r["out"].splitlines() if l.startswith("FINISHED")]; print("extract run", k, "exit", r["rc"], fin[-1][:260] if fin else r["out"][-300:], r["err"][-200:])
    have = {}; 
    for a, d, f in os.walk(os.fsencode(W)):
        for n in f:
            p = os.path.join(a, n); have.setdefault(sha(p), []).append(os.path.relpath(p, os.fsencode(box + "/out")))
    print("   nowhere:", [w for w in want if want[w] not in have], "| outside the destination:", [(w, have[want[w]]) for w in want if any(x.startswith(b"..") for x in have.get(want[w], []))])
print("   stored as:", {w: [ascii(os.fsdecode(x))[:60] for x in have.get(want[w], [])] for w in want}); print("   notes:", [tuple(ascii(x)[:60] for x in p) for p in problems(W + "/log", "extract")]); print("verify:", brief(verify(box + "/out", W + "/log", "--tag", "extract", "--fresh")))
