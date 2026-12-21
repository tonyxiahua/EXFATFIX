import Foundation

/// Which view of the disk an item exists in.
///   true view: every folder read at its real place on the disk (what Windows / Linux / a correct driver sees)
///   Mac view:  folders beyond 16 TiB read where macOS' exFAT driver actually reads them
public enum Side: String, Codable {
    case both = "B"
    case trueOnly = "T"   // on the disk, but the Mac cannot see it
    case macOnly = "M"    // only the Mac sees it (its entry was written to the wrong place)
}

public struct Item {
    public var view: Side
    public var isDirectory: Bool
    public var first: UInt32
    public var size: UInt64
    public var valid: UInt64
    public var noFatChain: Bool
    public var created: Double
    public var modified: Double
    public var dateBits: UInt64 = 0       // see DirEntry
    public var parent: UInt32
    public var path: String
    /// In a folder that lies, with a part of it at least, beyond the line - or below such a folder.
    public var inHighDir: Bool
    /// Its entry has a wrong checksum or an impossible name: the Mac does not show it.  All else in the entry fits, so it can be
    /// read - but a few bytes of its name, dates, size or place are not what they were.
    public var entryDamaged = false
}

extension ExFATVolume {
    /// The clusters of a file or folder.
    public func runs(of it: Item) -> (runs: [Run], problem: String?) {
        if it.size == 0 && (!it.isDirectory || it.first == 0) { return ([], nil) }       // nothing in it, and no place
        return it.isDirectory ? folderRuns(first: it.first, size: it.size, noFatChain: it.noFatChain)
            : runs(first: it.first, length: it.size, noFatChain: it.noFatChain)
    }
}

public struct HighDirectory: Codable {
    public var path: String
    public var view: Side
    public var firstCluster: UInt32
    public var clusterCount: Int
    public var highClusters: [UInt32]
    public var trueEntries: Int           // entry sets at the real place
    public var trueIsZero: Bool           // the real clusters hold nothing at all
    public var macListing: MacListing
    public var macEntries: Int
    public var macNames: [String]
    public var created: Double
    public var modified: Double
}

extension HighDirectory {
    /// Clusters beyond the line that nothing points to any more: each may have been a folder that only the Mac could see.
    init(lost clusters: [UInt32]) {
        self.init(path: "（已经找不到的文件夹）", view: .macOnly, firstCluster: clusters[0], clusterCount: clusters.count, highClusters: clusters, trueEntries: 0,
                  trueIsZero: false, macListing: .empty, macEntries: 0, macNames: [], created: 0, modified: 0)
    }

    /// A folder that was deleted, on a disk with something beyond the line.  If nothing of itself lies there, `highClusters` is empty.
    init?(deleted e: DirEntry, path: String, view: Side, _ vol: ExFATVolume) {
        guard e.isDirectory, vol.lineCluster != nil, vol.isValid(e.firstCluster) else { return nil }
        let runs = vol.folderRuns(first: e.firstCluster, size: e.dataLength, noFatChain: e.noFatChain).runs
        let all = runs.flatMap { $0.start ..< $0.start + $0.count }
        self.init(path: path, view: view, firstCluster: e.firstCluster, clusterCount: all.count, highClusters: all.filter { vol.isHigh($0) }, trueEntries: 0,
                  trueIsZero: false, macListing: .empty, macEntries: 0, macNames: [], created: e.created, modified: e.modified)
    }
}

extension Item {
    /// Of macOS or Windows themselves, not of the user.
    var isSystem: Bool { Copier.systemFolders.contains(String(path.prefix { $0 != "/" })) }
}

public struct WalkProblem: Codable {
    /// LOOP: two folder entries for the same place (what is there is listed under the first one); DIRSUSPECT: odd, but nothing is
    /// known to be missing; ENTRYBAD: the entry of a file or folder is damaged (`path`: its own), it is listed all the same;
    /// READERR, DIRERR, DIRCHAIN, DIRBAD: the folder could not be read, or not all of it - what is in it is not known
    public var kind: String
    public var isUnread: Bool { ["READERR", "DIRERR", "DIRCHAIN", "DIRBAD"].contains(kind) }
    public var path: String
    public var cluster: UInt32
    public var detail: String
}

/// Walks the whole folder tree in both views at once (port of dualwalk.py).
public final class Walker {
    public let vol: ExFATVolume
    public private(set) var items: [Item] = []
    public private(set) var highDirs: [HighDirectory] = []
    /// Folders that were deleted, on a disk that reaches beyond the line: what the Mac wrote for them, or for others that were in them,
    /// may still lie in somebody else's file.
    public private(set) var deletedHighDirs: [HighDirectory] = []
    public private(set) var problems: [WalkProblem] = []
    public private(set) var dirsRead = 0
    public var progress: ((Int, Int) -> Void)?     // (folders read, items found)

    public init(volume: ExFATVolume) { vol = volume }

    /// A folder that is still to be read.  What everybody sees comes first, what only the Mac sees last: of two entries for one
    /// folder the first one gets what is in it.
    private struct Pending: Comparable {
        var first: UInt32
        var seq: Int
        var path: String
        var size: UInt64?
        var noFat: Bool
        var view: Side
        var inHigh: Bool
        var rank: Int { view == .both ? 0 : view == .trueOnly ? 1 : 2 }
        static func < (a: Pending, b: Pending) -> Bool {
            a.rank != b.rank ? a.rank < b.rank : a.first != b.first ? a.first < b.first : a.seq < b.seq
        }
        static func == (a: Pending, b: Pending) -> Bool { a.seq == b.seq }
    }

    /// An entry that nobody shows and that may be long out of date.
    private struct Doubtful { var entry: DirEntry; var folder: Pending; var high: Bool }

    private var heap = MinHeap<Pending>()
    private var seen: [UInt32: String] = [:]                    // first cluster -> path
    private var seq = 0
    private var doubtful: [Doubtful] = []

    public func run() throws {
        heap.push(Pending(first: vol.boot.rootCluster, seq: 0, path: "", size: nil, noFat: false, view: .both, inHigh: false))
        try walk()
        while !doubtful.isEmpty {
            settleDoubts()
            try walk()
        }
        // fill in the times of the high folders from their own entries
        var byPath: [String: Int] = [:]
        for (i, it) in items.enumerated() where it.isDirectory { byPath[it.path] = i }
        for i in highDirs.indices {
            if let k = byPath[highDirs[i].path] {
                highDirs[i].created = items[k].created
                highDirs[i].modified = items[k].modified
            }
        }
        progress?(dirsRead, items.count)
    }

    private func note(_ kind: String, _ path: String, _ cluster: UInt32, _ detail: String) {
        problems.append(WalkProblem(kind: kind, path: path, cluster: cluster, detail: detail))
    }

    private func path(_ e: DirEntry, in d: Pending) -> String { d.path.isEmpty ? e.name : d.path + "/" + e.name }

    /// Can a file or folder with this first cluster and this size be on the disk?
    private func fits(_ e: DirEntry) -> Bool {
        if e.firstCluster == 0 { return e.dataLength == 0 }
        return vol.isValid(e.firstCluster) && e.dataLength <= (e.isDirectory ? ExFATVolume.maxFolderBytes : vol.capacity)
            && vol.clusters(for: e.dataLength) <= (e.noFatChain ? UInt64(vol.lastCluster - e.firstCluster) + 1 : UInt64(vol.clusterCount))
    }

    private func add(_ e: DirEntry, in d: Pending, view: Side, high: Bool) {
        let path = self.path(e, in: d), size = min(e.dataLength, vol.capacity)
        items.append(Item(view: view, isDirectory: e.isDirectory, first: e.firstCluster, size: size, valid: min(e.validDataLength, size),
                          noFatChain: e.noFatChain, created: e.created, modified: e.modified, dateBits: e.dateBits, parent: d.first, path: path,
                          inHighDir: d.inHigh || high, entryDamaged: !e.isWhole))
        if !e.checksumOK { note("ENTRYBAD", path, e.firstCluster, "它在文件夹里的记录坏了（校验和不对）：Mac 不显示它，名字、日期、大小可能有一点不对") }
        else if !e.nameOK { note("ENTRYBAD", path, e.firstCluster, "它在文件夹里的名字坏了：Mac 可能不显示它") }
        else if e.dataLength > size { note("ENTRYBAD", path, e.firstCluster, "记录的大小不可能：\(e.dataLength) 字节") }
        guard e.isDirectory else { return }
        if vol.isValid(e.firstCluster) {
            seq += 1
            heap.push(Pending(first: e.firstCluster, seq: seq, path: path, size: e.dataLength, noFat: e.noFatChain, view: view, inHigh: d.inHigh || high))
        } else if e.dataLength > 0 || e.firstCluster != 0 {                     // an empty folder may have no place at all
            note("DIRERR", path, e.firstCluster, "它的位置（第 \(e.firstCluster) 簇）不在盘上")
        }
    }

    private func walk() throws {
        let cs = vol.clusterSize
        while let d = heap.pop() {
            if vol.device.shouldStop() { throw Trouble.stopped }
            if let other = seen[d.first] {
                note("LOOP", d.path, d.first, "和“\(folderName(other))”在同一个地方：里面的东西列在那一个下面")
                continue
            }
            seen[d.first] = d.path
            let (runs, trouble) = vol.folderRuns(first: d.first, size: d.size, noFatChain: d.noFat)
            if let t = trouble { note(runs.isEmpty ? "DIRERR" : "DIRCHAIN", d.path, d.first, t) }
            if runs.isEmpty { continue }
            dirsRead += 1

            // pieces that lie in one go on the disk, and where the Mac looks for them too
            var pieces: [ExFATVolume.Run] = []
            for r in runs {
                var c = r.start, left = UInt64(r.count)
                while left > 0 {
                    let n = min(left, max(1, UInt64((4 << 20) / cs)), vol.clusters(for: ExFATVolume.wrapBytes - vol.wrappedOffset(of: c)))
                    pieces.append(ExFATVolume.Run(start: c, count: UInt32(n)))
                    c += UInt32(n)
                    left -= n
                }
            }
            let high = pieces.filter { vol.isHigh($0.start) }.flatMap { $0.start ..< $0.start + $0.count }, isHigh = !high.isEmpty

            /// A part of the folder; what cannot be read is written down, and a vanished disk ends it all.
            var isWhole = trouble == nil
            func part(_ offset: UInt64, _ count: Int, _ c: UInt32) throws -> [UInt8] {
                let (data, gaps) = try vol.readFolder(at: offset, count: count)
                if let g = gaps.first {
                    isWhole = false
                    note("READERR", d.path, c, "有 \(gaps.reduce(0) { $0 + $1.length }) 字节读不出，第一处在磁盘位置 \(g.offset)")
                }
                return data
            }
            var tdata: [UInt8] = [], mdata: [UInt8] = []
            for p in pieces {
                let at = vol.offset(of: p.start), n = Int(p.count) * cs
                if !isHigh && pieces.count == 1 && p.count == 1 && cs > 65536 {
                    // a short read is enough when the folder has something in it, ends well inside of it, and nothing is there behind its end
                    tdata = try part(at, 65536, p.start)
                    if let end = (0 ..< 2048).first(where: { tdata[$0 * 32] == 0 }), (1 ... 1024).contains(end),
                       (end ..< 2048).allSatisfy({ tdata[$0 * 32] == 0 }) { break }
                    tdata += try part(at + 65536, n - 65536, p.start)
                    break
                }
                let t = try part(at, n, p.start)
                tdata += t
                if isHigh { mdata += vol.isHigh(p.start) ? try part(vol.wrappedOffset(of: p.start), n, p.start) : t }
            }

            let t = DirectoryParser.scan(tdata, everywhere: isHigh, fits: fits)
            let m = isHigh ? DirectoryParser.scan(mdata, everywhere: true, fits: fits) : t
            if isHigh {
                let (listing, shown) = DirectoryParser.macListing(mdata)
                highDirs.append(HighDirectory(
                    path: d.path, view: d.view, firstCluster: d.first, clusterCount: pieces.reduce(0) { $0 + Int($1.count) },
                    highClusters: high, trueEntries: t.entries.count, trueIsZero: !tdata.contains { $0 != 0 },
                    macListing: listing, macEntries: shown.count, macNames: Array(shown.prefix(12).map { $0.name }),
                    created: 0, modified: 0))
            }
            // Where a part is missing the entries next to it are cut too.  And of a folder that the Mac made beyond the line, the true place
            // holds whatever was there before: if not one entry in it is whole, that never was the folder's.
            if t.broken > 0 && isWhole && !(isHigh && d.view == .macOnly) {
                if isHigh && d.view == .both && t.entries.isEmpty && t.damaged.isEmpty && t.deleted.isEmpty {
                    note("DIRSUSPECT", d.path, d.first, "它真正的位置上是别的旧数据，不像文件夹的内容（在 Mac 上建的就会这样）")
                } else {
                    note("DIRBAD", d.path, d.first, "有 \(t.broken) 处记录坏得看不懂：那里原来的文件没有列出来")
                }
            }
            for e in t.deleted + (isHigh ? m.deleted : []) {
                if let h = HighDirectory(deleted: e, path: path(e, in: d) + "（已删除）", view: d.view, vol) { deletedHighDirs.append(h) }
            }

            // merge the two views
            struct Key: Hashable {
                var name: String; var hash: UInt16; var first: UInt32; var size: UInt64; var dir: Bool
                init(_ e: DirEntry) { name = e.name; hash = e.nameHash; first = e.firstCluster; size = e.dataLength; dir = e.isDirectory }
            }
            var order: [Key] = []
            var merged: [Key: (inT: Bool, inM: Bool, e: DirEntry)] = [:]
            for e in t.entries {
                let k = Key(e)
                if merged[k] == nil { order.append(k); merged[k] = (true, false, e) } else { merged[k]!.inT = true }
            }
            for e in m.entries {
                let k = Key(e)
                if merged[k] == nil { order.append(k); merged[k] = (false, true, e) } else { merged[k]!.inM = true }
            }
            // of two entries with one name (be it in upper or in lower case) the Mac opens the first one only
            var names: Set<[UInt16]>? = Set(order.lazy.map { $0.hash }).count < order.count ? [] : nil
            for k in order {
                let x = merged[k]!
                var view: Side = (x.inT && x.inM) ? .both : (x.inT ? .trueOnly : .macOnly)
                if d.view != .both && view == .both { view = d.view }   // children of a one-view folder inherit it
                if view == .both, names?.insert([k.hash] + Array(k.name.lowercased().utf16)).inserted == false {
                    view = .trueOnly
                    note("ENTRYBAD", path(x.e, in: d), k.first, "同一个文件夹里还有一个同名的：Mac 只打得开前面那个")
                }
                add(x.e, in: d, view: view, high: isHigh)
            }
            // what nobody shows.  A folder that only the Mac has, or the Mac's place for one, may have been given to something else since
            for e in t.damaged where merged.updateValue((true, true, e), forKey: Key(e)) == nil {
                if d.view == .macOnly { doubtful.append(Doubtful(entry: e, folder: d, high: isHigh)) } else { add(e, in: d, view: .trueOnly, high: isHigh) }
            }
            for e in (isHigh ? m.damaged : t.behindEnd) where merged.updateValue((true, true, e), forKey: Key(e)) == nil {
                doubtful.append(Doubtful(entry: e, folder: d, high: isHigh))
            }
            if dirsRead % 500 == 0 { progress?(dirsRead, items.count) }
        }
    }

    /// The doubtful entries count if their space is marked as in use and nothing else uses it.
    private func settleDoubts() {
        var used = [UInt8](repeating: 0, count: Int(vol.clusterCount) / 8 + 1)
        func take(_ runs: [ExFATVolume.Run]) { for r in runs { setBits(&used, UInt64(r.start) - 2, UInt64(r.start) - 2 + UInt64(r.count)) } }
        for it in items { take(vol.runs(of: it).runs) }
        take(vol.rootRuns + vol.bitmapRuns + vol.upcaseRuns)
        func isFree(_ e: DirEntry) -> Bool {
            let runs = vol.runs(first: e.firstCluster, length: e.dataLength, noFatChain: e.noFatChain).runs
            let free = !runs.isEmpty && runs.allSatisfy { r in
                let a = UInt64(r.start) - 2, b = a + UInt64(r.count)
                return countBits(used, a, b) == 0 && (countBits(vol.bitmap, a, b) == b - a || !vol.bitmapGaps.isEmpty)
            }
            if free { take(runs) }
            return free
        }
        let all = Dictionary(grouping: doubtful) { $0.folder.seq }.sorted { $0.key < $1.key }
        doubtful = []
        for (_, group) in all {
            let d = group[0].folder
            let sure = group.map { $0.entry.dataLength > 0 ? isFree($0.entry) : !$0.entry.isWhole }
            let found = zip(group, sure).contains { $0.0.entry.isWhole && $0.1 }
            var old = 0
            for (x, isSure) in zip(group, sure) {
                if isSure || (found && x.entry.dataLength == 0) { add(x.entry, in: d, view: .trueOnly, high: x.high) } else { old += 1 }
            }
            if found {
                note("DIRBAD", d.path, d.first, "中间有一段是空的，后面还有文件（Mac 不显示它们）：空的那一段里原来有什么不知道")
            } else if old > 0 {
                note("DIRSUSPECT", d.path, d.first, "还有 \(old) 条不显示的旧记录，它们的空间已经空出来，或者给了别的文件")
            }
        }
    }
}

/// Small binary min-heap.
struct MinHeap<T: Comparable> {
    private var a: [T] = []
    var isEmpty: Bool { a.isEmpty }
    var count: Int { a.count }

    mutating func push(_ x: T) {
        a.append(x)
        var i = a.count - 1
        while i > 0 {
            let p = (i - 1) / 2
            if a[i] < a[p] { a.swapAt(i, p); i = p } else { break }
        }
    }

    mutating func pop() -> T? {
        guard !a.isEmpty else { return nil }
        let top = a[0]
        let last = a.removeLast()
        if !a.isEmpty {
            a[0] = last
            var i = 0
            while true {
                let l = 2 * i + 1, r = l + 1
                var m = i
                if l < a.count && a[l] < a[m] { m = l }
                if r < a.count && a[r] < a[m] { m = r }
                if m == i { break }
                a.swapAt(i, m)
                i = m
            }
        }
        return top
    }
}
