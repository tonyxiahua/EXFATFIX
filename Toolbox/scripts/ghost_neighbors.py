#!/usr/bin/python3
"""
ghost_neighbors.py - for each folder whose file records are gone ("ghost" folder), list where files were written on
the disk in the hours right after the folder was created (by the files' creation time on Expansion), from the main
copy manifest and the deleted-entry scan.  Read-only.

  ghost_neighbors.py COPY_MANIFEST.tsv DELETED.tsv DUALWALK.tsv OUT.tsv GHOSTS.txt

GHOSTS.txt: the ghost folders, one per line, as paths relative to the volume root (# starts a comment line);
see examples/ghosts.example.txt.
"""
import sys, csv, unicodedata, collections, time, bisect
MM, DEL, DW, OUT, GH = sys.argv[1:6]
csv.field_size_limit(1 << 30)
N = lambda s: unicodedata.normalize("NFC", s)
GHOST = [l.strip() for l in open(GH, encoding="utf-8") if l.strip() and not l.startswith("#")]
G = {N(g): g for g in GHOST}
ctime = {}
with open(DW, encoding="utf-8", errors="surrogateescape") as f:
    next(f)
    for line in f:
        p = line.rstrip("\n").split("\t")
        if N(p[11]) in G:
            ctime[G[N(p[11])]] = int(p[6])
files = []          # (birthtime, size, path, source)
with open(MM, encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t"); iB, iZ, iP = h.index("birthtime"), h.index("size"), h.index("relpath")
    for line in f:
        p = line.rstrip("\n").split("\t")
        try:
            files.append((int(float(p[iB] or 0)), int(p[iZ] or 0), p[iP], "live"))
        except ValueError:
            pass
for r in csv.DictReader(open(DEL, encoding="utf-8", errors="surrogateescape"), delimiter="\t"):
    if r["kind"] == "f":
        files.append((int(r["ctime"] or 0), int(r["size"] or 0), r["path"], "deleted"))
files.sort()
keys = [x[0] for x in files]
fmt = lambda t: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))
with open(OUT, "w", encoding="utf-8") as o:
    o.write("ghost\tghost_created\twindow\tsource\tfolder\tfiles\tbytes\tfirst_created\tlast_created\texample\n")
    for g in GHOST:
        t = ctime.get(g)
        if not t:
            continue
        lo = bisect.bisect_left(keys, t - 600); hi = bisect.bisect_right(keys, t + 3 * 3600)
        agg = collections.OrderedDict()
        for (bt, sz, path, src) in files[lo:hi]:
            if path.rsplit("/", 1)[-1].startswith("._") or path.endswith(".DS_Store"):
                continue
            parts = path.split("/"); folder = "/".join(parts[:min(len(parts) - 1, 3)]) or "(root)"
            k = (src, folder)
            a = agg.setdefault(k, [0, 0, bt, bt, path]); a[0] += 1; a[1] += sz; a[2] = min(a[2], bt); a[3] = max(a[3], bt)
        print("\n== %s  (created %s): files created on the disk from 10 min before to 3 h after" % (g, fmt(t)))
        for (src, folder), (n, b, f0, f1, ex) in sorted(agg.items(), key=lambda kv: -kv[1][1])[:8]:
            print("   %-7s %-70s %6d files %9.1f GB  %s .. %s" % (src, folder[:70], n, b / 1e9, fmt(f0)[5:], fmt(f1)[11:]))
            o.write("%s\t%s\t-10m..+3h\t%s\t%s\t%d\t%d\t%s\t%s\t%s\n" % (g, fmt(t), src, folder, n, b, fmt(f0), fmt(f1), ex))
        if not agg:
            print("   (nothing)")
