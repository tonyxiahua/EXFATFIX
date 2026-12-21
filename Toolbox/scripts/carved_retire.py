#!/usr/bin/python3
"""
carved_retire.py - move free-space pieces that are no longer needed (their bytes are already in a mirror file, or they
are an exact copy of a mirror file) out of $RESCUE_RECOVERED into
$RESCUE_WORK/superseded/carved_used_or_duplicate_1207/, after proving it byte for byte.
Moves only (same volume, os.rename); deletes nothing; never overwrites.

  carved_retire.py PLAN.tsv [--apply]

PLAN columns: src (relative to _Recovered_from_FreeSpace) | mirror (relative to $RESCUE_DEST) | piece_from |
piece_to (or 'end') | mirror_at (a number, or 'mdat' = where the mirror file's mdat payload starts, with piece_from
'mdat' = where the piece's mdat payload starts) | why
(12-07) piece_from 'packets', piece_to SECONDS, mirror_at 'packets': for a clip that was remuxed - every video and
audio packet of the mirror file must equal, in order, the packets of the piece's first SECONDS (ffmpeg framemd5).
Otherwise the bytes piece[piece_from:piece_to] must equal mirror[mirror_at:...]: compared in full up to 256 MiB, otherwise
the first and last 4 MiB and 64 evenly spaced 1 MiB blocks.  One row per file in logs/merge/carved_retire_1207.tsv,
one summary line in logs/merge/README_moves.txt.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, struct, time, hashlib

RR = RP.RECOVERED; M = RP.DEST; W = RP.WORK
DEST = W + "/superseded/carved_used_or_duplicate_1207"
LOG = W + "/logs/merge/carved_retire_1207.tsv"; README = W + "/logs/merge/README_moves.txt"
plan_path = sys.argv[1]; apply = "--apply" in sys.argv[2:]
MiB = 1 << 20


def mdat_payload(path):
    n = os.path.getsize(path); off = 0
    with open(path, "rb") as f:
        while off + 8 <= n:
            f.seek(off); h = f.read(16)
            sz, t = struct.unpack(">I4s", h[:8]); hl = 8
            if sz == 1:
                sz = struct.unpack(">Q", h[8:16])[0]; hl = 16
            elif sz == 0:
                sz = n - off
            if t == b"mdat":
                return off + hl
            if sz < hl:
                break
            off += sz
    raise ValueError("no mdat in %s" % path)


def same(a, b, a0, a1, b0):
    n = a1 - a0
    if n <= 0:
        raise ValueError("empty range")
    with open(a, "rb") as fa, open(b, "rb") as fb:
        if b0 + n > os.fstat(fb.fileno()).st_size:
            return False, "mirror file too short"
        if n <= 256 * MiB:
            spots = [(x, min(MiB * 16, n - x)) for x in range(0, n, MiB * 16)]
        else:
            spots = [(0, 4 * MiB), (n - 4 * MiB, 4 * MiB)] + [((n - MiB) * i // 65, MiB) for i in range(1, 65)]
        compared = 0
        for x, ln in spots:
            fa.seek(a0 + x); fb.seek(b0 + x)
            if fa.read(ln) != fb.read(ln):
                return False, "differs at piece offset %d" % (a0 + x)
            compared += ln
    return True, "%s compared (%s)" % ("all %d bytes" % n if n <= 256 * MiB else "%d of %d bytes" % (compared, n),
                                      "full" if n <= 256 * MiB else "first/last 4 MiB + 64 x 1 MiB")


def packets(path, t=None):
    import subprocess, collections
    cmd = [RP.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", path] + (["-t", t] if t else [])
    cmd += ["-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", "-f", "framemd5", "-"]
    d = collections.defaultdict(list)
    for l in subprocess.run(cmd, capture_output=True, text=True).stdout.splitlines():
        if l.strip() and not l.startswith("#"):
            f = [x.strip() for x in l.split(",")]
            d[f[0]].append((f[4], f[5]))
    return d


def same_packets(a, b, t):
    B = packets(b); A = packets(a, t)
    if not B or not B.get("0"):
        return False, "no packets read from the mirror file"
    parts = []
    for s in sorted(B):
        if A.get(s, [])[:len(B[s])] != B[s]:
            return False, "stream %s packets differ" % s
        parts.append("stream %s: %d packets" % (s, len(B[s])))
    return True, "every packet identical in order (%s)" % ", ".join(parts)


rows = []
with open(plan_path, encoding="utf-8") as f:
    head = f.readline().rstrip("\n").split("\t")
    for line in f:
        if line.strip():
            rows.append(dict(zip(head, line.rstrip("\n").split("\t"))))
seen = set(); ok_rows = []
for r in rows:
    src = os.path.join(RR, r["src"]); mir = os.path.join(M, r["mirror"])
    dst = os.path.join(DEST, r["src"])
    try:
        if r["src"] in seen:
            raise ValueError("listed twice")
        seen.add(r["src"])
        if not os.path.isfile(src):
            raise ValueError("source missing")
        if not os.path.isfile(mir):
            raise ValueError("mirror file missing")
        if os.path.lexists(dst):
            raise ValueError("destination taken")
        if r["piece_from"] == "packets" and r["mirror_at"] == "packets":
            b0 = 0; good, how = same_packets(src, mir, r["piece_to"])
        else:
            a0 = mdat_payload(src) if r["piece_from"] == "mdat" else int(r["piece_from"])
            a1 = os.path.getsize(src) if r["piece_to"] == "end" else int(r["piece_to"])
            b0 = mdat_payload(mir) if r["mirror_at"] == "mdat" else int(r["mirror_at"])
            good, how = same(src, mir, a0, a1, b0)
        if not good:
            raise ValueError("NOT the same: " + how)
        r.update(_src=src, _dst=dst, _how=how, _bytes=os.path.getsize(src))
        ok_rows.append(r)
        print("OK     %-62s = %s @%d  (%s)" % (r["src"], r["mirror"], b0, how), flush=True)
    except Exception as ex:
        print("REFUSE %-62s %s" % (r["src"], ex), flush=True)
if apply and ok_rows:
    t = time.strftime("%Y-%m-%d %H:%M:%S"); total = 0
    new = not os.path.exists(LOG)
    with open(LOG, "a", encoding="utf-8") as lg:
        if new:
            lg.write("time\tfrom\tto\tbytes\tsame_as\tcheck\twhy\n")
        for r in ok_rows:
            os.makedirs(os.path.dirname(r["_dst"]), exist_ok=True)
            if os.path.lexists(r["_dst"]):
                print("SKIP (taken) " + r["src"]); continue
            os.rename(r["_src"], r["_dst"])
            total += r["_bytes"]
            lg.write("%s\t%s\t%s\t%d\t%s\t%s\t%s\n" % (t, "_Recovered_from_FreeSpace/" + r["src"],
                     "_rescue_work/superseded/carved_used_or_duplicate_1207/" + r["src"], r["_bytes"], r["mirror"],
                     r["_how"], r["why"]))
            print("MOVED  " + r["src"])
    with open(README, "a", encoding="utf-8") as rd:
        rd.write("%s\t_Recovered_from_FreeSpace/<%d free-space pieces> -> _rescue_work/superseded/carved_used_or_duplicate_1207/ "
                 "(%.2f GB): each piece's bytes proved equal to a mirror file (used to build it, or an exact copy of it); "
                 "per-file rows in logs/merge/carved_retire_1207.tsv (plan %s)\n"
                 % (t, len(ok_rows), total / 1e9, os.path.basename(plan_path)))
