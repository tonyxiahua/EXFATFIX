#!/usr/bin/python3
"""spotcheck.py DEVICE LIST.json [MOUNT_ROOT] - hash files from their true raw locations and compare with
the SHA-256 recorded by the copier (which read through the mounted file system). With MOUNT_ROOT, entries that
have no recorded hash are also read through the mount for a direct comparison. Read-only."""
import os, sys, json, hashlib, struct, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exfat_raw as x
dev, lst = sys.argv[1], sys.argv[2]
mroot = sys.argv[3] if len(sys.argv) > 3 else None
fs = x.ExFAT(dev)
items = json.load(open(lst))
ok = bad = 0
for it in items:
    t0 = time.time()
    runs, prob = fs.chain(it["first"], it["size"], it["chain"] == "C")
    h = hashlib.sha256(); left = it["size"]
    for s, n in runs:
        off = fs.coff(s); rb = n * fs.csize
        while rb > 0 and left > 0:
            k = min(rb, left, 8 << 20)
            b = fs.pread(off, k); h.update(b); off += k; rb -= k; left -= k
    raw = h.hexdigest()
    want = it.get("sha")
    src = "copier manifest"
    if not want and mroot:
        hm = hashlib.sha256()
        with open(os.path.join(mroot, it["mount_rel"]), "rb", buffering=0) as f:
            while True:
                b = f.read(8 << 20)
                if not b: break
                hm.update(b)
        want = hm.hexdigest(); src = "read through the mount just now"
    res = "MATCH" if raw == want else "MISMATCH"
    ok += res == "MATCH"; bad += res != "MATCH"
    print(f"{res}  {it['size'] / 1e9:6.2f} GB  first {it['first']} {'contiguous' if it['chain'] == 'C' else str(len(runs)) + ' fragments'}  ({src}; {time.time() - t0:.0f}s)  {it['path']}", flush=True)
    if res != "MATCH":
        print("     raw  ", raw); print("     other", want)
print(f"spot check: {ok} match, {bad} mismatch")
