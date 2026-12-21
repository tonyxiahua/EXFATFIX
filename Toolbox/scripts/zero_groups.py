#!/usr/bin/python3
"""
zero_groups.py - OFFLINE (no device access). Where should the data of zero-length files be?

  zero_groups.py DUALWALK_DIR SURVEY.tsv OUT_DIR

A volume that is filled front to back stores files in the order they are written, and directory entries
are appended in the same order. So the data of a zero-length entry is expected right after the data of
the entry written before it in the same directory (or right after the directory's own cluster when it
is the first entry). For each run of consecutive zero-length file entries this writes one line with that
"cursor" position, what the bitmap / the live file list / the free-space survey say about it, and the
position of the next non-empty entry.
"""
import os, sys, struct, mmap, bisect, time, json, collections

dw, survey, outdir = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(outdir, exist_ok=True)
boot = open(os.path.join(dw, "boot.bin"), "rb").read()
cc = struct.unpack_from("<I", boot, 92)[0]
CS = (1 << boot[108]) << boot[109]
ff = open(os.path.join(dw, "fat.bin"), "rb"); FAT = memoryview(mmap.mmap(ff.fileno(), 0, access=mmap.ACCESS_READ)).cast("I")
bitmap = open(os.path.join(dw, "bitmap.bin"), "rb").read()


def runs_of(first, size, chain):
    if size <= 0 or first < 2 or first >= cc + 2:
        return []
    need = -(-size // CS)
    if chain == "C":
        return [(first, min(need, cc + 2 - first))]
    runs = []; c = first; start = first; cnt = 1; seen = 1
    while seen < need:
        nx = FAT[c]
        if nx >= 0xFFFFFFF8 or nx < 2 or nx >= cc + 2:
            break
        if nx == c + 1: cnt += 1
        else: runs.append((start, cnt)); start = nx; cnt = 1
        c = nx; seen += 1
    runs.append((start, cnt))
    return runs


def allocated(c):
    a = c - 2
    return bool(bitmap[a >> 3] >> (a & 7) & 1) if 0 <= a < cc else True


rows = []                      # (view, kind, first, size, mtime, ctime, chain, parent, path)
by_parent = collections.OrderedDict()
seg_s = []; seg_e = []; seg_i = []
dir_of_cluster = {}
with open(os.path.join(dw, "dualwalk.tsv"), encoding="utf-8", errors="surrogateescape") as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        if p[1] not in ("f", "d"):
            continue
        i = len(rows)
        first = int(p[2]); size = int(p[3]); par = int(p[9])
        if p[1] == "d" and size == 0: size = CS
        rs = runs_of(first, size, p[7])
        rows.append((p[0], p[1], first, int(p[3]), int(p[5]), int(p[6]), p[7], par, p[11], rs[-1][0] + rs[-1][1] if rs else 0))
        by_parent.setdefault(par, []).append(i)
        if p[1] == "d": dir_of_cluster[first] = i
        for s, n in rs:
            seg_s.append(s); seg_e.append(s + n); seg_i.append(i)
order = sorted(range(len(seg_s)), key=lambda k: seg_s[k])
seg_s = [seg_s[k] for k in order]; seg_e = [seg_e[k] for k in order]; seg_i = [seg_i[k] for k in order]


def owner(c):
    j = bisect.bisect_right(seg_s, c) - 1
    # a few overlapping (cross-linked) extents exist; look back a little
    for k in range(j, max(-1, j - 4), -1):
        if seg_s[k] <= c < seg_e[k]:
            return seg_i[k]
    return None


free = []                      # (start, n, region, head, inner_zero, inner_nonzero)
with open(survey) as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        free.append((int(p[0]), int(p[1]), p[2], p[3], int(p[4]), int(p[5])))
free.sort(); free_s = [x[0] for x in free]


def free_run(c):
    j = bisect.bisect_right(free_s, c) - 1
    if j >= 0 and free[j][0] <= c < free[j][0] + free[j][1]:
        return free[j]
    return None


def ts(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) if t else "-"


def esc(s):
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


out = open(os.path.join(outdir, "zero_groups.tsv"), "w", encoding="utf-8", errors="surrogateescape")
out.write("dir\tn_zero\tn_media\tflagsC\tfirst_name\tlast_name\tctime_first\tctime_last\tprev_kind\tprev_end\tprev_size\tnext_start\tgap\tcursor_state\tfree_run_start\tfree_run_len\tfree_head\tprev_path\tnext_path\n")
outf = open(os.path.join(outdir, "zero_files.tsv"), "w", encoding="utf-8", errors="surrogateescape")
outf.write("group\tidx_in_group\tchain\tmtime\tctime\tpath\n")
MEDIA = {'mp4', 'mov', 'jpg', 'jpeg', 'cr3', 'cr2', 'r3d', 'nef', 'arw', 'raf', 'dng', 'mxf', 'wav', 'braw', 'heic', 'png', 'tif', 'tiff', 'psd',
         'mts', 'avi', 'insv', 'lrv', 'thm', 'aif', 'mp3', 'm4a', 'gif', 'webp', 'pdf', 'zip', 'drp', 'aac', 'srt', 'xml', 'rmd', 'nev', 'hif'}
stats = collections.Counter(); gid = 0
state_bytes = collections.Counter()
for par, idxs in by_parent.items():
    drow = rows[dir_of_cluster[par]] if par in dir_of_cluster else None
    dpath = drow[8] if drow else ""
    cursor = par + 1; prev_kind = "dir"; prev_path = dpath; prev_size = 0
    k = 0; n = len(idxs)
    while k < n:
        r = rows[idxs[k]]
        if not (r[1] == "f" and r[3] == 0):
            if r[9]:
                cursor = r[9]; prev_kind = "file" if r[1] == "f" else "subdir"; prev_path = r[8]; prev_size = r[3]
            k += 1; continue
        j = k
        while j < n and rows[idxs[j]][1] == "f" and rows[idxs[j]][3] == 0:
            j += 1
        grp = [rows[idxs[m]] for m in range(k, j)]
        nxt = None
        for m in range(j, n):
            if rows[idxs[m]][9]:
                nxt = rows[idxs[m]]; break
        nmedia = sum(1 for g in grp if not os.path.basename(g[8]).startswith("._") and g[8].rsplit(".", 1)[-1].lower() in MEDIA)
        nC = sum(1 for g in grp if g[6] == "C")
        fr = free_run(cursor)
        if fr:
            state = "FREE"
        elif not allocated(cursor):
            state = "free-nosurvey"
        else:
            o = owner(cursor)
            state = "OWNED:" + (rows[o][8] if o is not None else "?")
        gid += 1
        nstart = nxt[2] if nxt else 0
        out.write(f"{esc(dpath)}\t{len(grp)}\t{nmedia}\t{nC}\t{esc(os.path.basename(grp[0][8]))}\t{esc(os.path.basename(grp[-1][8]))}\t{ts(grp[0][5])}\t{ts(grp[-1][5])}\t{prev_kind}\t{cursor}\t{prev_size}\t{nstart}\t{(nstart - cursor) if nstart else ''}\t{esc(state[:160])}\t{fr[0] if fr else ''}\t{fr[1] if fr else ''}\t{fr[3] if fr else ''}\t{esc(prev_path)}\t{esc(nxt[8]) if nxt else ''}\n")
        for q, g in enumerate(grp):
            outf.write(f"{gid}\t{q}\t{g[6]}\t{g[4]}\t{g[5]}\t{esc(g[8])}\n")
        st = "FREE" if fr else ("OWNED" if state.startswith("OWNED") else state)
        stats[(st, "media" if nmedia else "other")] += len(grp)
        stats[("groups", st)] += 1
        k = j
out.close(); outf.close()
print("groups:", gid)
for k, v in sorted(stats.items(), key=lambda x: str(x)):
    print("  ", k, v)
