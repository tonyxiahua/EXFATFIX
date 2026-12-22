import Foundation

public enum Level: String, Codable {
    case safe        // not affected (smaller than 16 TiB), and nothing wrong
    case atRisk      // bigger than 16 TiB, nothing wrong yet
    case minor       // folders the Mac cannot open, but no data was hit
    case damaged     // data was overwritten, files exist that one side cannot see, or something could not be read: on disks of any size
}

public struct Verdict: Codable {
    public var level: Level
    public var title: String
    public var points: [String]
    public var actions: [String]
}

public struct Totals: Codable {
    public var folders = 0
    public var files = 0
    public var bytes: UInt64 = 0
    public var macOnlyFiles = 0
    public var macOnlyBytes: UInt64 = 0
    public var hiddenFiles = 0
    public var hiddenBytes: UInt64 = 0
}

public struct CheckReport: Codable {
    public var tool = "exfat-doctor \(ExFATDoctorVersion)"
    public var createdAt: String
    /// The same in seconds since 1970, whatever the time zone of the Mac is: which of two reports is the newer one.
    public var createdUTC: Double?
    public var macOSVersion: String
    public var device: String
    public var mountPoint: String?
    public var volumeLabel: String
    public var boot: BootInfo
    public var volumeBytes: UInt64
    public var clusterSize: Int
    public var lineCluster: UInt32?
    public var bytesBeyondLine: UInt64
    public var freeBelowLineBytes: UInt64
    public var freeAboveLineBytes: UInt64
    public var totals: Totals
    public var highDirectories: [HighDirectory]
    public var wrapFindings: [WrapFinding]
    public var macOnly: [MacOnlyItem]
    public var hidden: [HiddenItem]
    public var hiddenListTruncated: Bool
    public var consistency: Consistency
    public var walkProblems: [WalkProblem]
    /// Which disk it was, as macOS tells disks apart; nil for an image file.
    public var volumeUUID: String?
    /// What macOS said was free when the check began: a different number later means that the disk was written to since.
    public var freeBytes: UInt64?
    /// Folders that could not be read, or not completely: nobody knows what is in them.
    public var unreadFolders: Int
    /// What else could not be looked at (a part of the FAT, of the map of used space, of the disk), in words for people.
    public var incomplete: [String] = []
    /// Something was written to the disk while it was checked.  Space and files that were changing just then are left out of the
    /// findings; should something still not fit together, it may come from that.
    public var changedMeanwhile = false
    /// Stands for all that is on the disk: two checks that found the same files and folders, of the same sizes and dates and in the
    /// same places, give the same text here.  What macOS writes by itself (its own folders, Finder's notes) does not count.
    public var contentKey: String?
    /// Files and folders whose entry is damaged (`walkProblems` of the kind ENTRYBAD): listed, but the Mac does not show them.
    public var damagedEntries = 0
    /// Space that is marked as used, but that no file or folder uses, in neither view: maybe lost files.
    public var unclaimedBytes: UInt64
    /// Files that the Mac should show, but sometimes refuses to (in or below folders that reach beyond the line), by their
    /// paths from the top of the disk: a copy through the Mac has to be checked for them.
    public var doubtful: [String]
    public var doubtfulBytes: UInt64
    /// What is in the disk's Trash (as the Mac sees it).
    public var trashFiles: Int
    public var trashBytes: UInt64
    /// Paths that a copy through the Mac must leave out: all of what the Mac would read there belongs to other files now.
    public var skipForCopy: [String]
    /// Paths of which a part belongs to other files now - or to another file too: then one of the two has lost its content there.
    public var partlyOverwritten: [String]
    public var verdict: Verdict
    public var elapsedSeconds: Double
    /// Since version 1.4: what is where on the disk (for a picture of it), and how many files a copy together with a read-out can bring.
    public var map: DiskMap?
    public var savableFiles: Int?
    /// The same: folders that hold, in them or further down, files that the Mac does not show, and others that it would (and that are not `doubtful`).
    /// When the Mac does not open one of these, more is lacking than the files that are known to be.
    public var partlyHidden: [String]?
}

public let ExFATDoctorVersion = "1.4.1"

extension CheckReport {
    static func makeVerdict(r: CheckReport) -> Verdict {
        var pts: [String] = []
        var acts: [String] = []
        let isBig = r.lineCluster != nil
        let overwritten = r.wrapFindings.filter { $0.verdict == .fileOverwritten }
        let lostMacOnly = r.macOnly.filter { $0.status == .overwritten && !$0.isDirectory }
        let lostFolders = r.macOnly.filter { $0.status == .overwritten && $0.isDirectory }
        let partMacOnly = r.macOnly.filter { $0.status == .partlyOverwritten }
        let shownTwice = r.macOnly.filter { $0.sameAs != nil }
        let savableMacOnly = r.macOnly.filter { ($0.status == .intact || $0.status == .unprotected) && $0.sameAs == nil }
        let system = Set(r.wrapFindings.filter { [.systemStructure, .beforeHeap, .aliasDirectory].contains($0.verdict) }.map { $0.dirPath })
        let unreadable = r.highDirectories.filter { $0.macListing == .unreadable }
        let c = r.consistency
        /// "（“A”、“B”等）": some of them by name
        func such(_ a: [String]) -> String {
            a.isEmpty ? "" : "（" + a.prefix(3).map { "“\(folderName($0))”" }.joined(separator: "、") + (a.count > 3 ? "等" : "") + "）"
        }

        if !isBig {
            pts.append("macOS 的这个问题只发生在超过 16 TiB（约 17.59 TB）的位置；这个 exFAT 分区是 \(humanBytes(r.volumeBytes))，整个都在 16 TiB 以内。")
        } else {
            pts.append("这个 exFAT 分区有 \(humanBytes(r.volumeBytes))，其中 \(humanBytes(r.bytesBeyondLine)) 在 16 TiB 之后。macOS 在这一段新建或改动文件夹时，会把文件夹内容读写到错误的位置（文件本身的内容读写是正确的）。")
            if r.highDirectories.isEmpty {
                pts.append("目前没有任何文件夹落在 16 TiB 之后\(overwritten.isEmpty ? "，也没有发现这个问题留下的痕迹" : "；以前有过，已经删掉了")。")
            } else {
                pts.append("有 \(r.highDirectories.count) 个文件夹落在 16 TiB 之后\(unreadable.isEmpty ? "" : "，其中 \(unreadable.count) 个在 Mac 上打不开（访达报错 −50）")。")
            }
        }
        if !overwritten.isEmpty {
            pts.append("有 \(overwritten.count) 处：Mac 把文件夹内容写进了别的文件里，那些文件被改动了一小段（见“被写坏的文件”）。")
        }
        if !lostMacOnly.isEmpty {
            pts.append("有 \(lostMacOnly.count) 个文件只在 Mac 上看得到，而且它们的内容已经被别的文件占用、覆盖，无法恢复。")
        }
        if !partMacOnly.isEmpty {
            pts.append("有 \(partMacOnly.count) 个文件只在 Mac 上看得到，而它们的位置有一部分也属于别的文件：那一部分可能已经不对了，其余的还能拷出来。")
        }
        if !lostFolders.isEmpty {
            pts.append("有 \(lostFolders.count) 个只在 Mac 上看得到的文件夹，它们的位置现在属于别的文件\(such(lostFolders.map { $0.path }))：里面原来有什么已经查不到了。")
        }
        if !savableMacOnly.isEmpty {
            pts.append("有 \(savableMacOnly.count) 个文件只在 Mac 上看得到，内容目前还在：应尽快拷到别的盘上。")
        }
        if !shownTwice.isEmpty {
            pts.append("有 \(shownTwice.count) 个文件 Mac 会显示两遍（它把两个文件夹当成了一个）：是同一份内容，没有丢。")
        }
        if r.damagedEntries > 0 {
            pts.append("有 \(r.damagedEntries) 个文件或文件夹的记录坏了\(such(r.walkProblems.filter { $0.kind == "ENTRYBAD" }.map { $0.path }))：内容多半还在，但 Mac 可能不显示它们，只能直接从磁盘读出。")
        }
        if r.totals.hiddenFiles > 0 {
            pts.append("有 \(r.totals.hiddenFiles) 个文件（\(humanBytes(r.totals.hiddenBytes))）在盘上，但 Mac 看不到，只能直接从磁盘读出。")
        }
        if !system.isEmpty {
            pts.append("有 \(system.count) 个文件夹的错位置落在了文件系统自己的结构或别的文件夹上，盘的结构可能已经受损。")
        }
        if c.crosslinkedClusters > 0 {
            let x = c.crosslinks.first.map { "：例如“\(folderName($0.a))”和“\(folderName($0.b))”，至少有一个的内容已经不对了" } ?? ""
            pts.append("有 \(c.crosslinkedClusters) 个簇被两个文件同时占用（交叉链接）\(x)。")
        }
        if c.unallocatedReferences > 0 {
            pts.append("有 \(c.unallocatedReferences) 个簇正被文件使用\(such(c.unallocatedExamples))，却在占用表里标成了空闲：以后写入新东西时会被覆盖。")
        }
        if r.unclaimedBytes > 0 {
            pts.append("有 \(humanBytes(r.unclaimedBytes)) 的空间标成了“已占用”，却没有任何文件指向它："
                + (r.unreadFolders > 0 ? "多半是没读到的文件夹里的东西" : "可能是丢失的文件") + "。格式化之后就找不回来了。")
        }
        if let x = c.chainProblems.first { pts.append("有 \(c.chainProblemCount) 处位置记录不对，那些文件可能读不全。例如：\(x)。") }
        if isBig && r.freeAboveLineBytes > 0 && r.incomplete.isEmpty {
            pts.append("剩余空间：16 TiB 之前 \(humanBytes(r.freeBelowLineBytes))，之后 \(humanBytes(r.freeAboveLineBytes))。之后的空间越多，Mac 下次新建文件夹越可能落在那里。")
        }

        if r.changedMeanwhile { pts.append("体检的时候有程序在往这块盘上写东西（比如 macOS 自己的索引）：正在变动的地方没有算进来。") }

        let hurt = !overwritten.isEmpty || !lostMacOnly.isEmpty || !lostFolders.isEmpty || !partMacOnly.isEmpty || r.totals.hiddenFiles > 0
            || !system.isEmpty || c.crosslinkedClusters > 0 || c.unallocatedReferences > 0 || !savableMacOnly.isEmpty || c.chainProblemCount > 0
            || r.damagedEntries > 0
        let isPartial = r.unreadFolders > 0 || !r.incomplete.isEmpty
        let damaged = hurt || r.unclaimedBytes > 0 || isPartial
        let level: Level = damaged ? .damaged : !isBig ? .safe : (r.highDirectories.isEmpty ? .atRisk : .minor)
        var title: String
        switch level {
        case .atRisk: title = "有风险：盘大于 16 TiB，目前没有发现损坏"
        case .minor: title = "有打不开的文件夹，但没有发现数据被破坏"
        case .damaged: title = isBig ? "已经出现损坏" : "盘上的记录有损坏（和 16 TiB 的问题无关）"
        case .safe: title = "不受影响：这块盘没有超过 16 TiB 的部分"
        }
        if !hurt && r.unclaimedBytes > 0 { title = "有 \(humanBytes(r.unclaimedBytes)) 的内容找不到属于哪个文件" }
        pts.insert(contentsOf: r.incomplete.map { $0 + "。" }, at: 0)
        if r.unreadFolders > 0 {
            let first = r.walkProblems.filter { $0.isUnread }.map { $0.path }
            pts.insert("有 \(r.unreadFolders) 个文件夹没读到，或没读全\(such(Array(Set(first)).sorted()))：里面有什么不知道，下面的数字可能偏少。", at: 0)
        }
        if isPartial {
            title = "体检没做完整：" + (r.unreadFolders > 0 ? "\(r.unreadFolders) 个文件夹没读到" : "盘的一部分没看到")
            acts.append("再体检一次。还是读不到，就是盘上这些地方坏了：先把能拷的都拷出来，再找做数据恢复的人。")
        }
        if level == .safe { return Verdict(level: level, title: title, points: pts, actions: ["可以照常使用。"]) }
        if damaged && r.changedMeanwhile { acts.insert("体检的时候有程序在往这块盘上写东西：等它写完，再体检一次，看看结果是不是一样。", at: 0) }
        acts.append("从现在起把这块盘当只读盘用：不要新建文件夹，不要往里拷、移动、改名、删除，也不要清倒它的废纸篓。")
        acts.append("不要对它运行“磁盘工具 → 急救”或任何修复工具：修复会把 Mac 看不到的文件当成垃圾清掉。")
        acts.append("准备一块足够大的、格式为 APFS 或 Mac OS 扩展的硬盘，用“拷出来”把所有内容拷过去，逐个核对"
            + (r.totals.hiddenFiles > 0 ? "；Mac 看不到的 \(r.totals.hiddenFiles) 个也会直接从盘上读出来。" : "。"))
        acts.append("拷贝和校验都完成后，再由你自己把这块盘重新格式化" + (isBig
            ? "：只在 Mac 上用就选 APFS 或 Mac OS 扩展；要和 Windows 共用，就分成每个都小于 16 TiB 的分区再格式化成 exFAT。" : "。"))
        return Verdict(level: level, title: title, points: pts, actions: acts)
    }

    public func markdown() -> String {
        var s = "# exFAT 硬盘体检报告\n\n"
        s += "- 硬盘：**\(volumeLabel.isEmpty ? "(没有名字)" : volumeLabel)**（\(device)\(mountPoint.map { "，挂载在 \($0)" } ?? "")）\n"
        s += "- 大小：\(humanBytes(volumeBytes))，簇大小 \(clusterSize / 1024) KiB\n"
        s += "- 检查时间：\(createdAt)，macOS \(macOSVersion)，用时 \(Int(elapsedSeconds)) 秒，\(tool)\n"
        s += "- 检查方式：直接读取磁盘（只读，没有写入任何东西）\n\n"
        s += "## 结论：\(verdict.title)\n\n"
        for p in verdict.points { s += "- \(p)\n" }
        s += "\n## 建议\n\n"
        for (i, a) in verdict.actions.enumerated() { s += "\(i + 1). \(a)\n" }
        s += "\n## 盘上的内容\n\n"
        s += "- \(totals.folders) 个文件夹、\(totals.files) 个文件，合计 \(humanBytes(totals.bytes))\n"
        s += "- 只在 Mac 上看得到：\(totals.macOnlyFiles) 个文件（\(humanBytes(totals.macOnlyBytes))）\n"
        s += "- Mac 看不到：\(totals.hiddenFiles) 个文件（\(humanBytes(totals.hiddenBytes))）\n"
        if !doubtful.isEmpty { s += "- Mac 可能拒绝打开（在 16 TiB 之后的文件夹里）：\(doubtful.count) 个文件（\(humanBytes(doubtfulBytes))），拷完要核对它们在不在\n" }
        func list(_ title: String, _ lines: [String], of count: Int) {
            if lines.isEmpty { return }
            s += "\n## \(title)（\(count) 个）\n\n" + lines.prefix(300).map { "- \(mdEscape($0))\n" }.joined()
            if count > min(lines.count, 300) { s += "- ……\n" }
        }
        let unread = walkProblems.filter { $0.isUnread }, bad = walkProblems.filter { $0.kind == "ENTRYBAD" }
        list("没读到、或没读全的文件夹", unread.map { "\(folderName($0.path))：\($0.detail)" }, of: max(unreadFolders, unread.count))
        list("记录坏了的文件和文件夹", bad.map { "\($0.path)：\($0.detail)" }, of: damagedEntries)
        list("位置记录不对的文件", consistency.chainProblems, of: consistency.chainProblemCount)
        list("占着同一块空间的文件", consistency.crosslinks.map { "“\(folderName($0.a))”和“\(folderName($0.b))”：\($0.clusters) 簇" }, of: consistency.crosslinks.count)
        if !highDirectories.isEmpty {
            s += "\n## 落在 16 TiB 之后的文件夹（\(highDirectories.count) 个）\n\n"
            s += "| 文件夹 | 在 Mac 上 | 盘上真正的内容 | 建立时间 |\n|---|---|---|---|\n"
            for h in highDirectories {
                let mac: String
                switch h.macListing {
                case .unreadable: mac = "打不开（错误 −50）"
                case .empty: mac = "显示为空"
                case .entries: mac = "显示 \(h.macEntries) 项：" + h.macNames.prefix(4).joined(separator: "、")
                }
                let truth = h.trueEntries == 0 ? "空的" : "\(h.trueEntries) 项（Mac 看不到）"
                s += "| \(mdEscape(folderName(h.path)))\(h.view == .macOnly ? "（只在 Mac 上有）" : "") | \(mdEscape(mac)) | \(truth) | \(dateText(h.created)) |\n"
            }
        }
        let hit = wrapFindings.filter { $0.verdict == .fileOverwritten }
        if !hit.isEmpty {
            s += "\n## 被写坏的文件（Mac 把文件夹内容写进了这些文件）\n\n"
            s += "| 文件 | 位置 | 长度 | 写进去的内容 |\n|---|---|---|---|\n"
            for f in hit {
                s += "| \(mdEscape(f.ownerPath ?? "?")) | 第 \(f.damageOffset.map { String($0) } ?? "?") 字节 | \(f.damageLength.map { "\($0) 字节" } ?? "?") | 文件夹“\(mdEscape(f.dirPath))”的 \(f.macEntryNames.count) 个条目 |\n"
            }
            s += "\n视频文件被改动的这一小段如果落在画面数据里，播放到那里会花屏或卡一下；落在别的数据里可能看不出来。\n"
        }
        let other = wrapFindings.filter { $0.verdict == .systemStructure || $0.verdict == .beforeHeap || $0.verdict == .aliasDirectory || $0.verdict == .freeWithEntries }
        if !other.isEmpty {
            s += "\n## Mac 写到别处的文件夹内容\n\n"
            for f in other {
                let what: String
                switch f.verdict {
                case .systemStructure: what = "落在文件系统自己的结构上（\(f.ownerPath ?? "")）"
                case .beforeHeap: what = "落在分区开头的系统区（引导区 / 分配表）"
                case .aliasDirectory: what = "落在另一个文件夹“\(f.ownerPath ?? "")”上：两个文件夹在 Mac 上共用内容"
                default: what = "落在空闲空间里：这些条目随时可能被新文件覆盖"
                }
                s += "- \(mdEscape(f.dirPath))：\(what)\n"
            }
        }
        if !macOnly.isEmpty {
            s += "\n## 只在 Mac 上看得到的项目（\(macOnly.count) 个）\n\n"
            s += "| 项目 | 大小 | 状态 |\n|---|---|---|\n"
            for m in macOnly.prefix(500) {
                let st: String
                switch m.status {
                case _ where m.overwrittenBy.isEmpty && [.overwritten, .partlyOverwritten].contains(m.status): st = "位置记录不完整：读不出，或只读得出一部分"
                case .overwritten: st = "内容已被覆盖（现在属于：\(m.overwrittenBy.joined(separator: "、"))），无法恢复"
                case .partlyOverwritten: st = "部分内容已被覆盖（\(m.overwrittenBy.joined(separator: "、"))）"
                case .intact: st = m.sameAs.map { "和“\($0)”是同一个文件" } ?? "内容还在：尽快拷出"
                case .unprotected: st = "内容可能还在，但空间已被标成空闲：尽快拷出"
                case .empty: st = "空文件"
                case .folder: st = "文件夹"
                }
                s += "| \(mdEscape(m.path)) | \(m.isDirectory ? "-" : humanBytes(m.size)) | \(mdEscape(st)) |\n"
            }
        }
        if !hidden.isEmpty {
            s += "\n## Mac 看不到的项目（\(totals.hiddenFiles) 个文件，\(humanBytes(totals.hiddenBytes))）\n\n"
            for h in hidden.prefix(300) { s += "- \(mdEscape(h.path))\(h.isDirectory ? "/" : "")\(h.isDirectory ? "" : "（\(humanBytes(h.size))）")\n" }
            if hidden.count > 300 || hiddenListTruncated { s += "- ……（完整清单在 JSON 报告里）\n" }
        }
        s += "\n## 结构检查\n\n"
        s += "- 占用表里标成已占用：\(consistency.allocatedClusters) 簇；文件实际用到：\(consistency.referencedClusters) 簇\n"
        s += "- 标成已占用却没有文件用的：\(consistency.orphanClusters) 簇（\(humanBytes(consistency.orphanClusters * UInt64(clusterSize)))），其中连 Mac 也看不到文件的：\(humanBytes(unclaimedBytes))\n"
        s += "- 被文件使用却标成空闲的：\(consistency.unallocatedReferences) 簇\n"
        s += "- 被两个文件同时占用的：\(consistency.crosslinkedClusters) 簇\n"
        if consistency.tailClusters > 0 { s += "- 连在文件后面、但不算在文件里的：\(consistency.tailClusters) 簇（一般是软件给文件预留的空间）\n" }
        if consistency.badClusters > 0 { s += "- 格式化时标成坏点的：\(consistency.badClusters) 簇\n" }
        if consistency.chainProblemCount > 0 { s += "- 簇链问题：\(consistency.chainProblemCount) 个\n" }
        if !walkProblems.isEmpty { s += "- 读文件夹时遇到的问题：\(walkProblems.count) 个（例：\(walkProblems[0].kind) \(mdEscape(walkProblems[0].path))）\n" }
        if let l = lineCluster { s += "\n16 TiB 线：第 \(l) 簇；线之前剩余 \(humanBytes(freeBelowLineBytes))，之后剩余 \(humanBytes(freeAboveLineBytes))。\n" }
        return s
    }
}

/// A folder's path for people: that of the root folder is empty.
func folderName(_ path: String) -> String { path.isEmpty ? "最上层（根目录）" : path }

func mdEscape(_ s: String) -> String { s.replacingOccurrences(of: "|", with: "\\|").replacingOccurrences(of: "\n", with: " ") }

public func dateText(_ t: Double) -> String {
    guard t > 0 else { return "-" }
    let f = DateFormatter()
    f.locale = Locale(identifier: "zh_CN")
    f.dateFormat = "yyyy-MM-dd HH:mm"
    return f.string(from: Date(timeIntervalSince1970: t))
}

public func nowText() -> String {
    let f = DateFormatter()
    f.locale = Locale(identifier: "en_US_POSIX")
    f.dateFormat = "yyyy-MM-dd HH:mm:ss"
    return f.string(from: Date())
}

/// The time now, for names of files: 20261211_093000.
public func stampText() -> String {
    let f = DateFormatter()
    f.locale = Locale(identifier: "en_US_POSIX")
    f.dateFormat = "yyyyMMdd_HHmmss"
    return f.string(from: Date())
}

public func macOSVersionText() -> String {
    let v = ProcessInfo.processInfo.operatingSystemVersion
    return "\(v.majorVersion).\(v.minorVersion).\(v.patchVersion)"
}
