import SwiftUI
import AppKit
import ExFATCore

// The page of a disk.  One that is at risk is worked through in three steps – 体检, 拷出来, 换格式 –, each of them on the same
// picture of it; the others just say that they are fine.  What is right to do next is worked out in Steps.swift.

/// What is on the page just now.
struct DiskSheet {
    enum Extra { case none, targets, format }
    /// Which page it is; as long as that stays, nothing fades.
    let key: String
    var title: String
    var text = ""
    var link: PageLink?
    var disk: DiskPicture
    var under = DiskStage.Under.nothing
    var target: DiskPicture?
    var flight: (from: Double, to: Double)?
    /// The picture in words, and how far something is.
    var words: String
    var value = ""
    /// The disk is well below the line.
    var isFar = false
    var extra = Extra.none
    var rows: [PageRow] = []
    var facts: [Fact] = []
    var speed: CopyJob?
    var buttons: [StepButton] = []
    /// What can be done too, but is seldom wanted.
    var more: [StepButton] = []
}

struct DiskPage: View {
    @ObservedObject var state: VolumeState
    @EnvironmentObject private var model: AppModel
    @StateObject private var targets = Targets()
    @State private var trash: Bool
    /// Another folder is being chosen, though there is a copy.
    @State private var isChoosing = DevHarness.env["EXFATDOCTOR_SHEET"] == "copy" && DevHarness.active
    @State private var problems: (list: JobProblems, title: String?, deleted: (() -> Void)?)?
    @State private var formatAnyway = DevHarness.openMore
    @State private var wrongPlace = 0

    init(state: VolumeState) {
        self.state = state
        _trash = State(initialValue: state.copyJob?.trash ?? true)                 // as it was chosen for this disk before
    }

    private var v: MountedVolume { state.volume }
    private var name: String { "“\(v.name)”" }

    var body: some View {
        let s = sheet
        Page(key: s.key, title: s.title, text: s.text, link: s.link) {
            if s.isFar { FarFromLine(disk: s.disk, words: s.words) } else {
                DiskStage(disk: s.disk, under: s.under, target: s.target, flight: s.flight, show: wrongPlace, words: s.words, value: s.value)
            }
        } under: {
            VStack(spacing: 18) {
                switch s.extra {
                case .none: EmptyView()
                case .targets: TargetList(state: state, targets: targets, trash: $trash)
                case .format: FormatCards(state: state)
                }
                RowList(s.rows)
            }
        } foot: {
            PageFoot(buttons: s.buttons, more: s.more) { if let j = s.speed { SpeedMenu(job: j) } else { Facts(s.facts) } }
        }
        .sheet(isPresented: Binding(get: { problems != nil }, set: { if !$0 { problems = nil } })) {
            if let p = problems { ProblemsSheet(list: p.list, title: p.title, deleted: p.deleted.map { f in { problems = nil; f() } }, close: { problems = nil }) }
        }
        .onChange(of: state.stage) { _ in isChoosing = false; formatAnyway = false }
        .onAppear { if DevHarness.wrongPlace(on: v.name) { DispatchQueue.main.asyncAfter(deadline: .now() + 1) { wrongPlace += 1 } } }
    }

    var sheet: DiskSheet {
        guard state.atRisk else { return state.check.isActive ? checking : fine }
        switch state.stage {
        case .check: return state.check.isActive ? checking : state.report.map(result) ?? danger
        case .save: return save
        case .format: return format
        }
    }

    // MARK: - 体检

    private var needsPassword: Bool { !FileManager.default.isReadableFile(atPath: v.rawDevice) }
    private var checkFacts: [Fact] {
        [Fact(icon: "lock", text: "只读，不改硬盘"), Fact(icon: "clock", text: "几分钟")] + (needsPassword ? [Fact(icon: "key", text: "要输一次开机密码")] : [])
    }

    /// The last check came to nothing.
    private var failed: PageRow? {
        guard !state.isLastLook else { return nil }
        switch state.check.state {
        case .failed(let m): return PageRow(id: "failed", icon: "xmark.octagon", tone: .warning, title: "体检没做成", advice: m)
        case .stopped: return PageRow(id: "failed", icon: "pause.circle", title: "停下了：还没看完")
        default: return nil
        }
    }

    /// Why the last check did not get to its end, or says nothing any more.
    private var checkNotes: [PageRow] {
        var r = failed.map { [$0] } ?? []
        if let o = state.outdated { r.append(.note("clock.arrow.circlepath", o, .warning)) }
        if let f = state.forgotten { r.append(.note("externaldrive.badge.questionmark", f, .warning)) }
        if !state.isHere { r.append(.note("externaldrive.badge.xmark", "接上这块盘，才能体检", .warning)) }
        return r
    }

    private static let wrong = "Mac 会把文件夹写错地方，还会压坏别的文件。"

    private var danger: DiskSheet {
        let isBig = v.risk == .exfatLarge, hasTried = state.hasFailed || state.check.state == .stopped
        var s = DiskSheet(key: "danger", title: isBig ? "先别往这块盘里存东西" : "这块盘上有东西坏了",
                      text: isBig ? "它比 17.59 TB 大。再往后，" + Self.wrong : "先别往里存东西。再体检一次，看看坏在哪。",
                      disk: state.picture, under: isBig ? .ruler : .nothing,
                      words: isBig ? "\(sized(v.totalBytes)) 的盘：前 17.59 TB 写得准，后面一段会写错" : "\(sized(v.totalBytes)) 的盘")
        if isBig { s.link = PageLink(title: "看看是怎么错的") { wrongPlace += 1 } }
        let notes = checkNotes
        s.rows = notes.isEmpty ? [PageRow(id: "may", icon: "checkmark.circle", tone: .success, title: "可以", detail: "打开看，拷到别的盘"),
                                  PageRow(id: "not", icon: "xmark.circle", tone: .warning, title: "也别", detail: "改名、移动、删除，倒它的废纸篓，运行“急救”")] : notes
        s.facts = checkFacts
        // (whoever does not know the password can copy all the same)
        s.buttons = (hasTried ? [StepButton(title: "不体检，直接拷…") { state.go(.save) }] : [])
            + [StepButton(title: hasTried ? "再试一次" : "开始体检", main: true, enabled: state.isHere) { state.startCheck() }]
        return s
    }

    private var checking: DiskSheet {
        let j = state.check, waits = j.state == .waitingForPassword
        // (what the tool calls its parts says nothing to a person; what it has seen, or waits for, does)
        let at = ["", "读取分配表", "读取文件夹", "核对空间占用", "完成"].contains(j.detail) ? "" : j.detail + "。"
        var s = DiskSheet(key: waits ? "password" : "checking", title: waits ? "输一次开机密码" : "正在体检",
                      text: waits ? "在 macOS 弹出的窗口里输。只读这块盘，什么都不会改。" : at + "只是在读，什么都不会改。",
                      disk: state.picture, words: waits ? "\(name)：等着输密码" : "\(name)：正在从头看到尾")
        s.disk.light = .busy
        s.disk.lit = waits ? 0 : j.reach
        s.disk.hasSweep = !waits
        s.value = waits ? "" : "\(Int(j.reach * 100))%"
        if !waits { s.buttons = [StepButton(title: "停下") { j.stop() }] }
        return s
    }

    private func result(_ r: CheckReport) -> DiskSheet {
        let n = r.canBeSaved, lost = r.lostFiles.count, found = r.findings, isRunning = state.copyJob?.isActive == true || state.extractJob?.isActive == true
        let isSound = r.verdict.level == .atRisk || r.verdict.level == .minor
        var s = DiskSheet(key: "result", title: !r.isWhole ? "有一部分没看到" : isSound ? "还没坏，趁早拷出来" : "\(counted(n)) 个文件能救出来",
                      disk: state.withFindings(state.picture, r), under: .pins(state.pins(r)), words: Self.words(r))
        // (it stays the same disk until it is formatted)
        let keepOff = (state.copyDone ? "换格式之前" : "拷完之前") + "，别往这块盘里存东西。"
        if !r.isWhole { s.text = "看到的有 \(counted(n)) 个文件能救。先把它们拷出来，再体检一次。" + keepOff } else if isSound {
            s.text = "\(counted(n)) 个文件都好好的。再往里存，就可能出错。" + keepOff
        } else if lost > 0 { s.text = "还有 \(counted(lost)) 个已经被别的文件盖掉，救不回。" + keepOff } else { s.text = keepOff }
        s.rows = found.main
        // (what is on the page is what the one before has found)
        if var f = failed {
            f.detail = "下面是上一次看到的" + (r.madeAt.map { "，" + $0.dayAndTime() } ?? "")
            f.buttons = [StepButton(title: "再试一次", enabled: state.isHere) { state.startCheck() }]
            s.rows.insert(f, at: 0)
        }
        if found.rest > 0 { s.rows.append(PageRow(id: "more", icon: "ellipsis.circle", title: "还有 \(found.rest) 项", detail: "在“技术细节”的完整报告里")) }
        if r.changedMeanwhile { s.rows.append(PageRow(id: "busy", icon: "pencil.line", tone: .warning, title: "体检的时候，有程序在写这块盘", detail: "等它写完，再体检一次")) }
        if !state.isHere { s.rows.append(.note("externaldrive.badge.xmark", "没接上", .warning)) }
        // (it was made before the app was opened, or before the disk was plugged in)
        if state.lookedAt == nil, failed == nil, let d = r.madeAt { s.facts = [Fact(icon: "calendar", text: d.dayAndTime() + " 体检的")] }
        if state.currentStep == 1 {
            // it did not see all of the disk, and everything else is done
            s.facts = checkFacts
            s.buttons = [StepButton(title: "再体检一次", main: true, enabled: state.isHere) { state.startCheck() }]
        } else if isRunning { s.buttons = [StepButton(title: "看拷贝进度", main: true) { state.go(.save) }] } else if state.currentStep == 4 {
            s.buttons = [StepButton(title: "看拷贝") { state.go(.save) }, StepButton(title: "换格式", main: true) { state.go(.format) }]
        } else { s.buttons = [StepButton(title: state.hasWork ? "接着拷…" : "拷到另一块盘…", main: true) { state.go(.save) }] }
        return s
    }

    private static func words(_ r: CheckReport) -> String {
        var w: [String] = []
        if !r.hitFiles.isEmpty { w.append("\(r.hitFiles.count) 个压坏的文件") }
        if !r.lostFiles.isEmpty { w.append("\(r.lostFiles.count) 个被盖掉的文件") }
        if !r.highDirectories.isEmpty { w.append("\(r.highDirectories.count) 个在 17.59 TB 之后的文件夹") }
        return w.isEmpty ? "盘上没有标出坏的地方" : "盘上标出 " + w.joined(separator: "、")
    }

    // MARK: - 拷出来

    private var save: DiskSheet {
        if let e = state.extractJob, e.isActive { return reading(e) }
        if let c = state.copyJob, c.isActive { return c.part == 0 ? copying(c) : verifying(c) }
        if isChoosing { return where_ }
        if let n = state.nextCopy, let e = state.extractJob { return between(e, n) }
        guard let c = state.onPage else { return where_ }
        // (the steps can rest on an earlier copy: then this one did not come to its end, or has gaps that the other one has not)
        guard c === state.basis, c.isFinished else { return ended(c) }
        var s: DiskSheet
        switch state.saving {
        case .read where state.report != nil: s = readNext(c)
        case .nothing: s = saved(c)
        default: s = ended(c)
        }
        if let w = state.wholeAway {
            s.rows.insert(PageRow(id: "whole", icon: "externaldrive.badge.checkmark", title: "“\(w.target.name)”上有一份完整的拷贝", detail: "它没接上；接上它，就什么都不缺"), at: 0)
        }
        if let o = state.copyJob, o !== c {
            let t = story(o), b = (o.isFinished ? t.look : t.again).map { [StepButton(title: $0.title, enabled: $0.enabled, run: $0.run)] } ?? []
            s.rows.append(PageRow(id: "other", icon: "doc.on.doc", title: "“\(o.target.name)”上还有一份，\(o.isFinished ? "有问题" : "没拷完")", buttons: b))
        }
        return s
    }

    // what several of these pages offer
    private var elsewhere: StepButton {
        StepButton(title: "换个地方拷…", enabled: state.isHere && !state.isBusy) {
            if let f = state.copyJob?.place.files ?? state.extractJob?.place.files { targets.leave((f as NSString).deletingLastPathComponent) }
            isChoosing = true
        }
    }
    private var toFormat: StepButton { StepButton(title: "换格式", main: true) { state.go(.format) } }
    private var toCheck: StepButton {
        if state.check.isActive { return StepButton(title: "看体检进度", main: true) { state.go(state.isLastLook ? .format : .check) } }
        return StepButton(title: state.report == nil ? "开始体检" : "再体检一次", main: true, enabled: state.isHere) { state.startCheck() }
    }

    private func pair(_ t: Target, done: UInt64, share: Double, works: Bool) -> (DiskPicture, DiskPicture) {
        var a = state.picture, b = state.picture(of: t, done: done)
        a.light = works ? .busy : .off
        a.lit = share
        a.note = state.isHere ? works ? "只读" : "" : "没接上"
        b.light = works ? .busy : .off
        b.note = works ? "正在写入" : ""
        return (a, b)
    }

    /// For VoiceOver: the two disks, and what is written on them.
    private func both(_ a: DiskPicture, _ b: DiskPicture, _ t: Target) -> String {
        let notes = [a.note.isEmpty ? "" : name + a.note, b.note.isEmpty ? "" : "“\(t.name)”\(b.note)"].filter { !$0.isEmpty }
        return "\(name)和“\(t.name)”" + (notes.isEmpty ? "，都停着" : "：" + notes.joined(separator: "，"))
    }

    /// How wide the field of what is written is on the other disk.
    private func edge(_ d: DiskPicture) -> Double { Double(d.cells.prefix(DiskPicture.columns).lastIndex { $0 != .empty }.map { $0 + 1 } ?? 0) / Double(DiskPicture.columns) }

    private var where_: DiskSheet {
        let need = v.usedBytes, hidden = state.readsFirst ? state.hiddenFiles : 0, look = targets.look
        var s = DiskSheet(key: "where", title: "拷到哪块盘？", text: "要 \(sized(need)) 的空位。", disk: state.picture, words: "\(name)，\(sized(v.totalBytes))", extra: .targets)
        if hidden > 0 {
            s.text += "分两段，自动接着做：先读出 Mac 看不到的 \(counted(hidden)) 个\(needsPassword ? "（要输一次开机密码）" : "")，再拷其余的。"
        }
        if state.aside != nil { s.rows.append(PageRow(id: "aside", icon: "list.bullet.rectangle", tone: .warning, title: "以前拷过？记录读不出来了", detail: "接上放拷贝的盘，会自己找到它")) }
        if let f = state.forgotten { s.rows.append(.note("externaldrive.badge.questionmark", f, .warning)) }
        if state.report == nil {
            s.rows.append(PageRow(id: "unchecked", icon: "stethoscope", tone: .warning, title: "还没体检", detail: "不体检，就不知道拷得全不全", buttons: [StepButton(title: "去体检") { state.go(.check) }]))
        }
        if let a = look?.answer {
            s.rows += a.check.errors.map { .note("xmark.octagon", $0, .warning) }
            if a.check.short > 0 { s.rows.append(PageRow(id: "short", icon: "exclamationmark.triangle", tone: .warning, title: "放不下全部", detail: "还差 \(sized(a.check.short))，拷到一半会停")) }
            s.rows += a.check.warnings.map { .note("exclamationmark.triangle", $0, .warning) }
            if let n = FolderChoice.note(a.place, verb: "拷") { s.rows.append(.note(n.icon, n.text, n.tone)) }
        }
        if !state.isHere { s.rows.append(.note("externaldrive.badge.xmark", "接上这块盘，才能拷", .warning)) }
        let left = need - min(need, look?.answer?.place.doneBytes ?? 0)
        s.facts = [Fact(icon: "clock", text: roughly(Double(left) / usualPace + Double(need) / usualPace)), Fact(icon: "arrow.clockwise", text: "能停，下次接着拷"), Fact(icon: "checkmark.circle", text: "拷完逐个核对")]
        s.buttons = [StepButton(title: "返回") { if isChoosing { isChoosing = false } else { state.go(.check) } },
                     StepButton(title: "开始拷", main: true, enabled: look?.isGood == true && state.isHere && !state.isBusy, run: begin)]
        return s
    }

    private func begin() {
        guard let l = targets.look, let f = l.folder, let a = l.answer else { return }
        isChoosing = false
        Bell.ask()
        state.save(to: f, at: a.place, mode: state.copyJob.map { $0.mode == .pause ? .auto : $0.mode } ?? .auto, trash: trash)
    }

    /// What is said about the window while something runs for long; and what is written to the disk meanwhile would be in no copy.
    private func mayClose(_ what: String) -> String { (Bell.rings ? "窗口可以关，\(what)完会通知你。" : "窗口可以关，程序别退出。") + (state.atRisk ? "先别往原盘里存东西。" : "") }

    /// What the Mac cannot see, straight from the disk.
    private func reading(_ j: ExtractJob) -> DiskSheet {
        let goesOn = state.nextCopy != nil, share = state.share, waits = j.state == .waitingForPassword, n = j.stats.filesTotal
        let what = j.after == nil ? "Mac 看不到的" : "没拷到的"
        var (a, b) = pair(j.target, done: j.stats.bytes, share: 0, works: !waits)
        a.hurt = []
        // (which pieces they are in, nobody has written down: the part beyond the line is where they are lost to the Mac)
        a.lit = waits ? 0 : 1
        if j.part == 1 { b.hasSweep = true; b.lit = share ?? 0; b.note = "正在核对"; a.light = .off; a.note = "" }
        var s = DiskSheet(key: waits ? "password" : "reading", title: waits ? "输一次开机密码" : "\(goesOn ? "先读出" : "正在读出")\(j.after == nil ? " " : "")\(what)",
                      disk: a, target: b, words: waits ? "等着输密码" : "\(what)文件正在从\(name)直接读到“\(j.target.name)”")
        if waits { s.text = "在 macOS 弹出的窗口里输。\(what)，只有直接读盘才拿得到。只读，什么都不会改。" } else {
            s.text = (n > 0 ? j.part == 0 ? "\(counted(j.stats.files)) / \(counted(n)) 个，\(sized(j.stats.bytes)) / \(sized(j.stats.bytesTotal))。" : "读完了，正在逐个核对。" : "")
                + (goesOn ? "这是第 1 段，做完自动接着拷其余的。" : "直接读盘，Mac 打不开也没关系。")
            if j.part == 0 { s.flight = (DiskPicture.line(v.totalBytes).map { (Double($0) + 1) / Double(DiskPicture.columns) } ?? 0.5, edge(b)) }
            s.value = share.map { "\(Int($0 * 100))%" } ?? ""
            s.buttons = [StepButton(title: j.state == .stopping ? "正在停下…" : "停下", enabled: j.state != .stopping) { j.stop() }]
        }
        if goesOn {
            s.facts = [Fact(icon: "1.circle.fill", text: "读出 Mac 看不到的", said: "第 1 段，\(waits ? "等着输密码" : "正在做")：读出 Mac 看不到的"),
                       Fact(icon: "2.circle", text: "拷其余的，逐个核对", said: "第 2 段，还没做：拷其余的，逐个核对")]
        }
        return s
    }

    /// The first part was refused, or stopped.
    private func between(_ e: ExtractJob, _ n: VolumeState.NextCopy) -> DiskSheet {
        let (a, b) = pair(e.target, done: e.stats.bytes, share: 0, works: false), few = "Mac 看不到的 \(counted(state.hiddenFiles)) 个"
        var s = DiskSheet(key: "between", title: e.wasRefused ? "没输密码，还没开始" : "停在这里了",
                      text: e.wasRefused ? "\(few)，要开机密码才读得出来。也可以先拷其余的，它们最后再读。" : "读出来的都留着。也可以先拷其余的，\(few)最后再读。",
                      disk: a, target: b, words: both(a, b, e.target))
        let isAway = story(e).targetAway || state.isAway(e.target), can = state.isHere && !isAway
        if !state.isHere { s.rows.append(.note("externaldrive.badge.xmark", "接上这块盘，才能接着做", .warning)) }
        if isAway { s.rows.append(.note("externaldrive.badge.xmark", "放拷贝的盘“\(e.target.name)”没接上：接上它", .warning)) }
        if case .failed(let m) = e.state, !e.wasRefused { s.rows.append(PageRow(id: "failed", icon: "xmark.octagon", tone: .warning, title: "没读成", advice: m)) }
        s.buttons = [StepButton(title: "先拷其余的", enabled: can) { state.copyNow() },
                     StepButton(title: e.wasRefused ? "再输一次密码" : "接着读", main: true, enabled: can) { state.readAgainFirst() }]
        s.more = [elsewhere]
        if e.state == .finished {
            // (the app was gone, or the disk, just when the second part was to begin)
            let isWell = e.isComplete && !e.isLost && !state.readOutGone
            (s.title, s.text) = isWell ? ("第 1 段做完了", "接着拷其余的。") : (story(e).head.title, "先拷其余的，最后再读一次。")
            if e.isLost { s.rows += rows(JobRoute.notes(e.found, e.place)) }
            s.buttons = [StepButton(title: "接着拷", main: true, enabled: can) { state.copyNow() }]
        }
        return s
    }

    private func copying(_ j: CopyJob) -> DiskSheet {
        let share = state.share ?? 0, isPaused = j.mode == .pause, isStopping = j.state == .stopping, waits = CopyStory(job: j, state: state).waiting
        let works = !isPaused && !isStopping && waits == nil
        var (a, b) = pair(j.target, done: j.doneBytes, share: share, works: works)
        if isPaused || waits != nil { b.note = isPaused ? "已暂停" : "在等" }
        let left = j.expectedBytes - min(j.doneBytes, j.expectedBytes)
        var title = "正在拷"
        if let e = j.eta, let r = j.rate { title = e + Double(j.expectedBytes) / max(r, usualPace) < 600 ? "几分钟就拷完" : dayAndTime(in: e + Double(j.expectedBytes) / max(r, usualPace)) + " 左右拷完" }
        var s = DiskSheet(key: "copying", title: isStopping ? "正在停下…" : waits?.text ?? (isPaused ? "先停在这里" : title),
                      text: "已经拷了 \(sized(j.doneBytes))，还剩 \(sized(left))。" + (isStopping ? "把手上这一段做完就停。" : isPaused ? "要拔盘，先点“停下”。" : mayClose("拷")),
                      disk: a, target: b, flight: works ? (share, edge(b)) : nil, words: works ? "\(name)里的内容正在一格一格搬到“\(j.target.name)”" : both(a, b, j.target), value: "\(Int(share * 100))%")
        if let w = waits, !w.hint.isEmpty { s.rows.append(.note("arrow.triangle.2.circlepath", w.hint, .warning)) }
        let bad = j.copy.filesFailed + j.copy.filesDamaged, closed = j.copy.dirsFailed
        if j.copy.pass > 1 {
            s.rows.append(PageRow(id: "pass", icon: "arrow.triangle.2.circlepath", tone: bad > 0 ? .warning : .neutral, title: "第 \(j.copy.pass) 遍：补漏掉的、没读出的", detail: bad > 0 ? "还差 \(bad) 个，都记下来了" : ""))
        } else if bad > 0 { s.rows.append(PageRow(id: "bad", icon: "exclamationmark.triangle", tone: .warning, title: "\(bad) 个读不出或读不全", detail: "会再试，都记下来了")) }
        if closed > 0 {
            // (how many there are the check has told: no news, if the first part has read what is in them)
            let isRead = closed <= state.closedAndRead
            s.rows.append(PageRow(id: "closed", icon: "folder.badge.questionmark", tone: isRead ? .neutral : .warning, title: "\(closed) 个文件夹打不开",
                                  detail: isRead ? "Mac 看不到的，前面已经读出来了" : "拷完再直接从盘上读"))
        }
        s.speed = works ? j : nil
        if isPaused || waits != nil {
            s.buttons = [StepButton(title: "停下", enabled: !isStopping) { j.stop() }]
            if isPaused { s.buttons.append(StepButton(title: "继续", main: true, enabled: !isStopping) { j.mode = j.modeBefore }) }
        } else { s.buttons = [StepButton(title: "暂停", enabled: !isStopping) { j.mode = .pause }] }
        return s
    }

    private func verifying(_ j: CopyJob) -> DiskSheet {
        let share = state.share ?? 0, isStopping = j.state == .stopping
        var (a, b) = pair(j.target, done: j.doneBytes, share: 0, works: !isStopping)
        a.light = .off
        a.note = ""
        b.lit = share
        b.hasSweep = !isStopping
        b.note = "正在核对"
        var s = DiskSheet(key: "verifying", title: isStopping ? "正在停下…" : "拷完了，正在逐个核对",
                      text: "核对了 \(counted(j.verify.filesDone)) / \(counted(j.verify.filesInAll)) 个。" + mayClose("核对"),
                      disk: a, target: b, words: "正在把“\(j.target.name)”上的文件重新读一遍，和拷的时候比", value: "\(Int(share * 100))%")
        if j.verify.problems > 0 { s.rows.append(PageRow(id: "bad", icon: "exclamationmark.triangle", tone: .warning, title: "\(j.verify.problems) 个不一样", detail: "核对完可以再拷一次")) }
        s.buttons = [StepButton(title: "停下", enabled: !isStopping) { j.stop() }]
        return s
    }

    // MARK: a copy that has ended

    private func story(_ j: CopyJob) -> CopyStory {
        let s = CopyStory(job: j, state: state)
        return CopyStory(job: j, state: state, otherFolder: { isChoosing = true }, openList: { problems = (s.list, nil, s.forgetGone) })
    }
    private func story(_ j: ExtractJob) -> ReadOutStory {
        let s = ReadOutStory(job: j, state: state)
        return ReadOutStory(job: j, state: state, otherFolder: readOutElsewhere, openList: { problems = (s.list, nil, nil) })
    }
    private func rows(_ n: [(icon: String, text: String, tone: Tone)]) -> [PageRow] { n.map { .note($0.icon, $0.text, $0.tone) } }
    /// What is wrong first, what is good last.
    private func worstFirst(_ r: [PageRow]) -> [PageRow] {
        func weight(_ t: Tone) -> Int { switch t { case .danger: return 0; case .warning, .caution: return 1; case .neutral: return 2; case .success: return 3 } }
        return r.enumerated().sorted { (weight($0.element.tone), $0.offset) < (weight($1.element.tone), $1.offset) }.map { $0.element }
    }

    /// It did not get to its end, or something about it is not right.
    private func ended(_ j: CopyJob) -> DiskSheet {
        let t = story(j), h = t.head, isOver = j.isFinished && !j.isLost
        var (a, b) = pair(j.target, done: j.isLost ? 0 : j.doneBytes, share: j.expectedBytes > 0 ? Double(j.doneBytes) / Double(j.expectedBytes) : 0, works: false)
        if isOver { a.lit = 0; b.note = j.verify.problems == 0 ? "核对一致" : "有 \(j.verify.problems) 个不对"; b.light = j.verify.problems == 0 ? .ok : .warn }
        if j.state == .moved && state.isHere { b.note = "马上接着拷" }
        var s = DiskSheet(key: "ended", title: h.title, text: t.sentence, disk: a, target: b, words: both(a, b, j.target))
        if let x = t.advice { s.rows.append(PageRow(id: "advice", icon: "lock.shield", tone: .warning, title: "在“系统设置”里打开“可移除的宗卷”", advice: x)) }
        else if let f = t.failure, !t.isFull { s.rows.append(PageRow(id: "failure", icon: "xmark.octagon", tone: .warning, title: "出错的原因", advice: f)) }
        // (what is still to be read goes with the other copy)
        let open = j !== state.basis && state.copyEnded ? state.readOutPoints.map { row($0, []) } : []
        s.rows += open + worstFirst(rows(t.notes) + wrongs(t)) + asked(j.counted, "copy", h.title) + (isOver && state.unread(j) > 0 ? tooBig(j.target) : [])
        if let n = t.isForbidden ? nil : state.next(after: 2) {
            // something else is to be done now than to go on with this copy
            if state.report == nil {
                s.rows.insert(PageRow(id: "unchecked", icon: "stethoscope", tone: .warning, title: "还没体检", detail: "有没有 Mac 看不到的文件，体检才知道"), at: 0)
                s.facts = checkFacts
            }
            s.buttons = [t.show, j.isFinished ? t.look : t.again, n == 4 ? toFormat : n == 3 ? readOut(state.basis ?? j) : toCheck].compactMap { $0 }
            s.more = [j.isFinished ? t.again : t.look, elsewhere].compactMap { $0 }
        } else {
            s.buttons = t.buttons
            if t.canChooseFolder && !t.isForbidden {
                if j.isFinished { s.more = [elsewhere] } else {
                    // (there is room for three)
                    if let l = t.look, s.buttons.count > 2 { s.buttons.removeAll { $0.id == l.id }; s.more = [l] }
                    s.buttons.insert(elsewhere, at: 0)
                }
            }
        }
        return s
    }

    /// Of the numbers of a copy those that are not as they should be.  `isDone`: nothing is to be done about the copy any more.
    private func wrongs(_ t: CopyStory, isDone: Bool = false) -> [PageRow] {
        guard !t.job.isLost || t.failure != nil else { return [] }
        return t.resultBadges.filter { [.warning, .danger, .caution].contains($0.tone) && !(isDone && $0.isPassing) }
            .map { PageRow(id: $0.text, icon: $0.icon ?? "exclamationmark.triangle", tone: .warning, title: $0.text, advice: $0.help ?? "") }
    }

    /// Something that speaks against formatting, and what can be done about it: at the end, if only the person can tell, the word that it is all right.
    private func row(_ p: OpenPoint, _ buttons: [StepButton]) -> PageRow {
        PageRow(id: p.id, icon: p.icon, tone: .warning, title: p.text, advice: p.advice ?? "", buttons: buttons + (p.advice != nil ? [StepButton(title: "看过了") { state.settle(p) }] : []))
    }

    /// Files have gone, or changed: was it the person?  (What the title says already is not said again.)
    private func asked(_ c: Tally?, _ what: String, _ title: String) -> [PageRow] {
        state.missingPoints(c, what).map { p in
            p.text != title ? row(p, []) : PageRow(id: p.id, icon: "hand.point.up.left", title: p.advice ?? "", buttons: [StepButton(title: "看过了") { state.settle(p) }])
        }
    }

    /// A disk that cannot have big files: whatever is tried, they do not get there.
    private func tooBig(_ t: Target) -> [PageRow] {
        guard AppModel.shared.volumes.first(where: { t.uuid != nil ? $0.uuid == t.uuid : $0.mountPoint == t.mount })?.fsType == "msdos" else { return [] }
        return [PageRow(id: "fat", icon: "exclamationmark.triangle", tone: .warning, title: "“\(t.name)”放不下 4 GB 以上的文件", detail: "它是 FAT32 格式", buttons: [elsewhere])]
    }

    /// What the Mac could see is there.  Something is still to be read from the disk itself, or what was read out is not where it was.
    private func readNext(_ c: CopyJob) -> DiskSheet {
        let t = story(c), n = state.onlyThere, before = state.extractJob
        var (a, b) = pair(c.target, done: c.doneBytes, share: 0, works: false)
        (b.light, b.note) = t.targetAway ? (.off, "没接上") : (.ok, "核对一致")
        a.lit = 0
        let words = both(a, b, c.target)
        let trouble = state.readTrouble.map { [PageRow(id: "trouble", icon: "xmark.octagon", tone: .warning, title: "刚才没读成", advice: $0)] } ?? []
        if let e = before, state.tells(of: e) {
            let r = story(e)
            var s = DiskSheet(key: "readEnded", title: state.readTitle, text: r.sentence, disk: a, target: b, words: words)
            let gone = e.isLost ? e.stats.files : state.readOutGone ? e.counted?.list.missing.count ?? 0 : 0
            // (whether the copy lacks more than that, only the list on that disk can tell)
            if r.targetAway, e.isComplete, !state.isWeighed(c) { s.text = "从盘上读出来的 \(counted(e.stats.files)) 个在它上面：接上了，才知道还缺不缺。" }
            else if r.targetAway { s.text += e.isComplete && n > 0 ? "还差 \(counted(n)) 项。" : "" } else if gone > 0 { s.text = "那 \(counted(gone)) 个文件，拷贝里没有：找回来，或者再读一次。" }
            else if e.stats.files == 0, n > 0 { s.text += "还有 \(counted(n)) 个，只有\(name)上有。" }
            if let f = r.failure, !r.isFull { s.rows.append(PageRow(id: "failure", icon: "xmark.octagon", tone: .warning, title: "出错的原因", advice: f)) }
            s.rows += trouble + worstFirst(rows(r.notes)) + r.badges.filter { $0.tone != .neutral && $0.tone != .success }.map { PageRow(id: $0.text, icon: $0.icon ?? "exclamationmark.triangle", tone: .warning, title: $0.text, advice: $0.help ?? "") }
                + asked(e.counted, "read", s.title)
            // (as long as its disk is away, there is nothing to be done with it)
            s.buttons = r.targetAway ? [] : r.buttons
            if let l = t.look { s.more.append(StepButton(title: "看拷贝的清单", run: l.run)) }
            if r.canChooseFolder {
                let other = StepButton(title: "换个地方读…", run: readOutElsewhere)
                if e.state == .finished && !r.targetAway { s.more.append(other) } else {
                    if let l = r.look, s.buttons.count > 2 { s.buttons.removeAll { $0.id == l.id }; s.more.insert(StepButton(title: "看读出来的清单", run: l.run), at: 0) }
                    s.buttons.insert(other, at: 0)
                }
            }
            s.more += [t.again, elsewhere].compactMap { $0 }
            return s
        }
        // (what was read out may be of the disk as it was before)
        let again = state.readAgain, isOld = again?.id == "readBefore", to = before.flatMap { $0.stats.files > 0 && $0.target != c.target ? $0.target.name : nil }
        var s = DiskSheet(key: "readNext", title: state.readTitle, text: "直接从盘上读出来\(needsPassword ? "，要再输一次开机密码" : "")。" + (to.map { "放在“\($0)”里，和读出来的那些一起。" } ?? "也放在“\(c.target.name)”里。"),
                          disk: a, target: b, words: words)
        s.rows = trouble + (isOld ? [] : ReadOutStory.wanted(state)) + tooBig(c.target)
        if let p = again { s.rows.append(isOld ? .note(p.icon, p.text, .warning) : .note("checkmark.circle", "已经读出来的，会跳过", .neutral)) }
        if let t = state.readOutNeeds { s.rows.append(.note("externaldrive.badge.xmark", "先接上放拷贝的盘“\(t)”：缺哪些，要看它的清单", .warning)) }
        if !state.isHere { s.rows.append(.note("externaldrive.badge.xmark", "接上这块盘，才能读", .warning)) }
        s.facts = [Fact(icon: "lock", text: "只读，不改硬盘"), Fact(icon: "checkmark.circle", text: "读完逐个核对")]
        s.buttons = [t.show, t.look, readOut(c)].compactMap { $0 }
        s.more = [t.again, elsewhere].compactMap { $0 }
        return s
    }

    /// Reads from the disk itself what this copy has not got.
    private func readOut(_ c: CopyJob) -> StepButton {
        StepButton(title: "读出来", main: true, enabled: state.isHere && !state.isBusy && !state.isWeighing && state.readOutNeeds == nil) {
            if let e = state.extractJob, e.stats.files > 0 { state.extractAgain(e) } else { state.startExtract(to: URL(fileURLWithPath: (c.place.files as NSString).deletingLastPathComponent)) }
        }
    }

    /// The files that were read out are to go to another disk than before.
    private func readOutElsewhere() {
        guard let u = chooseFolder(message: "选一个文件夹，放读出来的文件（要在另一块硬盘上）") else { return }
        let source = v, hidden = state.report?.hidden ?? [], need = state.report?.totals.hiddenBytes ?? 0, risky = model.atRisk.map { $0.mountPoint }, others = model.stillToWrite
        DispatchQueue.global(qos: .userInitiated).async {
            let p = ExtractJob.place(in: u, source: source, hidden: hidden)
            let c = DestinationCheck(folder: u, source: source, needBytes: need - min(need, p.doneBytes), risky: risky, stillToWrite: others)
            DispatchQueue.main.async {
                let doubts = c.warnings + (c.short > 0 ? ["放不下全部：还差 \(sized(c.short))"] : [])
                if c.errors.isEmpty && doubts.isEmpty { return state.startExtract(at: p) }
                let a = NSAlert()
                a.messageText = c.errors.isEmpty ? "还是放这里？" : "换个地方放"
                a.informativeText = c.errors.first ?? doubts.joined(separator: "\n")
                if c.errors.isEmpty {
                    a.addButton(withTitle: "放这里")
                    a.addButton(withTitle: "取消").keyEquivalent = "\u{1b}"
                }
                if a.runModal() == .alertFirstButtonReturn && c.errors.isEmpty { state.startExtract(at: p) }
            }
        }
    }

    /// There is nothing left to copy, or to read.  (Never more is said than is known: see `savedTitle`.)
    private func saved(_ j: CopyJob) -> DiskSheet {
        let t = story(j), e = state.readOut == .done ? state.extractJob : nil, r = e.map { story($0) }, points = state.toSettle, isAll = state.report?.isWhole == true
        // (a file with a hole in it in the copy was read out once more; and some the person has taken away since, or worked on)
        let rest = state.stillLacks(j), twice = rest.twice ?? state.lacks(j).partly.count - rest.partly.count
        let taken = j.counted?.list.missing.count ?? 0, takenToo = e?.counted?.list.missing.count ?? 0, fromDisk = max((e?.stats.files ?? 0) - takenToo, 0)
        let n = max(t.fileCount + (e?.stats.files ?? 0) - twice - taken - takenToo, 0)
        // (whoever took the disk away may have put something on it)
        let isSame = taken + takenToo + (j.counted?.list.changed.count ?? 0) + (e?.counted?.list.changed.count ?? 0) + state.lacks(j).theirs.count == 0
            && (state.isSafe || state.wasHere(since: j.ended))
        let isApart = e.map { $0.stats.files > 0 && $0.target != j.target } ?? false
        var (a, b) = pair(j.target, done: j.doneBytes + (isApart ? 0 : e?.stats.bytes ?? 0), share: 0, works: false)
        a.lit = 0
        (b.light, b.note) = t.targetAway ? (.off, "没接上") : (points.isEmpty ? .ok : .warn, "核对一致")
        var s = DiskSheet(key: "saved", title: state.savedTitle, text: "\(counted(n)) 个文件都在“\(j.target.name)”\(isApart ? "和“\(e!.target.name)”" : "")里", disk: a, target: b,
                          words: "“\(j.target.name)”里有了\(name)\(!isAll ? "上看得到的内容" : state.lost.isEmpty ? "的全部内容" : "上能救的内容")，核对一致")
        s.text += !points.isEmpty ? "，逐个核对过。" : state.report == nil ? "，逐个核对过。有没有 Mac 看不到的，体检才知道。" : !isAll ? "，逐个核对过。体检有一部分没看到：再体检一次，看看有没有漏的。"
            : (isSame ? "，和\(name)上一字不差。" : "。") + (state.isSafe ? "\(name)可以清空了。" : "先打开几个看看，再换格式。")
        s.rows = points.map { p in row(p, ((p.step == 3 ? r?.look : t.look).map { [StepButton(title: "看清单", run: $0.run)] }) ?? []) }
        if t.targetAway { s.rows.append(PageRow(id: "away", icon: "externaldrive.badge.xmark", tone: .warning, title: "放拷贝的盘“\(j.target.name)”没接上", buttons: [elsewhere])) }
        if let e, let r, r.targetAway, e.target != j.target {
            s.rows.append(PageRow(id: "readAway", icon: "externaldrive.badge.xmark", tone: .warning, title: "放读出文件的盘“\(e.target.name)”没接上", buttons: [StepButton(title: "换个地方读…", enabled: r.canChooseFolder, run: readOutElsewhere)]))
        }
        // (of what the person has looked at, and of what was read out instead, the lines about what was lost tell)
        // (and what the person is being asked about is not told of a second time)
        let asks = points.contains { p in ["lostFolders:", "lostFiles:", "lostTrash:"].contains { p.id.hasPrefix($0) } }
        s.rows += lostRows.filter { !asks || $0.id != "lost_unread" } + rows(t.notes.filter { $0.tone == .neutral && !$0.text.hasSuffix("你看过了") || state.report == nil && $0.tone == .success }) + wrongs(t, isDone: true)
        if let e, fromDisk > 0 {
            // (whoever looks for them in the copy does not find them)
            s.rows.append(PageRow(id: "readOut", icon: "folder", title: "\(counted(fromDisk)) 个是直接从盘上读出来的",
                                  detail: "在\(isApart ? "“\(e.target.name)”" : "旁边")的“\((e.place.files as NSString).lastPathComponent)”里"))
        }
        s.facts = [Fact(icon: "hand.raised", text: "换格式之前，别往原盘里存东西")]
        if j.ended == 0, let d = j.endedAt { s.facts.append(Fact(icon: "calendar", text: d.dayAndTime() + " 拷完的")) }
        s.buttons = [t.show]
        if state.check.isActive || state.currentStep == 1 { s.buttons.append(toCheck) } else if points.isEmpty { s.buttons.append(toFormat) }
        if let l = t.look { s.more.append(StepButton(title: r?.look == nil ? "看清单" : "看拷贝的清单", run: l.run)) }
        if let l = r?.look { s.more.append(StepButton(title: "看读出来的清单", run: l.run)) }
        s.more += [t.again, elsewhere].compactMap { $0 }
        return s
    }

    /// What was lost on the disk before anything was copied.
    private var lostRows: [PageRow] {
        func more(_ l: Lost) -> String { l.names.count > l.names.first.count ? "……另有 \(l.names.count - l.names.first.count) 个" : "" }
        // (those that were broken on the disk already are told of together)
        let short = ["lost_part": "坏了一段", "lost_maybe": "可能坏了一段", "lost_all": "没了内容", "lost_other": "换成了别的文件的内容"]
        let broken = state.lost.filter { short[$0.kind] != nil }
        var r: [PageRow] = []
        if broken.count > 1 {
            r.append(PageRow(id: "lost", icon: "bolt", tone: .warning, title: "\(counted(broken.reduce(0) { $0 + $1.names.count })) 个在盘上就坏了", detail: broken.map { "\(counted($0.names.count)) 个\(short[$0.kind]!)" }.joined(separator: "，"), inside: {
                AnyView(VStack(alignment: .leading, spacing: 8) {
                    ForEach(broken, id: \.kind) { l in
                        VStack(alignment: .leading, spacing: 3) {
                            Text(l.text).fontWeight(.semibold).foregroundStyle(DG.ink)
                            ForEach(Array(l.names.first.enumerated()), id: \.offset) { _, n in Text(n).textSelection(.enabled).fixedSize(horizontal: false, vertical: true) }
                            if !more(l).isEmpty { Text(more(l)) }
                        }
                    }
                }
                .font(.system(size: 12)).foregroundStyle(DG.ink2))
            }))
        }
        return r + state.lost.filter { l in broken.count < 2 || !broken.contains(l) }.map { l in PageRow(id: l.kind, icon: "bolt", tone: .warning, title: l.text, names: l.names.first.map { $0 }, more: more(l)) }
    }

    // MARK: - 换格式

    private var format: DiskSheet {
        if state.check.isActive && state.isLastLook {
            var s = checking
            if state.check.state != .waitingForPassword { s = DiskSheet(key: "look", title: "正在再看一眼", text: "盘上变过没有，拷贝还全不全。只是在读。", disk: s.disk, words: s.words, value: s.value, buttons: s.buttons) }
            return s
        }
        if state.isSafe || formatAnyway { return howToFormat }
        if state.allSaved { return lastLook }
        return open
    }

    private func blank(_ light: DiskPicture.Light) -> DiskPicture {
        var d = state.picture
        d.light = state.isHere ? light : .off
        return d
    }

    /// What speaks against formatting it.
    private var open: DiskSheet {
        let p = state.openPoints
        var s = DiskSheet(key: "open", title: "先别抹掉", text: "还有 \(p.count) 件事没弄完。", disk: blank(.warn), words: "\(name)还不能抹掉")
        s.rows = p.map { p in row(p, p.step.map { n in [StepButton(title: n == 1 ? "去体检" : "去看看") { state.step = n }] } ?? []) }
        if state.mayNeedHelp { s.rows.append(.note("lifepreserver", "再试还是这样？先找做数据恢复的人看看")) }
        s.facts = [Fact(icon: "hand.raised", text: "也别再往里存东西")]
        s.buttons = [StepButton(title: "还是要看怎么换") { formatAnyway = true }]
        return s
    }

    private var lastLook: DiskSheet {
        var s = DiskSheet(key: "look", title: "抹掉之前，再看一眼", text: "盘上变过没有，拷贝还全不全。看完没变，就能换格式。", disk: blank(.warn), words: "\(name)，抹掉之前再看一眼")
        if state.isLooking {
            s.disk.light = .off
            guard let c = state.counting, let j = state.basis else { s.title = "正在比对…"; s.text = ""; return s }
            let share = c.all > 0 ? Double(c.done) / Double(c.all) : 0
            var (a, b) = pair(j.target, done: j.doneBytes, share: 0, works: false)
            a.lit = 0
            b.light = .busy
            b.note = "正在清点"
            b.hasSweep = true
            b.lit = share
            s = DiskSheet(key: "look", title: "正在再看一眼", text: "盘看完了。拷贝里的文件齐不齐：\(counted(c.done)) / \(counted(c.all)) 个。", disk: a, target: b, words: "正在清点“\(j.target.name)”里的文件", value: "\(Int(share * 100))%")
            s.buttons = [StepButton(title: "停下") { state.stopLook() }]
            return s
        }
        switch state.lookNote {
        case .failed(let m)?: s.rows.append(PageRow(id: "failed", icon: "xmark.octagon", tone: .warning, title: "没看成", advice: m))
        case let n?: s.rows.append(.note(n.icon, n.text, .warning))
        case nil: break
        }
        if !state.isHere { s.rows.append(.note("externaldrive.badge.xmark", "接上这块盘，再看一眼", .warning)) }
        s.facts = checkFacts
        s.buttons = [StepButton(title: "先看怎么换") { formatAnyway = true },
                     StepButton(title: "再看一眼", main: true, enabled: state.isHere && state.silent == nil) { state.startCheck(asLastLook: true) }]
        return s
    }

    private var howToFormat: DiskSheet {
        let isMac = state.formatFor == .mac, n = state.parts
        var s = DiskSheet(key: "format", title: "这块盘以后接哪些电脑？", text: "选一个，看看它会变成什么样。抹掉这一步，由你自己在“磁盘工具”里做。", disk: blank(.off), words: "\(name)抹掉以后", extra: .format)
        s.disk.cells = DiskPicture.cells(free: 1.1)
        s.disk.line = nil
        if let f = state.formatFor {
            s.disk.light = .ok
            s.disk.note = f == .mac || n == 1 ? "一整块，不会再写错" : "分成\(Self.few(n))块，不会再写错"
            s.disk.parts = (0 ..< (isMac ? 1 : n)).map { _ in .init(title: isMac ? "APFS" : "exFAT", size: sized(v.totalBytes / UInt64(isMac ? 1 : n))) }
            s.words = isMac ? "\(name)会变成一整块 APFS" : n == 1 ? "\(name)会变成一整块 exFAT" : "\(name)会分成\(Self.few(n))块 exFAT，每块 \(sized(v.totalBytes / UInt64(n)))"
        }
        // (whoever looks at this before everything is saved has to know that)
        if !state.isSafe {
            let what = state.allSaved ? "抹掉之前，还要再看一眼" : "现在抹掉会丢东西：还有 \(state.openPoints.count) 件事没弄完"
            s.rows.append(PageRow(id: "early", icon: "hand.raised", tone: .warning, title: what, buttons: [StepButton(title: "回去") { formatAnyway = false }]))
        }
        if state.formatFor != nil { s.rows += which }
        if state.isSafe { s.rows += lostRows }
        if state.isSafe, let t = state.lookedAt {
            s.facts = [Fact(icon: "checkmark.circle", text: "\(Self.time.string(from: Date(timeIntervalSinceNow: t - uptime()))) 看过，没变"), Fact(icon: "hand.raised", text: "别再往里存东西")]
        }
        if state.isSafe { s.buttons = [StepButton(title: "再看一眼") { state.startCheck(asLastLook: true) }] }
        if state.formatFor != nil {
            s.buttons.append(StepButton(title: "打开磁盘工具", main: state.isSafe) { NSWorkspace.shared.open(URL(fileURLWithPath: "/System/Applications/Utilities/Disk Utility.app")) })
        }
        return s
    }

    static func few(_ n: Int) -> String { n < 10 ? ["零", "一", "两", "三", "四", "五", "六", "七", "八", "九"][n] : "\(n)" }

    /// What must not be mixed up, or forgotten, when the disk is erased.
    var which: [PageRow] {
        let copy = state.basis?.target, spare = state.others.filter { $0.uuid == nil || $0.uuid != copy?.uuid }
        var c: [PageRow] = []
        // (with two of the same name, “先拔掉“X”” could be taken for this very one)
        func isNamesake(_ n: String) -> Bool { n == v.name || n == state.nameOnDisk }
        func names(_ l: [MountedVolume]) -> String { l.prefix(3).map { (isNamesake($0.name) ? "另一块" : "") + "“\($0.name)”" }.joined(separator: "、") + (l.count > 3 ? " 等" : "") }
        if state.isHere {
            let isBesideCopy = copy.map { t in state.others.contains { $0.uuid != nil && $0.uuid == t.uuid } } ?? false
            c.append(PageRow(id: "this", icon: "externaldrive", title: "认准这一块：“\(state.nameOnDisk)”", detail: "\(sized(v.totalBytes))，设备 \((v.device as NSString).lastPathComponent)"
                                + (isBesideCopy ? "。别选成放拷贝的\(isNamesake(copy!.name) ? "那一块，它也叫" : "")“\(copy!.name)”" : "") + (spare.isEmpty ? "" : "。先拔掉\(names(spare))")))
        } else if !spare.isEmpty { c.append(PageRow(id: "spare", icon: "cable.connector", title: "先拔掉别的外接盘", detail: names(spare))) }
        if !state.beside.isEmpty { c.append(PageRow(id: "beside", icon: "exclamationmark.triangle", tone: .warning, title: "\(names(state.beside))也会一起抹掉", detail: "在同一块硬盘上")) }
        return c
    }

    private static let time: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "zh_CN")
        f.dateFormat = "H:mm"
        return f
    }()

    // MARK: - a disk that is fine

    private var fine: DiskSheet {
        guard v.fsType == "exfat" else {
            return DiskSheet(key: "fine", title: "这块盘不受影响", text: "它不是 exFAT，不会出这个毛病。", disk: state.picture, words: "\(sized(v.totalBytes)) 的盘，不是 exFAT")
        }
        // (whether nothing else is wrong with it, only a check can tell)
        var s = DiskSheet(key: "fine", title: state.report == nil ? "这块盘不受影响" : "这块盘没问题", text: v.totalBytes < 12_000_000_000_000 ? "它离 17.59 TB 那条线还远，照常用。" : "它没到 17.59 TB 那条线，照常用。", disk: state.picture, words: "\(sized(v.totalBytes)) 的盘，离 17.59 TB 还远", isFar: true)
        s.rows = checkNotes
        if let r = state.report {
            s.text = "体检过了，都好。" + s.text
            s.rows += r.findings.main
        }
        s.facts = checkFacts
        s.buttons = [StepButton(title: state.report == nil ? "体检一下" : "再体检一次", enabled: state.isHere) { state.startCheck() }]
        return s
    }
}

extension VolumeState {
    /// Into how many parts the disk has to be divided for Windows: each of them stays below the line.
    var parts: Int { Int(volume.totalBytes / sixteenTiB) + 1 }
}
