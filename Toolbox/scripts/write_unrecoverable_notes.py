#!/usr/bin/python3
"""
write_unrecoverable_notes.py - write "_无法恢复的文件.txt" into every top-level folder of the Rescue mirror that has
something not (fully) recovered, plus an overall "_无法恢复的文件_总表.txt" at the mirror root.

  write_unrecoverable_notes.py [--apply]

Sources (all on Rescue): 报告/0字节文件清单.csv, 报告/被截断的文件清单.csv, logs/r3d_finish/apply*.jsonl,
logs/r3d_bridge/apply.jsonl (segments finished after the lists were made), logs/deleted1/deleted.tsv,
logs/r3d_verify_all_1207.jsonl (whole-mirror RED check, if present), 报告/幽灵文件夹清单.txt (folder names only).
Without --apply the notes are printed (first lines) and written to logs/notes_preview/ only.
A note that exists already is moved to logs/report_old/notes/<folder>_<time>.txt first (never overwritten in place).
What belongs to one rescue only - files to single out, folders whose files were deleted while already empty, notes
on folders that are not footage, texts for ghost folders, extra lines for the overall index - comes from
case_notes.json in the work folder if it is there: see examples/case_notes.example.json.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, csv, json, re, time, collections

M = RP.DEST; W = RP.WORK; R = W + "/报告"; L = W + "/logs"
apply = "--apply" in sys.argv[1:]
NOTE = "_无法恢复的文件.txt"; INDEX = "_无法恢复的文件_总表.txt"
now = time.strftime("%Y-%m-%d %H:%M")
CASE = {}
if os.path.exists(os.path.join(W, "case_notes.json")):
    CASE = json.load(open(os.path.join(W, "case_notes.json"), encoding="utf-8"))
SPECIAL_FILES = CASE.get("special_files", {})     # path -> text: always under 特别说明, whatever the lists say
DISK = CASE.get("disk_name", "坏盘")

items = collections.defaultdict(lambda: collections.defaultdict(list))   # top -> section -> [(rel, text)]
seen = set()


def short(t):
    t = t.split("。身份：")[0]
    t = t.replace("（换下来的被截断原文件保存在 _rescue_work/replaced_originals）", "")
    return t.strip("；。 ")


# names as stored on exFAT use the SFM private-use characters macOS maps to " * : < > ? \\ | space . (the reports
# keep them, e.g. "Products\uf028" = "Products " with a trailing space); the mirror has the real characters
SFM = {0xF020: '"', 0xF021: "*", 0xF022: ":", 0xF023: "<", 0xF024: ">", 0xF025: "?", 0xF026: "\\", 0xF027: "|",
       0xF028: " ", 0xF029: "."}


def add(rel, sec, text):
    rel = rel.translate(SFM)
    if (rel, sec) in seen:
        return
    seen.add((rel, sec))
    items[rel.split("/")[0]][sec].append((rel, text))


S_NONE, S_PART, S_FILL, S_ALMOST, S_MINOR, S_SPECIAL = ("一、完全没找回（文件夹里这个文件还是 0 字节的空文件）",
                                              "二、只找回一部分（已放回原处，能打开的部分都在）",
                                              "三、找回了，但中间或后面有几秒是用定格画面补上的",
                                              "四、基本完整：每一帧都找到了，只有极小一块没法核对（万一放错，最多某处一秒左右的杂音）",
                                              "五、不重要的小文件（不是照片/视频/录音，没有去找）",
                                              "特别说明")

# ---- 0-byte list
rows = list(csv.reader(open(R + "/0字节文件清单.csv", encoding="utf-8-sig")))
for r in rows[1:]:
    t, rel = r[0], r[3]
    if t.startswith(("已找回", "不是你的文件")):
        continue
    if t.startswith("没有找：不是照片"):
        add(rel, S_MINOR, "")
    elif t.startswith(("没找到", "没放")):
        add(rel, S_NONE, short(t))
    elif t.startswith(("只找到开头", "盘上没有这一段的数据")):
        add(rel, S_FILL, short(t))
    else:
        add(rel, S_PART, short(t))

# ---- truncated list
rows = list(csv.reader(open(R + "/被截断的文件清单.csv", encoding="utf-8-sig")))
for r in rows[1:]:
    t, rel = r[0], r[4]
    if t.startswith(("已补全（", "不是你的文件", "其实没有被截断", "用别的文件夹里的完整副本", "不是素材")) or t == "已补全":
        if rel not in SPECIAL_FILES:
            continue
    if rel in SPECIAL_FILES:
        add(rel, S_SPECIAL, SPECIAL_FILES[rel])
    elif "定格画面" in t:
        add(rel, S_FILL, short(t))
    elif t.startswith("基本补全"):
        add(rel, S_ALMOST, short(t))
    else:
        add(rel, S_PART, short(t))

# ---- RED segments finished after the lists were made
def last_rows(path):
    out = {}
    if os.path.exists(path):
        for l in open(path, encoding="utf-8"):
            d = json.loads(l)
            if d.get("out") and not d.get("error"):
                out[d["rel"]] = d
    return out
# segments a clip had when it was deleted (logs/deleted1/deleted.tsv), and which mirror files came back by name (NEW)
del_segs = collections.Counter()
if os.path.exists(L + "/deleted1/deleted.tsv"):
    with open(L + "/deleted1/deleted.tsv", encoding="utf-8") as f:
        f.readline()
        for l in f:
            c = l.rstrip("\n").split("\t")
            mm = re.search(r"_(\d{3})\.R3D$", c[-1])
            if mm:
                d0 = os.path.dirname(c[-1]); del_segs[d0] = max(del_segs[d0], int(mm.group(1)))
came_new = set()
with open(L + "/merge/merge_log.tsv", encoding="utf-8") as f:
    f.readline()
    for l in f:
        c = l.rstrip("\n").split("\t")
        if len(c) > 2 and c[1] == "NEW":
            came_new.add(c[2])
fin1 = {}
for p in ("r3d_finish/apply.jsonl", "r3d_finish/apply_1207_named.jsonl", "r3d_finish/apply_1207_sweep.jsonl"):
    fin1.update(last_rows(os.path.join(L, p)))
fin = dict(fin1); fin.update(last_rows(os.path.join(L, "r3d_bridge/apply.jsonl")))
for rel, d in sorted(fin.items()):
    if any(rel == x for x, _ in seen):
        continue
    first = fin1.get(rel, {})
    fps = d.get("fps") or first.get("fps") or "30000/1000"
    a, b = (int(x) for x in str(fps).split("/")); fpsv = a / b
    if d.get("mode") == "close":
        last = int(str(d.get("out_frame_range", "0-0")).split("-")[-1] or 0)
        segn = int(re.search(r"_(\d{3})\.R3D$", rel).group(1))
        more = del_segs.get(os.path.dirname(rel), 0)
        extra = ""
        if rel in came_new:
            extra = "。这条片子当初被删除过，是按删除记录找回来的"
            if more > segn:
                extra += "；它原来有 %d 段，第 %d 段以后的位置已被别的文件盖掉，找不回来" % (more, segn + 1)
        add(rel, S_PART, "后半段不在盘上（位置已被别的文件占用）；这一段现存的 %d 帧（%.1f 秒）已整理成能正常打开的片段，片子在这里提前结束%s"
            % (d["kept_frames"], d["kept_frames"] / fpsv,
               "（整条片子现在长 %.1f 秒，从头到尾逐帧核对过）" % (last / fpsv) if last else "") + extra)
    elif d.get("mode") == "fill":
        kept = d.get("kept_frames"); fill = d.get("fill_frames")
        if kept is None or fill is None:       # r3d_bridge row: the surviving frames are those of the r3d_finish row
            kept = first.get("kept_frames") or 0; fill = (d.get("out_frames") or 0) - kept
        add(rel, S_FILL, "后半段不在盘上；现存的 %d 帧原样保留，后面缺的 %d 帧（%.1f 秒）用最后一帧的定格画面补齐、这几秒没有声音，"
            "整条片子能接着播到下一段" % (kept, fill, fill / fpsv))
    else:
        add(rel, S_FILL, "盘上没有这一段的数据；为了让整条片子能从头播到尾，这一段用定格画面和静音补齐")

# ---- known leftovers
for folder in CASE.get("deleted_lost_folders", []):    # folders whose files were deleted while already 0 bytes
    lost = []
    if os.path.exists(L + "/deleted1/deleted.tsv"):
        with open(L + "/deleted1/deleted.tsv", encoding="utf-8") as f:
            head = f.readline().rstrip("\n").split("\t")
            for l in f:
                d = dict(zip(head, l.rstrip("\n").split("\t")))
                b = os.path.basename(d["path"])
                if d["path"].startswith(folder.rstrip("/") + "/") and not b.startswith("._"):
                    lost.append(b)
    if lost:
        shots = sorted(set(os.path.splitext(b)[0] for b in lost))
        add(folder.rstrip("/") + "/", S_SPECIAL,
            "这个文件夹里原来有 %d 个文件（%s 到 %s），后来被删掉了，而且删之前就已经是 0 字节的空文件——"
            "数据当初就没有写进这块盘，盘上找不到。原来的存储卡如果还在，那是唯一的来源。名单：%s"
            % (len(shots), shots[0], shots[-1], "、".join(shots)))

for folder, text in CASE.get("folder_notes", {}).items():   # e.g. a game library: not footage, it re-downloads
    add(folder, S_SPECIAL, text)

# ---- whole-mirror RED check (if it has run)
vr = os.path.join(L, "r3d_verify_all_1207.jsonl")
red_bad = []
last_verdict = {}
if os.path.exists(vr):
    for l in open(vr, encoding="utf-8"):
        d = json.loads(l)
        last_verdict[d["clip"]] = d          # a clip checked again after a fix: the last line counts
    for d in last_verdict.values():
        if d.get("verdict") != "COMPLETE":
            red_bad.append(d)
            rel_clip = os.path.relpath(d["clip"], M)
            probs = d.get("problems") or []
            covered = [x for x, _ in seen if x.startswith(rel_clip + "/")]
            if covered and not d.get("missing_segments"):
                continue
            txt = "整条 RED 片子核对没通过（%s）：%s" % (d.get("verdict"), "；".join(
                (p if isinstance(p, str) else "%s 在第 %s 帧处中断（%s）" % (p.get("segment"), p.get("first_bad_frame"), p.get("stop")))
                for p in probs[:3]) or ("缺第 %s 段" % d.get("missing_segments")))
            add(rel_clip + "/", S_PART, txt)

# ---- ghost folders (names from the report) that sit inside a top folder
ghost_inside = collections.defaultdict(list)
gt = open(R + "/幽灵文件夹清单.txt", encoding="utf-8").read()
sec4 = gt.split("四、盘上找不到任何文件记录")[1].split("这些文件夹建起来了")[0] if "四、盘上找不到任何文件记录" in gt else ""
ghosts = [x.strip() for x in sec4.splitlines() if x.strip() and not x.strip().startswith(("（", "("))]
ghosts = [g for g in ghosts if re.match(r"^[^\s].*", g) and len(g) < 120 and not g.endswith("）")]
for g in ghosts:
    if "/" in g:
        ghost_inside[g.split("/")[0]].append(g)


def section_lines(top):
    out = []
    secs = items.get(top, {})
    order = [S_SPECIAL, S_NONE, S_PART, S_FILL, S_ALMOST, S_MINOR]
    for s in order:
        lst = secs.get(s, [])
        if not lst:
            continue
        if s == S_MINOR:
            ext = collections.Counter(os.path.splitext(r)[1].lower() or "（无扩展名）" for r, _ in lst)
            out.append("【%s】共 %d 个" % (s, len(lst)))
            out.append("  这些都不是素材：很多本来就是空文件（比如 __init__.py、.gitkeep），RED 的 .rtn 是缩略图、clip.cdl 是调色参数，"
                       "RED 软件会重新生成；程序/系统的缓存和日志也不影响使用。按类型：" + "，".join("%s %d 个" % kv for kv in ext.most_common()))
            for r, _ in sorted(lst):
                out.append("    " + r[len(top) + 1:])
        else:
            out.append("【%s】共 %d 个" % (s, len(lst)))
            for r, t in sorted(lst):
                name = r[len(top) + 1:] or "（整个文件夹）"
                out.append("  ● " + name)
                if t:
                    out.append("    " + t)
        out.append("")
    if ghost_inside.get(top):
        out.append("【原盘上打不开的子文件夹】")
        for g in ghost_inside[top]:
            out.append("  ● " + g[len(top) + 1:] + "：" + GHOST_TEXT.get(g, "原盘上这个子文件夹的目录记录没有了，盘上也没有找到任何属于它的文件"
                       "（三条证据都说明它多半当时就是空的）。如果当时往里拷过东西，原来的存储卡或硬盘还在的话请保留"))
        out.append("  （详见 _rescue_work/报告/幽灵文件夹清单.txt）")
        out.append("")
    return out


GHOST_TEXT = CASE.get("ghost_text", {})               # ghost folder -> what it was
# ghost folders known to have been empty: on their own they do not earn a folder a note
BENIGN_GHOSTS = set(CASE.get("benign_ghosts", []))


def needs_note(top):
    return bool(items.get(top)) or any(g not in BENIGN_GHOSTS for g in ghost_inside.get(top, []))


def note_text(top):
    secs = items.get(top, {})
    only_minor = set(secs) <= {S_MINOR} and not ghost_inside.get(top)
    head = ["这个文件夹（%s）的恢复情况说明" % top, "写于 %s。这里只列出没能完整恢复的东西；没列出来的照片/视频/录音都已完整恢复、放在原来的位置。" % now, ""]
    if only_minor:
        head.append("结论：这个文件夹里的照片、视频、录音都已完整恢复。只有下面这些不重要的小文件是空的。")
    else:
        parts = [("完全没找回", S_NONE), ("只找回一部分", S_PART), ("用定格画面补过几秒", S_FILL), ("基本完整、有一小块没法核对", S_ALMOST)]
        said = ["%s %d 个" % (a, len(secs.get(b, []))) for a, b in parts if secs.get(b)]
        if said:
            head.append("结论：" + "，".join(said) +
                        ("（另有特别说明，见下）" if secs.get(S_SPECIAL) or ghost_inside.get(top) else "") + "。")
        else:
            head.append("结论：除了下面写的，其他照片、视频、录音都已完整恢复。")
    head.append("")
    return ("\n".join(head + section_lines(top)) + "\n").replace("（0.0 秒）", "（不到 0.1 秒）")


tops = sorted(t for t in set(items) | set(ghost_inside) if needs_note(t))
os.makedirs(L + "/notes_preview", exist_ok=True)
written = []
for top in tops:
    txt = note_text(top)
    folder = os.path.join(M, top)
    with open(os.path.join(L, "notes_preview", top.replace("/", "_") + ".txt"), "w", encoding="utf-8") as f:
        f.write(txt)
    if apply:
        if not os.path.isdir(folder):
            print("no folder in the mirror:", top); continue
        dst = os.path.join(folder, NOTE)
        if os.path.lexists(dst):
            os.makedirs(L + "/report_old/notes", exist_ok=True)
            os.rename(dst, os.path.join(L, "report_old/notes", "%s_%s.txt" % (top.replace("/", "_"), time.strftime("%Y%m%d_%H%M%S"))))
        with open(dst, "w", encoding="utf-8") as f:
            f.write(txt)
        written.append(top)
# ---- the overall index at the mirror root
top_ghosts = [g for g in ghosts if "/" not in g]
idx = ["%s 抢救：没能完整恢复的东西（总表）" % DISK, "写于 %s" % now, "",
       "每个有问题的文件夹里都放了一份“%s”，写着那个文件夹里具体是哪些文件、现在是什么情况。" % NOTE,
       "没有这个文件的文件夹 = 里面的照片/视频/录音都已完整恢复。", "",
       "一、各文件夹（完全没找回 / 只找回一部分 / 用定格画面补过几秒 / 基本完整 / 不重要的小文件）"]
for top in tops:
    secs = items.get(top, {})
    idx.append("  %-60s %3d / %3d / %3d / %3d / %3d%s" % (top, len(secs.get(S_NONE, [])), len(secs.get(S_PART, [])),
               len(secs.get(S_FILL, [])), len(secs.get(S_ALMOST, [])), len(secs.get(S_MINOR, [])),
               "   ＋特别说明" if secs.get(S_SPECIAL) or ghost_inside.get(top) else ""))
idx += ["",
        "二、特别要注意的"] + ["  ● " + x for x in CASE.get("index_notes", [])] + [
        "  ● 原盘上打不开、里面也找不到任何文件的文件夹（%d 个在最上层）：%s。它们多半当时就是空的，"
        "详见 _rescue_work/报告/幽灵文件夹清单.txt；在子文件夹里的，写在各自上层文件夹的说明里（排查问题时新建的几个空文件夹只记在清单里）。" % (len(top_ghosts), "、".join(top_ghosts)),
        "  ● _Recovered_from_FreeSpace/没有名字的素材（不知道原来在哪个文件夹）：从空闲区找回、但查不到原名和原文件夹的素材"
        "。里面有一份 说明.txt。",
        "  ● _Recovered_from_FreeSpace/carved：空闲区里扫出来、认不出是什么的原始数据块（.bin 文件），"
        "里面没有能认出来的照片/视频了。需要空间时可以删。",
        "",
        "三、这些东西在哪里能看到更细的说明",
        "  _rescue_work/报告/0字节文件清单.csv、被截断的文件清单.csv：每个文件一行（用 Numbers 或 Excel 打开）",
        "  _rescue_work/报告/00_总览.md：整个抢救过程的说明",
        "  _rescue_work/报告/清盘前检查.txt：清空坏盘之前的核对结果，和清空前要你自己确认的几件事",
        "  _rescue_work/报告/重复的文件_说明.txt：好盘上重复的文件（只是列出来，没有删）", ""]
if apply:
    dst = os.path.join(M, INDEX)
    if os.path.lexists(dst):
        os.makedirs(L + "/report_old/notes", exist_ok=True)
        os.rename(dst, os.path.join(L, "report_old/notes", "总表_%s.txt" % time.strftime("%Y%m%d_%H%M%S")))
    with open(dst, "w", encoding="utf-8") as f:
        f.write("\n".join(idx))
with open(os.path.join(L, "notes_preview", "_总表.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(idx))
for top in tops:
    secs = items.get(top, {})
    print("%-55s none %3d  part %3d  fill %3d  minor %3d  special %d  ghost %d" % (
        top[:55], len(secs.get(S_NONE, [])), len(secs.get(S_PART, [])), len(secs.get(S_FILL, [])),
        len(secs.get(S_MINOR, [])), len(secs.get(S_SPECIAL, [])), len(ghost_inside.get(top, []))))
print(len(tops), "folders;", "written" if apply else "preview only", len(written))
print("RED clips not COMPLETE in the whole-mirror check:", len(red_bad) if os.path.exists(vr) else "(check not finished)")
