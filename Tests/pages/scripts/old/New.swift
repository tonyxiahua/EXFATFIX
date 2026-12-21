import SwiftUI
import AppKit
import ExFATCore

/// What a person sees on a disk's page and can press there: taken from what the app's own views are made of.
@MainActor enum Page {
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
        expect("the page has “再看一眼”", canLookAgain(s), "\(points(s))")
        s.step = 4
        s.startCheck(asLastLook: true)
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
    /// Also in the picture of the risk, which says what not to do.
    static func warns(_ s: VolumeState) -> Bool {
        let v = VolumeView(state: s)
        return v.standing?.text.contains("别往这块盘里写东西") == true || v.shown == 1 && v.showsRisk
    }

    static func copyView(_ s: VolumeState) -> CopyProgressView? { s.copyJob.map { CopyProgressView(job: $0, state: s) } }
    static func readView(_ s: VolumeState) -> ExtractProgressView? { s.extractJob.map { ExtractProgressView(job: $0, state: s) } }
    static func copyHead(_ s: VolumeState) -> String {
        guard let v = copyView(s), !v.job.isActive else { return "" }
        return v.head.title + (v.failure.map { "：" + $0 } ?? "") + v.notes.map { " [" + $0.text + "]" }.joined()
    }
    static func readHead(_ s: VolumeState) -> String {
        guard let v = readView(s) else { return s.readOut == .notNeeded && s.report?.isWhole == true ? VolumeView(state: s).nothingToRead : "" }
        if v.job.isActive { return "" }
        return v.head.title + (v.failure.map { "：" + $0 } ?? "") + v.notes.map { " [" + $0.text + "]" }.joined()
    }
    /// How much there is, as the page says it.
    static func amount(_ s: VolumeState, readOut: Bool = false) -> String { (readOut ? readView(s)?.amount : copyView(s)?.amount) ?? "" }
    /// When the copy and the read-out ended, if that was before the app was opened.
    static func days(_ s: VolumeState) -> [String] { ((copyView(s)?.day ?? []) + (readView(s)?.day ?? [])).map { $0.text } }
    static func copyButtons(_ s: VolumeState) -> [String] { copyView(s)?.buttons.map { $0.title } ?? (s.isHere ? ["选择目标文件夹并开始…"] : []) }
    static func readButtons(_ s: VolumeState) -> [String] { readView(s)?.buttons.map { $0.title } ?? [] }
    /// The button of the step to do now that stands out.
    static func mainButton(_ s: VolumeState) -> String? {
        let b = s.currentStep == 2 ? copyView(s)?.buttons : s.currentStep == 3 ? readView(s)?.buttons : nil
        expect("at most three buttons in a row", (b?.count ?? 0) <= 3, "\(b ?? [])")
        return b?.first { $0.main && $0.enabled }?.title
    }
    static func canChooseFolder(_ s: VolumeState) -> Bool { copyView(s)?.canChooseFolder ?? s.isHere }
    static func advice(_ s: VolumeState) -> String { (s.openPoints.compactMap { $0.advice } + [copyView(s)?.advice].compactMap { $0 }).joined(separator: " ") }
    static func listTitles(_ dir: String, _ tag: String) -> [String] { JobProblems(logDir: dir, tag: tag).groups.map { problemTitle($0.kind) } }
    /// These would open another program's window on the screen of whoever uses this Mac: a test never presses them.
    static let outside = ["打开系统设置", "在访达中显示拷贝", "在访达中显示"]
    static func press(_ button: String, _ s: VolumeState) -> Bool {
        guard !outside.contains(button) else { expect("a test stays away from “\(button)”", false); return false }
        guard let b = ((copyView(s)?.buttons ?? []) + (readView(s)?.buttons ?? [])).first(where: { $0.title == button && $0.enabled }) else { return false }
        b.run()
        return true
    }
    static func forgetGone(_ s: VolumeState) -> Bool {
        guard let v = copyView(s), let f = v.forgetGone, v.list.groups.contains(where: { JobProblems.goneKinds.contains($0.kind) }) else { return false }
        f()
        return waitFor("the copy without it") { s.copyJob!.isActive }
    }
    /// What step 4 says, when it is green, of files that were damaged on the disk already.
    static func lostBefore(_ s: VolumeState) -> String { s.isSafe ? s.lostBefore.joined(separator: " ; ") : "" }
    /// Why the copy does not go on with its disk just now.
    static func hint(_ s: VolumeState) -> String { copyView(s)?.waiting.map { $0.text + ($0.hint.isEmpty ? "" : " [\($0.hint)]") } ?? "" }
    static func keyOf(_ r: CheckReport) -> String? { r.key }

    static func choice(_ s: VolumeState, _ folder: String) -> FolderChoice {
        let c = FolderChoice(), v = CopySetupView(state: s, isPresented: .constant(true), choice: c)
        c.choose(URL(fileURLWithPath: folder), source: s.volume, need: v.need, place: CopyJob.place)
        waitFor("the look at the folder", 60) { c.answer == nil }
        return c
    }
    /// What the sheet for choosing a folder says.
    static func sheet(_ s: VolumeState, _ folder: String = R + "/target") -> (place: JobPlace, gone: Bool, says: String, errors: [String], warnings: [String]) {
        let a = choice(s, folder).answer!
        return (a.place, a.place.filesGone, FolderChoice.note(a.place, verb: "拷")?.text ?? "", a.check.errors, a.check.warnings)
    }
    /// The next password dialog is answered like this ("yes": the right one; "no": the person presses Cancel).
    static func canAskForPassword(_ answer: String) -> Bool {
        let e = ProcessInfo.processInfo.environment
        try! answer.write(toFile: e["HOME"]! + "/answer.txt", atomically: true, encoding: .utf8)
        CLIRun.asker = e["ASK"]!
        return true
    }
    static func needsPassword(_ s: VolumeState) -> Bool { VolumeView(state: s).needsPassword }

    static func picture(_ s: VolumeState, _ file: String) {
        DevHarness.saveStill(VolumeView(state: s).page.frame(width: 900).background(DG.paper), dir: R, file: file)
    }
    static func pictureOfSheet(_ s: VolumeState, _ folder: String, _ file: String) {
        DevHarness.saveStill(CopySetupView(state: s, isPresented: .constant(true), choice: choice(s, folder)), dir: R, file: file)
    }
    static func pictureOfReadSheet(_ s: VolumeState, _ folder: String, _ file: String) {
        let c = FolderChoice(), v = ExtractSetupView(state: s, isPresented: .constant(true), choice: c)
        c.choose(URL(fileURLWithPath: folder), source: s.volume, need: v.need) { _, _ in readPlace(s, folder) }
        waitFor("the look at the folder", 60) { c.answer == nil }
        DevHarness.saveStill(v, dir: R, file: file)
    }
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
    static func lostNames(_ s: VolumeState) -> [String] { LostBefore.list(s.lost).groups.flatMap { $0.rows.map { $0.path } } }
    static func guide(_ s: VolumeState) -> [String] { VolumeView(state: s).whichDisk.map { $0.text } }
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

    /// The disks as they stand in the list at the left.
    static func pictureOfList(_ file: String) {
        let rows = VStack(alignment: .leading, spacing: 2) {
            ForEach(AppModel.shared.disks, id: \.id) { s in VolumeRow(state: s).padding(.horizontal, 10).frame(width: 220, alignment: .leading) }
        }
        DevHarness.saveStill(rows.padding(12).background(DG.paper), dir: R, file: file)
    }
    static func pictureOfList(_ s: VolumeState, _ file: String) {
        guard let v = copyView(s) else { return }
        DevHarness.saveStill(ProblemsSheet(list: v.list, deleted: v.forgetGone, close: {}), dir: R, file: file)
    }
}

extension Page {
    /// The person has looked at the point that says this.
    static func settle(_ s: VolumeState, _ part: String) -> Bool {
        let p = points(s).isEmpty ? nil : s.openPoints.first { $0.advice != nil && $0.text.contains(part) }
        p.map(s.settle)
        return p != nil
    }
    static func pictureOfLost(_ s: VolumeState, _ file: String) {
        DevHarness.saveStill(ProblemsSheet(list: LostBefore.list(s.lost), title: "格式化之前要知道的", close: {}), dir: R, file: file)
    }
}

extension Page {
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

extension Page {
    /// What the sheet for choosing a folder for the read-out says of what is there.
    static func readNote(_ s: VolumeState, _ folder: String) -> String { FolderChoice.note(readPlace(s, folder), verb: "读")?.text ?? "" }
}
