"""mk_x.py OUT SCRIPTS: one more disk: mixed - a folder whose first cluster is low and full (200 files that the Mac would show), and whose second cluster lies
beyond the line and was written by Windows (5 files that the Mac does not see)."""
import json, os, sys
sys.path.insert(0, sys.argv[2])
from vdisk import *
OUT = sys.argv[1]
os.makedirs(OUT + "/img", exist_ok=True)

def junk(seed, n):
    b = bytearray(rnd(seed, n))
    for i in range(0, n, 32):
        b[i] = 0xF1
    return bytes(b)

d = VDisk("MIXED", 0xC1A1F00D)
mac = {"normal.mov": rnd("normal", 600000)}
d.root.append(d.file("normal.mov", mac["normal.mov"]))
low, high = d.alloc(1), d.alloc(1, high=True)
d.chain([low, high])
blob = b"".join(d.file("Wedding/DSCF%04d.JPG" % k, rnd(("w", k), 30000 + k)) for k in range(200))
blob += (b"\x05" + bytes(31)) * ((CS - len(blob)) // 32)
d.put(low, blob)
d.put(high, b"".join(d.file("Wedding/WIN%04d.JPG" % k, rnd(("ww", k), 40000 + k), high=True) for k in range(5)))
d.put_mac(high, junk("old", CS))
d.root.append(entry("Wedding", low, 2 * CS, isdir=True))
mac["Wedding"] = None
d.save("%s/img/mixed.vimg" % OUT)
json.dump({k: list(v) for k, v in d.files.items()}, open("%s/img/mixed.files.json" % OUT, "w"), indent=0)
os.makedirs("%s/shown/mixed" % OUT, exist_ok=True)
tree("%s/shown/mixed" % OUT, mac)
print("made mixed")

# drop2: the disk "drop" after a day at a Windows computer: one more file in a folder that the Mac does not open, one more such folder, and one that it opens
d = VDisk("DROP", 0xD2090001)
mac, blobs, at = {}, [], []
for k in range(20):
    f = d.alloc(1)
    data = rnd(("low", k), 50000 + k)
    d.put(f, d.file("Day%02d/a.mov" % k, data))
    d.root.append(entry("Day%02d" % k, f, CS, isdir=True, nofat=True))
    mac["Day%02d/a.mov" % k] = data
for k in range(3):
    c = d.alloc(1, high=True)
    at.append(c)
    blobs.append(b"".join(d.file("Win%d/w%d.mov" % (k, j), rnd(("win", k, j), 300000 + j), high=True) for j in range(4)))
    d.root.append(entry("Win%d" % k, c, CS, isdir=True, nofat=True))
    mac["Win%d" % k] = None
blobs[1] += d.file("Win1/w4.mov", rnd(("win", 1, 4), 300004), high=True)
for k in range(3):
    d.put(at[k], blobs[k])
    d.put_mac(at[k], bytes([0xF1]) * CS)
c = d.alloc(1, high=True)
d.put(c, b"".join(d.file("Win3/w%d.mov" % j, rnd(("win", 3, j), 310000 + j), high=True) for j in range(2)))
d.put_mac(c, bytes([0xF1]) * CS)
d.root.append(entry("Win3", c, CS, isdir=True, nofat=True))
mac["Win3"] = None
f = d.alloc(1)
data = rnd(("low", 20), 50020)
d.put(f, d.file("Day20/a.mov", data))
d.root.append(entry("Day20", f, CS, isdir=True, nofat=True))
mac["Day20/a.mov"] = data
d.save("%s/img/drop2.vimg" % OUT)
json.dump({k: list(v) for k, v in d.files.items()}, open("%s/img/drop2.files.json" % OUT, "w"), indent=0)
os.makedirs("%s/shown/drop2" % OUT, exist_ok=True)
tree("%s/shown/drop2" % OUT, mac)
print("made drop2", len(d.files))
