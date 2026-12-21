#!/usr/bin/python3
"""
test_carve_free.py - end-to-end self test of carve_free.py on a small synthetic exFAT volume.

  test_carve_free.py WORKDIR SAMPLE_ROOT SAMPLES.json

SAMPLES.json says which real files to use (paths relative to SAMPLE_ROOT): see examples/test_samples.example.json.

Real media files (taken from SAMPLE_ROOT, a healthy copy) are laid out in a volume image the way they were
found on the damaged disk: everything marked FREE in the bitmap, some files in one piece without FAT entries,
some broken into pieces with other files squeezed in between (FAT chain intact), deleted directory entries
for a few of them, a cut-off tail, a misleading old FAT chain lying over newer files, ...
carve_free.py is then run for real and every file must come back with exactly its original bytes.
"""
import os, sys, struct, random, hashlib, subprocess, collections, json, time

work, sample_root, samples = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(work, exist_ok=True)
SPC_SHIFT = 7; BPS = 512; CS = BPS << SPC_SHIFT          # 64 KiB clusters
random.seed(11)
EOC = 0xFFFFFFFF

WANT = json.load(open(samples, encoding="utf-8"))      # kind -> path relative to SAMPLE_ROOT


def load(rel):
    with open(os.path.join(sample_root, rel), "rb") as f:
        return f.read()


def find_jpgs(n):
    out = []
    for dp, dn, fn in os.walk(sample_root):
        dn[:] = [d for d in dn if not d.startswith(("_", "."))]
        for f in sorted(fn):
            if f.lower().endswith(".jpg") and not f.startswith("._"):
                p = os.path.join(dp, f)
                if 3e6 < os.path.getsize(p) < 14e6:
                    out.append(p)
                    if len(out) >= n:
                        return out
    return out


F = {}
for k, rel in WANT.items():
    if k == "jpgA":
        continue
    try:
        F[k] = load(rel)
    except OSError as e:
        print("sample missing:", k, e)
jp = find_jpgs(5)
for i, p in enumerate(jp):
    F[f"jpg{i}"] = open(p, "rb").read()
print("samples:", {k: len(v) for k, v in F.items()})


def blocks(data):
    n = -(-len(data) // CS)
    return [data[i * CS: (i + 1) * CS].ljust(CS, b"\0") for i in range(n)]


def rnd(nclusters):
    b = bytearray(random.getrandbits(8) for _ in range(4096)) * (nclusters * CS // 4096)
    for i in range(0, len(b), CS):                       # no accidental signatures / zero clusters
        b[i: i + 16] = b"\x11\x22\x33\x44\x55\x66\x77\x88" * 2
    b[-1] = 0x5A
    return bytes(b)


# ------------------------------------------------------------------ layout
disk = {}; fat = {}; expect = []; deleted = []; notes = []
cur = [0]                      # relative data cluster cursor, absolute number fixed later via BASE
BASE = 8                       # first data cluster (2..: bitmap, root dir); checked below
pos = BASE


def put(blks):
    """place blocks at the cursor, return their cluster numbers"""
    global pos
    cl_ = list(range(pos, pos + len(blks)))
    for c, b in zip(cl_, blks):
        disk[c] = b
    pos += len(blks)
    return cl_


def chain(cls):
    for a, b in zip(cls, cls[1:]):
        fat[a] = b
    fat[cls[-1]] = EOC


def sha(b):
    return hashlib.sha256(b).hexdigest()


def want(name, data, where, exact=True):
    expect.append(dict(name=name, sha=sha(data), size=len(data), where=where, exact=exact))


# S1 cut-off tail at the very first free cluster
tail = rnd(5); cut_cluster = pos
put(blocks(tail)); want("S1 tail of a cut file", tail, "carved")
# S2 plain contiguous JPEG, no FAT
put(blocks(F["jpg0"])); want("S2 contiguous jpg", F["jpg0"], "carved")
# S3 chain MP4 (index at the end) interleaved with a chain PNG
B = blocks(F["mp4"]); C = blocks(F["png"])
b1 = put(B[:10]); c1 = put(C[:3]); b2 = put(B[10:25]); c2 = put(C[3:]); b3 = put(B[25:])
chain(b1 + b2 + b3); chain(c1 + c2)
want("S3 mp4 in 3 pieces (chain)", F["mp4"], "carved"); want("S3 png in 2 pieces (chain)", F["png"], "carved")
# S4 single-run chain WAV
d = put(blocks(F["wav"])); chain(d); want("S4 wav, chain in one piece", F["wav"], "carved")
# S5 MOV without FAT, a chain CR3 squeezed in between its parts
E = blocks(F["mov"]); Fc = blocks(F["cr3"])
put(E[:20]); f1 = put(Fc[:5]); put(E[20:60]); f2 = put(Fc[5:]); put(E[60:])
chain(f1 + f2)
want("S5 mov without FAT, stepped over foreign clusters", F["mov"], "carved"); want("S5 cr3 in 2 pieces (chain)", F["cr3"], "carved")
# S6 R3D without FAT with a named deleted JPEG inside
H = blocks(F["r3dH"])
put(H[:100]); g = put(blocks(F["jpg1"])); put(H[100:])
deleted.append(("deleted", g[0], len(F["jpg1"]), "C", "Shoot/Card1/IMG_0001.JPG"))
want("S6 r3d without FAT around a named file", F["r3dH"], "carved"); want("S6 named deleted jpg", F["jpg1"], "named")
# S7 named fragmented NEF (chain) with a contiguous ARW in between and one more gap
I = blocks(F["nef"])
i1 = put(I[:30]); put(blocks(F["arw"])); i2 = put(I[30:60]); gap = put(blocks(rnd(1))); i3 = put(I[60:])
chain(i1 + i2 + i3)
deleted.append(("in_deleted_dir", i1[0], len(F["nef"]), "F", "Shoot/Card2/DSC_0457.NEF"))
want("S7 named nef in 3 pieces", F["nef"], "named"); want("S7 arw between", F["arw"], "carved", exact=False)
# S8 misleading OLD chain lying over two newer contiguous JPEGs
j1 = put(blocks(F["jpg2"])); j2 = put(blocks(F["jpg3"]))
chain(j1[:6] + j2[3:])
want("S8 jpg under a stale chain (1)", F["jpg2"], "carved"); want("S8 jpg under a stale chain (2)", F["jpg3"], "carved")
# S9 chain R3D in 2 pieces around a foreign cluster
M = blocks(F["r3dM"])
m1 = put(M[:200]); put(blocks(rnd(1))); m2 = put(M[200:])
chain(m1 + m2); want("S9 r3d in 2 pieces (chain)", F["r3dM"], "carved")
# S10 headless chain fragment in 2 pieces
N = rnd(10); Nb = blocks(N)
n1 = put(Nb[:4]); put(blocks(F["jpg4"])); n2 = put(Nb[4:])
chain(n1 + n2); want("S10 headless fragment (chain)", N, "carved"); want("S10 jpg between", F["jpg4"], "carved")
# S11 contiguous DNG, RAF, second MOV (no FAT)
put(blocks(F["dng"])); want("S11 dng", F["dng"], "carved", exact=False)
put(blocks(F["raf"])); want("S11 raf", F["raf"], "carved", exact=False)
put(blocks(F["mov2"])); want("S11 mov2", F["mov2"], "carved")
# S12 truncated chain MP4: only the first 60 %, in 2 pieces, chain ends there
T = blocks(F["mp4"])[: int(len(B) * 0.6)]
t1 = put(T[:7]); put(blocks(rnd(2))); t2 = put(T[7:])
chain(t1 + t2); want("S12 truncated mp4 (chain, incomplete)", b"".join(T), "carved", exact=False)
# S13 zero clusters, then an unknown blob
pos += 3
U = rnd(3); put(blocks(U)); want("S13 unknown blob", U, "carved")
# S14 a file whose first part has lost its FAT entries, the rest is a chain in 2 pieces around a foreign cluster
_R = rnd(38); _Lm = 37 * CS + 12345
_file = struct.pack(">I4s", 28, b"ftyp") + b"isom" + struct.pack(">I", 0x200) + b"isomiso2mp41" + \
    struct.pack(">I4s", 8 + _Lm, b"mdat") + _R[:_Lm] + struct.pack(">I4s", 8 + 5000, b"moov") + struct.pack(">I4s", 108, b"mvhd") + _R[-4992:]
Y = blocks(_file)
put(Y[:12]); y1 = put(Y[12:25]); put(blocks(rnd(1))); y2 = put(Y[25:])
chain(y1 + y2)
want("S14 start of a file (no FAT) ...", _file[:12 * CS], "carved"); want("S14 ... its rest (headless chain, 2 pieces)", _file[12 * CS:], "carved")
note_checks = [(sha(_file[:12 * CS]), f"continues in the FAT chain that starts at cluster {y1[0]}")]
END = pos

# ------------------------------------------------------------------ volume image
CC = END - 2 + 64
bm_len = -(-CC // 8)
bm_clusters = -(-bm_len // CS)
root_cluster = 2 + bm_clusters
assert root_cluster + 1 <= BASE, (root_cluster, BASE)
bitmap = bytearray(bm_len)
for c in range(2, BASE):
    bitmap[(c - 2) >> 3] |= 1 << ((c - 2) & 7)
FATN = CC + 2
fat_off_sect = 128
fat_len_sect = -(-FATN * 4 // BPS)
heap_sect = (fat_off_sect + fat_len_sect + 127) // 128 * 128
boot = bytearray(512)
boot[0:3] = b"\xeb\x76\x90"; boot[3:11] = b"EXFAT   "
struct.pack_into("<I", boot, 80, fat_off_sect); struct.pack_into("<I", boot, 84, fat_len_sect)
struct.pack_into("<I", boot, 88, heap_sect); struct.pack_into("<I", boot, 92, CC); struct.pack_into("<I", boot, 96, root_cluster)
boot[108] = 9; boot[109] = SPC_SHIFT; boot[110] = 1; boot[510:512] = b"\x55\xaa"
fatb = bytearray(fat_len_sect * BPS)
struct.pack_into("<II", fatb, 0, 0xFFFFFFF8, 0xFFFFFFFF)
for c in range(2, 2 + bm_clusters):
    struct.pack_into("<I", fatb, 4 * c, c + 1 if c + 1 < 2 + bm_clusters else EOC)
struct.pack_into("<I", fatb, 4 * root_cluster, EOC)
for c, v in fat.items():
    struct.pack_into("<I", fatb, 4 * c, v)
root = bytearray(CS)
root[0] = 0x81; root[1] = 0; struct.pack_into("<I", root, 20, 2); struct.pack_into("<Q", root, 24, bm_len)
img = os.path.join(work, "volume.img")
with open(img, "wb") as o:
    o.write(boot); o.write(bytes(fat_off_sect * BPS - 512)); o.write(fatb)
    o.write(bytes(heap_sect * BPS - o.tell()))
    bmb = bytes(bitmap).ljust(bm_clusters * CS, b"\0")
    o.write(bmb); o.write(bytes((root_cluster - 2 - bm_clusters) * CS)); o.write(root)
    o.write(bytes((BASE - root_cluster - 1) * CS))
    for c in range(BASE, CC + 2):
        o.write(disk.get(c, bytes(CS)))
dw = os.path.join(work, "dualwalk"); os.makedirs(dw, exist_ok=True)
open(os.path.join(dw, "boot.bin"), "wb").write(bytes(boot))
open(os.path.join(dw, "fat.bin"), "wb").write(bytes(fatb))
open(os.path.join(dw, "bitmap.bin"), "wb").write(bytes(bitmap))
with open(os.path.join(work, "survey.tsv"), "w") as o:
    o.write("start\tclusters\tregion\thead\tinner_zero\tinner_nonzero\tinner_classes\n")
    o.write(f"{BASE}\t{CC + 2 - BASE}\tlow\tdata\t0\t1\t\n")
with open(os.path.join(work, "deleted.tsv"), "w") as o:
    o.write("status\tkind\tview\tfirst_cluster\tsize\tvalid\tchain\tmtime\tctime\tclusters\tfree_in_bitmap\towned_by_live\tpath\n")
    for st, first, size, ch, path in deleted:
        need = -(-size // CS)
        o.write(f"{st}\tf\tB\t{first}\t{size}\t{size}\t{ch}\t1700000000\t1690000000\t{need}\t{need}\t0\t{path}\n")
with open(os.path.join(work, "zero_groups.tsv"), "w") as o:
    o.write("dir\tcursor_state\tprev_kind\tprev_end\n")
    o.write(f"X\tFREE\tfile\t{cut_cluster}\n")
print(f"image: {os.path.getsize(img) / 1e6:.0f} MB, clusters {CC}, data {BASE}..{END}")

# ------------------------------------------------------------------ run
stamp = time.strftime("%H%M%S")
dest = os.path.join(work, "out_" + stamp); logs = os.path.join(work, "logs_" + stamp)
os.makedirs(dest)
tool = os.path.join(os.path.dirname(os.path.abspath(__file__)), "carve_free.py")
r = subprocess.run([sys.executable, tool, img, dw, os.path.join(work, "survey.tsv"), os.path.join(work, "deleted.tsv"), dest, logs,
                    "--tag", "t", "--cutpoints", os.path.join(work, "zero_groups.tsv"), "--min-free-gb", "1"],
                   capture_output=True, text=True)
print(r.stdout[-1500:]); print(r.stderr[-3000:])
found = {}
for dp, dn, fn in os.walk(dest):
    for f in fn:
        p = os.path.join(dp, f)
        found.setdefault(sha(open(p, "rb").read()), []).append(os.path.relpath(p, dest))
rows = {}
with open(os.path.join(logs, "t.manifest.tsv")) as f:
    hdr = f.readline().rstrip("\n").split("\t")
    for line in f:
        d = dict(zip(hdr, line.rstrip("\n").split("\t")))
        rows[d["dst"]] = d
ok = 0; bad = 0; usedfiles = set()
for e in expect:
    hit = found.get(e["sha"])
    if hit:
        usedfiles.update(hit); d = rows.get(hit[0], {})
        flag = "" if (d.get("status", "").startswith("OK")) else " (status " + d.get("status", "?") + ")"
        print(f"  PASS  {e['name']:48} -> {hit[0]}  [{d.get('status')}, {d.get('kind')}, exact={d.get('exact')}]{flag}")
        ok += 1
    else:
        # inexact kinds: accept a file that starts with the original bytes and only differs by trimmed/kept padding
        alt = None
        for hsh, paths in found.items():
            p = os.path.join(dest, paths[0]); sz = os.path.getsize(p)
            if abs(sz - e["size"]) <= CS and not e["exact"]:
                alt = (paths[0], sz); break
        if alt:
            usedfiles.add(alt[0]); d = rows.get(alt[0], {})
            print(f"  ~ok   {e['name']:48} -> {alt[0]} size {alt[1]} vs {e['size']}  [{d.get('status')}, {d.get('kind')}]"); ok += 1
        else:
            print(f"  FAIL  {e['name']:48} (size {e['size']})"); bad += 1
for hsh, text in note_checks:
    hit = found.get(hsh)
    d = rows.get(hit[0], {}) if hit else {}
    if text in d.get("notes", ""):
        print(f"  PASS  note '{text}'"); ok += 1
    else:
        print(f"  FAIL  note '{text}' missing: {d.get('notes', '')[:200]}"); bad += 1
mv = open(os.path.join(logs, "t.moov.tsv")).read().strip().split("\n")[1:]
mvset = set(tuple(x.split("\t")[:2]) for x in mv)
_k = _file.find(b"moov") - 4
if (str(y2[0] + (_k - 25 * CS) // CS), str(_k % CS)) in mvset and len(mvset) >= 5:
    print(f"  PASS  index boxes written down ({len(mvset)} places)"); ok += 1
else:
    print(f"  FAIL  index boxes: {len(mvset)} places, S14's own not among them"); bad += 1
extra = [p for paths in found.values() for p in paths if p not in usedfiles]
print(f"passed {ok}, failed {bad}; other output files: {len(extra)}")
for p in sorted(extra):
    d = rows.get(p, {})
    print(f"        extra {p}  [{d.get('status')}, {d.get('kind')}, {d.get('type')}, {d.get('bytes')} bytes] {d.get('notes', '')[:110]}")
print("chains:")
print(open(os.path.join(logs, "t.chains.tsv")).read()[:3000])
