import Foundation
import Darwin
import CryptoKit
import IOKit

// The system calls behind copying, checking and reading out.  Every one of them reports its error: an error that is
// swallowed is how a copy comes to say "fine" when it is not.

/// A name or a path exactly as the file system gives it: bytes.  Swift's String is not safe for that: it takes an "é"
/// written in two ways for the same text, and a tab followed by an accent for one character.
public typealias Bytes = [UInt8]

extension Array where Element == UInt8 {
    public init(text s: String) { self = Array(s.utf8) }
    public var text: String { String(decoding: self, as: UTF8.self) }

    /// `name` inside this folder ("" is the top of a copy).
    public func child(_ name: Bytes) -> Bytes {
        if isEmpty { return name }
        var p = self
        p.reserveCapacity(count + name.count + 1)
        if p.last != 0x2F { p.append(0x2F) }
        p += name
        return p
    }

    /// The folder part of a path; "" when there is none.
    var folder: Bytes {
        guard let i = lastIndex(of: 0x2F) else { return [] }
        return i == 0 ? [0x2F] : Array(self[..<i])
    }

    var lastName: Bytes { lastIndex(of: 0x2F).map { Array(self[($0 + 1)...]) } ?? self }

    /// (For macOS a path ends at the first zero byte: with one inside it would be another path.  An empty one is found nowhere.)
    func cString<T>(_ f: (UnsafePointer<CChar>) throws -> T) rethrows -> T {
        var z = contains(0) ? [] : self
        z.append(0)
        return try z.withUnsafeBufferPointer { b in
            try b.baseAddress!.withMemoryRebound(to: CChar.self, capacity: b.count) { try f($0) }
        }
    }
}

/// A system call that failed, with its error number.
public struct SysError: Error, CustomStringConvertible {
    public let what: String
    public let code: Int32
    /// the names that had come when the listing of a folder broke off
    public var listed: [(name: Bytes, type: UInt8)] = []
    public init(_ what: String, _ code: Int32) { self.what = what; self.code = code }
    public var name: String { errnoName(code) }
    public var description: String { what + "：" + errorText(code) }
}

/// The system's number for what went wrong, also when Foundation reports it.
func errorCode(_ error: Error) -> Int32? {
    if let e = error as? SysError { return e.code }
    var n: NSError? = error as NSError
    while let x = n {
        if x.domain == NSPOSIXErrorDomain { return Int32(truncatingIfNeeded: x.code) }
        n = x.userInfo[NSUnderlyingErrorKey] as? NSError
    }
    return nil
}

/// What went wrong, in Chinese.  (Foundation's own words are in the language of the system, and long.)
func errorWords(_ error: Error) -> String {
    if let e = error as? SysError { return e.description }
    if let e = error as? Trouble { return "\(e)" }
    return errorCode(error).map(errorText) ?? error.localizedDescription
}

/// The sum, or the largest number there is: a damaged disk can tell any size.
func plus(_ a: UInt64, _ b: UInt64) -> UInt64 {
    let (s, over) = a.addingReportingOverflow(b)
    return over ? .max : s
}

/// What an error number means, in a few words.
func errorText(_ code: Int32) -> String {
    switch code {
    case EIO, ENXIO, ENODEV: return "读写出错（\(errnoName(code))）"
    case EACCES, EPERM: return "没有权限（\(errnoName(code))）"
    case ENOENT: return "找不到了（ENOENT）"
    case ENOSPC, EDQUOT: return "盘写满了（\(errnoName(code))）"
    case EROFS: return "这块盘是只读的（EROFS）"
    case ENAMETOOLONG: return "名字太长（ENAMETOOLONG）"
    case EILSEQ: return "名字里有存不了的字符（EILSEQ）"
    case EINVAL: return "系统不给读（EINVAL）"
    case EFBIG: return "文件太大（EFBIG）"
    case EEXIST: return "那里已经有同名的东西了（EEXIST）"
    case ENOTDIR: return "路径里有一段不是文件夹（ENOTDIR）"
    case EISDIR: return "那里是一个文件夹，不是文件（EISDIR）"
    case ELOOP: return "替身绕成了圈（ELOOP）"
    case EBUSY: return "正被别的程序占着（EBUSY）"
    case ETIMEDOUT: return "等了很久没有回应（ETIMEDOUT）"
    case ENOTCONN, ESTALE: return "连接断开了（\(errnoName(code))）"
    case ENOTSUP, EOPNOTSUPP: return "这个盘的格式不支持（\(errnoName(code))）"
    case EMFILE, ENFILE: return "同时打开的文件太多了（\(errnoName(code))）"
    default: return String(cString: strerror(code)) + "（\(errnoName(code))）"
    }
}

func errnoName(_ e: Int32) -> String {
    let names: [Int32: String] = [
        EPERM: "EPERM", ENOENT: "ENOENT", EINTR: "EINTR", EIO: "EIO", ENXIO: "ENXIO", EBADF: "EBADF", EACCES: "EACCES",
        EBUSY: "EBUSY", EEXIST: "EEXIST", ENODEV: "ENODEV", ENOTDIR: "ENOTDIR", EISDIR: "EISDIR", EINVAL: "EINVAL",
        EMFILE: "EMFILE", EFBIG: "EFBIG", ENOSPC: "ENOSPC", EROFS: "EROFS", EDQUOT: "EDQUOT", ESTALE: "ESTALE",
        ENOTCONN: "ENOTCONN", ETIMEDOUT: "ETIMEDOUT", ELOOP: "ELOOP", ENAMETOOLONG: "ENAMETOOLONG", ENOTEMPTY: "ENOTEMPTY",
        ENOTSUP: "ENOTSUP", EOPNOTSUPP: "EOPNOTSUPP", EILSEQ: "EILSEQ", ENOATTR: "ENOATTR"]
    return names[e] ?? "errno\(e)"
}

/// stat(2); inside `Sys` that name means something else.
private func followingStat(_ p: UnsafePointer<CChar>, _ s: inout stat) -> Int32 { stat(p, &s) }

public enum Sys {
    static func lstat(_ p: Bytes) throws -> stat {
        var s = Darwin.stat()
        let e: Int32 = p.cString { Darwin.lstat($0, &s) == 0 ? 0 : errno }
        if e != 0 { throw SysError("lstat", e) }
        return s
    }

    static func stat(_ p: Bytes) throws -> Darwin.stat {
        var s = Darwin.stat()
        let e: Int32 = p.cString { followingStat($0, &s) == 0 ? 0 : errno }
        if e != 0 { throw SysError("stat", e) }
        return s
    }

    static func fstat(_ fd: Int32) throws -> Darwin.stat {
        var s = Darwin.stat()
        if Darwin.fstat(fd, &s) != 0 { throw SysError("fstat", errno) }
        return s
    }

    static func exists(_ p: Bytes) -> Bool { (try? lstat(p)) != nil }

    /// What is there; nil only when nothing is.  Any other error is an error: what cannot be seen may well be there.
    static func look(_ p: Bytes) throws -> stat? {
        do { return try lstat(p) } catch let e as SysError where e.code == ENOENT || e.code == ENOTDIR { return nil }
    }

    static func open(_ p: Bytes, _ flags: Int32, _ mode: mode_t = 0o644) throws -> Int32 {
        let (fd, e): (Int32, Int32) = p.cString { let f = Darwin.open($0, flags | O_CLOEXEC, mode); return (f, errno) }
        if fd < 0 { throw SysError("open", e) }
        return fd
    }

    /// `n` bytes from `at`; fewer only at the end of the file.
    static func pread(_ fd: Int32, _ p: UnsafeMutableRawPointer, _ n: Int, _ at: UInt64) throws -> Int {
        var got = 0, broken = 0
        while got < n {
            let r = Darwin.pread(fd, p + got, n - got, off_t(at) + off_t(got))
            if r < 0 {
                let e = errno
                if e == EINTR, broken < 1000 { broken += 1; continue }
                throw SysError("read", e)
            }
            if r == 0 { break }
            got += r
        }
        return got
    }

    /// The same, as a new array.
    static func pread(_ fd: Int32, _ n: Int, _ at: UInt64) throws -> Bytes {
        try Bytes(unsafeUninitializedCapacity: n) { b, count in
            count = n == 0 ? 0 : try pread(fd, b.baseAddress!, n, at)
        }
    }

    static func pwrite(_ fd: Int32, _ data: Bytes, _ at: UInt64) throws {
        try data.withUnsafeBytes { b in
            var done = 0, broken = 0
            while done < b.count {
                let r = Darwin.pwrite(fd, b.baseAddress! + done, b.count - done, off_t(at) + off_t(done))
                if r < 0 {
                    let e = errno
                    if e == EINTR, broken < 1000 { broken += 1; continue }
                    throw SysError("write", e)
                }
                done += r
            }
        }
    }

    static func call(_ what: String, _ p: Bytes, _ f: (UnsafePointer<CChar>) -> Int32) throws {
        let e: Int32 = p.cString { f($0) == 0 ? 0 : errno }
        if e != 0 { throw SysError(what, e) }
    }

    static func mkdir(_ p: Bytes) throws { try call("mkdir", p) { Darwin.mkdir($0, 0o755) } }
    static func unlink(_ p: Bytes) throws { try call("unlink", p) { Darwin.unlink($0) } }
    static func chmod(_ p: Bytes, _ m: mode_t) throws { try call("chmod", p) { Darwin.chmod($0, m) } }
    static func lchflags(_ p: Bytes, _ f: UInt32) throws { try call("chflags", p) { Darwin.lchflags($0, f) } }
    static func rename(_ a: Bytes, _ b: Bytes) throws {
        try b.cString { bp in try call("rename", a) { Darwin.rename($0, bp) } }
    }
    /// Renames only if nothing is at `b` (EEXIST).  A disk that cannot promise that is asked first.
    static func renameNew(_ a: Bytes, _ b: Bytes) throws {
        do {
            try b.cString { bp in try call("rename", a) { renamex_np($0, bp, UInt32(RENAME_EXCL)) } }
        } catch let e as SysError where e.code == ENOTSUP || e.code == EOPNOTSUPP || e.code == EINVAL {
            if try look(b) != nil { throw SysError("rename", EEXIST) }
            try rename(a, b)
        }
    }
    static func symlink(_ target: Bytes, _ at: Bytes) throws {
        try target.cString { t in try call("symlink", at) { Darwin.symlink(t, $0) } }
    }

    static func readlink(_ p: Bytes) throws -> Bytes {
        var b = Bytes(repeating: 0, count: Int(MAXPATHLEN) + 1)
        let (n, e): (Int, Int32) = p.cString { c in
            b.withUnsafeMutableBytes { m in
                let r = Darwin.readlink(c, m.baseAddress!.assumingMemoryBound(to: CChar.self), Int(MAXPATHLEN))
                return (r, errno)
            }
        }
        if n < 0 { throw SysError("readlink", e) }
        return Bytes(b[..<n])
    }

    /// What is in a folder, with the types readdir gives.
    static func list(_ dir: Bytes) throws -> [(name: Bytes, type: UInt8)] {
        let (d, e) = dir.cString { (opendir($0), errno) }
        guard let d = d else { throw SysError("opendir", e) }
        defer { closedir(d) }
        let nameAt = MemoryLayout<dirent>.offset(of: \dirent.d_name)!
        var out: [(Bytes, UInt8)] = []
        while true {
            errno = 0
            guard let ent = readdir(d) else {
                let e = errno
                if e == 0 { return out }
                var broken = SysError("readdir", e)
                broken.listed = out
                throw broken
            }
            let name = Bytes(UnsafeRawBufferPointer(start: UnsafeRawPointer(ent) + nameAt, count: Int(ent.pointee.d_namlen)))
            if name == [0x2E] || name == [0x2E, 0x2E] { continue }
            out.append((name, ent.pointee.d_type))
        }
    }

    static func xattrNames(_ p: Bytes) throws -> [Bytes] {
        try p.cString { c in
            let n = listxattr(c, nil, 0, XATTR_NOFOLLOW)
            if n < 0 { throw SysError("listxattr", errno) }
            if n == 0 { return [] }
            var b = [CChar](repeating: 0, count: n)
            let m = listxattr(c, &b, n, XATTR_NOFOLLOW)
            if m < 0 { throw SysError("listxattr", errno) }
            return b[..<m].split(separator: 0).map { $0.map { UInt8(bitPattern: $0) } }
        }
    }

    static func xattr(_ p: Bytes, _ name: Bytes) throws -> Bytes {
        try p.cString { c in
            try name.cString { nm in
                let n = getxattr(c, nm, nil, 0, 0, XATTR_NOFOLLOW)
                if n < 0 { throw SysError("getxattr", errno) }
                var v = Bytes(repeating: 0, count: max(n, 1))
                let m = getxattr(c, nm, &v, n, 0, XATTR_NOFOLLOW)
                if m < 0 { throw SysError("getxattr", errno) }
                return Bytes(v[..<m])
            }
        }
    }

    /// An attribute of something in the copy, nil if it has none.  Not to get an answer is something else: it is asked once more, and then it is an error.
    /// ("Not permitted" is an answer: this cannot have any, like a "._" file on an exFAT disk.)
    static func xattrIfAny(_ p: Bytes, _ name: Bytes) throws -> Bytes? {
        func ask() throws -> Bytes? {
            do { return try xattr(p, name) } catch let e as SysError where [ENOATTR, ENOENT, EPERM, ENOTSUP, EOPNOTSUPP].contains(e.code) { return nil }
        }
        do { return try ask() } catch is SysError { Thread.sleep(forTimeInterval: 0.05) }
        return try ask()
    }

    static func setXattr(_ p: Bytes, _ name: Bytes, _ value: Bytes) throws {
        try name.cString { nm in
            try call("setxattr", p) { c in value.withUnsafeBytes { setxattr(c, nm, $0.baseAddress, $0.count, 0, XATTR_NOFOLLOW) } }
        }
    }

    static func removeXattr(_ p: Bytes, _ name: Bytes) throws {
        try name.cString { nm in try call("removexattr", p) { removexattr($0, nm, XATTR_NOFOLLOW) } }
    }

    /// Creation and modification date, of a link itself and not of what it points to.
    static func setTimes(_ p: Bytes, created: timespec, modified: timespec) throws {
        var al = attrlist()
        al.bitmapcount = u_short(ATTR_BIT_MAP_COUNT)
        al.commonattr = attrgroup_t(ATTR_CMN_CRTIME) | attrgroup_t(ATTR_CMN_MODTIME)
        var buf = (created, modified)
        try call("setattrlist", p) { c in
            withUnsafeMutableBytes(of: &buf) { setattrlist(c, &al, $0.baseAddress, MemoryLayout<timespec>.stride * 2, UInt32(FSOPT_NOFOLLOW)) }
        }
    }

    /// Have macOS write everything it still holds for this volume, and wait for it.
    static func flushVolume(_ p: Bytes) throws {
        do {
            try call("sync", p) { sync_volume_np($0, SYNC_VOLUME_FULLSYNC | SYNC_VOLUME_WAIT) }
        } catch let e as SysError {
            if ![ENOTSUP, EOPNOTSUPP, EINVAL, ENOTTY].contains(e.code) { throw e }
            sync()
        }
    }

    /// Write out and throw away what macOS has of this file in memory, so that it is then read from the disk.
    /// (F_NOCACHE is not enough for that: it still hands out what is in memory.)  False if that did not work.
    @discardableResult
    static func forgetCached(_ fd: Int32, size: UInt64, from: UInt64 = 0) -> Bool {
        guard size > 0 else { return true }
        let n = Int(size)
        guard let a = mmap(nil, n, PROT_READ, MAP_SHARED, fd, off_t(from)), a != MAP_FAILED else { return false }
        defer { munmap(a, n) }
        guard msync(a, n, MS_SYNC | MS_INVALIDATE) == 0 else { return false }
        // what another program holds on to stays there all the same
        let page = Int(getpagesize()), step = 1 << 30
        var there = [CChar](repeating: 0, count: min(n, step) / page + 1)
        for at in stride(from: 0, to: n, by: step) {
            let m = min(step, n - at)
            if mincore(a + at, m, &there) != 0 { return true }
            if there[..<((m + page - 1) / page)].contains(where: { $0 & 1 != 0 }) { return false }
        }
        return true
    }

    /// The name by which a disk has what it finds at `p`; it may be spelled in another way there.  nil: it does not say.
    static func realName(_ p: Bytes) -> Bytes? {
        var al = attrlist()
        al.bitmapcount = u_short(ATTR_BIT_MAP_COUNT)
        al.commonattr = attrgroup_t(ATTR_CMN_NAME)
        var b = Bytes(repeating: 0, count: 2048)
        let size = b.count
        guard p.cString({ getattrlist($0, &al, &b, size, UInt32(FSOPT_NOFOLLOW)) }) == 0 else { return nil }
        let at = 4 + Int(b.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: 4, as: Int32.self) })
        guard (12 ..< size).contains(at) else { return nil }
        let n = Bytes(b[at...].prefix { $0 != 0 })
        return n.isEmpty ? nil : n
    }
}

/// All that is mounted now.  (getmntinfo keeps one piece of memory for the whole program: two threads that ask at the same
/// moment crash it.)
func mounts() -> [statfs] {
    var p: UnsafeMutablePointer<statfs>?
    let n = getmntinfo_r_np(&p, MNT_NOWAIT)
    defer { free(p) }
    return n > 0 && p != nil ? Array(UnsafeBufferPointer(start: p, count: Int(n))) : []
}

private func place(_ s: statfs) -> Bytes { withUnsafeBytes(of: s.f_mntonname) { Bytes($0.prefix { $0 != 0 }) } }

/// The places below a folder where other disks are mounted.
func mountPoints(below top: Bytes) -> [Bytes: Int32] {
    var out: [Bytes: Int32] = [:]
    for s in mounts() {
        let p = place(s)
        if p.starts(with: top == [0x2F] ? top : top + [0x2F]) && p != top { out[p] = s.f_fsid.val.0 }
    }
    return out
}

/// Where the disk with this number is mounted.  (Disks of this Mac only: a server that does not answer would hold it up.)
func mountPoints(ofDisk uuid: String) -> Set<String> {
    Set(mounts().filter { $0.f_flags & UInt32(MNT_LOCAL) != 0 }.map { place($0).text }.filter { volumeUUID(mount: $0) == uuid })
}

// MARK: - which disk is it

/// What tells one mounted disk from another, also when it comes back after having been away.
public struct VolumeID: Equatable, Codable {
    public var mount: String
    public var fsType: String
    public var uuid: String?
    public var size: UInt64
    /// Of a network share: "server/name".  Its size says nothing, it changes with what others put on the server.
    public var share: String?

    /// Is `other` the same disk?  (Wherever it is mounted.)
    public func isSameDisk(as other: VolumeID) -> Bool {
        if let a = uuid, let b = other.uuid, a == b || share == nil || other.share == nil { return a == b }
        if share != nil || other.share != nil { return share == other.share }
        return fsType == other.fsType && size == other.size
    }

    /// Stands for this disk in the lists.
    public var name: String { share ?? uuid?.replacingOccurrences(of: "-", with: "").lowercased() ?? "\(size) bytes" }
}

/// "server/name" of what macOS says a network share was mounted from ("//person@Server._smb._tcp.local/Name").  Without
/// the person, and the server without what depends on how it was found.
func shareName(_ from: String, mount: String) -> String {
    var s = from[...]
    if let r = s.range(of: "://") { s = s[r.upperBound...] }
    while s.first == "/" { s.removeFirst() }
    guard let slash = s.firstIndex(of: "/") else { return s.isEmpty ? (mount as NSString).lastPathComponent : s.lowercased() }
    var host = s[..<slash]
    if let at = host.lastIndex(of: "@") { host = host[host.index(after: at)...] }
    if host.contains(where: \.isLetter), !host.hasPrefix("["), let dot = host.firstIndex(of: ".") { host = host[..<dot] }
    return (host + s[slash...]).lowercased()
}

/// The mounted volume that holds `path`, and its device node.
public func volumeID(of path: Bytes) throws -> (id: VolumeID, node: String) {
    var s = statfs()
    try Sys.call("statfs", path) { statfs($0, &s) }
    func str<T>(_ t: T) -> String { withUnsafeBytes(of: t) { String(decoding: $0.prefix { $0 != 0 }, as: UTF8.self) } }
    let mount = str(s.f_mntonname)
    let from = str(s.f_mntfromname), isLocal = s.f_flags & UInt32(MNT_LOCAL) != 0
    return (VolumeID(mount: mount, fsType: str(s.f_fstypename), uuid: volumeUUID(mount: mount),
                     size: UInt64(s.f_blocks) * UInt64(s.f_bsize), share: isLocal ? nil : shareName(from, mount: mount)), from)
}

public func volumeUUID(mount: String) -> String? {
    var al = attrlist()
    al.bitmapcount = u_short(ATTR_BIT_MAP_COUNT)
    al.volattr = attrgroup_t(ATTR_VOL_INFO) | attrgroup_t(ATTR_VOL_UUID)
    var b = Bytes(repeating: 0, count: 64)
    guard getattrlist(mount, &al, &b, b.count, 0) == 0 else { return nil }
    let u = Bytes(b[4 ..< 20])
    return u.contains { $0 != 0 } ? NSUUID(uuidBytes: u).uuidString : nil
}

/// The whole disks a volume lies on, from its own up to the physical one ("disk3", "disk0"); empty if that can't be told.
public func wholeDisks(of node: String) -> Set<String> {
    guard node.hasPrefix("/dev/") else { return [] }
    var bsd = String(node.dropFirst(5))
    if bsd.hasPrefix("rdisk") { bsd.removeFirst() }
    let first = IOServiceGetMatchingService(kIOMainPortDefault, IOBSDNameMatching(kIOMainPortDefault, 0, bsd))
    guard first != 0 else { return [] }
    var out = Set<String>(), seen = Set<UInt64>()
    var todo: [io_registry_entry_t] = [first]
    while let e = todo.popLast() {
        defer { IOObjectRelease(e) }
        var id: UInt64 = 0
        IORegistryEntryGetRegistryEntryID(e, &id)
        guard seen.insert(id).inserted else { continue }
        func property(_ k: String) -> Any? { IORegistryEntryCreateCFProperty(e, k as CFString, kCFAllocatorDefault, 0)?.takeRetainedValue() }
        if IOObjectConformsTo(e, "IOMedia") != 0, property("Whole") as? Bool == true, let n = property("BSD Name") as? String { out.insert(n) }
        var it: io_iterator_t = 0
        if IORegistryEntryGetParentIterator(e, kIOServicePlane, &it) == KERN_SUCCESS {
            while case let p = IOIteratorNext(it), p != 0 { todo.append(p) }
            IOObjectRelease(it)
        }
    }
    return out
}

/// Are two volumes parts of the same physical disk?
public func onSamePhysicalDisk(_ a: String, _ b: String) -> Bool { !wholeDisks(of: a).isDisjoint(with: wholeDisks(of: b)) }

/// A path seen from the top of its volume; "" is the top itself.
public func pathOnVolume(_ path: String, _ id: VolumeID) -> String {
    if path == id.mount { return "" }
    let top = id.mount == "/" ? "/" : id.mount + "/"
    // on the startup disk /Users and others are really in /System/Volumes/Data
    return path.hasPrefix(top) ? String(path.dropFirst(top.count)) : String(path.drop { $0 == "/" })
}

/// What to do when macOS does not let this program look at a disk.
let howToAllow = "macOS 没让本程序用这块盘：系统设置 → 隐私与安全性 → 文件与文件夹，打开“可移除的宗卷”，再来一次"

func isMountPoint(_ p: String) -> Bool { (try? volumeID(of: Bytes(text: p)))?.id.mount == p }

/// The real path, without links; the part that does not exist yet is kept as it is.
public func resolvedPath(_ p: String) -> String {
    var head = p.hasPrefix("/") ? p : FileManager.default.currentDirectoryPath + "/" + p
    var rest: [String] = []
    while true {
        if let r = realpath(head, nil) {
            let s = String(cString: r)
            free(r)
            return rest.isEmpty ? s : (s == "/" ? "" : s) + "/" + rest.reversed().joined(separator: "/")
        }
        let ns = head as NSString
        let last = ns.lastPathComponent
        head = ns.deletingLastPathComponent
        if last != "." && last != "/" && !last.isEmpty { rest.append(last) }
        if head.isEmpty || head == "/" { return "/" + rest.reversed().joined(separator: "/") }
    }
}

/// The "/Volumes/NAME" of a path when no disk is mounted there - only a folder of that name, or nothing.
public func missingDisk(of path: String) -> String? {
    let p = path.split(separator: "/", omittingEmptySubsequences: true)
    guard p.count >= 2, p[0].lowercased() == "volumes" else { return nil }
    let v = "/Volumes/" + p[1]
    return isMountPoint(v) ? nil : v
}

/// Is `path` inside `folder` (or the same)?  Compared by device and file number: spelling and links do not matter.
public func holds(_ folder: String, _ path: String) -> Bool {
    guard let f = try? Sys.stat(Bytes(text: folder)) else { return false }
    var p = Bytes(text: path)
    while true {
        if let s = try? Sys.stat(p), s.st_dev == f.st_dev, s.st_ino == f.st_ino { return true }
        let up = p.folder
        if up.isEmpty || up == p { return false }
        p = up
    }
}

// MARK: - lists (tab-separated files)

func isUTF8(_ s: Bytes) -> Bool { !s.contains { $0 >= 0x80 } || Array(String(decoding: s, as: UTF8.self).utf8) == s }

/// For a cell of a list: \\ \t \n \r, and \xNN for bytes that are not UTF-8 (so that a list is always plain text).
func tsvEscape(_ s: Bytes) -> Bytes {
    let isText = isUTF8(s)
    guard !isText || s.contains(where: { $0 == 0x5C || $0 == 0x09 || $0 == 0x0A || $0 == 0x0D }) else { return s }
    var out = Bytes(), i = 0
    out.reserveCapacity(s.count + 8)
    while i < s.count {
        let c = s[i]
        i += 1
        switch c {
        case 0x5C: out += [0x5C, 0x5C]
        case 0x09: out += [0x5C, 0x74]
        case 0x0A: out += [0x5C, 0x6E]
        case 0x0D: out += [0x5C, 0x72]
        case 0x80... where !isText:
            if let n = (1 ... 3).first(where: { i + $0 <= s.count && isUTF8(Bytes(s[(i - 1) ..< (i + $0)])) }) {
                out += s[(i - 1) ..< (i + n)]
                i += n
            } else { out += Bytes(text: String(format: "\\x%02x", c)) }
        default: out.append(c)
        }
    }
    return out
}

func tsvUnescape(_ s: Bytes) -> Bytes {
    guard s.contains(0x5C) else { return s }
    var out = Bytes()
    out.reserveCapacity(s.count)
    var i = 0
    while i < s.count {
        if s[i] == 0x5C, i + 1 < s.count {
            switch s[i + 1] {
            case 0x74: out.append(0x09)
            case 0x6E: out.append(0x0A)
            case 0x72: out.append(0x0D)
            case 0x5C: out.append(0x5C)
            case 0x78:
                if i + 3 < s.count, let b = UInt8(String(decoding: s[(i + 2) ..< (i + 4)], as: UTF8.self), radix: 16) {
                    out.append(b)
                    i += 2
                } else { out += [0x5C, 0x78] }
            default: out += [0x5C, s[i + 1]]
            }
            i += 2
        } else {
            out.append(s[i])
            i += 1
        }
    }
    return out
}

/// One line of a list, split at its tabs.
public struct ListLine {
    let base: UnsafeRawBufferPointer
    var cells: [Range<Int>]
    /// 1 for the first line after the heading
    public internal(set) var number = 0
    /// where it begins in the file
    public internal(set) var offset: UInt64 = 0
    /// false for a last line without its end: cut off by a crash
    public internal(set) var whole = true

    public var count: Int { cells.count }
    public func bytes(_ i: Int) -> Bytes { Bytes(base[cells[i]]) }
    public func text(_ i: Int) -> String { String(decoding: base[cells[i]], as: UTF8.self) }
    /// The cell as a path: a tab or a new line in it was written as \t or \n.
    public func path(_ i: Int) -> Bytes { tsvUnescape(bytes(i)) }
    public func int(_ i: Int) -> Int64? { i < cells.count ? Int64(text(i)) : nil }
    /// Can this be a line about a copied item?  Version 1.2.1 wrote 8 cells; with a tab in a name that it did not see there are
    /// 9 or 10.  The Python tool writes 10: at the end the date in the copy and a number of bytes.
    public var isItem: Bool {
        count == 8 || count > 10 || (count == 10 && (text(8) == "-" || Double(text(8)) != nil) && int(9) != nil)
    }
    /// A number of bytes, or -1 for "not known"; nil if this cannot be one.
    public func size(_ i: Int) -> Int64? { int(i).flatMap { (-1 ... 1 << 60).contains($0) ? $0 : nil } }
}

/// The cells of the line that begins at `at` in an open list, as they are written there.
func listCells(_ fd: Int32, at: UInt64) throws -> [Bytes] {
    var n = 4 << 10
    while true {
        let b = try Sys.pread(fd, n, at)
        if let e = b.firstIndex(of: 0x0A) {
            return b[..<(e > 0 && b[e - 1] == 0x0D ? e - 1 : e)].split(separator: 0x09, omittingEmptySubsequences: false).map { Bytes($0) }
        }
        if b.count < n { throw SysError("list", EINVAL) }
        n *= 8
    }
}

/// Goes through a list line by line, without its heading.  False if there is no such file; a list that cannot be read is
/// an error.
@discardableResult
public func readList(_ path: String, _ body: (ListLine) throws -> Void) throws -> Bool {
    let fd: Int32
    do { fd = try Sys.open(Bytes(text: path), O_RDONLY) } catch let e as SysError {
        if e.code == ENOENT { return false }
        throw Trouble.fatal("读不了 \(path)：\(errorText(e.code))")
    }
    defer { close(fd) }
    var buf = Bytes(repeating: 0, count: 4 << 20)
    var have = 0, at: UInt64 = 0, n = 0, atEnd = false
    var cells: [Range<Int>] = []
    while !atEnd {
        do {
            let got = try buf.withUnsafeMutableBytes { try Sys.pread(fd, $0.baseAddress! + have, $0.count - have, at + UInt64(have)) }
            have += got
            atEnd = have < buf.count
        } catch { throw Trouble.fatal("读不了 \(path)：\(error)") }
        var start = 0
        try buf.withUnsafeBytes { all in
            let b = UnsafeRawBufferPointer(rebasing: all[0 ..< have])
            while start < have {
                let end: Int
                if let nl = memchr(b.baseAddress! + start, 0x0A, have - start) { end = UnsafeRawPointer(nl) - b.baseAddress! } else {
                    if !atEnd { return }
                    end = have
                }
                if n > 0 {
                    cells.removeAll(keepingCapacity: true)
                    var a = start
                    while let t = memchr(b.baseAddress! + a, 0x09, end - a) {
                        let i = UnsafeRawPointer(t) - b.baseAddress!
                        cells.append(a ..< i)
                        a = i + 1
                    }
                    cells.append(a ..< (end > a && b[end - 1] == 0x0D ? end - 1 : end))      // (saved with Windows line ends; in a name it would be \r)
                    try body(ListLine(base: b, cells: cells, number: n, offset: at + UInt64(start), whole: end < have))
                }
                n += 1
                start = end + 1
            }
        }
        start = min(start, have)
        if start == 0 && !atEnd { buf += Bytes(repeating: 0, count: buf.count) } else {      // a line longer than all that was read
            buf.withUnsafeMutableBytes { m in _ = memmove(m.baseAddress!, m.baseAddress! + start, have - start) }
            have -= start
            at += UInt64(start)
        }
    }
    return true
}

/// The person (and group) that files made by an administrator's run are given to.
public typealias Owner = (uid: uid_t, gid: gid_t)

/// A log or a list that only grows.  What cannot be written is an error, not a crash and not silence.
final class AppendFile {
    let path: String
    private(set) var fd: Int32
    private(set) var size: UInt64
    private let lock = NSLock()

    init(_ path: String, header: String = "", owner: Owner? = nil) throws {
        self.path = path
        fd = try Sys.open(Bytes(text: path), O_RDWR | O_CREAT | O_APPEND)
        if let o = owner { fchown(fd, o.uid, o.gid) }
        size = UInt64(try Sys.fstat(fd).st_size)
        if claim() { try cutTornLine() }                // else another program is writing to it: the caller finds that out
        if size == 0 && !header.isEmpty { try write(Bytes(text: header)) }
    }

    /// A last line without its end was cut off by a crash.  With an end it would pass for a whole one: it goes.
    private func cutTornLine() throws {
        var end = size
        while end > 0 {
            let n = min(end, 64 << 10), b = try Sys.pread(fd, Int(n), end - n)
            if let i = b.lastIndex(of: 0x0A) {
                end = end - n + UInt64(i) + 1
                break
            }
            end -= n
        }
        guard end != size else { return }
        if ftruncate(fd, off_t(end)) != 0 { throw SysError("ftruncate", errno) }
        size = end
    }

    deinit { close() }

    /// Returns where in the file `b` begins.
    @discardableResult
    func write(_ b: Bytes) throws -> UInt64 {
        lock.lock()
        defer { lock.unlock() }
        let at = size
        var done = 0, broken = 0
        try b.withUnsafeBytes { p in
            while done < p.count {
                let r = Darwin.write(fd, p.baseAddress! + done, p.count - done)
                if r < 0 {
                    let e = errno
                    if e == EINTR, broken < 1000 { broken += 1; continue }
                    if ftruncate(fd, off_t(at)) == 0 { size = at }       // no half lines
                    throw SysError("write", e)
                }
                done += r
                size += UInt64(r)
            }
        }
        return at
    }

    /// False when another running program has this file for itself.
    func claim() -> Bool { flock(fd, LOCK_EX | LOCK_NB) == 0 || errno != EWOULDBLOCK }

    func close() {
        lock.lock()
        if fd >= 0 { Darwin.close(fd); fd = -1 }
        lock.unlock()
    }
}

/// Puts a small file in place in one step: the old one stays until the new one is complete.
func replaceFile(_ path: String, _ content: Bytes, owner: Owner? = nil) throws {
    let tmp = Bytes(text: path + ".tmp")
    let fd = try Sys.open(tmp, O_WRONLY | O_CREAT | O_TRUNC)
    if let o = owner { fchown(fd, o.uid, o.gid) }
    do { try Sys.pwrite(fd, content, 0) } catch { Darwin.close(fd); throw error }
    Darwin.close(fd)
    try Sys.rename(tmp, Bytes(text: path))
}

// MARK: - the source

/// Everything the copier asks of the source disk goes through here, so that the self-test can play a disk that drops
/// out or has bad spots.  Only reads.
open class SourceIO {
    public init() {}
    open func volume(of path: Bytes) throws -> (id: VolumeID, node: String) { try volumeID(of: path) }
    open func nodeExists(_ node: String) -> Bool { Sys.exists(Bytes(text: node)) }
    open func list(_ dir: Bytes) throws -> [(name: Bytes, type: UInt8)] { try Sys.list(dir) }
    open func lstat(_ p: Bytes) throws -> stat { try Sys.lstat(p) }
    open func readlink(_ p: Bytes) throws -> Bytes { try Sys.readlink(p) }
    open func open(_ p: Bytes) throws -> Int32 { try Sys.open(p, O_RDONLY | O_NOFOLLOW) }
    open func fstat(_ fd: Int32) throws -> stat { try Sys.fstat(fd) }
    open func pread(_ fd: Int32, _ p: UnsafeMutableRawPointer, _ n: Int, _ at: UInt64) throws -> Int { try Sys.pread(fd, p, n, at) }
    open func xattrNames(_ p: Bytes) throws -> [Bytes] { try Sys.xattrNames(p) }
    open func xattr(_ p: Bytes, _ name: Bytes) throws -> Bytes { try Sys.xattr(p, name) }

    /// Does the disk itself still give what is at `at` in this file, and not only the memory of macOS?  nil: this place cannot
    /// tell (the file is gone, or macOS does not let go of what it remembers of it).
    open func answers(_ p: Bytes, at: UInt64, _ n: Int) -> Bool? {
        do {
            let fd = try open(p)
            defer { close(fd) }
            guard Sys.forgetCached(fd, size: UInt64(n), from: at) else { return nil }
            var b = Bytes(repeating: 0, count: n)
            return try b.withUnsafeMutableBytes { try pread(fd, $0.baseAddress!, n, at) } > 0
        } catch { return Copier.diskErrors.contains((error as? SysError)?.code ?? 0) ? false : nil }
    }
}

// MARK: - names and hashes

/// 128 bits of the SHA-256 of a path: stands for the path where millions of them are remembered.
struct PathKey: Hashable {
    let a: UInt64, b: UInt64

    init(_ p: Bytes) {
        (a, b) = SHA256.hash(data: p).withUnsafeBytes { ($0.loadUnaligned(as: UInt64.self), $0.loadUnaligned(fromByteOffset: 8, as: UInt64.self)) }
    }

    func hash(into h: inout Hasher) { h.combine(a) }
}

func sha256Hex(_ b: Bytes) -> String {
    var h = SHA256Stream()
    b.withUnsafeBytes { h.update($0) }
    return h.hexDigest()
}

/// Key for comparing paths from different sources: macOS' private-use stand-ins for characters exFAT forbids are
/// mapped back, then Unicode NFC.
public func pathKey(_ s: String) -> String {
    var scalars = String.UnicodeScalarView()
    for u in s.unicodeScalars { scalars.append(realCharacter(u)) }
    return String(scalars).precomposedStringWithCanonicalMapping
}

/// What one of macOS' private-use stand-ins stands for; any other character is itself.
func realCharacter(_ u: Unicode.Scalar) -> Unicode.Scalar {
    switch u.value {
    case 0xF001 ... 0xF01F: return Unicode.Scalar(u.value - 0xF000)!
    case 0xF020 ... 0xF029: return Array("\"*:<>?\\| .".unicodeScalars)[Int(u.value - 0xF020)]
    default: return u
    }
}

/// The first 64 bits of a SHA-256 written in hexadecimal digits; nil if this is none.
func shaKey(_ hex: Bytes) -> UInt64? { hex.count == 64 ? UInt64(Bytes(hex.prefix(16)).text, radix: 16) : nil }

/// `pathKey` of a path given as bytes, remembered as 128 bits.  Plain ASCII names need no mapping.
func samePathKey(_ p: Bytes) -> PathKey {
    p.contains { $0 >= 0x80 } ? PathKey(Bytes(text: pathKey(p.text))) : PathKey(p)
}

/// Seconds that only go forward.
func monotonic() -> Double { Double(clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)) / 1e9 }

extension timespec {
    var seconds: Double { Double(tv_sec) + Double(tv_nsec) / 1e9 }
}

extension stat {
    var kind: mode_t { st_mode & S_IFMT }
    var bytes: Int64 { Int64(st_size) }
    var modified: Int64 { Int64(st_mtimespec.tv_sec) }
    var created: Int64 { Int64(st_birthtimespec.tv_sec) }
}

/// Sets creation and modification time, not following links; false if that did not work.
@discardableResult
public func setTimes(_ path: String, created: timespec, modified: timespec) -> Bool {
    (try? Sys.setTimes(Bytes(text: path), created: created, modified: modified)) != nil
}
