import SwiftUI
import AppKit
import ExFATCore

// What the pages of a disk say, and how they draw it.  Nothing here decides anything: where the work stands is worked out in Steps.swift.

/// The three steps, as the person sees them.  (Inside there are four: what the Mac cannot see is read out in one of its own.)
enum Stage: Int, CaseIterable, Identifiable {
    case check, save, format
    var id: Int { rawValue }
    var title: String { ["体检", "拷出来", "换格式"][rawValue] }

    /// Where a step stands.
    enum Mark: Equatable { case todo, now, running(Double?), done, partly }
}

extension VolumeState {
    /// The step on the page.
    var stage: Stage { shown == 1 ? .check : shown == 4 ? .format : .save }
    func go(_ s: Stage) { step = s == .check ? 1 : s == .save ? 2 : 4 }

    func isOpen(_ s: Stage) -> Bool {
        switch s {
        case .check: return true
        // (a disk that cannot be checked - nobody knows the password, say - can still be copied)
        case .save: return report != nil || hasWork || outdated != nil || aside != nil || check.state == .stopped || hasFailed
        case .format: return allSaved || copyEnded || shown == 4
        }
    }
    var hasFailed: Bool { if case .failed = check.state { return !isLastLook }; return false }

    func mark(_ s: Stage) -> Stage.Mark {
        let now = currentStep
        switch s {
        // (a check that did not see everything is not a tick, though the next thing to do is to copy)
        case .check: return check.isActive && !isLastLook ? .running(looked) : now == 1 ? .now : report.map { $0.isWhole ? .done : .partly } ?? .todo
        case .save:
            if copyJob?.isActive == true || extractJob?.isActive == true { return .running(share) }
            if now == 2 || now == 3 { return .now }
            guard saving == .nothing else { return .todo }
            // (a tick says that there is nothing left to do, or to find out)
            return toSettle.isEmpty && report?.isWhole == true ? .done : .partly
        case .format: return check.isActive && isLastLook ? .running(looked) : counting?.isQuiet == false && now == 4 ? .running(nil) : now == 4 ? .now : .todo
        }
    }

    /// How far the check is; nil while macOS asks for the password.
    private var looked: Double? { check.state == .waitingForPassword ? nil : check.reach }

    /// What is said when there is nothing left to copy, or to read: never more than is known.
    var savedTitle: String {
        let n = toSettle.count
        if n > 0 { return "拷完了，还有\(DiskPage.few(n))件事要你看" }
        guard let r = report else { return "Mac 看得到的都拷好了" }
        return !r.isWhole ? "看到的都拷好了" : lost.isEmpty ? "都拷好了，逐个核对过" : "能救的都拷好了，逐个核对过"
    }

    /// The page has to tell first what became of the last read-out: it did not bring everything, or its files are not where they were.  (One that the person
    /// said no to, or stopped, before it had anything, is as good as none.)
    func tells(of e: ExtractJob) -> Bool {
        if case .away? = e.found { return true }
        // (nothing came of it, and the disk that it was to go to is gone: there is nothing to go on with)
        if e.stats.files == 0 && e.state != .finished && isAway(e.target) { return false }
        return e.isLost || readOutGone || !e.isComplete && (e.stats.files > 0 || !e.wasRefused && e.state != .stopped)
    }

    /// What is said when something is still to be read from the disk itself, or to be read once more.
    var readTitle: String {
        if let e = extractJob, tells(of: e) {
            if case .away(let disk)? = e.found { return "先接上“\(disk)”" }
            return ReadOutStory(job: e, state: self).head.title
        }
        let n = onlyThere, holes = basis.map { stillLacks($0).partly.count } ?? 0
        if isWeighing { return "正在对两边的清单…" }
        // (what was read out may be of the disk as it was before)
        if readAgain?.id == "readBefore" || n + holes == 0 { return "拷完了，再从盘上读一遍" }
        if n == 0 { return "拷完了，但有 \(counted(holes)) 个没读全" }
        return othersLeft + holes == 0 ? "Mac 看得到的都拷好了，还差 \(counted(n)) 个" : "拷完了，还差 \(counted(n)) 项"
    }

    /// How much of the part that runs now is done; nil: nobody knows.
    var share: Double? {
        func part(_ a: UInt64, _ b: UInt64) -> Double? { b > 0 ? min(Double(a) / Double(b), 1) : nil }
        if let j = extractJob, j.isActive {
            return j.state == .waitingForPassword ? nil : j.part == 0 ? part(j.stats.bytes, j.stats.bytesTotal) : part(j.verify.bytes, j.verify.bytesTotal)
        }
        if let j = copyJob, j.isActive { return j.part == 0 ? part(j.doneBytes, max(j.expectedBytes, j.doneBytes)) : part(j.verify.bytes, j.verify.bytesTotal) }
        return nil
    }

    /// In a few words, for VoiceOver and for the pointer that rests on the disk in the list.
    var status: String {
        if check.isActive { return isLastLook ? "再看一眼…" : "正在体检…" }
        if let j = copyJob, j.isActive {
            switch copyWaits {
            case .disk?, .otherDisk?: return "断开了：等它接回来"
            case .otherName?: return "换了名字"
            case .answer?: return "没有回应"
            case nil: return j.part == 1 ? "正在核对拷贝…" : j.mode == .pause ? "拷贝暂停了" : "正在拷贝…"
            }
        }
        if extractJob?.isActive == true { return "正在读出 Mac 看不到的文件…" }
        if !isHere { return "没接上" }
        if isSafe { return "可以换格式了" }
        if allSaved { return "都拷好了，差最后一眼" }
        if copyJob != nil && !copyEnded { return "没拷完" }
        if let e = extractJob, e.state != .finished, readOut == .needed { return "没读完" }
        if let r = report, volume.fsType == "exfat" { return r.verdict.title }
        return atRisk ? "别往里存东西" : volume.summaryLine
    }
}

// MARK: - numbers and times in words

/// “128,403”
func counted(_ n: Int) -> String { n.formatted(.number.grouping(.automatic).locale(Locale(identifier: "zh_CN"))) }

/// “20 TB”, “3.1 TB”, “812 GB”: as exact as a sentence needs it.  (The technical details and the report are more exact: `humanBytes`.)
func sized(_ n: UInt64) -> String {
    var d = Double(n), u = 0
    while u < 4 && d >= (u == 0 ? 1000 : 999.5) { d /= 1000; u += 1 }
    if u == 0 { return "\(n) 字节" }
    let t = String(format: d < 99.95 ? "%.1f" : "%.0f", d)
    return (t.hasSuffix(".0") ? String(t.dropLast(2)) : t) + ["", " KB", " MB", " GB", " TB"][u]
}

/// “大约 26 小时”, “大约 2 天”: never more exact than it can be known.
func roughly(_ seconds: Double) -> String {
    let m = seconds / 60
    if m < 8 { return "几分钟" }
    if m < 55 { return "大约 \(Int((m / 10).rounded(.up)) * 10) 分钟" }
    let h = m / 60
    if h < 36 { return "大约 \(Int(h.rounded(.up))) 小时" }
    let half = Int((h / 12).rounded())
    return "大约 \(half / 2) 天" + (half % 2 == 1 ? "半" : "")
}

/// “今天 17:20”, “明天 9:00”, “周三 9:00”, “12月20日 9:00”: when something is over that takes this long, to ten minutes.
func dayAndTime(in seconds: Double, now: Date = Date()) -> String {
    let t = Date(timeIntervalSinceReferenceDate: ((now.timeIntervalSinceReferenceDate + seconds) / 600).rounded(.up) * 600), c = Calendar.current
    let days = c.dateComponents([.day], from: c.startOfDay(for: now), to: c.startOfDay(for: t)).day ?? 0, f = DateFormatter()
    f.locale = Locale(identifier: "zh_CN")
    f.dateFormat = days < 3 ? "H:mm" : days < 7 ? "EEE H:mm" : "M月d日 H:mm"
    return (days < 3 ? ["今天 ", "明天 ", "后天 "][max(days, 0)] : "") + f.string(from: t)
}

extension Date {
    /// “今天 9:20”, “昨天 17:05”, “12月8日 9:20”, “2025年3月1日”: when something was.
    func dayAndTime(now: Date = Date()) -> String {
        let c = Calendar.current, days = c.dateComponents([.day], from: c.startOfDay(for: self), to: c.startOfDay(for: now)).day ?? 0, f = DateFormatter()
        f.locale = Locale(identifier: "zh_CN")
        f.dateFormat = days == 0 || days == 1 ? "H:mm" : c.component(.year, from: self) == c.component(.year, from: now) ? "M月d日 H:mm" : "y年M月d日"
        return (days == 0 ? "今天 " : days == 1 ? "昨天 " : "") + f.string(from: self)
    }
}

/// What a big hard disk can be read at for hours: 180 MB a second.
let usualPace = 180e6

extension MountedVolume {
    var freeShare: Double { totalBytes > 0 ? Double(freeBytes) / Double(totalBytes) : 0 }
    /// “exFAT · 20 TB · 剩 3.1 TB”
    var subtitle: String { "\(formatName) · \(sized(totalBytes)) · 剩 \(sized(freeBytes))" }
}

// MARK: - the disk as it is now

extension VolumeState {
    /// The disk of this page, as far as anything is known about it.
    var picture: DiskPicture {
        var d = DiskPicture(name: volume.name, size: sized(volume.totalBytes), isSilver: !atRisk,
                            cells: report?.map.map(DiskPicture.cells) ?? DiskPicture.cells(free: volume.freeShare, seed: atRisk ? 7 : 23))
        d.line = volume.fsType == "exfat" ? DiskPicture.line(report?.volumeBytes ?? volume.totalBytes) : nil
        d.light = !isHere ? .off : atRisk ? .warn : .ok
        if !isHere { d.note = "没接上" }
        return d
    }

    /// What a check has found, at its place.
    func withFindings(_ d: DiskPicture, _ r: CheckReport) -> DiskPicture {
        var d = d
        d.hurt = Set((r.map?.hurt ?? []).map(DiskPicture.place))
        d.lost = Set((r.map?.lost ?? []).map(DiskPicture.place)).subtracting(d.hurt)
        return d
    }

    func pins(_ r: CheckReport) -> [DiskPin] {
        func at(_ piece: Int?) -> Double? { piece.map { (Double($0 / DiskPicture.rows) + 0.5) / Double(DiskPicture.columns) } }
        var p: [DiskPin] = []
        let hurt = r.hitFiles.count, lost = r.lostFiles.count
        if let x = at(r.map?.hurt.first), hurt > 0 { p.append(DiskPin(at: x, text: "压坏 \(hurt) 个", tone: .warning)) }
        if let x = at(r.map?.lost.first(where: { !(r.map?.hurt.contains($0) ?? false) }) ?? r.map?.lost.first), lost > 0 { p.append(DiskPin(at: x, text: "盖掉 \(lost) 个", tone: .danger)) }
        if let l = DiskPicture.line(r.volumeBytes), !r.highDirectories.isEmpty {
            p.append(DiskPin(at: (Double(l) + 0.42) / Double(DiskPicture.columns), text: "\(r.highDirectories.count) 个文件夹", tone: .warning))
        }
        return p
    }

    /// The disk that the files go to.  `done`: what is there of this copy already.
    func picture(of t: Target, done: UInt64) -> DiskPicture {
        let v = AppModel.shared.volumes.first { t.uuid != nil ? $0.uuid == t.uuid : $0.mountPoint == t.mount }
        let total = Double(v?.totalBytes ?? 0), used = Double(v?.usedBytes ?? 0)
        // (nothing is known of a disk that is not there: the copy fills as much of it as it needs)
        let new = total > 0 ? Double(done) / total : 0.77 * Double(done) / Double(max(copyJob?.expectedBytes ?? done, done, 1))
        return DiskPicture(name: t.name, size: v.map { sized($0.totalBytes) } ?? "", isSilver: true,
                           cells: DiskPicture.cells(other: total > 0 ? max(used - Double(done), 0) / total : 0, new: new))
    }
}

extension CheckReport {
    /// When the check was made.
    var madeAt: Date? {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd HH:mm:ss"
        return f.date(from: createdAt)
    }
    /// Files whose whole content belongs to others now.
    var lostFiles: [MacOnlyItem] { macOnly.filter { $0.status == .overwritten && !$0.isDirectory } }
    /// How many files can be brought to another disk.  (Reports of earlier versions do not say: then it is worked out from what they do say.)
    var canBeSaved: Int { savableFiles ?? max(totals.files + totals.macOnlyFiles - lostFiles.count, 0) }
}

// MARK: - what a check has found, as lines

/// One thing that a check has found.
extension CheckReport {
    private static let shown = 300
    private func more(_ n: Int) -> String { n > Self.shown ? "……其余的在导出的报告里" : "" }

    /// What to act on first.  `main`: those that belong on the page; the others are in the whole report.
    var findings: (main: [PageRow], rest: Int) {
        var main: [PageRow] = [], rest = 0
        func add(_ id: String, _ icon: String, _ tone: Tone, _ title: String, _ detail: String = "", _ names: [String] = [], help: String = "") {
            main.append(PageRow(id: id, icon: icon, tone: tone, title: title, detail: detail, names: names, more: more(names.count), help: help))
        }
        func name(_ p: String) -> String { p.isEmpty ? "盘的最上层" : p }
        if !incomplete.isEmpty { add("incomplete", "circle.dashed", .warning, "\(incomplete.count) 处没看到", "盘的一部分读不出：再体检一次", incomplete) }
        if unreadFolders > 0 {
            add("unread", "questionmark.folder", .warning, "\(unreadFolders) 个文件夹没读到", "里面有什么不知道：再体检一次", Set(walkProblems.filter(\.isUnread).map { name($0.path) }).sorted())
        }
        if unclaimedBytes > 0 { add("unclaimed", "questionmark.square.dashed", .warning, sized(unclaimedBytes) + " 找不到属于哪个文件", "可能是丢了的文件", help: "空间标成了已占用，却没有任何文件指向它。抹掉以后就找不回来了") }
        if totals.hiddenFiles > 0 {
            let files = hidden.filter { !$0.isDirectory }.map { $0.path }
            main.append(PageRow(id: "hidden", icon: "eye.slash", title: "\(counted(totals.hiddenFiles)) 个 Mac 看不到", detail: "会一起拷出来", names: files,
                                more: totals.hiddenFiles > min(files.count, Self.shown) ? "……其余的在导出的报告里" : ""))
        }
        let hit = wrapFindings.filter { $0.verdict == .fileOverwritten }
        if !hit.isEmpty {
            let n = hitFiles.count, film = hit.first.flatMap { f in f.ownerPath.map { ["mp4", "mov", "m4v", "mxf", "mts", "avi", "mkv"].contains(($0 as NSString).pathExtension.lowercased()) } } ?? false
            let at = hit.first.flatMap { f -> Int? in f.ownerSize.flatMap { s in f.damageOffset.map { s > 0 ? Int(Double($0) / Double(s) * 100) : 0 } } }
            add("hurt", "bolt", .warning, "\(n) 个压坏了一小段", n > 1 ? "别的地方都好，照样拷出来" : film && at != nil ? "能播，放到 \(at!)% 那里可能花一下" : "别的地方都好，照样拷出来",
                hit.map { f in (f.ownerPath ?? "?") + (f.damageOffset.map { "：第 \(counted(Int($0))) 字节起" } ?? "") + (f.damageLength.map { "，\($0) 字节" } ?? "") })
        }
        if !lostFiles.isEmpty { add("lost", "xmark.circle", .danger, "\(counted(lostFiles.count)) 个被盖掉了", "救不回", lostFiles.map { $0.path }) }
        let folders = macOnly.filter { $0.status == .overwritten && $0.isDirectory }
        if !folders.isEmpty { add("lostFolders", "folder.badge.minus", .danger, "\(folders.count) 个文件夹被盖掉了", "里面有过什么，查不到了", folders.map { $0.path }) }
        let part = macOnly.filter { $0.status == .partlyOverwritten }
        if !part.isEmpty { add("part", "scissors", .warning, "\(part.count) 个被盖掉一段", "其余的能拷出来", part.map { $0.path }) }
        let savable = macOnly.filter { ($0.status == .intact || $0.status == .unprotected) && $0.sameAs == nil }
        if !savable.isEmpty { add("savable", "laptopcomputer", .warning, "\(savable.count) 个只有 Mac 看得到", "内容还在，会一起拷出来", savable.map { $0.path }) }
        let closed = highDirectories.filter { $0.macListing == .unreadable }
        if !closed.isEmpty { add("closed", "folder.badge.questionmark", .warning, "\(closed.count) 个文件夹打不开", "访达报错 −50", closed.map { name($0.path) }) }
        let system = wrapFindings.filter { [.systemStructure, .beforeHeap, .aliasDirectory].contains($0.verdict) }
        let c = consistency
        var few: [PageRow] = main
        main = []
        if damagedEntries > 0 { add("entries", "doc.badge.gearshape", .warning, "\(damagedEntries) 个的记录坏了", "Mac 可能不显示它们", walkProblems.filter { $0.kind == "ENTRYBAD" }.map { $0.path }) }
        if !system.isEmpty { add("system", "gearshape.2", .warning, "\(system.count) 处写到了盘的结构里", "", system.map { name($0.dirPath) }) }
        if c.crosslinkedClusters > 0 { add("cross", "link", .warning, "\(c.crosslinks.isEmpty ? "有" : "\(c.crosslinks.count) 对")文件占着同一块地方", "至少一个坏了", c.crosslinks.map { "\(name($0.a)) 和 \(name($0.b))" }) }
        if c.unallocatedReferences > 0 { add("free", "exclamationmark.triangle", .warning, sized(c.unallocatedReferences * UInt64(clusterSize)) + " 在用，却标成了空闲", "以后会被盖掉") }
        if c.chainProblemCount > 0 { add("chain", "exclamationmark.triangle", .warning, "\(c.chainProblemCount) 个的位置记录不对", "可能读不全", c.chainProblems) }
        // (on a disk below the line these are all there is to say)
        if lineCluster == nil || few.isEmpty { few += main; main = [] }
        rest = main.count
        return (few, rest)
    }
}
