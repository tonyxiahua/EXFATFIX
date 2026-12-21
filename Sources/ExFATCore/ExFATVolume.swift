import Foundation

/// The fields of the exFAT boot sector this tool needs.
public struct BootInfo: Codable {
    public var volumeLengthSectors: UInt64
    public var fatOffsetSectors: UInt32
    public var fatLengthSectors: UInt32
    public var heapOffsetSectors: UInt32
    public var clusterCount: UInt32
    public var rootCluster: UInt32
    public var serial: UInt32
    public var revision: UInt16
    public var volumeFlags: UInt16
    public var bytesPerSectorShift: UInt8
    public var sectorsPerClusterShift: UInt8
    public var numberOfFats: UInt8
    public var percentInUse: UInt8

    public var bytesPerSector: Int { 1 << Int(bytesPerSectorShift) }
    public var clusterSize: Int { bytesPerSector << Int(sectorsPerClusterShift) }
    public var heapByte: UInt64 { UInt64(heapOffsetSectors) << UInt64(bytesPerSectorShift) }
    public var fatByte: UInt64 { UInt64(fatOffsetSectors) << UInt64(bytesPerSectorShift) }
    public var volumeBytes: UInt64 {
        let (n, over) = volumeLengthSectors.multipliedReportingOverflow(by: UInt64(bytesPerSector))
        return over ? .max : n
    }

    public init(sector b: [UInt8]) throws {
        guard b.count >= 512, Array(b[3 ..< 11]) == Array("EXFAT   ".utf8) else {
            throw DoctorError.invalid("not an exFAT boot sector")
        }
        volumeLengthSectors = le64(b, 72)
        fatOffsetSectors = le32(b, 80)
        fatLengthSectors = le32(b, 84)
        heapOffsetSectors = le32(b, 88)
        clusterCount = le32(b, 92)
        rootCluster = le32(b, 96)
        serial = le32(b, 100)
        revision = le16(b, 104)
        volumeFlags = le16(b, 106)
        bytesPerSectorShift = b[108]
        sectorsPerClusterShift = b[109]
        numberOfFats = b[110]
        percentInUse = b[112]
        guard (9 ... 12).contains(bytesPerSectorShift), Int(bytesPerSectorShift) + Int(sectorsPerClusterShift) <= 25,
              clusterCount > 0, rootCluster >= 2, UInt64(rootCluster) <= UInt64(clusterCount) + 1,
              fatLengthSectors > 0, heapOffsetSectors > fatOffsetSectors else {
            throw DoctorError.invalid("exFAT boot sector has impossible values")
        }
    }
}

/// One exFAT volume read through a `RawDevice` (so: read-only).
///
/// Cluster numbers follow the exFAT convention: the first cluster of the heap is number 2.  Nothing that stands on the disk is
/// believed blindly: a damaged disk can hold any number.
public final class ExFATVolume {
    /// macOS' exFAT driver does directory I/O at byte offsets >= 2^44 (16 TiB) at the wrong place.
    public static let wrapBytes: UInt64 = 1 << 44
    /// A folder cannot have more than 256 MiB of entries.
    public static let maxFolderBytes: UInt64 = 256 << 20

    public struct Run: Codable, Equatable {
        public var start: UInt32
        public var count: UInt32
        public init(start: UInt32, count: UInt32) { self.start = start; self.count = count }
    }

    public let device: RawDevice
    public let boot: BootInfo
    /// Clusters by the boot sector - as far as the allocation table has room for them - and those that are really there.
    private let claimed: UInt32
    public let clusterCount: UInt32
    public private(set) var fat: [UInt32] = []
    public private(set) var bitmap: [UInt8] = []
    public private(set) var bitmapCluster: UInt32 = 0
    public private(set) var bitmapLength: UInt64 = 0
    public private(set) var upcaseCluster: UInt32 = 0
    public private(set) var upcaseLength: UInt64 = 0
    public private(set) var volumeLabel = ""
    public private(set) var rootRuns: [Run] = []
    private var isRootWhole = true
    /// Parts of the table (by cluster) and of the bitmap (by bit: cluster - 2) that are not known; they hold zeros.
    public private(set) var fatGaps: [Range<UInt64>] = []
    public private(set) var bitmapGaps: [Range<UInt64>] = []
    /// What could not be looked at, or not as a whole, in words for people: with anything in here no disk may be called fine.
    public private(set) var incomplete: [String] = []
    /// Clusters that something was done with while the disk was looked at (`lookAgain`), one bit each, like the map.
    public private(set) var moving: [UInt8] = []

    public init(device: RawDevice) throws {
        self.device = device
        let s = try device.readFirmly(at: 0, count: 512)
        let b: BootInfo
        do { b = try BootInfo(sector: s) } catch { throw DoctorError.notExFAT(device.path) }
        boot = b
        let cs = UInt64(b.clusterSize), room = min((b.heapByte - b.fatByte) / 4, 0xFFFF_FFF7)        // links that the table has room for
        guard room > 2 else { throw DoctorError.notExFAT(device.path) }
        claimed = UInt32(min(UInt64(b.clusterCount), room - 2))
        let end = b.heapByte + UInt64(claimed) * cs, there = try device.reach(end)
        guard there >= b.heapByte + cs else { throw DoctorError.invalid("这块盘（或镜像）太短：后面放文件的部分都没有") }
        clusterCount = UInt32(min(UInt64(claimed), (there - b.heapByte) / cs))
        if claimed < b.clusterCount || UInt64(b.fatLengthSectors) * UInt64(b.bytesPerSector) < (UInt64(claimed) + 2) * 4 || end > b.volumeBytes {
            incomplete.append("盘开头记的几个大小互相对不上" + (claimed < b.clusterCount ? "：只看了分配表管得到的 \(claimed) 簇" : ""))
        }
        if there < end { incomplete.append("这块盘（或镜像）只读得到前 \(humanBytes(there))，它的文件系统却有 \(humanBytes(end))：后面的都没看到") }
    }

    public var clusterSize: Int { boot.clusterSize }
    /// The most that one file can have.
    public var capacity: UInt64 { UInt64(clusterCount) * UInt64(clusterSize) }
    public var lastCluster: UInt32 { clusterCount + 1 }
    public func isValid(_ c: UInt32) -> Bool { c >= 2 && c <= lastCluster }
    public func offset(of c: UInt32) -> UInt64 { boot.heapByte + UInt64(c - 2) * UInt64(clusterSize) }
    /// The clusters that so many bytes take, 1 at least.
    public func clusters(for bytes: UInt64) -> UInt64 { bytes == 0 ? 1 : (bytes - 1) / UInt64(clusterSize) + 1 }

    /// First cluster that starts at or beyond 16 TiB; nil when the whole volume lies below that line.
    public var lineCluster: UInt32? {
        let w = Self.wrapBytes
        if boot.heapByte >= w { return 2 }
        let c = 2 + clusters(for: w - boot.heapByte)
        return c <= UInt64(claimed) + 1 ? UInt32(c) : nil
    }

    public var bytesBeyondLine: UInt64 { lineCluster.map { (UInt64(claimed) + 2 - UInt64($0)) * UInt64(clusterSize) } ?? 0 }

    public func isHigh(_ c: UInt32) -> Bool { offset(of: c) >= Self.wrapBytes }

    /// Where the macOS driver really reads/writes directory cluster `c` (its offset modulo 2^44).
    public func wrappedOffset(of c: UInt32) -> UInt64 { offset(of: c) % Self.wrapBytes }

    /// The cluster holding that place, or nil when it falls before the cluster heap (boot area, FAT).
    public func wrappedCluster(of c: UInt32) -> UInt32? {
        let w = wrappedOffset(of: c)
        if w < boot.heapByte { return nil }
        let k = (w - boot.heapByte) / UInt64(clusterSize)
        return UInt32(k + 2)
    }

    // MARK: metadata

    /// Loads the whole FAT into memory (4 bytes per cluster: 275 MB for an 18 TB disk with 256 KiB clusters).
    public func loadFAT(progress: ((Double) -> Void)? = nil) throws {
        let want = (Int(clusterCount) + 2) * 4
        var table = [UInt32](repeating: 0, count: Int(clusterCount) + 2)
        var done = 0, lost = 0
        fatGaps = []
        try table.withUnsafeMutableBytes { tp in
            while done < want {
                if device.shouldStop() { throw Trouble.stopped }
                let at = boot.fatByte + UInt64(done), n = min(want - done, 16 << 20)
                let (data, gaps) = try device.readOrZeros(at: at, count: n)
                data.withUnsafeBytes { tp.baseAddress!.advanced(by: done).copyMemory(from: $0.baseAddress!, byteCount: n) }
                for g in gaps {
                    let a = g.offset - boot.fatByte
                    fatGaps.append(a / 4 ..< (a + UInt64(g.length) + 3) / 4)
                    lost += g.length
                }
                done += n
                progress?(Double(done) / Double(want))
            }
        }
        fat = table
        if lost > 0 { incomplete.append("分配表有 \(humanBytes(UInt64(lost))) 读不出：经过那一段的文件，后半截在哪里不知道") }
    }

    /// Reads the root directory, the allocation bitmap, the up-case table position and the volume label.
    /// Needs the FAT (`loadFAT`) first.
    public func loadMetadata() throws {
        let (runs, problem) = folderRuns(first: boot.rootCluster, size: nil, noFatChain: false)
        rootRuns = runs
        isRootWhole = problem == nil
        bitmapCluster = 0
        slots: for c in rootRuns.lazy.flatMap({ $0.start ..< $0.start + $0.count }) {
            let (root, gaps) = try readFolder(at: offset(of: c), count: clusterSize)
            if !gaps.isEmpty { isRootWhole = false }
            for i in stride(from: 0, to: root.count - 31, by: 32) {
                let t = root[i]
                if t == 0x00 { break slots }
                if t == 0x81 && root[i + 1] & 1 == 0 && bitmapCluster == 0 {
                    bitmapCluster = le32(root, i + 20)
                    bitmapLength = le64(root, i + 24)
                } else if t == 0x82 {
                    upcaseCluster = le32(root, i + 20)
                    upcaseLength = le64(root, i + 24)
                } else if t == 0x83 {
                    let n = min(Int(root[i + 1]), 11)
                    var units: [UInt16] = []
                    for k in 0 ..< n { units.append(le16(root, i + 2 + 2 * k)) }
                    volumeLabel = String(decoding: units, as: UTF16.self)
                }
            }
        }
        (bitmap, bitmapGaps) = try readMap()
        let lost = bitmapGaps.reduce(0) { $0 + UInt64($1.count) }
        if lost == UInt64(clusterCount) {
            incomplete.append("找不到空间占用表，或读不出：有没有丢失的文件，查不了")
        } else if lost > 0 {
            incomplete.append("空间占用表没读全（缺的一段管着 \(humanBytes(lost * UInt64(clusterSize)))）：那里有没有丢失的文件，查不了")
        }
    }

    /// The map of what is in use: as much of it as the volume needs, whatever length its entry in the root folder gives (that
    /// entry has no checksum).  What cannot be read is zeros, and in `gaps`.
    private func readMap() throws -> (bits: [UInt8], gaps: [Range<UInt64>]) {
        let need = (Int(clusterCount) + 7) / 8
        var bits: [UInt8] = [], gaps: [Range<UInt64>] = []
        bits.reserveCapacity(need)
        func unknown(_ a: Int, _ b: Int) { gaps.append(UInt64(a) * 8 ..< min(UInt64(b) * 8, UInt64(clusterCount))) }
        for r in runs(first: bitmapCluster, length: UInt64(need), noFatChain: false).runs {
            var at = offset(of: r.start)
            let end = at + UInt64(r.count) * UInt64(clusterSize)
            while at < end && bits.count < need {
                let n = min(Int(min(end - at, 16 << 20)), need - bits.count), a = bits.count
                let (data, bad) = try device.readOrZeros(at: at, count: n)
                bits += data
                for g in bad { unknown(a + Int(g.offset - at), a + Int(g.offset - at) + g.length) }
                at += UInt64(n)
            }
        }
        if bits.count < need {
            unknown(bits.count, need)
            bits += [UInt8](repeating: 0, count: need - bits.count)
        }
        return (bits, gaps)
    }

    /// Reads the FAT and the map once more, after the folders, and notes in `moving` what is not the same any more.  macOS writes to a
    /// mounted disk at any time: a file that came or grew since the first look fits neither of the two, and that is no damage.
    /// True if there is any.  (Parts that cannot be read count as unchanged.)
    func lookAgain() throws -> Bool {
        moving = [UInt8](repeating: 0, count: bitmap.count)
        let want = fat.count * 4, block = 4096
        for at in stride(from: 0, to: want, by: 16 << 20) {
            if device.shouldStop() { throw Trouble.stopped }
            let n = min(want - at, 16 << 20)
            guard let new = try? device.read(at: boot.fatByte + UInt64(at), count: n), new.count == n else { continue }
            for o in stride(from: 0, to: n, by: block) {
                let m = min(block, n - o)
                if fat.withUnsafeBytes({ a in new.withUnsafeBytes { b in memcmp(a.baseAddress! + at + o, b.baseAddress! + o, m) == 0 } }) { continue }
                for k in stride(from: o, to: o + m, by: 4) where le32(new, k) != fat[(at + k) / 4] && isKnown(UInt32((at + k) / 4)) && at + k >= 8 {
                    setBits(&moving, UInt64((at + k) / 4 - 2), UInt64((at + k) / 4 - 1))
                }
            }
        }
        let (now, gaps) = try readMap()
        for k in now.indices where now[k] != bitmap[k] && !(gaps + bitmapGaps).contains(where: { $0.contains(UInt64(k) * 8) }) { moving[k] |= now[k] ^ bitmap[k] }
        return moving.contains { $0 != 0 }
    }

    func isMoving(_ c: UInt32) -> Bool { !moving.isEmpty && countBits(moving, UInt64(c) - 2, UInt64(c) - 1) == 1 }

    /// The clusters that the two tables need: by their chains, or - should those be broken - in one piece, as every formatter makes them.
    public var bitmapRuns: [Run] { table(bitmapCluster, mapBytes) }
    public var upcaseRuns: [Run] { table(upcaseCluster, min(upcaseLength, 128 << 10)) }
    var upcaseProblem: String? {
        if upcaseCluster == 0 { return isRootWhole ? "根目录里没有它的记录" : nil }
        return runs(first: upcaseCluster, length: upcaseLength, noFatChain: false).problem
    }
    /// The length that the map has to have - of the whole disk, be a part of it not there.
    private var mapBytes: UInt64 { (UInt64(claimed) + 7) / 8 }
    var bitmapProblem: String? {
        if bitmapCluster == 0 { return nil }                   // not found: that is in `incomplete`
        if bitmapLength < mapBytes { return "它的长度记错了（\(bitmapLength) 字节，这块盘要 \(mapBytes) 字节）" }
        return runs(first: bitmapCluster, length: bitmapLength, noFatChain: false).problem
    }

    private func table(_ first: UInt32, _ length: UInt64) -> [Run] {
        let (chain, problem) = runs(first: first, length: length, noFatChain: false)
        return problem == nil ? chain : runs(first: first, length: length, noFatChain: true).runs
    }

    public func isAllocated(_ c: UInt32) -> Bool {
        let i = Int(c) - 2
        guard i >= 0, i >> 3 < bitmap.count else { return false }
        return bitmap[i >> 3] & (1 << UInt8(i & 7)) != 0
    }

    // MARK: cluster chains

    /// The clusters of a file or directory as runs.  `length` nil means: follow the FAT to its end (directories).
    /// None of them comes twice, and all of them are on the disk; what is wrong with them is said in `problem`.
    public func runs(first: UInt32, length: UInt64?, noFatChain: Bool, maxClusters: Int? = nil) -> (runs: [Run], problem: String?) {
        guard isValid(first) else { return ([], "起始簇 \(first) 不在盘上") }
        let need = length.map { clusters(for: $0) }
        if noFatChain {
            let n = need ?? 1, left = UInt64(lastCluster) - UInt64(first) + 1
            return ([Run(start: first, count: UInt32(min(n, left)))], n > left ? "应该有 \(n) 簇，到盘的末尾只有 \(left) 簇" : nil)
        }
        guard !fat.isEmpty else { return ([Run(start: first, count: 1)], "分配表还没有读") }
        let cap = UInt64(maxClusters ?? Int(clusterCount))
        var out: [Run] = [], problem: String?
        var c = first, start = first
        var cnt: UInt32 = 1
        var seen: UInt64 = 1
        // does the chain come back to itself?  Brent's test needs no memory, however many files there are
        var mark = first, lap: UInt64 = 0, most: UInt64 = 1, circle: UInt64 = 0
        while true {
            let nx = fat[Int(c)]
            if let need = need, seen >= need {
                if nx < 0xFFFF_FFF8 { circle = seen - 1 }      // not at its end: it may have been going round already
                break
            }
            if nx >= 0xFFFF_FFF8 {
                if let need = need { problem = "簇链只有 \(seen) 簇，应该有 \(need) 簇" }
                break
            }
            if !isValid(nx) {
                problem = isKnown(c) ? String(format: "簇链在第 %llu 簇之后断了（%u -> 0x%08x）", seen, c, nx)
                    : "分配表有一段读不出：第 \(seen) 簇之后在哪里不知道"
                break
            }
            if lap == most { mark = c; most *= 2; lap = 0 }
            lap += 1
            if nx == mark { circle = seen; break }
            if seen >= cap { problem = "簇链比它能有的 \(cap) 簇还长"; circle = seen; break }
            if nx == c &+ 1 { cnt += 1 } else { out.append(Run(start: start, count: cnt)); start = nx; cnt = 1 }
            c = nx
            seen += 1
        }
        out.append(Run(start: start, count: cnt))
        if circle > 0, let n = different(first, within: circle) {
            var left = n
            out = out.compactMap { r in
                let k = min(left, UInt64(r.count))
                left -= k
                return k == 0 ? nil : Run(start: r.start, count: UInt32(k))
            }
            problem = "簇链绕成了圈：第 \(n) 簇之后又回到前面"
        }
        return (out, problem)
    }

    /// Is this link of the FAT what stands on the disk, and not zeros for what cannot be read?
    func isKnown(_ c: UInt32) -> Bool { !fatGaps.contains { $0.contains(UInt64(c)) } }

    /// How many clusters a chain has before it comes back to one of its own; nil if it does not do that after `n` clusters at most.
    private func different(_ first: UInt32, within n: UInt64) -> UInt64? {
        var mark = first, c = first, lap: UInt64 = 0, most: UInt64 = 1
        for _ in 0 ... 3 * n + 3 {
            if lap == most { mark = c; most *= 2; lap = 0 }
            c = fat[Int(c)]
            if !isValid(c) { return nil }
            lap += 1
            if c == mark {                                     // the circle has `lap` clusters; how many come before it?
                var a = first, b = first, before: UInt64 = 0
                for _ in 0 ..< lap { b = fat[Int(b)] }
                while a != b { a = fat[Int(a)]; b = fat[Int(b)]; before += 1 }
                return before + lap <= n ? before + lap : nil
            }
        }
        return nil
    }

    /// The clusters of a folder (`size`: from its entry; the root folder has none): its whole chain, be it longer than that.
    public func folderRuns(first: UInt32, size: UInt64?, noFatChain: Bool) -> (runs: [Run], problem: String?) {
        let most = Self.maxFolderBytes
        if noFatChain, let size = size {
            let (r, problem) = runs(first: first, length: min(size, most), noFatChain: true)
            return (r, problem ?? (size > most ? "它的长度不可能（\(size) 字节）：只看了前面 \(humanBytes(most))" : nil))
        }
        let (r, problem) = runs(first: first, length: nil, noFatChain: false, maxClusters: Int(clusters(for: most)))
        let have = r.reduce(0) { $0 + UInt64($1.count) }
        if let size = size, size > 0, let last = r.last {
            if have < clusters(for: size) { return (r, problem ?? "簇链只有 \(have) 簇，应该有 \(clusters(for: size)) 簇") }
            if !isKnown(last.start + (last.count - 1)) { return (r, nil) }         // all is there, only the end mark could not be read
        }
        return (r, problem)
    }

    public func read(runs: [Run], maxBytes: Int? = nil) throws -> [UInt8] {
        var out: [UInt8] = []
        for r in runs {
            var want = Int(r.count) * clusterSize
            if let m = maxBytes { want = min(want, m - out.count) }
            if want <= 0 { break }
            out += try device.read(at: offset(of: r.start), count: want)
        }
        return out
    }

    /// A part of a folder.  What cannot be read is filled with free slots (0x7F): zeros would mean that the folder ends there.
    func readFolder(at offset: UInt64, count: Int) throws -> (data: [UInt8], gaps: [RawDevice.Gap]) {
        var (data, gaps) = try device.readOrZeros(at: offset, count: count)
        for g in gaps { for i in 0 ..< g.length { data[Int(g.offset - offset) + i] = 0x7F } }
        return (data, gaps)
    }

    public func readCluster(_ c: UInt32, count: Int? = nil) throws -> [UInt8] {
        try device.read(at: offset(of: c), count: count ?? clusterSize)
    }

    /// What the macOS driver sees for directory cluster `c`.
    public func readAsMacSees(_ c: UInt32) throws -> [UInt8] {
        isHigh(c) ? try device.read(at: wrappedOffset(of: c), count: clusterSize) : try readCluster(c)
    }

    /// Byte position of cluster `w` inside a file, or nil if the file does not own it.
    public func offsetInFile(first: UInt32, size: UInt64, noFatChain: Bool, cluster w: UInt32) -> UInt64? {
        var before: UInt64 = 0
        for r in runs(first: first, length: size, noFatChain: noFatChain).runs {
            if w >= r.start && w - r.start < r.count { return (before + UInt64(w - r.start)) * UInt64(clusterSize) }
            before += UInt64(r.count)
        }
        return nil
    }
}
