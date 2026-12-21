#!/usr/bin/python3
"""
cut_status.py - the current result for every cut-off file of the original list (CSV for the user, Chinese headers).
Read-only on everything except OUT_CSV.

  cut_status.py ORIGINAL_CUT_LIST.csv OUT_CSV

Reads the logs of every completion step under $RESCUE_WORK/logs (whole-file completion, tail
completion, tail search, RED stitching, orphan-index completion, complete copies, playable beginnings, frame checks)
and gives each file its best result.  A file counts as completed only when a log says it was written after its checks.
A completed file that was put back into its own folder (merge_restored.py, logs/merge/merge_log.tsv) is shown there,
with the checks that were made for it in restored/ (mergelog.now_at).
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, json, csv, unicodedata, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mergelog import now_at, swapped, MERGED

W = RP.WORK; LG = W + "/logs"; RR = RP.RECOVERED
SRC, OUT = sys.argv[1:3]
SFM = {0xF001 + i: chr(1 + i) for i in range(31)}
SFM.update({0xF020: '"', 0xF021: "*", 0xF022: ":", 0xF023: "<", 0xF024: ">", 0xF025: "?", 0xF026: "\\",
            0xF027: "|", 0xF028: " ", 0xF029: "."})


def norm(p):
    p = p or ""
    for pre in [x + "/" for x in (RP.optional("SOURCE"), RP.DEST) if x]:
        if p.startswith(pre):
            p = p[len(pre):]
    return unicodedata.normalize("NFC", "/".join(c.translate(SFM).rstrip(" .") for c in p.split("/")))


def jsonl(name):
    p = os.path.join(LG, name); out = []
    if os.path.exists(p):
        for line in open(p, encoding="utf-8", errors="surrogateescape"):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def gb(x):
    return "%.2f" % (x / 1e9) if x else ""


res = {}          # path -> (rank, result text, where, check text)
src_rows = list(csv.reader(open(SRC, encoding="utf-8-sig")))
want = {norm(r[src_rows[0].index("文件（Expansion 上的路径）")]) for r in src_rows[1:]}
dst_of = {}       # the name on Rescue (a folder name may end in a space there, e.g. "Products ")
with open(W + "/logs/copy_main.manifest.tsv", encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t"); iP, iD = h.index("relpath"), h.index("dst_relpath")
    for line in f:
        p = line.rstrip("\n").split("\t"); k = norm(p[iP])
        if k in want:
            dst_of[k] = p[iD] or p[iP]


def at(root, d, key="path"):
    return RR + root + (d.get("dest") or dst_of.get(norm(d[key])) or d[key])


def put(path, rank, text, where="", chk=""):
    k = norm(path)
    if k not in res or rank < res[k][0]:
        res[k] = (rank, text, where, chk)


# ---- completed (rank 1-2)
for d in jsonl("complete_cut1.jsonl"):
    if d.get("ok"):
        put(d["path"], 1, "已补全（现存部分和主拷贝逐字节相同，文件结构从头对到尾）", at("/restored/", d))
for f in ("tail1/tail_complete1.jsonl", "tail1/tail_complete2.jsonl", "tail1/tail_complete2b.jsonl",
          "tail1/tail_complete2_nr3d.jsonl", "tail1/tail_search.jsonl"):
    for d in jsonl(f):
        if d.get("written"):
            put(d["path"], 1, "已补全（后半段在空闲区找到，每一帧都核对过）",
                at("/restored_review/" if d.get("review") else "/restored/", d))
for d in jsonl("r3d1/r3d_stitch.jsonl"):
    if d.get("written"):
        put(d["path"], 1, "已补全（RED：按帧号接上后半段，每一帧都核对过）", at("/restored/", d))
for d in jsonl("moov1/gap_fill.jsonl"):
    if d.get("written"):
        if d.get("verdict") == "PROVEN" and not d.get("review"):
            put(d["path"], 1, "已补全（用盘上找到的文件末尾索引，每一帧都核对过）", at("/restored/", d))
        elif d.get("verdict") == "PROVEN" and not d.get("lost_clusters"):
            # every frame found and checked; only clusters that no frame check covers (most likely sound only, which
            # has no structure to check) were placed by the file's own order
            put(d["path"], 2, "基本补全：每一帧画面都找到并核对过；只有 %d 小块（每块 256 KB，很可能是声音）没有办法核对，"
                "万一放错，最多是某处一秒左右的杂音。放在 restored_review，需要你看一下" % d.get("unpinned_clusters", 0),
                at("/restored_review/", d))
        else:
            secs = d.get("damaged_seconds") or []
            span = "、".join("%d:%05.2f–%d:%05.2f" % (a // 60, a % 60, b // 60, b % 60) for a, b in secs[:8])
            put(d["path"], 2, "基本补全：%d 个数据块被后来的文件覆盖、找不回，填成了空白（%d 帧受影响%s）；其余每一帧都核对过。"
                "放在 restored_review，需要你看一下" % (d.get("lost_clusters", 0), d.get("damaged_frames", 0),
                                                       "，播放到 " + span + " 处" if span else ""),
                at("/restored_review/", d))
# ---- written to a third disk ($RESCUE_EXTRA) because the rescue disk was full: gap_fill.py run with its
# OUT / REVIEW roots there and its own log; "dest" is relative to that root
SSD = RP.optional("EXTRA")
for d in jsonl("moov1/gap_fill_ssd.jsonl"):
    if d.get("written"):
        rev = bool(d.get("review"))
        put(d["path"], 2 if rev else 1,
            ("基本补全（每一帧画面都找到并核对过，有几小块没法核对）" if rev else "已补全（用盘上找到的文件末尾索引，每一帧都核对过）")
            + "；因为好盘空间不够，放在另一块盘上，没有放回原文件夹",
            SSD + ("/restored_review/" if rev else "/restored/") + d["dest"])
pr = os.path.join(LG, "photo1/photo_restore.tsv")
if os.path.exists(pr):
    for r in csv.DictReader(open(pr, encoding="utf-8"), delimiter="\t"):
        put(r["path"], 1, "已补全（照片：后半段在空闲区找到；RAW 完整解码，和相机自带的全尺寸预览图处处一致）",
            RR + "/" + r["dest"], "通过（RAW 完整解码，和预览图比对一致）")
pp = os.path.join(LG, "photo1/photo_partial.tsv")
if os.path.exists(pp):
    for r in csv.reader(open(pp, encoding="utf-8"), delimiter="\t"):
        jpg = os.path.join(RP.DEST, os.path.splitext(r[1])[0] + ".JPG")
        if os.path.isfile(jpg):                   # (12-07) the JPEG was put next to the RAW in its own folder
            put(r[1], 2, "RAW 只找回一部分（后半段有一块已被后来的文件占用；文件夹里的 %s 就是找回的这一部分）；"
                "相机存在文件里的全尺寸 JPEG（4240×2832）完整，已取出，存成同名的 %s 放在旁边"
                % (os.path.basename(r[1]), os.path.basename(jpg)), jpg, "通过（JPEG 完整解码）")
        else:
            put(r[1], 2, "RAW 只找回一部分（后半段有一块已被后来的文件占用）；相机存在文件里的全尺寸 JPEG（4240×2832）完整，已取出，"
                "放在 restored_review", RR + "/" + r[2], "通过（JPEG 完整解码）")
pn = os.path.join(LG, "photo1/photo_notes.tsv")
if os.path.exists(pn):
    for r in csv.DictReader(open(pn, encoding="utf-8"), delimiter="\t"):
        put(r["path"], int(r["rank"]), r["result"])
re_ = os.path.join(LG, "restore_eds/restore_moves.tsv")
if os.path.exists(re_):
    for r in csv.DictReader(open(re_, encoding="utf-8", errors="surrogateescape"), delimiter="\t"):
        if r["from"].startswith("COMPLETED:") and r["to"].startswith("restored/"):
            put(r["to"][len("restored/"):], 1, "已补全（照片：现存的开头接上空闲区里的后半段，画面完整）", RR + "/" + r["to"],
                "通过（完整解码）")
uc = os.path.join(LG, "use_copies/use_copies.tsv")
if os.path.exists(uc):
    for r in csv.DictReader(open(uc, encoding="utf-8", errors="surrogateescape"), delimiter="\t"):
        if r["status"] in ("COPIED", "ALREADY_RESTORED"):
            put(r["damaged"], 1, "用别的文件夹里的完整副本（逐字节相同的同一个文件）：" + r["copy"],
                at("/restored/", r, "damaged"))

# ---- (12-06/12-07) RED segments whose missing end is not on the disk any more, finished by r3d_finish.py ("fill": the
# kept frames + still frames up to the segment's normal length, so that the clip plays on into the next segment;
# "close": the kept frames closed as the end of the clip) or r3d_bridge.py, put back into the
# mirror (merge_log REPLACE_FINISHED); for the same file the later tool's row wins.  Only what is in the mirror now counts.
MIR = RP.DEST
BACK = "；已放回原文件夹（换下来的被截断原文件保存在 _rescue_work/replaced_originals）"
RED_LOOK = "（这台电脑上没有 RED 解码器，请在 DaVinci 或 REDCINE-X 里看一下）"


def fps_of(s):
    a, _, b = (s or "0/1").partition("/")
    return float(a) / float(b or 1)


FIN = {}
for f in ("r3d_finish/apply.jsonl", "r3d_bridge/apply.jsonl"):
    for d in jsonl(f):
        prev = FIN.get(norm(d["rel"]))
        if d.get("kept_frames") is None and prev:
            d["kept_frames"] = prev.get("kept_frames")
        if not d.get("fps") and prev:
            d["fps"] = prev.get("fps")
        FIN[norm(d["rel"])] = d
for k, d in FIN.items():
    m = os.path.join(MIR, d["rel"])
    if MERGED.get(unicodedata.normalize("NFC", d["rel"])) != d.get("out_bytes") or not os.path.isfile(m) \
            or os.path.getsize(m) != d.get("out_bytes"):
        continue
    fps = fps_of(d.get("fps")) or 30.0; kept = d.get("kept_frames") or 0; total = d.get("out_frames") or 0
    tc = d.get("timecode_check") or {}
    tc_ok = bool(tc) and all(v.get("computed_next") == v.get("next_segment") for v in tc.values())
    if d.get("mode") == "fill":
        put(d["rel"], 2, "后半段不在盘上（位置已被别的文件占用）；现存的 %d 帧原样保留，后面缺的 %d 帧（%.1f 秒）用最后一帧的定格画面补齐、"
            "这几秒没有声音，整条片子能接着播到下一段%s" % (kept, total - kept, (total - kept) / fps, BACK), m,
            "RED 结构核对通过" + ("，时间码和下一段正好接上" if tc_ok else "") + RED_LOOK)
    elif d.get("mode") == "close":
        put(d["rel"], 2.9, "后半段不在盘上（位置已被别的文件占用）；现存的 %d 帧（%.1f 秒）已整理成能正常打开的片段，片子在这里提前结束%s"
            % (kept, kept / fps, BACK), m, "RED 结构核对通过" + RED_LOOK)
# ---- (12-07) a whole file whose damaged frames show the last good frame instead (freeze_frames.py), put back
for d in jsonl("freeze/freeze_apply.jsonl"):
    rel = d["src"]
    for pre in (RR + "/restored_review/", RR + "/restored/"):
        if rel.startswith(pre):
            rel = rel[len(pre):]
    m = os.path.join(MIR, rel)
    if not os.path.isfile(m) or os.path.getsize(m) != d.get("out_bytes"):
        continue
    n = len(d.get("damaged_frames") or [])
    span = "、".join("%d:%05.2f–%d:%05.2f" % (x["seconds"][0] // 60, x["seconds"][0] % 60, x["seconds"][1] // 60,
                                               x["seconds"][1] % 60) for x in d.get("freeze") or [])
    put(rel, 1.5, "已补全，但其中 %d 帧（播放到 %s 处，约 %.1f 秒）的数据被后来的文件覆盖、找不回，这几帧用前一帧的定格画面补位%s；"
        "其余 %d 帧逐帧核对过%s" % (n, span, sum(x["seconds"][1] - x["seconds"][0] for x in d.get("freeze") or []),
                              "，声音完整" if not d.get("silent_seconds") else "，有几秒没有声音", d["frames"] - n, BACK),
        m, "通过（从头到尾解码，0 个错误）")
# ---- (12-06) cut-off files whose index is not on the disk: a new index for the part that is there (atomos_rebuild.py /
# avc_rebuild.py), put back by place_playable.py (REPLACE_PLAYABLE)
for f in ("atomos/t001_apply.json", "atomos/red_mov_apply.json"):
    p = os.path.join(LG, f)
    if not os.path.exists(p):
        continue
    d = json.load(open(p, encoding="utf-8"))
    rel = d["out"]
    for pre in (RR + "/atomos_rebuilt/", RR + "/avc_rebuilt/"):
        if rel.startswith(pre):
            rel = rel[len(pre):]
    m = os.path.join(MIR, rel)
    if not d.get("ok") or not os.path.isfile(m) or os.path.getsize(m) != d.get("output_bytes"):
        continue
    s = d["seconds"]; tot = ""
    if d.get("mdat_size_declared") and d.get("bytes_there"):
        T = s * d["mdat_size_declared"] / d["bytes_there"]
        tot = "（原长约 %d 小时 %02d 分）" % (T // 3600, T % 3600 // 60) if T >= 3600 else "（原长约 %d 分钟）" % round(T / 60)
    put(rel, 3, "后半段没找到（盘上没有它的文件末尾索引，后面的数据也找不到）；现存的开头 %d:%02d%s 已重建索引、修成能播放的视频%s"
        % (s // 60, s % 60, tot, BACK), m, "通过（从头到尾解码，0 个错误）")

# ---- not completed: what is there (rank 3-5)
pc = os.path.join(W, "报告/修好的视频开头_清单.csv")
if os.path.exists(pc):
    for r in csv.DictReader(open(pc, encoding="utf-8-sig")):
        if r["结果"].startswith("已修好"):
            put(r["文件（原来的路径）"], 3, "后半段没找到；开头 %.0f 秒已修成能播放的视频（在 playable_start）"
                % float(r["修好后能播放的长度（秒）"]), r["修好的文件放在"],
                "通过（从头到尾解码，0 个错误）" if r["解码错误"] == "0" else "")
for d in jsonl("playable2/trim_playable.jsonl") + jsonl("playable2/trim_index.jsonl"):
    if d.get("result") == "playable" and d.get("checked", True) and str(d.get("check", "")).startswith("RED"):
        put(d["path"], 3, "后半段没找到；开头 %.0f 秒已整理成索引完整的独立文件（在 playable_start），请在 DaVinci 或 REDCINE-X 里打开确认"
            % d["seconds"], d["dest"], "RED 帧头逐帧核对通过（这台电脑上没有 RED 解码器，没能解码）")
    elif d.get("result") == "playable" and d.get("checked", True):
        put(d["path"], 3, "后半段没找到；开头 %.0f 秒已修成能播放的视频（在 playable_start）" % d["seconds"], d["dest"],
            "通过（从头到尾解码，0 个错误）")
# ---- Nikon RED (R3D NE) redone by r3dne_complete.py with a check of every frame for being THIS clip's frame; its
# result replaces what tail_partial.py made of the same file (that check could not tell clips apart)
RED_CHK = "逐帧核对通过：帧头、帧计数（确认是这条片段的画面）、每个切片标记（这台电脑上没有 RED 解码器，没能解码）"
r3dne_done = set()


def secs_list(sus):
    """the play times of the suspect FRAMES (a frame can have more than one unchecked stretch: listed once)"""
    out = []
    for f_, sec in sorted({s["frame"]: s["second"] for s in sus}.items()):
        t = "%d:%04.1f" % (sec // 60, sec % 60)
        if t not in out:                          # neighbouring frames can show the same tenth of a second
            out.append(t)
    return "、".join(out[:12]) + ("…" if len(out) > 12 else "")


def n_frames(sus):
    return len({s["frame"] for s in sus})


for d in jsonl("r3dne/r3dne_complete.jsonl"):
    k = norm(d["path"]); res_ = d.get("result")
    sus = d.get("suspect_frames") or []; iu = d.get("n_clusters_in_use", 0)
    if res_ == "complete":
        put(d["path"], 1, "已补全（尼康 RED：后半段在空闲区找到，每一帧都核对过，确认都是这条片段自己的画面）", d["dest"], RED_CHK)
    elif res_ == "complete_for_review":
        txt = "基本补全（尼康 RED：每一帧都核对过帧头、帧计数和切片标记）"
        if sus:
            txt += "；其中 %d 帧有一段只核对得了位置、没法确认是这条片段的（在 %s 处）" % (n_frames(sus), secs_list(sus))
        if iu:
            txt += "；%d 个数据块现在登记在别的文件名下，但内容核对是这条片段的" % iu
        put(d["path"], 2, txt + "；放在 restored_review，请在 DaVinci 或 REDCINE-X 里看一下", d["dest"], RED_CHK)
    elif res_ == "playable":
        total = d["seconds"] * d["video_frames_all"] / d["video_frames_kept"]
        txt = ("后半段只找到一部分；逐帧确认是这条片段自己的画面后，开头 %d:%02d（原长 %d:%02d）已整理成索引完整的独立文件"
               "（在 playable_start）" % (d["seconds"] // 60, d["seconds"] % 60, total // 60, total % 60))
        if sus:
            txt += "；其中 %d 帧有一段只核对得了位置（在 %s 处）" % (n_frames(sus), secs_list(sus))
        put(d["path"], 2.8, txt + "；请在 DaVinci 或 REDCINE-X 里打开确认", d["dest"], RED_CHK)
    elif res_ == "failed" and "nothing found beyond" in d.get("why", ""):
        pass
    else:
        continue
    r3dne_done.add(k)
for d in jsonl("playable3/tail_partial.jsonl"):
    if d.get("result") != "playable" or norm(d["path"]) in r3dne_done:
        continue
    total = d["seconds"] * d["video_frames_all"] / d["video_frames_kept"]
    sus = d.get("suspect_frames") or []
    red = str(d.get("check", "")).startswith("RED")
    txt = "后半段只找到一部分；连同找到的部分，开头 %.0f 秒（原长 %.0f 秒）已%s（在 playable_start）" % (
        d["seconds"], total, "整理成索引完整的独立文件" if red else "修成能播放的视频")
    if sus:
        txt += "；其中 %d 帧只核对了开头，中段没法核对（在第 %s 秒处），画面如果有问题会在这些位置" % (
            len(sus), "、".join("%.1f" % s["second"] for s in sus[:12]) + ("…" if len(sus) > 12 else ""))
    if red:
        txt += "；请在 DaVinci 或 REDCINE-X 里打开确认"
    put(d["path"], 2.9, txt, d["dest"],
        "RED 帧头逐帧核对通过（这台电脑上没有 RED 解码器，没能解码）" if red else "通过（从头到尾解码，0 个错误）")
# ---- a longer version whose last frames had bad data, cut at the key frame before them (trim_at.py; "placed" rows)
for d in jsonl("playable3/trim_at.jsonl"):
    if d.get("result") != "placed":
        continue
    put(d["path"], 2.9, "后半段只找到一部分；连同找到的部分，开头 %d:%02d（原长 %d:%02d）已修成能播放的视频（在 playable_start）；"
        "再往后几帧有坏数据，在坏数据前面的关键帧处截止" % (d["seconds"] // 60, d["seconds"] % 60,
                                       d["original_seconds"] // 60, d["original_seconds"] % 60),
        d["dest"], "通过（从头到尾解码，0 个错误）")
why = {"NOT_BEHIND": "后半段不在盘上（位置已被别的文件占用），只能从原存储卡找",
       "NOT_FOUND": "后半段没找到（盘上找过，没有一处对得上）",
       "WRONG_DATA_BEHIND": "后半段没找到（紧跟在后面的数据不是这个文件的）",
       "NO_INDEX_UNDER_HYPOTHESIS": "后半段没找到（文件末尾的索引不在原位）",
       "NO_CANDIDATE": "后半段没找到（文件末尾的索引在盘上找不到）",
       "DOES_NOT_FIT": "后半段没找到（找到的索引和现存部分对不上）",
       "NO_TAIL_HOLDS": "后半段没找到（索引找到了，但它后面的数据对不上）",
       "JOIN_WITH_TAIL_FAILS": "后半段没找到（中间一段接不上）",
       "TOO_MANY_PIECES": "后半段没找到（碎成太多块，没能全部找齐）",
       "NOT_CUT": "其实没有被截断"}
for f, rank in (("r3d1/r3d_stitch.jsonl", 4), ("moov1/gap_fill.jsonl", 4), ("tail1/tail_search.jsonl", 4),
                ("tail1/tail_complete2b.jsonl", 5), ("tail1/tail_complete2.jsonl", 5), ("tail1/tail_complete2_nr3d.jsonl", 5),
                ("tail1/tail_complete1.jsonl", 5)):
    for d in jsonl(f):
        if f == "moov1/gap_fill.jsonl" and not d.get("written") and d.get("verdict") == "PROVEN":
            put(d["path"], 3, "后半段已全部找到，每一帧都核对过；但 Rescue 盘空间不够（文件 %.0f GB），还没写出来，"
                "腾出空间后约半小时就能写好" % (d.get("file_bytes", 0) / 1e9))
        elif f == "moov1/gap_fill.jsonl" and not d.get("written") and d.get("verdict") == "NOT_FOUND" \
                and d.get("frames_good"):
            put(d["path"], 4, "后半段只找到一部分：%d 帧里开头 %d 帧对上了，再往后有几块数据在盘上找不到了（已被后来的文件覆盖）"
                % (d.get("frames", 0), d["frames_good"]))
        elif not d.get("written") and d.get("verdict") in why:
            put(d["path"], rank, why[d["verdict"]])
mm = os.path.join(LG, "moov1/moov_match.tsv")
if os.path.exists(mm):
    gf_seen = {norm(d["path"]) for d in jsonl("moov1/gap_fill.jsonl")}
    running = set()
    for r in csv.DictReader(open(mm, encoding="utf-8", errors="surrogateescape"), delimiter="\t"):
        if r["verdict"] in why:
            put(r["path"], 6, why[r["verdict"]])
        elif r["verdict"] == "MATCH" and norm(r["path"]) not in gf_seen:
            running.add(norm(r["path"]))
    # index found and proven to belong to the file, completion not finished yet (gap_fill has no line for it)
    for k in running:
        cur = res.get(k)
        if cur and cur[0] <= 2:
            continue
        txt = "正在补全（盘上找到了它的文件末尾索引，和现存部分逐帧核对过；正在按索引找回中间缺的数据）"
        where = chk = ""
        if cur and cur[0] == 3 and "；" in cur[1]:
            txt += "；在这之前，" + cur[1].split("；", 1)[1]
            where, chk = cur[2], cur[3]
        res[k] = (2.5, txt, where, chk)

# ---- frame checks of what was written
fc = {}
for d in jsonl("sample_check/restored_videos.jsonl"):
    if d.get("path"):
        fc[os.path.realpath(d["path"])] = d

head, body = src_rows[0], src_rows[1:]
ip = head.index("文件（Expansion 上的路径）")
for r in body:
    p = r[ip]
    if p.startswith(".Spotlight-V100/"):
        put(p, 8, "不是你的文件（Mac 自动生成的搜索索引），不需要恢复")
    elif p.startswith(("SteamLibrary/",)) and not p.lower().endswith((".mp4", ".mov", ".jpg", ".arw")):
        put(p, 8, "不是素材（游戏文件 / 下载的安装包和压缩包），先没有处理")
    elif p.lower().endswith((".jpg", ".arw", ".nef", ".cr3", ".cr2", ".raf", ".dng")):
        put(p, 8, "被截断的照片，还没有处理")
# ---- Nikon RED: the frame-counter check (r3dne_verify.py) of the file that is there; a record holds only for a file
# of the size it was made for
rv = {}
for d in jsonl("r3dne/verify_counter2.jsonl"):
    if d.get("path"):
        rv[os.path.realpath(d["path"])] = d
for k, (rank, text, where, chk) in list(res.items()):
    cur, was = now_at(where)
    d = rv.get(os.path.realpath(was)) if was else None
    if not d or not os.path.isfile(cur) or d.get("size") != os.path.getsize(cur):
        continue
    if d.get("result") == "one clip":
        chk = (chk + "；" if chk else "") + "帧计数逐帧核对：从头到尾是同一个片段"
    elif d.get("result") == "MIXED OR DAMAGED":
        bad = [s for s in d.get("stretches", []) if s.get("d") != 0]
        if bad:
            a, b = bad[0]["from_second"], bad[-1]["to_second"]
            text += "；注意：逐帧核对帧计数发现其中 %d 帧（%d:%04.1f–%d:%04.1f）是别的片段的画面，正在重做" % (
                sum(s["last"] - s["first"] + 1 for s in bad), a // 60, a % 60, b // 60, b % 60)
        else:
            text += "；注意：逐帧核对发现有帧头损坏，正在重做"
        chk = (chk + "；" if chk else "") + "帧计数核对：混有别的片段"
    else:
        continue
    res[k] = (rank, text, where, chk)
cnt = collections.Counter()
with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["现在的结果", "放在哪里", "逐帧检查"] + head)
    for r in sorted(body, key=lambda r: (res.get(norm(r[ip]), (9,))[0], r[ip])):
        rank, text, where, chk = res.get(norm(r[ip]), (9, "还没有处理", "", ""))
        where, was = now_at(where)
        if where != was:                              # put back into its own folder: say so instead of the old place
            for a, b in (("（在 playable_start）", ""), ("。放在 restored_review，", "。"), ("；放在 restored_review，", "；"),
                         ("放在 restored_review", "原来放在 restored_review")):
                text = text.replace(a, b)
            text += "；已放回原文件夹" + ("（换下来的被截断原文件保存在 _rescue_work/replaced_originals）" if swapped(where) else "")
        if chk:
            pass
        elif where and os.path.isfile(where):
            d = fc.get(os.path.realpath(was))
            if d and d.get("size") == os.path.getsize(where):
                chk = "通过" if d.get("verdict") == "OK" else "有问题：%s" % d.get("verdict")
            elif where.lower().endswith((".mp4", ".mov")):
                chk = "排队中"
        elif where:
            chk = "文件不在预期的位置"
        cnt[text.split("（")[0].split("：")[0].split("；")[0]] += 1
        w.writerow([text, where, chk] + r)
for k, v in cnt.most_common():
    print(v, k)
