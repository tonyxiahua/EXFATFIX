"""mk_hollow.py OUT SCRIPTS: four more disks, each with twenty folders "Shoot" that are all right, and before them in the alphabet (so that the copier meets them first)
folders beyond the line.  hollow: twelve that are empty on the disk; the Mac opens none of eleven of them (a disk like this one really exists).  hollow2: three with files
in them that the Mac does not see, and five that are empty; it opens none of the eight.  hollow3: only those three.  hollow4: one that begins below the line, with 200
files that the Mac should show, and goes on beyond it, with 5 files that it cannot see."""
import json, os, sys
sys.path.insert(0, sys.argv[2])
from vdisk import *
OUT = sys.argv[1]


def shoots(d, mac):
    for k in range(20):
        f = d.alloc(1)
        data = rnd(("low", k), 50000 + k)
        d.put(f, d.file("Shoot%02d/a.mov" % k, data))
        d.root.append(entry("Shoot%02d" % k, f, CS, isdir=True, nofat=True))
        mac["Shoot%02d/a.mov" % k] = data


def empty(d, mac, name, closed=True):
    c = d.alloc(1, high=True)
    d.put(c, bytes(CS))
    d.put_mac(c, bytes([0xF1]) * CS if closed else bytes(CS))
    d.root.append(entry(name, c, CS, isdir=True, nofat=True))
    mac[name] = None


def unseen(d, mac):
    at = [d.alloc(1, high=True) for k in range(3)]
    for k in range(3):
        d.put(at[k], b"".join(d.file("Cam%d/w%d.mov" % (k, j), rnd(("win", k, j), 300000 + j), high=True) for j in range(4)))
        d.put_mac(at[k], bytes([0xF1]) * CS)
        d.root.append(entry("Cam%d" % k, at[k], CS, isdir=True, nofat=True))
        mac["Cam%d" % k] = None


def done(d, mac, name):
    d.save("%s/img/%s.vimg" % (OUT, name))
    json.dump({k: list(v) for k, v in d.files.items()}, open("%s/img/%s.files.json" % (OUT, name), "w"), indent=0)
    os.makedirs("%s/shown/%s" % (OUT, name), exist_ok=True)
    tree("%s/shown/%s" % (OUT, name), mac)
    print("made", name, len(d.files))


d, mac = VDisk("HOLLOW", 0x40110001), {}
for k in range(12):
    empty(d, mac, "Empty%02d" % k, k > 0)
shoots(d, mac)
done(d, mac, "hollow")

d, mac = VDisk("HOLLOW", 0x40110002), {}
unseen(d, mac)
for k in range(5):
    empty(d, mac, "Empty%02d" % k)
shoots(d, mac)
done(d, mac, "hollow2")

d, mac = VDisk("HOLLOW", 0x40110003), {}
unseen(d, mac)
shoots(d, mac)
done(d, mac, "hollow3")

d, mac = VDisk("HOLLOW", 0x40110004), {}
low, high = d.alloc(1), d.alloc(1, high=True)
d.chain([low, high])
blob = b"".join(d.file("Album/DSCF%04d.JPG" % k, rnd(("w", k), 30000 + k)) for k in range(200))
blob += (b"\x05" + bytes(31)) * ((CS - len(blob)) // 32)
d.put(low, blob)
d.put(high, b"".join(d.file("Album/WIN%04d.JPG" % k, rnd(("ww", k), 40000 + k), high=True) for k in range(5)))
d.put_mac(high, bytes([0xF1]) * CS)
d.root.append(entry("Album", low, 2 * CS, isdir=True))
mac["Album"] = None
shoots(d, mac)
done(d, mac, "hollow4")
