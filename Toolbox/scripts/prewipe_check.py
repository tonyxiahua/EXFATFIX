#!/usr/bin/python3
"""
prewipe_check.py - last check before the Expansion disk is wiped.  Reads logs and lists only; writes only its outputs.

  prewipe_check.py OLD_DUALWALK.tsv NEW_DUALWALK.tsv MIRROR_INDEX.tsv MERGE_LOG.tsv OUT_PREFIX

1. CHANGES   Expansion now (NEW raw walk) against the walk the copy was checked with (OLD): entries added, removed or
             changed (size / modification time / first cluster).  macOS housekeeping folders are counted apart.
2. FILES     every file on Expansion in the NEW walk (both views: the true one and the one macOS saw, which is what
             the copy was made from) against the Rescue mirror at the same path:
               SAME            same size in the mirror (the copy was checked by re-reading it, logs/verify_main)
               ZERO_FILLED     0 bytes on Expansion, recovered content in the mirror (merge_log)
               ZERO_LEFT       0 bytes on Expansion and still 0 bytes in the mirror (listed in the 0-byte report)
               REPLACED        a cut file replaced by a longer/fixed version in the mirror (merge_log)
               TRASH_SAVED     in Expansion's .Trashes; same size under _Recovered_Trash_from_Expansion
               SYMLINK         a symbolic link (an "XSym" file on exFAT), recreated as a real link in the mirror
               SYSTEM          macOS / Windows housekeeping (.Spotlight-V100, .fseventsd, System Volume Information,
                               $RECYCLE.BIN, .TemporaryItems, .DocumentRevisions-V100)
               MISSING / SIZE_DIFF / TRASH_MISSING   problems: not in the mirror, or a different size with no log row
Names are compared after NFC normalisation and the SFM mapping macOS uses on exFAT (U+F020..U+F029 -> " * : < > ? \\ | space .).

Outputs: OUT_PREFIX.summary.json, OUT_PREFIX.problems.tsv, OUT_PREFIX.changes.tsv
"""
import os, sys, json, collections, unicodedata

old_p, new_p, idx_p, mlog_p, out = sys.argv[1:6]
SYSTEM = (".Spotlight-V100/", ".fseventsd/", "System Volume Information/", "$RECYCLE.BIN/", ".TemporaryItems/",
          ".DocumentRevisions-V100/")
TRASH = ".Trashes/"
SFM = {0xF020: '"', 0xF021: "*", 0xF022: ":", 0xF023: "<", 0xF024: ">", 0xF025: "?", 0xF026: "\\", 0xF027: "|",
       0xF028: " ", 0xF029: "."}


def key(p):
    return unicodedata.normalize("NFC", p.translate(SFM))


def walk(p):
    rows = {}
    with open(p, encoding="utf-8", errors="surrogateescape") as f:
        head = f.readline().rstrip("\n").split("\t")
        for l in f:
            r = dict(zip(head, l.rstrip("\n").split("\t", len(head) - 1)))
            if r.get("view") not in ("B", "T", "M") or r.get("kind") not in ("f", "d"):
                continue
            rows[(r["view"] if r["view"] == "M" else "BT", r["path"])] = r
    return rows


old, new = walk(old_p), walk(new_p)

# ---- 1. changes
changes = []
cnt_chg = collections.Counter()
for k in set(old) | set(new):
    a, b = old.get(k), new.get(k)
    sysdir = k[1].startswith(SYSTEM) or k[1] + "/" in SYSTEM
    if a and b:
        diff = [f for f in ("size", "mtime", "first_cluster", "kind") if a[f] != b[f]]
        if not diff:
            continue
        what = "changed:" + ",".join(diff)
    else:
        what = "added" if b else "removed"
    cnt_chg[("system " if sysdir else "") + what.split(":")[0]] += 1
    changes.append((what, "system" if sysdir else "", k[0], k[1], (a or {}).get("size", ""), (b or {}).get("size", ""),
                    (a or {}).get("mtime", ""), (b or {}).get("mtime", "")))
with open(out + ".changes.tsv", "w", encoding="utf-8", errors="surrogateescape") as f:
    f.write("what\tsystem\tview\tpath\told_size\tnew_size\told_mtime\tnew_mtime\n")
    for c in sorted(changes, key=lambda c: (c[1], c[3])):
        f.write("\t".join(str(x) for x in c) + "\n")

# ---- mirror index + merge log
mirror = {}
with open(idx_p, encoding="utf-8", errors="surrogateescape") as f:
    next(f)
    for l in f:
        s, mt, bt, ino, nl, path = l.rstrip("\n").split("\t", 5)
        mirror[key(path)] = int(s)
symlinks = set()  # macOS keeps symlinks on exFAT as small "XSym" files; the mirror has real links (logs/symlinks_recreated.tsv)
_sl = os.path.join(os.path.dirname(mlog_p), "..", "symlinks_recreated.tsv")
if os.path.exists(_sl):
    with open(_sl, encoding="utf-8", errors="surrogateescape") as f:
        next(f)
        for l in f:
            c = l.rstrip("\n").split("\t")
            if len(c) >= 4 and c[3] in ("created", "exists"):
                symlinks.add(key(c[1]))
logged = collections.defaultdict(set)
with open(mlog_p, encoding="utf-8", errors="surrogateescape") as f:
    next(f)
    for l in f:
        c = l.rstrip("\n").split("\t")
        if len(c) >= 3:
            logged[key(c[2])].add(c[1])

# ---- 2. every file now on Expansion
cnt = collections.Counter(); byt = collections.Counter(); problems = []
seen = set()
for (view, path), r in sorted(new.items(), key=lambda kv: kv[0][1]):
    if r["kind"] != "f":
        continue
    if (path, r["size"]) in seen:
        continue
    seen.add((path, r["size"]))
    size = int(r["size"])
    if path.startswith(SYSTEM):
        st = "SYSTEM"
    elif path.startswith(TRASH):
        rel = path[len(TRASH):]  # .Trashes/<item>: saved as _Recovered_Trash_from_Expansion/<item>
        m = mirror.get(key("_Recovered_Trash_from_Expansion/" + rel))
        st = "TRASH_SAVED" if m == size else "TRASH_MISSING"
    else:
        k = key(path)
        m = mirror.get(k)
        acts = logged.get(k, set())
        if m is None:
            st = "MISSING"
        elif m == size:
            st = "ZERO_LEFT" if size == 0 else "SAME"
        elif k in symlinks:
            st = "SYMLINK"
        elif size == 0:
            st = "ZERO_FILLED" if acts else "SIZE_DIFF"
        else:
            st = "REPLACED" if acts else "SIZE_DIFF"
    cnt[st] += 1; byt[st] += size
    if st in ("MISSING", "SIZE_DIFF", "TRASH_MISSING"):
        problems.append((st, view, path, size, mirror.get(key(path)), ",".join(sorted(logged.get(key(path), [])))))
with open(out + ".problems.tsv", "w", encoding="utf-8", errors="surrogateescape") as f:
    f.write("status\tview\tpath\texpansion_size\tmirror_size\tmerge_log_actions\n")
    for p in problems:
        f.write("\t".join("" if x is None else str(x) for x in p) + "\n")
summary = {"changes": dict(cnt_chg), "files": dict(cnt), "bytes": dict(byt), "problems": len(problems),
           "old_entries": len(old), "new_entries": len(new)}
json.dump(summary, open(out + ".summary.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps(summary, indent=1, ensure_ascii=False))
for p in problems[:40]:
    print("\t".join("" if x is None else str(x) for x in p))
