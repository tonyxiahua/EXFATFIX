"""mk.py OUT: the disks of the page tests, OUT/img/NAME.vimg (with a list of their files, NAME.files.json), and what the Mac
shows of each, OUT/shown/NAME: a scenario takes a copy of that for itself.  Shapes as on the disk of the first rescue and as
found by the reviewers."""
import json, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vdisk import *

OUT = sys.argv[1]
os.makedirs(OUT + "/img", exist_ok=True)
SMALL = 7_629_000                                                           # clusters of 256 KiB: a disk of 2 TB


def save(d, name, mac, t=T0):
    d.save("%s/img/%s.vimg" % (OUT, name))
    json.dump({k: list(v) for k, v in d.files.items()}, open("%s/img/%s.files.json" % (OUT, name), "w"), indent=0)
    os.makedirs("%s/shown/%s" % (OUT, name), exist_ok=True)
    tree("%s/shown/%s" % (OUT, name), mac, t)


def junk(seed, n):
    b = bytearray(rnd(seed, n))
    for i in range(0, n, 32):
        b[i] = 0xF1
    return bytes(b)


# ---- base: files low and high, all folders low; later: one more folder; swapped: b.mov has other content of the same size
for name in ("base", "later", "swapped"):
    d = VDisk("BASE", 0x0BA5E001)
    mac = {"a.mov": rnd("a", 700000), "b.mov": rnd("b" if name != "swapped" else "b, cut anew", 3 << 20), "Day1/c.mov": rnd("c", 400000), "Day1/d.txt": b"hello"}
    tb = T0 if name != "swapped" else T0 + 7200
    d.root.append(d.file("a.mov", mac["a.mov"]))
    d.root.append(d.file("b.mov", mac["b.mov"], high=True, t=tb))
    f = d.alloc(1)
    d.put(f, d.file("Day1/c.mov", mac["Day1/c.mov"]) + d.file("Day1/d.txt", b"hello"))
    d.root.append(entry("Day1", f, CS, isdir=True, nofat=True))
    if name == "later":
        mac["Day2/new.mov"] = rnd("new", 2 << 20)
        g = d.alloc(1)
        d.put(g, d.file("Day2/new.mov", mac["Day2/new.mov"]))
        d.root.append(entry("Day2", g, CS, isdir=True, nofat=True))
    save(d, name, mac)
    os.utime("%s/shown/%s/b.mov" % (OUT, name), (tb, tb))

# ---- pull: like it, with a large file, for pulling the disk out
d = VDisk("PULL", 0x0BA5E002)
mac = {"big.mov": rnd("big", 90_000_000), "m1.mov": rnd("m1", 700000), "m2.mov": rnd("m2", 700000)}
for n in mac:
    d.root.append(d.file(n, mac[n], high=n == "big.mov"))
save(d, "pull", mac)


# ---- folders that macOS refused with EINVAL in the first rescue
def build(name, parts):
    d = VDisk(name.upper(), 0xC1A10000 + len(parts))
    mac = {"normal.mov": rnd("normal", 600000)}
    d.root.append(d.file("normal.mov", mac["normal.mov"]))
    if "grown" in parts:                                                    # first cluster low and full, the second beyond the line
        low, high = d.alloc(1), d.alloc(1, high=True)
        d.chain([low, high])
        blob = b"".join(d.file("Wedding/DSCF%04d.JPG" % k, rnd(("w", k), 30000 + k)) for k in range(42))
        blob += (b"\x05" + bytes(31)) * ((CS - len(blob)) // 32)
        d.put(low, blob)
        d.put(high, bytes(CS))
        d.write(d.off(high) - LINE, junk("old", CS))
        d.root.append(entry("Wedding", low, 2 * CS, isdir=True))
        mac["Wedding"] = None
    if "maconly" in parts:                                                  # the Mac wrote the entries 16 TiB too low
        c = d.alloc(1, high=True)
        blob = b"".join(d.file("Untitled/C%04d.MP4" % k, rnd(("u", k), 900000 + k), high=True) for k in range(3))
        d.put(c, bytes(CS))
        d.put_mac(c, blob + bytes(32) + junk("old2", CS - len(blob) - 32))
        d.root.append(entry("Untitled", c, CS, isdir=True, nofat=True))
        mac["Untitled"] = None
        json.dump([d.off(c) - LINE], open(OUT + "/img/%s.offsets.json" % name, "w"))
    if "windows" in parts:                                                  # made by Windows: only the true view has them
        c = d.alloc(1, high=True)
        d.put(c, b"".join(d.file("FromWindows/clip%d.mov" % k, rnd(("t", k), 500000 + k), high=True) for k in range(4)))
        d.put_mac(c, junk("old3", CS))
        d.root.append(entry("FromWindows", c, CS, isdir=True, nofat=True))
        mac["FromWindows"] = None
    save(d, name, mac)


build("grown", ["grown"])
build("maconly", ["maconly"])
build("threesome", ["grown", "maconly", "windows"])


# ---- disks of one make with the factory name LaBox; camera folders number their clips the same way
def labox(name, serial, clips, hidden=0, t=T0):
    d = VDisk("LaBox", serial)
    f = d.alloc(1)
    blob, mac = b"", {}
    for n, seed, size in clips:
        data = rnd(seed, size)
        blob += d.file("CLIPS/" + n, data, t=t)
        mac["CLIPS/" + n] = data
    d.put(f, blob)
    d.root.append(entry("CLIPS", f, CS, isdir=True, nofat=True))
    if hidden:
        c = d.alloc(1, high=True)
        d.put(c, b"".join(d.file("FromWindows/w%d.mov" % k, rnd((name, k), 400000 + k), high=True) for k in range(hidden)))
        d.put_mac(c, bytes([0xF1]) * CS)
        d.root.append(entry("FromWindows", c, CS, isdir=True, nofat=True))
        mac["FromWindows"] = None
    save(d, name, mac, t)


labox("labox_A", 0xAAAA0001, [("C0001.MP4", "A1", 800000), ("C0002.MP4", "A2", 900000), ("C0003.MP4", "A3", 500000)])
labox("labox_B", 0xBBBB0002, [("C0001.MP4", "B1", 810000), ("C0002.MP4", "B2", 910000)], hidden=5, t=T0 + 86400)
labox("labox_C", 0xBBBB0003, [("C0001.MP4", "C1", 1810000), ("C0002.MP4", "C2", 1910000)], t=T0 + 86400)

# ---- 20 ordinary folders, and 3 made by Windows beyond the line (12 files the Mac cannot see)
d = VDisk("DROP", 0xD2090001)
mac, where = {}, []
for k in range(20):
    f = d.alloc(1)
    data = rnd(("low", k), 50000 + k)
    d.put(f, d.file("Day%02d/a.mov" % k, data))
    d.root.append(entry("Day%02d" % k, f, CS, isdir=True, nofat=True))
    mac["Day%02d/a.mov" % k] = data
for k in range(3):
    c = d.alloc(1, high=True)
    where.append(d.off(c))
    d.put(c, b"".join(d.file("Win%d/w%d.mov" % (k, j), rnd(("win", k, j), 300000 + j), high=True) for j in range(4)))
    d.put_mac(c, bytes([0xF1]) * CS)
    d.root.append(entry("Win%d" % k, c, CS, isdir=True, nofat=True))
    mac["Win%d" % k] = None
save(d, "drop", mac)
json.dump(where, open(OUT + "/img/drop.offsets.json", "w"))

# ---- orphan: the Mac wrote Day3's entries into free space, later a video was stored there: three files nothing points to
d = VDisk("ORPHAN", 0x02F40001)
d.root.append(d.file("normal.mov", rnd("normal", 600000)))
c = d.alloc(1, high=True)
lost = [d.file("Day3/C%04d.MP4" % k, rnd(("lost", k), 2_000_000), high=True) for k in range(3)]
d.put(c, bytes(CS))
d.put_mac(c, b"".join(lost))
w = d.wrapped(c)
video = rnd("later video", 2 * CS)
d.mark(w); d.mark(w + 1); d.put(w, video)
d.files["later.mov"] = (sha(video), len(video))
d.root.append(entry("later.mov", w, len(video), nofat=True))
d.root.append(entry("Day3", c, CS, isdir=True, nofat=True))
save(d, "orphan", {"normal.mov": rnd("normal", 600000), "later.mov": video, "Day3": None})
json.dump([d.off(d.bitmap) + (((1 << 26) + 5000 - 2) // 8) // CS * CS], open(OUT + "/img/orphan.offsets.json", "w"))

# ---- RAID and RAID_2
d = VDisk("RAID", 0x5A1D0001)
d.root.append(d.file("day1.mov", rnd("day1", 600000)))
save(d, "raid", {"day1.mov": rnd("day1", 600000)})
d = VDisk("RAID_2", 0x22220002)
d.root.append(d.file("other.mov", rnd("other", 600000)))
save(d, "raid_2", {"other.mov": rnd("other", 600000)})

# ---- a folder made by Windows with three files, one of them with a name of 250 characters
d = VDisk("PROBLEMS", 0x97200001)
mac = {}
for n in ("normal.mov", "clip.mov"):
    data = rnd(n, 600000)
    d.root.append(d.file(n, data)); mac[n] = data
c = d.alloc(1, high=True)
d.put(c, b"".join(d.file("Win/" + n, rnd(("p7", n), 300000), high=True) for n in ("w0.mov", "w1.mov", "L" * 246 + ".mov")))
d.put_mac(c, bytes([0xF1]) * CS)
d.root.append(entry("Win", c, CS, isdir=True, nofat=True))
mac["Win"] = None
save(d, "problems", mac)

# ---- ordinary files; a_bad.mov gets an unreadable spot; day2less: the same disk after a_bad.mov was deleted
for name in ("day2", "day2less"):
    d = VDisk("DAYTWO", 0xDA020001)
    mac = {}
    for n, size in [("a_bad.mov", 1_000_000)] + [("m%d.mov" % k, 200_000 + k) for k in range(3)] + [("z_slow_%02d.mov" % k, 400_000 + k) for k in range(12)]:
        data = rnd(n, size)
        e = d.file(n, data)
        if name == "day2less" and n == "a_bad.mov":
            d.files.pop(n)
            for c in range(d.low_next - 4, d.low_next):
                d.mark(c, False)
            continue
        d.root.append(e); mac[n] = data
    save(d, name, mac)

# ---- Card: made by the Mac beyond the line; one cluster of big.mov was later given to notes.txt
d = VDisk("PARTLY", 0x9A270001)
d.root.append(d.file("normal.mov", rnd("normal", 600000)))
c = d.alloc(1, high=True)
orig = rnd("big", 40 * CS)
big = d.file("Card/big.mov", orig, high=True)
small = d.file("Card/small.mov", rnd("small", 300000), high=True)
notes = rnd("notes", 4096)
d.put(c + 1 + 17, notes)
d.files["notes.txt"] = (sha(notes), 4096)
d.root.append(entry("notes.txt", c + 1 + 17, 4096, nofat=True))
d.put(c, bytes(CS))
d.put_mac(c, (big + small).ljust(CS, b"\0"))
d.root.append(entry("Card", c, CS, isdir=True, nofat=True))
now = orig[:17 * CS] + notes + orig[17 * CS + 4096:]
d.files["Card/big.mov"] = (sha(now), len(now))                              # what is readable today
save(d, "partly", {"normal.mov": rnd("normal", 600000), "notes.txt": notes, "Card/big.mov": now, "Card/small.mov": rnd("small", 300000)})

# ---- hit: the Mac made a folder beyond the line, and wrote its entries into the middle of a film
d = VDisk("HIT", 0x41700001)
mac = {"normal.mov": rnd("normal", 600000)}
d.root.append(d.file("normal.mov", mac["normal.mov"]))
c = d.alloc(1, high=True)
for k in range(2):
    mac["Untitled/C%04d.MP4" % k] = rnd(("h", k), 700000 + k)
blob = b"".join(d.file(n, b, high=True) for n, b in mac.items() if "/" in n).ljust(CS, b"\0")
w = d.wrapped(c)
film = rnd("film", 3 * CS)
for x in range(w - 1, w + 2):
    d.mark(x)
d.put(w - 1, film)
d.put(c, bytes(CS))
d.put_mac(c, blob)
film = film[:CS] + blob + film[2 * CS:]                                      # what is readable today
d.files["wedding.mov"] = (sha(film), len(film)); mac["wedding.mov"] = film
d.root.append(entry("wedding.mov", w - 1, len(film), nofat=True))
d.root.append(entry("Untitled", c, CS, isdir=True, nofat=True))
save(d, "hit", mac)

# ---- a file in the disk's Trash
d = VDisk("TRASH", 0x72A50001)
good = rnd("deleted by mistake", 700000)
d.root.append(d.file("normal.mov", rnd("normal", 600000)))
t1, t2 = d.alloc(1), d.alloc(1)
d.put(t2, d.file(".Trashes/501/deleted_by_mistake.mov", good))
d.put(t1, entry("501", t2, CS, isdir=True, nofat=True))
d.root.append(entry(".Trashes", t1, CS, isdir=True, nofat=True))
save(d, "trash", {"normal.mov": rnd("normal", 600000), ".Trashes/501/deleted_by_mistake.mov": good})

# ---- a disk of 2 TB: one in order, one with damage that has nothing to do with the line
d = VDisk("SMALLOK", 0x5A110001, clusters=SMALL)
d.root.append(d.file("normal.mov", rnd("normal", 600000)))
f = d.alloc(1)
d.put(f, d.file("Day1/c.mov", rnd("c", 400000)))
d.root.append(entry("Day1", f, CS, isdir=True, nofat=True))
save(d, "smallok", {"normal.mov": rnd("normal", 600000), "Day1/c.mov": rnd("c", 400000)})

d = VDisk("SMALLBAD", 0x5A110002, clusters=SMALL)
d.root.append(d.file("normal.mov", rnd("normal", 600000)))
f = d.alloc(1)
d.put(f, d.file("Day1/c.mov", rnd("c", 400000)))
d.root.append(entry("Day1", f, CS, isdir=True, nofat=True))
lost = rnd("bad entry", 500000)                                             # the checksum of its entry is wrong: the Mac does not show it
a = d.alloc(2); d.put(a, lost); d.files["interview.mov"] = (sha(lost), len(lost))
d.root.append(entry("interview.mov", a, len(lost), nofat=True, spoil=0x1234))
save(d, "smallbad", {"normal.mov": rnd("normal", 600000), "Day1/c.mov": rnd("c", 400000)})

# ---- 7.9 TB, all of it before the line; two clips that nothing points to, two files with one cluster in common
d = VDisk("SMALL", 0x50A11001, clusters=30_000_000)
mac = {"one.mov": rnd("s1", 600000), "two.mov": rnd("s2", 600000)}
d.root.append(d.file("one.mov", mac["one.mov"]))
d.root.append(d.file("two.mov", mac["two.mov"]))
for k in range(2):
    d.file("lost/L%d.mov" % k, rnd(("sl", k), 1_500_000))                   # space in use, no entry
a = d.alloc(3)                                                              # the two share their last cluster
x = rnd("shared", 2 * CS); d.put(a, x)
d.root.append(entry("x1.mov", a, 2 * CS, nofat=True)); d.files["x1.mov"] = (sha(x), len(x)); mac["x1.mov"] = x
y = rnd("shared2", CS); d.put(a + 2, y)
z = x[CS:] + y
d.root.append(entry("x2.mov", a + 1, 2 * CS, nofat=True)); d.files["x2.mov"] = (sha(z), len(z)); mac["x2.mov"] = z
save(d, "small", mac)

# ---- one clip whose entry has a wrong checksum: the Mac leaves it out, the read-out gets it
d = VDisk("CARD", 0xE4B0D001)
mac = {"one.mov": rnd("e1", 600000), "Day1/a.mov": rnd("e2", 500000)}
d.root.append(d.file("one.mov", mac["one.mov"]))
f = d.alloc(1)
fine = d.file("Day1/a.mov", mac["Day1/a.mov"])
bad = bytearray(d.file("Day1/b.mov", rnd("e3", 500000)))
bad[12] ^= 0x04                                                             # one bit of its date
d.put(f, fine + bytes(bad))
d.root.append(entry("Day1", f, CS, isdir=True, nofat=True))
save(d, "entrybad", mac)

# ---- a folder made by Windows with two clips; the space of one of them is marked as free (and has other content by now)
d = VDisk("NOTES", 0x50735001)
mac = {"normal.mov": rnd("normal", 600000)}
d.root.append(d.file("normal.mov", mac["normal.mov"]))
c = d.alloc(1, high=True)
a, b = d.file("Win/good.mov", rnd("w good", 500000), high=True), d.file("Win/free.mov", rnd("w free", 500000), high=True)
d.put(c, a + b)
d.put_mac(c, bytes([0xF1]) * CS)
for x in (d.high_next - 2, d.high_next - 1):
    d.mark(x, False)
d.put(d.high_next - 1, rnd("something else", 200000))                       # written over since
d.root.append(entry("Win", c, CS, isdir=True, nofat=True))
mac["Win"] = None
save(d, "notes", mac)

# ---- a disk of which the last part cannot be read (an enclosure that shows too small a disk): nobody knows what is there
d = VDisk("CUT", 0xC0700001)
d.root.append(d.file("normal.mov", rnd("normal", 600000)))
full = d.size
save(d, "cut", {"normal.mov": rnd("normal", 600000)})
p = OUT + "/img/cut.vimg"
b = bytearray(open(p, "rb").read()); b[16:24] = struct.pack("<Q", full - (100 << 30)); open(p, "wb").write(b)

# ---- 100 days of 10 short clips each
d = VDisk("MANY", 0x3A110001)
mac = {}
for k in range(100):
    f = d.alloc(1)
    blob = b""
    for j in range(10):
        n = "Day%03d/C%04d.MP4" % (k, j)
        data = rnd(("many", k, j), 3000 + 10 * k + j)
        blob += d.file(n, data); mac[n] = data
    d.put(f, blob)
    d.root.append(entry("Day%03d" % k, f, CS, isdir=True, nofat=True))
save(d, "many", mac)

# ---- files that two people have thrown away: the one who runs the tests (501), and another one
d = VDisk("TRASHTWO", 0x72A50002)
mine, hers = rnd("mine", 700000), rnd("hers", 800000)
d.root.append(d.file("normal.mov", rnd("normal", 600000)))
t1, t2, t3 = d.alloc(1), d.alloc(1), d.alloc(1)
d.put(t2, d.file(".Trashes/501/mine.mov", mine))
d.put(t3, d.file(".Trashes/502/hers.mov", hers))
d.put(t1, entry("501", t2, CS, isdir=True, nofat=True) + entry("502", t3, CS, isdir=True, nofat=True))
d.root.append(entry(".Trashes", t1, CS, isdir=True, nofat=True))
save(d, "trash2", {"normal.mov": rnd("normal", 600000), ".Trashes/501/mine.mov": mine, ".Trashes/502/hers.mov": hers})

# ---- the disk PULL after its film was deleted (pullless), or got another name (pullnamed)
d = VDisk("PULL", 0x0BA5E002)
mac = {"big.mov": rnd("big", 90_000_000), "m1.mov": rnd("m1", 700000), "m2.mov": rnd("m2", 700000)}
for n in list(mac):
    e = d.file(n, mac[n], high=n == "big.mov")
    if n == "big.mov":
        d.files.pop(n); mac.pop(n)
        for c in range(d.high_next - (-(-90_000_000 // CS)), d.high_next):
            d.mark(c, False)
        continue
    d.root.append(e)
save(d, "pullless", mac)
d = VDisk("PULL", 0x0BA5E002)
mac = {"wedding.mov": rnd("big", 90_000_000), "m1.mov": rnd("m1", 700000), "m2.mov": rnd("m2", 700000)}
for n in mac:
    d.root.append(d.file(n, mac[n], high=n == "wedding.mov"))
save(d, "pullnamed", mac)
# (and after its first clip was deleted too; what was in the places of the two does not matter)
d = VDisk("PULL", 0x0BA5E002)
for n in ("m1.mov", "m2.mov"):
    e = d.file(n, rnd(n[:2], 700000))
    if n == "m1.mov":
        d.files.pop(n)
        for c in range(d.low_next - 3, d.low_next):
            d.mark(c, False)
    else:
        d.root.append(e)
save(d, "pullfew", {"m2.mov": rnd("m2", 700000)})

# ---- Card: made by the Mac beyond the line; all the space of Card/lost.mov was later given to notes.txt
d = VDisk("OVERW", 0x9A270002)
d.root.append(d.file("normal.mov", rnd("normal", 600000)))
c = d.alloc(1, high=True)
lost = d.file("Card/lost.mov", rnd("lost clip", 200000), high=True)
small = d.file("Card/small.mov", rnd("small", 300000), high=True)
notes = rnd("notes", 200000)
d.put(c + 1, notes)
d.files["notes.txt"] = (sha(notes), len(notes))
d.root.append(entry("notes.txt", c + 1, len(notes), nofat=True))
d.put(c, bytes(CS))
d.put_mac(c, (lost + small).ljust(CS, b"\0"))
d.root.append(entry("Card", c, CS, isdir=True, nofat=True))
d.files.pop("Card/lost.mov")
save(d, "overw", {"normal.mov": rnd("normal", 600000), "notes.txt": notes, "Card/lost.mov": notes, "Card/small.mov": rnd("small", 300000)})

# ---- edited: like base, a small text was worked on an hour later (as much space is taken as before); zoneless: like base, its dates have no time zone
import vdisk
for name in ("edited", "zoneless"):
    vdisk.ZONE = 0 if name == "zoneless" else 0x80
    d = VDisk("BASE", 0x0BA5E001)
    text = b"hello" if name == "zoneless" else b"hello" + b", and the notes of a whole day" * 30
    mac = {"a.mov": rnd("a", 700000), "b.mov": rnd("b", 3 << 20), "Day1/c.mov": rnd("c", 400000), "Day1/d.txt": text}
    d.root.append(d.file("a.mov", mac["a.mov"]))
    d.root.append(d.file("b.mov", mac["b.mov"], high=True))
    f = d.alloc(1)
    td = T0 if name == "zoneless" else T0 + 3600
    d.put(f, d.file("Day1/c.mov", mac["Day1/c.mov"]) + d.file("Day1/d.txt", text, t=td))
    d.root.append(entry("Day1", f, CS, isdir=True, nofat=True))
    save(d, name, mac)
    os.utime("%s/shown/%s/Day1/d.txt" % (OUT, name), (td, td))
vdisk.ZONE = 0x80
print("made", OUT)
