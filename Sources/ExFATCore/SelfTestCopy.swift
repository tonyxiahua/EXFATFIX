import Foundation
import Darwin

/// What a copier must never do: say that all is well when it is not, or lose something without a word.  Each of these was
/// found as a hole in an earlier version, or while looking for such holes.
extension SelfTest {
    /// A damaged disk: one of its folders leads back to one that it is in, one name is in a folder twice, the list of
    /// another one breaks off, and one cannot be read at first and is empty then.
    final class OddSource: SourceIO {
        var loop: (at: String, to: String)?
        var twice: (folder: String, name: String)?
        var breaks: (folder: String, after: Int)?
        var emptied: (folder: String, errors: Int)?                  // so many errors first
        var worse: (folder: String, name: String)?                   // cannot be read, and is not even listed the second time
        private var listed = 0
        private let top: Bytes

        init(_ folder: String) { top = Bytes(text: resolvedPath(folder)) }

        private func at(_ rel: String) -> Bytes { top + [0x2F] + Bytes(text: rel) }

        private func real(_ p: Bytes) -> Bytes {
            guard let l = loop else { return p }
            let from = at(l.at), to = at(l.to)
            var p = p
            while p.starts(with: from), p.count == from.count || p[from.count] == 0x2F { p = to + p.dropFirst(from.count) }
            return p
        }

        override func list(_ dir: Bytes) throws -> [(name: Bytes, type: UInt8)] {
            if let e = emptied, dir == at(e.folder) {
                if e.errors == 0 { return [] }
                emptied!.errors -= 1
                throw SysError("readdir", EIO)
            }
            if isWorse(dir) { throw SysError("opendir", EIO) }
            var l = try super.list(real(dir))
            if let w = worse, dir == at(w.folder) {
                listed += 1
                if listed > 1 { l.removeAll { $0.name.text == w.name } }
            }
            if let t = twice, dir == at(t.folder), let e = l.first(where: { $0.name.text == t.name }) { l.append(e) }
            if let b = breaks, dir == at(b.folder) {
                l.sort { $0.name.lexicographicallyPrecedes($1.name) }
                var e = SysError("readdir", EIO)
                e.listed = Array(l.prefix(b.after))
                throw e
            }
            return l
        }
        private func isWorse(_ p: Bytes) -> Bool { worse.map { p == at($0.folder + "/" + $0.name) } ?? false }
        override func lstat(_ p: Bytes) throws -> stat { try super.lstat(real(p)) }
        override func open(_ p: Bytes) throws -> Int32 {
            if isWorse(p) { throw SysError("open", EIO) }
            return try super.open(real(p))
        }
        override func xattrNames(_ p: Bytes) throws -> [Bytes] { try super.xattrNames(real(p)) }
        override func xattr(_ p: Bytes, _ name: Bytes) throws -> Bytes { try super.xattr(real(p), name) }
    }

    /// One copy: what is copied, the copy, and its lists.
    /// A disk with exFAT dates without a time zone: they all move when the Mac comes to another one.
    final class ZoneSource: SourceIO {
        var zone = 0
        var broken: String?                                          // of this file, 4 KiB cannot be read
        private var fd: Int32 = -1

        private func moved(_ s: stat) -> stat {
            var s = s
            s.st_mtimespec.tv_sec += zone
            s.st_birthtimespec.tv_sec += zone
            return s
        }
        override func volume(of path: Bytes) throws -> (id: VolumeID, node: String) {
            var v = try super.volume(of: path)
            v.id.fsType = "exfat"
            return v
        }
        override func lstat(_ p: Bytes) throws -> stat { moved(try super.lstat(p)) }
        override func fstat(_ fd: Int32) throws -> stat { moved(try super.fstat(fd)) }
        override func open(_ p: Bytes) throws -> Int32 {
            let f = try super.open(p)
            if p.lastName.text == broken { fd = f } else if f == fd { fd = -1 }
            return f
        }
        override func pread(_ f: Int32, _ p: UnsafeMutableRawPointer, _ n: Int, _ at: UInt64) throws -> Int {
            if f == fd, broken != nil, at < 8192, at + UInt64(n) > 4096 { throw SysError("pread", EIO) }
            return try super.pread(f, p, n, at)
        }
    }

    final class Job {
        let src: String, dst: String, log: String
        private let fm = FileManager.default
        private var rnd: TestScene.RNG

        init(_ t: SelfTest, _ name: String, seed: UInt64) throws {
            src = try t.dir("2_拷贝", name, "原来的")
            dst = try t.dir("2_拷贝", name, "拷贝")
            log = try t.dir("2_拷贝", name, "记录")
            rnd = TestScene.RNG(s: seed)
        }

        /// Takes something away from where it is.
        func away(_ path: String) throws {
            let to = (log as NSString).deletingLastPathComponent + "/拿走的"
            try fm.createDirectory(atPath: to, withIntermediateDirectories: true)
            let n = try fm.contentsOfDirectory(atPath: to).count
            try fm.moveItem(atPath: path, toPath: to + "/\(n) " + (path as NSString).lastPathComponent)
        }

        func here(_ rel: String) -> String { (src as NSString).appendingPathComponent(rel) }
        func there(_ rel: String) -> String { (dst as NSString).appendingPathComponent(rel) }

        /// Random content at `path`; returns it.
        @discardableResult
        func put(_ path: String, _ n: Int, mtime: Int = 1_700_000_000) throws -> Data {
            try write(path, Data(rnd.bytes(n)), mtime: mtime)
        }
        @discardableResult
        func write(_ path: String, _ d: Data, mtime: Int = 1_700_000_000) throws -> Data {
            try fm.createDirectory(atPath: (path as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
            try d.write(to: URL(fileURLWithPath: path))
            var tv = [timeval(tv_sec: mtime, tv_usec: 0), timeval(tv_sec: mtime, tv_usec: 0)]
            utimes(path, &tv)
            return d
        }
        func content(_ rel: String) -> Data? { fm.contents(atPath: there(rel)) }

        /// One run with short waiting times: how it ended, and what it says went wrong.
        func copy(io: SourceIO = SourceIO(), stop: StopFlag = StopFlag(), log other: String? = nil, found: CheckFindings? = nil,
                  _ set: (inout CopyOptions) -> Void = { _ in }) throws -> (code: Int32, stats: CopyStats, problems: [String], notes: [String]) {
            let l = other ?? log
            var o = CopyOptions(source: src, destination: dst, logDir: l)
            o.found = found
            set(&o)
            let c = try Copier(options: o, pacer: nil, stop: stop, io: io)
            defer { c.close() }
            c.timing.settle = 0.6; c.timing.backFor = 0.3; c.timing.poll = 0.05; c.timing.retry = 0.01
            let code = c.run()
            var problems: [String] = [], notes: [String] = []
            try readList((l as NSString).appendingPathComponent("copy.problems.tsv")) {
                let what = $0.text(0) + " " + $0.path(2).text
                if $0.text(0).first?.isUppercase == true { problems.append(what) } else { notes.append(what) }
            }
            return (code, c.stats, problems, notes)
        }

        /// As the command does it: also 1 if the copy is not finished, or if its list has lost lines.
        func verify(fresh: Bool = false, in other: String? = nil) throws -> (code: Int32, stats: VerifyStats) {
            let v = try Verifier(manifest: (log as NSString).appendingPathComponent("copy.manifest.tsv"), destination: other ?? dst, outDir: log,
                                 tag: "copy_verify", stop: StopFlag(), fresh: fresh)
            let code = try v.run(), end = CopyOutcome.load(logDir: log, tag: "copy")
            return (code == 0 && !(end?.isWhole(lines: v.lines) ?? false) ? 1 : code, v.stats)
        }
    }

    func copyTraps() throws -> [TestScene.Check] {
        var checks: [TestScene.Check] = []
        func check(_ what: String, _ ok: Bool, _ detail: String = "") { checks.append(TestScene.Check(what, ok, ok ? "" : detail)) }
        func lock(_ p: String, _ on: Bool) { chflags(p, on ? UInt32(UF_IMMUTABLE) : 0) }
        func attribute(_ p: String, _ name: String, _ v: String) { let b = Array(v.utf8); setxattr(p, name, b, b.count, 0, XATTR_NOFOLLOW) }
        func attribute(_ p: String, _ name: String) -> String? {
            var b = [UInt8](repeating: 0, count: 256)
            let n = getxattr(p, name, &b, b.count, 0, XATTR_NOFOLLOW)
            return n < 0 ? nil : String(decoding: b[..<n], as: UTF8.self)
        }

        say(.copy, "源盘的位置上一时是另一块盘")
        var j = try Job(self, "换了一块盘", seed: 11)
        let long = try j.put(j.here("大视频.mov"), (40 << 20) + 9)
        let pulled = FaultySource(j.src)
        pulled.dropsAt = ("大视频.mov", 33 << 20)
        pulled.stranger = true
        let a1 = try j.copy(io: pulled)
        check("另一块盘接在同一个位置：不拿它接着拷", a1.code == 0 && a1.stats.outages == 1 && j.content("大视频.mov") == long, "代码 \(a1.code)：\(a1.problems)")

        say(.copy, "拷了一半的、读不全的，后来在原盘上没了或者变空了")
        j = try Job(self, "后来没了", seed: 12)
        try j.put(j.here("拷了一半.mov"), 48 << 20)
        let half = StopFlag(), watched = FaultySource(j.src)
        watched.onRead = { _, at in if at >= 24 << 20 { half.set() } }
        _ = try j.copy(io: watched, stop: half)
        try fm.moveItem(atPath: j.here("拷了一半.mov"), toPath: (j.log as NSString).deletingLastPathComponent + "/拿走的.mov")
        try j.put(j.here("读不全.mov"), 1 << 20)
        let spotty = FaultySource(j.src)
        spotty.bad = [("读不全.mov", 4096, 4096)]
        let b1 = try j.copy(io: spotty)
        check("拷了一半又从原盘上消失的：说出来", b1.code == 1 && b1.problems.contains("HALF_COPIED 拷了一半.mov"), "代码 \(b1.code)：\(b1.problems)")
        try j.write(j.here("读不全.mov"), Data())
        let b2 = try j.copy()
        check("读不全的在原盘上变成了空的：还是算问题，拷贝里的也还在", b2.code == 1 && b2.problems.contains { $0.hasSuffix(" 读不全.mov") }
              && (j.content("读不全.mov")?.count ?? 0) == 1 << 20, "代码 \(b2.code)：\(b2.problems)")

        say(.copy, "你自己在拷贝里放了好的、锁上了的文件")
        j = try Job(self, "你改过的", seed: 13)
        let good = try j.put(j.here("坏点.mov"), 1 << 20)
        try j.put(j.there("锁上的.mov"), 3000)
        let mine = j.content("锁上的.mov")
        lock(j.there("锁上的.mov"), true)
        let new = try j.put(j.here("锁上的.mov"), 5000)
        let spot = FaultySource(j.src)
        spot.bad = [("坏点.mov", 4096, 4096)]
        _ = try j.copy(io: spot)
        check("锁着的文件没被盖掉，也还锁着", j.content("锁上的.mov") == new && j.content("锁上的 (原来就在这里的 1).mov") == mine
              && (try? Sys.lstat(Bytes(text: j.there("锁上的 (原来就在这里的 1).mov"))).st_flags & UInt32(UF_IMMUTABLE)) != 0)
        lock(j.there("锁上的 (原来就在这里的 1).mov"), false)
        check("（读不全的那个确实不全）", j.content("坏点.mov") != good)
        try j.write(j.there("坏点.mov"), good)
        _ = try j.copy(io: spot)
        check("你换上的好文件没被盖掉", j.content("坏点.mov") == good)
        try j.put(j.here("被覆盖过.mov"), 90_000)
        _ = try j.copy()
        let saved = try j.put(j.there("被覆盖过.mov"), 90_000)        // the same size and date, as when it was read out of the disk
        let found = try j.verify(fresh: true).code
        _ = try j.copy()
        check("大小和日期都一样的好文件，换上以后核对过，也没被盖掉", found == 1 && j.content("被覆盖过 (内容不一样的 1).mov") == saved
              && j.content("被覆盖过.mov") == fm.contents(atPath: j.here("被覆盖过.mov")), "核对的代码 \(found)")
        try j.put(j.here("断过电.mov"), 90_000)
        _ = try j.copy()
        var torn = j.content("断过电.mov")!
        torn.replaceSubrange(40_960 ..< 81_920, with: Data(count: 40_960))
        try j.write(j.there("断过电.mov"), torn)
        _ = try j.verify(fresh: true)
        _ = try j.copy()
        check("断电后有一段是零的：补好，不多留一份", j.content("断过电.mov") == fm.contents(atPath: j.here("断过电.mov"))
              && !fm.fileExists(atPath: j.there("断过电 (内容不一样的 1).mov")))

        say(.copy, "序列帧删掉一张，后面的重新编号")
        j = try Job(self, "重新编号", seed: 17)
        var frames: [Data] = []
        for k in 0 ..< 5 {
            frames.append(try j.put(j.here("序列/\(k).dpx"), 60_000))
            setTimes(j.here("序列/\(k).dpx"), created: timespec(tv_sec: 1_690_000_000, tv_nsec: 0), modified: timespec(tv_sec: 1_700_000_000, tv_nsec: 0))
        }
        _ = try j.copy()
        try fm.moveItem(atPath: j.here("序列/1.dpx"), toPath: (j.log as NSString).deletingLastPathComponent + "/删掉的.dpx")
        for k in 2 ..< 5 { try fm.moveItem(atPath: j.here("序列/\(k).dpx"), toPath: j.here("序列/\(k - 1).dpx")) }
        let r = try j.copy()
        check("大小和日期都一样，也拷了新的", r.code == 0 && (1 ..< 4).allSatisfy { j.content("序列/\($0).dpx") == frames[$0 + 1] }, "代码 \(r.code)")

        say(.copy, "同一张卡格式化后又拍了：名字、大小、日期都一样")
        j = try Job(self, "同一张卡", seed: 14)
        let first = try j.put(j.here("DCIM/C0001.MP4"), 200_000)
        let c1 = try j.copy()
        try fm.moveItem(atPath: j.here("DCIM"), toPath: (j.log as NSString).deletingLastPathComponent + "/第一次的")
        let second = try j.put(j.here("DCIM/C0001.MP4"), 200_000)
        var born = timespec(tv_sec: 1_690_000_000, tv_nsec: 0)
        setTimes(j.here("DCIM/C0001.MP4"), created: born, modified: timespec(tv_sec: 1_700_000_000, tv_nsec: 0))
        born.tv_sec += 1
        let c2 = try j.copy()
        check("两次拍的都在", c1.code == 0 && c2.code == 0 && j.content("DCIM/C0001.MP4") == second && j.content("DCIM/C0001 (旧的完整版本 1).MP4") == first,
              "\((try? fm.contentsOfDirectory(atPath: j.there("DCIM"))) ?? [])")

        say(.copy, "坏掉的文件夹：打开又回到上层、同一个名字有两个")
        j = try Job(self, "坏掉的文件夹", seed: 15)
        let inside = try j.put(j.here("上层/视频.mov"), 9000)
        try fm.createDirectory(atPath: j.here("上层/里面"), withIntermediateDirectories: true)
        try j.put(j.here("两个/照片.jpg"), 8000)
        let odd = OddSource(j.src)
        odd.loop = ("上层/里面", "上层")
        odd.twice = ("两个", "照片.jpg")
        let d1 = try j.copy(io: odd)
        check("文件夹绕回了上层：只拷一次，并说出来", d1.code == 1 && d1.problems.contains("DIR_LOOP 上层/里面") && j.content("上层/视频.mov") == inside
              && !fm.fileExists(atPath: j.there("上层/里面/视频.mov")), "代码 \(d1.code)：\(d1.problems)")
        check("同名的另一个没拷到：说出来", d1.problems.contains { $0.hasPrefix("NOT_SHOWN 两个/照片.jpg") }, "\(d1.problems)")
        for k in 0 ..< 4 { try j.put(j.here("断掉的/\(k).mov"), 5000 + k) }
        let cut = OddSource(j.src)
        cut.breaks = ("断掉的", 2)
        let d2 = try j.copy(io: cut)
        check("列到一半就断了的文件夹：看到的都拷了，并说出来", d2.code == 1 && d2.problems == ["DIR_PARTLY 断掉的"]
              && (0 ..< 4).map { j.content("断掉的/\($0).mov")?.count } == [5000, 5001, nil, nil], "代码 \(d2.code)：\(d2.problems)")
        let d3 = try j.copy()
        check("它又好了：剩下的也拷了", d3.code == 0 && (0 ..< 4).allSatisfy { j.content("断掉的/\($0).mov")?.count == 5000 + $0 }, "代码 \(d3.code)：\(d3.problems)")

        say(.copy, "体检在盘上找到、Mac 却没显示的文件")
        j = try Job(self, "没显示的文件", seed: 17)
        let whole = try j.put(j.here("A/好的.mov"), 7000)
        for n in ["A/同名.mov", "A/被占的.mov"] { try j.put(j.here(n), 7000) }
        var seen = CheckFindings()
        seen.overwritten = ["A/被占的.mov"]
        seen.expected = ["A/好的.mov", "A/被占的.mov"]
        seen.hidden = [("A/好的.mov", 7000), ("A/同名.mov", 5000), ("B/藏着.mov", 9000)].map { CheckFindings.Hidden(path: $0.0, size: $0.1, modified: 1_700_000_000) }
        let lacking = ["NOT_SHOWN A/同名.mov（同名的另一个）", "NOT_SHOWN A/被占的.mov（同名的另一个）", "NOT_SHOWN B/藏着.mov"]
        let h1 = try j.copy(found: seen)
        check("没显示的一个个点名，同名的另一个也算", h1.code == 1 && h1.problems == lacking && h1.stats.notShown == 3 && j.content("A/好的.mov") == whole
              && j.content("A/被占的.mov") == nil, "代码 \(h1.code)：\(h1.problems)")
        let h2 = try j.copy()
        check("下次不提体检，也记得", h2.code == 1 && h2.problems == lacking && j.content("A/被占的.mov") == nil, "代码 \(h2.code)：\(h2.problems)")
        try j.put(j.here("B/藏着.mov"), 9000)
        let h3 = try j.copy()
        check("它露面了：拷好，不再提", h3.problems == Array(lacking.prefix(2)) && j.content("B/藏着.mov")?.count == 9000, "\(h3.problems)")
        let h4 = try j.copy(found: CheckFindings())
        check("按新的体检：都有了", h4.code == 0 && j.content("A/被占的.mov")?.count == 7000, "代码 \(h4.code)：\(h4.problems)")

        say(.copy, "拷贝和它的记录后来出了毛病")
        j = try Job(self, "后来出了毛病", seed: 16)
        for k in 0 ..< 6 { try j.put(j.here("文件 \(k).mov"), 50_000 + k) }
        attribute(j.here("文件 0.mov"), "com.apple.ResourceFork", "一段资源")
        check("拷贝和核对都顺利", try j.copy().code == 0 && j.verify().code == 0)
        truncate(j.there("文件 1.mov"), 1000)
        setTimes(j.there("文件 1.mov"), created: timespec(tv_sec: 1_700_000_000, tv_nsec: 0), modified: timespec(tv_sec: 1_700_000_000, tv_nsec: 0))
        let e1 = try j.verify()
        check("核对过的文件后来短了一截：再核对就能发现", e1.code == 1 && e1.stats.sizeDiff == 1, "代码 \(e1.code)，大小不对 \(e1.stats.sizeDiff)")
        removexattr(j.there("文件 0.mov"), "com.apple.ResourceFork", XATTR_NOFOLLOW)
        check("附加的资源丢了：重新核对能发现", try j.verify(fresh: true).stats.mismatch == 1)
        let e2 = try j.copy()
        check("接着拷：这两个都补好了", try e2.code == 0 && j.verify(fresh: true).code == 0 && attribute(j.there("文件 0.mov"), "com.apple.ResourceFork") == "一段资源",
              "代码 \(e2.code)：\(e2.problems)")
        let list = URL(fileURLWithPath: (j.log as NSString).appendingPathComponent("copy.manifest.tsv"))
        let lines = try String(contentsOf: list, encoding: .utf8).split(separator: "\n", omittingEmptySubsequences: false)
        try Data(lines.dropLast(4).joined(separator: "\n").utf8).write(to: list)
        check("清单缺了几行：核对不说“都对”", try j.verify().code == 1)
        check("再拷一次就补齐了", try j.copy().code == 0 && j.verify().code == 0)
        attribute(j.here("文件 2.mov"), "com.example.later", "后来加的")
        _ = try j.copy()
        check("原盘上后来加的附加信息：补上了", attribute(j.there("文件 2.mov"), "com.example.later") == "后来加的")

        let wrongOne = try dir("2_拷贝", "后来出了毛病", "不相干的文件夹")
        try j.put((wrongOne as NSString).appendingPathComponent("文件 3.mov"), 50_003)
        let w1 = try j.verify(in: wrongOne), w2 = try j.copy()
        check("核对时选错了文件夹：拷贝不用重拷", w1.code == 1 && w2.code == 0 && w2.stats.filesCopied == 0, "代码 \(w1.code)、\(w2.code)，重拷了 \(w2.stats.filesCopied) 个")

        checks += try putBack()
        checks += try goneSince()
        checks += try workedOn()
        checks += try marksAndRights()

        say(.copy, "两个程序往同一个地方拷；记录写不进去")
        j = try Job(self, "两个程序", seed: 24)
        try j.put(j.here("新来的.mov"), 70_000)
        let elsewhere = try dir("2_拷贝", "两个程序", "另一份记录"), busy = FaultySource(j.src)
        var answer = "没有试"
        busy.onRead = { rel, _ in                                    // while the first one is reading
            guard rel == "新来的.mov", answer == "没有试" else { return }
            do { answer = "代码 \(try j.copy(log: elsewhere).code)" } catch { answer = "\(error)" }
        }
        let f1 = try j.copy(io: busy)
        check("第二个不开始，第一个照常拷完", f1.code == 0 && (answer == "代码 2" || answer.contains("正在")), "代码 \(f1.code)；第二个：\(answer)")
        let shut = try dir("2_拷贝", "两个程序", "写不进的记录")
        chmod(shut, 0o555)
        defer { chmod(shut, 0o755) }
        do {
            let code = try j.copy(log: shut).code
            check("记录写不进去：不开始拷", code == 2, "代码 \(code)")
        } catch { check("记录写不进去：不开始拷", true) }
        return checks
    }

    /// Another file has the name now, and size and dates are the same: one that was put back from another backup, for example.
    private func putBack() throws -> [TestScene.Check] {
        var checks: [TestScene.Check] = []
        func check(_ what: String, _ ok: Bool, _ detail: String = "") { checks.append(TestScene.Check(what, ok, ok ? "" : detail)) }
        func dates(_ p: String) { setTimes(p, created: timespec(tv_sec: 1_690_000_000, tv_nsec: 0), modified: timespec(tv_sec: 1_700_000_000, tv_nsec: 0)) }

        say(.copy, "换了时区：exFAT 盘上所有的日期都跟着走")
        let t = try Job(self, "换了时区", seed: 47), far = ZoneSource()
        func dated(_ rel: String, _ created: TimeInterval) throws {
            var u = URL(fileURLWithPath: t.here(rel)), v = URLResourceValues()
            v.creationDate = Date(timeIntervalSince1970: created)
            try u.setResourceValues(v)
        }
        for n in ["a.mov", "c.mov", "d.mov"] { try t.put(t.here(n), 100_000) }
        let first = try t.put(t.here("b.mov"), 100_000)
        far.broken = "d.mov"
        _ = try t.copy(io: far)
        (far.zone, far.broken) = (19_800, nil)
        try t.away(t.here("b.mov"))
        let older = try t.put(t.here("b.mov"), 100_000, mtime: 1_699_995_000)
        try dated("b.mov", 1_700_000_000)
        truncate(t.here("d.mov"), 60_000)                              // as a repair of the disk cuts it short: with the date that it had
        var old = [timeval(tv_sec: 1_700_000_000, tv_usec: 0), timeval(tv_sec: 1_700_000_000, tv_usec: 0)]
        utimes(t.here("d.mov"), &old)
        let t1 = try t.copy(io: far)
        check("换了时区不算改动；换上的是更旧的版本，以前拷的那一份留着", t1.stats.filesSkipped == 1 && t.content("b.mov") == older
              && t.content("b (旧的完整版本 1).mov") == first, "\(t1.problems)，\(t1.notes)，跳过 \(t1.stats.filesSkipped)")
        check("换了时区，没拷全的文件在原盘上又短了一截：照样说出来", t1.code == 1 && t1.problems.contains { $0.hasSuffix(" d.mov") }, "代码 \(t1.code)：\(t1.problems)")

        say(.copy, "从别的备份放回来的文件：大小和日期都一样")
        let j = try Job(self, "放回来的", seed: 18), film = "第一天/视频.mov"
        let spoiled = try j.put(j.here(film), 120_000)
        dates(j.here(film))
        _ = try j.copy()
        try j.away(j.here("第一天"))
        var right = try j.put(j.here(film), 120_000)
        dates(j.here(film))
        let a1 = try j.copy()
        check("内容不一样：拷了新的，旧的也留着", a1.code == 0 && j.content(film) == right && j.content("第一天/视频 (内容不一样的 1).mov") == spoiled, "代码 \(a1.code)")
        right[60_000] ^= 1
        if let h = FileHandle(forUpdatingAtPath: j.here(film)) {
            try h.seek(toOffset: 60_000)
            h.write(right[60_000 ... 60_000])
            try h.close()
        }
        dates(j.here(film))
        let a2 = try j.copy()
        check("只改了里面一个字节，日期又改回去：看得出来", a2.code == 0 && j.content(film) == right, "代码 \(a2.code)")
        try j.away(j.here(film))
        try j.write(j.here(film), right)
        dates(j.here(film))
        let a3 = try j.copy(), a4 = try j.verify()
        check("内容一样：不重拷，也不多留一份", a3.code == 0 && a3.stats.filesCopied == 0 && a3.stats.keptAside == 0 && a4.code == 0, "代码 \(a3.code)，重拷了 \(a3.stats.filesCopied) 个")

        say(.copy, "拷到一半停下，这时换成了另一个大小、日期都一样的文件")
        var big = try j.put(j.here("大的.mov"), 40 << 20)
        dates(j.here("大的.mov"))
        let half = StopFlag(), watched = FaultySource(j.src)
        watched.onRead = { rel, at in if rel == "大的.mov", at >= 24 << 20 { half.set() } }
        let b1 = try j.copy(io: watched, stop: half)
        try j.away(j.here("大的.mov"))
        for at in stride(from: 1000, to: big.count, by: 8 << 20) { big[at] ^= 1 }
        try j.write(j.here("大的.mov"), big)
        dates(j.here("大的.mov"))
        let b2 = try j.copy()
        check("两个文件没有混在一起", b1.code == 3 && b2.code == 0 && j.content("大的.mov") == big, "代码 \(b1.code)、\(b2.code)")

        say(.copy, "旧版本的清单")
        let foreign = try dir("2_拷贝", "放回来的", "别的盘的记录")
        let list = "status\tsize\tmtime\tbirthtime\tsrc_ino\tsha256\trelpath\tdst_relpath\n"
            + (0 ..< 9).map { "OK\t\(500 + $0)\t1700000000\t1700000000\t\(20 + $0)\t-\tDCIM/\($0).mov\tDCIM/\($0).mov\n" }.joined()
        try Data(list.utf8).write(to: URL(fileURLWithPath: (foreign as NSString).appendingPathComponent("copy.manifest.tsv")))
        do {
            let code = try j.copy(log: foreign).code
            check("清单是另一块盘的：不拿它接着拷", false, "代码 \(code)")
        } catch { check("清单是另一块盘的：不拿它接着拷", "\(error)".contains("对不上"), "\(error)") }
        return checks
    }

    /// What is not there any more: on the source, in the copy, or both.
    private func goneSince() throws -> [TestScene.Check] {
        var checks: [TestScene.Check] = []
        func check(_ what: String, _ ok: Bool, _ detail: String = "") { checks.append(TestScene.Check(what, ok, ok ? "" : detail)) }
        func unreadable(_ j: Job, _ rel: String) -> FaultySource {
            let s = FaultySource(j.src)
            s.bad = [(rel, 0, 1 << 40)]
            return s
        }

        say(.copy, "没拷成的文件，后来改了名、删掉了，或者说了不拷它")
        let j = try Job(self, "没拷成的", seed: 19)
        for n in ["好的.mov", "坏的.mov"] { try j.put(j.here(n), 5000) }
        let a1 = try j.copy(io: unreadable(j, "坏的.mov"))
        check("（读不出来的：说出来）", a1.code == 1 && a1.problems == ["FAILED_READ 坏的.mov"], "\(a1.problems)")
        try fm.moveItem(atPath: j.here("坏的.mov"), toPath: j.here("改了名.mov"))
        let a2 = try j.copy()
        check("改了名、又能读了：拷好，不再提旧名字", a2.code == 0 && a2.problems.isEmpty && j.content("改了名.mov")?.count == 5000, "代码 \(a2.code)：\(a2.problems)")
        try j.put(j.here("没拷成.mov"), 5001)
        _ = try j.copy(io: unreadable(j, "没拷成.mov"))
        let a3 = try j.copy(io: unreadable(j, "没拷成.mov")) { $0.skipPaths = ["没拷成.mov", "写错的名字"] }
        check("说了不拷它：不算问题；写错的名字点出来", a3.code == 0 && a3.problems.isEmpty && a3.notes.contains("skip_unmatched 写错的名字"), "代码 \(a3.code)：\(a3.problems)，\(a3.notes)")
        _ = try j.copy(io: unreadable(j, "没拷成.mov"))
        try j.away(j.here("没拷成.mov"))
        let a4 = try j.copy(), a5 = try j.copy { $0.forgetGone = true }, a6 = try j.copy()
        check("从原盘上没了：说出来，直到你说是你删的", a4.code == 1 && a4.problems == ["GONE_UNCOPIED 没拷成.mov"] && a5.code == 0 && a6.code == 0,
              "代码 \(a4.code)、\(a5.code)、\(a6.code)：\(a4.problems)")

        say(.copy, "第一遍读不出来，第二遍连名字都没有了：盘正在坏下去")
        let w = try Job(self, "越来越坏", seed: 23)
        for n in ["好的.mov", "坏的.mov", "坏的文件夹/1.mov"] { try w.put(w.here("镜头/" + n), 5000) }
        for name in ["坏的.mov", "坏的文件夹"] {
            let odd = OddSource(w.src)
            odd.worse = ("镜头", name)
            let r = try w.copy(io: odd)
            check("“\(name)”没拷到：说出来", r.code == 1 && r.problems == ["GONE_UNCOPIED 镜头/" + name], "代码 \(r.code)：\(r.problems)")
            let again = try w.copy()
            check("又看得到、读得出来了：拷好", again.code == 0 && again.problems.isEmpty, "代码 \(again.code)：\(again.problems)")
            try w.away(w.there("镜头/" + name))                          // for the next one all of it is new
        }

        say(.copy, "拷了一半的、读不全的，后来从原盘上没了，你说是你删的；还有改了名的")
        let g = try Job(self, "你删掉的", seed: 29)
        func stopHalfway(_ rel: String) throws {
            let stop = StopFlag(), s = FaultySource(g.src)
            s.onRead = { r, at in if r == rel && at >= 24 << 20 { stop.set() } }
            _ = try g.copy(io: s, stop: stop)
        }
        try g.put(g.here("拷了一半.mov"), 48 << 20)
        try stopHalfway("拷了一半.mov")
        try g.away(g.here("拷了一半.mov"))
        for n in ["读不全.mov", "要改名.mov"] { try g.put(g.here(n), 1 << 20) }
        let spotty = FaultySource(g.src)
        spotty.bad = [("读不全.mov", 4096, 4096), ("要改名.mov", 4096, 4096)]
        _ = try g.copy(io: spotty)
        try g.away(g.here("读不全.mov"))
        try fm.moveItem(atPath: g.here("要改名.mov"), toPath: g.here("改好了.mov"))
        let g1 = try g.copy(), g2 = try g.copy { $0.forgetGone = true }, g3 = try g.copy()
        check("没了的一直说，直到你说是你删的；改了名又拷全了的不说", g1.code == 1 && g1.problems.sorted() == ["DAMAGED 读不全.mov", "HALF_COPIED 拷了一半.mov"]
              && g2.code == 0 && g3.code == 0 && g3.problems.isEmpty, "代码 \(g1.code)、\(g2.code)、\(g3.code)：\(g1.problems)，\(g2.problems)，\(g3.problems)")
        check("拷到的那一半还在，换成了能打开的名字", (g.content("拷了一半 (以前没拷完的 1).mov")?.count ?? 0) >= 24 << 20, "\(g2.notes)")
        try g.put(g.here("原来的名字.mov"), 48 << 20)
        try stopHalfway("原来的名字.mov")
        try fm.moveItem(atPath: g.here("原来的名字.mov"), toPath: g.here("新的名字.mov"))
        spotty.bad = [("新的名字.mov", 1 << 20, 4096)]
        let k1 = try g.copy(io: spotty), kept = fm.fileExists(atPath: g.there("原来的名字.mov" + Copier.partialSuffix)), k2 = try g.copy()
        check("改了名、这次却读不全：以前拷到的那一半留着，拷全了才不要", k1.problems == ["DAMAGED 新的名字.mov"] && kept && k1.notes.contains("half_left 原来的名字.mov")
              && k2.code == 0 && !fm.fileExists(atPath: g.there("原来的名字.mov" + Copier.partialSuffix)), "代码 \(k1.code)、\(k2.code)：\(k1.problems)，\(k1.notes)")

        say(.copy, "拷好以后，两边都删掉、都改名")
        for n in ["旧名字/1.mov", "旧名字/2.mov", "不要了/3.mov", "不要了/4.mov"] { try j.put(j.here(n), 6000) }
        _ = try j.copy()
        for top in [j.src, j.dst] {
            try fm.moveItem(atPath: top + "/旧名字", toPath: top + "/新名字")
            try j.away(top + "/不要了")
        }
        let b1 = try j.copy(), b2 = try j.verify(), b3 = try j.copy()
        check("两边都没有了：说一次，以后不再提；改了名的不提", b1.code == 1 && b1.problems == ["GONE_BOTH 不要了"] && b2.stats.problems == 0
              && b3.code == 0 && b3.problems.isEmpty, "代码 \(b1.code)、\(b3.code)：\(b1.problems)，\(b3.problems)")

        say(.copy, "有一份以前拷好的，更新的版本读不出来，后来又说不拷它了")
        let old = try j.put(j.here("工程.xml"), 9000)
        _ = try j.copy()
        try j.put(j.here("工程.xml"), 9100, mtime: 1_700_200_000)
        let d1 = try j.copy(io: unreadable(j, "工程.xml")), d2 = try j.copy(io: unreadable(j, "工程.xml")) { $0.skipPaths = ["工程.xml"] }
        var spoiled = old
        spoiled[100] ^= 1
        try j.write(j.there("工程.xml"), spoiled)
        let d3 = try j.verify(fresh: true)
        check("以前的那一份还在核对的范围里：坏了看得出来", d1.code == 1 && d2.code == 0 && d3.code == 1 && d3.stats.mismatch == 1, "代码 \(d1.code)、\(d2.code)、\(d3.code)")
        try j.away(j.there("工程.xml"))

        say(.copy, "体检说内容已被覆盖的文件，拷贝里有体检以前拷的")
        try j.put(j.here("盖掉了.mov"), 7000)
        _ = try j.copy()
        var f = CheckFindings()
        f.overwritten = ["盖掉了.mov"]
        let e1 = try j.copy(found: f)
        try j.away(j.here("盖掉了.mov"))
        let e2 = try j.copy(found: f)
        try j.away(j.there("盖掉了.mov"))
        let e3 = try j.copy(found: f)
        check("那一份还在就一直说，原盘上看不到它了也说；删掉了就不说", [e1, e2].allSatisfy { $0.code == 1 && $0.problems == ["OVERWRITTEN_IN_COPY 盖掉了.mov"] } && e3.code == 0,
              "代码 \(e1.code)、\(e2.code)、\(e3.code)：\(e2.problems)")

        say(.copy, "正在拷的文件夹改了名；先读不出来、后来又是空的文件夹")
        for k in 0 ..< 3 { try j.put(j.here("正在拷/\(k).mov"), 7000 + k) }
        let live = FaultySource(j.src), from = j.here("正在拷"), to = j.here("拷的时候改的名")
        live.onRead = { rel, _ in if rel == "正在拷/1.mov" { rename(from, to) } }
        let c1 = try j.copy(io: live)
        check("改了名的照样拷全，不误报", c1.code == 0 && (0 ..< 3).allSatisfy { j.content("拷的时候改的名/\($0).mov")?.count == 7000 + $0 }, "代码 \(c1.code)：\(c1.problems)")
        try j.put(j.here("里面有东西/片子.mov"), 8000)
        let odd = OddSource(j.src)
        odd.emptied = ("里面有东西", 1)
        let c2 = try j.copy(io: odd), c3 = try j.copy(io: odd), c4 = try j.copy()
        check("后来又说是空的：不当它真是空的", c2.code == 1 && c2.problems == ["DIR_UNREADABLE 里面有东西"] && c3.notes.contains("empty_folder_now 里面有东西"),
              "代码 \(c2.code)、\(c3.code)：\(c2.problems)，\(c3.notes)")
        check("它又好了：里面的也拷了", c4.code == 0 && j.content("里面有东西/片子.mov")?.count == 8000, "代码 \(c4.code)")
        return checks
    }

    /// Programs, accidents and the person have been at work on the copy.
    private func workedOn() throws -> [TestScene.Check] {
        var checks: [TestScene.Check] = []
        func check(_ what: String, _ ok: Bool, _ detail: String = "") { checks.append(TestScene.Check(what, ok, ok ? "" : detail)) }
        let j = try Job(self, "动过的拷贝", seed: 21), later = 1_700_300_000

        say(.copy, "没拷全的视频，有程序往里面写了一点东西（评分、编号）")
        let film = try j.put(j.here("视频.mov"), 900_000), spot = FaultySource(j.src)
        spot.bad = [("视频.mov", 98_304, 4096)]
        let a1 = try j.copy(io: spot)
        _ = try j.verify()
        var rated = j.content("视频.mov") ?? Data()
        rated.replaceSubrange(800_000 ..< 800_024, with: Data("<xmp:Rating>5</xmp:Ratin".utf8))
        try j.write(j.there("视频.mov"), rated, mtime: later)
        let a2 = try j.verify(), a3 = try j.copy(io: spot), a4 = try j.verify(), a5 = try j.copy(io: spot)
        check("还是没拷全：每次都说，写进去的也留着", [a1.code, a2.code, a3.code, a4.code, a5.code] == [1, 1, 1, 1, 1] && a5.problems == ["DAMAGED 视频.mov"]
              && j.content("视频.mov") == rated, "代码 \(a1.code)、\(a2.code)、\(a3.code)、\(a4.code)、\(a5.code)：\(a5.problems)")
        let a6 = try j.copy()
        check("能读全了：换成完整的，写过东西的另外留着", a6.code == 0 && j.content("视频.mov") == film && j.content("视频 (改过的不完整版本 1).mov") == rated, "代码 \(a6.code)：\(a6.notes)")

        say(.copy, "没拷全的视频，你换上了修好的一份")
        try j.put(j.here("第二段.mov"), 900_000)
        spot.bad = [("第二段.mov", 98_304, 4096)]
        _ = try j.copy(io: spot)
        _ = try j.verify()
        let mended = try j.put(j.there("第二段.mov"), 880_000, mtime: later)
        let b1 = try j.copy(io: spot), b2 = try j.verify()
        check("留着你的，不再说它没拷全", b1.code == 0 && b2.code == 0 && j.content("第二段.mov") == mended && b1.notes.contains("changed_in_copy 第二段.mov"), "代码 \(b1.code)、\(b2.code)：\(b1.problems)")

        say(.copy, "拷贝里变短了的文件：视频断在半路，字幕是你改短的")
        let whole = try j.put(j.here("第三段.mov"), 700_000), text = try j.put(j.here("字幕.srt"), 5000)
        _ = try j.copy()
        _ = try j.verify()
        try j.write(j.there("第三段.mov"), whole.prefix(300_000), mtime: later)
        let mine = try j.write(j.there("字幕.srt"), text.prefix(1000) + Data("我改的".utf8), mtime: later)
        let c1 = try j.verify(), c2 = try j.copy(), c3 = try j.verify()
        check("核对先说出来；再拷一次，视频补全，字幕留着你的", c1.code == 1 && c1.stats.sizeDiff == 2 && c2.code == 0 && c3.code == 0
              && j.content("第三段.mov") == whole && j.content("字幕.srt") == mine, "代码 \(c1.code)、\(c2.code)、\(c3.code)：变短的 \(c1.stats.sizeDiff) 个，\(c2.notes)")

        say(.copy, "你换上的一份，大小和日期都和拷贝时一样；这时原盘上有了更新的版本")
        try j.put(j.here("第四段.mov"), 600_000)
        _ = try j.copy()
        let better = try j.put(j.there("第四段.mov"), 600_000), newer = try j.put(j.here("第四段.mov"), 600_100, mtime: later)
        let d1 = try j.copy()
        check("新的拷过来，你换上的那一份也留着", d1.code == 0 && j.content("第四段.mov") == newer && j.content("第四段 (内容不一样的 1).mov") == better, "代码 \(d1.code)：\(d1.notes)")

        say(.copy, "拷贝里的一份读不出来了，原盘上的那一份加了标签")
        let fifth = try j.put(j.here("第五段.mov"), 5000)
        _ = try j.copy()
        chmod(j.there("第五段.mov"), 0)
        let b = Array("x".utf8)
        setxattr(j.here("第五段.mov"), "user.tag", b, b.count, 0, XATTR_NOFOLLOW)
        let e1 = try j.copy()
        check("再拷一份，读不出的放在旁边，其他的照常拷完", e1.code == 0 && j.content("第五段.mov") == fifth && e1.stats.keptAside == 1, "代码 \(e1.code)：\(e1.notes)")

        say(.copy, "更新的版本没拷成，旧的一份还在；再拷的时候，拷贝的文件夹打不开")
        try j.put(j.here("第六段.mov"), 5000)
        _ = try j.copy()
        try j.put(j.here("第六段.mov"), 5100, mtime: later)
        spot.bad = [("第六段.mov", 0, 1 << 40)]
        _ = try j.copy(io: spot)
        chmod(j.dst, 0)
        let f1 = try j.copy(io: spot)
        chmod(j.dst, 0o755)
        let f2 = try j.copy()
        check("说拷不了，不出错退出；打得开了就补上", f1.code == 2 && f2.code == 0 && j.content("第六段.mov")?.count == 5100, "代码 \(f1.code)、\(f2.code)：\(f2.problems)")

        say(.copy, "你改过的字幕：它的文件夹在拷贝里换了名字，后来你又把它改短了")
        let words = try j.put(j.here("场记/字幕.srt"), 4000), moved = "场记 (原来就在这里的 1)/字幕.srt"
        _ = try j.copy()
        _ = try j.verify()
        try j.away(j.here("场记"))
        try j.put(j.here("场记"), 3000)
        let g1 = try j.copy()
        try j.write(j.there(moved), words + Data("加了一行".utf8), mtime: later)
        let g2 = try j.verify()
        let short = try j.write(j.there(moved), words.prefix(2000), mtime: later + 60)
        let g3 = try j.copy(), g4 = try j.verify(), g5 = try j.verify(fresh: true)
        check("知道是你改的，不说它坏了", [g1.code, g2.code, g3.code, g4.code, g5.code] == [0, 0, 0, 0, 0] && g5.stats.changed >= 1 && j.content(moved) == short,
              "代码 \(g1.code)、\(g2.code)、\(g3.code)、\(g4.code)、\(g5.code)：变短的 \(g5.stats.sizeDiff) 个，不一样的 \(g5.stats.mismatch) 个")

        say(.copy, "拷好的文件，原盘上删了，拷贝里换成了同名的文件夹；没拷完的小文件，原盘上成了文件夹")
        try j.put(j.here("素材"), 4100)
        _ = try j.copy()
        for p in [j.here("素材"), j.there("素材")] { try j.away(p) }
        try j.put(j.there("素材/你放的.mov"), 100)
        try j.put(j.there("新的" + Copier.partialSuffix), 2000)
        try j.put(j.here("新的/里面.mov"), 3000)
        let h1 = try j.copy(), h2 = try j.verify(), h3 = try j.copy()
        check("各说一次，核对不再说它不对", h1.problems == ["GONE_BOTH 素材"] && h1.notes.contains("half_left 新的") && h2.stats.problems == 0 && h3.code == 0,
              "\(h1.problems)，\(h1.notes)；核对 \(h2.stats.problems) 个，代码 \(h3.code)")
        return checks
    }

    /// Tags, comments and rights, here and there.
    private func marksAndRights() throws -> [TestScene.Check] {
        var checks: [TestScene.Check] = []
        func check(_ what: String, _ ok: Bool, _ detail: String = "") { checks.append(TestScene.Check(what, ok, ok ? "" : detail)) }
        let comment = "com.apple.metadata:kMDItemFinderComment"
        func give(_ p: String, _ v: String) {
            guard let d = try? PropertyListSerialization.data(fromPropertyList: v, format: .binary, options: 0) else { return }
            _ = d.withUnsafeBytes { setxattr(p, comment, $0.baseAddress, d.count, 0, XATTR_NOFOLLOW) }
        }
        func has(_ p: String) -> String? {
            var b = [UInt8](repeating: 0, count: 512)
            let n = getxattr(p, comment, &b, b.count, 0, XATTR_NOFOLLOW)
            return n < 0 ? nil : (try? PropertyListSerialization.propertyList(from: Data(b[..<n]), format: nil)) as? String
        }

        say(.copy, "你在拷贝里写的注释、加的标签")
        let j = try Job(self, "注释", seed: 20)
        let one = try j.put(j.here("早就拷过.mov"), 9000)
        try j.put(j.here("会更新.mov"), 9000)
        try j.write(j.there("早就拷过.mov"), one)                      // by hand, in Finder
        give(j.there("早就拷过.mov"), "好条")
        let was = (try? Sys.lstat(Bytes(text: j.there("早就拷过.mov"))))?.st_ino
        let a1 = try j.copy()
        check("内容一样的早就在那里：留着那一份，注释也在", a1.code == 0 && a1.stats.keptAside == 0 && has(j.there("早就拷过.mov")) == "好条"
              && (try? Sys.lstat(Bytes(text: j.there("早就拷过.mov"))))?.st_ino == was, "\(a1.notes)")
        give(j.there("会更新.mov"), "用这条")
        let more = try j.put(j.here("会更新.mov"), 12_000, mtime: 1_700_100_000)
        let a2 = try j.copy()
        check("原盘上有了更新的版本：换上新的，注释还在", a2.code == 0 && j.content("会更新.mov") == more && has(j.there("会更新.mov")) == "用这条", "代码 \(a2.code)")
        give(j.here("会更新.mov"), "原盘上写的")
        let a3 = try j.copy()
        check("两边写的不一样：留着拷贝里的，并说出来", a3.code == 0 && has(j.there("会更新.mov")) == "用这条" && a3.notes.contains("marks_differ 会更新.mov"), "\(a3.notes)")

        say(.copy, "只读的文件；拷贝里的那一份一时读不出来")
        let whole = try j.put(j.here("只读.mov"), 1 << 20)
        chmod(j.here("只读.mov"), 0o444)
        let spot = FaultySource(j.src)
        spot.bad = [("只读.mov", 4096, 4096)]
        let b1 = try j.copy(io: spot)
        chmod(j.there("只读.mov"), 0)
        let b2 = try j.copy(io: spot)
        check("读不全的还是读不全，不当成你换上的", b1.code == 1 && b2.code == 1 && b2.problems == ["DAMAGED 只读.mov"], "代码 \(b1.code)、\(b2.code)：\(b2.problems)，\(b2.notes)")
        let b3 = try j.copy()
        check("能读了：补全", b3.code == 0 && j.content("只读.mov") == whole, "代码 \(b3.code)：\(b3.problems)")
        return checks
    }
}
