import SwiftUI
import ExFATCore

// What is said about a copy, a read-out and the last look, in words: the numbers come from the tool, and nothing here makes them better than they are.

/// One fact about a job: text, symbol, colour, and what there is to say about it at length.
struct BadgeSpec: Hashable {
    let text: String
    var icon: String?
    var tone: Tone = .neutral
    var help: String?
    /// Only said as long as something is still to be done: the read-out settles it, or the page of a finished copy tells it in another way.
    var isPassing = false
    /// Something that the copy lacks: not said any more when all of that has been read out.
    var isLack = false
}

/// How a copy or a read-out came out: in a line, and in numbers.
enum TransferResult {
    /// The head of a copy that went to its end, but not everything is there and right: the worst of it; nil: nothing is wrong.
    /// `notShown`: how many things the Mac did not show; `trash`: how many files of the disk's Trash are not in it; `gone`, `halves`: how many of
    /// those that are not on the disk any more the person has still to be asked about; `twice`: how many folders only lack what the Mac did not show.
    static func copyTitle(_ g: CopyGaps, _ v: VerifyStats, notShown: Int = 0, twice: Int = 0, trash: Int = 0, gone: Int? = nil, halves: Int? = nil) -> String? {
        let n = g.items + trash - (notShown > 0 ? twice : 0), gone = gone ?? g.gone.count, halves = halves ?? g.halves.count, wrong = max(v.problems - g.notAgain, 0)
        if n > 0 && n == trash { return "拷完了，但废纸篓里的 \(n) 个文件没拷到" }
        if n > 0 && n == notShown && g.partly.count + wrong == 0 { return "Mac 看得到的都拷好了，还有 \(n) 个它看不到" }
        if n > 0 { return "拷完了，但有 \(n) 项没拷到" }
        if wrong > 0 { return "拷完了，但核对发现 \(wrong) 个文件不对" }
        if !g.partly.isEmpty { return "拷完了，但有 \(g.partly.count) 个文件读不全" }
        if gone + halves > 0 {
            return "拷完了，但有 \(gone + halves) 个以前没拷\(halves == 0 ? "到" : gone == 0 ? "全" : "到或没拷全")，现在盘上没有了"
        }
        if !g.both.isEmpty { return "拷完了，但有 \(g.both.count) 个以前拷过的，现在两边都没有了" }
        if !g.wrong.isEmpty { return "拷完了，但拷贝里有 \(g.wrong.count) 个文件，内容多半是别的文件的" }
        if !g.marks.isEmpty { return "拷好了，只是 \(g.marks.count) 个文件的标签、注释没读出来" }
        return nil
    }

    /// The same for a read-out; `checked`: what was read out has been read back.
    static func readOutTitle(_ s: ExtractStats, _ v: VerifyStats, checked: Bool) -> String {
        if s.foldersUnread > 0 { return "有 \(s.foldersUnread) 个文件夹读不到：里面有什么不知道" }
        if s.failed > 0 { return "有 \(s.failed) 个文件没读出来" }
        if v.problems > 0 { return "读出来了，但核对发现 \(v.problems) 个文件不对" }
        if s.damaged > 0 { return "读出来了，但有 \(s.damaged) 个不完整" }
        return checked ? "读出来了，但有问题：看问题清单" : "读出来了，但没核对完"
    }

    /// A copy's numbers as badges: what was done, what is wrong, what was left out, what is good to know.  `wrong`: how many files in it most
    /// likely hold what belongs to others, because the disk had nothing else; `notAgain`: how many that it had before could not be copied once more;
    /// `hasTrash`: nothing is in the disk's Trash that has not been read out.
    static func copyBadges(_ c: CopyStats, _ v: VerifyStats, seconds: Double, wrong: Int = 0, notAgain: Int = 0, hasTrash: Bool = false) -> [BadgeSpec] {
        var b = [BadgeSpec(text: "这次拷了 \(c.filesCopied) 个 · \(sized(c.bytesCopied))", icon: "doc.on.doc")]
        if c.filesSkipped > 0 { b.append(BadgeSpec(text: "之前拷好的 \(c.filesSkipped) 个", icon: "arrow.uturn.forward")) }
        if wrong > 0 {
            b.append(BadgeSpec(text: "\(wrong) 个的内容多半是别的文件的", icon: "exclamationmark.triangle.fill", tone: .warning,
                               help: "它们在盘上的位置早就给了别的文件，原来的内容已经没有了。拷贝里这几份是体检之前拷的：在问题清单里看是哪几个", isPassing: true))
        }
        let failed = max(c.filesFailed - wrong, 0)
        if failed + c.dirsFailed > 0 {
            let parts = [failed > 0 ? "\(failed) 个文件" : nil, c.dirsFailed > 0 ? "\(c.dirsFailed) 个文件夹" : nil]
            b.append(BadgeSpec(text: "没拷到 " + parts.compactMap { $0 }.joined(separator: "、"), icon: "exclamationmark.triangle.fill", tone: .warning, isPassing: true, isLack: true))
        }
        if notAgain > 0 {
            b.append(BadgeSpec(text: "没能重拷 \(notAgain) 个", icon: "arrow.triangle.2.circlepath", tone: .warning,
                               help: "以前拷过，现在拷贝里没有了，或者内容不对了；这次 Mac 又打不开它们的文件夹：下一段直接从盘上读出来", isPassing: true, isLack: true))
        }
        if c.notShown > 0 {
            b.append(BadgeSpec(text: "Mac 没显示 \(c.notShown) 个", icon: "eye.slash.fill", tone: .warning, help: "体检在盘上找到了它们，Mac 却没显示：下一段直接从盘上读出来", isPassing: true, isLack: true))
        }
        if c.filesDamaged > 0 {
            b.append(BadgeSpec(text: "\(c.filesDamaged) 个读不全，已用零补上", icon: "exclamationmark.triangle.fill", tone: .warning, isPassing: true))
        }
        if v.ok + v.damaged + v.problems > 0 {
            b.append(BadgeSpec(text: "核对一致 \(v.ok + v.damaged) 个", icon: "checkmark.seal.fill", tone: .success))
            if v.problems > notAgain { b.append(BadgeSpec(text: "核对不对 \(v.problems - notAgain) 个", icon: "xmark.octagon.fill", tone: .danger)) }
            if v.fromMemory > 0 { b.append(memoryBadge(v)) }
        }
        if c.trashUnread && !hasTrash { b.append(BadgeSpec(text: "废纸篓没拷：系统没让看", icon: "trash.fill", tone: .warning)) }
        if c.skippedOverwritten > 0 {
            b.append(BadgeSpec(text: "按体检跳过 \(c.skippedOverwritten) 个", icon: "stethoscope", help: "内容已被别的文件覆盖：拷出来也只是别的文件的内容"))
        }
        if c.keptAside > 0 {
            b.append(BadgeSpec(text: "原来就有的 \(c.keptAside) 个改名留着", icon: "hand.raised", help: "目标文件夹里原来就有、内容不同的同名文件：没有覆盖"))
        }
        if c.changedInCopy > 0 { b.append(BadgeSpec(text: "你改过的 \(c.changedInCopy) 个没动", icon: "pencil", help: "核对之后你在拷贝里改过的文件：保持你改的样子")) }
        if c.collisions > 0 { b.append(BadgeSpec(text: "\(c.collisions) 个重名，换了名字", icon: "textformat")) }
        if c.xattrFailed > 0 { b.append(BadgeSpec(text: "\(c.xattrFailed) 项标签等附加信息没带过来", icon: "tag", tone: .caution)) }
        if c.outages > 0 { b.append(BadgeSpec(text: "源盘断开过 \(c.outages) 次", icon: "externaldrive.badge.xmark")) }
        b.append(BadgeSpec(text: "用时 \(durationText(seconds))", icon: "clock"))
        return b
    }

    private static func memoryBadge(_ v: VerifyStats) -> BadgeSpec {
        BadgeSpec(text: "\(v.fromMemory) 个没能从盘上重读", icon: "memorychip", tone: .caution,
                  help: "系统不让重新从盘上读，核对的可能是内存里的内容。推出那块盘、再接上，打开几个文件看看")
    }

    static func readOutBadges(_ s: ExtractStats, _ v: VerifyStats) -> [BadgeSpec] {
        var b: [BadgeSpec] = []
        if s.alreadyThere > 0 { b.append(BadgeSpec(text: "其中 \(s.alreadyThere) 个之前已读出", icon: "arrow.uturn.forward")) }
        if s.foldersUnread > 0 { b.append(BadgeSpec(text: "\(s.foldersUnread) 个文件夹读不到", icon: "xmark.octagon.fill", tone: .danger)) }
        if s.failed > 0 { b.append(BadgeSpec(text: "\(s.failed) 个没读出来", icon: "xmark.octagon.fill", tone: .danger)) }
        if s.damaged > 0 {
            b.append(BadgeSpec(text: "\(s.damaged) 个不完整", icon: "exclamationmark.triangle.fill", tone: .warning,
                               help: "有一段读不出（用零补上了），或者有一段可能是别的文件的内容：问题清单里写着每个文件是哪一种"))
        }
        if s.skippedOverwritten > 0 {
            b.append(BadgeSpec(text: "\(s.skippedOverwritten) 个没读：位置给了别的文件", icon: "trash.slash", help: "内容已被别的文件覆盖：读出来也只是别的文件的内容"))
        }
        if v.ok + v.damaged + v.problems > 0 {
            b.append(BadgeSpec(text: "核对一致 \(v.ok + v.damaged) 个", icon: "checkmark.seal.fill", tone: .success))
            if v.problems > 0 { b.append(BadgeSpec(text: "核对不对 \(v.problems) 个", icon: "xmark.octagon.fill", tone: .danger)) }
            if v.fromMemory > 0 { b.append(memoryBadge(v)) }
        }
        return b
    }
}

extension VolumeState.LookNote {
    var text: String {
        switch self {
        case .failed(let m): return m
        case .stopped: return "停下了：还没看完"
        case .fresh: return "刚有东西写进盘里，Mac 可能还没写完：过一分钟，再看一眼"
        case .disturbed(let byMac): return byMac ? "看的时候有程序在往盘里写（多半是 macOS 在建索引）：等它写完，再看一眼" : "看的时候，盘上有东西在变：等它停下来，再看一眼"
        case .changed: return "看过之后，盘上又变了：再看一眼"
        case .old: return "看过有一阵了：再看一眼"
        case .silent(let disk): return "“\(disk)”没有回应：拔下来，重新接一次"
        }
    }

    var icon: String { switch self { case .silent: return "externaldrive.badge.xmark"; case .old: return "clock"; default: return "pencil.line" } }
}
