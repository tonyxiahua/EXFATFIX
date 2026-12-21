import Foundation
import Darwin

public enum DoctorError: Error, CustomStringConvertible {
    case cannotOpen(String, Int32)
    case readFailed(UInt64, Int32)
    case notExFAT(String)
    case invalid(String)
    case notFound(String)
    case gone

    public var description: String {
        switch self {
        case .cannotOpen(let p, let e):
            if e == EACCES || e == EPERM { return "没有权限读取 \(p)（需要输入管理员密码）" }
            return "打不开 \(p)：\(String(cString: strerror(e)))"
        case .readFailed(let o, let e):
            return "在磁盘位置 \(o) 读取失败：\(String(cString: strerror(e)))"
        case .notExFAT(let p):
            return "\(p) 不是 exFAT 格式"
        case .invalid(let m):
            return m
        case .notFound(let p):
            return "找不到 \(p)"
        case .gone:
            return "这块盘断开了：接回来以后再来一次"
        }
    }
}

/// Read-only access to a disk device or a disk image file.
///
/// The descriptor is opened with O_RDONLY and this type offers no write call, so nothing built on it can change
/// the disk.  All reads are widened to 4 KiB boundaries because raw disk devices only accept whole sectors.
public final class RawDevice {
    public let path: String
    private let fd: Int32
    private var first: [UInt8] = []          // the first sector: is it still the same disk?
    public static let alignment = 4096
    /// Only the self-test sets this, to play a disk with bad spots or one that drops out: the error of a read at that place.
    static var fault: ((UInt64, Int) -> Int32?)?
    /// Asked while the table and the folders are read, and before every 4 KiB of a bad area: end it?
    public var shouldStop: () -> Bool = { false }
    public var settle = 1.0                  // a disk that was just pulled out may answer for a moment longer
    var patience = 60.0                      // for so many seconds every 4 KiB of a dead area are tried
    private var dead: (end: UInt64, seconds: Double) = (0, 0)         // where nothing could be read last, and how long that took

    public init(path: String) throws {
        self.path = path
        let fd = Darwin.open(path, O_RDONLY)
        if fd < 0 { throw DoctorError.cannotOpen(path, errno) }
        self.fd = fd
        first = firstSector()
    }

    private func firstSector() -> [UInt8] {
        guard var b = try? readFirmly(at: 0, count: 512) else { return [] }
        for i in [106, 107, 112] where i < b.count { b[i] = 0 }        // exFAT: "in use" and how full, these change
        return b
    }

    deinit { Darwin.close(fd) }

    /// `count` bytes starting at `offset` (fewer only at the end of the device).
    public func read(at offset: UInt64, count: Int) throws -> [UInt8] {
        if count <= 0 { return [] }
        let al = UInt64(Self.alignment)
        let start = offset - offset % al
        let end = offset + UInt64(count)
        let stop = (end + al - 1) / al * al
        let total = Int(stop - start)
        var buf = [UInt8](repeating: 0, count: total)
        let got = try buf.withUnsafeMutableBytes { try preadFully($0.baseAddress!, total, start) }
        let skip = Int(offset - start)
        if got <= skip { return [] }
        if skip == 0 && got >= count && total == count { return buf }
        return Array(buf[skip ..< min(skip + count, got)])
    }

    /// The same for the places without which nothing can be said at all: one failed read is not the end.
    func readFirmly(at offset: UInt64, count: Int) throws -> [UInt8] {
        for _ in 0 ..< 2 {
            if let b = try? read(at: offset, count: count), b.count == count { return b }
            Thread.sleep(forTimeInterval: min(settle, 0.3))
        }
        return try read(at: offset, count: count)
    }

    /// Does the device still answer, and is it still the disk that was opened?
    public func isThere() -> Bool { !first.isEmpty && firstSector() == first }

    /// How much of the first `size` bytes there is: an image may have been cut off, or an enclosure show only a part of its disk.
    func reach(_ size: UInt64) throws -> UInt64 {
        /// A spot that cannot be read is there all the same; behind the end there is nothing, or another error.
        func has(_ at: UInt64) throws -> Bool {
            do { if try !read(at: at, count: 1).isEmpty { return true } } catch DoctorError.readFailed(_, EIO) { return true } catch {}
            if !isThere() { throw DoctorError.gone }
            return false
        }
        if try has(size - 1) { return size }
        let block = UInt64(Self.alignment)
        var lo: UInt64 = 0, hi = size / block                  // whole blocks that are there, and may be there
        while lo < hi {
            let mid = (lo + hi) / 2
            if try has((mid + 1) * block - 1) { lo = mid + 1 } else { hi = mid }
        }
        return lo * block
    }

    public struct Gap { public var offset: UInt64; public var length: Int }

    /// `count` bytes, and which of them are zeros because they cannot be read.  Only for spots that stay unreadable while
    /// the device answers: if it is gone, that is an error - nothing is ever "read" as zeros then.
    /// A bad area is read in pieces of 4 KiB.  But every one of them can take a disk many seconds: when nothing at all could be read for
    /// a minute, one look at both ends of the next 256 KiB has to do, until something can be read again.
    public func readOrZeros(at offset: UInt64, count: Int) throws -> (data: [UInt8], gaps: [Gap]) {
        if let b = try? read(at: offset, count: count), b.count == count { return (b, []) }
        Thread.sleep(forTimeInterval: settle)
        if !isThere() { throw DoctorError.gone }
        var out: [UInt8] = [], gaps: [Gap] = []
        out.reserveCapacity(count)
        let end = offset + UInt64(count)
        var at = offset
        while at < end {
            let n = Int(min(end - at, 256 << 10 - at % 4096))             // pieces that end where the disk's own sectors do
            let isDead = dead.end == at && dead.seconds >= patience, t0 = Date()
            if !isDead, let b = try? read(at: at, count: n), b.count == n { out += b } else {
                // where the sectors begin; what there is of each
                let cuts = [at] + stride(from: at - at % 4096 + 4096, to: at + UInt64(n), by: 4096) + [at + UInt64(n)]
                var got = [[UInt8]](repeating: [], count: cuts.count - 1)
                func look(_ k: Int) throws -> Bool {
                    if shouldStop() { throw Trouble.stopped }
                    got[k] = (try? read(at: cuts[k], count: Int(cuts[k + 1] - cuts[k]))) ?? []
                    return got[k].count == Int(cuts[k + 1] - cuts[k])
                }
                if isDead, try !look(0) {
                    var k = got.count - 1
                    while k > 0, try look(k) { k -= 1 }
                } else { for k in got.indices { _ = try look(k) } }
                for (k, b) in got.enumerated() {
                    let from = cuts[k] + UInt64(b.count), lack = Int(cuts[k + 1] - from)
                    out += b
                    if lack == 0 { continue }
                    out += [UInt8](repeating: 0, count: lack)
                    if let l = gaps.last, l.offset + UInt64(l.length) == from { gaps[gaps.count - 1].length += lack }
                    else { gaps.append(Gap(offset: from, length: lack)) }
                }
                dead = got.contains { !$0.isEmpty } ? (0, 0) : (at + UInt64(n), (dead.end == at ? dead.seconds : 0) - t0.timeIntervalSinceNow)
                if !isThere() { throw DoctorError.gone }
            }
            at += UInt64(n)
        }
        return (out, gaps)
    }

    /// Reads straight into caller memory.  `offset` must be a multiple of 4 KiB; `count` is rounded up internally
    /// by the caller's buffer, which must be at least `count` bytes.
    public func readAligned(into p: UnsafeMutableRawPointer, count: Int, at offset: UInt64) throws -> Int {
        try preadFully(p, count, offset)
    }

    private func preadFully(_ p: UnsafeMutableRawPointer, _ total: Int, _ at: UInt64) throws -> Int {
        var done = 0
        if let e = Self.fault?(at, total) { throw DoctorError.readFailed(at, e) }
        while done < total {
            let n = Darwin.pread(fd, p + done, min(total - done, 16 << 20), off_t(at) + off_t(done))
            if n < 0 {
                if errno == EINTR { continue }
                throw DoctorError.readFailed(at + UInt64(done), errno)
            }
            if n == 0 { break }
            done += n
        }
        return done
    }
}

// MARK: - little-endian helpers

@inline(__always) func le16(_ b: [UInt8], _ o: Int) -> UInt16 {
    UInt16(b[o]) | UInt16(b[o + 1]) << 8
}

@inline(__always) func le32(_ b: [UInt8], _ o: Int) -> UInt32 {
    UInt32(b[o]) | UInt32(b[o + 1]) << 8 | UInt32(b[o + 2]) << 16 | UInt32(b[o + 3]) << 24
}

@inline(__always) func le64(_ b: [UInt8], _ o: Int) -> UInt64 {
    UInt64(le32(b, o)) | UInt64(le32(b, o + 4)) << 32
}

/// "1.23 TB" style sizes (decimal units, like Finder).
public func humanBytes(_ n: UInt64) -> String {
    let d = Double(n)
    if d >= 1e12 { return String(format: "%.2f TB", d / 1e12) }
    if d >= 1e9 { return String(format: "%.2f GB", d / 1e9) }
    if d >= 1e6 { return String(format: "%.1f MB", d / 1e6) }
    if d >= 1e3 { return String(format: "%.0f KB", d / 1e3) }
    return "\(n) 字节"
}
