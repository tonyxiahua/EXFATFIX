import SwiftUI
import AppKit
import ExFATCore

// The page 「修视频」: one video on it, from the moment it is chosen to the moment it can be played again.  What is found decides what
// comes next: one that is whole, or cut but still plays, needs no repair; one without its list of contents gets a new one, made
// by the spare one inside it, or by another video of the same camera.

/// What is on the page just now.
private struct VideoSheet {
    var key: String
    var title: String
    var text = ""
    var link: PageLink?
    var film: Film?
    /// What to do with the field that the film lies in; "": nothing.
    var drop = ""
    var rows: [PageRow] = []
    var facts: [Fact] = []
    var buttons: [StepButton] = []
}

struct VideoRepairView: View {
    @ObservedObject var state: VideoRepairState
    /// The cameras that were tried.
    @State private var showsCameras = DevHarness.openMore

    var body: some View {
        let s = sheet
        Page(key: s.key, title: s.title, text: s.text, link: s.link) {
            if let f = s.film {
                DropZone(text: s.drop, takes: !state.isBusy, drop: { state.take($0) }) { FilmStrip(film: f) }
            }
        } under: { RowList(s.rows) } foot: { PageFoot(buttons: s.buttons) { Facts(s.facts) } }
        // (the folder to write to may have been made writable, or its disk plugged in again, in the meantime)
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.didBecomeActiveNotification)) { _ in state.lookAtDestinationAgain() }
        .onReceive(NSWorkspace.shared.notificationCenter.publisher(for: NSWorkspace.didMountNotification)) { _ in state.lookAtDestinationAgain() }
    }

    private var sheet: VideoSheet {
        if state.step == 0, let j = state.checkJob { return checking(j) }
        if let j = state.repairJob { return j.isActive ? repairing(j) : repaired(j) }
        guard let b = state.broken else { return start }
        if state.brokenProbing || state.brokenKind == nil {
            return VideoSheet(key: "looking", title: "正在看这个视频…", text: b.lastPathComponent, film: Film(lit: 0.25, words: "正在看这个视频"), buttons: [other])
        }
        switch state.brokenKind! {
        case .noIndex: return lost
        case .empty:
            return VideoSheet(key: "empty", title: "这个文件是空的，修不了", text: "\(b.lastPathComponent) 是 0 字节，里面什么都没有。", film: Film(missing: [0 ... 1], words: "空文件"), buttons: [other])
        case .unreadable(let m): return VideoSheet(key: "unreadable", title: "这个修不了", text: m, film: Film(lit: 0, words: "打不开"), rows: [video(nil)], buttons: [other])
        case .complete(let i):
            return VideoSheet(key: "whole", title: "这个视频是好的", text: "打得开，没有断，不用修。想知道画面坏没坏，可以从头到尾逐帧查一遍。",
                              film: Film(index: .whole, to: i.length.map(clipTime) ?? "", words: "完整的视频"), rows: [video(i)], buttons: [other, frames])
        case .cutWithIndex(let i):
            let all = i.length ?? 0, good = i.insideUntil ?? 0, q = all > 0 ? min(good / all, 1) : 1
            return VideoSheet(key: "cut", title: "能打开，后面缺了一段", text: "前 \(clipTime(good)) 能播。缺的那段不在文件里，修不回来。",
                              film: Film(index: .whole, missing: [q ... 1], from: "播到 \(clipTime(good))", at: q, to: "原来 \(clipTime(all))", words: "能播到 \(clipTime(good))，原来有 \(clipTime(all))"),
                              rows: [video(i)], buttons: [other, frames])
        }
    }

    private var other: StepButton { StepButton(title: "换一个视频…", enabled: !state.isBusy) { state.chooseBroken() } }
    private var frames: StepButton { StepButton(title: "逐帧查一遍", main: true, enabled: !state.isBusy) { if let b = state.broken { state.step = 0; state.startCheck(b) } } }

    // MARK: before

    private var start: VideoSheet {
        var s = VideoSheet(key: "start", title: "修打不开的视频", text: "拍到一半断电、拷到一半拔线，画面往往还在，只是少了最后那张“目录”。",
                           link: PageLink(title: showsCameras ? "收起" : "哪些相机能修") { showsCameras.toggle() }, film: Film(words: "一段视频，缺了最后的目录"), drop: "把打不开的视频拖到这里")
        if showsCameras {
            s.rows = [PageRow(id: "good", icon: "checkmark.circle", tone: .success, title: "能修好", detail: "Sony、DJI，iPhone 和 Atomos Ninja 的 ProRes"),
                      PageRow(id: "less", icon: "circle.lefthalf.filled", tone: .warning, title: "会少最后几秒", detail: "iPhone 的普通视频"),
                      PageRow(id: "hardly", icon: "circle.dotted", tone: .warning, title: "多半修不出来", detail: "Atomos Ninja 的 H.265"),
                      PageRow(id: "none", icon: "minus.circle", title: "一般不用修", detail: "Canon：断了也打得开")]
        }
        if let m = VideoTools.missing { s.rows.append(.note("xmark.octagon", m, .warning)) }
        s.facts = [Fact(icon: "lock", text: "原视频不动，另存一份")]
        s.buttons = [StepButton(title: "选视频…", main: true, enabled: !state.isBusy) { state.chooseBroken() }]
        return s
    }

    /// The video with what is known of it.
    private func video(_ i: FCInfo?) -> PageRow {
        var d: [String] = []
        if let v = i?.video {
            d.append(codecName(v.codec))
            if let w = v.width, let h = v.height, w > 0 { d.append("\(w) × \(h)") }
            if let f = v.fps, f > 0 { d.append("\(fpsText(f)) 帧/秒") }
        } else if let h = state.look?.head {
            d.append(h.camera ?? (h.kind == .dji ? "DJI" : "ProRes"))
            d.append("\(h.width) × \(h.height)")
            if let r = h.rate { d.append("\(fpsText(r)) 帧/秒") }
        }
        if i != nil, i?.audio == nil { d.append("没有声音") }
        d.append(sized(state.brokenSize))
        return PageRow(id: "video", icon: "film", title: state.broken?.lastPathComponent ?? "", detail: d.joined(separator: " · "), help: state.broken?.path ?? "")
    }

    /// The reference can be used (a warning about it does not stop the repair).
    private var isReady: Bool { !state.needsReference || state.reference != nil && !state.referenceProbing && state.referenceProblem == nil && state.referenceInfo != nil }

    /// It can be repaired.
    private var lost: VideoSheet {
        let spare = !state.needsReference, seeks = state.referenceSearching || state.referenceProbing
        var s = VideoSheet(key: isReady ? "ready" : seeks ? "seeking" : "reference", title: "画面还在，可以修", film: Film(hasSpare: spare, words: spare ? "缺了最后的目录，里面有一张备用的" : "缺了最后的目录"))
        var mine = video(nil)
        mine.buttons = [StepButton(title: "换一个…") { state.chooseBroken() }]
        s.rows = [mine]
        s.facts = [Fact(icon: "lock", text: "原视频不动，另存一份")]
        if isReady {
            s.text = spare ? "里面还有一张备用的“目录”，照它修。" : "照另一段好的视频，给它写一张新“目录”。"
            if state.onlySpareIndexHelps { s.title = "这种视频多半修不出来"; s.text = "可以试一次。" }
            if !spare, let r = state.reference {
                s.rows.append(PageRow(id: "reference", icon: "rectangle.on.rectangle", title: "参照 \(r.lastPathComponent)", detail: state.referenceFound ? "自动找好的" : state.referenceInfo?.summary ?? "",
                                      buttons: [StepButton(title: "换一个…") { state.chooseReference() }], help: r.path))
            }
            if let w = state.pairWarning { s.rows.append(.note("exclamationmark.triangle", w, .warning)) }
            let d = state.destination, errors = (state.destinationCheck?.errors ?? []) + [state.cardWarning].compactMap { $0 }
            s.rows.append(PageRow(id: "folder", icon: "folder", tone: errors.isEmpty ? .neutral : .warning, title: d.map { "存到“\($0.lastPathComponent)”" } ?? "还没选存到哪",
                                  detail: d == nil ? "" : state.outputName, advice: errors.joined(separator: "\n"),
                                  buttons: [StepButton(title: d == nil ? "选一个…" : "换一个…") { state.chooseDestination() }], help: d?.path ?? ""))
            if let n = state.brokenReadNote { s.rows.append(.note("tortoise", n)) }
            if let m = VideoTools.missing { s.rows.append(.note("xmark.octagon", m, .warning)) }
            s.buttons = [StepButton(title: "返回") { state.clearRepair() }, StepButton(title: "开始修", main: true, enabled: state.canStart) { state.startRepair() }]
            return s
        }
        if seeks && (state.referenceSearching || state.referenceFound) {
            s.title = "正在旁边找一段好的…"
            s.text = "同一台相机拍的好视频，可以当样子。"
            s.buttons = [StepButton(title: "返回") { state.clearRepair() }, StepButton(title: "自己选…") { state.chooseReference() }]
            return s
        }
        s.title = seeks ? "正在看这段视频…" : "再给一段好的，照它修"
        s.text = "同一台机器、同样设置拍的，能正常播放。照它的样子，写一张新“目录”。"
        if !seeks, state.repairWay == .rebuild, let h = state.look?.head {
            let depth = h.hevc == false ? h.bits.map { "H.264 \($0) 位" } : nil
            s.rows.append(PageRow(id: "wanted", icon: "camera", title: "要这样的", detail: [h.camera ?? "同一台机器", "\(h.width) × \(h.height)", h.rate.map { "\(fpsText($0)) 帧/秒" }, depth].compactMap { $0 }.joined(separator: " · ")))
        }
        if let p = state.referenceProblem { s.rows.append(PageRow(id: "problem", icon: "xmark.octagon", tone: .warning, title: "\(state.reference?.lastPathComponent ?? "") 不能用", advice: p)) }
        s.buttons = [StepButton(title: "返回") { state.clearRepair() }, StepButton(title: "选好的视频…", main: true, enabled: !seeks) { state.chooseReference() }]
        return s
    }

    // MARK: while it runs

    private func since(_ d: Date) -> Fact { Fact(icon: "clock", text: "已经 \(durationText(Date().timeIntervalSince(d)))") }
    private static let paced = PageRow.note("tortoise", "视频在 exFAT 盘上：读得慢一点，访达才不会卡住")

    private func repairing(_ j: VideoRepairJob) -> VideoSheet {
        guard case .running(let phase) = j.state else { return VideoSheet(key: "repairing", title: "正在停下…", text: j.broken.lastPathComponent, film: Film(lit: j.fraction ?? 0, words: "正在停下")) }
        let n = j.parts.number(of: phase) + 1, title: String
        switch phase {
        case .reference: title = j.reference == nil ? "正在读备用的目录" : "正在看那段好的"
        case .finding: title = "正在认出画面"
        case .writing: title = "正在写新的一份"
        case .checking: title = "修好了，正在逐帧检查"
        }
        var s = VideoSheet(key: "repairing", title: title, text: "第 \(n) 段，一共 \(j.parts.names.count) 段。原视频不动。",
                           film: Film(index: phase == .checking ? .new : .lost, lit: j.fraction ?? 0.04, hasSweep: j.fraction != nil, words: title + (j.fraction.map { "，\(Int($0 * 100))%" } ?? "")))
        if phase == .checking, let t = j.checkedUntil { s.text = "已经查到 \(clipTime(t))。" }
        if j.paced { s.rows.append(Self.paced) }
        s.facts = [since(j.startedAt)]
        s.buttons = [StepButton(title: "停下") { j.stop() }]
        return s
    }

    // MARK: after

    private func log(_ lines: [String]) -> PageRow { PageRow(id: "log", icon: "text.alignleft", title: "技术细节", inside: { AnyView(LogBox(lines: lines)) }) }
    private static let untouched = PageRow.note("lock", "原视频没动")

    private func repaired(_ j: VideoRepairJob) -> VideoSheet {
        var s = VideoSheet(key: "repaired", title: "", text: "")
        let o = j.outcome, isThere = j.outputExists
        // what may help, if it did not come out right
        let again: StepButton? = o?.kind == .good ? nil : j.againHelps ? StepButton(title: "再修一次") { state.retry() }
            : state.otherWayHelps(j) ? StepButton(title: "换一种修法再试") { state.retryTheOtherWay() }
            : j.reference == nil && !isThere ? StepButton(title: "用一段好的视频再试") { state.retryWithoutSpareIndex() }
            : j.otherReferenceHelps ? StepButton(title: "换一段好的再试") { state.retryWithOtherReference() } : nil
        // the video is there, only nobody has looked at every frame of it
        var check: StepButton?
        switch j.state {
        case .finished: if let o { outcome(o, j, &s) }
        case .stopped:
            s.title = j.keptOutput ? "停下了，修出来的视频留着" : "停下了"
            s.text = j.keptOutput ? "\(j.output.lastPathComponent) 已经写好，只是没查完。" : j.trashedTemp ? "没写完的放进了废纸篓，原视频没动。" : "什么都没写，原视频没动。"
            s.film = Film(index: j.keptOutput ? .new : .lost, words: s.title)
            // (what the repair itself said is missing is known without the check)
            if let o = j.uncheckedOutcome { s.rows += Self.missing(o) }
        case .failed(let m):
            let hasWay = state.otherWayWorks(j)
            s.title = hasWay ? "这种修法没认出画面" : isThere ? "修出来了，没检查完" : "没修出来"
            s.text = hasWay ? "换一种，认得出来。" : m
            s.film = isThere ? Film(index: .new, words: s.title) : Film(words: "没修出来")
            s.rows.append(Self.untouched)
            if j.trashedTemp { s.rows.append(.note("trash", "没写好的文件放进了废纸篓")) }
            if isThere, again == nil { check = StepButton(title: "逐帧查一遍", enabled: !state.isBusy) { state.step = 0; state.startCheck(j.output) } }
        default: break
        }
        if !j.log.isEmpty || j.done?.messages.isEmpty == false { s.rows.append(log(j.log + (j.done?.messages ?? []))) }
        s.buttons = [StepButton(title: "修另一个") { state.clearRepair() }]
        if isThere {
            s.buttons.append(StepButton(title: "在访达中显示") { revealInFinder(j.output.path) })
            if let a = again ?? check { s.buttons.append(a) }
            s.buttons.append(StepButton(title: "打开看看", main: true) { NSWorkspace.shared.open(j.output) })
        } else if let a = again { s.buttons.append(StepButton(title: a.title, main: true, run: a.run)) }
        return s
    }

    private func outcome(_ o: RepairOutcome, _ j: VideoRepairJob, _ s: inout VideoSheet) {
        let len = o.seconds ?? 0, whole = max(o.estimate ?? len, len), n = "\(counted(Int(o.frames))) 帧"
        func film(_ all: Double, _ holes: [ClosedRange<Double>], error: Double? = nil) -> Film {
            func at(_ t: Double) -> Double { all > 0 ? min(max(t / all, 0), 1) : 0 }
            var f = Film(index: .new, missing: holes.map { at($0.lowerBound) ... at($0.upperBound) }, marks: error.map { [at(o.place($0))] } ?? [], to: clipTime(all))
            if holes.isEmpty, all - len > 0.5 { f.missing = [at(len) ... 1]; f.from = "修出 \(clipTime(len))"; f.at = at(len); f.to = "估计 \(clipTime(all))" }
            f.words = "修出 \(clipTime(len))" + (all - len > 0.5 ? "，估计有 \(clipTime(all))" : "") + (error.map { "，第一处错误在 \(clipTime($0))" } ?? "")
            return f
        }
        switch o.kind {
        case _ where o.hardlyAnything:
            s.title = "几乎没修出来"
            s.text = "只有 \(n)，估计该有 \(clipTime(whole))。"
            s.film = film(whole, [])
        case .good:
            s.title = "修好了"
            s.text = "\(clipTime(len))，\(n)，逐帧检查过，没有错误。"
            s.film = film(len + (o.unknown ?? 0), o.holes)
        case .partial where o.onlySoundMissing:
            s.title = o.otherSound ? "只修了画面，没有声音" : o.noSound ? "画面修好了，声音没认出来" : o.soundOff != nil ? "画面修好了，声音可能对不上"
                : o.soundGaps == 0 && o.blankSound > 0 ? "画面修好了，声音有空的地方" : "修好了，有几小处缺了一点"
            s.text = "\(clipTime(len))，\(n)。"
            s.film = film(len, [])
        case .partial:
            s.title = "修出来一部分"
            s.text = "修出 \(clipTime(len))，\(n)，这段能正常播放。"
            s.film = film(whole, o.holes)
        case .withErrors:
            s.title = "修出来了，有几处不对"
            s.text = "\(clipTime(len))，\(n)。第一处在 \(clipTime(o.firstErrorAt ?? 0))，那里可能花屏、卡顿或没声音，别的能用。"
            s.film = film(o.whole, o.holes, error: o.firstErrorAt ?? 0)
            if o.errors > 0 { s.rows.append(PageRow(id: "errors", icon: "exclamationmark.bubble", tone: .warning, title: "检查程序报了 \(counted(Int(o.errors))) 条错误")) }
        }
        s.rows += Self.missing(o)
        // (no other reference gets more out of it, so none is offered: say why)
        if j.onlySpareIndexHelps, o.kind != .good || o.hardlyAnything {
            s.rows.append(.note("info.circle", "iPhone 自带相机录的普通视频，没有备用的目录就修不出来，换一段好的也一样"))
        }
        s.facts = [Fact(icon: "doc.badge.plus", text: j.output.lastPathComponent)]
    }

    /// What is not in the repaired video, and what may help.
    private static func missing(_ o: RepairOutcome) -> [PageRow] {
        var r: [PageRow] = []
        func add(_ icon: String, _ title: String, _ detail: String) { r.append(PageRow(id: title, icon: icon, tone: .warning, title: title, detail: detail)) }
        let copyAgain = "原盘还在，就重新拷一次再修"
        if let t = o.unknown {
            if o.emptyEnd { add("square.dashed", "后面约 \(clipTime(t))是空的", "没有画面可修；" + copyAgain) } else if o.others > 0 {
                // (what follows is another recording: no other reference finds more of this one there)
                add("scissors", "后面约 \(clipTime(t))不是它的", "原视频先别删")
            } else if o.bySpareIndex {
                add("scissors", "少了最后约 \(clipTime(t))", (o.emptyPart.map { "其中约 \(clipTime($0))是空的，" + copyAgain + "；别的" } ?? "") + "那时还没写进备用的目录，找不回来")
            } else if o.kind == .good {
                add("scissors", "最后约 \(clipTime(t))没认出来", "原视频先别删")
            } else {
                add("scissors", "后面约 \(clipTime(t))没认出来", (o.emptyPart.map { "其中约 \(clipTime($0))是空的；" } ?? "") + "换一段好的再试，也许多修出一些；原视频先别删")
            }
        }
        if let t = o.blank { add("square.dashed", "中间约 \(clipTime(t))是空的", "没有画面可修；" + copyAgain) }
        let hurt = [o.start.map { "开头约 \(clipTime($0))" }, o.gap.map { "中间约 \(clipTime($0))" }].compactMap { $0 }
        if !hurt.isEmpty { add("bolt", hurt.joined(separator: "、") + "坏了", "画面直接跳到后面好的地方；" + copyAgain + (o.unsure ? "。后面接着的也可能是另一段视频" : "")) }
        if o.others > 0 {
            if o.tookLongest { add("rectangle.stack", "文件里不止一段视频", "开头坏了，分不出哪段是它自己的：修出来的是最长的那一段，别的没有放进来") } else {
                add("rectangle.stack", "后面接着的是盘上另一段视频", "没有放进来。这个文件里有两段不同的视频，修出来的是从头开始的那一段")
            }
        }
        if o.badPictures > 0 { add("photo", "有 \(counted(o.badPictures)) 帧画面是坏的", "那里会花屏；" + copyAgain) }
        if o.notCompared { add("questionmark.circle", "没法核对那段好的", "这段的开头坏了，看不出它是怎么拍的：画面的大小、快慢、方向要是不对，换一段设置完全一样的再试") }
        if o.otherSound {
            add("speaker.slash", "那段好的声音格式不一样，或者没有声音",
                "所以只修了画面" + (o.fromPhone ? "，中间要是少了一两帧也不一定看得出来：换一段用同一个 App、同样设置拍的" : "：换一段同样设置、有声音的") + "再试")
        } else if o.noSound, !o.hardlyAnything {
            add("speaker.slash", "声音没认出来，或者只认出一点", "换一段好的再试" + (o.unknown == nil ? "；原视频先别删" : ""))
        } else if o.soundGaps > 0 { add("speaker.slash", "有 \(o.soundGaps) 小处认不出来", "少了一两帧画面，或者一小段声音") }
        if o.blankSound > 0 {
            let many = o.blankSound > 1, long = o.blankSoundSeconds < 0.05 ? "不到 0.1 秒" : "约 \(clipTime(o.blankSoundSeconds))"
            add("speaker.slash", many ? "声音有 \(o.blankSound) 处是空的" : "声音有一处是空的",
                (o.blankSoundAt.map { (many ? "第一处在 " : "在 ") + clipTime($0) + "，" } ?? "") + (many ? "一共" : "") + long + "，那里听不到声音；" + copyAgain)
        }
        if let d = o.soundOff, !o.otherSound, !o.noSound { add("waveform", "声音比画面\(d > 0 ? "长" : "短") \(clipTime(abs(d)))", "对不上，声音和画面可能不同步；原视频先别删") }
        // (not faults of the repair: said so that nobody takes the quiet end or the frozen picture for one)
        if let t = o.silentEnd, !o.noSound {
            r.append(PageRow(id: "quiet", icon: "speaker.slash", title: "最后约 \(clipTime(t))没有声音", detail: "断的时候这一小段的声音还没写完，不是修坏的"))
        }
        if let p = o.stills.first {
            r.append(PageRow(id: "stills", icon: "pause.circle", title: o.stills.count > 1 ? "有 \(o.stills.count) 处画面停过" : "\(clipTime(p.at))处画面停了 \(clipTime(p.seconds))",
                             detail: "录的时候停顿过，声音照常，不是修坏的"))
        }
        return r
    }

    // MARK: looking at every frame of one video

    private func checking(_ j: VideoCheckJob) -> VideoSheet {
        var s = VideoSheet(key: "frames", title: "", rows: [], buttons: [])
        let name = j.file.lastPathComponent
        func film(_ all: Double, until t: Double, error: Double? = nil) -> Film {
            func at(_ x: Double) -> Double { all > 0 ? min(max(x / all, 0), 1) : 0 }
            var f = Film(index: .whole, marks: error.map { [at($0)] } ?? [], to: clipTime(all))
            if all - t > 0.5 { f.missing = [at(t) ... 1]; f.from = "播到 \(clipTime(t))"; f.at = at(t); f.to = "原来 \(clipTime(all))" }
            return f
        }
        if j.isActive {
            s.title = j.state == .stopping ? "正在停下…" : "正在逐帧检查"
            s.text = j.checkedUntil.map { "\(name)：查到 \(clipTime($0))" + (j.info?.length.map { "，一共 \(clipTime($0))" } ?? "") + "。" } ?? name
            s.film = Film(index: .whole, lit: j.fraction ?? 0.04, hasSweep: j.fraction != nil, words: s.title + (j.fraction.map { "，\(Int($0 * 100))%" } ?? ""))
            if j.paced { s.rows.append(Self.paced) }
            s.facts = [Fact(icon: "lock", text: "只读，不改它"), since(j.startedAt)]
            s.buttons = [StepButton(title: "停下", enabled: j.state == .running) { j.stop() }]
            return s
        }
        var isMissingIndex = false
        switch j.state {
        case .finished:
            guard let v = j.verdict else { break }
            let t = v.seconds ?? 0, all = max(v.indexSeconds ?? t, t)
            switch v.kind {
            case .good:
                s.title = "能从头播到尾，没有错误"
                s.text = "\(name)：\(clipTime(t))" + (v.frames > 0 ? "，\(counted(Int(v.frames))) 帧。" : "。")
                s.film = film(t, until: t)
            case .cut:
                s.title = "后面缺了一段"
                s.text = "\(name)：前 \(clipTime(t)) 能正常用，原来有 \(clipTime(all))。"
                s.film = film(all, until: t)
            case .errors:
                let e = v.firstErrorAt ?? 0
                s.title = "有几处不对"
                s.text = "\(name)：第一处在 \(clipTime(e))。那里可能花屏、卡顿或没声音，打开视频跳到那里看看。"
                s.film = film(max(t, e), until: max(t, e), error: e)
                s.rows.append(PageRow(id: "errors", icon: "exclamationmark.bubble", tone: .warning, title: "检查程序报了 \(counted(Int(v.errors))) 条错误"))
            case .noIndex:
                isMissingIndex = true
                s.title = "打不开，少了“目录”"
                s.text = "\(name)：多半是中途断了，可以试着修。"
                s.film = Film(words: "缺了最后的目录")
            case .cannotOpen:
                s.title = "打不开"
                s.text = "\(name)：认不出这个视频，或者坏得太厉害。"
                s.film = Film(lit: 0, words: "打不开")
            case .nothingChecked:
                s.title = "里面没有能查的画面或声音"
                s.text = name
            case .unreadable:
                s.title = "没查完，读不下去了"
                s.text = "不一定是视频坏了：它所在的盘断开了，或者盘上有一段读不出来。接好线，再查一次。"
                s.film = Film(index: .whole, lit: all > 0 ? t / all : 0, words: "查到 \(clipTime(t))")
            }
            if v.skipped > 0 { s.rows.append(.note("questionmark.circle", "有 \(v.skipped) 路画面或声音这里不认识，没有查")) }
        case .stopped:
            let t = j.done?.decodedUntil ?? 0, all = max(j.info?.length ?? t, t), e = j.done?.firstErrorAt
            s.title = "停下了"
            s.text = "\(name)：查到 \(clipTime(t))。" + (e.map { "第一处不对在 \(clipTime($0))。" } ?? "到这里没有错误。")
            s.film = Film(index: .whole, lit: all > 0 ? t / all : 0, marks: e.map { [all > 0 ? $0 / all : 0] } ?? [], words: "查到 \(clipTime(t))")
        case .failed(let m):
            s.title = "没查成"
            s.text = m
        default: break
        }
        if let m = j.done?.messages, !m.isEmpty { s.rows.append(log(m)) }
        s.buttons = [StepButton(title: "返回") { state.step = nil }, StepButton(title: "在访达中显示") { revealInFinder(j.file.path) }]
        s.buttons.append(isMissingIndex ? StepButton(title: "修这个视频", main: true, enabled: state.repairJob?.isActive != true) { state.step = nil; state.setBroken(j.file) }
                         : StepButton(title: "查另一个…") { state.chooseAndCheck() })
        return s
    }
}

/// The last lines a helper printed, for whoever wants the details.
struct LogBox: View {
    let lines: [String]

    var body: some View {
        ScrollView {
            Text(lines.isEmpty ? "（没有输出）" : lines.suffix(200).joined(separator: "\n"))
                .font(.system(size: 11, design: .monospaced)).foregroundStyle(DG.ink2).textSelection(.enabled)
                .frame(maxWidth: .infinity, alignment: .leading).padding(12)
        }
        .frame(maxHeight: 180)
        .background(RoundedRectangle(cornerRadius: 10, style: .continuous).fill(DG.wash))
    }
}
