# The same name twice in one folder of an exFAT disk: what do check, copy + extract say?  (image file of the tool's own self-test, cloned; never attached)
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
import struct
from lib import *
SRC = APFS + "/self/1_硬盘/测试盘_16TiB.img"; IMG = APFS + "/img/double_%d.img" % (time.time_ns() // 1000000)
class V:
    def __init__(s, path, mode="rb"):
        s.f = open(path, mode); s.f.seek(0); b = s.f.read(512); s.fat, s.fatlen, s.heap, s.count, s.root = struct.unpack_from("<IIIII", b, 80); s.bs, s.sc = 1 << b[108], 1 << b[109]; s.cs = s.bs * s.sc
    def off(s, c): return (s.heap * s.bs) + (c - 2) * s.cs
    def read(s, o, n): s.f.seek(o); return s.f.read(n)
    def next(s, c): return struct.unpack("<I", s.read(s.fat * s.bs + 4 * c, 4))[0]
def sets(d):
    """entry sets of one folder cluster: (place, number of entries, is a folder, first cluster, size, name, flags)"""
    i = 0; out = []
    while i + 32 <= len(d) and d[i]:
        if d[i] == 0x85:
            n = d[i + 1] + 1; s = d[i:i + 32 * n]; st = s[32:64]; ln = st[3]; name = b"".join(s[32 * k + 2:32 * k + 32] for k in range(2, n) if s[32 * k] == 0xC1)[:2 * ln].decode("utf-16-le", "replace")
            out.append(dict(at=i, n=n, dir=bool(s[4] & 0x10), first=struct.unpack_from("<I", st, 20)[0], size=struct.unpack_from("<Q", st, 24)[0], name=name, flags=st[1])); i += 32 * n
        else: i += 32
    return out
def name_hash(name):
    h = 0
    for b in name.upper().encode("utf-16-le"): h = (((h & 1) << 15) | (h >> 1)) + b & 0xFFFF
    return h
def rename(v, dcluster, e, new):
    """another name of the same number of name entries, with the right hash and checksum"""
    o = v.off(dcluster) + e["at"]; s = bytearray(v.read(o, 32 * e["n"])); u = new.encode("utf-16-le"); assert (len(new) + 14) // 15 == e["n"] - 2, (new, e)
    s[32 + 3] = len(new); struct.pack_into("<H", s, 32 + 4, name_hash(new)); u = u.ljust(30 * (e["n"] - 2), b"\0")
    for k in range(2, e["n"]): s[32 * k + 2:32 * k + 32] = u[30 * (k - 2):30 * (k - 1)]
    c = 0
    for i, b in enumerate(s):
        if i not in (2, 3): c = (((c & 1) << 15) | (c >> 1)) + b & 0xFFFF
    struct.pack_into("<H", s, 2, c); v.f.seek(o); v.f.write(s); v.f.flush()
if __name__ == "__main__":
    v = V(SRC); print("cluster", v.cs, "root", v.root); todo = [("", v.root)]; seen = set()
    while todo:
        p, c = todo.pop(0)
        if c in seen or c < 2: continue
        seen.add(c); es = sets(v.read(v.off(c), v.cs)); print(repr(p) or "/", "cluster", c, "beyond 16 TiB" if v.off(c) >= 1 << 44 else "", [(e["name"], "dir" if e["dir"] else e["size"]) for e in es][:14])
        todo += [(p + "/" + e["name"], e["first"]) for e in es if e["dir"]]
    if "make" in sys.argv:
        if not os.path.exists(IMG): subprocess.run(["cp", "-c", SRC, IMG], check=True)
        v = V(IMG, "r+b"); root = v.read(v.off(v.root), v.cs); bm = [struct.unpack_from("<IQ", root, i + 20) for i in range(0, 32 * 8, 32) if root[i] == 0x81][0]; bits = bytearray(v.read(v.off(bm[0]), 1 << 16))
        free = [2 + i for i in range(40, 8 * len(bits)) if not bits[i >> 3] >> (i & 7) & 1 and not any(v.read(v.off(2 + i), v.cs))][:4]; print("free clusters used:", free, "below 16 TiB:", [v.off(c) < 1 << 44 for c in free])
        end = next(i for i in range(0, v.cs, 32) if root[i] == 0); t = 1760000000; tm = time.gmtime(t); ts = ((tm.tm_year - 1980) << 25) | (tm.tm_mon << 21) | (tm.tm_mday << 16) | (tm.tm_hour << 11) | (tm.tm_min << 5) | (tm.tm_sec // 2)
        files_ = [("CLIP01.MOV", b"first clip " * 10_000), ("CLIP01.MOV", b"second clip, longer " * 8_000), ("frame1.dpx", b"frame: take 1 " * 9_000), ("frame1.dpx", b"frame: take 2 " * 9_000)]; add = b""
        for c, (n, data) in zip(free, files_):
            v.f.seek(v.off(c)); v.f.write(data); bits[(c - 2) >> 3] |= 1 << ((c - 2) & 7); u = n.encode("utf-16-le")
            s = bytearray(96); s[0] = 0x85; s[1] = 2; struct.pack_into("<HHIII", s, 4, 0x20, 0, ts, ts, ts); s[22] = s[23] = s[24] = 0x80; s[32] = 0xC0; s[33] = 3; s[35] = len(n); struct.pack_into("<H", s, 36, name_hash(n)); struct.pack_into("<Q", s, 40, len(data)); struct.pack_into("<I", s, 52, c); struct.pack_into("<Q", s, 56, len(data)); s[64] = 0xC1; s[66:66 + len(u)] = u; k = 0
            for i, b in enumerate(s):
                if i not in (2, 3): k = (((k & 1) << 15) | (k >> 1)) + b & 0xFFFF
            struct.pack_into("<H", s, 2, k); add += s
        v.f.seek(v.off(v.root) + end); v.f.write(add); v.f.seek(v.off(bm[0])); v.f.write(bits); v.f.close()
        W = newdir("z4_double"); r = tool(["check", IMG, "--json", W + "/report.json", "--md", W + "/report.md"], timeout=100); print("== check of the disk whose top folder lists CLIP01.MOV twice (other size) and frame1.dpx twice (same size): exit", r["rc"]); md = open(W + "/report.md", encoding="utf-8").read(); print("   the report names them:", [x for x in ("CLIP01", "frame1") if x in md], "| speaks of double names:", any(w in md for w in ("重名", "同名", "重复"))); r0 = tool(["check", SRC, "--json", W + "/report0.json", "--md", W + "/report0.md"], timeout=100); md0 = open(W + "/report0.md", encoding="utf-8").read(); import difflib; print("   lines that differ from the report of the disk without them:", [l for l in difflib.unified_diff(md0.splitlines(), md.splitlines(), lineterm="", n=0) if l[:1] in "+-" and l[:3] not in ("+++", "---")][:12])
        # what the Mac shows: both names in the list, the first one for every look by name
        S, D, LG = W + "/src", W + "/copy", W + "/copy_log"
        for (n, data), k in zip(files_, "1212"): put(f"{S}/{n}.{k}", data, t)
        tab = put(W + "/table.tsv", b"".join(f"{n}.{k}\t{n}\n".encode() for n, k in (("CLIP01.MOV", 2), ("CLIP01.MOV", 1), ("frame1.dpx", 2), ("frame1.dpx", 1)))); E = dict(DYLD_INSERT_LIBRARIES=LIBF, NAME_ROOT=S, NAME_TABLE=tab, FSTYPE_PATH=S, FSTYPE_NAME="exfat")
        print("   copy --verify:", brief(copy(S, D, LG, env=E)), problems(LG)); print("   verify --fresh of the copy:", brief(verify(D, LG, "--fresh")))
        # in the test the "disk" is a folder: say it is a whole disk; and that the two fillers (17 TB, 204 MB) are in the copy, they cannot be read out here
        sj = json.load(open(LG + "/copy.source.json")); sj["folder"] = "."; json.dump(sj, open(LG + "/copy.source.json", "w"))
        with open(LG + "/copy.manifest.tsv", "a") as f:
            for n, k in (("filler1.bin", 17591973969920), ("filler2.bin", 204472320)): f.write(f"OK\t{k}\t0\t0\t0\t-\t{n}\t{n}\t0\t0\n")
        r = tool(["extract", IMG, W + "/out", "--log", W + "/out_log", "--copied", LG + "/copy.manifest.tsv"], timeout=100); print("   extract --copied (everything on the disk that the copy lacks): exit", r["rc"], r["out"].strip().splitlines()[-1:][0][:300]); have = {sha(p): "copy: " + n for n, p in files(D).items()} | {sha(p): "extract: " + n for n, p in files(W + "/out").items()}
        for (n, data), k in zip(files_, "1212"): print("    ", n, "no.", k, len(data), "bytes ->", have.get(hashlib.sha256(data).hexdigest(), "NOWHERE"))
        print("   verify of what was read out:", brief(verify(W + "/out", W + "/out_log", "--tag", "extract", "--fresh"))[:60], "| problems of extract:", problems(W + "/out_log", "extract"))
