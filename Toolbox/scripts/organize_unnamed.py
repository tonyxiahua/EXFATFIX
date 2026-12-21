#!/usr/bin/python3
"""
organize_unnamed.py - give the free-space files that have no name and no known folder a readable name and put them,
sorted by kind, under $RESCUE_RECOVERED/<FOLDER>/; files that are not real files (garbage a
carver mistook for text) go to $RESCUE_WORK/superseded/carved_junk_1207/.
Moves only (same volume, os.rename); deletes nothing; never overwrites.  Also writes FOLDER/说明.txt.

  organize_unnamed.py PLAN.tsv [--apply]

PLAN columns: src (relative to _Recovered_from_FreeSpace) | dst (relative to _Recovered_from_FreeSpace, or
'JUNK:<name>' for _rescue_work/superseded/carved_junk_1207/<name>) | note (Chinese, goes into 说明.txt)
Log: logs/merge/unnamed_organize_1207.tsv (one row per file), one line in logs/merge/README_moves.txt.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, time

RR = RP.RECOVERED; W = RP.WORK
JUNK = W + "/superseded/carved_junk_1207"
LOG = W + "/logs/merge/unnamed_organize_1207.tsv"; README = W + "/logs/merge/README_moves.txt"
plan_path = sys.argv[1]; apply = "--apply" in sys.argv[2:]
rows = []
with open(plan_path, encoding="utf-8") as f:
    head = f.readline().rstrip("\n").split("\t")
    for line in f:
        if line.strip():
            rows.append(dict(zip(head, line.rstrip("\n").split("\t"))))
bad = 0; dsts = set()
for r in rows:
    r["_src"] = os.path.join(RR, r["src"])
    r["_dst"] = os.path.join(JUNK, r["dst"][5:]) if r["dst"].startswith("JUNK:") else os.path.join(RR, r["dst"])
    why = ""
    if not os.path.isfile(r["_src"]):
        why = "source missing"
    elif os.path.lexists(r["_dst"]):
        why = "destination taken"
    elif r["_dst"] in dsts:
        why = "destination twice in the plan"
    dsts.add(r["_dst"])
    r["_bytes"] = os.path.getsize(r["_src"]) if not why else 0
    print("%s %-45s -> %s" % ("REFUSE(" + why + ")" if why else "OK", r["src"], r["dst"]))
    bad += bool(why)
if bad:
    sys.exit("%d rows refused - nothing moved" % bad)
if apply:
    t = time.strftime("%Y-%m-%d %H:%M:%S"); new = not os.path.exists(LOG); folders = set()
    with open(LOG, "a", encoding="utf-8") as lg:
        if new:
            lg.write("time\tfrom\tto\tbytes\tnote\n")
        for r in rows:
            os.makedirs(os.path.dirname(r["_dst"]), exist_ok=True)
            os.rename(r["_src"], r["_dst"])
            lg.write("%s\t%s\t%s\t%d\t%s\n" % (t, os.path.relpath(r["_src"], RP.DEST),
                                               os.path.relpath(r["_dst"], RP.DEST), r["_bytes"], r["note"]))
            if not r["dst"].startswith("JUNK:"):
                folders.add(r["dst"].split("/")[0])
    for top in folders:
        mine = [r for r in rows if r["dst"].split("/")[0] == top]
        txt = os.path.join(RR, top, "说明.txt")
        if os.path.lexists(txt):
            txt = os.path.join(RR, top, "说明_%s.txt" % time.strftime("%Y%m%d_%H%M%S"))
        with open(txt, "w", encoding="utf-8") as o:
            o.write("这个文件夹里的文件，是从 Expansion 硬盘的“空闲区”（已删除、没有目录记录的地方）里找回来的。\n"
                    "它们的原名和原来所在的文件夹都已经查不到了：硬盘上没有它们的目录记录，你现在的文件夹里也没有和它们对应的\n"
                    "0 字节文件或缺口，而且在别处也没有一模一样的副本——多半是很早以前就被删掉的东西。\n"
                    "所以没法“放回原处”，只好按类型放在这里，名字是按文件内容起的（日期/时间是文件里记的录制或拍摄时间，洛杉矶时间）。\n"
                    "需要的就拖到你想放的地方；不需要的可以整个删掉（删之前先看一眼）。\n\n")
            sub = None
            for r in sorted(mine, key=lambda x: x["dst"]):
                s = os.path.dirname(r["dst"])
                if s != sub:
                    o.write("\n[%s]\n" % s.split("/", 1)[1] if "/" in s else "\n")
                    sub = s
                o.write("  %s  （%.1f MB）%s\n" % (os.path.basename(r["dst"]), r["_bytes"] / 1e6,
                                                 ("：" + r["note"]) if r["note"] else ""))
    with open(README, "a", encoding="utf-8") as rd:
        rd.write("%s\t%d unnamed free-space files (no directory entry, no placeholder, no copy in the mirror) renamed by "
                 "content and sorted by kind into _Recovered_from_FreeSpace/%s/ (+ 说明.txt); garbage 'text' files to "
                 "_rescue_work/superseded/carved_junk_1207; rows in logs/merge/unnamed_organize_1207.tsv (plan %s)\n"
                 % (t, len(rows), "/".join(sorted(folders)), os.path.basename(plan_path)))
    print("moved", len(rows))
