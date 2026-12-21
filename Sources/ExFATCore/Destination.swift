import Foundation
import Darwin

/// What keeps an item from being copied, or ends the whole run.
public enum Trouble: Error, CustomStringConvertible {
    case fatal(String)                  // the run cannot go on
    case stopped                        // the person stopped it (or the writer gave up and the reader has to end)
    case gone                           // the source disk is not there any more, or another one is in its place
    case changed(String)                // the source file is not the version whose copy was begun
    case unwritable(String, Int32)      // this one item cannot be stored in the destination

    public var description: String {
        switch self {
        case .fatal(let m): return m
        case .stopped: return "已停止"
        case .gone: return "源盘断开了"
        case .changed(let m): return "拷的时候文件变了：" + m
        case .unwritable(let what, let code): return what + "：" + errorText(code)
        }
    }
}

/// The folder the copies go to.  Nothing that is there already is ever overwritten: it gets another name.  Every name,
/// date and write that the disk refuses is reported; only a disk that is full or gone ends the run.
/// While this exists, no other copier can work in that folder: they would take each other's files for their own.
final class Destination {
    /// Errors that concern one item only; every other one ends the run.
    static let itemErrors: Set<Int32> = [ENAMETOOLONG, EILSEQ, EINVAL, EPERM, EACCES, EISDIR, ENOTDIR, EEXIST, ENOTEMPTY,
                                         ENOTSUP, EOPNOTSUPP, EFBIG]
    /// Dates (seconds since 1970) a format can store; others have turned into something else once the disk was ejected.
    static let dates: [String: ClosedRange<Double>] = ["hfs": 0 ... 2_212_122_495, "exfat": 315_532_800 ... 4_354_819_199,
                                                       "msdos": 315_532_800 ... 4_354_819_199]
    /// What HFS+ ignores when it compares two names (found by trying every code point).
    static func ignoredByHFS(_ v: UInt32) -> Bool {
        (0x200C ... 0x200F).contains(v) || (0x202A ... 0x202E).contains(v) || (0x206A ... 0x206F).contains(v) || v == 0xFEFF
    }

    let root: Bytes
    /// It was not there before.
    let isNew: Bool
    let id: VolumeID
    let node: String
    let dev: dev_t
    var fs: String { id.fsType }
    /// How this disk compares names: capital letters count, or they do not, or "ß" is the same as "ss" even.
    private enum Folding { case none, simple, full }
    private let folding: Folding
    /// For runs as administrator: whose files the copies are.
    let owner: Owner?
    /// Something in the destination got another name: its path, why, its new name.
    var onRenamed: (Bytes, String, String) throws -> Void = { _, _, _ in }
    /// Called while something long goes on here; may throw `Trouble.stopped`.
    var onWork: () throws -> Void = {}
    /// What the run itself needs where it is (its lists): it cannot get another name.
    var mustStay: (Bytes) -> Bool = { _ in false }
    private let suffix: String
    private var lock: Int32

    /// Makes the folder if it is not there yet.  `suffix`: what the names of half-written files end with.
    init(_ path: String, owner: Owner? = nil, suffix: String = Copier.partialSuffix) throws {
        root = Bytes(text: path)
        self.owner = owner
        self.suffix = suffix
        if let v = missingDisk(of: path) { throw Trouble.fatal("目标在“\(v)”里，可是那里没有接着硬盘") }
        try refuseLargeExFAT("目标文件夹", path)
        do {
            isNew = try Sys.look(root) == nil
            try FileManager.default.createDirectory(atPath: path, withIntermediateDirectories: true)
            (id, node) = try volumeID(of: root)
            folding = root.cString { pathconf($0, Int32(_PC_CASE_SENSITIVE)) } == 1 ? .none : id.fsType == "apfs" ? .full : .simple
            dev = try Sys.stat(root).st_dev
            lock = try Sys.open(root, O_RDONLY)
        } catch {
            throw Trouble.fatal("建不了目标文件夹 \(path)：\(errorWords(error))" + (errorCode(error) == EPERM ? "。" + howToAllow : ""))
        }
        if flock(lock, LOCK_EX | LOCK_NB) != 0 && errno == EWOULDBLOCK {
            throw Trouble.fatal("另一个程序正在往这个文件夹里拷：\(path)")
        }
        if isNew { own(root) }
    }

    deinit { release() }

    /// Others can work in the folder again.
    func release() {
        if lock >= 0 { Darwin.close(lock); lock = -1 }
    }

    private func own(_ p: Bytes) {
        if let o = owner { _ = p.cString { lchown($0, o.uid, o.gid) } }
    }

    /// How much can still be written to this disk; nil if it does not say.
    func room() -> UInt64? {
        var s = statfs()
        guard (try? Sys.call("statfs", root, { statfs($0, &s) })) != nil else { return nil }
        return UInt64(s.f_bavail) * UInt64(s.f_bsize)
    }

    /// Is the disk still there?
    func here() -> Bool { (try? volumeID(of: root)).map { $0.id.mount == id.mount && $0.id.isSameDisk(as: id) } ?? false }

    func trouble(_ what: String, _ e: SysError) -> Trouble {
        if !here() { return .fatal("目标盘断开了（\(what)）") }
        if Self.itemErrors.contains(e.code) { return .unwritable(what, e.code) }
        if e.code == ENOSPC || e.code == EDQUOT { return .fatal("目标盘写满了（\(what)）") }
        return .fatal("写目标盘出错，\(what)：\(errorText(e.code))")
    }

    /// Does something to the destination.  A lock on one of `locked` (copied there on an earlier run) is lifted.
    @discardableResult
    func perform<T>(_ what: @autoclosure () -> String, locked: [Bytes] = [], _ f: () throws -> T) throws -> T {
        do {
            return try f()
        } catch let e as SysError {
            guard e.code == EPERM || e.code == EACCES, unlock(locked) else { throw trouble(what(), e) }
        }
        do { return try f() } catch let e as SysError { throw trouble(what(), e) }
    }

    private func unlock(_ paths: [Bytes]) -> Bool {
        var done = false
        for p in paths {
            if let s = try? Sys.lstat(p), s.st_flags & UInt32(UF_IMMUTABLE) != 0,
               (try? Sys.lchflags(p, s.st_flags & ~UInt32(UF_IMMUTABLE))) != nil { done = true }
        }
        return done
    }

    /// Does something without which a copy is still a copy (dates, marks, attributes): once more if it fails, a lock
    /// lifted if there is one, and what is read-only made writable.  Then the error comes back, unless the disk is full or gone.
    func touch(_ p: Bytes, _ f: () throws -> Void) throws {
        do { try f() } catch let e as SysError {
            if e.code == EPERM || e.code == EACCES {
                _ = unlock([p])
                if let s = try? Sys.lstat(p), s.kind != S_IFLNK, s.st_mode & 0o200 == 0 { try? Sys.chmod(p, s.st_mode & 0o777 | 0o200) }
            } else { Thread.sleep(forTimeInterval: 0.05) }
            do { try f() } catch let e as SysError {
                if e.code == ENOSPC || e.code == EDQUOT || !here() { throw trouble("正在写 \(p.text)", e) }
                throw e
            }
        }
    }

    // MARK: folders and files

    /// What is there; nil when nothing is.  Only "there is nothing" counts as that: after any other error it is asked
    /// again, and then it is an error - else something that is there would be overwritten.
    func look(_ p: Bytes) throws -> stat? {
        var wait = 0.05
        while true {
            do { return try Sys.look(p) } catch let e as SysError {
                if wait > 1 || Self.itemErrors.contains(e.code) { throw trouble("看不了 \(p.text)", e) }
                Thread.sleep(forTimeInterval: wait)
                wait *= 6
            }
        }
    }

    /// True if the folder had to be made.
    func makeFolder(_ d: Bytes) throws -> Bool {
        if let s = try look(d) {
            if s.kind == S_IFDIR { return false }
            try moveAside(d)                                // a file with the folder's name
        }
        try perform("建不了文件夹 \(d.text)", locked: [d.folder]) { try Sys.mkdir(d) }
        if (try? Sys.lstat(d))?.st_dev != dev { throw Trouble.fatal("目标盘断开了（\(d.text) 会写到别的盘上）") }
        own(d)
        return true
    }

    /// Opens one of this copier's own unfinished files, or makes it.
    func open(_ p: Bytes, _ flags: Int32) throws -> Int32 {
        let fd = try perform("建不了文件 \(p.text)", locked: [p, p.folder]) { () -> Int32 in
            do { return try Sys.open(p, flags | O_CREAT | O_NOFOLLOW) } catch let e as SysError {
                // one that an earlier run has left can be read-only, or a link
                guard e.code == EACCES ? (try? Sys.chmod(p, 0o600)) != nil : e.code == ELOOP && (try? Sys.unlink(p)) != nil else { throw e }
                return try Sys.open(p, flags | O_CREAT | O_NOFOLLOW)
            }
        }
        if (try? Sys.fstat(fd))?.st_dev != dev {
            Darwin.close(fd)
            throw Trouble.fatal("目标盘断开了（\(p.text) 会写到别的盘上）")
        }
        if let o = owner { fchown(fd, o.uid, o.gid) }
        return fd
    }

    func write(_ fd: Int32, _ data: Bytes, at: UInt64, _ path: Bytes) throws {
        do { try Sys.pwrite(fd, data, at) } catch let e as SysError { throw trouble("正在写 \(path.text)", e) }
    }

    /// Something is in the way that this run did not write, or that is better than the new copy: it gets another name, one
    /// that nothing has yet.  `named`: as if it had this name now.
    func moveAside(_ p: Bytes, as named: Bytes? = nil, label: String = "原来就在这里的", why: String = "原来就在那里的") throws {
        let d = p.folder, name = (named ?? p).lastName, flags = (try? Sys.lstat(p))?.st_flags ?? 0
        if mustStay(p) { throw Trouble.fatal("拷贝记录占着 \(p.text) 的位置：请换一个记录文件夹") }
        var was = named ?? p
        if named == nil, let n = Sys.realName(p), nameKey(n) != nameKey(name) { was = d.child(n) }
        var k = 0
        while true {
            k += 1
            let new = d.child(Self.withRoom(name, " (\(label) \(k))"))
            if try look(new) != nil { continue }
            do { try perform("改不了名 \(p.text)", locked: [p, d]) { try Sys.renameNew(p, new) } } catch Trouble.unwritable(_, let code) where code == EEXIST { continue }
            if flags & UInt32(UF_IMMUTABLE) != 0 { try? Sys.lchflags(new, flags) }       // it stays locked
            return try onRenamed(was, why, new.lastName.text)
        }
    }

    /// A finished file gets its name.  `replacing`: what has that name may go.  Otherwise false if something has it.
    func put(_ tmp: Bytes, _ dp: Bytes, replacing: Bool) throws -> Bool {
        do {
            try perform("放不到位 \(dp.text)", locked: [dp, dp.folder]) { if replacing { try Sys.rename(tmp, dp) } else { try Sys.renameNew(tmp, dp) } }
            return true
        } catch Trouble.unwritable(_, let code) where code == EEXIST && !replacing { return false }
    }

    /// What a comparison says.  What cannot be read is neither the same nor another.
    enum Compared { case same, other, unreadable }

    /// Reads from a file here in order to compare it.  An error that passes is none: not a hiccup of the disk, and not that a
    /// descriptor from before the disk was away for a moment fails for ever.
    private final class Reader {
        private let dest: Destination, path: Bytes
        private var fd: Int32 = -1

        init(_ dest: Destination, _ path: Bytes) { self.dest = dest; self.path = path }
        deinit { close() }
        private func close() { if fd >= 0 { Darwin.close(fd); fd = -1 } }

        func read(_ n: Int, _ at: UInt64) throws -> Bytes {
            var waits = [0.3, 0.7, 2.0]
            while true {
                do {
                    if fd < 0 {
                        fd = try Sys.open(path, O_RDONLY | O_NOFOLLOW)
                        _ = fcntl(fd, F_NOCACHE, 1)
                    }
                    return try Sys.pread(fd, n, at)
                } catch let e as SysError {
                    close()
                    guard !waits.isEmpty, Copier.diskErrors.contains(e.code) || Copier.passingErrors.contains(e.code) else {
                        if dest.here() { throw e }
                        throw dest.trouble("正在读 \(path.text)", e)
                    }
                    let until = monotonic() + waits.removeFirst()
                    while monotonic() < until {
                        try dest.onWork()
                        Thread.sleep(forTimeInterval: 0.1)
                    }
                }
            }
        }
    }

    /// Is the content of a file here the one with this SHA-256?
    func compare(_ p: Bytes, _ digest: String) throws -> Compared {
        do { return try self.digest(of: p) == digest ? .same : .other } catch is SysError { return .unreadable }
    }
    func hasContent(_ p: Bytes, _ digest: String) throws -> Bool { try compare(p, digest) == .same }

    /// The SHA-256 of a file here.
    func digest(of p: Bytes) throws -> String {
        var h = SHA256Stream(), at: UInt64 = 0
        let r = Reader(self, p)
        while true {
            try onWork()
            let b = try r.read(Copier.chunk, at)
            b.withUnsafeBytes { h.update($0) }
            at += UInt64(b.count)
            if b.count < Copier.chunk { return h.hexDigest() }
        }
    }

    /// Are the first `n` bytes of two files here the same, apart from the parts `except` (in order)?
    func agree(_ a: Bytes, _ b: Bytes, _ n: UInt64, except: [Range<UInt64>] = []) throws -> Compared {
        let ra = Reader(self, a), rb = Reader(self, b)
        var at: UInt64 = 0, skip = except[...]
        do {
            while at < n {
                try onWork()
                let want = Int(min(UInt64(Copier.chunk), n - at)), end = at + UInt64(want)
                var x = try ra.read(want, at), y = try rb.read(want, at)
                guard x.count == want, y.count == want else { return .other }
                while let r = skip.first, r.lowerBound < end {
                    for i in Int(max(r.lowerBound, at) - at) ..< Int(min(max(r.upperBound, at), end) - at) { x[i] = 0; y[i] = 0 }
                    if r.upperBound > end { break }
                    skip.removeFirst()
                }
                if x != y { return .other }
                at = end
            }
        } catch is SysError { return .unreadable }
        return .same
    }

    /// Is there nothing in the file `a` that `b` has not: is every part of it the same there, or just zeros?  (Not if one of
    /// them cannot be read: then nobody knows.)
    func isPoorer(_ a: Bytes, than b: Bytes) throws -> Bool {
        guard let n = try? Sys.lstat(a).bytes, let m = try? Sys.lstat(b).bytes, n <= m else { return false }
        let ra = Reader(self, a), rb = Reader(self, b)
        var at: UInt64 = 0
        do {
            while at < UInt64(n) {
                try onWork()
                let want = Int(min(UInt64(Copier.chunk), UInt64(n) - at)), x = try ra.read(want, at), y = try rb.read(want, at)
                guard x.count == want, y.count == want else { return false }
                if x != y {
                    for i in stride(from: 0, to: want, by: 512) {
                        let r = i ..< min(i + 512, want)
                        if x[r] != y[r], x[r].contains(where: { $0 != 0 }) { return false }
                    }
                }
                at += UInt64(want)
            }
        } catch is SysError { return false }
        return true
    }

    /// Parts of the file `new` that could not be read off the source, but could at an earlier try, are taken from the copy of then,
    /// `old` (what could not be read is zeros there).  Returns what is still missing, and whether the old one could be read: if not,
    /// nobody knows what else is in it.
    func fill(_ new: Bytes, from old: Bytes, _ bad: [Copier.Bad]) throws -> (left: [Copier.Bad], all: Bool) {
        let r = Reader(self, old), fd = try open(new, O_RDWR)
        defer { Darwin.close(fd) }
        var left: [Copier.Bad] = [], all = true
        for x in bad {
            var at = x.offset
            let end = x.offset + UInt64(x.length)
            while at < end {
                try onWork()
                let n = Int(min(UInt64(Copier.small), end - at))
                var d = Bytes()
                if all { do { d = try r.read(n, at) } catch is SysError { all = false } }
                for i in stride(from: 0, to: n, by: Copier.tiny) {
                    let m = min(Copier.tiny, n - i), here = at + UInt64(i)
                    if d.count >= i + m, d[i ..< i + m].contains(where: { $0 != 0 }) { try write(fd, Bytes(d[i ..< i + m]), at: here, new) }
                    else if let l = left.last, l.offset + UInt64(l.length) == here, l.code == x.code { left[left.count - 1].length += m }
                    else { left.append(Copier.Bad(offset: here, length: m, code: x.code)) }
                }
                at += UInt64(n)
            }
        }
        return (left, all)
    }

    /// Is there, in one of these parts of a file here, still a piece of zeros as they stand for what could not be read?  `moved`: how much
    /// longer (or shorter) the file is now: what was inserted at its beginning has moved all that comes after it.
    func hasZeros(_ p: Bytes, _ size: Int64, _ parts: [Range<UInt64>], moved: Int64) throws -> Bool {
        let r = Reader(self, p)
        for by in moved == 0 ? [0] : [0, moved] {
            for x in parts {
                let (from, over) = Int64(clamping: x.lowerBound).addingReportingOverflow(by), end = min(Int64(clamping: x.upperBound) + by, size)
                if over || from < 0 { continue }
                if from >= size { return true }                   // it ends before that
                var at = from
                while at < end {
                    try onWork()
                    let n = Int(min(Int64(Copier.small), end - at)), d: Bytes
                    do { d = try r.read(n, UInt64(at)) } catch is SysError { return true }
                    for i in stride(from: 0, to: d.count, by: Copier.tiny) where !d[i ..< min(i + Copier.tiny, d.count)].contains(where: { $0 != 0 }) { return true }
                    if d.count < n { break }
                    at += Int64(n)
                }
            }
        }
        return false
    }

    /// The beginning of a file here; nil if it cannot be read.
    func start(of p: Bytes, _ n: Int) throws -> Bytes? { do { return try Reader(self, p).read(n, 0) } catch is SysError { return nil } }

    /// Some bytes of a file here; nil if they cannot be had at once.
    func peek(_ p: Bytes, _ n: Int, _ at: UInt64) -> Bytes? {
        guard let fd = try? Sys.open(p, O_RDONLY | O_NOFOLLOW) else { return nil }
        defer { Darwin.close(fd) }
        _ = fcntl(fd, F_NOCACHE, 1)
        return (try? Sys.pread(fd, n, at)).flatMap { $0.count == n ? $0 : nil }
    }

    // MARK: names

    /// Length of a name the way HFS+ counts it.
    static func units(_ s: String) -> Int { s.decomposedStringWithCanonicalMapping.utf16.count }

    /// NAME(extra).EXT, with NAME cut where the whole would be too long for a file name.
    static func withRoom(_ name: Bytes, _ extra: String, limit: Int = 255) -> Bytes {
        let s = name.text
        var stem = s, ext = ""
        if let dot = s.lastIndex(of: "."), dot != s.startIndex, units(String(s[dot...])) <= 40 {
            stem = String(s[..<dot])
            ext = String(s[dot...])
        }
        while !stem.isEmpty && units(stem) + units(extra) + units(ext) > limit { stem.removeLast() }
        return Bytes(text: stem + extra + ext)
    }

    /// Is this a name that `moveAside` has given?
    static func isAside(_ name: Bytes) -> Bool {
        let s = name.text
        return s.contains(" (") && ["原来就在这里的", "旧的完整版本", "旧的不完整版本", "改过的不完整版本", "内容不一样的", "以前没拷完的", "读不出的"].contains { s.contains(" (\($0) ") }
    }

    /// Two names with the same key are one and the same for the destination.  (It has a table of its own for that, so it can
    /// know more such pairs: see `Copier.apart`.)
    func nameKey(_ name: Bytes) -> String {
        var s = name.text
        if fs == "hfs", folding != .none, s.unicodeScalars.contains(where: { Self.ignoredByHFS($0.value) }) {
            var u = String.UnicodeScalarView()
            u.append(contentsOf: s.unicodeScalars.filter { !Self.ignoredByHFS($0.value) })
            s = String(u)
        }
        switch folding {
        case .none: return s.decomposedStringWithCanonicalMapping
        case .simple: return s.decomposedStringWithCanonicalMapping.lowercased()
        case .full: return Self.folded(name)
        }
    }

    /// Names that any disk could take for the same have the same one.
    static func folded(_ name: Bytes) -> String { name.text.decomposedStringWithCanonicalMapping.folding(options: .caseInsensitive, locale: nil) }

    private static let nameErrors: Set<Int32> = [ENAMETOOLONG, EILSEQ, EINVAL]

    func canStore(_ dir: Bytes, _ name: Bytes) -> Bool {
        if name.contains(0) { return false }
        let p = dir.child(name)
        if name.count > 60 || p.count > 300 {
            do { _ = try Sys.lstat(p); return true } catch {
                if let e = error as? SysError, Self.nameErrors.contains(e.code) { return false }
            }
        }
        if isUTF8(name) && plain(name) == name { return true }
        // characters that may not be allowed: only a try can tell
        let q = partialPath(p)
        do {
            Darwin.close(try Sys.open(q, O_WRONLY | O_CREAT | O_EXCL))
            try? Sys.unlink(q)
            return true
        } catch {
            return !Self.nameErrors.contains((error as? SysError)?.code ?? 0)
        }
    }

    /// "%FF" for every byte that is not part of a character: HFS+ itself stores such a name in this way.
    private static func percent(_ name: Bytes) -> String {
        var out = Bytes(), i = 0
        while i < name.count {
            if let n = (1 ... 4).first(where: { i + $0 <= name.count && isUTF8(Bytes(name[i ..< i + $0])) }) {
                out += name[i ..< i + n]
                i += n
            } else {
                out += Bytes(text: String(format: "%%%02X", name[i]))
                i += 1
            }
        }
        return out.text
    }

    /// The name with "_" for every character that the destination may refuse.
    func plain(_ name: Bytes) -> Bytes {
        let strict = ["exfat", "msdos", "ntfs", "smbfs"].contains(fs), isText = isUTF8(name)
        if !strict && !name.contains(where: { $0 >= 0x80 || $0 == 0 }) { return name }
        var changed = !isText
        var out = String.UnicodeScalarView()
        for u in (isText ? name.text : Self.percent(name)).unicodeScalars {
            let c = u.properties.generalCategory
            let bad = u.value == 0 || c == .unassigned || c == .surrogate || (strict && (u.value < 0x20 || "\"*:<>?\\|".unicodeScalars.contains(u)))
            out.append(bad ? "_" : u)
            changed = changed || bad
        }
        if strict, let l = out.last, l == "." || l == " " {
            out.removeLast()
            out.append("_")
            changed = true
        }
        return changed ? Bytes(text: String(out)) : name
    }

    /// `stored`, or a name made from it if this disk cannot store that one.
    func fitting(_ dir: Bytes, _ name: Bytes, _ stored: Bytes) -> Bytes {
        if canStore(dir, stored) { return stored }
        for limit in [240, 120, 60, 30] {
            let n = Self.withRoom(plain(stored), "~" + sha256Hex(name).prefix(8), limit: limit)
            if canStore(dir, n) { return n }
        }
        return stored                                       // the folders above it are too long already: listed as not copied
    }

    /// Where a file grows until it is complete.
    func partialPath(_ p: Bytes) -> Bytes {
        let name = p.lastName, long = p + Bytes(text: suffix), room = Int(PATH_MAX) - 1 - (p.count - name.count)
        if long.count >= Int(PATH_MAX) { return p.folder.child(Bytes(text: "." + sha256Hex(name).prefix(max(min(room - 1, 24), 1)))) }
        if name.count > 80, Self.units(name.text) + suffix.utf8.count > 255 { return p.folder.child(Bytes(text: "." + sha256Hex(name).prefix(24) + suffix)) }
        return long
    }

    // MARK: dates

    func canStore(date t: Double) -> Bool { Self.canStore(date: t, fs) }
    static func canStore(date t: Double, _ fs: String) -> Bool { dates[fs]?.contains(t) ?? true }

    /// The date, or the nearest one that this disk can store.
    func storable(_ t: timespec) -> timespec {
        guard let r = Self.dates[fs], !r.contains(t.seconds) else { return t }
        return timespec(tv_sec: Int(t.seconds < r.lowerBound ? r.lowerBound : r.upperBound), tv_nsec: 0)
    }

    /// (Lists of older versions can have a date that the disk cannot store: what it shows then says nothing.)
    func sameDate(_ have: Double, _ want: Double) -> Bool { Self.sameDate(have, want, fs) }
    static func sameDate(_ have: Double, _ want: Double, _ fs: String) -> Bool { abs(have - want) < 2.5 || !canStore(date: want, fs) }

    /// Everything that was written is now really written.
    func flush() throws {
        do { try Sys.flushVolume(root) } catch let e as SysError { throw Trouble.fatal("目标盘没能把内容全部写下去：\(errorText(e.code))") }
    }
}

/// On an exFAT disk beyond 16 TiB even a new folder can destroy files.  So this is asked before anything is made: of the last folder on
/// the way to `path` that is there already.
public func refuseLargeExFAT(_ what: String, _ path: String) throws {
    var p = Bytes(text: path), id = try? volumeID(of: p).id
    while id == nil && p.count > 1 { p = p.folder; id = try? volumeID(of: p).id }
    if let i = id, i.fsType == "exfat", i.size > sixteenTiB {
        throw Trouble.fatal("\(what)在一块大于 16 TiB 的 exFAT 盘上：Mac 往这种盘里写东西会写坏它，请换一块盘")
    }
}
