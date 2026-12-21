import SwiftUI
import AppKit
import ExFATCore

/// What a person sees on a disk's page and can press there: taken from what the app's own page is made of (version 1.4).
@MainActor enum Seen {
    static let hasLook = true
    /// (What the tests do to a disk is done at once, not some time later.)
    static func setUp() { VolumeState.settles = 0 }
    /// How long after something was written to a disk a look at it counts, in seconds.
    static func settles(after t: TimeInterval) { VolumeState.settles = t }
    static func find(_ name: String) -> VolumeState? {
        let d = AppModel.shared.disks.filter { $0.volume.mountPoint == mountPoint(name) }
        return d.first { $0.isHere } ?? d.first
    }
    static func item(_ s: VolumeState) -> SidebarItem { .volume(s.id) }
    static func isHere(_ s: VolumeState) -> Bool { s.isHere }

    /// The app looks for the copies, and compares, in the background: a person would see that it is at it.
    static func ready(_ s: VolumeState) {
        let end = Date().addingTimeInterval(20)
        func looks(_ job: Whereabouts??, _ isActive: Bool) -> Bool { job == .some(.none) && !isActive }
        while looks(s.copyJob.map { $0.found }, s.copyJob?.isActive ?? false) && Date() < end { wait(0.05) }
        while (s.isLooking || s.counting != nil) && !s.check.isActive && Date() < end { wait(0.05) }
        if s.isLooking && !s.check.isActive { expect("the last look comes to its end", false) }
    }
    static func green(_ s: VolumeState) -> Bool { ready(s); return s.isSafe }
    static func isGreenNow(_ s: VolumeState) -> Bool { s.isSafe }
    static func points(_ s: VolumeState) -> [String] { ready(s); return s.openPoints.map { $0.text } }
    static func asksToLook(_ s: VolumeState) -> Bool { ready(s); return s.allSaved && !s.isSafe && s.isHere && !s.check.isActive && s.silent == nil }
    static func startLook(_ s: VolumeState) {
        s.go(.format)
        ready(s)
        expect("the page has “再看一眼”", shown(s).buttons.contains { $0.title == "再看一眼" && $0.enabled }, "\(points(s)) \(text(s))")
        if let b = shown(s).buttons.first(where: { $0.title == "再看一眼" && $0.enabled }) { b.run() } else { s.startCheck(asLastLook: true) }
    }
    static func look(_ s: VolumeState) {
        startLook(s)
        waitFor("the last look") { s.check.isActive }
        ready(s)
        expect("what came of it shows right there", s.shown == 4, "step \(s.shown)")
    }
    static func lookNote(_ s: VolumeState) -> String { ready(s); return s.lookNote?.text ?? "" }
    static func setAside(_ s: VolumeState) -> Bool {
        let p = s.openPoints.filter { $0.advice != nil }
        p.forEach(s.settle)
        return !p.isEmpty
    }
    /// The page says what not to do.
    static func warns(_ s: VolumeState) -> Bool { ["往这块盘里存东西", "往原盘里存东西", "往里存东西"].contains { text(s).contains($0) } }

    // MARK: the page as a whole

    static func shown(_ s: VolumeState) -> DiskSheet { DiskPage(state: s).sheet }
    static func text(_ p: PageRow) -> String { ([p.title, p.detail] + p.names + [p.more, p.advice] + p.buttons.map { "[\($0.title)]" }).filter { !$0.isEmpty }.joined(separator: " · ") }
    /// Everything that is written on it.
    static func text(_ s: VolumeState) -> String {
        let p = shown(s)
        return ([p.title, p.text] + p.rows.map(text) + p.facts.map { $0.text } + p.buttons.map { "[\($0.title)\($0.enabled ? "" : " –")]" } + p.more.map { "…[\($0.title)\($0.enabled ? "" : " –")]" })
            .filter { !$0.isEmpty }.joined(separator: " | ")
    }
    /// Everything on it that can be pressed, also what is behind the “…” and beside the lines.
    static func offers(_ p: DiskSheet) -> [StepButton] { p.buttons + p.more + p.rows.flatMap { $0.buttons } }
    static func offers(_ s: VolumeState, _ part: String) -> Bool { offers(shown(s)).contains { $0.enabled && $0.title.contains(part) } }
    /// What has to hold on every page, whatever is on it.
    static func holds(_ s: VolumeState, _ what: String) {
        let p = shown(s), t = "“\(what)”: " + text(s)
        if p.title.isEmpty { expect("a page has a title", false, t) }
        if Set(p.rows.map { $0.id }).count != p.rows.count { expect("no line stands there twice", false, t + " \(p.rows.map { $0.id })") }
        let main = p.buttons.filter { $0.main }
        if main.count > 1 || main.count == 1 && !p.buttons.last!.main { expect("one main button, at the right", false, t) }
        if p.buttons.count > 3 { expect("not too many buttons", false, t) }
        if !s.isSafe && text(s).contains("可以清空") { expect("does not say that it can be erased", false, t) }
        // nothing is called missing that has been read out
        if p.key == "saved" && ["没拷到 ", "Mac 没显示", "下一段"].contains(where: { x in p.rows.contains { ($0.title + $0.advice).contains(x) } }) { expect("a finished page does not speak of gaps that are filled", false, t) }
        // what can be pressed has different names; and what is in the “…” is nowhere else
        let all = p.buttons + p.more
        if Set(all.map { $0.title }).count != all.count { expect("no button is there twice", false, t) }
        if p.more.contains(where: { $0.main }) { expect("the main button is not in the “…”", false, t) }
        // it is all there only if that is known, and nothing is left to look at
        if p.title.hasPrefix("都拷好了") || p.title.hasPrefix("能救的都拷好了") {
            if s.report?.isWhole != true || s.saving != .nothing || !s.toSettle.isEmpty || !s.copyDone || s.readOut == .needed { expect("does not say more than is known", false, t) }
        }
        if p.key == "saved" { for x in s.toSettle where !p.rows.contains(where: { $0.title == x.text }) { expect("says what is left to look at: " + x.text, false, t) } }
        // a copy that is over: it can be gone over again, and made somewhere else
        if s.stage == .save, !s.isBusy, s.isHere, s.copyJob != nil, !s.isWeighing, ["saved", "ended", "readNext", "readEnded"].contains(p.key) {
            let o = offers(p).filter { $0.enabled }.map { $0.title }, away = copyView(s)!.targetAway, isClosed = p.rows.contains { $0.id == "advice" }
            if !isClosed && !o.contains(where: { $0.hasPrefix("换个地方拷") || $0.hasPrefix("选个文件夹") || $0.hasPrefix("拷到别的盘") }) { expect("it can be copied somewhere else", false, t) }
            if !isClosed && !away && !o.contains(where: { $0.hasPrefix("再试") || $0.hasPrefix("再拷") || $0 == "全部重拷" || $0.hasPrefix("接着拷") || $0.hasPrefix("选个文件夹") }) { expect("it can be tried once more", false, t) }
        }
        // somebody who sees this page has something to do, or something to wait for, or is told what is in the way
        let busy = s.isBusy || s.isLooking, told = p.rows.contains { $0.tone == .warning || $0.tone == .danger }
        if !busy && !p.buttons.contains(where: { $0.enabled }) && !told && p.extra == .none { expect("a page leads on", false, t) }
        if s.isSafe && s.stage == .format && s.formatFor != nil && !p.buttons.contains(where: { $0.title == "打开磁盘工具" && $0.main }) { expect("a safe disk can be erased", false, t) }
    }

    // MARK: copy and read-out

    static func copyView(_ s: VolumeState) -> CopyStory? { s.copyJob.map { CopyStory(job: $0, state: s) } }
    static func readView(_ s: VolumeState) -> ReadOutStory? { s.extractJob.map { ReadOutStory(job: $0, state: s) } }
    static func copyHead(_ s: VolumeState) -> String {
        guard let v = copyView(s), !v.job.isActive else { return "" }
        return v.head.title + (v.failure.map { "：" + $0 } ?? "") + v.notes.map { " [" + $0.text + "]" }.joined()
    }
    static func readHead(_ s: VolumeState) -> String {
        guard let v = readView(s) else { return "" }
        if v.job.isActive { return "" }
        return v.head.title + (v.failure.map { "：" + $0 } ?? "") + v.notes.map { " [" + $0.text + "]" }.joined()
    }
    /// How much there is, as the page says it.
    static func amount(_ s: VolumeState, readOut: Bool = false) -> String { (readOut ? readView(s)?.sentence : copyView(s)?.sentence) ?? "" }
    /// When the copy and the read-out ended, if that was before the app was opened.
    static func days(_ s: VolumeState) -> [String] { ((copyView(s)?.day ?? []) + (readView(s)?.day ?? [])).map { $0.text } }
    static func copyButtons(_ s: VolumeState) -> [String] { copyView(s)?.buttons.map { $0.title } ?? (s.isHere ? ["开始拷"] : []) }
    static func readButtons(_ s: VolumeState) -> [String] { readView(s)?.buttons.map { $0.title } ?? [] }
    /// The button of the step to do now that stands out.
    static func mainButton(_ s: VolumeState) -> String? {
        let b = s.currentStep == 2 ? copyView(s)?.buttons : s.currentStep == 3 ? readView(s)?.buttons : nil
        expect("at most three buttons in a row", (b?.count ?? 0) <= 3, "\(b?.map { $0.title } ?? [])")
        return b?.first { $0.main && $0.enabled }?.title
    }
    static func canChooseFolder(_ s: VolumeState) -> Bool { copyView(s)?.canChooseFolder ?? s.isHere }
    /// The page of the step in which everything is brought off the disk.
    static func savePage(_ s: VolumeState) -> DiskSheet { ready(s); s.go(.save); return shown(s) }
    static func advice(_ s: VolumeState) -> String { (s.openPoints.compactMap { $0.advice } + [copyView(s)?.advice].compactMap { $0 }).joined(separator: " ") }
    static func listTitles(_ dir: String, _ tag: String) -> [String] { JobProblems(logDir: dir, tag: tag).groups.map { problemTitle($0.kind) } }
    /// These would open another program's window on the screen of whoever uses this Mac: a test never presses them.
    static let outside = ["打开系统设置", "在访达中显示", "打开磁盘工具"]
    static func press(_ button: String, _ s: VolumeState) -> Bool {
        guard !outside.contains(button) else { expect("a test stays away from “\(button)”", false); return false }
        // (the page that shows it, or the part of it that it belongs to)
        let all = offers(shown(s)) + (copyView(s)?.buttons ?? []) + (readView(s)?.buttons ?? [])
        guard let b = all.first(where: { $0.title == button && $0.enabled }) else { return false }
        b.run()
        return true
    }
    static func forgetGone(_ s: VolumeState) -> Bool {
        guard let v = copyView(s), let f = v.forgetGone, v.list.groups.contains(where: { JobProblems.goneKinds.contains($0.kind) }) else { return false }
        f()
        return waitFor("the copy without it") { s.copyJob!.isActive }
    }
    /// What the last step says, when it is green, of files that were damaged on the disk already.
    static func lostBefore(_ s: VolumeState) -> String { s.isSafe ? s.lostBefore.joined(separator: " ; ") : "" }
    /// Why the copy does not go on with its disk just now.
    static func hint(_ s: VolumeState) -> String { copyView(s)?.waiting.map { $0.text + ($0.hint.isEmpty ? "" : " [\($0.hint)]") } ?? "" }
    static func keyOf(_ r: CheckReport) -> String? { r.key }

    static func choice(_ s: VolumeState, _ folder: String) -> FolderChoice {
        let c = FolderChoice()
        c.choose(URL(fileURLWithPath: folder), source: s.volume, need: s.volume.usedBytes) { CopyJob.place(in: $0, source: $1) }
        waitFor("the look at the folder", 60) { c.answer == nil }
        return c
    }
    /// What the list of disks says of a folder.
    static func sheet(_ s: VolumeState, _ folder: String = R + "/target") -> (place: JobPlace, gone: Bool, says: String, errors: [String], warnings: [String]) {
        let a = choice(s, folder).answer!
        return (a.place, a.place.filesGone, FolderChoice.note(a.place, verb: "拷")?.text ?? "", a.check.errors,
                a.check.warnings + (a.check.short > 0 ? ["放不下全部：还差 \(sized(a.check.short))"] : []))
    }
    /// The next password dialog is answered like this ("yes": the right one; "no": the person presses Cancel).
    static func canAskForPassword(_ answer: String) -> Bool {
        let e = ProcessInfo.processInfo.environment
        try! answer.write(toFile: e["HOME"]! + "/answer.txt", atomically: true, encoding: .utf8)
        CLIRun.asker = e["ASK"]!
        return true
    }
    static func needsPassword(_ s: VolumeState) -> Bool { !FileManager.default.isReadableFile(atPath: s.volume.rawDevice) }

    // (the new pages scroll, and such a view cannot be drawn without a window: what is on them is printed instead)
    static func picture(_ s: VolumeState, _ file: String) {}
    static func pictureOfSheet(_ s: VolumeState, _ folder: String, _ file: String) { _ = choice(s, folder) }
    static func pictureOfReadSheet(_ s: VolumeState, _ folder: String, _ file: String) { _ = readPlace(s, folder) }
    static func readPlace(_ s: VolumeState, _ folder: String) -> JobPlace {
        ExtractJob.place(in: URL(fileURLWithPath: folder), source: s.volume, hidden: s.report?.hidden ?? [])
    }
    /// What the buttons for the lists open.
    static func copyList(_ s: VolumeState) -> JobProblems { copyView(s)?.list ?? JobProblems() }
    static func readList(_ s: VolumeState) -> JobProblems { readView(s)?.list ?? JobProblems() }
    /// What the button “是我删掉的” in the list is about: one group of it, and how many there are in it.
    static func askedAbout(_ s: VolumeState) -> [String] {
        copyList(s).groups.filter { copyView(s)?.forgetGone != nil && JobProblems.goneKinds.contains($0.kind) }.map { problemTitle($0.kind) + "×\($0.count)" }
    }
    /// The files that the green page names when it is asked which ones.
    static func lostNames(_ s: VolumeState) -> [String] { s.lost.flatMap { $0.names.first } }
    /// What has to be right when it is erased.
    static func guide(_ s: VolumeState) -> [String] { DiskPage(state: s).which.map(text) }
    /// Also on the green page.
    static func canLookAgain(_ s: VolumeState) -> Bool { asksToLook(s) || s.isSafe && s.lookedAt != nil }
    /// How long a look counts, in seconds; false: this version knows nothing of that.
    static func looksLast(_ t: TimeInterval) -> Bool { VolumeState.looksLast = t; return true }
    /// How often the copies are gone through while the page is green, in seconds; false: never.
    static func counts(every t: TimeInterval) -> Bool { VolumeState.countsEvery = t; return true }
    static func stopLook(_ s: VolumeState) { s.stopLook() }
    static func isCounting(_ s: VolumeState) -> Bool { s.counting != nil }
    /// Copies that the app has found by itself.
    static func strays(_ s: VolumeState) -> [String] { s.strays.map { $0.files } }

    static func pictureOfList(_ file: String) { print("   the list: " + AppModel.shared.disks.map { "\($0.volume.name) (\($0.status))" }.joined(separator: ", ")) }
    static func pictureOfList(_ s: VolumeState, _ file: String) {}
}

extension Seen {
    /// The person has looked at the point that says this.
    static func settle(_ s: VolumeState, _ part: String) -> Bool {
        let p = points(s).isEmpty ? nil : s.openPoints.first { $0.advice != nil && $0.text.contains(part) }
        p.map(s.settle)
        return p != nil
    }
    static func pictureOfLost(_ s: VolumeState, _ file: String) {}
}

extension Seen {
    /// How long it takes to go through the lists of a big copy.
    static func measure(_ log: String, _ files: String, _ n: Int) {
        time("the list that the sheet shows:") { _ = JobProblems(logDir: log, tag: "copy") }
        time("what it lacks:") { _ = CopyGaps(log: log, notShown: 0) }
        time("looking for every file (none is there):") {
            let c = try! ListCheck(log: log, tag: "copy", files: files, stop: StopFlag()) { _, _ in }
            same("missing", c.missing.count, n)
        }
    }
}

extension Seen {
    /// What the list of disks says for a read-out of what is there.
    static func readNote(_ s: VolumeState, _ folder: String) -> String { FolderChoice.note(readPlace(s, folder), verb: "读")?.text ?? "" }
}
