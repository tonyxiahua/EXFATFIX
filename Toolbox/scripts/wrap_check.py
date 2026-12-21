#!/usr/bin/python3
"""
wrap_check.py - READ-ONLY: for every directory cluster beyond the 16 TiB line, look at the place the
macOS exFAT driver actually reads/writes it (byte offset - 2^44 = cluster - 2^44/CS) and say what is there.

  wrap_check.py DEVICE DUALWALK_DIR ANALYSIS_DIR OUT.tsv

Inputs: analyze_dualwalk2.py's clobbered.tsv (+ dualwalk fat.bin for file offsets). Opens DEVICE O_RDONLY.
Verdicts per (directory cluster, owner of the wrapped cluster):
  FILE_OVERWRITTEN  a file owns the wrapped cluster and it now holds checksum-valid directory entries
                    -> 256 KiB of that file were overwritten by folder data written by macOS
  FILE_OK_HERE      a file owns the wrapped cluster and no directory entries are there
  ALIAS_DIR         another (low) directory owns the wrapped cluster: on the Mac the high folder shows
                    (and writes into) that folder's entries
  FREE_WITH_DIR     the wrapped cluster is not owned by anything, but holds directory entries
                    (folder content macOS wrote there; can be overwritten by any new file)
  FREE_EMPTY        not owned, no directory entries
  SYSTEM_AREA       wraps below the cluster heap (FAT / boot area)
"""
import os, sys, mmap, struct, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exfat_raw as x

dev, dw, an, out_path = sys.argv[1:5]
fs = x.ExFAT(dev)
CS = fs.csize
SHIFT = (1 << 44) // CS
FAT = memoryview(mmap.mmap(os.open(os.path.join(dw, "fat.bin"), os.O_RDONLY), 0, prot=mmap.PROT_READ)).cast("I")


def sets(data):
    """checksum-valid in-use file entry sets in a cluster -> list of (name, is_dir, size)"""
    res = []; i = 0; n = len(data) // 32
    while i < n:
        o = i * 32; t = data[o]
        if t == 0x85:
            sc = data[o + 1]
            if 2 <= sc <= 18 and i + sc < n and data[o + 32] == 0xC0:
                sb = data[o: o + 32 * (sc + 1)]
                if x.set_checksum(sb) == x.u16(sb, 2):
                    nm = b"".join(sb[32 * k + 2: 32 * k + 32] for k in range(2, sc + 1) if sb[32 * k] == 0xC1)
                    name = nm[: sb[35] * 2].decode("utf-16-le", "replace")
                    res.append((name, bool(x.u16(sb, 4) & 0x10), x.u64(sb, 56)))
                    i += sc + 1; continue
        i += 1
    return res


def file_offset(first, size, w):
    """byte offset of cluster w inside the file, or None"""
    need = -(-size // CS)
    if FAT[first] == 0:                       # contiguous (NoFatChain): the FAT is not kept for it
        return (w - first) * CS if first <= w < first + need else None
    c = first; k = 0
    while k < need and 2 <= c < fs.cluster_count + 2:
        if c == w:
            return k * CS
        nx = FAT[c]
        if nx >= 0xFFFFFFF8 or nx < 2:
            break
        c = nx; k += 1
    return None


rows = []
with open(os.path.join(an, "clobbered.tsv"), encoding="utf-8", errors="surrogateescape") as f:
    f.readline()
    for line in f:
        rows.append(line.rstrip("\n").split("\t"))

cache = {}
stats = {}
with open(out_path, "w", encoding="utf-8", errors="surrogateescape") as o:
    o.write("verdict\tdir_path\tdir_view\tdir_cluster\twrapped_cluster\ttrue_entries\twrapped_entries\twrapped_sample\t"
            "owner_kind\towner_size\towner_mtime\toffset_in_owner\towner_path\n")
    for r in rows:
        dpath, dview, dc, wrapped, walloc, oview, okind, ofirst, osize, omtime, opath = (r + [""] * 11)[:11]
        dc = int(dc)
        if wrapped.startswith("SYSTEM-AREA"):
            v = "SYSTEM_AREA"; o.write(f"{v}\t{dpath}\t{dview}\t{dc}\t{wrapped}\t-\t-\t-\t-\t-\t-\t-\t-\n")
            stats[v] = stats.get(v, 0) + 1; continue
        w = int(wrapped)
        if dc not in cache:
            t = sets(fs.read_cluster(dc)); m = sets(fs.read_cluster(w))
            cache[dc] = (t, m)
        t, m = cache[dc]
        sample = "; ".join(("[D]" if d else "") + n for n, d, s in m[:5])
        off = "-"
        if okind == "f":
            v = "FILE_OVERWRITTEN" if m else "FILE_OK_HERE"
            fo = file_offset(int(ofirst), int(osize), w)
            off = str(fo) if fo is not None else "?"
        elif okind == "d":
            v = "ALIAS_DIR"
        else:
            v = "FREE_WITH_DIR" if m else "FREE_EMPTY"
        stats[v] = stats.get(v, 0) + 1
        o.write(f"{v}\t{dpath}\t{dview}\t{dc}\t{w}\t{len(t)}\t{len(m)}\t{sample}\t{okind or '-'}\t{osize or '-'}\t{omtime or '-'}\t{off}\t{opath or '-'}\n")
print("DONE", json.dumps(stats))
