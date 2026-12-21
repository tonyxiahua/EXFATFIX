#!/usr/bin/python3
"""Read-only: for every directory the macOS driver rejects, look at what is really on disk."""
import sys, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exfat_raw as x

dev, summary = sys.argv[1], sys.argv[2]
fs = x.ExFAT(dev)
bad = json.load(open(summary))["bad_dirs"]
B = 1 << 26
print(f"cluster size {fs.csize}, cluster count {fs.cluster_count}, byte offset of cluster 2^26 = {fs.coff(B)/2**40:.3f} TiB")
for rel, ino, st in sorted(bad, key=lambda r: r[1]):
    print(f"\n=== {rel}   (first cluster {ino}, byte offset {fs.coff(ino)/2**40:.3f} TiB)")
    # what the parent directory really says about it
    try:
        e = fs.resolve("/" + rel)
        print(f"  parent entry : first={e.first} size={e.size} valid={e.valid} nofat={e.nofat} attr={e.attr:#x} cksum_ok={e.cksum_ok} mtime={e.mtxt} ctime={e.ctxt}")
        first = e.first
    except SystemExit as ex:
        print(f"  parent entry : could not resolve through raw parse ({ex})"); first = ino
    for label, c in (("true cluster", first), ("cluster - 2^26", first - B)):
        if not fs.valid_cluster(c):
            print(f"  {label:15}: {c} (not a valid cluster)"); continue
        kind, info = fs.classify(c)
        print(f"  {label:15}: {c} alloc={int(fs.allocated(c))} FAT={fs.fat(c):#010x} -> {kind} {json.dumps(info, ensure_ascii=False)[:300]}")
    d = fs.read_cluster(first, 96)
    print("  first 96 bytes of true cluster:")
    print("   " + x.hexdump(d).replace("\n", "\n   "))
