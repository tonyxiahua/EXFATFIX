import Foundation

/// Runs the whole read-only check of one exFAT volume and builds the report.
public enum Checker {
    public typealias Progress = (_ phase: String, _ fraction: Double?, _ detail: String) -> Void

    /// `uuid`: the volume's UUID for the report, should it not be possible to ask macOS for it here.  `flush`: macOS first writes what it
    /// still holds in memory for this disk, or that would be missing.  (Not on a disk where every write can do harm.)
    public static func run(device path: String, mountPoint: String? = nil, uuid: String? = nil, flush: Bool = false, progress: Progress? = nil) throws -> CheckReport {
        let t0 = Date()
        let disk = mountPoint.flatMap { try? volumeID(of: Bytes(text: $0)).id }
        if flush, let m = mountPoint, let d = disk, d.size <= sixteenTiB {
            progress?("fat", 0, "等 Mac 把还没写完的写好")
            sync_volume_np(m, SYNC_VOLUME_FULLSYNC | SYNC_VOLUME_WAIT)
        }
        let free = mountPoint.flatMap { freeSpace($0) }
        let dev = try RawDevice(path: path)
        let vol = try ExFATVolume(device: dev)
        var phase = "fat", lastWord = Date()
        func tell(_ p: String, _ f: Double?, _ what: String) { phase = p; lastWord = Date(); progress?(p, f, what) }
        // in a bad area every look can take the disk seconds: a sign that it goes on
        dev.shouldStop = { if lastWord.timeIntervalSinceNow < -15 { tell(phase, nil, "这里读得很慢，还在读") }; return false }
        tell("fat", 0, "读取分配表")
        try vol.loadFAT { f in tell("fat", f, "读取分配表") }
        try vol.loadMetadata()

        tell("walk", nil, "读取文件夹")
        let w = Walker(volume: vol)
        w.progress = { d, n in tell("walk", nil, "已读 \(d) 个文件夹，\(n) 个项目") }
        try w.run()

        tell("analyze", nil, "核对空间占用")
        let isBusy = mountPoint != nil ? try vol.lookAgain() : false
        let an = Analyzer(volume: vol, items: w.items)
        try an.run(highDirs: w.highDirs, deleted: w.deletedHighDirs)

        var totals = Totals()
        for it in w.items {
            switch it.view {
            case .macOnly:
                if !it.isDirectory { totals.macOnlyFiles += 1; totals.macOnlyBytes += it.size }
            case .trueOnly:
                if it.isDirectory { totals.folders += 1 } else {
                    totals.files += 1; totals.bytes += it.size
                    totals.hiddenFiles += 1; totals.hiddenBytes += it.size
                }
            case .both:
                if it.isDirectory { totals.folders += 1 } else { totals.files += 1; totals.bytes += it.size }
            }
        }
        let cs = UInt64(vol.clusterSize)
        func macOnly(_ s: MacOnlyStatus) -> [String] { an.macOnly.filter { !$0.isDirectory && $0.status == s }.map { $0.path } }
        // two ordinary files on the same clusters: one of them has lost its content there, and nobody can say which
        var wrote: [String: Set<String>] = [:]                  // the folders that the Mac wrote into a file: those are in wrapFindings
        for f in an.wrapFindings where f.verdict == .fileOverwritten { wrote[f.ownerPath ?? "", default: []].insert(f.dirPath) }
        let shared = an.sharedWith.sorted { $0.key < $1.key }.filter { i, with in
            w.items[i].view == .both && !w.items[i].isDirectory && !with.allSatisfy { wrote[w.items[i].path]?.contains($0) ?? false }
        }.map { w.items[$0.key].path }
        // what the Mac should show, but sometimes refuses to: it is in or below a folder that reaches beyond the line
        let doubtful = w.items.enumerated().filter { i, it in
            !it.isDirectory && it.inHighDir && it.view != .trueOnly && an.macStatus[i] != .overwritten && !it.isSystem
        }.map { $0.element }
        let trash = w.items.filter { !$0.isDirectory && $0.view != .trueOnly && $0.path.hasPrefix(".Trashes/") && !$0.path.hasSuffix("/.DS_Store") }
        // a folder that only the Mac has, with a file in its place now: what was in it is lost, not unread
        let lost = Set(an.macOnly.filter { $0.isDirectory && $0.status == .overwritten }.map { $0.path })
        let problems = w.problems.map { p in
            var p = p
            if ["DIRBAD", "DIRCHAIN"].contains(p.kind) && lost.contains(p.path) { p.kind = "DIRSUSPECT" }
            return p
        }
        let unread = problems.filter { $0.isUnread }
        let hiddenCap = 20000

        var r = CheckReport(
            createdAt: nowText(), macOSVersion: macOSVersionText(), device: path, mountPoint: mountPoint,
            volumeLabel: vol.volumeLabel, boot: vol.boot, volumeBytes: vol.boot.volumeBytes, clusterSize: vol.clusterSize,
            lineCluster: vol.lineCluster, bytesBeyondLine: vol.bytesBeyondLine,
            freeBelowLineBytes: an.freeBelowLine * cs, freeAboveLineBytes: an.freeAboveLine * cs,
            totals: totals, highDirectories: w.highDirs, wrapFindings: an.wrapFindings, macOnly: an.macOnly,
            hidden: Array(an.hidden.prefix(hiddenCap)), hiddenListTruncated: an.hidden.count > hiddenCap,
            consistency: an.consistency, walkProblems: Array((unread + problems.filter { !$0.isUnread }).prefix(500)),
            volumeUUID: disk?.uuid ?? uuid, freeBytes: free, unreadFolders: Set(unread.map { $0.path }).count,
            incomplete: vol.incomplete, damagedEntries: problems.filter { $0.kind == "ENTRYBAD" }.count,
            unclaimedBytes: an.consistency.unclaimedClusters * cs,
            doubtful: doubtful.map { $0.path }, doubtfulBytes: doubtful.reduce(0) { $0 + $1.size },
            trashFiles: trash.count, trashBytes: trash.reduce(0) { $0 + $1.size },
            skipForCopy: macOnly(.overwritten), partlyOverwritten: macOnly(.partlyOverwritten) + shared,
            verdict: Verdict(level: .safe, title: "", points: [], actions: []),
            elapsedSeconds: 0)
        r.changedMeanwhile = isBusy || mountPoint.flatMap { freeSpace($0) } != free
        r.contentKey = contentKey(w.items)
        r.createdUTC = Date().timeIntervalSince1970
        r.map = DiskMap(vol, w.items, an)
        // (of two names for one file only the first one counts; what macOS and Windows keep for themselves is not copied)
        let twice = Set(an.macOnly.filter { $0.sameAs != nil }.map { $0.path })
        r.savableFiles = w.items.enumerated().filter { i, it in
            !it.isDirectory && !it.isSystem && !it.path.hasSuffix("/.DS_Store") && it.path != ".DS_Store" && an.macStatus[i] != .overwritten
                && !(it.view == .macOnly && twice.contains(it.path))
        }.count
        r.partlyHidden = partlyHidden(w.items)
        r.verdict = CheckReport.makeVerdict(r: r)
        r.elapsedSeconds = Date().timeIntervalSince(t0)
        tell("done", 1, "完成")
        return r
    }

    /// See `CheckReport.contentKey`.  (The sum of one number for each item: their order does not matter.)
    static func contentKey(_ items: [Item]) -> String {
        var a: UInt64 = 0, b: UInt64 = 0, n = 0
        for it in items where !it.isSystem && !it.path.hasSuffix(".DS_Store") {
            autoreleasepool {
                // (a folder gets another date, or grows, also when Finder leaves its notes in it)
                let what = it.view.rawValue + (it.isDirectory ? "d" : "f\(it.first) \(it.size) \(it.dateBits)") + "/" + it.path
                let k = PathKey(Bytes(text: what))
                a &+= k.a
                b &+= k.b
                n += 1
            }
        }
        return String(format: "%d-%016lx%016lx", n, a, b)
    }

    /// See `CheckReport.partlyHidden`.
    static func partlyHidden(_ items: [Item]) -> [String] {
        /// The folders that a file is in, the nearest one first; until `go` says that the others are known already.
        func up(_ path: String, _ go: (String) -> Bool) {
            var p = path[...]
            while let i = p.lastIndex(of: "/"), i > p.startIndex {
                p = p[..<i]
                if !go(String(p)) { return }
            }
        }
        var some = Set<String>(), mixed = Set<String>(), seen = Set<String>()
        for it in items where it.view == .trueOnly && !it.isDirectory { up(it.path) { some.insert($0).inserted } }
        if some.isEmpty { return [] }
        for it in items where it.view != .trueOnly && !it.isDirectory && !it.inHighDir && !it.isSystem && !it.path.hasSuffix("/.DS_Store") {
            autoreleasepool {
                up(it.path) { f in
                    guard seen.insert(f).inserted else { return false }
                    if some.contains(f) { mixed.insert(f) }
                    return true
                }
            }
        }
        return mixed.sorted()
    }

    /// Only reads the boot sector: is this an exFAT volume that reaches beyond 16 TiB?
    public static func quickLook(device path: String) throws -> (boot: BootInfo, beyond16TiB: Bool) {
        let dev = try RawDevice(path: path)
        let vol = try ExFATVolume(device: dev)
        return (vol.boot, vol.lineCluster != nil)
    }
}
