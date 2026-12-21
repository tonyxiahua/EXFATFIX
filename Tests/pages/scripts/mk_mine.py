"""mk_mine.py OUT: one more disk for the page tests: over - a folder made by the Mac beyond the line; the place of small.mov in it was
later given to new.mov as a whole."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vdisk import *
OUT = sys.argv[1]
d = VDisk("OVER", 0x0BE40001)
d.root.append(d.file("normal.mov", rnd("normal", 600000)))
c = d.alloc(1, high=True)
keep = rnd("keep", 500000)
a = d.file("Card/keep.mov", keep, high=True)
at = d.high_next
b = d.file("Card/small.mov", rnd("small", 300000), high=True)                # two clusters
new = rnd("new film", 2 * CS)
d.put(at, new)
d.files["new.mov"] = (sha(new), len(new))
d.root.append(entry("new.mov", at, len(new), nofat=True, t=T0 + 86400))
del d.files["Card/small.mov"]                                               # nobody has that any more
d.put(c, bytes(CS))
d.put_mac(c, (a + b).ljust(CS, b"\0"))
d.root.append(entry("Card", c, CS, isdir=True, nofat=True))
d.save("%s/img/over.vimg" % OUT)
json.dump({k: list(v) for k, v in d.files.items()}, open("%s/img/over.files.json" % OUT, "w"), indent=0)
os.makedirs("%s/shown/over" % OUT, exist_ok=True)
tree("%s/shown/over" % OUT, {"normal.mov": rnd("normal", 600000), "Card/keep.mov": keep, "Card/small.mov": new[:300000], "new.mov": new})
