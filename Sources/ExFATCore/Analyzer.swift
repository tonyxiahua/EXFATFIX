import Foundation

public enum WrapVerdict: String, Codable {
    case fileOverwritten      // a file owns the place macOS used, and folder entries are now inside that file
    case fileUntouched        // a file owns the place, nothing was written into it
    case aliasDirectory       // another folder owns the place: on the Mac the two folders share content
    case systemStructure      // the place is the allocation bitmap / up-case table / root folder
    case freeWithEntries      // nobody owns the place, but macOS wrote folder entries there
    case freeEmpty            // nobody owns the place, nothing there
    case beforeHeap           // the place lies before the data area (boot sectors / FAT)
}

public struct WrapFinding: Codable {
    public var dirPath: String
    public var dirView: Side
    public var dirCluster: UInt32
    public var wrappedCluster: UInt32?
    public var verdict: WrapVerdict
    public var macEntryNames: [String]
    public var ownerPath: String?
    public var ownerSize: UInt64?
    public var damageOffset: UInt64?       // byte position inside the owner file where folder entries were written
    public var damageLength: Int?
}

public enum MacOnlyStatus: String, Codable {
    case overwritten          // every cluster now belongs to other files: the content is gone
    case partlyOverwritten
    case intact               // clusters still reserved and owned by nobody else: content should be intact
    case unprotected          // owned by nobody, but marked free: intact until something new is written
    case empty
    case folder
}

public struct MacOnlyItem: Codable {
    public var path: String
    public var isDirectory: Bool
    public var size: UInt64
    public var modified: Double
    public var status: MacOnlyStatus
    public var overwrittenBy: [String]
    /// The Mac shows one and the same file at this path and at that one: nothing is hidden and nothing lost.
    public var sameAs: String? = nil
}

public struct HiddenItem: Codable {
    public var path: String
    public var isDirectory: Bool
    public var size: UInt64
    public var modified: Double
}

public struct ClusterRange: Codable {
    public var start: UInt32
    public var count: UInt64
}

public struct Crosslink: Codable {
    public var a: String
    public var b: String
    public var clusters: UInt64
}

public struct Consistency: Codable {
    public var allocatedClusters: UInt64 = 0
    public var referencedClusters: UInt64 = 0
    public var orphanClusters: UInt64 = 0           // reserved, but no entry (true view) uses them
    public var orphanRuns: [ClusterRange] = []        // largest first, capped
    public var badClusters: UInt64 = 0                // of the orphans: marked as bad spots by whoever formatted the disk
    public var tailClusters: UInt64 = 0               // of the orphans: room behind the end of a file that some program kept for it
    public var unclaimedClusters: UInt64 = 0          // the other orphans, not used by what only the Mac sees either
    public var unallocatedReferences: UInt64 = 0      // used by an entry, but marked free
    public var unallocatedExamples: [String] = []
    public var crosslinkedClusters: UInt64 = 0
    public var crosslinks: [Crosslink] = []
    public var chainProblems: [String] = []           // of files; 200 at most
    public var chainProblemCount = 0
}

/// Cluster ownership in the true view and everything derived from it (port of analyze_dualwalk2 + wrap_check).
public final class Analyzer {
    public let vol: ExFATVolume
    public let items: [Item]

    struct Seg { var start: UInt64; var end: UInt64; var owner: Int32 }   // end exclusive; owner <0: system
    private var cover: [Seg] = []                                         // true view
    private var macCover: [Seg] = []                                      // what only the Mac sees

    public private(set) var consistency = Consistency()
    public private(set) var wrapFindings: [WrapFinding] = []
    public private(set) var macOnly: [MacOnlyItem] = []
    public private(set) var hidden: [HiddenItem] = []
    public private(set) var freeBelowLine: UInt64 = 0       // clusters
    public private(set) var freeAboveLine: UInt64 = 0

    public init(volume: ExFATVolume, items: [Item]) {
        vol = volume
        self.items = items
    }

    func ownerName(_ o: Int32) -> String {
        switch o {
        case -1: return "（系统：空间占用表）"
        case -2: return "（系统：大小写对照表）"
        case -3: return "（系统：根目录）"
        default: return items[Int(o)].path
        }
    }

    /// What has become of the content of an item that only the Mac sees.
    public private(set) var macStatus: [Int: MacOnlyStatus] = [:]          // by its place in `items`
    /// Files and folders that do not have their clusters for themselves, and who else uses them or wrote into them (3 at most): what is
    /// read there may be the other's.
    public private(set) var sharedWith: [Int: [String]] = [:]              // by the place in `items`

    private func share(_ o: Int32, with name: String) {
        guard o >= 0 else { return }
        let names = sharedWith[Int(o)] ?? []
        if names.count < 3 && !names.contains(name) { sharedWith[Int(o)] = names + [name] }
    }

    private func clash(_ a: Int32, _ b: Int32) {
        share(a, with: ownerName(b))
        share(b, with: ownerName(a))
    }

    /// One file that is listed twice: in two folders that the Mac takes for one, or before and after the Mac changed its size.
    private func isSame(_ a: Item, _ b: Item) -> Bool {
        func name(_ s: String) -> Substring { s[(s.lastIndex(of: "/").map { s.index(after: $0) } ?? s.startIndex)...] }
        return a.first == b.first && a.isDirectory == b.isDirectory && (a.path == b.path || (a.size == b.size && name(a.path) == name(b.path)))
    }

    /// Lays the pieces side by side.  Clusters that two of them claim stay with the first one, and `both` is told.
    private static func lay(_ segs: inout [Seg], both: (Int32, Int32, UInt64) -> Void) -> [Seg] {
        segs.sort { $0.start != $1.start ? $0.start < $1.start : $0.end != $1.end ? $0.end > $1.end : $0.owner < $1.owner }
        var out: [Seg] = []
        out.reserveCapacity(segs.count)
        for r in segs {
            var s = r.start
            if let last = out.last, s < last.end {
                both(last.owner, r.owner, min(r.end, last.end) - s)
                s = last.end
            }
            if s < r.end { out.append(Seg(start: s, end: r.end, owner: r.owner)) }
        }
        return out
    }

    /// `deleted`: folders that are gone, but may have left something in other files (`Walker.deletedHighDirs`).
    public func run(highDirs: [HighDirectory], deleted: [HighDirectory] = []) throws {
        let cs = UInt64(vol.clusterSize), nClusters = UInt64(vol.clusterCount)
        func trouble(_ what: String) {
            consistency.chainProblemCount += 1
            if consistency.chainProblems.count < 200 { consistency.chainProblems.append(what) }
        }

        // ---- who owns which cluster ----
        var owned: [Seg] = [], macOwned: [Seg] = []
        owned.reserveCapacity(items.count + 16)
        var tails: [(owner: Int32, next: UInt32)] = []          // files and tables whose chain goes on behind their end (an empty one: all of it)
        var unknown: UInt64 = 0                                 // clusters that files have somewhere: their chains run through a hole in the FAT
        func own(_ runs: [ExFATVolume.Run], _ o: Int32, _ segs: inout [Seg]) {
            for r in runs { segs.append(Seg(start: UInt64(r.start), end: UInt64(r.start) + UInt64(r.count), owner: o)) }
        }
        for (i, it) in items.enumerated() {
            let (runs, prob) = vol.runs(of: it)
            if it.view == .macOnly { own(runs, Int32(i), &macOwned) } else { own(runs, Int32(i), &owned) }
            if it.isDirectory { continue }                      // what is wrong with a folder the Walker has said
            let end = runs.last.map { $0.start + ($0.count - 1) } ?? 0
            if let p = prob, it.view != .macOnly, end == 0 || !vol.isMoving(end) { trouble("\(it.path)：\(p)") }
            if it.noFatChain || (end == 0 && it.size > 0) { continue }
            let next = it.size > 0 ? vol.fat[Int(end)] : it.first
            if prob == nil { if vol.isValid(next) { tails.append((Int32(i), next)) } }
            else if !vol.isKnown(end) { unknown += vol.clusters(for: it.size) - runs.reduce(0) { $0 + UInt64($1.count) } }
        }
        for (o, runs, problem) in [(Int32(-1), vol.bitmapRuns, vol.bitmapProblem), (-2, vol.upcaseRuns, vol.upcaseProblem)] {
            own(runs, o, &owned)
            if let p = problem { trouble("\(ownerName(o))：\(p)") }
            else if let r = runs.last, vol.isValid(vol.fat[Int(r.start + (r.count - 1))]) { tails.append((o, vol.fat[Int(r.start + (r.count - 1))])) }
        }
        own(vol.rootRuns, -3, &owned)

        struct Pair: Hashable { var a: Int32; var b: Int32 }
        var xl: [Pair: UInt64] = [:]
        cover = Self.lay(&owned) { a, b, n in
            consistency.crosslinkedClusters += n
            xl[Pair(a: a, b: b), default: 0] += n
            clash(a, b)
        }
        consistency.crosslinks = xl.sorted { $0.value != $1.value ? $0.value > $1.value : $0.key.b < $1.key.b }.prefix(100).map {
            Crosslink(a: ownerName($0.key.a), b: ownerName($0.key.b), clusters: $0.value)
        }
        macCover = Self.lay(&macOwned) { a, b, _ in if !isSame(items[Int(a)], items[Int(b)]) { clash(a, b) } }

        // ---- reserved (bitmap) vs used (entries) ----
        var ref = [UInt8](repeating: 0, count: vol.bitmap.count)
        for s in cover {
            setBits(&ref, s.start - 2, s.end - 2)
            consistency.referencedClusters += s.end - s.start
        }
        // what only the Mac sees is reserved too, but has no entry in the true view; the same with room behind the end of a file
        var known = [UInt8](repeating: 0, count: vol.bitmap.count)
        for s in macCover { setBits(&known, s.start - 2, s.end - 2) }
        func item(_ o: Int32) -> Item? { o < 0 ? nil : items[Int(o)] }
        func rank(_ it: Item?) -> Int { (it?.view == .macOnly ? 2 : 0) + (it?.size == 0 ? 1 : 0) }        // the surest first
        for (o, next) in (0 ... 3).flatMap({ k in tails.filter { rank(item($0.owner)) == k } }) {
            let it = item(o)
            var c = next, n: UInt64 = 0
            while vol.isValid(c), (ref[Int(c - 2) >> 3] | known[Int(c - 2) >> 3]) & (1 << UInt8((c - 2) & 7)) == 0 {
                known[Int(c - 2) >> 3] |= 1 << UInt8((c - 2) & 7)
                if vol.isAllocated(c) { n += 1 }
                c = vol.fat[Int(c)]
            }
            consistency.tailClusters += n
            // a little room behind the end is normal, above all in files that the system keeps open; more than that is not
            if it?.view == .macOnly || vol.isMoving(next) { continue }           // (for the first kind: see below)
            if n == 0 && it?.size == 0 { continue }             // it only once had a place
            if vol.isValid(c) {                                 // in the chain, or in such room, of another one
                let other = owner(of: c, in: cover) ?? owner(of: c, in: macCover)
                trouble("\(ownerName(o))：簇链在结尾之后又" + (other == o ? "绕回了前面" : "接到了\(other.map { "“\(ownerName($0))”" } ?? "别的文件")上"))
            } else if n > 4 && n * cs > (it == nil ? 128 << 10 : it!.isSystem ? 16 << 20 : 0) {
                trouble("\(ownerName(o))：它后面还连着 \(humanBytes(n * cs))，长度可能记错了（这里按记录的长度来看）")
            }
        }
        // where the map is not known, or was changing just then, there is nothing to be found
        var map = vol.bitmap
        for g in vol.bitmapGaps { for k in Int(g.lowerBound / 8) ..< Int((g.upperBound + 7) / 8) { map[k] = ref[k] } }
        for (k, m) in vol.moving.enumerated() where m != 0 { map[k] = map[k] & ~m | ref[k] & m }

        var orphanRuns: [ClusterRange] = []
        var runStart: UInt64? = nil
        var unallocShown = 0
        let fullBytes = Int(nClusters / 8)
        func orphan(_ bit: UInt64) {
            consistency.orphanClusters += 1
            if known[Int(bit >> 3)] & (1 << UInt8(bit & 7)) != 0 { return }
            if vol.fat[Int(bit) + 2] == 0xFFFF_FFF7 { consistency.badClusters += 1 } else { consistency.unclaimedClusters += 1 }
        }
        func handle(bit: UInt64, alloc: Bool, used: Bool) {
            if alloc { consistency.allocatedClusters += 1 }
            if alloc && !used {
                orphan(bit)
                if runStart == nil { runStart = bit }
            } else if let s = runStart {
                orphanRuns.append(ClusterRange(start: UInt32(s + 2), count: bit - s)); runStart = nil
            }
            if used && !alloc {
                consistency.unallocatedReferences += 1
                if unallocShown < 20, let o = owner(of: UInt32(bit + 2), in: cover) {
                    consistency.unallocatedExamples.append(ownerName(o)); unallocShown += 1
                }
            }
        }
        var byte = 0
        while byte < fullBytes {
            let a = map[byte], u = ref[byte]
            if a == u && runStart == nil {                      // fast path: nothing to note in these 8 clusters
                consistency.allocatedClusters += UInt64(a.nonzeroBitCount)
                byte += 1
                continue
            }
            if a == 0xFF && u == 0 && runStart != nil {         // fast path inside a long orphan run
                consistency.allocatedClusters += 8
                for k in 0 ..< 8 { orphan(UInt64(byte * 8 + k)) }
                byte += 1
                continue
            }
            for k in 0 ..< 8 {
                handle(bit: UInt64(byte * 8 + k), alloc: a & (1 << UInt8(k)) != 0, used: u & (1 << UInt8(k)) != 0)
            }
            byte += 1
        }
        var bit = UInt64(fullBytes * 8)
        while bit < nClusters {
            let i = Int(bit >> 3), k = UInt8(bit & 7)
            handle(bit: bit, alloc: map[i] & (1 << k) != 0, used: ref[i] & (1 << k) != 0)
            bit += 1
        }
        if let s = runStart { orphanRuns.append(ClusterRange(start: UInt32(s + 2), count: nClusters - s)) }
        orphanRuns.sort { $0.count > $1.count }
        consistency.orphanRuns = Array(orphanRuns.prefix(100))
        consistency.unallocatedExamples = Array(Set(consistency.unallocatedExamples)).sorted()
        // what belongs to files that could not be followed is not lost: that it is not known has been said
        consistency.unclaimedClusters -= min(consistency.unclaimedClusters, unknown)

        // ---- free space either side of the 16 TiB line ----
        let lineBit = vol.lineCluster.map { min(UInt64($0) - 2, nClusters) } ?? nClusters
        freeBelowLine = free(0, lineBit)
        freeAboveLine = free(lineBit, nClusters)

        // ---- where macOS put the folders that lie beyond 16 TiB ----
        var looked = Set<UInt32>()
        for hd in highDirs {
            for c in hd.highClusters where looked.insert(c).inserted { wrapFindings.append(try finding(hd, c, deleted: false).found) }
        }
        // folders that were deleted since: only what they left behind in somebody else's place counts.  The same with folders that only
        // the Mac had and whose entry is lost: their space beyond the line is still marked as used (the smallest pieces first, 1 GiB at most)
        var gone = deleted, lost: [UInt32] = [], looks = 4096
        let most = min(looks, (1 << 30) / vol.clusterSize)
        for run in orphanRuns.reversed() where lost.count < most && UInt64(run.start) + run.count > lineBit + 2 {
            let a = max(UInt64(run.start), lineBit + 2)
            for c in a ..< min(UInt64(run.start) + run.count, a + 4096) where vol.fat[Int(c)] != 0xFFFF_FFF7 && known[Int(c - 2) >> 3] & (1 << UInt8((c - 2) & 7)) == 0 {
                lost.append(UInt32(c))
            }
        }
        if !lost.isEmpty { gone.insert(HighDirectory(lost: Array(lost.prefix(most))), at: 0) }
        while let hd = gone.popLast() {
            if vol.device.shouldStop() { throw Trouble.stopped }
            if hd.highClusters.isEmpty {                        // it was below the line itself; was there one in it that was not?
                let c = hd.firstCluster
                if looks == 0 || owner(of: c, in: cover) != nil || owner(of: c, in: macCover) != nil || !looked.insert(c).inserted { continue }
                looks -= 1
                let was = DirectoryParser.scan(try vol.device.readOrZeros(at: vol.offset(of: c), count: min(vol.clusterSize, 65536)).data, everywhere: true)
                gone += (was.entries + was.deleted).compactMap { HighDirectory(deleted: $0, path: hd.path + "/" + $0.name, view: hd.view, vol) }
                continue
            }
            for c in hd.highClusters where looked.insert(c).inserted {
                let (f, sets) = try finding(hd, c, deleted: true)
                let isDamage = f.verdict == .fileOverwritten || f.verdict == .beforeHeap || (f.verdict == .systemStructure && f.ownerPath != ownerName(-3))
                if isDamage && !f.macEntryNames.isEmpty { wrapFindings.append(f) }
                gone += sets.compactMap { HighDirectory(deleted: $0, path: hd.path + "/" + $0.name, view: hd.view, vol) }
            }
        }

        // ---- items only the Mac sees: is their content still there? ----
        for (i, it) in items.enumerated() where it.view == .macOnly {
            var m = MacOnlyItem(path: it.path, isDirectory: it.isDirectory, size: it.size, modified: it.modified,
                                status: it.isDirectory ? .folder : .empty, overwrittenBy: [])
            if it.isDirectory {
                // a file lies there now: what was in the folder is gone
                if let o = owner(of: it.first, in: cover), o != -3, o < 0 || !items[Int(o)].isDirectory {
                    m.status = .overwritten
                    m.overwrittenBy = [ownerName(o)]
                }
            } else if it.size > 0 {
                let (runs, problem) = vol.runs(of: it)
                var total: UInt64 = 0, taken: UInt64 = 0, unused: UInt64 = 0
                for r in runs {
                    let s0 = UInt64(r.start), e0 = s0 + UInt64(r.count)
                    total += e0 - s0
                    for (s, e, o) in segments(from: s0, to: e0) {
                        if o >= 0 && isSame(items[Int(o)], it) {
                            if items[Int(o)].path != it.path { m.sameAs = items[Int(o)].path }
                            continue
                        }
                        taken += e - s
                        share(Int32(i), with: ownerName(o))
                    }
                    unused += free(s0 - 2, e0 - 2)
                }
                // also: a Mac-only file on the same clusters (one of the two has lost its content), a folder that the Mac wrote into this one
                m.overwrittenBy = (sharedWith[i] ?? []).sorted()
                if taken == total { m.status = .overwritten }
                else if !m.overwrittenBy.isEmpty || problem != nil { m.status = .partlyOverwritten }
                else if unused > 0 { m.status = .unprotected }
                else { m.status = .intact }
                if let p = problem, m.status != .overwritten || runs.isEmpty { trouble("\(it.path)：\(p)") }
            }
            macOnly.append(m)
            macStatus[i] = m.status
        }

        // ---- items the Mac cannot see ----
        for it in items where it.view == .trueOnly {
            hidden.append(HiddenItem(path: it.path, isDirectory: it.isDirectory, size: it.size, modified: it.modified))
        }
    }

    /// What is at the place that the Mac uses for cluster `c` of a folder, and the entry sets found there.
    private func finding(_ hd: HighDirectory, _ c: UInt32, deleted: Bool) throws -> (found: WrapFinding, sets: [DirEntry]) {
        let place = vol.wrappedOffset(of: c)
        var f = WrapFinding(dirPath: hd.path, dirView: hd.view, dirCluster: c, wrappedCluster: vol.wrappedCluster(of: c), verdict: .beforeHeap,
                            macEntryNames: [], ownerPath: nil, ownerSize: nil, damageOffset: nil, damageLength: nil)
        if f.wrappedCluster == nil && !deleted { return (f, []) }
        // an entry that was deleted again is still there: the bytes of the file are no longer what they were
        let scan = DirectoryParser.scan(try vol.device.readOrZeros(at: place, count: vol.clusterSize).data, everywhere: true)
        let all = scan.entries + scan.deleted
        var names = all
        if let w = f.wrappedCluster {
            if let o = owner(of: w, in: cover) ?? owner(of: w, in: macCover) {
                f.ownerPath = ownerName(o)
                if o < 0 { f.verdict = .systemStructure } else if items[Int(o)].isDirectory {
                    f.verdict = .aliasDirectory
                    f.ownerSize = items[Int(o)].size
                    names = scan.entries
                } else {
                    let it = items[Int(o)]
                    f.ownerSize = it.size
                    let base = vol.offsetInFile(first: it.first, size: it.size, noFatChain: it.noFatChain, cluster: w) ?? 0
                    // not those behind the end of the file; and old ones only where the file has data at all
                    let inside = scan.entries.filter { base + UInt64($0.slot * 32) < it.size } + scan.deleted.filter { base + UInt64($0.slot * 32) < it.valid }
                    f.verdict = inside.isEmpty ? .fileUntouched : .fileOverwritten
                    if let span = DirectoryParser.entrySpan(inside) {
                        f.damageOffset = base + UInt64(span.start)
                        f.damageLength = Int(min(UInt64(span.length), it.size - f.damageOffset!))
                    }
                    names = inside
                    if !inside.isEmpty { share(o, with: hd.path) }
                }
            } else {
                f.verdict = scan.entries.isEmpty ? .freeEmpty : .freeWithEntries
                names = scan.entries
            }
        }
        f.macEntryNames = Array(names.prefix(12).map { $0.name })
        return (f, all)
    }

    /// Clusters that the map calls free, of those with the bits [a, b); what it could not tell is not among them.
    private func free(_ a: UInt64, _ b: UInt64) -> UInt64 {
        b - a - countBits(vol.bitmap, a, b) - vol.bitmapGaps.reduce(0) { $0 + UInt64($1.clamped(to: a ..< b).count) }
    }

    /// Owner of one cluster, nil = nobody.
    private func owner(of c: UInt32, in cover: [Seg]) -> Int32? {
        let x = UInt64(c)
        var lo = 0, hi = cover.count
        while lo < hi {
            let mid = (lo + hi) / 2
            if cover[mid].start <= x { lo = mid + 1 } else { hi = mid }
        }
        guard lo > 0 else { return nil }
        let s = cover[lo - 1]
        return x < s.end ? s.owner : nil
    }

    /// The owned pieces inside [a, b) (true view).
    func segments(from a: UInt64, to b: UInt64) -> [(UInt64, UInt64, Int32)] {
        var lo = 0, hi = cover.count
        while lo < hi {
            let mid = (lo + hi) / 2
            if cover[mid].end <= a { lo = mid + 1 } else { hi = mid }
        }
        var out: [(UInt64, UInt64, Int32)] = []
        var i = lo
        while i < cover.count && cover[i].start < b {
            let s = max(cover[i].start, a), e = min(cover[i].end, b)
            if s < e { out.append((s, e, cover[i].owner)) }
            i += 1
        }
        return out
    }
}

/// Sets bits [a, b) of a little-endian bit array.
func setBits(_ bits: inout [UInt8], _ a: UInt64, _ b: UInt64) {
    var i = a
    while i < b && i & 7 != 0 { bits[Int(i >> 3)] |= 1 << UInt8(i & 7); i += 1 }
    while i + 8 <= b { bits[Int(i >> 3)] = 0xFF; i += 8 }
    while i < b { bits[Int(i >> 3)] |= 1 << UInt8(i & 7); i += 1 }
}

/// Number of set bits in [a, b).
func countBits(_ bits: [UInt8], _ a: UInt64, _ b: UInt64) -> UInt64 {
    guard a < b else { return 0 }
    var n: UInt64 = 0
    var i = a
    while i < b && i & 7 != 0 { if bits[Int(i >> 3)] & (1 << UInt8(i & 7)) != 0 { n += 1 }; i += 1 }
    while i + 64 <= b {
        let base = Int(i >> 3)
        var w: UInt64 = 0
        for k in 0 ..< 8 { w |= UInt64(bits[base + k]) << UInt64(8 * k) }
        n += UInt64(w.nonzeroBitCount)
        i += 64
    }
    while i + 8 <= b { n += UInt64(bits[Int(i >> 3)].nonzeroBitCount); i += 8 }
    while i < b { if bits[Int(i >> 3)] & (1 << UInt8(i & 7)) != 0 { n += 1 }; i += 1 }
    return n
}
