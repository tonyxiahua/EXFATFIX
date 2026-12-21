#!/usr/bin/python3
"""
test_carvelib.py - check carvelib against real files (read from a healthy volume, e.g. the rescue copy).

  test_carvelib.py [--per-ext N] [--max-gb G] [--total-gb T] ROOT [ROOT...]

1. walker test: each sample is fed in cluster-sized pieces; the walker must find the exact file length.
2. carver test: the samples are laid out one after another on cluster boundaries in a virtual volume
   (with a leading unknown "tail", a few empty clusters and unknown blobs in between); Carver.span()
   must cut out every file with exactly its original bytes (SHA-256).
"""
import os, sys, random, hashlib, collections, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import carvelib as cl

CS = 262144
per_ext = 6; max_gb = 2.5; total_gb = 14.0; roots = []
a = sys.argv[1:]
while a:
    if a[0] == "--per-ext": per_ext = int(a[1]); a = a[2:]
    elif a[0] == "--max-gb": max_gb = float(a[1]); a = a[2:]
    elif a[0] == "--total-gb": total_gb = float(a[1]); a = a[2:]
    else: roots.append(a[0]); a = a[1:]

by_ext = collections.defaultdict(list)
for root in roots:
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in ("_rescue_work",)]
        for f in fn:
            ext = "appledouble" if f.startswith("._") else (f.rsplit(".", 1)[-1].lower() if "." in f else "")
            if len(by_ext[ext]) >= per_ext * 40:
                continue
            p = os.path.join(dp, f)
            try:
                sz = os.path.getsize(p)
            except OSError:
                continue
            if 0 < sz <= max_gb * 1e9:
                by_ext[ext].append((sz, p))
random.seed(7)
samples = []; tot = 0
for ext, lst in sorted(by_ext.items()):
    random.shuffle(lst)
    for sz, p in lst[:per_ext]:
        if tot + sz > total_gb * 1e9:
            continue
        samples.append((ext, sz, p)); tot += sz
print(f"samples: {len(samples)} files, {tot / 1e9:.2f} GB, extensions: {sorted(set(s[0] for s in samples))}")

# ---------------------------------------------------------------- 1. walkers
res = collections.Counter(); bad = []
for ext, sz, p in samples:
    with open(p, "rb") as f:
        head = f.read(CS)
        sg = cl.signature(head)
        if sg is None:
            res[(ext, "no-signature" + ("(text)" if cl.looks_like_text(head) else ""))] += 1
            continue
        W = cl.WALKERS.get(sg[0])
        if W is None:
            res[(ext, f"{sg[0]}: no walker")] += 1
            continue
        w = W(CS); off = 0; f.seek(0)
        padded = -(-sz // CS) * CS
        while off < padded and w.active() and not (w.soft_end is not None):
            n = random.choice((1, 1, 2, 3, 8, 32)) * CS
            if w.limit:
                n = min(n, -(-w.limit // CS) * CS)
            b = f.read(n)
            if len(b) < n:
                b += bytes(min(n, padded - off) - len(b))
            if not b:
                break
            w.feed(off, b); off += len(b)
        if w.end is None and w.active() and isinstance(w, cl.BoxWalker) and w.next == sz:
            verdict = "exact(at span end)"
        elif w.end is not None:
            verdict = "exact" if w.end == sz else f"WRONG end={w.end} size={sz}"
        elif w.soft_end is not None:
            verdict = "soft==size" if w.soft_end == sz else ("soft<size" if w.soft_end < sz else f"SOFT>size {w.soft_end}>{sz}")
        elif w.broken is not None:
            verdict = f"BROKEN at {w.broken}"
        elif w.open_ended:
            verdict = "open-ended"
        else:
            verdict = "undecided"
        res[(ext, f"{sg[0]}: {verdict.split(' ')[0]}")] += 1
        if verdict.startswith(("WRONG", "BROKEN", "SOFT>", "undecided")) or (verdict == "soft<size"):
            bad.append((ext, verdict, sz, getattr(w, "soft_end", None), p, w.notes))
print("\n== walker results (extension, outcome): count")
for k, v in sorted(res.items()):
    print(f"   {k[0]:12} {k[1]:34} {v}")
for b in bad[:40]:
    print("   ?", b)

# ---------------------------------------------------------------- 2. carver on a virtual volume
class VSource:
    def __init__(self):
        self.segs = []          # (start_cluster, n_clusters, kind, payload)
        self.pos = 100
    def add_file(self, p, sz):
        n = -(-sz // CS); self.segs.append((self.pos, n, "file", (p, sz))); self.pos += n
        return self.pos - n
    def add_bytes(self, b):
        n = -(-len(b) // CS); self.segs.append((self.pos, n, "bytes", b + bytes(n * CS - len(b)))); self.pos += n
        return self.pos - n
    def add_zero(self, n):
        self.segs.append((self.pos, n, "zero", None)); self.pos += n
    def read(self, c, n):
        out = bytearray(n * CS)
        for s, m, kind, pl in self.segs:
            lo = max(c, s); hi = min(c + n, s + m)
            if lo >= hi or kind == "zero":
                continue
            if kind == "bytes":
                out[(lo - c) * CS:(hi - c) * CS] = pl[(lo - s) * CS:(hi - s) * CS]
            else:
                p, sz = pl
                with open(p, "rb") as f:
                    f.seek((lo - s) * CS); b = f.read((hi - lo) * CS)
                out[(lo - c) * CS:(lo - c) * CS + len(b)] = b
        return bytes(out)

vs = VSource(); expect = {}
rnd = random.Random(3)
tail = bytes(rnd.getrandbits(8) for _ in range(CS * 2 + 5000))
tail_at = vs.add_bytes(tail); expect[tail_at] = ("tail", len(tail), hashlib.sha256(tail).hexdigest(), "<tail>")
order = samples[:]; rnd.shuffle(order)
for k, (ext, sz, p) in enumerate(order):
    at = vs.add_file(p, sz); expect[at] = (ext, sz, None, p)
    if k % 7 == 3:
        vs.add_zero(rnd.choice((1, 3)))
    if k % 11 == 5:
        blob = bytes(rnd.getrandbits(8) for _ in range(rnd.choice((700, CS + 9, 22781))))
        at = vs.add_bytes(blob); expect[at] = ("blob", len(blob), hashlib.sha256(blob).hexdigest(), "<blob>")
end = vs.pos
got = {}
def make_sink(kind, first, typ):
    return cl.NullSink(True)
def done(info, sink):
    got[info["first"]] = (info, sink.digest())
t0 = time.time()
cv = cl.Carver(vs, CS, make_sink, done, chunk_clusters=32)
r = cv.span(100, end, leading_kind="tail")
print(f"\n== carver: span returned {r} (end {end}) in {time.time() - t0:.0f}s, stats {cv.stats}")
ok = 0; problems = []
for at, (ext, sz, sha, p) in sorted(expect.items()):
    g = got.get(at)
    if g is None:
        problems.append(("MISSING", ext, sz, p)); continue
    info, dig = g
    if sha is None:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            while True:
                b = f.read(8 << 20)
                if not b: break
                h.update(b)
        sha = h.hexdigest()
    if info["bytes"] == sz and dig == sha:
        ok += 1
    else:
        problems.append(("DIFF", ext, f"size {sz} got {info['bytes']}", info["typ"], info["exact"], info["why"], info["notes"][:2], p))
extra = [(k, v[0]["typ"], v[0]["bytes"], v[0]["why"]) for k, v in got.items() if k not in expect]
print(f"   identical: {ok} of {len(expect)}   problems: {len(problems)}   unexpected extra pieces: {len(extra)}")
bytype = collections.Counter((p[1], p[0]) for p in problems)
print("   problems by extension:", dict(bytype))
for p in problems[:40]:
    print("   !", p)
for e in extra[:20]:
    print("   +", e)
