import SwiftUI
import AppKit
import ExFATCore

// MARK: - choosing a folder

/// The folder chosen for a copy or a read-out, and what was found there.  Not looked at on the main thread: its disk may be asleep, and
/// the lists of an earlier run can be long.
final class FolderChoice: ObservableObject {
    struct Answer {
        let place: JobPlace
        let check: DestinationCheck
    }
    @Published private(set) var folder: URL?
    /// nil: not looked yet.
    @Published private(set) var answer: Answer?
    private var asked = 0

    var isGood: Bool { answer?.check.errors.isEmpty == true }

    /// `need`: how much there is to write in all.
    func choose(_ u: URL, source: MountedVolume, need: UInt64, place: @escaping (URL, MountedVolume) -> JobPlace) {
        folder = u
        answer = nil
        asked += 1
        let n = asked, risky = AppModel.shared.atRisk.map { $0.mountPoint }, others = AppModel.shared.stillToWrite
        DispatchQueue.global(qos: .userInitiated).async {
            let p = place(u, source)
            let a = Answer(place: p, check: DestinationCheck(folder: u, source: source, needBytes: need - min(need, p.doneBytes), risky: risky, stillToWrite: others))
            DispatchQueue.main.async { if n == self.asked { self.answer = a } }
        }
    }

    /// What becomes of the things that are there already.  `verb`: 拷 or 读
    static func note(_ p: JobPlace, verb: String) -> (icon: String, text: String, tone: Tone)? {
        if p.filesGone { return ("arrow.counterclockwise", "上次\(verb)的不在这里了：全部重\(verb)", .warning) }
        let has = p.doneBytes > 0 ? "：已有 \(sized(p.doneBytes))" : ""
        if p.goesOn && p.isGuess { return ("arrow.uturn.forward", "记录坏了一处，按里面的文件认出是这块盘的：接着\(verb)" + (has.isEmpty ? "" : "，" + has.dropFirst()), .caution) }
        if p.goesOn && p.isReread { return ("arrow.uturn.forward", "以前的版本读出的：再读一遍来核对，不会多存一份", .neutral) }
        if p.goesOn { return ("arrow.uturn.forward", "接着上次\(verb)" + has, .success) }
        return p.filesThere ? ("hand.raised", "已有同名文件夹：里面的东西不会被覆盖", .neutral) : nil
    }
}

// MARK: - copy

/// What there is to say about a copy that does not run any more, and what can be done about it.
struct CopyStory {
    let job: CopyJob
    let state: VolumeState
    /// Asks for another folder; shows the list of what is wrong, or good to know.
    var otherFolder: () -> Void = {}
    var openList: () -> Void = {}

    // MARK: what it says

    /// How it ended, in a few words: the worst of it.
    var head: (tone: Tone, icon: String, title: String) {
        if job.isLost && failure == nil, let f = job.found {
            switch f {
            case .erased(let n): return (.danger, "externaldrive.badge.questionmark", "拷贝不在现在这块“\(n)”上")
            case .others: return (.danger, "externaldrive.badge.questionmark", "这里现在是另一块盘的拷贝")
            case .noList: return (.warning, "list.bullet.rectangle", "拷贝还在，它的记录不见了")
            case .redone: return (.warning, "arrow.triangle.2.circlepath", "这里的拷贝后来又动过")
            default: return (.danger, "questionmark.folder.fill", "拷贝不在原来的地方了")
            }
        }
        switch job.state {
        case .finished:
            if state.fits(job) == .no { return (.warning, "arrow.triangle.2.circlepath", "拷贝之后，盘上又变过") }
            if state.isShort(job.found, job.counted) { return (.warning, "questionmark.folder.fill", "拷贝里少了文件：正在看是哪些…") }
            if let p = state.missingPoints(job.counted, "copy").first { return (.warning, p.icon, p.text) }
            if job.lacks?.unreadable != nil { return (.warning, "list.bullet.rectangle", "拷完了，但它的清单读不出来") }
            // (what was read out instead is no trouble any more)
            let a = state.askedFor(job), rest = state.readInstead(job), g = rest ?? state.lacks(job)
            return TransferResult.copyTitle(g, job.verify, notShown: rest != nil ? 0 : job.copy.notShown, twice: state.alsoCounted(g), trash: rest != nil ? 0 : state.trashLeft(job),
                                            gone: a.gone.count, halves: a.halves.count)
                .map { (.warning, "exclamationmark.triangle.fill", $0) } ?? (.success, "checkmark.seal.fill", "拷好了，校验全部一致")
        case .cutOff: return (.warning, "bolt.slash.fill", "没拷完，中途断了")
        case .moved: return (.neutral, "pause.circle.fill", "没拷完：盘接回来，就接着拷")
        case .failed: return (.danger, "xmark.octagon.fill", isForbidden ? "macOS 没让读这块盘" : isFull ? "“\(job.target.name)”写满了" : "没拷完：出错停下了")
        default: return (.neutral, "pause.circle.fill", "停在这里了")
        }
    }

    /// What is there of it, and that it is not lost.
    var sentence: String {
        if job.isLost { return "" }
        if job.isFinished { return "\(counted(fileCount)) 个文件、\(sized(job.doneBytes)) 在“\(job.target.name)”里。" }
        // (nobody knows how much it was when it was cut off right after it had begun)
        if job.doneBytes == 0 { return job.state == .cutOff ? "拷好的都留着，可以接着拷。" : "还没拷到东西。" }
        return "已经拷了 \(sized(job.doneBytes))，共约 \(sized(max(job.expectedBytes, job.doneBytes)))。拷好的都留着，可以接着拷。"
    }

    var failure: String? { if case .failed(let m) = job.state { return m.isEmpty ? nil : m }; return nil }

    /// There was no room left to write to.
    var isFull: Bool { hasRunOut(failure) }
    /// Only the person can allow it.  (It may take effect only when the app is opened anew.)
    var isForbidden: Bool { job.wasRefused && state.isClosed }
    var advice: String? { isForbidden ? "系统设置 → 隐私与安全性 → 文件与文件夹 → exFAT 硬盘医生。打开了还这样？退出这个 App，再打开一次" : nil }

    /// What has come up since, or is in the way of going on.
    var notes: [(icon: String, text: String, tone: Tone)] {
        var n: [(String, String, Tone)] = []
        if case .away(let t)? = job.found { n.append(("externaldrive.badge.xmark", "放拷贝的盘“\(t)”没接上", .warning)) }
        if !state.isHere && state.currentStep == 2 { n.append(("externaldrive.badge.xmark", "接上“\(state.volume.name)”，才能接着拷", .warning)) }
        if job.isLost { n += JobRoute.notes(job.found, job.place) }
        if isFull { n.append(("externaldrive", "腾出地方，再接着拷；或者换个地方拷", .neutral)) }
        if let b = state.basis, b !== job, state.saving == .nothing { n.append(("checkmark.circle.fill", "“\(b.target.name)”上有一份完整的拷贝", .success)) }
        guard job.isFinished, !job.isLost else { return n }
        if let c = job.counted?.list, state.missingPoints(job.counted, "copy").isEmpty {
            if !c.missing.isEmpty { n.append(("hand.point.up.left", "少了 \(c.missing.count) 个文件：你看过了", .neutral)) }
            if !c.changed.isEmpty { n.append(("hand.point.up.left", "改过 \(c.changed.count) 个文件：你看过了", .neutral)) }
        }
        if state.fits(job) == .unknown && state.readOut != .needed { n.append(("clock.arrow.circlepath", "体检比拷贝晚：中间盘上变没变过，不知道", .warning)) }
        let own = state.lacks(job), still = state.stillLacks(job), left = state.stillUnread(job)
        if state.readInstead(job) != nil {
            if state.readOut == .done { n.append(("checkmark.circle.fill", "Mac 没拷到的，都直接从盘上读出来了", .success)) } else if let p = state.readOutPoints.first {
                n.append((p.icon, p.text, .warning))
            }
        } else if state.unread(job) > 0, state.readOut == .done, state.isWeighed(job), state.fits(job) != .no, state.isFollowed(job) {
            n.append(("questionmark.circle.fill", "\(left == state.unread(job) ? "" : "其中 ")\(left) 项，直接读盘也没找到", .warning))
        }
        if !own.partly.isEmpty && still.partly.isEmpty && state.readOut == .done {
            n.append(("checkmark.circle.fill", "没读全的 \(own.partly.count) 个，直接从盘上读出了完整的：用那边的", .success))
        }
        let asks = state.asks(job), deleted = own.gone.count + own.halves.count - asks
        if asks > 0 { n.append(("questionmark.square.dashed", "是你删掉的？在问题清单里说一声", .warning)) }
        if deleted > 0 { n.append(("hand.point.up.left", "没拷\(own.halves.isEmpty ? "到" : own.gone.isEmpty ? "全" : "到或没拷全")的 \(deleted) 个，盘上没有了：你说是删掉的", .neutral)) }
        return n
    }

    /// Why it does not go on with its disk, and what helps.
    var waiting: (icon: String, text: String, hint: String)? {
        let name = "“\(state.volume.name)”", away = "externaldrive.badge.xmark"
        switch state.copyWaits {
        case .disk?: return (away, name + "断开了：接回来会自动接着拷", "")
        case .otherDisk?: return (away, name + "断开了：接回来会自动接着拷", "现在接着的是另一块同名的盘：换回原来那块")
        // (a disk without a number: the copier cannot tell that it is the same one)
        case .otherName?: return ("arrow.triangle.2.circlepath", state.volume.uuid == nil ? "盘换了名字：先点“停下”，再点“接着拷”" : "盘换了名字：马上自动接着拷", "")
        case .answer?: return (away, name + "还接着，可是什么都读不出来：拔下来，重新接一次", "")
        case nil: return nil
        }
    }

    var fileCount: Int { job.copy.filesCopied + job.copy.filesSkipped + job.copy.filesDamaged }

    /// Items that are not, or not completely, in the copy, copies that are wrong, or things worth knowing.
    var somethingToSay: Bool { job.copy.problems + job.copy.notes + job.verify.problems > 0 || hasLess }
    /// Since it was made, files in it have gone or changed.
    private var hasLess: Bool { job.counted.map { !$0.list.missing.isEmpty || !$0.list.changed.isEmpty } ?? false }

    /// What is wrong with it, and good to know about it.
    var list: JobProblems {
        var l = JobProblems(logDir: job.logDir, tag: "copy")
        l.joinGone()
        if let c = job.counted?.list {
            l.put("now_changed", c.changed)
            l.put("now_missing", c.missing)
        }
        return l
    }

    var resultBadges: [BadgeSpec] {
        let own = state.lacks(job)
        // (all that is in the Trash may have been read out)
        let hasTrash = job.copy.trashUnread && state.report?.isWhole == true && state.trashStill(job) == 0
        var b = TransferResult.copyBadges(job.copy, job.verify, seconds: (job.endedAt ?? Date()).timeIntervalSince(job.startedAt), wrong: own.wrong.count, notAgain: own.notAgain, hasTrash: hasTrash)
        if job.isFinished && state.readInstead(job) != nil { b.removeAll(where: \.isLack) }
        guard job.isFinished, let r = state.report else { return b }
        for (n, maybe) in [(r.brokenFiles.count, ""), (r.mixedFiles.count, "可能")] where n > 0 {
            b.insert(BadgeSpec(text: "\(n) 个在盘上\(maybe)就坏了", icon: "bolt.fill", tone: .warning,
                               help: "体检发现它们里面\(maybe)有一段是别的内容：照原样拷了", isPassing: true), at: b.count - 1)
        }
        return b
    }

    var day: [BadgeSpec] { dayBadge(job.endedAt, job.ended) }

    // MARK: what can be done

    /// The disk with the copy is not plugged in.
    var targetAway: Bool { if case .away? = job.found { return true }; return false }
    private var canStart: Bool { !state.isBusy && state.isHere && !targetAway }
    /// There is nothing to go on with in the old place: what comes next is another one.
    private var needsFolder: Bool { JobRoute.needsFolder(job.hasFiles ? job.found : nil) }
    var canChooseFolder: Bool { !state.isBusy && state.isHere && !needsFolder }

    /// What could be tried once more: things that the Mac did not read, or not all of, and copies that are not right.
    private var tries: Int { state.unread(job) + state.lacks(job).partly.count + job.verify.problems }
    private var hasList: Bool { !targetAway && !needsFolder && !(job.hasFiles && job.found == .noList) }
    /// Only the person can say what became of things that are not on the disk any more: that is done in the list.
    private var isAsked: Bool { state.asks(job) > 0 && tries == 0 && state.fits(job) != .no && hasList && !job.isLost }
    private var isNext: Bool { !isForbidden && state.currentStep == 2 && state.next(after: 2) == nil }

    // the record folder ("…_拷贝记录") sits next to the copy, so Finder shows both
    var show: StepButton { StepButton(title: "在访达中显示", enabled: !targetAway && !JobRoute.isNowhere(job.found)) { revealInFinder(job.destination) } }
    /// Opens the list, if there is anything in it.
    var look: StepButton? {
        let isWrong = job.copy.problems + state.lacks(job).halves.count + job.verify.problems > 0 || hasLess
        return somethingToSay && hasList ? StepButton(title: isWrong ? "看问题清单" : "看清单", run: openList) : nil
    }
    /// Goes on with it, or copies once more.
    var again: StepButton? {
        guard state.isHere else { return nil }
        if needsFolder { return StepButton(title: "选个文件夹…", main: isNext, enabled: !state.isBusy, run: otherFolder) }
        let title: String
        switch job.found {
        case .gone? where job.isLost: title = "全部重拷"
        case .noList? where job.isLost: title = "再拷一次（要全部重拷）"
        default: title = !job.isFinished ? "接着拷" : tries + state.asks(job) == 0 || state.fits(job) == .no || job.isLost || hasLess ? "再拷一次（拷过的跳过）" : "再试没拷好的"
        }
        // (not put forward when the copy is not in its place: all of it would be copied once more)
        return StepButton(title: title, main: isNext && !isAsked && !(job.isLost && job.found == .gone), enabled: canStart) { state.copyAgain(job) }
    }

    /// The one most likely wanted last: stop while it runs, carry on after a stop, try again what failed, bring it up to date.
    var buttons: [StepButton] {
        if job.isActive { return [show, StepButton(title: "停下", enabled: job.state != .stopping) { job.stop() }] }
        var b = isForbidden ? [] : [show]
        if !isAsked, let l = look { b.append(l) }
        if let a = again { b.append(a) }
        if isForbidden {
            b.append(StepButton(title: "打开系统设置", main: true) {
                NSWorkspace.shared.open(URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_FilesAndFolders")!)
            })
        }
        if isAsked { b.append(StepButton(title: "看问题清单", main: isNext, run: openList)) }
        return b
    }

    /// What was not copied, or only in part, and is not on the disk any more, was deleted on purpose: the copy is brought up to date without it.
    var forgetGone: (() -> Void)? { canStart && state.asks(job) > 0 ? { state.copyAgain(job, forgetGone: true) } : nil }
}

/// When a job ended that is shown again, now that the app was opened anew.  (`ended`: see there.)
private func dayBadge(_ at: Date?, _ ended: TimeInterval) -> [BadgeSpec] {
    guard let at, ended == 0 else { return [] }
    return [BadgeSpec(text: dateText(at.timeIntervalSince1970), icon: "calendar", help: "结束的时间")]
}

/// The tool had to stop because there was no room left to write to.
private func hasRunOut(_ failure: String?) -> Bool { failure?.hasPrefix("目标盘写满了") == true }

/// What has become of files that are not where they were.
enum JobRoute {
    /// What helps.
    static func notes(_ found: Whereabouts?, _ place: JobPlace) -> [(icon: String, text: String, tone: Tone)] {
        switch found {
        case .gone?: return [("arrow.uturn.backward", "挪走了，或者改了名？放回原处，这里就接上了", .neutral)]
        case .erased(let n)?: return [("externaldrive.badge.questionmark", "现在接着的“\(n)”是另一块盘，或者被抹掉过", .warning), ("arrow.uturn.backward", "还有原来那块？接上它，这里就接上了", .neutral)]
        case .others?: return [("arrow.uturn.backward", "这块盘的那一份挪走了？放回来，这里就接上了", .neutral)]
        case .noList?: return [("arrow.uturn.backward", "把“\((place.log as NSString).lastPathComponent)”放回它旁边，这里就接上了", .neutral)]
        default: return []
        }
    }
    static func isNowhere(_ found: Whereabouts?) -> Bool { switch found { case .gone?, .erased?: return true; default: return false } }
    static func needsFolder(_ found: Whereabouts?) -> Bool { switch found { case .erased?, .others?: return true; default: return false } }
}

/// The lists of a job: first what is wrong, then what is only good to know.
struct ProblemsSheet: View {
    let list: JobProblems
    /// For a list of another kind.
    var title: String?
    /// The person says that what is not on the disk any more was deleted on purpose.
    var deleted: (() -> Void)?
    let close: () -> Void

    var body: some View {
        let wrong = list.groups.filter { !$0.isNote }, notes = list.groups.filter(\.isNote)
        VStack(spacing: 0) {
            Text(title ?? (wrong.isEmpty ? "清单" : "问题清单")).font(.system(size: 17, weight: .bold)).accessibilityAddTraits(.isHeader)
                .frame(maxWidth: .infinity, alignment: .leading).padding(EdgeInsets(top: 20, leading: 24, bottom: 14, trailing: 24))
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 18) {
                    if let u = list.unreadable { RowList([.note("xmark.octagon", u, .warning)]) } else if list.isEmpty { Text("没有记录到任何问题。").foregroundStyle(DG.ink2) }
                    ForEach(wrong, id: \.kind) { section($0) }
                    if !notes.isEmpty && !wrong.isEmpty && title == nil { Text("下面这些供参考").font(.system(size: 12)).foregroundStyle(DG.ink2) }
                    ForEach(notes, id: \.kind) { section($0) }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(EdgeInsets(top: 0, leading: 24, bottom: 18, trailing: 24))
            }
            RowLine()
            HStack { Spacer(); Button("好", action: close).buttonStyle(.ink).keyboardShortcut(.defaultAction) }
                .padding(EdgeInsets(top: 14, leading: 24, bottom: 18, trailing: 24))
        }
        .font(.system(size: 13))
        .foregroundStyle(DG.ink)
        .frame(width: 640, height: 500)
        .background(DG.win)
        .onExitCommand(perform: close)
    }

    private func section(_ g: JobProblems.Group) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 12) {
                Text("\(problemTitle(g.kind))（\(counted(g.count)) 个）").font(.system(size: 13, weight: .semibold)).accessibilityAddTraits(.isHeader)
                Spacer(minLength: 8)
                if let deleted, JobProblems.goneKinds.contains(g.kind) { Button("是我删掉的", action: deleted).buttonStyle(.small) }
            }
            ListBox {
                ForEach(g.rows.indices, id: \.self) { i in
                    if i > 0 { RowLine() }
                    VStack(alignment: .leading, spacing: 2) {
                        Text(g.rows[i].path == "." ? "整块盘" : g.rows[i].path).font(.system(size: 12)).fixedSize(horizontal: false, vertical: true)
                        if !g.rows[i].detail.isEmpty { Text(g.rows[i].detail).font(.system(size: 11)).foregroundStyle(DG.ink2).fixedSize(horizontal: false, vertical: true) }
                    }
                    .textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, 14).padding(.vertical, 7)
                }
            }
            if g.count > g.rows.count {
                Text("……另有 \(counted(g.count - g.rows.count)) 个" + (title == nil && !g.kind.hasPrefix("now_") ? "，在记录文件夹的 problems.tsv 里" : "")).font(.system(size: 12)).foregroundStyle(DG.ink2)
            }
        }
    }
}

// MARK: - extract

/// The same about a read-out.
struct ReadOutStory {
    let job: ExtractJob
    let state: VolumeState
    var otherFolder: () -> Void = {}
    var openList: () -> Void = {}

    /// What there is to read out.
    static func wanted(_ state: VolumeState) -> [PageRow] {
        var b: [PageRow] = []
        // (with two parts the ones that the Mac cannot see are there already)
        if state.hiddenLeft > 0 {
            b.append(PageRow(id: "hidden", icon: "eye.slash", title: "\(state.hiddenLeft) 个 Mac 看不到", detail: sized(state.report?.totals.hiddenBytes ?? 0),
                             names: (state.report?.hidden ?? []).filter { !$0.isDirectory }.map { $0.path }))
        }
        let n = state.basis?.isLost == true ? 0 : state.othersLeft                // (without the list of the copy nobody knows which)
        if n > 0 { b.append(PageRow(id: "lacking", icon: "doc.badge.ellipsis", tone: .warning, title: "\(b.isEmpty ? "" : "另外 ")\(n) 项没拷到", detail: "为什么，清单里有")) }
        let holes = state.basis.map { state.stillLacks($0).partly } ?? Names()
        if !holes.isEmpty {
            b.append(PageRow(id: "holes", icon: "exclamationmark.triangle", tone: .warning, title: "\(b.isEmpty ? "" : "另外 ")\(holes.count) 个没读全", detail: "直接从盘上再试一次", names: holes.first))
        }
        if state.copiedUnchecked { b.append(PageRow(id: "unchecked", icon: "stethoscope", tone: .warning, title: "拷贝是体检之前做的", detail: "补上它可能缺的")) }
        return b
    }

    // MARK: what it says

    /// How it ended, in a few words: the worst of it.
    var head: (tone: Tone, icon: String, title: String) {
        if job.isLost && failure == nil, let f = job.found {
            switch f {
            case .erased(let n): return (.danger, "externaldrive.badge.questionmark", "读出的文件不在现在这块“\(n)”上")
            case .others: return (.danger, "externaldrive.badge.questionmark", "这里现在是另一块盘的文件")
            case .noList: return (.warning, "list.bullet.rectangle", "读出的文件还在，它们的记录不见了")
            case .redone: return (.warning, "arrow.triangle.2.circlepath", "这里读出的文件后来又动过")
            default: return (.danger, "questionmark.folder.fill", "读出的文件不在原来的地方了")
            }
        }
        switch job.state {
        case .finished:
            if state.isShort(job.found, job.counted) { return (.warning, "questionmark.folder.fill", "读出的文件里少了：正在看是哪些…") }
            if let p = state.missingPoints(job.counted, "read").first { return (.warning, p.icon, p.text) }
            if job.allGood && job.stats.filesTotal == 0 {
                // (it was made to fill up the copy: has the disk given nothing of that?)
                if left > 0 { return (.warning, "questionmark.circle.fill", "直接读盘，也没找到缺的那 \(left) 项") }
                return state.isAllCopied ? (.success, "checkmark.seal.fill", "没有要读出的文件：都在拷贝里了") : (.neutral, "eye", "盘上没有 Mac 看不到的文件")
            }
            if job.allGood { return (.success, "checkmark.seal.fill", "读出来了，校验全部一致") }
            if job.isComplete { return (.caution, "eye", "都读出来了，其中 \(job.toLookAt) 个要你打开看看") }
            return (.warning, "exclamationmark.triangle.fill", TransferResult.readOutTitle(job.stats, job.verify, checked: job.verifyCode != nil))
        case .cutOff: return (.warning, "bolt.slash.fill", "没读完，中途断了")
        case .failed: return (.danger, "xmark.octagon.fill", isFull ? "“\(job.target.name)”写满了" : "没读完：出错停下了")
        default: return (.neutral, "pause.circle.fill", "停在这里了")
        }
    }

    /// What is there of it, and that it is not lost.
    var sentence: String {
        if job.isLost || job.state == .finished && job.stats.filesTotal == 0 { return "" }
        if job.stats.files == 0 { return job.state == .cutOff ? "读出的都留着，可以接着读。" : "还没读到东西。" }
        let n = job.stats.files, all = job.stats.filesTotal
        return "读出了 \(counted(n))\(all > n ? " / \(counted(all))" : "") 个文件、\(sized(job.stats.bytes))。" + (job.state == .finished ? "" : "都留着，可以接着读。")
    }

    var failure: String? { if case .failed(let m) = job.state { return m.isEmpty ? nil : m }; return nil }

    /// There was no room left to write to.
    var isFull: Bool { hasRunOut(failure) }

    /// How many of the things that the copy lacks were not found by it either.
    private var left: Int {
        guard job.isComplete, let j = state.basis, state.isFollowed(j), state.readOut == .done else { return 0 }
        return state.stillUnread(j)
    }

    /// What is wrong with it, and good to know about it.
    var list: JobProblems {
        var l = JobProblems(logDir: job.logDir, tag: "extract")
        if let c = job.counted?.list {
            l.put("now_changed", c.changed)
            l.put("now_missing", c.missing)
        }
        return l
    }

    var notes: [(icon: String, text: String, tone: Tone)] {
        var n: [(String, String, Tone)] = []
        let isTogether = targetAway && job.target.uuid != nil && state.basis?.target.uuid == job.target.uuid
        // (that a complete copy is on that disk says as much)
        let isTold = targetAway && job.target.uuid != nil && state.wholeAway?.target.uuid == job.target.uuid
        if case .away(let t)? = job.found, !isTold { n.append(("externaldrive.badge.xmark", isTogether ? "“\(t)”没接上：拷贝和读出来的都在它上面" : "放读出文件的盘“\(t)”没接上", .warning)) }
        if job.isLost { n += JobRoute.notes(job.found, job.place) }
        if !state.isHere && state.currentStep == 3 { n.append(("externaldrive.badge.xmark", "接上“\(state.volume.name)”，才能接着读", .warning)) }
        if state.readOut == .needed, let t = state.readOutNeeds {
            if !isTogether { n.append(("externaldrive.badge.xmark", "先接上放拷贝的盘“\(t)”：缺哪些，要看它的清单", .warning)) }
        } else if let p = state.readAgain, !job.isLost { n.append((p.icon, p.text, .warning)) }
        if left > 0 && job.stats.filesTotal > 0 { n.append(("questionmark.circle.fill", "拷贝里缺的，还有 \(left) 项没找到", .warning)) }
        if isFull { n.append(("externaldrive", "腾出地方，再接着读；或者换个地方读", .neutral)) }
        return n
    }

    var badges: [BadgeSpec] { TransferResult.readOutBadges(job.stats, job.verify) }
    var day: [BadgeSpec] { dayBadge(job.endedAt, job.ended) }

    // MARK: what can be done

    /// The disk with what was read out is not plugged in.
    var targetAway: Bool { if case .away? = job.found { return true }; return false }
    private var needsFolder: Bool { JobRoute.needsFolder(job.stats.files > 0 ? job.found : nil) }
    var canChooseFolder: Bool { !state.isBusy && state.isHere && !needsFolder && state.readOutNeeds == nil }
    /// Since it was made, files in it have gone or changed.
    private var hasLess: Bool { job.counted.map { !$0.list.missing.isEmpty || !$0.list.changed.isEmpty } ?? false }

    // the record folder sits next to what was read out, so Finder shows both
    var show: StepButton { StepButton(title: "在访达中显示", enabled: !targetAway && !JobRoute.isNowhere(job.found)) { revealInFinder(job.destination) } }
    /// Opens the list, if there is anything in it.
    var look: StepButton? {
        let isWrong = job.state == .finished && job.code != 0 || job.verify.problems + (job.state == .finished ? job.stats.notes : 0) > 0 || hasLess
        guard isWrong, !targetAway, !needsFolder, !(job.isLost && job.found == .noList) else { return nil }
        return StepButton(title: job.isComplete && !hasLess ? "看清单" : "看问题清单", run: openList)
    }

    /// The one most likely wanted last: stop while it runs, else read again what is still missing.
    var buttons: [StepButton] {
        var b = [show]
        if job.state == .waitingForPassword { return b }
        if job.isActive { return b + [StepButton(title: "停下", enabled: job.state != .stopping) { job.stop() }] }
        if let l = look { b.append(l) }
        let isNext = state.currentStep == 3 && state.next(after: 3) == nil
        if state.isHere && needsFolder {
            b.append(StepButton(title: "选个文件夹…", main: isNext, enabled: !state.isBusy && state.readOutNeeds == nil, run: otherFolder))
        } else if state.isHere && !(job.isComplete && state.readOut != .needed && (job.found == nil || job.found == .there) && !hasLess) {
            b.append(StepButton(title: job.isLost && job.found != .redone ? "再读一次" : job.state == .finished ? "再读一次（跳过已读出的）" : "接着读", main: isNext,
                                enabled: !state.isBusy && !targetAway && state.readOutNeeds == nil) { state.extractAgain(job) })
        }
        return b
    }
}
