#!/usr/bin/python3
"""
analyze_dualwalk2.py - offline analysis (v2: system areas + root read from boot.bin/rootdir.bin, wide run packing) of dualwalk.py output (touches no device).

  analyze_dualwalk.py <dualwalk_dir> <inventory.tsv> <out_dir>

Produces:
  need_raw.tsv        files that exist on disk (true and/or macOS view) but were NOT listed through the mounted file system
  only_in_mount.tsv   files the mounted file system listed that neither raw view contains
  crosslinks.tsv      pairs of entries that claim the same cluster
  clobbered.tsv       files that own a cluster which the macOS driver used as a (wrapped) directory cluster
  orphan_runs.tsv     runs of clusters marked allocated in the bitmap but owned by no file/dir in either view
  unalloc_refs.tsv    entries whose clusters are (partly) NOT marked allocated in the bitmap
  analysis.json       totals
"""
import os, sys, json, mmap, bisect, unicodedata, time

CS = 262144
P26 = 1 << 26
dw, inv_path, outdir = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(outdir, exist_ok=True)
t0 = time.time()


def log(m):
    print(f"[{time.time() - t0:6.1f}s] {m}", flush=True)


def unesc(s):
    if "\\" not in s:
        return s
    out = []; i = 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            n = s[i + 1]
            out.append({"t": "\t", "n": "\n", "r": "\r", "\\": "\\"}.get(n, "\\" + n)); i += 2
        else:
            out.append(c); i += 1
    return "".join(out)



# macOS stores characters that exFAT forbids as "Services for Macintosh" private-use code points.
# Map them back to what the mounted volume shows through POSIX (where the Finder's "/" is ":").
_SFM = {0xF000 + i: i for i in range(1, 0x20)}
_SFM.update({0xF020: ord('"'), 0xF021: ord('*'), 0xF022: ord(':'), 0xF023: ord('<'), 0xF024: ord('>'),
             0xF025: ord('?'), 0xF026: ord('\\'), 0xF027: ord('|'), 0xF028: ord(' '), 0xF029: ord('.')})


def sfm(s):
    return s.translate(_SFM)


def norm(p):
    return unicodedata.normalize("NFC", sfm(p))


boot = open(os.path.join(dw, "boot.bin"), "rb").read()
import struct
heap_off = struct.unpack_from("<I", boot, 88)[0]; cluster_count = struct.unpack_from("<I", boot, 92)[0]
bps = 1 << boot[108]; CS = bps << boot[109]
heap_byte = heap_off * bps
WRAP_FIRST = (((1 << 44) - heap_byte) + CS - 1) // CS + 2          # first cluster whose byte offset >= 2^44
SHIFT = (1 << 44) // CS                                            # cluster distance of the wrap
log(f"cluster size {CS}, clusters {cluster_count}, first wrapping cluster {WRAP_FIRST}, wrap shift {SHIFT}")

ff = open(os.path.join(dw, "fat.bin"), "rb")
fm = mmap.mmap(ff.fileno(), 0, access=mmap.ACCESS_READ)
FAT = memoryview(fm).cast("I")
bitmap = open(os.path.join(dw, "bitmap.bin"), "rb").read()
ROOT = struct.unpack_from("<I", boot, 96)[0]
VOLFLAGS = struct.unpack_from("<H", boot, 106)[0]
_rootdir = open(os.path.join(dw, "rootdir.bin"), "rb").read()
SYS = {}
for _i in range(0, len(_rootdir), 32):
    _t = _rootdir[_i]
    if _t == 0:
        break
    if _t in (0x81, 0x82):
        SYS.setdefault("<bitmap>" if _t == 0x81 else "<upcase>", (struct.unpack_from("<I", _rootdir, _i + 20)[0], struct.unpack_from("<Q", _rootdir, _i + 24)[0]))
log(f"root cluster {ROOT}, volume flags {VOLFLAGS:#x}, system entries {SYS}")


def runs_of(first, size, chain):
    """-> (list of (start, n), problem)"""
    if size <= 0 or first < 2:
        return [], None
    need = -(-size // CS)
    if first + 0 >= cluster_count + 2:
        return [], "first cluster out of range"
    if chain == "C":
        if first + need > cluster_count + 2:
            return [(first, cluster_count + 2 - first)], "run passes end of volume"
        return [(first, need)], None
    runs = []; c = first; start = first; cnt = 1; seen = 1
    while seen < need:
        nx = FAT[c]
        if nx >= 0xFFFFFFF8:
            runs.append((start, cnt)); return runs, f"chain ends after {seen} of {need} clusters"
        if nx < 2 or nx >= cluster_count + 2:
            runs.append((start, cnt)); return runs, f"bad FAT link {c}->{nx:#x} after {seen} of {need} clusters"
        if nx == c + 1:
            cnt += 1
        else:
            runs.append((start, cnt)); start = nx; cnt = 1
        c = nx; seen += 1
    runs.append((start, cnt))
    return runs, None


# ---------------------------------------------------------------- load raw walk
rows = []          # (view, kind, first, size, valid, mtime, chain, flags, path)
notes = []
with open(os.path.join(dw, "dualwalk.tsv"), encoding="utf-8", errors="surrogateescape") as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        if p[1] not in ("f", "d"):
            notes.append(p); continue
        rows.append((p[0], p[1], int(p[2]), int(p[3]), int(p[4]), int(p[5]), p[7], p[10], unesc(p[11])))
log(f"raw rows: {len(rows)}  notes: {len(notes)}")

tot = {}
for r in rows:
    k = f"{r[0]}_{r[1]}"
    t = tot.setdefault(k, [0, 0]); t[0] += 1
    if r[1] == "f": t[1] += r[3]
log("by view: " + json.dumps(tot))

# ---------------------------------------------------------------- load mounted-FS inventory
inv_files = {}; inv_dirs = {}; inv_other = []
with open(inv_path, encoding="utf-8", errors="surrogateescape") as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t", 5)
        if len(p) < 6:
            continue
        kind, ino, size, mtime, status, path = p
        path = norm(unesc(path))
        if kind == "f":
            inv_files[path] = (int(size) if size.isdigit() else -1, status)
        elif kind == "d":
            inv_dirs[path] = status
        else:
            inv_other.append((kind, status, path))
log(f"mounted inventory: files {len(inv_files)} dirs {len(inv_dirs)} other {len(inv_other)}")

raw_paths = {}
dups = 0
for i, r in enumerate(rows):
    k = norm(r[8])
    if k in raw_paths:
        dups += 1
    raw_paths.setdefault(k, []).append(i)

need = open(os.path.join(outdir, "need_raw.tsv"), "w", encoding="utf-8", errors="surrogateescape")
need.write("reason\tview\tfirst_cluster\tsize\tvalid\tmtime\tchain\tflags\tpath\n")
nr = dict(files=0, bytes=0, by_reason={})
size_mismatch = 0
for i, r in enumerate(rows):
    view, kind, first, size, valid, mtime, chain, flags, path = r
    if kind != "f":
        continue
    k = norm(path)
    got = inv_files.get(k)
    if got is not None and got[1] == "ok":
        if got[0] != size:
            size_mismatch += 1
            reason = f"size differs (mounted {got[0]})"
        else:
            continue
    else:
        top = path.split("/", 1)[0]
        if got is not None:
            reason = "mounted FS error: " + got[1]
        elif view == "T":
            reason = "true view only (invisible on macOS)"
        elif view == "M":
            reason = "macOS view only, directory unreadable through macOS"
        else:
            reason = "not listed by mounted FS"
    nr["files"] += 1; nr["bytes"] += size
    b = nr["by_reason"].setdefault(reason.split(" (mounted")[0], [0, 0]); b[0] += 1; b[1] += size
    need.write(f"{reason}\t{view}\t{first}\t{size}\t{valid}\t{mtime}\t{chain}\t{flags}\t{path}\n")
need.close()
log(f"need raw extraction: {nr['files']} files, {nr['bytes'] / 1e9:.2f} GB; duplicates of one path in raw walk: {dups}; size mismatches: {size_mismatch}")
for k, v in sorted(nr["by_reason"].items(), key=lambda kv: -kv[1][1]):
    log(f"    {v[0]:>8} files {v[1] / 1e9:>10.2f} GB  {k}")

oim = open(os.path.join(outdir, "only_in_mount.tsv"), "w", encoding="utf-8", errors="surrogateescape")
n_oim = 0; b_oim = 0
for k, (size, status) in inv_files.items():
    if k not in raw_paths:
        n_oim += 1; b_oim += max(size, 0)
        oim.write(f"{size}\t{status}\t{k}\n")
oim.close()
log(f"listed by mounted FS but in neither raw view: {n_oim} files, {b_oim / 1e9:.2f} GB")

# ---------------------------------------------------------------- cluster ownership
log("building cluster runs ...")
packed = []            # start<<48 | n<<21 | row index
prob_rows = []
ref_clusters = 0
seen_alias = {}
aliases = 0
for i, r in enumerate(rows):
    view, kind, first, size, valid, mtime, chain, flags, path = r
    if size <= 0 or first < 2:
        continue
    key = (first, size, kind)
    if key in seen_alias:           # same object reachable under two names (e.g. wrapped dir that mirrors a real one)
        aliases += 1
        continue
    seen_alias[key] = i
    rs, prob = runs_of(first, size, chain)
    if prob:
        prob_rows.append((i, prob))
    for s, n in rs:
        packed.append((s << 64) | (n << 32) | i); ref_clusters += n
# system areas: bitmap (FAT chained from cluster 2), upcase, root
sysruns = []
for name, (first, ln) in SYS.items():
    rs, _ = runs_of(first, ln, "F"); sysruns += [(s, n, name) for s, n in rs]
_rr = []; _c = ROOT
while 2 <= _c < cluster_count + 2 and len(_rr) < 4096:
    _rr.append(_c); _c = FAT[_c]
ROOT_CLUSTERS = _rr
sysruns += [(c, 1, "<root>") for c in _rr]
log(f"root directory clusters: {_rr[:8]}{' ...' if len(_rr) > 8 else ''}")
log(f"runs: {len(packed)}  referenced clusters: {ref_clusters} ({ref_clusters * CS / 1e12:.3f} TB)  chain problems: {len(prob_rows)}  aliases skipped: {aliases}")
packed.sort()
starts = [p >> 64 for p in packed]


def owner_of(c):
    j = bisect.bisect_right(starts, c) - 1
    res = []
    k = j
    while k >= 0 and k > j - 64:
        p = packed[k]; s = p >> 64; n = (p >> 32) & 0xFFFFFFFF
        if s <= c < s + n:
            res.append(p & 0xFFFFFFFF)
        k -= 1
    return res


with open(os.path.join(outdir, "chain_problems.tsv"), "w", encoding="utf-8", errors="surrogateescape") as f:
    f.write("problem\tview\tkind\tfirst\tsize\tchain\tpath\n")
    for i, prob in prob_rows:
        r = rows[i]
        f.write(f"{prob}\t{r[0]}\t{r[1]}\t{r[2]}\t{r[3]}\t{r[6]}\t{r[8]}\n")

# cross links
xl = open(os.path.join(outdir, "crosslinks.tsv"), "w", encoding="utf-8", errors="surrogateescape")
xl.write("overlap_start\toverlap_clusters\tA_view\tA_kind\tA_first\tA_size\tA_mtime\tA_path\tB_view\tB_kind\tB_first\tB_size\tB_mtime\tB_path\n")
n_x = 0; x_clusters = 0
cur_end = 0; cur_idx = -1
MASK27 = 0xFFFFFFFF; MASK21 = 0xFFFFFFFF
for p in packed:
    s = p >> 64; n = (p >> 32) & MASK27; i = p & MASK21
    if s < cur_end and i != cur_idx:
        ov = min(cur_end, s + n) - s
        a = rows[cur_idx]; b = rows[i]
        n_x += 1; x_clusters += ov
        xl.write(f"{s}\t{ov}\t{a[0]}\t{a[1]}\t{a[2]}\t{a[3]}\t{a[5]}\t{a[8]}\t{b[0]}\t{b[1]}\t{b[2]}\t{b[3]}\t{b[5]}\t{b[8]}\n")
    if s + n > cur_end:
        cur_end = s + n; cur_idx = i
xl.close()
log(f"cross-linked run pairs: {n_x}  ({x_clusters} clusters, {x_clusters * CS / 1e9:.2f} GB)")

# reference bitmap
log("building reference bitmap ...")
ref = bytearray(len(bitmap))


def mark(s, n):
    a = s - 2; b = a + n                # bit range [a, b)
    if b > len(ref) * 8:
        b = len(ref) * 8
    while a < b and (a & 7):
        ref[a >> 3] |= 1 << (a & 7); a += 1
    nb = (b - a) >> 3
    if nb > 0:
        ref[a >> 3: (a >> 3) + nb] = b"\xff" * nb; a += nb * 8
    while a < b:
        ref[a >> 3] |= 1 << (a & 7); a += 1


for p in packed:
    mark(p >> 64, (p >> 32) & MASK27)
for s, n, name in sysruns:
    mark(s, n)
A = int.from_bytes(bitmap, "little"); R = int.from_bytes(ref, "little")
orphan = A & ~R; unalloc = R & ~A
n_alloc = bin(A).count("1"); n_ref = bin(R).count("1"); n_orph = bin(orphan).count("1"); n_un = bin(unalloc).count("1")
log(f"bitmap allocated {n_alloc} ({n_alloc * CS / 1e12:.3f} TB); referenced {n_ref} ({n_ref * CS / 1e12:.3f} TB)")
log(f"allocated but owned by nobody (orphans): {n_orph} clusters = {n_orph * CS / 1e9:.2f} GB")
log(f"referenced but NOT marked allocated     : {n_un} clusters = {n_un * CS / 1e9:.2f} GB")


def bit_runs(x, nbytes):
    b = x.to_bytes(nbytes, "little")
    runs = []; start = None; i = 0; nb = len(b)
    while i < nb:
        v = b[i]
        if v == 0:
            if start is not None:
                runs.append((start, i * 8 - start)); start = None
            # skip zero bytes fast
            j = i + 1
            while j < nb and b[j] == 0:
                j += 1
            i = j; continue
        if v == 0xFF:
            if start is None:
                start = i * 8
            i += 1; continue
        for k in range(8):
            if v & (1 << k):
                if start is None:
                    start = i * 8 + k
            elif start is not None:
                runs.append((start, i * 8 + k - start)); start = None
        i += 1
    if start is not None:
        runs.append((start, nb * 8 - start))
    return [(s + 2, n) for s, n in runs]


oruns = bit_runs(orphan, len(bitmap))
with open(os.path.join(outdir, "orphan_runs.tsv"), "w") as f:
    f.write("start_cluster\tclusters\tbytes\tregion\n")
    for s, n in oruns:
        f.write(f"{s}\t{n}\t{n * CS}\t{'HIGH' if s >= WRAP_FIRST else 'low'}\n")
big = sorted(oruns, key=lambda r: -r[1])[:15]
log(f"orphan runs: {len(oruns)}; orphan clusters beyond the 16 TiB line: {sum(n for s, n in oruns if s >= WRAP_FIRST)}; largest: {[(s, n, round(n * CS / 1e9, 2)) for s, n in big]}")

uruns = bit_runs(unalloc, len(bitmap))
with open(os.path.join(outdir, "unalloc_refs.tsv"), "w", encoding="utf-8", errors="surrogateescape") as f:
    f.write("start_cluster\tclusters\towner_view\towner_kind\towner_first\towner_size\towner_mtime\towner_path\n")
    owners = {}
    for s, n in uruns:
        for i in owner_of(s)[:1]:
            r = rows[i]
            f.write(f"{s}\t{n}\t{r[0]}\t{r[1]}\t{r[2]}\t{r[3]}\t{r[5]}\t{r[8]}\n")
            o = owners.setdefault(i, 0); owners[i] = o + n
log(f"unallocated-but-referenced runs: {len(uruns)}, distinct owning entries: {len(owners)}")
with open(os.path.join(outdir, "unalloc_owners.tsv"), "w", encoding="utf-8", errors="surrogateescape") as f:
    f.write("unalloc_clusters\tview\tkind\tfirst\tsize\tmtime\tpath\n")
    for i, n in sorted(owners.items(), key=lambda kv: -kv[1]):
        r = rows[i]
        f.write(f"{n}\t{r[0]}\t{r[1]}\t{r[2]}\t{r[3]}\t{r[5]}\t{r[8]}\n")

# ---------------------------------------------------------------- wrapped directory clusters -> who owns the place the macOS driver wrote to
cl = open(os.path.join(outdir, "clobbered.tsv"), "w", encoding="utf-8", errors="surrogateescape")
cl.write("dir_path\tdir_view\tdir_cluster\twrapped_cluster_or_offset\twrapped_alloc\towner_view\towner_kind\towner_first\towner_size\towner_mtime\towner_path\n")
n_hi_dirs = 0; n_hi_dir_clusters = 0; n_owned = 0; n_sys = 0
hi_dir_list = [("", "B", ROOT, len(ROOT_CLUSTERS) * CS, "F")]
for r in rows:
    if r[1] == "d":
        hi_dir_list.append((r[8], r[0], r[2], r[3], r[6]))
for path, view, first, size, chain in hi_dir_list:
    rs, prob = runs_of(first, size or CS, chain)
    cls = [c for s, n in rs for c in range(s, s + min(n, 4096))]
    hi = [c for c in cls if c >= WRAP_FIRST]
    if not hi:
        continue
    n_hi_dirs += 1
    for c in hi:
        n_hi_dir_clusters += 1
        off = heap_byte + (c - 2) * CS - (1 << 44)
        if off < heap_byte:
            n_sys += 1
            cl.write(f"{path}\t{view}\t{c}\tSYSTEM-AREA byte {off}\t-\t-\t-\t-\t-\t-\t-\n")
            continue
        w = (off - heap_byte) // CS + 2
        al = (bitmap[(w - 2) >> 3] >> ((w - 2) & 7)) & 1
        own = owner_of(w)
        if not own:
            cl.write(f"{path}\t{view}\t{c}\t{w}\t{al}\t-\t-\t-\t-\t-\t(no owner)\n")
        for i in own:
            o = rows[i]; n_owned += 1
            cl.write(f"{path}\t{view}\t{c}\t{w}\t{al}\t{o[0]}\t{o[1]}\t{o[2]}\t{o[3]}\t{o[5]}\t{o[8]}\n")
cl.close()
log(f"directories with clusters beyond the 16 TiB line: {n_hi_dirs} ({n_hi_dir_clusters} clusters); wrapped locations owned by some file: {n_owned}; wrapping into the system area: {n_sys}")

json.dump(dict(by_view=tot, need_raw=nr, only_in_mount=[n_oim, b_oim], crosslinks=[n_x, x_clusters], alloc=n_alloc, referenced=n_ref,
               orphan_clusters=n_orph, unalloc_ref_clusters=n_un, orphan_runs=len(oruns), hi_dirs=n_hi_dirs,
               hi_dir_clusters=n_hi_dir_clusters, wrapped_owned=n_owned, wrapped_system=n_sys, chain_problems=len(prob_rows),
               aliases=aliases, size_mismatch=size_mismatch, notes=len(notes), root=ROOT, volume_flags=VOLFLAGS, system=SYS, wrap_first=WRAP_FIRST),
          open(os.path.join(outdir, "analysis.json"), "w"), indent=1, ensure_ascii=False)
log("done")
