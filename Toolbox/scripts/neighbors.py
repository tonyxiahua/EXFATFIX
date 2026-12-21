#!/usr/bin/python3
"""
neighbors.py - offline: what lies right after each high (>= 16 TiB) directory cluster?

  neighbors.py DUALWALK_DIR SURVEY.tsv [N_SEGMENTS] [--only SUBSTR]...

For each directory whose first cluster is beyond the wrap line, print the following segments on disk:
allocated (owner path + creation time of the owner) or free (survey classification of the hole).
"""
import os, sys, struct, mmap, bisect, time

dw, survey = sys.argv[1], sys.argv[2]
NSEG = 14; only = []
a = sys.argv[3:]
while a:
    if a[0] == "--only": only.append(a[1]); a = a[2:]
    else: NSEG = int(a[0]); a = a[1:]

boot = open(os.path.join(dw, "boot.bin"), "rb").read()
heap = struct.unpack_from("<I", boot, 88)[0] * (1 << boot[108]); cc = struct.unpack_from("<I", boot, 92)[0]
CS = (1 << boot[108]) << boot[109]
WRAP_FIRST = (((1 << 44) - heap) + CS - 1) // CS + 2
ff = open(os.path.join(dw, "fat.bin"), "rb"); FAT = memoryview(mmap.mmap(ff.fileno(), 0, access=mmap.ACCESS_READ)).cast("I")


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


def ts(t):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(t)) if t else "-"


rows = []; segs = []          # segs: (start, n, row index)
with open(os.path.join(dw, "dualwalk.tsv"), encoding="utf-8", errors="surrogateescape") as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        i = len(rows)
        rows.append((p[0], p[1], int(p[2]), int(p[3]), int(p[5]), int(p[6]), p[11]))
        if int(p[2]) >= 2 and (int(p[3]) > 0):
            for s, n in runs_of(int(p[2]), int(p[3]), p[7]):
                if s + n > WRAP_FIRST - 4096:
                    segs.append((s, n, i))
holes = []
with open(survey) as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        if int(p[0]) + int(p[1]) > WRAP_FIRST - 4096:
            holes.append((int(p[0]), int(p[1]), p[3], p[4], p[5], p[6]))
allseg = sorted([(s, n, "A", i) for s, n, i in segs] + [(s, n, "F", j) for j, (s, n, *_r) in enumerate(holes)])
starts = [x[0] for x in allseg]

dirs = sorted((r[2], r[5], r[6]) for r in rows if r[1] == "d" and r[2] >= WRAP_FIRST)
for first, ct, path in dirs:
    if only and not any(o in path for o in only):
        continue
    print(f"\n=== {path}   dir cluster {first}   created {ts(ct)}")
    j = bisect.bisect_right(starts, first)
    pos = first + 1; shown = 0
    while j < len(allseg) and shown < NSEG:
        s, n, kind, k = allseg[j]
        if s + n <= pos:
            j += 1; continue
        if s > pos:
            print(f"    {pos:>9} +{s - pos:<8} ?? gap (not free, not owned)")
        if kind == "A":
            r = rows[k]
            print(f"    {s:>9} +{n:<8} {n * CS / 1e9:8.2f} GB  ALLOC {r[0]} {'dir ' if r[1] == 'd' else ''}created {ts(r[5])} mtime {ts(r[4])}  {r[6]}")
        else:
            h = holes[k]
            print(f"    {s:>9} +{n:<8} {n * CS / 1e9:8.2f} GB  FREE  head={h[2]}  inner zero/nonzero={h[3]}/{h[4]} {h[5] if h[5] != '{}' else ''}")
        pos = s + n; j += 1; shown += 1
