#!/usr/bin/python3
"""
report_rebuild.py - lists for the user (CSV, Chinese headers):
  1. the cut-off DJI/iPhone videos: what was made playable, or where a complete copy of the same file is
  2. every damaged file (0 bytes or cut off) that has a complete copy in another folder, with the playback check

  report_rebuild.py APPLY_LOG MIRROR_ROOT OUT_CSV [COPIES_TSV COPIES_CHECK_LOG OUT_COPIES_CSV]
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, json, csv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib

LOG, MIRROR, OUT = sys.argv[1:4]
COPIES, CHECK, OUT2 = (sys.argv[4:7] + [None, None, None])[:3]
PLAYABLE = RP.RECOVERED + "/playable_start/"


def jsonl(path):
    out = []
    if path and os.path.exists(path):
        for line in open(path):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


copies = {}
if COPIES:
    with open(COPIES) as f:
        next(f)
        for line in f:
            x = line.rstrip("\n").split("\t")
            if x[7] == "yes" and x[0] not in copies:
                copies[x[0]] = dict(zip(["damaged", "kind", "damaged_size", "copy", "copy_size", "confidence", "evidence",
                                         "copy_complete", "note"], x))
check = {r["copy"]: r for r in jsonl(CHECK)}


def mmss(s):
    s = int(round(float(s)))
    if s >= 3600:
        return "%d 小时 %02d 分 %02d 秒" % (s // 3600, s % 3600 // 60, s % 60)
    return "%d 分 %02d 秒" % (s // 60, s % 60) if s >= 60 else "%d 秒" % s


def check_text(crel):
    c = check.get(crel)
    if not c:
        return "还没检查"
    if c.get("error"):
        return "检查出错：" + c["error"]
    if c.get("kind") == "photo":
        if c.get("decoded"):
            return "照片完整（文件结构一直对到结尾），能正常打开（%s）" % c["decoded"].replace("x", "×")
        return "照片结构完好" if c.get("structure_ok") else "照片结构不完整"
    if c.get("decode_errors") == 0:
        return "从头到尾播放检查通过（%s，0 个错误）" % mmss(c.get("duration_s", 0))
    return "播放检查有 %d 个错误（%s），见 copies_check.jsonl" % (c.get("decode_errors"), mmss(c.get("duration_s", 0)))


rows = {}
for r in jsonl(LOG):
    rows[r["rel"]] = r                       # the last attempt counts
with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["文件（原来的路径）", "结果", "修好后能播放的长度（秒）", "帧数", "解码错误", "现存大小 GB", "原来完整大小 GB（约）",
                "声画对齐", "当模板的完好文件", "修好的文件放在", "说明"])
    for rel in sorted(rows):
        r = rows[rel]
        full = ""
        try:
            md = [x for x in mp4lib.top_level(os.path.join(MIRROR, rel)) if x[0] == b"mdat"]
            if md and md[0][3]:
                full = round((md[0][1] + md[0][3]) / 1e9, 2)
        except OSError:
            pass
        live = round(os.path.getsize(os.path.join(MIRROR, rel)) / 1e9, 2)
        cp = copies.get(rel)
        if cp:
            note = "%s：%s" % ("这个文件在另一个文件夹里有完整的同一份", check_text(cp["copy"]))
            if r.get("frames"):
                note += "；playable_start 里那段只有开头的版本可以不用"
            w.writerow([rel, "不用修：有完整的", "", "", "", live, round(int(cp["copy_size"]) / 1e9, 2), "原样",
                        "", RP.DEST + "/" + cp["copy"], note])
        elif r.get("ok"):
            if r.get("template", "").startswith("own"):
                sync = "准确（用的是文件自己录像时写下的临时索引）"
                note = "拍摄时间、地点等信息也是这段录像自己的"
            elif r.get("layout") == "aligned":
                ms = r.get("sound_starts_before_picture_ms")
                sync = "近似：声音比画面早 %s 毫秒（同一台机器完好文件的中间值，误差约 ±25 毫秒）" % ms
                note = "这段录像自己的临时索引不在现存部分里"
            else:
                sync = "准确（DJI 的声音和画面本来就同时开始）"
                note = ""
            if r.get("audio_chunks_unreadable"):
                note += "；%d 段声音认不出，已跳过" % r["audio_chunks_unreadable"]
            if "another folder" in (r.get("ref_reason") or ""):
                note += "；模板是别的文件夹里同样设置的片子"
            w.writerow([rel, "已修好开头", r.get("seconds"), r.get("frames"), r.get("decode_errors"), live, full, sync,
                        r.get("ref"), PLAYABLE + rel, note.strip("；")])
        else:
            w.writerow([rel, "没修成", "", "", "", live, full, "", r.get("ref") or "", "", r.get("error", "")])
print("rows", len(rows))

if OUT2:
    KIND = {"zero": "变成 0 字节", "cut": "被截断（只剩前面一部分）"}
    CONF = {"certain": "确定（现存部分逐字节相同）", "very likely": "几乎确定（名字和修改时间都一样）",
            "likely": "很可能（DJI 文件名里有录制时间）"}
    with open(OUT2, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["坏掉的文件", "坏的情况", "完整的同一份在哪里", "完整的大小 GB", "是不是同一个文件", "检查结果"])
        for rel in sorted(copies):
            c = copies[rel]
            w.writerow([rel, KIND.get(c["kind"], c["kind"]), RP.DEST + "/" + c["copy"],
                        round(int(c["copy_size"]) / 1e9, 3), CONF.get(c["confidence"], c["confidence"]), check_text(c["copy"])])
    print("copies", len(copies))
