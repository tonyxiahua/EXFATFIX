#!/usr/bin/python3
"""
clustermap.py - OFFLINE map of a cluster range: who owns what (live files, deleted entries, free runs).

  clustermap.py DUALWALK_DIR DELETED.tsv SURVEY.tsv START END [--min N]

Sources: dualwalk.tsv (live entries), deleted.tsv (deleted entries with their old extents),
free_survey.tsv (free runs with the classification of their first cluster). No device access.
"""
import os, sys, struct, mmap, time

dw, deleted, survey, START, END = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
MINN = 1
if "--min" in sys.argv: MINN = int(sys.argv[sys.argv.index("--min") + 1])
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


def ts(t):
    t = int(t); return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) if t else "-"


def alloc_count(s, n):
    a = s - 2; b = a + n
    v = int.from_bytes(bitmap[a >> 3: (b + 7) >> 3], "little") >> (a & 7)
    return bin(v & ((1 << n) - 1)).count("1")


segs = []
with open(os.path.join(dw, "dualwalk.tsv"), encoding="utf-8", errors="surrogateescape") as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        if p[1] not in ("f", "d"): continue
        first = int(p[2]); size = int(p[3])
        if first < 2: continue
        if p[1] == "d" and size == 0: size = CS
        rs = runs_of(first, size, p[7])
        for k, (s, n) in enumerate(rs):
            if s < END and s + n > START:
                segs.append((s, n, "LIVE" + ("d" if p[1] == "d" else " "), f"{p[7]} run{k + 1}/{len(rs)} c={ts(p[6])} m={ts(p[5])} size={size}  {p[11]}"))
with open(deleted, encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t")
    for line in f:
        p = line.rstrip("\n").split("\t")
        first = int(p[3]); size = int(p[4])
        if first < 2 or p[1] != "f": continue
        rs = runs_of(first, size, p[6])
        for k, (s, n) in enumerate(rs):
            if s < END and s + n > START:
                segs.append((s, n, "DEL  ", f"{p[6]} run{k + 1}/{len(rs)} c={ts(p[8])} m={ts(p[7])} size={size} [{p[0]}]  {p[12]}"))
with open(survey) as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        s = int(p[0]); n = int(p[1])
        if s < END and s + n > START:
            segs.append((s, n, "free ", f"head={p[3]} inner zero/nonzero={p[4]}/{p[5]} {p[6] if len(p) > 6 else ''}"))
segs.sort()
pos = START
for s, n, kind, txt in segs:
    if n < MINN and kind.startswith("LIVE"): continue
    if s > pos and kind != "DEL  ":
        print(f"  {pos:>9} +{s - pos:<8} ---- (nothing listed; allocated-in-bitmap={alloc_count(pos, s - pos)})")
    print(f"  {s:>9} +{n:<8} {n * CS / 1e9:8.2f}G {kind} bm_alloc={alloc_count(s, n):<7} {txt[:210]}")
    if kind != "DEL  ": pos = max(pos, s + n)
