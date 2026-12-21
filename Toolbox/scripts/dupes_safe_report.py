#!/usr/bin/python3
"""
dupes_safe_report.py - write the user's report (Chinese) from dupes_safe.py's output.  Writes only report files.

  dupes_safe_report.py SAFE_OUT_DIR VERIFIED.jsonl REPORT_DIR

  REPORT_DIR/重复的文件_说明.txt              read this first
  REPORT_DIR/可以删的重复文件夹_清单.csv       whole folders that can go
  REPORT_DIR/可以单独删的重复文件_清单.csv     single files that can go
"""
import os, sys, json, csv, time, collections

safe, verified_p, rep = sys.argv[1:4]
os.makedirs(rep, exist_ok=True)
now = time.strftime("%Y-%m-%d %H:%M")


def gb(n):
    return "%.2f" % (n / 1e9)


def show(d):
    return d if d else "（Rescue 最上层）"


def jl(name):
    p = os.path.join(safe, name)
    return [json.loads(l) for l in open(p, encoding="utf-8", errors="surrogateescape")] if os.path.exists(p) else []


folders = jl("folders.jsonl"); files = jl("files.jsonl"); decisions = jl("decisions.jsonl")
summ = json.load(open(os.path.join(safe, "summary.json")))
odd, gone = [], []
for l in open(verified_p, encoding="utf-8", errors="surrogateescape"):
    g = json.loads(l)
    odd += g["odd"]; gone += g["gone"]
FINDER = ("Finder 附加信息文件，另一边没有", "Finder 附加信息和另一边不一样")


def note_of(r):
    n = []
    if r["kind"] == "这边的每个文件那边都有":
        n.append("另一边还多一些别的文件")
    if r["covered_elsewhere"]:
        n.append("其中 %d 个文件的另一份在别的文件夹里" % r["covered_elsewhere"])
    if r["shorter_here"]:
        n.append("其中 %d 个在这边是 0 字节或只有半截，另一边是完整的" % len(r["shorter_here"]))
    k = sum(1 for m in r["minor"] if m[1] in FINDER)
    if k:
        n.append("另有 %d 个“._”开头的小文件（Finder 记的标签、下载来源这类附加信息）另一边没有或不一样，不影响照片和视频本身" % k)
    if any(m[1] == "0 字节的空文件，另一边没有" for m in r["minor"]):
        n.append("有 %d 个 0 字节的空文件另一边没有（空文件里没有内容）" % sum(1 for m in r["minor"] if m[1] == "0 字节的空文件，另一边没有"))
    if any(m[1] == "我放的“无法恢复”说明" for m in r["minor"]):
        n.append("里面的 _无法恢复的文件.txt 是我放的说明，跟着删掉没关系")
    return "；".join(n)


def nfiles(r):
    return r["files"] - len(r["minor"])


# ---- CSV: folders
with open(os.path.join(rep, "可以删的重复文件夹_清单.csv.part"), "w", encoding="utf-8-sig", newline="") as fo:
    w = csv.writer(fo)
    w.writerow(["序号", "可以删的文件夹", "一模一样的一份在（留着）", "文件数", "能腾出(GB)", "关系", "说明"])
    for i, r in enumerate(folders, 1):
        w.writerow([i, r["delete"], r["keep"], nfiles(r), gb(r["bytes"]), r["kind"], note_of(r)])
os.rename(os.path.join(rep, "可以删的重复文件夹_清单.csv.part"), os.path.join(rep, "可以删的重复文件夹_清单.csv"))

# ---- CSV: files
with open(os.path.join(rep, "可以单独删的重复文件_清单.csv.part"), "w", encoding="utf-8-sig", newline="") as fo:
    w = csv.writer(fo)
    w.writerow(["序号", "可以删的文件", "所在文件夹", "大小(GB)", "一模一样的一份在（留着）", "为什么留那一份"])
    for i, f in enumerate(files, 1):
        w.writerow([i, f["delete"], show(os.path.dirname(f["delete"])), gb(f["size"]), f["keep"], f["why"]])
os.rename(os.path.join(rep, "可以单独删的重复文件_清单.csv.part"), os.path.join(rep, "可以单独删的重复文件_清单.csv"))

# ---- text
fb = sum(r["bytes"] for r in folders); sb = sum(f["size"] for f in files)
L = ["Rescue 硬盘上重复的文件：完整比对的结果，和可以放心删的", "写于 %s" % now, "",
     "只是比对和列清单，没有删除或移动任何文件。", "",
     "怎么比对的：上次找出来的每一份重复文件，这次都从头到尾完整读了一遍，算出整个文件的“指纹”（BLAKE2b-256）；",
     "两份的指纹完全一样，才算一模一样（和一个字节一个字节地比对是一样的效果）。小于 24MB 的文件上次已经整个比对过。",
     "要整个删的文件夹，我又把里面的每一个文件（包括小文件）和留下的那一份对了一遍。", "",
     "结果：",
     "- 完整比对后，确实一模一样的有 %d 组、%d 个文件，多出来的副本一共 %s GB。" % (
         summ["confirmed_groups"], summ["confirmed_files"], gb(summ["extra_bytes"]))]
if odd:
    L.append("- 有 %d 个文件抽样时看着一样，完整比对后发现其实不一样：两份都要留着（见“三”）。" % len(odd))
else:
    L.append("- 抽样时看着一样的，完整比对后全部确实一样，没有一个是“看着一样其实不一样”的。")
if gone:
    L.append("- 有 %d 个文件在这期间被换过（比如今天刚修好的片子），没有算进来（见“三”）。" % len(gone))
L += ["- 下面列出来的，删掉以后每样东西都还有一份，不会少任何内容：一共可以腾出 %s GB" % gb(fb + sb),
      "  （整个删的文件夹 %s GB + 单独删的文件 %s GB）。" % (gb(fb), gb(sb)), ""]

big = [r for r in folders if r["bytes"] >= 1e8]; small = [r for r in folders if r["bytes"] < 1e8]
L.append("一、可以整个删掉的文件夹（%d 个，一共 %s GB；完整列表在“可以删的重复文件夹_清单.csv”）" % (len(folders), gb(fb)))
L.append("    这些文件夹里的每一个文件，在“一模一样的一份在”那里都有完全相同的一份。")
for i, r in enumerate(big, 1):
    L.append("  %d. 删：%s" % (i, r["delete"]))
    L.append("     一模一样的一份在：%s（%d 个文件，%s GB）" % (r["keep"], nfiles(r), gb(r["bytes"])))
    n = note_of(r)
    if n:
        L.append("     说明：%s" % n)
if small:
    L.append("  另外还有 %d 个很小的文件夹（一共 %s GB），见清单。" % (len(small), gb(sum(r["bytes"] for r in small))))
L.append("")

grp = collections.defaultdict(lambda: [0, 0, collections.Counter()])
for f in files:
    k = (os.path.dirname(f["delete"]), os.path.dirname(f["keep"]))
    grp[k][0] += 1; grp[k][1] += f["size"]; grp[k][2][f["why"]] += 1
rows = sorted(grp.items(), key=lambda kv: -kv[1][1])
L.append("二、可以单独删掉的文件（%d 个，一共 %s GB；每个文件和留着的那一份在“可以单独删的重复文件_清单.csv”）" % (len(files), gb(sb)))
L.append("    这些文件所在的文件夹里还有别的东西，所以不能整个删，只删里面这几个文件。按文件夹归一下（大的在前）：")
shown = 0
for (a, b), (n, s, why) in rows:
    if s < 1e8 or shown >= 30:
        break
    if a == b:
        L.append("  ● %s 里有 %d 个文件在同一个文件夹里有两份（名字不一样，内容一样），多占 %s GB" % (show(a), n, gb(s)))
    elif a == "":
        L.append("  ● Rescue 最上层散放的 %d 个文件（%s GB）—— 一模一样的在 %s" % (n, gb(s), show(b)))
    else:
        L.append("  ● %s 里的 %d 个文件（%s GB）—— 一模一样的在 %s" % (show(a), n, gb(s), show(b)))
    L.append("    为什么删这边：%s" % why.most_common(1)[0][0])
    shown += 1
rest = rows[shown:]
if rest:
    L.append("  另外还有 %d 处，一共 %s GB，都是零散的小文件，见清单。" % (len(rest), gb(sum(v[1] for _, v in rest))))
L += ["  注意：如果某个文件夹是你特意挑出来整理的（比如精选、某一场的素材），删掉里面的文件，素材不会丢（另一份还在），",
      "  但那个整理就没了；遇到“留哪一份都行”的，你也可以反过来，留这边、删另一边。", ""]

L.append("三、没有建议删的")
if summ.get("archive_internal_bytes"):
    L.append("  ● 整盘备份和游戏库（DUPES_ARCHIVES 里的文件夹）里面自己重复的文件，一共 %s GB："
             % gb(summ["archive_internal_bytes"]))
    L.append("    这是程序自己存的（聊天软件、开发工具、游戏），要么整块留，要么整块删，不建议一个个删。")
ns = [d for d in decisions if d["verdict"] == "not safe" and d["dup_bytes"] >= 1e8]
if ns:
    L.append("  ● 看起来像重复的文件夹，但里面有别处没有的东西，所以没有建议整个删（里面重复的文件已经放进了“二”）：")
    for d in ns:
        L.append("    - %s（%d 个文件别处没有或不一样，例如 %s）" % (d["delete"], d["n_problems"], os.path.basename(d["problems"][0][0])))
if odd:
    L.append("  ● 抽样时看着一样、完整比对后其实不一样的文件（%d 个），两份都留着：" % len(odd))
    for f in odd[:20]:
        L.append("    - %s" % f["path"])
if gone:
    L.append("  ● 这期间被换过、没有算进来的文件（%d 个）：" % len(gone))
    for f in gone[:20]:
        L.append("    - %s" % f["path"])
L.append("")
L += ["四、怎么删、删了以后",
      "  1. 在 Finder 里把要删的文件夹或文件拖到废纸篓（这样删错了还能从废纸篓里拿回来）。",
      "  2. 拖进废纸篓以后，空间还没有真正腾出来，要等“清倒废纸篓”以后才会。",
      "     请等坏盘抹掉以后（或者先把坏盘推出）再清倒废纸篓——坏盘还接着的时候清倒，",
      "     会连它的废纸篓一起清掉。",
      "  3. 如果用 DaVinci、Premiere、Final Cut 剪过这些素材，工程里记着的是素材所在的位置；删掉某一份以后，",
      "     工程里可能显示“素材离线”，重新链接到留下的那一份就好。",
      "",
      "参考：“重复的文件_清单.csv”列出每一组一模一样的文件各在哪里；“重复的文件夹_清单.csv”列出哪两个文件夹之间有重复。",
      ""]
with open(os.path.join(rep, "重复的文件_说明.txt"), "w", encoding="utf-8") as fo:
    fo.write("\n".join(L) + "\n")
print("\n".join(L))
