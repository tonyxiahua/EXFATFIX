#!/usr/bin/python3
"""
psid_tree.py - read the (id, parent id, name) records out of a copy of a Spotlight psid.db (the index's path store) and
list what Spotlight had recorded INSIDE given folders.  Two record layouts are seen:
  A: 04 X | parent u64 | len u16 | name\\0 | 2 bytes | id u32        B: X 04 | id u32 | parent u64 | len u16 | name\\0
with X == 12 + len.  Read-only on the input.

  psid_tree.py PSID.db OUT.tsv FOLDER_PATH ...
"""
import sys, re, struct, collections
SRC, OUT = sys.argv[1:3]; WANT = sys.argv[3:]
d = open(SRC, "rb").read()
recs = set()                                    # (id, parent, name)
for m in re.finditer(rb"[^\x00-\x1f][^\x00]{0,600}\x00", d):
    s = m.start(); ln = m.end() - s                     # incl. the NUL
    if s < 14 or struct.unpack_from("<H", d, s - 2)[0] != ln:
        continue
    p = s - 2; X = (12 + ln) & 0xFF
    try:
        name = d[s:m.end() - 1].decode("utf-8")
    except UnicodeDecodeError:
        continue
    parent = struct.unpack_from("<Q", d, p - 8)[0]
    if parent >> 40:
        continue
    if d[p - 13] == 4 and d[p - 14] == X:
        recs.add((struct.unpack_from("<I", d, p - 12)[0], parent, name))
    elif d[p - 10] == 4 and d[p - 9] == X and m.end() + 6 <= len(d):
        recs.add((struct.unpack_from("<I", d, m.end() + 2)[0], parent, name))
by_id = collections.defaultdict(set); kids = collections.defaultdict(set)
for (i, par, name) in recs:
    by_id[i].add((par, name)); kids[par].add((i, name))
def ids_of(path):
    cur = {2}
    for comp in path.split("/"):
        cur = {i for par in cur for (i, n) in kids.get(par, ()) if n == comp}
    return cur
def walk(i, depth, out, pre):
    for (c, n) in sorted(kids.get(i, ()), key=lambda x: x[1]):
        out.append((pre + n, c))
        if depth < 6 and c != i:
            walk(c, depth + 1, out, pre + n + "/")
print("records", len(recs), "ids", len(by_id))
with open(OUT, "w", encoding="utf-8") as o:
    o.write("folder\tfolder_ids\tchild_path\tchild_id\n")
    for w in WANT:
        ids = ids_of(w); out = []
        for i in ids:
            walk(i, 0, out, "")
        print("%-62s ids %-22s items recorded inside: %d" % (w, ",".join(map(str, sorted(ids))) or "-", len(out)))
        for (cp, c) in out[:12]:
            print("      ", cp)
        for (cp, c) in out:
            o.write("%s\t%s\t%s\t%d\n" % (w, ",".join(map(str, sorted(ids))), cp, c))
