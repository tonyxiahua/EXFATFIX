#!/usr/bin/python3
"""Offline summary of one exFAT volume's dualwalk + analyze_dualwalk2 + wrap_check outputs.

usage: vol_summary.py DUALWALK_DIR ANALYSIS_DIR WRAPCHECK_TSV OUT.txt

Reads result files only; never opens a device.
"""
import sys, os, json, collections

dw, an, wc, out_path = sys.argv[1:5]
GB = 1e9
lines = []


def p(*a):
    s = " ".join(str(x) for x in a)
    lines.append(s); print(s)


def tsv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        hdr = f.readline().rstrip("\n").split("\t")
        return [dict(zip(hdr, ln.rstrip("\n").split("\t"))) for ln in f if ln.strip()]


A = json.load(open(os.path.join(an, "analysis.json")))
S = json.load(open(os.path.join(dw, "dualwalk.summary.json")))
WF = A.get("wrap_first")
p("== volume ==")
p("root", A.get("root"), "volume_flags", hex(A.get("volume_flags", 0)), "system", A.get("system"), "wrap_first", WF)
p("walk", json.dumps(S))
p("notes", json.dumps(A.get("notes"), ensure_ascii=False)[:2000])

rows = tsv(os.path.join(dw, "dualwalk.tsv"))
odd = [r for r in rows if r.get("view") == "-"]
p("\n== odd rows (LOOP/DIRERR/READERR/DIRSUSPECT) ==", len(odd))
for r in odd[:30]:
    p(" ", r.get("kind"), r.get("first_cluster"), r.get("path"), r.get("None", ""))
rows = [r for r in rows if r.get("view") in ("B", "T", "M")]
for r in rows:
    r["first"] = int(r["first_cluster"]); r["sz"] = int(r["size"])

p("\n== system items at root ==")
for r in rows:
    if "/" not in r["path"] and r["path"].startswith("."):
        hi = WF is not None and r["first"] >= WF
        p(f"  {r['view']} {r['kind']} first={r['first']} {'HIGH' if hi else 'low'} size={r['sz']} {r['path']}")

p("\n== high directories (first or any cluster above 16 TiB) ==")
hd = tsv(os.path.join(dw, "highdirs.tsv"))
for h in hd:
    P = h["path"]; pre = P + "/" if P else ""
    t = [r for r in rows if r["kind"] == "f" and r["view"] in ("B", "T") and r["path"].startswith(pre)]
    m = [r for r in rows if r["kind"] == "f" and r["view"] in ("B", "M") and r["path"].startswith(pre)]
    tonly = [r for r in t if r["view"] == "T"]
    monly = [r for r in m if r["view"] == "M"]
    kids_t = [r["path"][len(pre):] for r in rows if r["view"] in ("B", "T") and r["path"].startswith(pre) and "/" not in r["path"][len(pre):]]
    kids_m = [r["path"][len(pre):] for r in rows if r["view"] == "M" and r["path"].startswith(pre) and "/" not in r["path"][len(pre):]]
    p(f"- [{h['found_in']}] {P or '(root)'}  clusters={h['clusters']} high={h['high_clusters'][:60]}")
    p(f"    true : {h['true_summary']}")
    p(f"    mac  : {h['mac_summary']}")
    p(f"    files true-view {len(t)} / {sum(r['sz'] for r in t)/GB:.2f} GB (true-only {len(tonly)} / {sum(r['sz'] for r in tonly)/GB:.2f} GB);"
      f" mac-view {len(m)} / {sum(r['sz'] for r in m)/GB:.2f} GB (mac-only {len(monly)} / {sum(r['sz'] for r in monly)/GB:.2f} GB)")
    if kids_t:
        p(f"    true children ({len(kids_t)}): {kids_t[:12]}")
    if kids_m:
        p(f"    mac-only children ({len(kids_m)}): {kids_m[:12]}")

p("\n== need_raw (on disk, not listed by the Mac) ==")
nr = tsv(os.path.join(an, "need_raw.tsv"))
byr = collections.Counter(); byb = collections.Counter()
for r in nr:
    byr[r["reason"]] += 1; byb[r["reason"]] += int(r["size"])
for k in byr:
    p(f"  {k}: {byr[k]} items, {byb[k]/GB:.2f} GB")
grp = collections.defaultdict(lambda: [0, 0])
hpaths = sorted((h["path"] for h in hd if h["path"]), key=len, reverse=True)
for r in nr:
    g = next((hp for hp in hpaths if r["path"].startswith(hp + "/") or r["path"] == hp), "/".join(r["path"].split("/")[:2]))
    grp[g][0] += 1; grp[g][1] += int(r["size"])
for g, (n, b) in sorted(grp.items(), key=lambda kv: -kv[1][1]):
    p(f"  {n:6d} items {b/GB:9.2f} GB  {g}")

p("\n== only_in_mount ==")
oim = tsv(os.path.join(an, "only_in_mount.tsv"))
p(" ", len(oim))
for r in oim[:20]:
    p("  ", r)

p("\n== orphan runs (allocated, no entry points at them) ==")
orr = tsv(os.path.join(an, "orphan_runs.tsv"))
reg = collections.defaultdict(lambda: [0, 0])
for r in orr:
    reg[r["region"]][0] += 1; reg[r["region"]][1] += int(r["bytes"])
for k, (n, b) in reg.items():
    p(f"  {k}: {n} runs, {b/GB:.2f} GB")
for r in sorted(orr, key=lambda r: -int(r["bytes"]))[:25]:
    p(f"   start={r['start_cluster']} clusters={r['clusters']} {int(r['bytes'])/GB:.3f} GB {r['region']}")

for name in ("crosslinks", "clobbered", "unalloc_refs", "unalloc_owners", "chain_problems"):
    t = tsv(os.path.join(an, name + ".tsv"))
    p(f"\n== {name} == {len(t)}")
    for r in t[:40]:
        p("  ", " | ".join(f"{v}" for v in r.values())[:400])

p("\n== wrap_check verdicts ==")
w = tsv(wc)
p("  ", dict(collections.Counter(r["verdict"] for r in w)))
for r in w:
    if r["verdict"] not in ("FREE_EMPTY",):
        p("  ", " | ".join(f"{k}={v}" for k, v in r.items())[:600])

open(out_path, "w", encoding="utf-8", errors="surrogateescape").write("\n".join(lines) + "\n")
