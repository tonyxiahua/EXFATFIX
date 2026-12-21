#!/usr/bin/python3
"""
cut_check.py - for every cut-off file found by cut_candidates.py: does "what still exists + what lies behind the cut"
make a complete file?   Read-only: the FAT/bitmap snapshot plus a few small raw reads per file.

  cut_check.py DEVICE DUALWALK_DIR CUT_CANDIDATES.tsv OUT.tsv [--r3d N]

The stream that is tested:  the file's own clusters  +  the empty-FAT stretch behind the cut  +  the FAT chain that follows.
  ISO-BMFF / QuickTime  the chain of top-level boxes is followed through the stream (only the box headers are read)
  RIFF                  the length stored in the header
  R3D (first N files)   the chunk chain is followed across the cut
verdict: PROVEN_EXACT      the structure ends in the last cluster of the stream (cluster counts agree exactly)
         PROVEN_LONGER     the structure ends inside the stream, the stream has clusters to spare
         NEEDS_MORE        the structure is intact across the cut but wants more data than the stream holds
         BROKEN_AT_CUT     the structure does not continue behind the cut in this arrangement
         NO_RULE           no structure rule for this type
"""
import os, sys, struct, mmap, pickle, bisect, time, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import carvelib as cl

ap = argparse.ArgumentParser()
ap.add_argument("device"); ap.add_argument("dualwalk"); ap.add_argument("cands"); ap.add_argument("out")
ap.add_argument("--r3d", type=int, default=0)
A = ap.parse_args()
fd = os.open(A.device, os.O_RDONLY)
boot = os.pread(fd, 4096, 0)
bps = 1 << boot[108]; CS = bps << boot[109]
heap = struct.unpack_from("<I", boot, 88)[0] * bps
ff = open(os.path.join(A.dualwalk, "fat.bin"), "rb")
FAT = memoryview(mmap.mmap(ff.fileno(), 0, access=mmap.ACCESS_READ)).cast("I")
NF = len(FAT)
chains = pickle.load(open(os.path.join(A.dualwalk, "chains_cache.pkl"), "rb"))
bych = {ch[0]: ch for ch in chains}
first_of = {}
with open(os.path.join(A.dualwalk, "dualwalk.tsv"), encoding="utf-8", errors="surrogateescape") as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        if p[1] == "f" and p[0] in ("T", "B"):
            first_of.setdefault(p[11], (int(p[2]), int(p[3]), p[7] == "C"))


def live_runs(first, size, nofat):
    need = -(-size // CS)
    if nofat:
        return [(first, need)]
    runs = [[first, 1]]; c = first; seen = 1
    while seen < need:
        nx = FAT[c]
        if nx >= 0xFFFFFFF8 or nx < 2 or nx >= NF:
            break
        if nx == runs[-1][0] + runs[-1][1]:
            runs[-1][1] += 1
        else:
            runs.append([nx, 1])
        c = nx; seen += 1
    return [tuple(r) for r in runs]


class Stream:
    def __init__(self, runs):
        self.runs = runs; self.starts = []; a = 0
        for s, n in runs:
            self.starts.append(a); a += n
        self.clusters = a; self.size = a * CS

    def read(self, pos, n):
        out = b""
        while n > 0 and pos < self.size:
            ci, co = divmod(pos, CS)
            k = bisect.bisect_right(self.starts, ci) - 1
            c = self.runs[k][0] + (ci - self.starts[k])
            a0 = co - co % 4096
            take = min(n, CS - co)
            blk = os.pread(fd, ((co + take + 4095) // 4096) * 4096 - a0, heap + (c - 2) * CS + a0)
            out += blk[co - a0: co - a0 + take]
            pos += take; n -= take
        return out


def walk_boxes(st, live_size):
    pos = 0; boxes = []
    while pos + 8 <= st.size:
        h = st.read(pos, 16)
        if len(h) < 16:
            break
        size = int.from_bytes(h[:4], "big"); typ = h[4:8]; hdr = 8
        if size == 1:
            size = int.from_bytes(h[8:16], "big"); hdr = 16
        if not cl._boxtype_ok(typ, size) or (size != 0 and size < hdr) or size >= (1 << 46) or (typ == b"ftyp" and pos > 0):
            break
        if size == 0:
            boxes.append((typ.decode("latin-1"), 0)); return boxes, None, "last box runs to the end of the file"
        boxes.append((typ.decode("latin-1"), size)); pos += size
    return boxes, pos, ""


def walk_r3d(st, live_size, budget_s=25):
    pos = 0; n = 0; t0 = time.time(); behind = 0
    while pos + 8 <= st.size and time.time() - t0 < budget_s:
        h = st.read(pos, 8)
        size = int.from_bytes(h[:4], "big"); tag = h[4:8]
        if not (tag[0] == 0x52 and tag[1:3].isalnum() and 8 <= size < (1 << 30)):
            return n, pos, behind, "lost"
        n += 1
        if pos >= live_size:
            behind += 1
        nxt = (pos + size + 4095) & ~4095
        if tag == b"REOF":
            return n, nxt, behind, "REOF"
        pos = nxt
    return n, pos, behind, "end of stream" if pos + 8 > st.size else "time"


out = open(A.out, "w", encoding="utf-8", errors="surrogateescape")
out.write("verdict\ttype\tlive_bytes\tzero_stretch\tchain_head\tchain_clusters\tchain_runs\tstream_clusters\tneeded_clusters\tfile_bytes\tdetail\tpath\n")
tot = {}; r3d_done = 0
with open(A.cands, encoding="utf-8", errors="surrogateescape") as f:
    hdr = f.readline().rstrip("\n").split("\t")
    for line in f:
        d = dict(zip(hdr, line.rstrip("\n").split("\t")))
        path = d["path"]; size = int(d["size"]); P = int(d["cut_point"]); z = int(d["zero_stretch"])
        info = first_of.get(path)
        if info is None:
            continue
        runs = live_runs(*info)
        ch = bych.get(int(d["chain_head"])) if d["chain_head"] else None
        ext = runs + ([(P, z)] if z else []) + ([tuple(r) for r in ch[1]] if ch else [])
        st = Stream(ext)
        head = st.read(0, 4096)
        sg = cl.signature(head)
        typ = sg[0] if sg else "data"
        verdict = "NO_RULE"; need = ""; fbytes = ""; detail = ""
        if sum(n for _, n in runs) * CS != size:
            verdict = "LIVE_CHAIN_SHORT"; detail = f"own chain has {sum(n for _, n in runs)} clusters"
        elif typ in ("isobmff", "qt"):
            boxes, end, note = walk_boxes(st, size)
            names = [b for b, _ in boxes]
            detail = ",".join(f"{b}:{s}" for b, s in boxes[:8]) + (" " + note if note else "")
            want = sum(s for _, s in boxes)
            if end is None:
                verdict = "NO_RULE"
            elif want > st.size:
                verdict = "NEEDS_MORE"; need = -(-want // CS); fbytes = want
            elif end <= size:
                verdict = "NOT_CUT" if ("moov" in names and "mdat" in names) else "BROKEN_AT_CUT"; fbytes = end
            elif not ("moov" in names and ("mdat" in names or "moof" in names)):
                verdict = "BROKEN_AT_CUT"; fbytes = end; detail += " (index or media box missing)"
            else:
                need = -(-end // CS); fbytes = end
                verdict = "PROVEN_EXACT" if need == st.clusters else "PROVEN_LONGER"
        elif typ == "riff":
            n = int.from_bytes(head[4:8], "little") + 8
            need = -(-n // CS); fbytes = n; detail = "RIFF length " + str(n)
            verdict = "NOT_CUT" if n <= size else ("PROVEN_EXACT" if need == st.clusters else ("PROVEN_LONGER" if need < st.clusters else "NEEDS_MORE"))
        elif typ == "r3d" and r3d_done < A.r3d:
            r3d_done += 1
            n, pos, behind, why = walk_r3d(st, size)
            detail = f"{n} chunks, {behind} behind the cut, stopped: {why} at {pos}"
            if why == "REOF":
                need = -(-pos // CS); fbytes = pos
                verdict = "NOT_CUT" if pos <= size else ("PROVEN_EXACT" if need == st.clusters else "PROVEN_LONGER")
            elif why == "lost" and behind == 0:
                verdict = "BROKEN_AT_CUT"
            elif why == "end of stream":
                verdict = "PROVEN_EXACT_NO_REOF" if behind else "BROKEN_AT_CUT"; fbytes = pos
            else:
                verdict = "PARTLY" if behind else "BROKEN_AT_CUT"
        k = (verdict, typ); t = tot.setdefault(k, [0, 0, 0]); t[0] += 1; t[1] += size
        t[2] += (int(fbytes) if fbytes != "" and verdict.startswith("PROVEN") else 0)
        out.write(f"{verdict}\t{typ}\t{size}\t{z}\t{d['chain_head']}\t{ch[3] if ch else ''}\t{len(ch[1]) if ch else ''}\t{st.clusters}\t{need}\t{fbytes}\t{detail}\t{path}\n")
out.close()
for k in sorted(tot):
    n, live, full = tot[k]
    print(f"{k[0]:22s} {k[1]:8s} files={n:4d} live_GB={live / 1e9:8.2f} complete_GB={full / 1e9:9.2f}")
