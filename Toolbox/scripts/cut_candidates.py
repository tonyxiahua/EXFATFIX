#!/usr/bin/python3
"""
cut_candidates.py - which still existing files look CUT OFF, and what lies behind the cut?   (snapshot only, no disk I/O)

  cut_candidates.py DUALWALK_DIR OUT.tsv

A file is a candidate when its length is a whole number of clusters and the cluster behind its last one is free.
For every candidate the old FAT tells what follows the cut point P:
  zero      free clusters whose FAT entries are empty, counted up to the first cluster that is allocated or has a FAT entry
  chain     a FAT chain that starts in free space at P, or right behind the empty stretch (clusters, pieces, how it ends)
OUT.tsv: path size clusters chain_flag last_cluster cut_point zero_stretch stop_kind chain_head chain_clusters chain_runs chain_end
"""
import os, sys, mmap, pickle, collections

dw, outp = sys.argv[1], sys.argv[2]
CS = 262144
ff = open(os.path.join(dw, "fat.bin"), "rb")
FAT = memoryview(mmap.mmap(ff.fileno(), 0, access=mmap.ACCESS_READ)).cast("I")
NF = len(FAT)
bm = open(os.path.join(dw, "bitmap.bin"), "rb").read()
CC = len(bm) * 8


def alloc(c):
    i = c - 2
    return i < 0 or i >= CC or (bm[i >> 3] >> (i & 7)) & 1


chains = pickle.load(open(os.path.join(dw, "chains_cache.pkl"), "rb"))
bych = {ch[0]: ch for ch in chains}
inchain = {}                      # first cluster of every run of every chain -> head   (to recognise "middle of a chain")
for ch in chains:
    for s, n in ch[1]:
        inchain[s] = ch[0]


def unesc(s):
    if "\\" not in s:
        return s
    out = []; i = 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            out.append({"t": "\t", "n": "\n", "r": "\r", "\\": "\\"}.get(s[i + 1], "\\" + s[i + 1])); i += 2
        else:
            out.append(c); i += 1
    return "".join(out)


def last_cluster(first, size, nofat):
    need = -(-size // CS)
    if nofat:
        return first + need - 1, need
    c = first; seen = 1
    while seen < need:
        nx = FAT[c]
        if nx >= 0xFFFFFFF8 or nx < 2 or nx >= NF:
            break
        c = nx; seen += 1
    return c, seen


out = open(outp, "w", encoding="utf-8", errors="surrogateescape")
out.write("path\tsize\tclusters\tchain_flag\tlast_cluster\tcut_point\tzero_stretch\tstop_kind\tchain_head\tchain_clusters\tchain_runs\tchain_end\n")
ST = collections.Counter(); seen_first = set()
with open(os.path.join(dw, "dualwalk.tsv"), encoding="utf-8", errors="surrogateescape") as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        if p[1] != "f" or p[0] not in ("T", "B"):
            continue
        first = int(p[2]); size = int(p[3])
        if size <= 0 or first < 2 or first in seen_first:
            continue
        ST["files"] += 1
        if size % CS:
            continue
        seen_first.add(first)
        ST["aligned_size"] += 1
        L, got = last_cluster(first, size, p[7] == "C")
        P = L + 1
        if alloc(P):
            ST["aligned_but_next_allocated"] += 1
            continue
        # empty stretch
        c = P
        while not alloc(c) and FAT[c] == 0 and c - P < 4_000_000:
            c += 1
        z = c - P
        if alloc(c):
            stop = "allocated"
        elif c in bych:
            stop = "chain_head"
        elif FAT[c] >= 0xFFFFFFF8:
            stop = "eoc_cluster"
        else:
            stop = "inside_chain" if FAT[c] else "limit"
        ch = bych.get(c)
        ST["candidates"] += 1; ST["live_bytes"] += size; ST["zero_clusters"] += z
        ST["stop_" + stop] += 1
        if ch:
            ST["chain_clusters"] += ch[3]
        out.write(f"{p[11]}\t{size}\t{got}\t{p[7]}\t{L}\t{P}\t{z}\t{stop}\t{c if ch else ''}\t{ch[3] if ch else ''}\t{len(ch[1]) if ch else ''}\t{ch[2] if ch else ''}\n")
out.close()
for k in sorted(ST):
    v = ST[k]
    print(f"{k:32s} {v:>14,}" + (f"  ({v * CS / 1e12:.3f} TB)" if k.endswith("clusters") else (f"  ({v / 1e12:.3f} TB)" if k.endswith("bytes") else "")))
