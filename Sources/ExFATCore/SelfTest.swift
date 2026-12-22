import Foundation
import Darwin
import AVFoundation
import VideoToolbox
import CoreGraphics
import ImageIO
import CryptoKit

/// "自检": the app makes its own test material - a damaged exFAT disk image, a folder to copy, damaged photos and
/// videos, a cut video - runs its own tools on it, and checks each answer against what it built.  Everything happens
/// in a new folder (`work`, normally in the system's temporary folder); no disk is touched, nothing is attached or
/// mounted, no password is needed.  The disk image is a 16 TiB sparse file: only APFS keeps that small.
public final class SelfTest {
    public enum Part: String, Codable, CaseIterable {
        case disk, copy, media, video

        public var title: String {
            switch self {
            case .disk: return "硬盘体检和读出"
            case .copy: return "拷出来，逐个核对"
            case .media: return "检查文件"
            case .video: return "修视频"
            }
        }
    }

    public struct PartResult: Codable {
        public var part: Part
        public var checks: [TestScene.Check] = []
        public var seconds: Double = 0
        public var skipped: String?
        public var error: String?
        public var passed: Int { checks.filter { $0.ok }.count }
        public var failed: Int { checks.filter { !$0.ok }.count + (error == nil ? 0 : 1) }
    }

    public struct Result: Codable {
        public var version = ExFATDoctorVersion
        public var startedAt: Date
        public var finishedAt: Date
        public var work: String
        public var parts: [PartResult]
        public var passed: Int { parts.reduce(0) { $0 + $1.passed } }
        public var failed: Int { parts.reduce(0) { $0 + $1.failed } }
    }

    struct Skip: Error { let why: String }

    /// A folder that behaves like a disk with faults: pulled out for a while, with bad spots, or with a folder that macOS
    /// refuses to open.  A disk that was just pulled out goes on answering about names for a moment, and what was open before
    /// never works again - as measured on real disks.
    final class FaultySource: SourceIO {
        var bad: [(rel: String, from: UInt64, length: UInt64)] = []
        var refused: Set<String> = []
        var dropsAt: (rel: String, offset: UInt64)?
        var awayFor = 1.6, answersFor = 0.3
        /// while it is away another, empty disk is mounted in its place
        var stranger = false
        var onRead: ((String, UInt64) -> Void)?
        private let top: Bytes
        private var droppedAt: Double?, open: [Int32: (rel: String, dead: Bool)] = [:]
        private let lock = NSLock()

        init(_ folder: String) { top = Bytes(text: resolvedPath(folder)) }

        private func rel(_ p: Bytes) -> String { p.count > top.count ? Bytes(p.dropFirst(top.count + 1)).text : "" }

        /// Is the disk away?  `names`: is it about names only, which macOS remembers for a moment?
        private func away(names: Bool = false) -> Bool {
            lock.lock()
            defer { lock.unlock() }
            guard let t = droppedAt else { return false }
            let d = monotonic() - t
            return d < awayFor && !(names && d < answersFor)
        }

        override func volume(of path: Bytes) throws -> (id: VolumeID, node: String) {
            let gone = away(names: true)
            if gone && !stranger { throw SysError("statfs", ENOENT) }
            var v = try super.volume(of: path)
            if gone { v.id.uuid = "00000000-0000-0000-0000-000000000001" }
            return v
        }
        override func nodeExists(_ node: String) -> Bool { stranger || !away(names: true) }
        override func list(_ dir: Bytes) throws -> [(name: Bytes, type: UInt8)] {
            if away(names: true) {
                if stranger && dir == top { return [] }
                throw SysError("opendir", ENOENT)
            }
            if refused.contains(rel(dir)) { throw SysError("opendir", EINVAL) }
            return try super.list(dir)
        }
        override func lstat(_ p: Bytes) throws -> stat {
            if away(names: true) && !(stranger && p == top) { throw SysError("lstat", ENOENT) }
            return try super.lstat(p)
        }
        override func open(_ p: Bytes) throws -> Int32 {
            if away() { throw SysError("open", EIO) }
            let fd = try super.open(p)
            lock.lock()
            open[fd] = (rel(p), false)
            lock.unlock()
            return fd
        }
        override func pread(_ fd: Int32, _ p: UnsafeMutableRawPointer, _ n: Int, _ at: UInt64) throws -> Int {
            lock.lock()
            let f = open[fd]
            if let d = dropsAt, let f = f, f.rel == d.rel, at + UInt64(n) > d.offset {
                dropsAt = nil
                droppedAt = monotonic()
                for k in open.keys { open[k]!.dead = true }
            }
            let dead = open[fd]?.dead ?? false
            lock.unlock()
            if dead || away() { throw SysError("read", EIO) }
            if let f = f {
                onRead?(f.rel, at)
                if bad.contains(where: { $0.rel == f.rel && at < $0.from + $0.length && at + UInt64(n) > $0.from }) { throw SysError("read", EIO) }
            }
            return try super.pread(fd, p, n, at)
        }
        override func xattrNames(_ p: Bytes) throws -> [Bytes] {
            if away() { throw SysError("listxattr", EIO) }
            return try super.xattrNames(p)
        }
    }

    public let work: String
    /// the folder with untrunc and framecheck (next to the command-line tool inside the app)
    public let helpers: String?
    public var onProgress: ((Part, String) -> Void)?
    public var onPart: ((PartResult) -> Void)?
    let fm = FileManager.default

    public init(work: String, helpers: String?) {
        self.work = work
        self.helpers = helpers
    }

    public func run(_ parts: [Part]) -> Result {
        let t0 = Date()
        var out: [PartResult] = []
        try? fm.createDirectory(atPath: work, withIntermediateDirectories: true)
        for p in parts {
            let t = Date()
            var r = PartResult(part: p)
            onProgress?(p, "开始")
            do {
                switch p {
                case .disk: r.checks = try diskPart()
                case .copy: r.checks = try copyPart()
                case .media: r.checks = try mediaPart()
                case .video: r.checks = try videoPart()
                }
            } catch let s as Skip {
                r.skipped = s.why
            } catch {
                r.error = "\(error)"
            }
            r.seconds = Date().timeIntervalSince(t)
            out.append(r)
            onPart?(r)
        }
        return Result(startedAt: t0, finishedAt: Date(), work: work, parts: out)
    }

    func say(_ p: Part, _ m: String) { onProgress?(p, m) }

    func dir(_ parts: String...) throws -> String {
        let d = parts.reduce(work) { ($0 as NSString).appendingPathComponent($1) }
        try fm.createDirectory(atPath: d, withIntermediateDirectories: true)
        return d
    }

    // MARK: - 1. the disk

    func diskPart() throws -> [TestScene.Check] {
        let d = try dir("1_硬盘")
        if let why = TestScene.cannotBuild(in: d) { throw Skip(why: why) }
        let image = (d as NSString).appendingPathComponent("测试盘_16TiB.img")
        say(.disk, "造一个跨过 16 TiB 的测试盘（稀疏文件）")
        let exp = try TestScene.build(image: image)
        let enc = JSONEncoder()
        enc.outputFormatting = [.prettyPrinted, .sortedKeys]
        try? enc.encode(exp).write(to: URL(fileURLWithPath: (d as NSString).appendingPathComponent("应该查出的.json")))
        say(.disk, "体检测试盘")
        let report = try Checker.run(device: image) { [weak self] _, _, detail in self?.say(.disk, "体检：" + detail) }
        try? enc.encode(report).write(to: URL(fileURLWithPath: (d as NSString).appendingPathComponent("体检报告.json")))
        var checks = TestScene.score(report: report, expected: exp)
        func check(_ what: String, _ ok: Bool, _ detail: String = "") { checks.append(TestScene.Check(what, ok, ok ? "" : detail)) }

        let drawn = report.map ?? DiskMap(used: [], hurt: [], lost: [])
        func pieces(_ at: [UInt64]) -> [Int] { Set(at.map { Int($0 * 288 / report.volumeBytes) }).sorted() }
        check("盘的图：16 TiB 之前都占着，最后空着", drawn.used.count == 288 && drawn.used.prefix(286).allSatisfy { $0 == 100 } && (drawn.used.last ?? 100) < 100, "\(drawn.used)")
        check("盘的图：被写坏的文件在哪一格", drawn.hurt == pieces(exp.hurtAt), "得到 \(drawn.hurt)，应该是 \(pieces(exp.hurtAt))")
        check("盘的图：被盖掉的文件在哪一格", drawn.lost == pieces(exp.lostAt), "得到 \(drawn.lost)，应该是 \(pieces(exp.lostAt))")
        check("能救出来多少个文件", report.savableFiles == exp.savable, "得到 \(report.savableFiles ?? -1)，应该是 \(exp.savable)")
        // (made up: on the disk of this test no folder below the line has both kinds in it)
        func file(_ path: String, _ view: Side, high: Bool = false) -> Item {
            Item(view: view, isDirectory: false, first: 0, size: 0, valid: 0, noFatChain: true, created: 0, modified: 0, parent: 0, path: path, inHighDir: high)
        }
        let kinds = [file("卡/Day1/a.mov", .both), file("卡/Day1/b.mov", .trueOnly), file("卡/Day2/c.mov", .trueOnly), file("大/d.mov", .trueOnly), file("大/e.mov", .both, high: true),
                     file("别的/f.mov", .both), file("g.mov", .trueOnly)]
        check("看得到和看不到的混在一起的文件夹：数得出来", report.partlyHidden == [] && Checker.partlyHidden(kinds) == ["卡", "卡/Day1"],
              "\(report.partlyHidden ?? ["没有记下来"])，\(Checker.partlyHidden(kinds))")

        /// One read-out into its own folder, and everything that is there afterwards (folders that hold nothing included).
        func readOut(_ name: String, _ set: (inout Extractor.Options) -> Void = { _ in }) throws -> (ex: Extractor, code: Int32, dest: String) {
            let dest = try dir("1_硬盘", name)
            var o = Extractor.Options(device: image, destination: dest, logDir: try dir("1_硬盘", name + "_记录"))
            set(&o)
            let ex = Extractor(options: o, stop: StopFlag())
            return (ex, try ex.run(), dest)
        }
        func files(in d: String) -> [String] {
            (fm.enumerator(atPath: d)?.allObjects as? [String] ?? []).filter {
                var isDir: ObjCBool = false
                return fm.fileExists(atPath: (d as NSString).appendingPathComponent($0), isDirectory: &isDir) && !isDir.boolValue
            }.sorted()
        }
        let fileWants = exp.hidden.filter { !$0.value.dir }.merging(exp.doubtful) { a, _ in a }

        say(.disk, "从测试盘读出 Mac 看不到、或可能拒绝打开的文件")
        let first = try readOut("读出的文件")
        check("读出顺利结束", first.code == 0, "代码 \(first.code)")
        checks += TestScene.scoreExtract(dest: first.dest, expected: exp.hidden.merging(exp.doubtful) { a, _ in a })
        check("只读出了该读的", files(in: first.dest) == fileWants.keys.sorted(), "\(files(in: first.dest))")
        let again = try readOut("读出的文件")
        check("再来一次：已经读出的不重读", again.code == 0 && again.ex.stats.alreadyThere == fileWants.count && again.ex.stats.files == fileWants.count,
              "\(again.ex.stats.alreadyThere) / \(fileWants.count)")
        let v = try Verifier(manifest: (d as NSString).appendingPathComponent("读出的文件_记录/extract.manifest.tsv"), destination: first.dest,
                             outDir: (d as NSString).appendingPathComponent("读出的文件_记录"), tag: "extract_verify", stop: StopFlag())
        check("核对读出的文件", try v.run() == 0 && v.stats.ok == fileWants.count, "\(v.stats.ok) / \(fileWants.count)，问题 \(v.stats.problems)")

        say(.disk, "拷贝之前：先读 Mac 看不到的，其余留给拷贝")
        let ahead = try readOut("先读出来的文件") { $0.hiddenOnly = true }, hidden = exp.hidden.filter { !$0.value.dir }
        check("先读 Mac 看不到的：顺利结束", ahead.code == 0 && ahead.ex.stats.hidden == hidden.count && !ahead.ex.stats.afterCopy,
              "代码 \(ahead.code)，\(ahead.ex.stats.hidden) / \(hidden.count)")
        check("先读 Mac 看不到的：别的都留给拷贝", files(in: ahead.dest) == hidden.keys.sorted(), "\(files(in: ahead.dest))")
        // as if the copy had come after that, and the Mac had opened neither of two folders: one was read as a whole, of the other a part is the copy's
        let laterLog = try dir("1_硬盘", "先读后拷的拷贝记录")
        let shut = ["FromWindows", "Grown"].map { "DIR_UNREADABLE\t打不开\t\($0)\n" }, unseen = hidden.keys.sorted().map { "NOT_SHOWN\tMac 看不到\t\($0)\n" }
        try Data(("kind\tdetail\trelpath\n" + (shut + unseen).joined()).utf8).write(to: URL(fileURLWithPath: (laterLog as NSString).appendingPathComponent("copy.problems.tsv")))
        try Data(Copier.manifestHeader.utf8).write(to: URL(fileURLWithPath: (laterLog as NSString).appendingPathComponent("copy.manifest.tsv")))
        let alone = CopyGaps(log: laterLog, notShown: hidden.count)
        let both = CopyGaps(log: laterLog, notShown: hidden.count, readOut: (d as NSString).appendingPathComponent("先读出来的文件_记录"), after: false)
        check("先读后拷：整个读出来的文件夹不算缺", alone.folders.count == 2 && alone.lacking.count == hidden.count && both.unreadable == nil
              && both.lacking.count == 0 && !both.folders.first.contains("FromWindows"), "\(both)")
        check("先读后拷：只读了一部分的文件夹，说还缺", both.folders.first == ["Grown"], "\(both.folders.first)")

        say(.disk, "拷贝之后：读出拷贝里缺的")
        // as if a copy through the Mac had been made: one file could not be read, one folder not be opened, one file was not shown
        let copyLog = try dir("1_硬盘", "拷贝记录")
        let lacking: Set<String> = ["victim_B.mp4", "MacMade/mac_free.mp4", "MacFree/mac_in_free.txt"]
        var list = Copier.manifestHeader
        for it in try itemsOnDisk(image) where !it.isDirectory && it.view != .trueOnly && !lacking.contains(it.path) {
            list += "OK\t\(it.size)\t\(Int(it.modified))\t\(Int(it.created))\t1\t-\t\(it.path)\t\(it.path)\t\(Int(it.modified)).000\t0\n"
        }
        list += "FAILED_READ\t1\t0\t0\t1\t-\tvictim_B.mp4\tvictim_B.mp4\t-\t0\nDIR_UNREADABLE\t-1\t0\t0\t0\t-\tMacFree\tMacFree\t-\t0\n"
        try Data(list.utf8).write(to: URL(fileURLWithPath: (copyLog as NSString).appendingPathComponent("copy.manifest.tsv")))
        try CopyOutcome(finished: true, code: 1, problems: 3, when: "").save(logDir: copyLog, tag: "copy")
        let rest = try readOut("拷贝里缺的文件") { $0.copied = (copyLog as NSString).appendingPathComponent("copy.manifest.tsv") }
        let restWants = exp.hidden.merging(exp.doubtful.merging(exp.visible) { a, _ in a }.filter { lacking.contains($0.key) }) { a, _ in a }
        check("读出拷贝里缺的：顺利结束", rest.code == 0 && rest.ex.stats.afterCopy, "代码 \(rest.code)")
        check("拷贝里有的不再读", files(in: rest.dest) == restWants.filter { !$0.value.dir }.keys.sorted(), "\(files(in: rest.dest))")
        checks += TestScene.scoreExtract(dest: rest.dest, expected: restWants.filter { lacking.contains($0.key) })

        say(.disk, "相机没写时区，Mac 后来换了时区")
        let far = (d as NSString).appendingPathComponent("没写时区的盘.img"), farLog = try dir("1_硬盘", "别的时区的拷贝记录"), worked = "victim_A.mp4"
        try fm.copyItem(atPath: image, toPath: far)
        try TestScene.forgetZones(image: far, try itemsOnDisk(image))
        var moved = 0
        list = Copier.manifestHeader
        for it in try itemsOnDisk(far) where !it.isDirectory && it.view != .trueOnly && !lacking.contains(it.path) {
            let t = Int(it.modified) + (it.dateBits & 0x80 == 0 ? 28_800 : 0) - (it.path == worked ? 60 : 0)      // (this one was worked on since)
            moved += it.dateBits & 0x80 == 0 ? 1 : 0
            list += "OK\t\(it.size)\t\(t)\t\(t)\t1\t-\t\(it.path)\t\(it.path)\t\(t).000\t0\n"
        }
        try Data(list.utf8).write(to: URL(fileURLWithPath: (farLog as NSString).appendingPathComponent("copy.manifest.tsv")))
        try CopyOutcome(finished: true, code: 1, problems: 3, when: "").save(logDir: farLog, tag: "copy")
        let there = try readOut("换了时区") { $0.device = far; $0.copied = (farLog as NSString).appendingPathComponent("copy.manifest.tsv") }
        check("换了时区：拷贝里有的认得出，改过的照样读出来", moved > 5 && files(in: there.dest) == (restWants.filter { !$0.value.dir }.keys + [worked]).sorted(),
              "\(moved)，\(files(in: there.dest))")

        say(.disk, "只读点名的；说不出“都好了”的时候")
        let one = try readOut("点名的文件") { $0.onlyPaths = ["/fromwindows/CLIP1.mov/"] }
        check("路径里大小写、斜杠不一样：照样找到", one.code == 0 && files(in: one.dest) == ["FromWindows/clip1.mov"], "代码 \(one.code)，\(files(in: one.dest))")
        let typo = try readOut("写错的路径") { $0.onlyPaths = ["FromWindow"] }
        check("盘上没有的路径：说出来", typo.code == 1 && typo.ex.stats.failed == 1 && files(in: typo.dest).isEmpty, "代码 \(typo.code)")
        try CopyOutcome(finished: false, code: 3, problems: 0, when: "").save(logDir: copyLog, tag: "copy")
        let early = try readOut("拷贝没做完") { $0.copied = (copyLog as NSString).appendingPathComponent("copy.manifest.tsv") }
        check("拷贝没做完：读出来的不算全", early.code == 1 && early.ex.stats.problems == 1 && files(in: early.dest) == fileWants.keys.sorted(), "代码 \(early.code)")
        check("找不到拷贝清单：不开始", (try? readOut("没有清单") { $0.copied = (copyLog as NSString).appendingPathComponent("copy.tsv") }) == nil)

        // a disk with faults: whatever happens, the answer must not be "fine"
        defer { RawDevice.fault = nil }
        guard let folder = exp.places["FromWindows"], let clip = exp.places["FromWindows/clip1.mov"], let clipWant = exp.hidden["FromWindows/clip1.mov"] else { return checks }
        func at(_ place: UInt64, _ n: UInt64, _ error: Int32) -> (UInt64, Int) -> Int32? {
            { off, count in off < place + n && off + UInt64(count) > place ? error : nil }
        }
        say(.disk, "一个文件夹读不出来")
        RawDevice.fault = at(folder, 4096, EIO)
        let partly = try Checker.run(device: image)
        check("有文件夹没读到：体检说没做完整", partly.unreadFolders == 1 && partly.verdict.level == .damaged && partly.verdict.title.contains("没做完整"), partly.verdict.title)
        let lost = try readOut("有文件夹读不到")
        check("有文件夹没读到：读出不算顺利", lost.code == 1 && lost.ex.stats.foldersUnread == 1, "代码 \(lost.code)，文件夹 \(lost.ex.stats.foldersUnread)")
        say(.disk, "一个文件里有 4 KB 读不出来")
        RawDevice.fault = at(clip + 1_048_576, 4096, EIO)
        let hurt = try readOut("有坏点")
        check("文件里有坏点：照实列出", hurt.code == 1 && hurt.ex.stats.damaged == 1 && hurt.ex.stats.files == fileWants.count - 1, "代码 \(hurt.code)，读不全 \(hurt.ex.stats.damaged)")
        let whole = fm.contents(atPath: (first.dest as NSString).appendingPathComponent("FromWindows/clip1.mov")) ?? Data()
        var zeroed = whole
        if whole.count == Int(clipWant.size) { zeroed.replaceSubrange(1_048_576 ..< 1_052_672, with: Data(count: 4096)) }
        check("坏点只变成 4 KB 的零，其余都读出来", fm.contents(atPath: (hurt.dest as NSString).appendingPathComponent("FromWindows/clip1.mov")) == zeroed && zeroed != whole)
        RawDevice.fault = nil
        let healed = try readOut("有坏点")
        check("坏点能读了：再来一次就补全", healed.code == 0 && healed.ex.stats.alreadyThere == fileWants.count - 1
              && fm.contents(atPath: (healed.dest as NSString).appendingPathComponent("FromWindows/clip1.mov")) == whole, "代码 \(healed.code)")
        say(.disk, "盘中途断开")
        func drops(at place: UInt64) -> (UInt64, Int) -> Int32? {
            var gone = false
            let hit = at(place, 4096, ENXIO)
            return { off, n in gone = gone || hit(off, n) != nil; return gone ? ENXIO : nil }
        }
        func fails(_ f: () throws -> Void) -> String? { do { try f(); return nil } catch { return "\(error)" } }
        RawDevice.fault = drops(at: folder)
        check("体检时盘断开：报错，不出结论", fails { _ = try Checker.run(device: image) } == DoctorError.gone.description)
        RawDevice.fault = drops(at: folder)
        check("读文件夹时盘断开：读出报错", fails { _ = try readOut("断开过") } == DoctorError.gone.description)
        RawDevice.fault = drops(at: clip + 1_048_576)
        check("读文件时盘断开：读出报错", fails { _ = try readOut("断开过") } == DoctorError.gone.description)
        RawDevice.fault = nil
        let back = try readOut("断开过")
        check("盘接回来：接着读完", back.code == 0 && files(in: back.dest) == fileWants.keys.sorted(), "代码 \(back.code)")
        checks += TestScene.scoreExtract(dest: back.dest, expected: ["FromWindows/clip1.mov": clipWant])

        say(.disk, "分配表和占用表各有一处读不出来")
        let vol = try ExFATVolume(device: try RawDevice(path: image))
        let table = at(vol.boot.fatByte + 4 * ((clip - vol.boot.heapByte) / UInt64(vol.clusterSize) + 2), 4096, EIO), map = at(vol.offset(of: 2), 4096, EIO)
        RawDevice.fault = { table($0, $1) ?? map($0, $1) }
        let dim = try Checker.run(device: image)
        RawDevice.fault = nil
        check("分配表、占用表读不全：体检说没做完整", dim.incomplete.count == 2 && dim.verdict.level == .damaged && dim.verdict.title.contains("没做完整"), "\(dim.verdict)")
        check("读不出的地方不乱报", dim.consistency.chainProblemCount == 1 && dim.unclaimedBytes == report.unclaimedBytes && dim.consistency.unallocatedReferences == 0
              && dim.unreadFolders == 0, "\(dim.consistency)")

        say(.disk, "体检的时候有别的程序在写盘")
        var isWritten = false
        let busy = try Checker.run(device: image, mountPoint: d) { phase, _, _ in          // the tables are read, the folders not yet
            if phase == "walk" && !isWritten { isWritten = (try? TestScene.rewrite(image: image)) != nil }
        }
        check("体检时有程序在写盘：变动的地方不当成损坏", isWritten && busy.changedMeanwhile && busy.consistency.chainProblemCount == 0
              && busy.consistency.unallocatedReferences == 0 && busy.unclaimedBytes == report.unclaimedBytes, "\(busy.consistency)")

        say(.disk, "目录项损坏、簇链断开或绕圈、两个文件占同一个地方、文件夹删掉了")
        try TestScene.spoil(image: image)
        let ill = try Checker.run(device: image)
        check("损坏的目录项：文件照样列出", ill.damagedEntries == 1 && ill.hidden.contains { $0.path == "normal_low.txt" }, "\(ill.walkProblems)")
        check("文件夹的簇链短了：算没读全", ill.unreadFolders == 1 && ill.walkProblems.contains { $0.isUnread && $0.path == "Grown" } && ill.verdict.title.contains("没做完整"), "\(ill.walkProblems)")
        check("簇链绕圈：说出来", ["FromWindows/clip2.mov：簇链绕成了圈", "（系统：空间占用表）：簇链在结尾之后又绕回了前面"].allSatisfy { p in
            ill.consistency.chainProblems.contains { $0.hasPrefix(p) }
        }, "\(ill.consistency.chainProblems)")
        check("两个文件占同一个地方：都点名", ill.consistency.crosslinkedClusters == 8 && ill.consistency.crosslinks.first.map { [$0.a, $0.b].sorted() } == ["victim_A.mp4", "victim_B.mp4"]
              && ill.partlyOverwritten.sorted() == ["victim_A.mp4", "victim_B.mp4"], "\(ill.consistency.crosslinks)，\(ill.partlyOverwritten)")
        // it was written into victim_A, and the folder in it into filler1
        let traces = ill.wrapFindings.filter { $0.verdict == .fileOverwritten && $0.dirPath.hasPrefix("MacMade（已删除）") }.compactMap { $0.ownerPath }
        check("删掉的文件夹写坏过的文件：照样点名", traces.count == 2 && traces.contains("filler1.bin"), "\(traces)")
        let odd = try readOut("目录项损坏") { $0.onlyPaths = ["normal_low.txt"] }
        check("损坏的目录项：读出来，也说出来", odd.code == 1 && odd.ex.stats.files == 1 && odd.ex.stats.problems == 1, "代码 \(odd.code)")
        checks += TestScene.scoreExtract(dest: odd.dest, expected: exp.visible.filter { $0.key == "normal_low.txt" })
        let bad = try readOut("位置不对的") { $0.onlyPaths = ["victim_A.mp4", "victim_B.mp4", "FromWindows/clip2.mov"] }
        check("占同一个地方、簇链绕圈的文件：读出来的不算完整", bad.code == 1 && bad.ex.stats.damaged == 3 && bad.ex.stats.files == 0,
              "代码 \(bad.code)，读不全 \(bad.ex.stats.damaged)")
        return checks
    }

    private func itemsOnDisk(_ image: String) throws -> [Item] {
        let vol = try ExFATVolume(device: try RawDevice(path: image))
        try vol.loadFAT()
        try vol.loadMetadata()
        let w = Walker(volume: vol)
        try w.run()
        return w.items
    }

    // MARK: - 2. copy and verify

    func copyPart() throws -> [TestScene.Check] {
        let base = try dir("2_拷贝")
        let src = try dir("2_拷贝", "原来的"), dst = try dir("2_拷贝", "拷贝"), log = try dir("2_拷贝", "记录")
        var checks: [TestScene.Check] = []
        func check(_ what: String, _ ok: Bool, _ detail: String = "") { checks.append(TestScene.Check(what, ok, ok ? "" : detail)) }
        var rnd = TestScene.RNG(s: 7)
        func put(_ top: String, _ rel: String, _ data: [UInt8], mtime: Int? = nil) throws {
            let p = (top as NSString).appendingPathComponent(rel)
            try fm.createDirectory(atPath: (p as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
            try Data(data).write(to: URL(fileURLWithPath: p))
            if let m = mtime {
                var tv = [timeval(tv_sec: m, tv_usec: 0), timeval(tv_sec: m, tv_usec: 0)]
                utimes(p, &tv)
            }
        }
        func same(_ a: String, _ b: String, _ rel: String) -> Bool {
            let p = (a as NSString).appendingPathComponent(rel), q = (b as NSString).appendingPathComponent(rel)
            return fm.fileExists(atPath: p) && fm.fileExists(atPath: q) && fileSHA(p) == fileSHA(q)
        }
        /// One run of the copier, with short waiting times.
        func copy(_ from: String, _ to: String, _ log: String, io: SourceIO = SourceIO(), stop: StopFlag = StopFlag(),
                  _ set: (inout CopyOptions) -> Void = { _ in }) throws -> (code: Int32, stats: CopyStats, logs: [String], problems: [String]) {
            var opt = CopyOptions(source: from, destination: to, logDir: log)
            set(&opt)
            let c = try Copier(options: opt, pacer: nil, stop: stop, io: io)
            c.timing.settle = 0.6; c.timing.backFor = 0.3; c.timing.poll = 0.05; c.timing.retry = 0.01
            var logs: [String] = []
            c.onLog = { logs.append($0) }
            let code = c.run()
            c.close()
            var problems: [String] = []
            try readList((log as NSString).appendingPathComponent("copy.problems.tsv")) { l in
                if l.text(0).first?.isUppercase == true { problems.append(l.text(0) + " " + l.path(2).text) }      // small letters: only notes
            }
            return (code, c.stats, logs, problems)
        }

        say(.copy, "准备要拷贝的文件")
        try put(src, "a.txt", Array("hello\n".utf8), mtime: 1_600_000_000)
        try put(src, "空文件.txt", [], mtime: 1_600_000_100)
        try put(src, "Projects/剪辑 v2/timeline.drp", rnd.bytes(123_457), mtime: 1_700_000_000)
        try put(src, "Projects/剪辑 v2/._timeline.drp", [0x00, 0x05, 0x16, 0x07] + rnd.bytes(400))
        try put(src, "Projects/Ünïcödé café/photo.JPG", rnd.bytes(2_000_003), mtime: 1_710_000_000)
        try put(src, "Projects/name with spaces & symbols #1 (final).mov", rnd.bytes(70_001), mtime: 1_720_000_000)
        try put(src, "big/footage.mxf", rnd.bytes((48 << 20) + 17), mtime: 1_730_000_000)
        try put(src, "MacMade/mac_lost.jpg", rnd.bytes(5000))
        try put(src, "MacMade/mac_ok.jpg", rnd.bytes(6000))
        try fm.createDirectory(atPath: (src as NSString).appendingPathComponent("empty folder/inner"), withIntermediateDirectories: true)
        symlink("../a.txt", (src as NSString).appendingPathComponent("Projects/link to a"))
        func setX(_ path: String, _ name: String, _ value: String) {
            let v = Array(value.utf8)
            _ = v.withUnsafeBytes { setxattr(path, name, $0.baseAddress, v.count, 0, XATTR_NOFOLLOW) }
        }
        func getX(_ path: String, _ name: String) -> String? {
            var buf = [UInt8](repeating: 0, count: 256)
            let n = buf.withUnsafeMutableBytes { getxattr(path, name, $0.baseAddress, 256, 0, XATTR_NOFOLLOW) }
            return n < 0 ? nil : String(decoding: buf[0 ..< n], as: UTF8.self)
        }
        setX((src as NSString).appendingPathComponent("a.txt"), "com.example.note", "测试 note")
        setX((src as NSString).appendingPathComponent("Projects"), "com.example.dir", "folder attr")
        // the destination holds something of the person's under one of the names
        try put(dst, "MacMade/mac_ok.jpg", Array("原来就在这里的\n".utf8))

        say(.copy, "拷到大文件中间停下")
        let stop = StopFlag(), watched = FaultySource(src)
        watched.onRead = { rel, at in if rel == "big/footage.mxf" && at >= 24 << 20 { stop.set() } }
        let skip: (inout CopyOptions) -> Void = {
            $0.found = CheckFindings()
            $0.found!.overwritten = ["MacMade/mac_lost.jpg"]
        }
        let r0 = try copy(src, dst, log, io: watched, stop: stop, skip)
        check("停下：照实说没拷完", r0.code == 3 && !fm.fileExists(atPath: (dst as NSString).appendingPathComponent("big/footage.mxf")), "代码 \(r0.code)")
        say(.copy, "接着拷")
        let rest = FaultySource(src)
        var reread: UInt64 = 0, isThrough = false
        rest.onRead = { rel, at in
            guard rel == "big/footage.mxf" else { return }
            // (a file that was made just now is looked at once more when it is copied, if the disk knows whole seconds only)
            if at >= 24 << 20 { isThrough = true } else if at < 16 << 20 && !isThrough { reread += 1 }
        }
        let r1 = try copy(src, dst, log, io: rest, skip)
        check("拷贝顺利结束", r1.code == 0, "代码 \(r1.code)：\(r1.problems)")
        check("拷到一半的大文件接着拷，没有从头再来", r1.logs.contains { $0.hasPrefix("resuming big/footage.mxf: ") } && reread <= 1, "重读 \(reread) 段")
        for rel in ["a.txt", "空文件.txt", "Projects/剪辑 v2/timeline.drp", "Projects/剪辑 v2/._timeline.drp",
                    "Projects/Ünïcödé café/photo.JPG", "Projects/name with spaces & symbols #1 (final).mov",
                    "big/footage.mxf", "MacMade/mac_ok.jpg"] {
            check("「\(rel)」内容一样", same(src, dst, rel))
            var sa = stat(), sb = stat()
            if stat((src as NSString).appendingPathComponent(rel), &sa) == 0 && stat((dst as NSString).appendingPathComponent(rel), &sb) == 0 {
                check("「\(rel)」修改时间一样", sa.st_mtimespec.tv_sec == sb.st_mtimespec.tv_sec)
                check("「\(rel)」创建时间一样", sa.st_birthtimespec.tv_sec == sb.st_birthtimespec.tv_sec)
            }
        }
        check("已被覆盖的文件没有拷", !fm.fileExists(atPath: (dst as NSString).appendingPathComponent("MacMade/mac_lost.jpg")) && r1.stats.skippedOverwritten == 1)
        check("目标里原来的文件没被盖掉，换了名字留着", fm.contents(atPath: (dst as NSString).appendingPathComponent("MacMade/mac_ok (原来就在这里的 1).jpg"))
              == Data("原来就在这里的\n".utf8))
        var isDir: ObjCBool = false
        check("空文件夹也拷了", fm.fileExists(atPath: (dst as NSString).appendingPathComponent("empty folder/inner"), isDirectory: &isDir) && isDir.boolValue)
        let link = (dst as NSString).appendingPathComponent("Projects/link to a")
        check("替身（符号链接）拷成替身", (try? fm.destinationOfSymbolicLink(atPath: link)) == "../a.txt")
        check("文件的附加信息拷了", getX((dst as NSString).appendingPathComponent("a.txt"), "com.example.note") == "测试 note")
        check("文件夹的附加信息拷了", getX((dst as NSString).appendingPathComponent("Projects"), "com.example.dir") == "folder attr")
        func partials(_ d: String) -> [String] { (fm.enumerator(atPath: d)?.allObjects as? [String] ?? []).filter { $0.contains("exfatdoctor_partial") } }
        check("没有留下拷了一半的文件", partials(dst).isEmpty)
        let r2 = try copy(src, dst, log, skip)
        check("再拷一次：什么都不用重拷", r2.code == 0 && r2.stats.filesCopied == 0 && r2.stats.filesSkipped == r1.stats.filesCopied + r1.stats.filesSkipped, "重拷了 \(r2.stats.filesCopied) 个")

        say(.copy, "核对拷贝")
        let manifest = (log as NSString).appendingPathComponent("copy.manifest.tsv")
        func verify() throws -> (code: Int32, stats: VerifyStats) {
            let v = try Verifier(manifest: manifest, destination: dst, outDir: log, tag: "copy_verify", stop: StopFlag(), fresh: true)
            return (try v.run(), v.stats)
        }
        let v1 = try verify()
        check("核对：拷贝和原来的一样", v1.code == 0 && v1.stats.problems == 0, "问题 \(v1.stats.problems)")

        say(.copy, "故意弄坏一个拷贝、拿走一个，再核对")
        let victim = (dst as NSString).appendingPathComponent("Projects/Ünïcödé café/photo.JPG")
        var before = stat()
        stat(victim, &before)
        if let h = FileHandle(forUpdatingAtPath: victim) {
            try h.seek(toOffset: 1_000_000)
            let b = h.readData(ofLength: 1)
            try h.seek(toOffset: 1_000_000)
            h.write(Data([b[0] ^ 0xFF]))
            try h.close()
        }
        setTimes(victim, created: before.st_birthtimespec, modified: before.st_mtimespec)       // as if the disk had done it by itself
        try fm.moveItem(atPath: (dst as NSString).appendingPathComponent("a.txt"), toPath: (base as NSString).appendingPathComponent("拿走的_a.txt"))
        let v2 = try verify()
        check("核对发现有问题", v2.code == 1, "代码 \(v2.code)")
        check("核对找出被改了一个字节的文件", v2.stats.mismatch == 1, "找到 \(v2.stats.mismatch) 个")
        check("核对找出不见了的文件", v2.stats.missing == 1, "找到 \(v2.stats.missing) 个")
        let r3 = try copy(src, dst, log, skip)
        check("接着拷：有问题的两个重新拷了", r3.code == 0 && r3.stats.filesCopied == 2 && same(src, dst, "Projects/Ünïcödé café/photo.JPG") && same(src, dst, "a.txt"), "重拷了 \(r3.stats.filesCopied) 个")
        check("再核对：都好了", try verify().code == 0)

        // ---- a disk with faults ----
        let sick = try dir("2_拷贝", "有毛病的盘"), out = try dir("2_拷贝", "有毛病的盘的拷贝"), notes = try dir("2_拷贝", "有毛病的盘的记录")
        try put(sick, "大视频.mov", rnd.bytes((40 << 20) + 5), mtime: 1_730_000_100)
        try put(sick, "小照片.jpg", rnd.bytes(300_000), mtime: 1_730_000_200)
        try put(sick, "坏点.mov", rnd.bytes(1 << 20), mtime: 1_730_000_300)
        try put(sick, "坏点很多.mov", rnd.bytes(33 << 20), mtime: 1_730_000_400)
        try put(sick, "打不开的文件夹/里面的.mov", rnd.bytes(5000), mtime: 1_730_000_500)
        try put(sick, "好的文件夹/好的.mov", rnd.bytes(7000), mtime: 1_730_000_600)
        try put(sick, ".fseventsd/系统的记录", rnd.bytes(100), mtime: 1_730_000_700)
        say(.copy, "拷到一半，源盘断开又接回来；还有坏点和打不开的文件夹")
        let io = FaultySource(sick)
        io.dropsAt = ("大视频.mov", 20 << 20)
        io.bad = [("坏点.mov", 524_288, 4096), ("坏点很多.mov", 9 << 20, 8192)]
        io.refused = ["打不开的文件夹"]
        var seen = CheckFindings()
        seen.expected = ["打不开的文件夹/里面的.mov", "好的文件夹/好的.mov", ".fseventsd/系统的记录"]
        let s1 = try copy(sick, out, notes, io: io) { $0.found = seen }
        check("源盘断开时等它回来", s1.stats.outages >= 1 && s1.logs.contains { $0.hasPrefix("the source disk is back") }, "断开 \(s1.stats.outages) 次")
        check("断开时正在拷的大文件没有缺口", same(sick, out, "大视频.mov"))
        check("断开之后的文件也都拷了", same(sick, out, "小照片.jpg") && same(sick, out, "好的文件夹/好的.mov"))
        check("有问题就不说“拷好了”", s1.code == 1, "代码 \(s1.code)")
        check("问题一个不漏地列出", s1.problems == ["DAMAGED 坏点.mov", "DAMAGED 坏点很多.mov", "DIR_UNREADABLE 打不开的文件夹", "NOT_SHOWN 打不开的文件夹/里面的.mov"], "\(s1.problems)")
        func zeroed(_ rel: String, _ from: Int, _ n: Int) -> Bool {
            guard var d = fm.contents(atPath: (sick as NSString).appendingPathComponent(rel)), d.count > from + n else { return false }
            d.replaceSubrange(from ..< from + n, with: Data(count: n))
            return fm.contents(atPath: (out as NSString).appendingPathComponent(rel)) == d
        }
        check("坏点只变成 4 KB 的零，其余都在", zeroed("坏点.mov", 524_288, 4096) && zeroed("坏点很多.mov", 9 << 20, 8192))
        let sv = try Verifier(manifest: (notes as NSString).appendingPathComponent("copy.manifest.tsv"), destination: out, outDir: notes, tag: "copy_verify", stop: StopFlag())
        let sc = try sv.run()
        check("核对也说有读不全的", sc == 1 && sv.stats.damaged == 2 && sv.stats.problems == 0, "代码 \(sc)，读不全 \(sv.stats.damaged)")
        say(.copy, "毛病没了以后接着拷")
        let s2 = try copy(sick, out, notes)
        check("接着拷：缺的都补上了", s2.code == 0 && s2.problems.isEmpty && ["大视频.mov", "小照片.jpg", "坏点.mov", "坏点很多.mov", "打不开的文件夹/里面的.mov", "好的文件夹/好的.mov"].allSatisfy { same(sick, out, $0) },
              "代码 \(s2.code)：\(s2.problems)")
        check("只重拷有问题的", s2.stats.filesCopied == 3, "\(s2.stats.filesCopied) 个")
        check("没有留下拷了一半的文件（有毛病的盘）", partials(out).isEmpty)
        do {
            _ = try copy(src, out, notes)
            check("别处的文件不能拷进同一份记录", false)
        } catch { check("别处的文件不能拷进同一份记录", "\(error)".contains("拷贝留下的"), "\(error)") }
        return try checks + copyTraps()
    }

    // MARK: - 3. photos, videos, sound, documents

    func mediaPart() throws -> [TestScene.Check] {
        let good = try dir("3_文件验收", "完好"), bad = try dir("3_文件验收", "损坏")
        func g(_ n: String) -> String { (good as NSString).appendingPathComponent(n) }
        func b(_ n: String) -> String { (bad as NSString).appendingPathComponent(n) }
        say(.media, "做测试用的视频、照片、录音和文档")
        try SampleFiles.movie(g("视频.mov"), mp4: false, seconds: 2)
        try SampleFiles.movie(g("视频.mp4"), mp4: true, seconds: 2)
        try SampleFiles.image(g("照片.jpg"), type: "public.jpeg")
        try SampleFiles.image(g("图片.png"), type: "public.png")
        let heic = (try? SampleFiles.image(g("照片.heic"), type: "public.heic")) != nil
        try SampleFiles.wav(g("录音.wav"))
        try SampleFiles.pdf(g("文档.pdf"))

        say(.media, "做坏掉的副本")
        var expected: [String: MediaStatus] = [:]
        let mov = try Data(contentsOf: URL(fileURLWithPath: g("视频.mov")))
        let mp4 = try Data(contentsOf: URL(fileURLWithPath: g("视频.mp4")))
        try mov.prefix(mov.count * 6 / 10).write(to: URL(fileURLWithPath: b("视频_截断.mov")))
        expected["视频_截断.mov"] = .cut
        var holes = mp4
        let at = (mp4.count / 2) & ~0xFFFF                      // a 64 KB boundary in the middle of the picture data
        holes.replaceSubrange(at ..< at + (192 << 10), with: Data(count: 192 << 10))
        try holes.write(to: URL(fileURLWithPath: b("视频_中间一段是0.mp4")))
        expected["视频_中间一段是0.mp4"] = .holes
        var dirData = mov
        let entries = TestScene.sampleEntrySets(["2026_08_20_拍摄", "DCIM", "A001_C003.MOV"])
        let at2 = (mov.count / 2) & ~0xFFF                      // a 4 KB block in the middle of the picture data
        dirData.replaceSubrange(at2 ..< at2 + entries.count, with: entries)
        try dirData.write(to: URL(fileURLWithPath: b("视频_夹着文件夹数据.mov")))
        expected["视频_夹着文件夹数据.mov"] = .dirData
        try Data(count: mp4.count).write(to: URL(fileURLWithPath: b("视频_全是0.mp4")))
        expected["视频_全是0.mp4"] = .zeroFilled
        try Data().write(to: URL(fileURLWithPath: b("视频_0字节.mov")))
        expected["视频_0字节.mov"] = .empty
        let jpg = try Data(contentsOf: URL(fileURLWithPath: g("照片.jpg")))
        try jpg.prefix(jpg.count / 2).write(to: URL(fileURLWithPath: b("照片_截断.jpg")))
        expected["照片_截断.jpg"] = .cut
        let png = try Data(contentsOf: URL(fileURLWithPath: g("图片.png")))
        try png.prefix(png.count * 7 / 10).write(to: URL(fileURLWithPath: b("图片_截断.png")))
        expected["图片_截断.png"] = .cut
        var wav = try Data(contentsOf: URL(fileURLWithPath: g("录音.wav")))
        wav.replaceSubrange(40 ..< 44, with: Data(count: 4))      // the data length a recorder writes only when it stops
        try wav.write(to: URL(fileURLWithPath: b("录音_没正常结束.wav")))
        expected["录音_没正常结束.wav"] = .cut
        let pdf = try Data(contentsOf: URL(fileURLWithPath: g("文档.pdf")))
        try pdf.prefix(pdf.count * 7 / 10).write(to: URL(fileURLWithPath: b("文档_截断.pdf")))
        expected["文档_截断.pdf"] = .cut

        say(.media, "逐个文件彻底检查")
        let checker = MediaChecker(options: MediaChecker.Options(roots: [good, bad], deep: true), pacer: nil, stop: StopFlag())
        let report = checker.run()
        var found: [String: MediaFinding] = [:]
        for f in report.findings { found[(f.path as NSString).lastPathComponent] = f }
        var checks: [TestScene.Check] = []
        let goodNames = ["视频.mov", "视频.mp4", "照片.jpg", "图片.png", "录音.wav", "文档.pdf"] + (heic ? ["照片.heic"] : [])
        for n in goodNames {
            let f = found[n]
            checks.append(TestScene.Check("完好的「\(n)」认作完好", f == nil, f.map { "认成了“\($0.status.title)”：\($0.detail)" } ?? ""))
        }
        for (n, want) in expected.sorted(by: { $0.key < $1.key }) {
            let got = found[n]?.status ?? .ok
            checks.append(TestScene.Check("「\(n)」认作“\(want.title)”", got == want, got == want ? "" : "认成了“\(got.title)”"))
        }
        if let f = found["视频_中间一段是0.mp4"], f.status == .holes {
            let first = f.holesAt?.first ?? 0
            checks.append(TestScene.Check("找到全是 0 的那一段的位置", first >= UInt64(at) && first < UInt64(at + (192 << 10)),
                                          "说在 \(first)，其实在 \(at)"))
        }
        if let f = found["视频_夹着文件夹数据.mov"], f.status == .dirData {
            checks.append(TestScene.Check("找到文件夹数据的位置", f.dirDataAt?.first == UInt64(at2), "说在 \(f.dirDataAt?.first ?? 0)，其实在 \(at2)"))
        }

        say(.media, "没看到的，不能说没问题")
        let more = try dir("3_文件验收", "看不全的")
        for d in ["第一天", "第二天", "第三天"] {
            try fm.createDirectory(atPath: more + "/" + d, withIntermediateDirectories: true)
            for k in 1 ... 4 { try fm.copyItem(atPath: g("录音.wav"), toPath: more + "/\(d)/录音\(k).wav") }
        }
        func look(_ set: (FaultySource) -> Void) -> MediaCheckReport {
            let io = FaultySource(more)
            set(io)
            return MediaChecker(options: MediaChecker.Options(roots: [more], deep: true), pacer: nil, stop: StopFlag(), io: io).run()
        }
        let whole = look { _ in }
        checks.append(TestScene.Check("都看到了：没有问题", whole.stats.problems == 0 && whole.stats.filesDone == 12, whole.verdictLine))
        let refused = look { $0.refused = ["第二天"] }
        checks.append(TestScene.Check("有文件夹打不开：点名", refused.findings.map { $0.path.hasSuffix("/第二天") } == [true] && refused.stats.filesDone == 8, refused.verdictLine))
        let torn = look { $0.dropsAt = ("第二天/录音2.wav", 4096); $0.awayFor = 3600 }
        checks.append(TestScene.Check("检查到一半盘断开：说没查完", torn.stats.filesTotal == 12 && torn.lostDisk == true && torn.verdictLine.hasPrefix("没查完")
                                      && torn.findings.contains { $0.detail.contains("断开") }, torn.verdictLine))
        let nothing = MediaChecker(options: MediaChecker.Options(roots: [try dir("3_文件验收", "空的")]), pacer: nil, stop: StopFlag()).run()
        checks.append(TestScene.Check("空文件夹：不说没问题", nothing.stats.problems == 1, nothing.verdictLine))
        return checks
    }

    // MARK: - 4. a cut video, repaired

    func videoPart() throws -> [TestScene.Check] {
        guard let h = helpers else { throw Skip(why: "没找到修视频用的程序（untrunc、framecheck）") }
        let untrunc = (h as NSString).appendingPathComponent("untrunc"), framecheck = (h as NSString).appendingPathComponent("framecheck")
        guard fm.isExecutableFile(atPath: untrunc), fm.isExecutableFile(atPath: framecheck) else {
            throw Skip(why: "没找到修视频用的程序（untrunc、framecheck）")
        }
        let d = try dir("4_修视频")
        func p(_ n: String) -> String { (d as NSString).appendingPathComponent(n) }
        say(.video, "录两段测试视频")
        try SampleFiles.movie(p("参照.mp4"), mp4: true, seconds: 2)
        try SampleFiles.movie(p("原片.mp4"), mp4: true, seconds: 4, seed: 9)
        let take = try Data(contentsOf: URL(fileURLWithPath: p("原片.mp4")))
        let cut = try SampleFiles.cutPlace(p("原片.mp4"), near: take.count * 6 / 10)
        try take.prefix(cut).write(to: URL(fileURLWithPath: p("断掉的.mp4")))
        let there = try SampleFiles.frames(p("原片.mp4"), before: cut)
        var checks: [TestScene.Check] = []
        let before = try MediaFormats.check(MediaFile(path: p("断掉的.mp4")), name: "断掉的.mp4")
        checks.append(TestScene.Check("断掉的视频认作“被截断”", before.status == .cut, before.status == .cut ? "" : "认成了“\(before.status.title)”"))
        say(.video, "用参照视频修")
        let (code, said) = runTool(untrunc, ["-n", "-dst", p("修好的.mp4"), p("参照.mp4"), p("断掉的.mp4")])
        checks.append(TestScene.Check("修复程序顺利结束", code == 0, code == 0 ? "" : "代码 \(code)：\(said.suffix(300))"))
        let size = (try? fm.attributesOfItem(atPath: p("修好的.mp4"))[.size] as? UInt64) ?? 0
        checks.append(TestScene.Check("写出了修好的视频", size > 0))
        guard size > 0 else { return checks }
        say(.video, "逐帧检查修好的视频")
        let (opened, errors, frames) = decoded(framecheck, p("修好的.mp4"))
        checks.append(TestScene.Check("修好的视频能打开", opened))
        checks.append(TestScene.Check("修好的视频解码没有出错", errors == 0, "错误 \(errors)"))
        checks.append(TestScene.Check("救回了断点前的画面（文件里有 \(there) 帧）", there > 10 && abs(frames - there) <= 3, "救回 \(frames) 帧"))
        let after = try MediaFormats.check(MediaFile(path: p("修好的.mp4")), name: "修好的.mp4")
        checks.append(TestScene.Check("修好的视频认作完好", after.status == .ok, after.status == .ok ? "" : "认成了“\(after.status.title)”：\(after.detail)"))

        // what the repair program could not make sense of has to be told: "修好了" for half a video would be a lie
        let end = UntruncSays.Run(said).gaveUpAt ?? 1
        checks.append(TestScene.Check("说得出认到了哪里", end > 0.95, "\(Int(end * 100))%"))
        var torn = take.prefix(cut)
        torn.replaceSubrange(cut / 2 ..< cut / 2 + cut / 3, with: Data(count: cut / 3))
        try torn.write(to: URL(fileURLWithPath: p("中间空了一段.mp4")))
        let (_, said2) = runTool(untrunc, ["-n", "-dst", p("中间空了一段_修好的.mp4"), p("参照.mp4"), p("中间空了一段.mp4")])
        let run2 = UntruncSays.Run(said2)
        let saved2 = (try? SampleFiles.frames(p("中间空了一段_修好的.mp4"), before: Int.max)) ?? 0
        let lost2 = run2.lost(saved: Double(saved2) / 30, of: Int64(cut))
        let told = (lost2.blank + lost2.unknown) * 30, gone = Double(there - saved2)
        checks.append(TestScene.Check("中间空了一段：说得出大约少了多少（少了 \(there - saved2) 帧）", saved2 > 5 && gone > 5 && lost2.blank > 0 && told > gone / 3 && told < gone * 3,
                                      "说约 \(Int(told)) 帧"))
        try (take.prefix(cut) + Data(count: 4 << 20)).write(to: URL(fileURLWithPath: p("后面是空的.mp4")))
        let (_, said3) = runTool(untrunc, ["-n", "-dst", p("后面是空的_修好的.mp4"), p("参照.mp4"), p("后面是空的.mp4")])
        let run3 = UntruncSays.Run(said3)
        let blank = run3.gaveUpAt.map { UntruncSays.isBlank(p("后面是空的.mp4"), from: $0) == true } ?? (run3.blankAtEnd > 3 << 20)
        checks.append(TestScene.Check("后面全是空的：知道那里没有内容", blank))
        // (no file may become larger than 1 MB here: to the program that is like a disk that takes no more)
        let (code4, said4) = runTool("/bin/sh", ["-c", "trap '' XFSZ; ulimit -f 2048; exec \"$@\"", "sh", untrunc, "-n", "-dst", p("写不下的.mp4"), p("参照.mp4"), p("断掉的.mp4")])
        checks.append(TestScene.Check("写不进去：停下来，也说得出来", code4 != 0 && UntruncSays.Run(said4).failure?.writing == true, "代码 \(code4)：\(said4.suffix(160))"))
        return try checks + rebuildChecks(framecheck: framecheck)
    }

    /// What the frame check says: did the video open, how many errors were there, how many pictures?
    func decoded(_ framecheck: String, _ path: String) -> (opened: Bool, errors: Int, frames: Int) {
        let (_, out) = runTool(framecheck, [path])
        var done: [String: Any]?
        for line in out.split(separator: "\n") where line.hasPrefix("{") {
            if let o = (try? JSONSerialization.jsonObject(with: Data(line.utf8))) as? [String: Any], o["event"] as? String == "done" { done = o }
        }
        return (done?["opened"] as? Bool ?? false, (done?["errors"] as? NSNumber)?.intValue ?? -1,
                ((done?["streams"] as? [[String: Any]]) ?? []).filter { $0["type"] as? String == "video" }.reduce(0) { $0 + (($1["frames"] as? NSNumber)?.intValue ?? 0) })
    }

    func runTool(_ exe: String, _ args: [String]) -> (Int32, String) {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: exe)
        p.arguments = args
        let pipe = Pipe()
        p.standardOutput = pipe
        p.standardError = pipe
        p.standardInput = FileHandle.nullDevice
        do { try p.run() } catch { return (-1, "\(error)") }
        let d = pipe.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        return (p.terminationStatus, String(decoding: d, as: UTF8.self))
    }

    func fileSHA(_ path: String) -> String? {
        guard let h = FileHandle(forReadingAtPath: path) else { return nil }
        defer { try? h.close() }
        var s = SHA256()
        while true {
            let d = h.readData(ofLength: 1 << 20)
            if d.isEmpty { break }
            s.update(data: d)
        }
        return s.finalize().map { String(format: "%02x", $0) }.joined()
    }
}

extension TestScene {
    /// exFAT folder records (entry sets) for these names, as the Mac's driver writes them into a file by mistake.
    public static func sampleEntrySets(_ names: [String]) -> [UInt8] {
        var out: [UInt8] = []
        let t = utc(2026, 8, 20, 10, 0, 0)
        for n in names {
            let units = Array(n.utf16)
            let nname = (units.count + 14) / 15
            var e = [UInt8](repeating: 0, count: 32 * (2 + nname))
            e[0] = 0x85
            e[1] = UInt8(1 + nname)
            put16(&e, 4, n.contains(".") ? 0x20 : 0x10)
            let (ts, t10) = dosTime(t)
            put32(&e, 8, ts); put32(&e, 12, ts); put32(&e, 16, ts)
            e[20] = t10; e[21] = t10; e[22] = 0x80; e[23] = 0x80; e[24] = 0x80
            e[32] = 0xC0
            e[33] = 0x03
            e[35] = UInt8(units.count)
            var h: UInt16 = 0
            for u in units {
                let uc = (0x61 ... 0x7A).contains(u) ? u - 0x20 : u
                for b in [UInt8(uc & 0xFF), UInt8(uc >> 8)] { h = ((h & 1) << 15 | h >> 1) &+ UInt16(b) }
            }
            put16(&e, 36, h)
            put32(&e, 52, 1000)
            put64(&e, 40, 262_144)
            put64(&e, 56, 262_144)
            for k in 0 ..< nname {
                let o = 64 + 32 * k
                e[o] = 0xC1
                for (j, u) in units[(k * 15) ..< min(units.count, k * 15 + 15)].enumerated() { put16(&e, o + 2 + 2 * j, u) }
            }
            put16(&e, 2, DirectoryParser.setChecksum(e))
            out += e
        }
        return out
    }
}

// MARK: - test material made here, so the self-test needs nothing but macOS

enum SampleFiles {
    struct Failed: Error, CustomStringConvertible { let description: String }

    /// A place to cut this video at: where the first picture behind `near` begins.  (Cut inside a picture, the old way keeps
    /// what it can make out of the torn one - a first small piece, or some of its slices - as the last picture of the repaired
    /// video, which then has "1 error" at its end; or it keeps nothing.  Which of the two depended on how the Mac's encoder
    /// had made that picture, and that is not the same when another program is encoding video, too.)
    static func cutPlace(_ path: String, near: Int) throws -> Int {
        guard let m = try MovieIndex.of(try MediaFile(path: path)), let t = m.tracks.first(where: { $0.handler == "vide" }) else {
            throw Failed(description: "读不了测试视频")
        }
        let s = t.samples
        var place: Int?
        s.eachChunk { c, first, _ in
            var at = Int(c.offset)
            for k in first ..< first + c.count {
                if place == nil, at >= near { place = at }
                at += s.sizes.isEmpty ? s.frameBytes : Int(s.sizes[k])
            }
        }
        return place ?? near
    }

    /// How many pictures of this video lie completely before this byte of the file.
    static func frames(_ path: String, before end: Int) throws -> Int {
        let asset = AVURLAsset(url: URL(fileURLWithPath: path))
        guard let track = asset.tracks(withMediaType: .video).first else { throw Failed(description: "读不了测试视频") }
        let reader = try AVAssetReader(asset: asset)
        let out = AVAssetReaderTrackOutput(track: track, outputSettings: nil)
        reader.add(out)
        guard reader.startReading() else { throw reader.error ?? Failed(description: "读不了测试视频") }
        // (nothing but the pictures lies between the beginning of the file, some 40 bytes, and its index at the end)
        var at = 48, n = 0
        while let s = out.copyNextSampleBuffer() {
            at += CMSampleBufferGetTotalSampleSize(s)
            if at > end { break }
            n += CMSampleBufferGetNumSamples(s)
        }
        return n
    }

    /// A short clip, picture only (all its data is then one block a deep check can look inside).  Busy pictures, so every
    /// frame takes room (H.264: about 1 MB a second).  `inOrder`: the pictures are stored in the order they are shown.
    static func movie(_ path: String, mp4: Bool, seconds: Int, seed: UInt64 = 42, codec: AVVideoCodecType = .h264, width w: Int = 1280, height h: Int = 720,
                      inOrder: Bool = false, steady: Bool = false) throws {
        let fps: Int32 = 30
        let writer = try AVAssetWriter(outputURL: URL(fileURLWithPath: path), fileType: mp4 ? .mp4 : .mov)
        var settings: [String: Any] = [AVVideoCodecKey: codec, AVVideoWidthKey: w, AVVideoHeightKey: h]
        if codec != .proRes422 {
            var how: [String: Any] = [AVVideoAverageBitRateKey: 8_000_000 * w * h / (1280 * 720), AVVideoMaxKeyFrameIntervalKey: 30]
            if inOrder { how[AVVideoAllowFrameReorderingKey] = false }
            settings[AVVideoCompressionPropertiesKey] = how
            if steady {
                // The software encoder: the same pictures give the same bytes every time.  The chip's encoder does that only
                // while nothing else uses it - with another program exporting video, the pictures came out in other sizes.
                settings[AVVideoEncoderSpecificationKey] = [kVTVideoEncoderSpecification_EnableHardwareAcceleratedVideoEncoder as String: false]
                if !writer.canApply(outputSettings: settings, forMediaType: .video) { settings[AVVideoEncoderSpecificationKey] = nil }
            }
        }
        guard writer.canApply(outputSettings: settings, forMediaType: .video) else { throw Failed(description: "这台 Mac 写不了这种测试视频（\(codec.rawValue)）") }
        let input = AVAssetWriterInput(mediaType: .video, outputSettings: settings)
        input.expectsMediaDataInRealTime = false
        let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: input, sourcePixelBufferAttributes: [
            kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA,
            kCVPixelBufferWidthKey as String: w, kCVPixelBufferHeightKey as String: h])
        writer.add(input)
        guard writer.startWriting() else { throw writer.error ?? Failed(description: "写不了测试视频") }
        writer.startSession(atSourceTime: .zero)
        var rnd = TestScene.RNG(s: seed)
        let noise = rnd.bytes(w * h + 4096)
        for i in 0 ..< Int(fps) * seconds {
            var waited = 0
            while !input.isReadyForMoreMediaData {
                usleep(2000)
                waited += 1
                if waited > 5000 { throw Failed(description: "写测试视频卡住了") }
            }
            guard let pool = adaptor.pixelBufferPool else { throw Failed(description: "写不了测试视频（没有画面缓冲）") }
            var pb: CVPixelBuffer?
            CVPixelBufferPoolCreatePixelBuffer(nil, pool, &pb)
            guard let buf = pb else { throw Failed(description: "写不了测试视频（没有画面缓冲）") }
            CVPixelBufferLockBaseAddress(buf, [])
            let base = CVPixelBufferGetBaseAddress(buf)!.assumingMemoryBound(to: UInt8.self)
            let bpr = CVPixelBufferGetBytesPerRow(buf)
            let shift = (i * 7919) % 4096
            noise.withUnsafeBufferPointer { n in
                for y in 0 ..< h {
                    let row = base + y * bpr
                    let nrow = n.baseAddress! + y * w + shift
                    for x in 0 ..< w {
                        let v = UInt8(truncatingIfNeeded: (x + i * 8) ^ y) ^ (nrow[x] & 0x3F)
                        row[4 * x] = v
                        row[4 * x + 1] = v &+ 85
                        row[4 * x + 2] = v &+ 170
                        row[4 * x + 3] = 255
                    }
                }
            }
            CVPixelBufferUnlockBaseAddress(buf, [])
            if !adaptor.append(buf, withPresentationTime: CMTime(value: CMTimeValue(i), timescale: fps)) {
                throw writer.error ?? Failed(description: "写测试视频出错")
            }
        }
        input.markAsFinished()
        let sem = DispatchSemaphore(value: 0)
        writer.finishWriting { sem.signal() }
        sem.wait()
        guard writer.status == .completed else { throw writer.error ?? Failed(description: "写测试视频没完成") }
    }

    /// A busy picture, 1600 x 1000, as JPEG, PNG or HEIC.
    static func image(_ path: String, type: String) throws {
        let w = 1600, h = 1000
        guard let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                                  space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue),
              let data = ctx.data else { throw Failed(description: "画不了测试图片") }
        let p = data.assumingMemoryBound(to: UInt8.self)
        let bpr = ctx.bytesPerRow
        var rnd = TestScene.RNG(s: 5)
        let noise = rnd.bytes(w * h)
        for y in 0 ..< h {
            for x in 0 ..< w {
                let o = y * bpr + 4 * x, n = noise[y * w + x] & 0x1F
                p[o] = UInt8(x * 255 / w) ^ n
                p[o + 1] = UInt8(y * 255 / h) ^ n
                p[o + 2] = UInt8((x + y) & 0xFF)
                p[o + 3] = 255
            }
        }
        guard let img = ctx.makeImage(),
              let dest = CGImageDestinationCreateWithURL(URL(fileURLWithPath: path) as CFURL, type as CFString, 1, nil) else {
            throw Failed(description: "存不了测试图片（\(type)）")
        }
        CGImageDestinationAddImage(dest, img, [kCGImageDestinationLossyCompressionQuality: 0.9] as CFDictionary)
        guard CGImageDestinationFinalize(dest) else { throw Failed(description: "存不了测试图片（\(type)）") }
    }

    /// AAC sound, 48 kHz stereo: a tone that moves, with noise.
    static func aac(_ path: String, seconds: Int, seed: UInt64) throws {
        let file = try AVAudioFile(forWriting: URL(fileURLWithPath: path), settings: [
            AVFormatIDKey: kAudioFormatMPEG4AAC, AVSampleRateKey: 48_000, AVNumberOfChannelsKey: 2, AVEncoderBitRateKey: 160_000])
        let n = 48_000
        guard let b = AVAudioPCMBuffer(pcmFormat: file.processingFormat, frameCapacity: AVAudioFrameCount(n)), let ch = b.floatChannelData else {
            throw Failed(description: "写不了测试声音")
        }
        b.frameLength = AVAudioFrameCount(n)
        var rnd = TestScene.RNG(s: seed)
        for s in 0 ..< seconds {
            let noise = rnd.bytes(2 * n)
            for i in 0 ..< n {
                let t = Double(s * n + i) / 48_000
                let tone = Float(sin(2 * .pi * (300 + 200 * sin(3 * t)) * t)) * 0.3, loud = Float(0.02 + 0.1 * abs(sin(2.3 * t)))
                for c in 0 ..< 2 { ch[c][i] = tone + (Float(noise[2 * i + c]) / 128 - 1) * loud }
            }
            try file.write(from: b)
        }
    }

    /// One second of a 440 Hz tone, 48 kHz, 16-bit stereo.
    static func wav(_ path: String) throws {
        let rate = 48_000, frames = 48_000
        var d = [UInt8]()
        func u32(_ v: Int) { for k in 0 ..< 4 { d.append(UInt8((v >> (8 * k)) & 0xFF)) } }
        func u16(_ v: Int) { d.append(UInt8(v & 0xFF)); d.append(UInt8((v >> 8) & 0xFF)) }
        d += Array("RIFF".utf8); u32(36 + frames * 4); d += Array("WAVE".utf8)
        d += Array("fmt ".utf8); u32(16); u16(1); u16(2); u32(rate); u32(rate * 4); u16(4); u16(16)
        d += Array("data".utf8); u32(frames * 4)
        for i in 0 ..< frames {
            let s = Int(sin(Double(i) * 2 * .pi * 440 / Double(rate)) * 12000)
            u16(s & 0xFFFF); u16(s & 0xFFFF)
        }
        try Data(d).write(to: URL(fileURLWithPath: path))
    }

    /// A three-page PDF.
    static func pdf(_ path: String) throws {
        var box = CGRect(x: 0, y: 0, width: 595, height: 842)
        guard let ctx = CGContext(URL(fileURLWithPath: path) as CFURL, mediaBox: &box, nil) else {
            throw Failed(description: "写不了测试文档")
        }
        for page in 0 ..< 3 {
            ctx.beginPDFPage(nil)
            for k in 0 ..< 40 {
                ctx.setFillColor(red: CGFloat(k % 5) / 5, green: CGFloat(page) / 3, blue: 0.5, alpha: 1)
                ctx.fill(CGRect(x: 40 + (k % 8) * 64, y: 60 + (k / 8) * 140, width: 56, height: 120))
            }
            ctx.endPDFPage()
        }
        ctx.closePDF()
    }
}
