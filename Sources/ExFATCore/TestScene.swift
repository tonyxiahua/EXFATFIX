import Foundation
import Darwin
import CryptoKit

/// The self-test's disk: an exFAT volume a little larger than 16 TiB, written by this code into a sparse image file
/// (APFS stores only the few MB really written), with the whole scene of what macOS' exFAT driver does to folders
/// beyond 16 TiB already in it - port of Tests/fixtures/make_test_image.py ("sim" mode), with its own formatter
/// instead of newfs_exfat.  Nothing is attached or mounted: the checker and the extractor read the image file.
///
/// The bug being modelled: the macOS exFAT driver reads and writes FOLDER contents that lie at or beyond byte 2^44
/// (16 TiB) of the volume at (position mod 2^44).  File contents are read and written at the right place.
public enum TestScene {
    public static let wrap: UInt64 = 1 << 44
    public static let imageBytes: UInt64 = (1 << 44) + (64 << 30)
    public static let clusterSize = 262_144

    public struct Check: Codable, Hashable {
        public var what: String
        public var ok: Bool
        public var detail: String
        public init(_ what: String, _ ok: Bool, _ detail: String = "") { self.what = what; self.ok = ok; self.detail = detail }
    }

    public struct HiddenWant: Codable {
        public var dir = false
        public var size: UInt64 = 0
        public var sha256 = ""
        public var mtime = 0
    }

    public struct WrapWant: Codable {
        public var verdict: String
        public var owner: String?
        public var offset: UInt64?
        public var length: Int?
    }

    /// What the checker and the extractor must find in the scene.
    public struct Expected: Codable {
        public var clusterSize = 0
        public var line: UInt32 = 0
        public var hidden: [String: HiddenWant] = [:]      // on the disk, but the Mac cannot see it
        public var macOnly: [String: String] = [:]         // only the Mac sees it -> status
        public var wrap: [String: WrapWant] = [:]          // folder beyond 16 TiB -> where the Mac really reads it
        public var high: [String: String] = [:]            // folder beyond 16 TiB -> how the Mac lists it ("" = not checked)
        public var skipForCopy: [String] = []
        public var orphanClusters: UInt64 = 0
        public var unclaimedClusters: UInt64 = 0           // of these: not used by what only the Mac sees either
        public var doubtful: [String: HiddenWant] = [:]    // the Mac should show it, but may refuse to
        public var visible: [String: HiddenWant] = [:]     // some of the files that the Mac shows without any doubt
        public var places: [String: UInt64] = [:]          // where on the disk a folder or a file lies
        public var hurtAt: [UInt64] = []                   // where the Mac has written a folder into a file
        public var lostAt: [UInt64] = []                   // where a file began whose place another file has now
        public var savable = 0                             // files that a copy and a read-out can bring together
    }

    /// nil when a sparse image can be made in `dir`; otherwise why not (only APFS keeps a 16 TiB file small).
    public static func cannotBuild(in dir: String) -> String? {
        var st = statfs()
        guard statfs(dir, &st) == 0 else { return "打不开 \(dir)" }
        let type = withUnsafeBytes(of: st.f_fstypename) { String(cString: $0.bindMemory(to: CChar.self).baseAddress!) }
        if type != "apfs" { return "测试镜像要放在 APFS 格式的盘上（这里是 \(type)）" }
        if UInt64(st.f_bavail) * UInt64(st.f_bsize) < 2 << 30 { return "放测试镜像的盘剩余空间不到 2 GB" }
        return nil
    }

    // MARK: - the image

    final class Image {
        let fd: Int32
        let cs = TestScene.clusterSize
        let fatSector: UInt64 = 2048
        var fatSectors: UInt64 = 0
        var heapSector: UInt64 = 0
        var clusterCount: UInt32 = 0
        let bitmapFirst: UInt32 = 2
        var bitmapLen: UInt64 = 0
        var upFirst: UInt32 = 0
        var root: UInt32 = 0
        var rootFree = 0
        var up: [UInt16] = []
        var bitmap: [UInt8] = []

        var heapByte: UInt64 { heapSector * 512 }
        var fatByte: UInt64 { fatSector * 512 }
        /// how many clusters apart a folder cluster and the place the Mac really uses for it are
        var D: UInt32 { UInt32(TestScene.wrap / UInt64(cs)) }
        /// the first cluster at or beyond 16 TiB
        var line: UInt32 { 2 + UInt32((TestScene.wrap - heapByte + UInt64(cs) - 1) / UInt64(cs)) }

        init(path: String) throws {
            fd = Darwin.open(path, O_RDWR | O_CREAT | O_EXCL, 0o644)
            if fd < 0 { throw DoctorError.cannotOpen(path, errno) }
            if ftruncate(fd, off_t(TestScene.imageBytes)) != 0 {
                let e = errno
                Darwin.close(fd)
                throw DoctorError.cannotOpen(path, e)
            }
        }

        deinit { Darwin.close(fd) }

        func write(_ off: UInt64, _ b: [UInt8]) throws {
            var done = 0
            while done < b.count {
                let n = b.withUnsafeBytes { pwrite(fd, $0.baseAddress! + done, b.count - done, off_t(off) + off_t(done)) }
                if n <= 0 { throw DoctorError.invalid("写测试镜像失败：\(String(cString: strerror(errno)))") }
                done += n
            }
        }

        func coff(_ c: UInt32) -> UInt64 { heapByte + UInt64(c - 2) * UInt64(cs) }

        /// the cluster where the Mac really reads and writes folder cluster `c`; nil before the cluster heap
        func wrapped(_ c: UInt32) -> UInt32? {
            let w = coff(c) % TestScene.wrap
            return w < heapByte ? nil : UInt32((w - heapByte) / UInt64(cs) + 2)
        }

        func setBits(_ start: UInt32, _ count: Int) {
            var a = Int(start) - 2
            var b = a + count
            while a < b && a % 8 != 0 { bitmap[a >> 3] |= 1 << UInt8(a & 7); a += 1 }
            while b > a && b % 8 != 0 { b -= 1; bitmap[b >> 3] |= 1 << UInt8(b & 7) }
            if b > a {
                let from = a >> 3, n = (b - a) >> 3
                bitmap.withUnsafeMutableBufferPointer { p in _ = memset(p.baseAddress! + from, 0xFF, n) }
            }
        }

        func fatChain(_ clusters: [UInt32]) throws {
            for (i, c) in clusters.enumerated() {
                var e = [UInt8](repeating: 0, count: 4)
                put32(&e, 0, i + 1 < clusters.count ? clusters[i + 1] : 0xFFFF_FFFF)
                try write(fatByte + 4 * UInt64(c), e)
            }
        }

        func addRoot(_ blob: [UInt8]) throws {
            try write(coff(root) + 32 * UInt64(rootFree), blob)
            rootFree += blob.count / 32
        }

        func nameHash(_ units: [UInt16]) -> UInt16 {
            var h: UInt16 = 0
            for u in units {
                let uc = up[Int(u)]
                for b in [UInt8(uc & 0xFF), UInt8(uc >> 8)] { h = ((h & 1) << 15 | h >> 1) &+ UInt16(b) }
            }
            return h
        }

        /// One file or folder entry set: file entry, stream extension, name entries.
        func entrySet(_ name: String, dir: Bool = false, first: UInt32 = 0, length: UInt64 = 0, vdl: UInt64? = nil,
                      noFat: Bool = true, ctime: Int, mtime: Int) -> [UInt8] {
            let units = Array(name.utf16)
            let nname = (units.count + 14) / 15
            let sec = 1 + nname
            var e = [UInt8](repeating: 0, count: 32 * (1 + sec))
            e[0] = 0x85
            e[1] = UInt8(sec)
            put16(&e, 4, dir ? 0x10 : 0x20)
            let (cts, c10) = TestScene.dosTime(ctime)
            let (mts, m10) = TestScene.dosTime(mtime)
            put32(&e, 8, cts)
            put32(&e, 12, mts)
            put32(&e, 16, mts)
            e[20] = c10; e[21] = m10; e[22] = 0x80; e[23] = 0x80; e[24] = 0x80      // UTC offsets valid, +0
            e[32] = 0xC0
            e[33] = 0x01 | (noFat && length > 0 ? 0x02 : 0)
            e[35] = UInt8(units.count)
            put16(&e, 36, nameHash(units))
            put64(&e, 40, vdl ?? length)
            put32(&e, 52, length > 0 ? first : 0)
            put64(&e, 56, length)
            for k in 0 ..< nname {
                let o = 64 + 32 * k
                e[o] = 0xC1
                for (j, u) in units[(k * 15) ..< min(units.count, k * 15 + 15)].enumerated() { put16(&e, o + 2 + 2 * j, u) }
            }
            put16(&e, 2, DirectoryParser.setChecksum(e))
            return e
        }

        /// Writes an empty exFAT volume: boot region (and its backup), FAT, allocation bitmap, up-case table, root folder.
        func format() throws {
            let volSectors = TestScene.imageBytes / 512
            let spc = UInt64(cs / 512)
            fatSectors = ((volSectors / spc + 2) * 4 + 511) / 512
            heapSector = (fatSector + fatSectors + spc - 1) / spc * spc
            clusterCount = UInt32((volSectors - heapSector) / spc)
            bitmapLen = (UInt64(clusterCount) + 7) / 8
            let nb = UInt32((bitmapLen + UInt64(cs) - 1) / UInt64(cs))
            upFirst = bitmapFirst + nb
            root = upFirst + 1
            bitmap = [UInt8](repeating: 0, count: Int(bitmapLen))

            var fat = [UInt8](repeating: 0, count: Int(root + 1) * 4)
            put32(&fat, 0, 0xFFFF_FFF8)
            put32(&fat, 4, 0xFFFF_FFFF)
            for c in bitmapFirst ..< upFirst { put32(&fat, Int(c) * 4, c + 1 < upFirst ? c + 1 : 0xFFFF_FFFF) }
            put32(&fat, Int(upFirst) * 4, 0xFFFF_FFFF)
            put32(&fat, Int(root) * 4, 0xFFFF_FFFF)
            try write(fatByte, fat)
            setBits(bitmapFirst, Int(root - bitmapFirst) + 1)

            up = TestScene.upcaseTable()
            var ub = [UInt8]()
            ub.reserveCapacity(up.count * 2)
            for u in up { ub.append(UInt8(u & 0xFF)); ub.append(UInt8(u >> 8)) }
            try write(coff(upFirst), ub)
            var tableSum: UInt32 = 0
            for b in ub { tableSum = (tableSum >> 1 | (tableSum & 1) << 31) &+ UInt32(b) }

            var r = [UInt8](repeating: 0, count: 96)
            let label = Array("SELFTEST".utf16)
            r[0] = 0x83
            r[1] = UInt8(label.count)
            for (k, u) in label.enumerated() { put16(&r, 2 + 2 * k, u) }
            r[32] = 0x81
            put32(&r, 52, bitmapFirst)
            put64(&r, 56, bitmapLen)
            r[64] = 0x82
            put32(&r, 68, tableSum)
            put32(&r, 84, upFirst)
            put64(&r, 88, UInt64(ub.count))
            try write(coff(root), r)
            rootFree = 3

            var region = [UInt8](repeating: 0, count: 12 * 512)
            region[0] = 0xEB; region[1] = 0x76; region[2] = 0x90
            for (k, ch) in "EXFAT   ".utf8.enumerated() { region[3 + k] = ch }
            put64(&region, 72, volSectors)
            put32(&region, 80, UInt32(fatSector))
            put32(&region, 84, UInt32(fatSectors))
            put32(&region, 88, UInt32(heapSector))
            put32(&region, 92, clusterCount)
            put32(&region, 96, root)
            put32(&region, 100, 0x5E1F_7E57)
            put16(&region, 104, 0x0100)
            region[108] = 9                       // 512-byte sectors
            region[109] = 9                       // 512 sectors per cluster: 256 KiB
            region[110] = 1
            region[111] = 0x80
            region[112] = 0
            for s in 0 ... 8 { region[s * 512 + 510] = 0x55; region[s * 512 + 511] = 0xAA }
            var sum: UInt32 = 0
            for i in 0 ..< 11 * 512 where i != 106 && i != 107 && i != 112 {
                sum = (sum >> 1 | (sum & 1) << 31) &+ UInt32(region[i])
            }
            for k in 0 ..< 128 { put32(&region, 11 * 512 + 4 * k, sum) }
            try write(0, region)
            try write(12 * 512, region)
        }

        func flushBitmap() throws {
            try write(coff(bitmapFirst), bitmap)
            fsync(fd)
        }
    }

    /// Not compressed: all 65,536 entries, each letter mapped to its capital where that is one UTF-16 unit.
    static func upcaseTable() -> [UInt16] {
        var t = [UInt16](repeating: 0, count: 65536)
        for i in 0 ..< 65536 {
            t[i] = UInt16(i)
            guard !(0xD800 ... 0xDFFF).contains(i), let sc = Unicode.Scalar(UInt32(i)) else { continue }
            let u = Array(String(Character(sc)).uppercased().utf16)
            if u.count == 1 { t[i] = u[0] }
        }
        return t
    }

    static func dosTime(_ t: Int) -> (UInt32, UInt8) {
        var tt = time_t(t)
        var tm = tm()
        gmtime_r(&tt, &tm)
        let ts = UInt32(tm.tm_year + 1900 - 1980) << 25 | UInt32(tm.tm_mon + 1) << 21 | UInt32(tm.tm_mday) << 16
            | UInt32(tm.tm_hour) << 11 | UInt32(tm.tm_min) << 5 | UInt32(tm.tm_sec / 2)
        return (ts, UInt8((tm.tm_sec % 2) * 100))
    }

    static func utc(_ y: Int32, _ mo: Int32, _ d: Int32, _ h: Int32, _ mi: Int32, _ s: Int32) -> Int {
        var t = tm()
        t.tm_year = y - 1900; t.tm_mon = mo - 1; t.tm_mday = d; t.tm_hour = h; t.tm_min = mi; t.tm_sec = s
        return Int(timegm(&t))
    }

    static func sha256Hex(_ b: [UInt8]) -> String {
        SHA256.hash(data: b).map { String(format: "%02x", $0) }.joined()
    }

    /// Random bytes that are the same on every run.
    struct RNG {
        var s: UInt64
        mutating func next() -> UInt64 {
            s &+= 0x9E37_79B9_7F4A_7C15
            var z = s
            z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
            z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
            return z ^ (z >> 31)
        }
        mutating func bytes(_ n: Int) -> [UInt8] {
            var out = [UInt8](repeating: 0, count: n)
            var i = 0
            while i < n {
                var v = next()
                for _ in 0 ..< 8 where i < n { out[i] = UInt8(v & 0xFF); v >>= 8; i += 1 }
            }
            return out
        }
    }

    // MARK: - the scene

    /// Makes the image file `path` (it must not exist yet) and returns what the checker and the extractor should find.
    public static func build(image path: String) throws -> Expected {
        let im = try Image(path: path)
        try im.format()
        let cs = im.cs, D = im.D
        var rnd = RNG(s: 20_261_208)
        let T0 = utc(2025, 5, 11, 9, 30, 0)          // "made on Windows"
        let T1 = utc(2026, 10, 29, 21, 15, 4)        // "made on the Mac"
        var exp = Expected()
        exp.clusterSize = cs
        exp.line = im.line
        guard im.root < 37 else { throw DoctorError.invalid("测试镜像的系统区比预想的大（到第 \(im.root) 簇）") }
        func dataAt(_ first: UInt32, _ blob: [UInt8]) throws { try im.write(im.coff(first), blob) }
        func nclus(_ n: Int) -> Int { max(1, (n + cs - 1) / cs) }
        let ucs = UInt64(cs)

        // ---- low area (below the line: the Mac handles everything here correctly) ----
        let FSEV: UInt32 = 37, LOWTXT: UInt32 = 38, VA: UInt32 = 40, VB: UInt32 = 48
        try im.addRoot(im.entrySet(".metadata_never_index", ctime: T0, mtime: T0))
        try im.addRoot(im.entrySet(".fseventsd", dir: true, first: FSEV, length: ucs, ctime: T0, mtime: T0))
        try im.write(im.coff(FSEV), im.entrySet("no_log", ctime: T0, mtime: T0))
        im.setBits(FSEV, 1)
        let low = Array(String(repeating: "normal file below the 16 TiB line\n", count: 30).utf8)
        try im.addRoot(im.entrySet("normal_low.txt", first: LOWTXT, length: UInt64(low.count), ctime: T0, mtime: T0))
        try dataAt(LOWTXT, low)
        im.setBits(LOWTXT, 1)
        var va = rnd.bytes(8 * cs)
        va.replaceSubrange(3 * cs ..< 4 * cs, with: [UInt8](repeating: 0, count: cs))   // a zero stretch inside the video
        va[4 * cs] = 0x47                       // what follows must not look like a folder entry
        try im.addRoot(im.entrySet("victim_A.mp4", first: VA, length: UInt64(va.count), ctime: T0, mtime: T0))
        try dataAt(VA, va)
        im.setBits(VA, 8)
        func want(_ b: [UInt8], _ t: Int) -> HiddenWant { HiddenWant(dir: false, size: UInt64(b.count), sha256: sha256Hex(b), mtime: t) }
        let vb = rnd.bytes(8 * cs - 4321)
        try im.addRoot(im.entrySet("victim_B.mp4", first: VB, length: UInt64(vb.count), ctime: T0, mtime: T0))
        try dataAt(VB, vb)
        im.setBits(VB, 8)
        exp.visible["normal_low.txt"] = want(low, T0)
        exp.visible["victim_B.mp4"] = want(vb, T0)

        // ---- filler: everything up to just past the line is taken, so new folders land beyond 16 TiB ----
        let MACMADE = D + 43, UNREAD = D + 44
        let F1: UInt32 = 64, BZ = im.line + 286, F2_END = D + 35
        for (name, first, count) in [("filler1.bin", F1, BZ - F1), ("filler2.bin", BZ + 1, F2_END - BZ)] {
            try im.addRoot(im.entrySet(name, first: first, length: UInt64(count) * ucs, vdl: 0, ctime: T0, mtime: T0))
            im.setBits(first, Int(count))
        }

        // ---- a folder written correctly beyond the line (by Windows): the Mac cannot see its files ----
        let FW = D + 136                       // the Mac reads cluster 136, inside the filler: zeros, so it looks empty
        try im.addRoot(im.entrySet("FromWindows", dir: true, first: FW, length: ucs, ctime: T0, mtime: T0))
        im.setBits(FW, 1)
        func hiddenFile(_ path: String, _ name: String, _ first: UInt32, _ size: Int, vdl: Int? = nil,
                        chain: [UInt32]? = nil, t: Int) throws -> [UInt8] {
            let blob = rnd.bytes(size)
            if let ch = chain {
                for (i, c) in ch.enumerated() {
                    try im.write(im.coff(c), Array(blob[i * cs ..< min(blob.count, (i + 1) * cs)]))
                    im.setBits(c, 1)
                }
                try im.fatChain(ch)
            } else if size > 0 {
                try dataAt(first, blob)
                im.setBits(first, nclus(size))
            }
            var content = blob
            if let v = vdl { content = Array(blob[0 ..< v]) + [UInt8](repeating: 0, count: size - v) }
            exp.hidden[path] = HiddenWant(dir: false, size: UInt64(size), sha256: sha256Hex(content), mtime: t)
            return im.entrySet(name, first: chain?.first ?? first, length: UInt64(size), vdl: vdl.map { UInt64($0) },
                               noFat: chain == nil, ctime: t, mtime: t)
        }
        var fw: [UInt8] = []
        fw += try hiddenFile("FromWindows/clip1.mov", "clip1.mov", D + 137, 12 * cs - 12345, t: T0)
        fw += try hiddenFile("FromWindows/clip2.mov", "clip2.mov", 0, 6 * cs - 1000,
                             chain: [D + 156, D + 157, D + 166, D + 167, D + 176, D + 177], t: T0)
        fw += try hiddenFile("FromWindows/partial.bin", "partial.bin", D + 180, 4 * cs, vdl: 300_000, t: T0)
        fw += try hiddenFile("FromWindows/empty.txt", "empty.txt", 0, 0, t: T0)
        let SUB = D + 186
        fw += im.entrySet("Sub", dir: true, first: SUB, length: ucs, ctime: T0, mtime: T0)
        im.setBits(SUB, 1)
        exp.hidden["FromWindows/Sub"] = HiddenWant(dir: true)
        try im.write(im.coff(SUB), hiddenFile("FromWindows/Sub/deep.jpg", "deep.jpg", D + 187, 700_000, t: T0))
        fw += try hiddenFile("FromWindows/中文 视频.mp4", "中文 视频.mp4", D + 196, 100_000, t: T0)
        let longName = "a_very_long_file_name_for_testing_names.r3d"
        fw += try hiddenFile("FromWindows/" + longName, longName, D + 197, 5000, t: T0)
        try im.write(im.coff(FW), fw)
        exp.places["FromWindows"] = im.coff(FW)
        exp.places["FromWindows/clip1.mov"] = im.coff(D + 137)
        exp.high["FromWindows"] = "empty"
        exp.high["FromWindows/Sub"] = ""
        exp.wrap["FromWindows"] = WrapWant(verdict: "fileUntouched")
        exp.wrap["FromWindows/Sub"] = WrapWant(verdict: "fileUntouched")

        // ---- a folder that grew across the line: its second part lies beyond it.  The Mac reads zeros there, or refuses the
        //      whole folder: so what is in the first part may be missing in a copy too ----
        let GROWN: UInt32 = 56, GROWN2 = D + 202
        try im.addRoot(im.entrySet("Grown", dir: true, first: GROWN, length: 2 * ucs, noFat: false, ctime: T0, mtime: T0))
        try im.fatChain([GROWN, GROWN2])
        im.setBits(GROWN, 1)
        im.setBits(GROWN2, 1)
        let early = rnd.bytes(300_000), late = rnd.bytes(400_000)
        try dataAt(D + 204, early)
        im.setBits(D + 204, 2)
        try dataAt(D + 206, late)
        im.setBits(D + 206, 2)
        var part1 = im.entrySet("early.mov", first: D + 204, length: UInt64(early.count), ctime: T0, mtime: T0)
        while part1.count < cs { part1 += [0x05] + [UInt8](repeating: 0, count: 31) }       // deleted entries up to its end
        try im.write(im.coff(GROWN), part1)
        try im.write(im.coff(GROWN2), im.entrySet("late.mov", first: D + 206, length: UInt64(late.count), ctime: T0, mtime: T0))
        exp.hidden["Grown/late.mov"] = want(late, T0)
        exp.doubtful["Grown/early.mov"] = want(early, T0)
        exp.high["Grown"] = "entries"
        exp.wrap["Grown"] = WrapWant(verdict: "fileUntouched")

        // ---- in use, but no entry anywhere points to it: files whose folder was overwritten ----
        im.setBits(D + 62, 2)
        exp.unclaimedClusters = 2

        // ---- what macOS does: folders made on the Mac beyond the line ----
        func macDir(_ name: String, _ c: UInt32) throws {
            try im.addRoot(im.entrySet(name, dir: true, first: c, length: ucs, ctime: T1, mtime: T1))
            im.setBits(c, 1)                    // its true cluster stays zero
        }
        let ALIAS = D + 37, MACFREE = D + 58, SUBMAC = D + 66
        try macDir("MacAlias", ALIAS)           // the Mac reads .fseventsd's cluster: it shows .fseventsd's contents
        try macDir("MacMade", MACMADE)          // falls into victim_A's zero stretch: the Mac wrote its entries there
        try macDir("Unreadable", UNREAD)        // falls into victim_A's data: error -50 on the Mac
        try macDir("MacFree", MACFREE)          // falls into free space
        try macDir("BootZone", BZ)              // falls into the FAT
        // files made on the Mac inside MacMade: their data went to the right place, their entries to the wrong one
        let intact = rnd.bytes(4 * cs - 777)
        try dataAt(D + 45, intact)
        im.setBits(D + 45, 4)
        let lost = rnd.bytes(2 * cs)
        try dataAt(D + 49, lost)                // later reused by reused_by_later.bin
        let freed = rnd.bytes(2 * cs - 5)
        try dataAt(D + 51, freed)               // bits left clear: as if a disk repair freed them
        let sub = rnd.bytes(1000)
        try dataAt(D + 67, sub)
        im.setBits(D + 67, 1)
        im.setBits(SUBMAC, 1)
        let mm = im.entrySet("mac_intact.mov", first: D + 45, length: UInt64(intact.count), ctime: T1, mtime: T1)
            + im.entrySet("mac_lost.jpg", first: D + 49, length: UInt64(lost.count), ctime: T1, mtime: T1)
            + im.entrySet("mac_free.mp4", first: D + 51, length: UInt64(freed.count), ctime: T1, mtime: T1)
            + im.entrySet("mac_empty.txt", ctime: T1, mtime: T1)
            + im.entrySet("SubMac", dir: true, first: SUBMAC, length: ucs, ctime: T1, mtime: T1)
        guard let wMade = im.wrapped(MACMADE), let wSub = im.wrapped(SUBMAC), let wFree = im.wrapped(MACFREE) else {
            throw DoctorError.invalid("测试镜像的布局不对")
        }
        try im.write(im.coff(wMade), mm)
        try im.write(im.coff(wSub), im.entrySet("subfile.txt", first: D + 67, length: 1000, ctime: T1, mtime: T1))
        let inFree = rnd.bytes(3000)
        try dataAt(D + 59, inFree)
        im.setBits(D + 59, 1)
        try im.write(im.coff(wFree), im.entrySet("mac_in_free.txt", first: D + 59, length: 3000, ctime: T1, mtime: T1))
        let reused = rnd.bytes(2 * cs)
        try dataAt(D + 49, reused)
        im.setBits(D + 49, 2)
        try im.addRoot(im.entrySet("reused_by_later.bin", first: D + 49, length: UInt64(reused.count), ctime: T1, mtime: T1))
        try im.flushBitmap()

        for (k, v) in ["MacAlias": "entries", "MacMade": "entries", "Unreadable": "unreadable", "MacFree": "entries",
                       "BootZone": "empty", "MacMade/SubMac": "entries"] { exp.high[k] = v }
        exp.wrap["MacAlias"] = WrapWant(verdict: "aliasDirectory", owner: ".fseventsd")
        exp.wrap["MacMade"] = WrapWant(verdict: "fileOverwritten", owner: "victim_A.mp4", offset: 3 * ucs, length: mm.count)
        exp.wrap["Unreadable"] = WrapWant(verdict: "fileUntouched", owner: "victim_A.mp4")
        exp.wrap["MacFree"] = WrapWant(verdict: "freeWithEntries")
        exp.wrap["BootZone"] = WrapWant(verdict: "beforeHeap")
        exp.wrap["MacMade/SubMac"] = WrapWant(verdict: "fileOverwritten", owner: "filler1.bin",
                                              offset: UInt64(wSub - F1) * ucs, length: 96)
        exp.macOnly = ["MacAlias/no_log": "empty", "MacMade/mac_intact.mov": "intact",
                       "MacMade/mac_lost.jpg": "overwritten", "MacMade/mac_free.mp4": "unprotected",
                       "MacMade/mac_empty.txt": "empty", "MacMade/SubMac": "folder",
                       "MacMade/SubMac/subfile.txt": "intact", "MacFree/mac_in_free.txt": "intact"]
        exp.skipForCopy = ["MacMade/mac_lost.jpg"]
        exp.hurtAt = [im.coff(wMade), im.coff(wSub)]
        exp.lostAt = [im.coff(D + 49)]
        // in the root: .metadata_never_index, normal_low, victim_A and _B, filler1 and 2, reused_by_later; what the Mac cannot see;
        // Grown/early; what only the Mac sees, but not mac_lost
        exp.savable = 7 + exp.hidden.values.filter { !$0.dir }.count + 1 + exp.macOnly.values.filter { $0 != "folder" && $0 != "overwritten" }.count
        exp.orphanClusters = 4 + 1 + 1 + 1 + exp.unclaimedClusters
        exp.doubtful["MacAlias/no_log"] = want([], T0)
        exp.doubtful["MacMade/mac_intact.mov"] = want(intact, T1)
        exp.doubtful["MacMade/mac_free.mp4"] = want(freed, T1)
        exp.doubtful["MacMade/mac_empty.txt"] = want([], T1)
        exp.doubtful["MacMade/SubMac/subfile.txt"] = want(sub, T1)
        exp.doubtful["MacFree/mac_in_free.txt"] = want(inFree, T1)
        return exp
    }

    /// Changes single things in the finished scene.
    private final class Editor {
        let vol: ExFATVolume, file: FileHandle
        init(_ path: String) throws {
            vol = try ExFATVolume(device: try RawDevice(path: path))
            try vol.loadFAT()
            try vol.loadMetadata()
            guard let f = FileHandle(forUpdatingAtPath: path) else { throw DoctorError.cannotOpen(path, errno) }
            file = f
        }

        func write(_ at: UInt64, _ b: [UInt8]) throws { try file.seek(toOffset: at); try file.write(contentsOf: Data(b)) }

        func entry(_ name: String, in folder: UInt32) throws -> DirEntry {
            guard let e = DirectoryParser.scan(try vol.readCluster(folder)).entries.first(where: { $0.name == name }) else { throw DoctorError.notFound(name) }
            return e
        }

        func change(_ folder: UInt32, _ name: String, checksum: Bool = true, _ how: (inout [UInt8]) -> Void) throws {
            let e = try entry(name, in: folder)
            var set = Array(try vol.readCluster(folder)[e.slot * 32 ..< (e.slot + e.slotsUsed) * 32])
            how(&set)
            if checksum { put16(&set, 2, DirectoryParser.setChecksum(set)) }
            try write(vol.offset(of: folder) + UInt64(e.slot * 32), set)
        }

        func link(_ c: UInt32, to n: UInt32) throws {
            var b = [UInt8](repeating: 0, count: 4)
            put32(&b, 0, n)
            try write(vol.boot.fatByte + 4 * UInt64(c), b)
        }
    }

    /// What can happen to any disk: damaged entries, broken chains, two files in one place, a deleted folder.  Done to the scene when all
    /// else is checked.
    static func spoil(image path: String) throws {
        let x = try Editor(path), root = x.vol.boot.rootCluster
        let a = try x.entry("victim_A.mp4", in: root), clip = try x.entry("clip2.mov", in: try x.entry("FromWindows", in: root).firstCluster)
        try x.change(root, "normal_low.txt", checksum: false) { $0[16] ^= 1 }                       // the date of the last look at it
        try x.change(root, "victim_B.mp4") { put32(&$0, 52, a.firstCluster) }
        try x.link(x.vol.fat[Int(clip.firstCluster + 1)], to: clip.firstCluster)                     // its third cluster: back to the first
        if let map = x.vol.bitmapRuns.last { try x.link(map.start + (map.count - 1), to: x.vol.bitmapCluster) }          // the same with the map
        try x.link(try x.entry("Grown", in: root).firstCluster, to: 0xFFFF_FFFF)                     // the folder's second half is cut off
        try x.change(root, "MacMade", checksum: false) { for k in stride(from: 0, to: $0.count, by: 32) { $0[k] &= 0x7F } }
        try x.file.close()
    }

    /// As many cameras write it: dates without a time zone.
    static func forgetZones(image path: String, _ items: [Item]) throws {
        let x = try Editor(path)
        for it in items { try? x.change(it.parent, (it.path as NSString).lastPathComponent) { for k in 22 ... 24 { $0[k] = 0 } } }
        try x.file.close()
    }

    /// What some other program may do while the disk is checked: a file gets a new place, three clusters in a chain.
    static func rewrite(image path: String) throws {
        let x = try Editor(path), vol = x.vol, root = vol.boot.rootCluster, name = "reused_by_later.bin"
        let old = try x.entry(name, in: root).firstCluster
        guard let new = (old ..< vol.lastCluster - 2).first(where: { c in (c ... c + 2).allSatisfy { !vol.isAllocated($0) && vol.fat[Int($0)] == 0 } }) else {
            throw DoctorError.notFound(name)
        }
        var map = vol.bitmap
        for c in [old, old + 1] { map[Int(c - 2) / 8] &= ~(1 << UInt8((c - 2) % 8)) }
        setBits(&map, UInt64(new) - 2, UInt64(new) + 1)
        for k in map.indices where map[k] != vol.bitmap[k] { try x.write(vol.offset(of: vol.bitmapCluster) + UInt64(k), [map[k]]) }
        for (c, n) in [(new, new + 1), (new + 1, new + 2), (new + 2, 0xFFFF_FFFF)] { try x.link(c, to: n) }
        try x.change(root, name) { put32(&$0, 52, new); put64(&$0, 40, 0); put64(&$0, 56, 3 * UInt64(vol.clusterSize)); $0[33] &= ~2 }
        try x.file.close()
    }

    // MARK: - scoring

    /// Compares a check report of the image with what the scene holds.
    public static func score(report r: CheckReport, expected e: Expected) -> [Check] {
        var out: [Check] = []
        func eq<T: Equatable>(_ what: String, _ got: T, _ want: T) {
            out.append(Check(what, got == want, got == want ? "" : "得到 \(got)，应该是 \(want)"))
        }
        var high: [String: HighDirectory] = [:]
        for h in r.highDirectories { high[h.path] = h }
        eq("找到超过 16 TiB 的文件夹", high.keys.sorted(), e.high.keys.sorted())
        for (p, want) in e.high.sorted(by: { $0.key < $1.key }) where !want.isEmpty {
            if let h = high[p] { eq("Mac 打开「\(p)」看到的样子", h.macListing.rawValue, want) }
        }
        var wrap: [String: WrapFinding] = [:]
        for w in r.wrapFindings { wrap[w.dirPath] = w }
        for (p, want) in e.wrap.sorted(by: { $0.key < $1.key }) {
            guard let w = wrap[p] else { eq("「\(p)」被 Mac 写到了哪里", "没有结论", want.verdict); continue }
            eq("「\(p)」被 Mac 写到了哪里", w.verdict.rawValue, want.verdict)
            if let o = want.owner { eq("「\(p)」写进了哪个文件", w.ownerPath ?? "", o) }
            if let o = want.offset {
                eq("「\(p)」写在那个文件的哪个位置", w.damageOffset ?? 0, o)
                eq("「\(p)」写了多少字节", w.damageLength ?? 0, want.length ?? 0)
            }
        }
        var mo: [String: String] = [:]
        for m in r.macOnly { mo[m.path] = m.status.rawValue }
        eq("只有 Mac 看得到的文件（数量）", mo.count, e.macOnly.count)
        for (p, want) in e.macOnly.sorted(by: { $0.key < $1.key }) { eq("「\(p)」的内容还在不在", mo[p] ?? "没找到", want) }
        var hid: [String: HiddenItem] = [:]
        for h in r.hidden { hid[h.path] = h }
        eq("找到 Mac 看不到的文件", hid.keys.sorted(), e.hidden.keys.sorted())
        for (p, want) in e.hidden.sorted(by: { $0.key < $1.key }) where !want.dir {
            if let h = hid[p] { eq("「\(p)」的大小", h.size, want.size) }
        }
        eq("拷贝时要跳过的文件", r.skipForCopy.sorted(), e.skipForCopy.sorted())
        eq("Mac 可能拒绝打开的文件", r.doubtful.sorted(), e.doubtful.keys.sorted())
        eq("占着空间却没人用的簇", r.consistency.orphanClusters, e.orphanClusters)
        eq("其中连 Mac 也看不到文件的", r.unclaimedBytes, e.unclaimedClusters * UInt64(e.clusterSize))
        eq("被两个文件同时占用的簇", r.consistency.crosslinkedClusters, 0)
        eq("用着却没登记的簇", r.consistency.unallocatedReferences, 0)
        eq("读文件夹时出的问题", r.walkProblems.count, 0)
        eq("没读到的文件夹", r.unreadFolders, 0)
        eq("16 TiB 分界在哪一簇", r.lineCluster ?? 0, e.line)
        return out
    }

    /// Compares what the extractor wrote under `dest` with the files in the scene.
    public static func scoreExtract(dest: String, expected e: [String: HiddenWant]) -> [Check] {
        var out: [Check] = []
        let fm = FileManager.default
        for (p, want) in e.sorted(by: { $0.key < $1.key }) {
            let f = (dest as NSString).appendingPathComponent(p)
            var isDir: ObjCBool = false
            let there = fm.fileExists(atPath: f, isDirectory: &isDir)
            if want.dir { out.append(Check("读出文件夹「\(p)」", there && isDir.boolValue)); continue }
            guard there, !isDir.boolValue else { out.append(Check("读出「\(p)」", false, "没有读出来")); continue }
            var h = SHA256()
            if let fh = FileHandle(forReadingAtPath: f) {
                while true {
                    let d = fh.readData(ofLength: 1 << 20)
                    if d.isEmpty { break }
                    h.update(data: d)
                }
                try? fh.close()
            }
            let got = h.finalize().map { String(format: "%02x", $0) }.joined()
            out.append(Check("读出的「\(p)」和原来一模一样", got == want.sha256, got == want.sha256 ? "" : "内容不一样"))
            var st = stat()
            let mt = stat(f, &st) == 0 ? Int(st.st_mtimespec.tv_sec) : -1
            out.append(Check("「\(p)」的修改时间", mt == want.mtime, mt == want.mtime ? "" : "得到 \(mt)，应该是 \(want.mtime)"))
        }
        return out
    }
}

func put16(_ b: inout [UInt8], _ o: Int, _ v: UInt16) { b[o] = UInt8(v & 0xFF); b[o + 1] = UInt8(v >> 8) }
func put32(_ b: inout [UInt8], _ o: Int, _ v: UInt32) { for k in 0 ..< 4 { b[o + k] = UInt8((v >> (8 * UInt32(k))) & 0xFF) } }
func put64(_ b: inout [UInt8], _ o: Int, _ v: UInt64) { for k in 0 ..< 8 { b[o + k] = UInt8((v >> (8 * UInt64(k))) & 0xFF) } }
