#!/usr/bin/python3
"""
zero_status.py - the current result for every 0-byte file of the original list (CSV for the user, Chinese headers).
Read-only on everything except OUT_CSV.

  zero_status.py ORIGINAL_ZERO_LIST.csv OUT_CSV

A file counts as found when its content is in $RESCUE_RECOVERED/restored/ under its own path,
or was put back from there into its own folder (merge_restored.py, logs/merge/merge_log.tsv; mergelog.now_at); how it
was found comes from the move logs of each step (latest move wins); for a file not found, the reason comes from the
matching plan.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, json, csv, unicodedata, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mergelog import now_at

W = RP.WORK; LG = W + "/logs"; RR = RP.RECOVERED
SRC, OUT = sys.argv[1:3]
SFM = {0xF001 + i: chr(1 + i) for i in range(31)}
SFM.update({0xF020: '"', 0xF021: "*", 0xF022: ":", 0xF023: "<", 0xF024: ">", 0xF025: "?", 0xF026: "\\",
            0xF027: "|", 0xF028: " ", 0xF029: "."})


def norm(p):
    p = p or ""
    for pre in [x + "/" for x in (RP.optional("SOURCE"), RP.DEST) if x] + [RR + "/restored/", "restored/"]:
        if p.startswith(pre):
            p = p[len(pre):]
    return unicodedata.normalize("NFC", "/".join(c.translate(SFM).rstrip(" .") for c in p.split("/")))


def tsv(name):
    p = os.path.join(LG, name)
    return list(csv.DictReader(open(p, encoding="utf-8", errors="surrogateescape"), delimiter="\t")) if os.path.exists(p) else []


def jsonl(name):
    p = os.path.join(LG, name); out = []
    if os.path.exists(p):
        for line in open(p, encoding="utf-8", errors="surrogateescape"):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


rows = list(csv.reader(open(SRC, encoding="utf-8-sig")))
head, body = rows[0], rows[1:]
ip = head.index("文件（Expansion 上的路径）")
want = {norm(r[ip]) for r in body}
dst_of = {}
with open(LG + "/copy_main.manifest.tsv", encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t"); iP, iD = h.index("relpath"), h.index("dst_relpath")
    for line in f:
        p = line.rstrip("\n").split("\t"); k = norm(p[iP])
        if k in want:
            dst_of[k] = p[iD] or p[iP]

# how each restored file got there (latest move wins)
how = {}
M = {"capture time": "按拍摄时间对上", "deleted twin": "按删除记录里同名、同时间的文件", "embedded name": "按 RED 文件头里写着的文件名",
     "camera counter": "按相机计数器"}


def mv(t, to, text):
    k = norm(to)
    if k not in how or t >= how[k][0]:
        how[k] = (t, text)


for r in tsv("restore2/restore2_moves.tsv"):
    mv(r["time"], r["to"], M.get(r["method"], r["method"]))
for r in tsv("counter_fix/counter_fix_moves.tsv"):
    mv(r["time"], r["to"], M.get(r["method"], r["method"]))
for r in tsv("unnamed_restore/unnamed_moves.tsv"):
    mv(r["time"], r["to"], "空闲区里没有名字的文件：" + r["evidence"])
for r in tsv("restore_eds/restore_moves.tsv"):
    if r["to"].startswith("restored/"):
        mv(r["time"], r["to"], "按编号顺序和拍摄时间")
for r in tsv("deleted_restore/assemble_log.tsv"):
    mv(r["time"], r["dest"], "从删除记录找回（误删的文件）")
for r in tsv("zero_pieces/assemble_log.tsv"):          # 12-06: zero_pieces_survey / end_time_match / complete copies
    ev = r.get("evidence", "")
    if ev.startswith("complete copy"):
        txt = "别的文件夹里的完整副本（那一份已补全并逐帧检查过）"
    elif ev.startswith("complete carved video"):
        txt = "空闲区里的完整视频，按录制结束时间对上（这台相机的文件时间只记结束时间，整个文件夹统一差 1 小时）"
    else:
        txt = "空闲区里分成两块（开头一块、文件索引在另一块），按文件自己的索引拼回"
    mv(r["time"], r["dest"], txt)
REVIEW = {norm(r["dest"]): r for r in tsv("zero_pieces/assemble_review_log.tsv")}
for r in tsv("use_copies/use_copies.tsv"):
    if r["status"] in ("COPIED", "ALREADY_RESTORED"):
        mv(r["time"], r["damaged"], "别的文件夹里的完整副本：" + r["copy"])
for f in ("tail1/tail_complete1.jsonl", "tail1/tail_complete2.jsonl", "tail1/tail_search.jsonl", "r3d1/r3d_stitch.jsonl",
          "moov1/gap_fill.jsonl"):
    for d in jsonl(f):
        if d.get("written") and not d.get("review"):
            mv("9999", d.get("dest") or d["path"], "找到开头后又补全了后半段")
for d in jsonl("zero_pieces/r3d_stitch_a003.jsonl"):     # 12-06: RED pieces from the free space completed from the disk
    if d.get("written"):
        mv("9999", d.get("dest") or d["path"], "空闲区里找到开头一段，按 RED 文件自己的结构从硬盘上接着找全"
                                               "（帧号和前后两段都接上，结尾索引完全对上）")
R3D_OK = {norm(d.get("dest") or d["path"]) for d in jsonl("zero_pieces/r3d_stitch_a003.jsonl") if d.get("written")}
LOST = {}
for d in jsonl("zero_pieces/r3d_stitch_a003_dryrun.jsonl"):
    t = (d.get("tried") or {}).get("contiguous") or {}
    if d.get("verdict") == "NOT_BEHIND" and t.get("frames"):
        nff = d.get("next_segment_first_frame"); have = t["frames"] - 1    # the last frame walked runs past the piece
        tot = (nff - t["first_frame"]) if nff and t.get("first_frame") is not None else None
        LOST[norm(d["path"])] = ("只找到一部分，没放：只有开头 %d 帧%s，后面的部分在硬盘上已经被别的文件覆盖，没法补全"
                                 % (have, "（整段应有 %d 帧）" % tot if tot else ""))
# ---- (12-06/12-07) RED segments with no data on the disk (r3d_bridge.py "bridge": still frames + silence so that the
# clip plays from its first to its last segment) or only a beginning (r3d_finish.py "fill": kept frames + still frames;
# "close": kept frames closed as the end of the clip), put back into the mirror; only what is in the mirror now counts
FINZ = {}
_fin = {}
for f in ("r3d_finish/apply.jsonl", "r3d_bridge/apply.jsonl"):
    for d in jsonl(f):
        k = norm(d["rel"]); prev = _fin.get(k)
        if d.get("kept_frames") is None and prev:
            d["kept_frames"] = prev.get("kept_frames")
        if not d.get("fps") and prev:
            d["fps"] = prev.get("fps")
        _fin[k] = d
_fps_seen = {}
for d in _fin.values():                                     # a bridge row has no fps: take the clip's from another row
    if d.get("fps"):
        _fps_seen[os.path.dirname(d["rel"])] = d["fps"]
for k, d in _fin.items():
    m = os.path.join(RP.DEST, d["rel"])
    if k not in want or not os.path.isfile(m) or os.path.getsize(m) != d.get("out_bytes"):
        continue
    a, _, b = (d.get("fps") or _fps_seen.get(os.path.dirname(d["rel"])) or "30/1").partition("/")
    fps = float(a) / float(b or 1); tot = d.get("out_frames") or 0; kept = d.get("kept_frames") or 0
    clip = os.path.basename(os.path.dirname(d["rel"]))[:-4]
    if d.get("mode") == "bridge":
        FINZ[k] = (m, "盘上没有这一段的数据；为了让整条片子 %s 能从头播到尾，这一段用前一帧的定格画面和静音补齐（%d 帧，%.1f 秒），"
                      "帧号和时间码都接上了；已放回原文件夹" % (clip, tot, tot / fps))
    elif d.get("mode") == "fill":
        FINZ[k] = (m, "只找到开头 %d 帧（整段应有 %d 帧），后面的数据已被别的文件覆盖；缺的 %d 帧（%.1f 秒）用最后一帧的定格画面补齐、"
                      "这几秒没有声音，整条片子能接着播到下一段；已放回原文件夹" % (kept, tot, tot - kept, (tot - kept) / fps))
    elif d.get("mode") == "close":
        FINZ[k] = (m, "只找到开头 %d 帧（%.1f 秒），后面的数据已被别的文件覆盖；已整理成能打开的片段，片子在这里提前结束；已放回原文件夹"
                   % (kept, kept / fps))
plan = {}
for r in tsv("restore2/restore2_plan.tsv"):
    plan[norm(r["path"])] = r["status"]
for r in tsv("restore_counter/restore_counter_plan.tsv"):
    plan.setdefault(norm(r["path"]), "COUNTER_" + r["status"])
fc = {}
for d in jsonl("sample_check/restored_videos.jsonl"):
    if d.get("path"):
        fc[os.path.realpath(d["path"])] = d
WHY = {"AMBIGUOUS": "没放：同一时刻有好几个候选，分不清是哪一个",
       "NO_MATCH": "没找到：盘上没有它的内容（多半已被覆盖，或当初就没写进去）",
       "INCOMPLETE_PIECE": "只找到一部分，没放"}
MEDIA = (".jpg", ".jpeg", ".arw", ".nef", ".cr2", ".cr3", ".raf", ".dng", ".heic", ".png", ".tif", ".tiff",
         ".mp4", ".mov", ".r3d", ".mxf", ".avi", ".mts", ".wav", ".mp3", ".m4a")
cnt = collections.Counter(); cbytes = collections.Counter()
with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["现在的结果", "放在哪里", "检查"] + head)
    out = []
    for r in body:
        p = r[ip]; k = norm(p); dst = dst_of.get(k, p)
        fpath, was = now_at(os.path.join(RR, "restored", dst))
        if k in REVIEW:
            f2, w2 = now_at(os.path.join(RR, "restored_review", dst))
            if f2 != w2:                      # put back into its own folder on the user's word (12-06)
                fpath, was = f2, w2
                how[k] = ("9999", "空闲区里的完整视频，开始时间分秒不差、在盘上紧挨着同一晚的其他素材；你看过画面后确认是它")
        chk = ""; where = ""
        if k in FINZ:
            where, text = FINZ[k]; chk = "RED 结构核对通过（这台电脑上没有 RED 解码器，请在 DaVinci 或 REDCINE-X 里看一下）"
            cnt["用定格画面补齐"] += 1
        elif os.path.isfile(fpath) and os.path.getsize(fpath) > 0 and how.get(k, ("", ""))[1].startswith(
                "空闲区里没有名字的文件：只找回"):
            # (12-07) only the beginning was on the disk: put back as a playable beginning (evidence says how much)
            text = how[k][1].replace("空闲区里没有名字的文件：", "", 1) + ("；已放回原文件夹" if fpath != was else "")
            where = fpath
            if "解码 0 错误" in text:          # a video cut to its playable beginning
                chk = "通过（从头到尾解码，0 个错误）"; cnt["只找回一部分（能播放的开头）"] += 1
            else:                              # (12-07) a RAW photo of which only the beginning survived
                chk = ""; cnt["只找回一部分（RAW 照片只有开头）"] += 1
        elif os.path.isfile(fpath) and os.path.getsize(fpath) > 0:
            text = "已找回（%s）" % how.get(k, ("", "按名字/时间对上"))[1] + ("；已放回原文件夹" if fpath != was else "")
            where = fpath
            d = fc.get(os.path.realpath(was))
            if d and d.get("size") == os.path.getsize(fpath):
                chk = "逐帧检查通过" if d.get("verdict") == "OK" else "逐帧检查：%s" % d.get("verdict")
            elif k in R3D_OK:
                chk = "RED 结构逐帧核对通过"
            elif p.lower().endswith((".mp4", ".mov")):
                chk = "逐帧检查排队中"
            cnt["已找回"] += 1; cbytes["已找回"] += os.path.getsize(fpath)
        elif k in REVIEW and os.path.isfile(os.path.join(RR, "restored_review", dst)):
            fpath = os.path.join(RR, "restored_review", dst); where = fpath
            text = "找到了一个很可能的，但还不能确定：开始时间分秒不差、在盘上紧挨着同一天的其他素材，但结束时间对不上；放在 restored_review，需要你看一下"
            d = fc.get(os.path.realpath(fpath))
            if d and d.get("size") == os.path.getsize(fpath):
                chk = "逐帧检查通过" if d.get("verdict") == "OK" else "逐帧检查：%s" % d.get("verdict")
            cnt["找到了，等你看"] += 1
        elif p.startswith(".Spotlight-V100/") or "/.Spotlight-V100/" in p:
            text = "不是你的文件（Mac 自动生成的搜索索引），不需要找"; cnt["不是你的文件"] += 1
        elif os.path.basename(p).startswith("._") or os.path.basename(p) in (".DS_Store", "Thumbs.db"):
            text = "不是你的文件（系统自动生成的附属小文件），不需要找"; cnt["不是你的文件"] += 1
        elif plan.get(k, "").startswith("COUNTER_"):
            text = "没找到：按相机计数器核对，对应的那一张不在盘上"; cnt["没找到"] += 1
        elif k in LOST:
            text = LOST[k]; cnt["只找到一部分，没放"] += 1
        elif plan.get(k) in WHY:
            text = WHY[plan[k]]; cnt[text.split("：")[0]] += 1
        elif not p.lower().endswith(MEDIA):
            text = "没有找：不是照片/视频/录音（%s）" % (os.path.splitext(p)[1] or "无扩展名"); cnt["没有找（不是素材）"] += 1
        else:
            text = "没找到"; cnt["没找到"] += 1
        out.append([text, where, chk] + r)
    out.sort(key=lambda x: (not x[0].startswith("已找回"), x[0][:2], x[3 + ip]))
    w.writerows(out)
for k, v in cnt.most_common():
    print(v, k, ("%.2f TB" % (cbytes[k] / 1e12)) if cbytes[k] else "")
