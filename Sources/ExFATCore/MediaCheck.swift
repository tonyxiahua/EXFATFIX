import Foundation
import Darwin

// 文件验收 - read-only check of copied (or recovered) files.
//
// For every file: is it empty, or all zero at both ends?  For the formats it knows it walks the file's own structure and
// compares what that structure says with the real length:
//   ISO-BMFF (MP4 MOV M4V M4A 3GP CR3 CRM HEIC HEIF AVIF BRAW NEV INSV LRV ...): the top-level boxes; the index (moov) and,
//       from its sample tables, where every track's data lies; for HEIF pictures the item locations (iloc)
//   JPEG: the segments up to the picture data, and the end marker near the end
//   TIFF-based raw and TIFF (ARW NEF DNG CR2 ORF RW2 PEF SRW TIF ...): every IFD and the strips, tiles and previews it names
//   Fujifilm RAF: the three parts its header points to
//   RIFF (WAV AVI) and RF64 / BW64: the declared length and the chunks
//   MXF: the header partition and the footer partition it names, or the index at the very end
//   MPEG transport streams (MTS M2TS TS): packet size and sync bytes
//   RED (.R3D, 'RED2'): the chain of records up to the end record
//   PNG (chunks with CRC up to IEND), PDF (%%EOF), ZIP and Office / iWork files (the closing directory),
//   AppleDouble ("._" files), XML / XMP sidecars
// With `deep`, every byte is read once more, looking for exFAT directory entry sets (a file entry, its stream entry and
// name entries, with a valid set checksum) inside the file: that is what the macOS 16 TiB folder bug writes into a file
// whose clusters lie where the Mac wrongly puts a folder.  It also finds places that cannot be read at all.

public enum MediaStatus: String, Codable, CaseIterable {
    case ok, unchecked, empty, zeroFilled, cut, damaged, holes, dirData, unreadable

    public var title: String {
        switch self {
        case .ok: return "完好"
        case .unchecked: return "没检查的格式"
        case .empty: return "0 字节"
        case .zeroFilled: return "内容全是 0"
        case .cut: return "被截断"
        case .damaged: return "结构损坏"
        case .holes: return "中间有一段是 0"
        case .dirData: return "夹着文件夹数据"
        case .unreadable: return "读不了"
        }
    }

    public var isProblem: Bool { self != .ok && self != .unchecked }

    /// worst first, for lists
    public var severity: Int {
        switch self {
        case .unreadable: return 0
        case .dirData: return 1
        case .holes: return 2
        case .damaged: return 3
        case .cut: return 4
        case .zeroFilled: return 5
        case .empty: return 6
        case .unchecked: return 7
        case .ok: return 8
        }
    }
}

public struct MediaFinding: Codable, Hashable {
    public var path: String
    public var size: UInt64
    public var format: String
    public var status: MediaStatus
    public var detail: String
    /// cut files: how many bytes the file's own structure says are missing
    public var missingBytes: UInt64?
    /// cut videos: the share of the main track's samples that are complete in the file
    public var playable: Double?
    /// deep check: where exFAT directory data sits inside the file (start of each 4 KiB block, the first 20)
    public var dirDataAt: [UInt64]?
    /// deep check: where the picture / sound data has 64 KB blocks that are all zero (the first 20), and how much
    public var holesAt: [UInt64]?
    public var holeBytes: UInt64?
}

public struct MediaCheckStats: Codable {
    public var filesTotal = 0
    public var bytesTotal: UInt64 = 0
    public var filesDone = 0
    public var bytesDone: UInt64 = 0
    public var byStatus: [String: Int] = [:]
    public var bytesByStatus: [String: UInt64] = [:]
    public var byFormat: [String: Int] = [:]
    public var uncheckedExtensions: [String: Int] = [:]
    public init() {}

    public func count(_ s: MediaStatus) -> Int { byStatus[s.rawValue] ?? 0 }
    /// Files that were counted at the start, and not seen any more when it was their turn.
    public var notSeen: Int { max(0, filesTotal - filesDone) }
    public var problems: Int { MediaStatus.allCases.filter { $0.isProblem }.reduce(0) { $0 + count($1) } }
}

public struct MediaCheckReport: Codable {
    public var version: String
    public var roots: [String]
    public var deep: Bool
    public var startedAt: Date
    public var finishedAt: Date
    public var stopped: Bool
    public var stats: MediaCheckStats
    /// every file that is not "ok" or "unchecked", worst first
    public var findings: [MediaFinding]
    /// a disk went away before everything on it had been looked at
    public var lostDisk: Bool?
}

/// What one file check found.
struct MediaVerdict {
    var status: MediaStatus
    var format: String
    var detail: String
    var missing: UInt64? = nil
    var playable: Double? = nil
    /// where the file's compressed picture / sound data lies (merged, sorted); a deep check looks there for blocks of zeros
    var dataRanges: [(UInt64, UInt64)]? = nil
    /// 4 KB blocks with exFAT folder records found without reading everything (inside a video's index)
    var dirBlocks: [UInt64]? = nil

    static func ok(_ format: String, _ detail: String = "") -> MediaVerdict { MediaVerdict(status: .ok, format: format, detail: detail) }
    static func cut(_ format: String, _ detail: String, missing: UInt64? = nil, playable: Double? = nil) -> MediaVerdict {
        MediaVerdict(status: .cut, format: format, detail: detail, missing: missing, playable: playable)
    }
    static func damaged(_ format: String, _ detail: String) -> MediaVerdict { MediaVerdict(status: .damaged, format: format, detail: detail) }
}

struct MediaReadError: Error, CustomStringConvertible {
    let offset: UInt64
    let code: Int32
    /// 0: there is nothing more to read, although the file was longer when it was opened
    var description: String { code == 0 ? "正在读的时候文件变短了：只读到第 \(offset) 字节" : "在第 \(offset) 字节处读不出来（\(errorText(code))）" }
}

/// One file, opened read-only.
final class MediaFile {
    let fd: Int32
    let size: UInt64

    private let io: SourceIO

    init(path: Bytes, io: SourceIO = SourceIO()) throws {
        self.io = io
        do {
            fd = try io.open(path)
            do { size = UInt64(max(0, try io.fstat(fd).st_size)) } catch { close(fd); throw error }
        } catch let e as SysError { throw MediaReadError(offset: 0, code: e.code) }
    }

    convenience init(path: String) throws { try self.init(path: Bytes(text: path)) }

    deinit { close(fd) }

    func noCache() { _ = fcntl(fd, F_NOCACHE, 1) }

    /// up to n bytes at off (fewer at the end of the file)
    func read(_ off: UInt64, _ n: Int) throws -> [UInt8] {
        guard off < size, n > 0 else { return [] }
        let count = Int(min(UInt64(n), size - off))
        var buf = [UInt8](repeating: 0, count: count)
        var got = 0
        while got < count {
            do {
                let r = try buf.withUnsafeMutableBytes { p in try io.pread(fd, p.baseAddress! + got, count - got, off + UInt64(got)) }
                if r == 0 { break }
                got += r
            } catch let e as SysError { throw MediaReadError(offset: off + UInt64(got), code: e.code) }
        }
        if got < count { buf.removeSubrange(got...) }
        return buf
    }
}

// MARK: - bytes

@inline(__always) func mb16(_ b: [UInt8], _ i: Int) -> UInt16 { i >= 0 && i + 2 <= b.count ? UInt16(b[i]) << 8 | UInt16(b[i + 1]) : 0 }
@inline(__always) func mb32(_ b: [UInt8], _ i: Int) -> UInt32 {
    i >= 0 && i + 4 <= b.count ? UInt32(b[i]) << 24 | UInt32(b[i + 1]) << 16 | UInt32(b[i + 2]) << 8 | UInt32(b[i + 3]) : 0
}
@inline(__always) func mb64(_ b: [UInt8], _ i: Int) -> UInt64 { UInt64(mb32(b, i)) << 32 | UInt64(mb32(b, i + 4)) }
@inline(__always) func ml16(_ b: [UInt8], _ i: Int) -> UInt16 { i >= 0 && i + 2 <= b.count ? UInt16(b[i]) | UInt16(b[i + 1]) << 8 : 0 }
@inline(__always) func ml32(_ b: [UInt8], _ i: Int) -> UInt32 {
    i >= 0 && i + 4 <= b.count ? UInt32(b[i]) | UInt32(b[i + 1]) << 8 | UInt32(b[i + 2]) << 16 | UInt32(b[i + 3]) << 24 : 0
}
@inline(__always) func ml64(_ b: [UInt8], _ i: Int) -> UInt64 { UInt64(ml32(b, i)) | UInt64(ml32(b, i + 4)) << 32 }

func fourCC(_ b: [UInt8], _ i: Int) -> String {
    guard i >= 0, i + 4 <= b.count else { return "" }
    return String(decoding: b[i ..< i + 4], as: UTF8.self)
}

func isBoxType(_ b: [UInt8], _ i: Int) -> Bool {
    guard i + 4 <= b.count else { return false }
    return b[i ..< i + 4].allSatisfy { ($0 >= 0x20 && $0 < 0x7F) || $0 == 0xA9 }
}

func allZero<C: Collection>(_ c: C) -> Bool where C.Element == UInt8 { c.allSatisfy { $0 == 0 } }

func startsWith(_ b: [UInt8], _ p: [UInt8], at i: Int = 0) -> Bool {
    guard i >= 0, i + p.count <= b.count else { return false }
    for k in 0 ..< p.count where b[i + k] != p[k] { return false }
    return true
}

func lastIndex(of p: [UInt8], in b: [UInt8]) -> Int? {
    guard p.count <= b.count, !p.isEmpty else { return nil }
    var i = b.count - p.count
    while i >= 0 {
        if b[i] == p[0] && startsWith(b, p, at: i) { return i }
        i -= 1
    }
    return nil
}

private var crcTable: [UInt32] = {
    (0 ..< 256).map { n -> UInt32 in
        var c = UInt32(n)
        for _ in 0 ..< 8 { c = (c & 1) != 0 ? 0xEDB8_8320 ^ (c >> 1) : c >> 1 }
        return c
    }
}()

func crc32(_ b: ArraySlice<UInt8>) -> UInt32 {
    var c: UInt32 = 0xFFFF_FFFF
    for x in b { c = crcTable[Int((c ^ UInt32(x)) & 0xFF)] ^ (c >> 8) }
    return c ^ 0xFFFF_FFFF
}

func pct(_ x: Double) -> String { String(format: "%.0f%%", x * 100) }

// MARK: - the checks

enum MediaFormats {
    static let bmffExt: Set<String> = ["mp4", "mov", "m4v", "m4a", "3gp", "3g2", "cr3", "crm", "heic", "heif", "hif", "avif",
                                       "braw", "nev", "insv", "insp", "lrv", "lrf", "qt", "mqv", "f4v", "m4b", "mp4v"]
    static let jpegExt: Set<String> = ["jpg", "jpeg", "jpe", "thm"]
    static let tiffExt: Set<String> = ["tif", "tiff", "arw", "sr2", "srf", "nef", "nrw", "dng", "cr2", "orf", "rw2", "pef",
                                       "srw", "3fr", "erf", "kdc", "dcr", "mos", "iiq", "mef", "x3f", "rwl", "gpr"]
    static let riffExt: Set<String> = ["wav", "avi", "bwf", "webp", "wave"]
    static let knownExt: Set<String> = bmffExt.union(jpegExt).union(tiffExt).union(riffExt)
        .union(["raf", "mxf", "mts", "m2ts", "ts", "r3d", "png", "pdf", "zip", "docx", "xlsx", "pptx", "pages", "numbers", "key", "xml", "xmp"])

    static let heifBrands: Set<String> = ["heic", "heix", "heim", "heis", "hevc", "hevx", "mif1", "msf1", "avif", "avis", "mif2"]

    static func check(_ f: MediaFile, name: String) throws -> MediaVerdict {
        let ext = (name as NSString).pathExtension.lowercased()
        let head = try f.read(0, 65536)

        if name.hasPrefix("._") { return appleDouble(f, head) }
        if f.size >= 16 {
            let tail = f.size > 65536 ? try f.read(f.size - 65536, 65536) : head
            if allZero(head) && allZero(tail) {
                let everywhere = f.size <= 131072 ? true : try sampledZero(f, from: 0)
                if everywhere {
                    return MediaVerdict(status: .zeroFilled, format: formatName(ext),
                                        detail: f.size > 131072 ? "开头、结尾和中间抽查的地方全是 0：内容多半没了" : "整个文件全是 0：内容没了")
                }
            }
        }

        if head.count >= 8, ["ftyp", "moov", "mdat", "wide", "free", "skip", "pnot"].contains(fourCC(head, 4)) { return try bmff(f, head, ext) }
        if startsWith(head, [0xFF, 0xD8, 0xFF]) { return try jpeg(f, head) }
        if startsWith(head, Array("FUJIFILMCCD-RAW".utf8)) { return raf(f, head) }
        if startsWith(head, Array("II*\0".utf8)) || startsWith(head, Array("MM\0*".utf8)) || startsWith(head, Array("IIRO".utf8))
            || startsWith(head, Array("IIRS".utf8)) || startsWith(head, [0x49, 0x49, 0x55, 0x00]) { return try tiff(f, head, ext) }
        if startsWith(head, Array("RIFF".utf8)) || startsWith(head, Array("RF64".utf8)) || startsWith(head, Array("BW64".utf8)) { return try riff(f, head) }
        if let off = mxfStart(head) { return try mxf(f, head, runIn: off) }
        if let ps = tsPacket(head) { return try ts(f, ps) }
        if head.count >= 8, fourCC(head, 4) == "RED2" { return try red(f, head) }
        if startsWith(head, [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]) { return try png(f) }
        if startsWith(head, Array("%PDF-".utf8)) { return try pdf(f) }
        if startsWith(head, Array("PK\u{3}\u{4}".utf8)) || startsWith(head, Array("PK\u{5}\u{6}".utf8)) { return try zip(f) }
        if ext == "xml" || ext == "xmp" { return try xml(f, head) }

        if knownExt.contains(ext) {
            let zeroLead = head.prefix(4096).allSatisfy { $0 == 0 }
            return .damaged(formatName(ext), zeroLead ? "开头全是 0，认不出是 \(formatName(ext))：开头被抹掉了" : "开头不像 \(formatName(ext)) 文件：开头被别的数据盖掉了")
        }
        return MediaVerdict(status: .unchecked, format: "其他", detail: "")
    }

    static func formatName(_ ext: String) -> String {
        switch ext {
        case "cr3": return "CR3"
        case "crm": return "CRM"
        case "heic", "heif", "hif", "avif": return "HEIF"
        case "braw": return "BRAW"
        case "nev": return "N-RAW"
        case "m4a", "m4b": return "M4A"
        case _ where bmffExt.contains(ext): return "MP4/MOV"
        case _ where jpegExt.contains(ext): return "JPEG"
        case "dng": return "DNG"
        case "tif", "tiff": return "TIFF"
        case _ where tiffExt.contains(ext): return "RAW (\(ext.uppercased()))"
        case "raf": return "RAF"
        case "wav", "bwf", "wave": return "WAV"
        case "avi": return "AVI"
        case "webp": return "WebP"
        case "mxf": return "MXF"
        case "mts", "m2ts", "ts": return "MTS"
        case "r3d": return "R3D"
        case "png": return "PNG"
        case "pdf": return "PDF"
        case "zip", "docx", "xlsx", "pptx", "pages", "numbers", "key": return "ZIP"
        case "xml", "xmp": return "XML"
        default: return ext.isEmpty ? "其他" : ext.uppercased()
        }
    }

    // MARK: ISO-BMFF

    struct Box { let type: String; let start: Int; let end: Int; let body: Int }

    /// the boxes inside b[from..<to]
    static func children(_ b: [UInt8], _ from: Int, _ to: Int) -> [Box] {
        var out: [Box] = []
        var p = from
        while p + 8 <= to {
            var n = Int(mb32(b, p)), hl = 8
            if n == 1 {
                guard p + 16 <= to else { break }
                n = Int(clamping: mb64(b, p + 8)); hl = 16
            } else if n == 0 {
                n = to - p
            }
            guard n >= hl, p + n <= to, isBoxType(b, p + 4) else { break }
            out.append(Box(type: fourCC(b, p + 4), start: p, end: p + n, body: p + hl))
            p += n
        }
        return out
    }

    static func child(_ b: [UInt8], _ box: Box, _ type: String) -> Box? { children(b, box.body, box.end).first { $0.type == type } }

    static func bmff(_ f: MediaFile, _ head: [UInt8], _ ext: String) throws -> MediaVerdict {
        var top: [(type: String, start: UInt64, size: UInt64)] = []
        var pos: UInt64 = 0
        var cutBox: (type: String, end: UInt64)?
        var zeroFrom: UInt64?
        var brokenAt: UInt64?
        var n = 0
        while pos < f.size && n < 200_000 {
            n += 1
            let h = try f.read(pos, 16)
            if h.count < 8 {
                if allZero(h) { zeroFrom = pos } else { cutBox = ("?", pos + 8) }
                break
            }
            if allZero(h.prefix(8)) { zeroFrom = pos; break }
            var size = UInt64(mb32(h, 0)), hl: UInt64 = 8
            let t = fourCC(h, 4)
            if size == 1 {
                if h.count < 16 { cutBox = (t, pos + 16); break }
                size = mb64(h, 8); hl = 16
            } else if size == 0 {
                size = f.size - pos
            }
            guard size >= hl, isBoxType(h, 4) else { brokenAt = pos; break }
            top.append((t, pos, size))
            if pos &+ size > f.size || pos &+ size < pos { cutBox = (t, pos &+ size); break }
            pos += size
        }

        var brands: [String] = []
        if let ft = top.first(where: { $0.type == "ftyp" }), ft.size >= 16, ft.size < 4096 {
            let b = try f.read(ft.start, Int(ft.size))
            brands.append(fourCC(b, 8))
            var i = 16
            while i + 4 <= b.count { brands.append(fourCC(b, i)); i += 4 }
        }
        let hasMoov = top.contains { $0.type == "moov" }
        let heif = !hasMoov && brands.contains { heifBrands.contains($0) }
        var format = formatName(ext)
        if brands.first == "crx " { format = "CR3" } else if heif { format = "HEIF" } else if format == "其他" || format == ext.uppercased() { format = "MP4/MOV" }

        if let b = brokenAt {
            if b == 0 { return .damaged(format, "开头不像 \(format) 文件：开头被别的数据盖掉了") }
            return .damaged(format, "在第 \(humanBytes(b)) 处结构乱了：那里不是该有的数据块")
        }
        var zeroNote = ""
        if let z = zeroFrom {
            let rest = f.size - z
            if try sampledZero(f, from: z) {
                zeroNote = "从 \(humanBytes(z)) 起到结尾（\(humanBytes(rest))）全是 0"
            } else {
                return .damaged(format, "在第 \(humanBytes(z)) 处结构乱了：那里是一段 0")
            }
        }

        if heif {
            guard let m = top.first(where: { $0.type == "meta" }) else {
                return .damaged(format, "找不到照片的目录（meta）")
            }
            if m.start + m.size > f.size { return .cut(format, "照片目录（meta）不完整：文件在目录中间断了", missing: m.start + m.size - f.size) }
            guard m.size <= 64 << 20 else { return .ok(format, "目录太大，没逐项核对") }
            let mb = try f.read(m.start, Int(m.size))
            let (end, ranges) = heifEnd(mb, metaBody: mb32(mb, 0) == 1 ? 16 : 8)
            if end > f.size { return .cut(format, "被截断：缺最后 \(humanBytes(end - f.size))", missing: end - f.size) }
            var v = MediaVerdict.ok(format, zeroNote)
            v.dataRanges = mergeRanges(ranges)
            return v
        }

        guard let moov = top.first(where: { $0.type == "moov" }) else {
            let hasMdat = top.contains { $0.type == "mdat" }
            if let c = cutBox {
                let tail = zeroNote.isEmpty ? "" : "；" + zeroNote
                return .cut(format, "被截断，而且没有索引（moov）：可以用“修视频”修" + tail, missing: c.end > f.size ? c.end - f.size : nil)
            }
            if hasMdat {
                return .cut(format, "没有索引（moov）：录制没有正常结束，可以用“修视频”修" + (zeroNote.isEmpty ? "" : "；" + zeroNote))
            }
            return .damaged(format, "既没有索引（moov）也没有画面数据（mdat）")
        }
        if moov.start + moov.size > f.size {
            return .cut(format, "被截断：文件在索引（moov）中间断了", missing: moov.start + moov.size - f.size)
        }
        guard moov.size <= 512 << 20 else { return .ok(format, "索引太大，没逐项核对") }
        let mb = try f.read(moov.start, Int(moov.size))
        let found = findEntrySets(mb, base: moov.start)
        if found.count > 0 {
            var v = MediaVerdict(status: .dirData, format: format,
                                 detail: "索引（moov）里夹着 \(found.count) 条 exFAT 文件夹记录（在 \(humanBytes(found.blocks[0])) 处）：Mac 把文件夹数据写进了这个文件，索引坏了一部分；画面数据多半还在，可以用“修视频”，照一段好的重建索引")
            v.dirBlocks = found.blocks
            return v
        }
        let mbox = Box(type: "moov", start: 0, end: mb.count, body: mb32(mb, 0) == 1 ? 16 : 8)
        // chunks can only lie inside the media data (mdat): one that points past its end is a broken index entry
        var dataLimit = UInt64.max
        if let e = top.filter({ $0.type == "mdat" }).map({ $0.start &+ $0.size }).max() { dataLimit = max(e, cutBox?.end ?? 0) }
        let ext2 = trackExtents(mb, mbox, fileSize: f.size, dataLimit: dataLimit)
        if ext2.fragmented {
            if let c = cutBox { return .cut(format, "被截断：文件在第 \(humanBytes(f.size)) 处断了（分段格式）", missing: c.end - f.size) }
            return .ok(format, zeroNote)
        }
        if ext2.maxEnd > f.size {
            let missing = ext2.maxEnd - f.size
            var d = "被截断：缺最后 \(humanBytes(missing))（索引说应有 \(humanBytes(ext2.maxEnd))）"
            if let p = ext2.playable { d += "；完整的部分约占 \(pct(p))" }
            if !zeroNote.isEmpty { d += "；" + zeroNote }
            return .cut(format, d, missing: missing, playable: ext2.playable)
        }
        if ext2.badOffsets > 0 { return .damaged(format, "索引里有 \(ext2.badOffsets) 处位置不对（指到了画面数据以外）") }
        if !zeroNote.isEmpty {
            if ext2.maxEnd > zeroFrom ?? f.size {
                return .damaged(format, "画面数据里有一段 0：" + zeroNote)
            }
        }
        var note = ext2.samples == 0 ? "索引里没有画面或声音" : ""
        if ext2.badOther > 0 { note = "另：附带的数据轨道（\(ext2.badOtherKinds.sorted().joined(separator: "、"))）索引有 \(ext2.badOther) 处不对，不影响画面和声音" }
        var v = MediaVerdict.ok(format, note)
        v.dataRanges = mergeRanges(ext2.ranges)
        return v
    }

    /// exFAT directory entry sets with a valid checksum inside `b`, which starts at file offset `base`
    static func findEntrySets(_ b: [UInt8], base: UInt64) -> (count: Int, blocks: [UInt64]) {
        var count = 0
        var blocks: [UInt64] = []
        var i = Int((32 - base % 32) % 32)
        while i + 96 <= b.count {
            if b[i] == 0x85 {
                let n = Int(b[i + 1])
                let setLen = 32 * (n + 1)
                if n >= 2, n <= 18, i + setLen <= b.count, b[i + 32] == 0xC0, b[i + 64] == 0xC1 {
                    var c: UInt16 = 0
                    for k in 0 ..< setLen where k != 2 && k != 3 { c = ((c & 1) << 15 | c >> 1) &+ UInt16(b[i + k]) }
                    if c == UInt16(b[i + 2]) | UInt16(b[i + 3]) << 8 {
                        count += 1
                        let blk = (base + UInt64(i)) & ~4095
                        if blocks.last != blk && blocks.count < 20 { blocks.append(blk) }
                    }
                }
            }
            i += 32
        }
        return (count, blocks)
    }

    /// Whether the file is zero from `from` to the end (looks at up to 16 places of 4 KB, and the last 4 KB).
    static func sampledZero(_ f: MediaFile, from: UInt64) throws -> Bool {
        let span = f.size - from
        var places: [UInt64] = [from]
        for k in 1 ..< 16 { places.append(from + span / 16 * UInt64(k)) }
        places.append(f.size > 4096 ? f.size - 4096 : 0)
        for p in places where p >= from {
            if !allZero(try f.read(p & ~4095 < from ? from : p & ~4095, 4096)) { return false }
        }
        return true
    }

    struct Extents {
        var maxEnd: UInt64 = 0; var samples = 0; var playable: Double?; var fragmented = false; var badOffsets = 0
        /// broken entries in tracks that are neither picture nor sound (time code, camera metadata)
        var badOther = 0; var badOtherKinds: Set<String> = []
        /// chunks of tracks whose data never holds long runs of zeros (all but uncompressed sound)
        var ranges: [(UInt64, UInt64)] = []
    }

    static let pcmCodecs: Set<String> = ["lpcm", "sowt", "twos", "in24", "in32", "fl32", "fl64", "raw ", "NONE", "ipcm", "fpcm"]

    static func mergeRanges(_ r: [(UInt64, UInt64)]) -> [(UInt64, UInt64)] {
        let s = r.filter { $0.1 > $0.0 }.sorted { $0.0 < $1.0 }
        var out: [(UInt64, UInt64)] = []
        for x in s {
            if let last = out.last, x.0 <= last.1 { out[out.count - 1].1 = max(last.1, x.1) } else { out.append(x) }
        }
        return out
    }

    static func trackExtents(_ b: [UInt8], _ moov: Box, fileSize: UInt64, dataLimit: UInt64 = .max) -> Extents {
        var r = Extents()
        var avEnd: UInt64 = 0, otherEnd: UInt64 = 0, sawAV = false
        let kids = children(b, moov.body, moov.end)
        if kids.contains(where: { $0.type == "mvex" }) { r.fragmented = true }
        var mainFraction: Double?
        var mainIsVideo = false
        for trak in kids where trak.type == "trak" {
            guard let mdia = child(b, trak, "mdia"), let minf = child(b, mdia, "minf"), let stbl = child(b, minf, "stbl") else { continue }
            var handler = ""
            if let hdlr = child(b, mdia, "hdlr") { handler = fourCC(b, hdlr.body + 8) }
            if let dinf = child(b, minf, "dinf"), let dref = child(b, dinf, "dref") {
                // a track whose data lives in another file (QuickTime reference movie) is not looked at
                let entries = children(b, dref.body + 8, dref.end)
                if let e = entries.first, (mb32(b, e.body) & 1) == 0, e.type == "url " || e.type == "alis" { continue }
            }
            let sb = children(b, stbl.body, stbl.end)
            var offsets: [UInt64] = []
            if let co = sb.first(where: { $0.type == "stco" }) {
                let n = Int(mb32(b, co.body + 4))
                var i = co.body + 8
                for _ in 0 ..< n where i + 4 <= co.end { offsets.append(UInt64(mb32(b, i))); i += 4 }
            } else if let co = sb.first(where: { $0.type == "co64" }) {
                let n = Int(mb32(b, co.body + 4))
                var i = co.body + 8
                for _ in 0 ..< n where i + 8 <= co.end { offsets.append(mb64(b, i)); i += 8 }
            }
            if offsets.isEmpty { continue }
            var constSize: UInt64 = 0
            var sizes: [UInt32] = []
            var sampleCount = 0
            if let sz = sb.first(where: { $0.type == "stsz" }) {
                constSize = UInt64(mb32(b, sz.body + 4))
                sampleCount = Int(mb32(b, sz.body + 8))
                if constSize == 0 {
                    var i = sz.body + 12
                    sizes.reserveCapacity(sampleCount)
                    for _ in 0 ..< sampleCount where i + 4 <= sz.end { sizes.append(mb32(b, i)); i += 4 }
                    sampleCount = sizes.count
                }
            } else if let sz = sb.first(where: { $0.type == "stz2" }) {
                let field = Int(b[min(sz.body + 7, b.count - 1)])
                sampleCount = Int(mb32(b, sz.body + 8))
                var i = sz.body + 12
                var k = 0
                while k < sampleCount {
                    switch field {
                    case 4:
                        guard i < sz.end else { k = sampleCount; break }
                        sizes.append(UInt32(k % 2 == 0 ? b[i] >> 4 : b[i] & 0x0F)); if k % 2 == 1 { i += 1 }
                    case 8:
                        guard i < sz.end else { k = sampleCount; break }
                        sizes.append(UInt32(b[i])); i += 1
                    default:
                        guard i + 2 <= sz.end else { k = sampleCount; break }
                        sizes.append(UInt32(mb16(b, i))); i += 2
                    }
                    k += 1
                }
                sampleCount = sizes.count
            }
            var codec = ""
            if let stsd = sb.first(where: { $0.type == "stsd" }) { codec = fourCC(b, stsd.body + 12) }
            // uncompressed sound: stsz counts audio frames, and its size field is not their byte length (1 in most
            // files, 16 in RED's in24 proxies); the sample description has the real one
            if handler == "soun", constSize > 0, constSize == 1 || pcmCodecs.contains(codec),
               let stsd = sb.first(where: { $0.type == "stsd" }), let bpf = soundBytesPerFrame(b, stsd) {
                constSize = bpf
            }
            let av = handler == "vide" || handler == "soun"
            if av { sawAV = true }
            let keepRanges = !pcmCodecs.contains(codec) && r.ranges.count < 4_000_000
            var stsc: [(first: Int, per: Int)] = []
            if let sc = sb.first(where: { $0.type == "stsc" }) {
                let n = Int(mb32(b, sc.body + 4))
                var i = sc.body + 8
                for _ in 0 ..< n where i + 12 <= sc.end { stsc.append((Int(mb32(b, i)), Int(mb32(b, i + 4)))); i += 12 }
            }
            if stsc.isEmpty { stsc = [(1, 1)] }
            if constSize == 0 && sizes.isEmpty { continue }
            // walk the chunks
            var si = 0, inside = 0, entry = 0
            var trackEnd: UInt64 = 0
            for (ci, off) in offsets.enumerated() {
                while entry + 1 < stsc.count && stsc[entry + 1].first <= ci + 1 { entry += 1 }
                let per = max(0, stsc[entry].per)
                let n = sampleCount > 0 ? min(per, sampleCount - si) : per
                if n <= 0 { break }
                var end = off
                var fits = 0                    // samples of this chunk that are inside the file
                if constSize > 0 {
                    end = off &+ UInt64(n) &* constSize
                    if end <= fileSize { fits = n } else if off < fileSize { fits = Int((fileSize - off) / constSize) }
                } else {
                    for k in si ..< si + n {
                        end &+= UInt64(sizes[k])
                        if end <= fileSize { fits += 1 }
                    }
                }
                if off < 8 || off >= dataLimit || end > dataLimit || end < off {
                    if av { r.badOffsets += 1 } else { r.badOther += 1; r.badOtherKinds.insert(fourCC(b, stsd0(b, sb))) }
                    si += n
                    continue
                }
                inside += fits
                trackEnd = max(trackEnd, end)
                if keepRanges { r.ranges.append((off, end)) }
                si += n
            }
            let total = sampleCount > 0 ? sampleCount : si
            r.samples += total
            if av { avEnd = max(avEnd, trackEnd) } else { otherEnd = max(otherEnd, trackEnd) }
            if total > 0 {
                let fr = Double(min(inside, total)) / Double(total)
                if handler == "vide" && !mainIsVideo { mainFraction = fr; mainIsVideo = true }
                else if mainFraction == nil { mainFraction = fr }
            }
        }
        r.playable = mainFraction
        r.maxEnd = sawAV ? avEnd : otherEnd
        return r
    }

    /// where the first sample description's fourCC sits (the codec), for naming a track
    static func stsd0(_ b: [UInt8], _ sb: [Box]) -> Int {
        guard let stsd = sb.first(where: { $0.type == "stsd" }), stsd.body + 16 <= b.count else { return 0 }
        return stsd.body + 12
    }

    /// uncompressed sound in QuickTime: the stsz size 1 means one audio frame; this is its byte length
    static func soundBytesPerFrame(_ b: [UInt8], _ stsd: Box) -> UInt64? {
        let e = stsd.body + 8                       // first sample description
        guard e + 36 <= stsd.end else { return nil }
        let version = mb16(b, e + 16)
        let channels = UInt64(mb16(b, e + 24)), bits = UInt64(mb16(b, e + 26))
        switch version {
        case 1:
            let bpf = UInt64(mb32(b, e + 44))
            return bpf > 0 ? bpf : nil
        case 2:
            let bpp = UInt64(mb32(b, e + 64)), fpp = UInt64(mb32(b, e + 68))
            return bpp > 0 && fpp > 0 ? bpp / fpp : nil
        default:
            let v = channels * bits / 8
            return v > 0 ? v : nil
        }
    }

    /// HEIF: the furthest byte any item extent (file offsets only) reaches
    static func heifEnd(_ b: [UInt8], metaBody: Int) -> (UInt64, [(UInt64, UInt64)]) {
        let meta = Box(type: "meta", start: 0, end: b.count, body: metaBody + 4)       // FullBox
        guard let iloc = child(b, meta, "iloc") else { return (0, []) }
        var p = iloc.body
        let version = Int(b[p]); p += 4
        guard p + 2 <= iloc.end else { return (0, []) }
        let offSize = Int(b[p] >> 4), lenSize = Int(b[p] & 0x0F), baseSize = Int(b[p + 1] >> 4)
        let idxSize = version >= 1 ? Int(b[p + 1] & 0x0F) : 0
        p += 2
        func val(_ n: Int) -> UInt64 {
            var v: UInt64 = 0
            for _ in 0 ..< n { guard p < iloc.end else { return v }; v = v << 8 | UInt64(b[p]); p += 1 }
            return v
        }
        let items = Int(version < 2 ? val(2) : val(4))
        var end: UInt64 = 0
        var ranges: [(UInt64, UInt64)] = []
        for _ in 0 ..< items {
            guard p < iloc.end else { break }
            _ = version < 2 ? val(2) : val(4)
            var method = 0
            if version >= 1 { method = Int(val(2) & 0x0F) }
            _ = val(2)                                   // data reference index
            let base = val(baseSize)
            let extents = Int(val(2))
            for _ in 0 ..< extents {
                if version >= 1 && idxSize > 0 { _ = val(idxSize) }
                let o = val(offSize), l = val(lenSize)
                if method == 0 && l > 0 { end = max(end, base &+ o &+ l); ranges.append((base &+ o, base &+ o &+ l)) }
            }
        }
        return (end, ranges)
    }

    // MARK: JPEG

    static func jpeg(_ f: MediaFile, _ head: [UInt8]) throws -> MediaVerdict {
        var pos: UInt64 = 2
        var steps = 0
        var sawSOS = false
        while pos + 4 <= f.size && steps < 4096 {
            steps += 1
            let h = try f.read(pos, 4)
            guard h.count == 4 else { break }
            if h[0] != 0xFF { return .damaged("JPEG", "在第 \(humanBytes(pos)) 处结构乱了") }
            let m = h[1]
            if m == 0xFF { pos += 1; continue }
            if (0xD0 ... 0xD7).contains(m) || m == 0x01 { pos += 2; continue }
            if m == 0xD9 { return .damaged("JPEG", "图像数据还没开始就结束了") }
            if m == 0xD8 { return .damaged("JPEG", "在第 \(humanBytes(pos)) 处结构乱了") }
            let len = UInt64(mb16(h, 2))
            if len < 2 { return .damaged("JPEG", "在第 \(humanBytes(pos)) 处结构乱了") }
            if pos + 2 + len > f.size { return .cut("JPEG", "被截断：文件在开头的信息段里就断了", missing: pos + 2 + len - f.size) }
            if m == 0xDA { sawSOS = true; break }
            pos += 2 + len
        }
        if !sawSOS { return .cut("JPEG", "被截断：没有图像数据") }
        let tailLen = Int(min(f.size - pos, 65536))
        let tail = try f.read(f.size - UInt64(tailLen), tailLen)
        // the end marker; a phone may put more after it (a video, depth data), which is fine
        if let i = lastIndex(of: [0xFF, 0xD9], in: tail) {
            var v = MediaVerdict.ok("JPEG")
            let dataStart = pos + 2 + UInt64(mb16(try f.read(pos + 2, 2), 0))
            let eoi = f.size - UInt64(tailLen) + UInt64(i)
            if eoi > dataStart { v.dataRanges = [(dataStart, eoi)] }
            return v
        }
        if fourCC(tail, tail.count - 4) == "SEFT" { return .ok("JPEG", "后面带着手机的附加数据") }
        let text = String(decoding: head, as: UTF8.self)
        if text.contains("MotionPhoto") || text.contains("MicroVideo") { return .ok("JPEG", "动态照片（后面带视频）") }
        return .cut("JPEG", "被截断：图片没有结尾（下面一部分会是灰的或缺的）")
    }

    // MARK: TIFF and TIFF-based raw

    static func tiff(_ f: MediaFile, _ head: [UInt8], _ ext: String) throws -> MediaVerdict {
        let le = head[0] == 0x49
        let format = formatName(ext) == "其他" ? "TIFF" : formatName(ext)
        func u16(_ b: [UInt8], _ i: Int) -> UInt64 { UInt64(le ? ml16(b, i) : mb16(b, i)) }
        func u32(_ b: [UInt8], _ i: Int) -> UInt64 { UInt64(le ? ml32(b, i) : mb32(b, i)) }
        var queue: [UInt64] = [u32(head, 4)]
        var seen = Set<UInt64>()
        var maxEnd: UInt64 = 0
        var ifds = 0
        var outside = false
        func values(_ type: UInt64, _ count: UInt64, _ inline: [UInt8], _ at: Int) throws -> [UInt64] {
            let es: UInt64 = type == 3 ? 2 : (type == 4 || type == 13 ? 4 : 0)
            guard es > 0, count > 0, count < 1 << 20 else { return [] }
            let total = es * count
            var b: [UInt8]
            var base = 0
            if total <= 4 { b = inline; base = at } else {
                let off = u32(inline, at)
                if off + total > f.size { outside = true; return [] }
                b = try f.read(off, Int(total)); base = 0
            }
            return (0 ..< Int(count)).map { k in es == 2 ? u16(b, base + k * 2) : u32(b, base + k * 4) }
        }
        while let off = queue.first, ifds < 64 {
            queue.removeFirst()
            if off == 0 || seen.contains(off) { continue }
            seen.insert(off)
            ifds += 1
            if off + 2 > f.size { return .cut(format, "被截断：目录（IFD）在文件之外", missing: off + 2 - f.size) }
            let cb = try f.read(off, 2)
            let n = u16(cb, 0)
            if n == 0 || n > 4096 { if ifds == 1 { return .damaged(format, "第一个目录（IFD）坏了") }; continue }
            let len = 2 + 12 * n + 4
            if off + len > f.size { return .cut(format, "被截断：文件在目录（IFD）中间断了", missing: off + len - f.size) }
            let e = try f.read(off, Int(len))
            var strips: [UInt64] = [], counts: [UInt64] = [], tiles: [UInt64] = [], tcounts: [UInt64] = []
            var jpegOff: UInt64 = 0, jpegLen: UInt64 = 0
            for k in 0 ..< Int(n) {
                let p = 2 + 12 * k
                let tag = u16(e, p), type = u16(e, p + 2), cnt = u32(e, p + 4)
                switch tag {
                case 273: strips = try values(type, cnt, e, p + 8)
                case 279: counts = try values(type, cnt, e, p + 8)
                case 324: tiles = try values(type, cnt, e, p + 8)
                case 325: tcounts = try values(type, cnt, e, p + 8)
                case 513: jpegOff = u32(e, p + 8)
                case 514: jpegLen = u32(e, p + 8)
                case 330: queue += try values(type == 13 ? 4 : type, cnt, e, p + 8)
                case 34665: queue.append(u32(e, p + 8))
                default: break
                }
            }
            for (o, c) in Swift.zip(strips, counts) where c > 0 { maxEnd = max(maxEnd, o &+ c) }
            for (o, c) in Swift.zip(tiles, tcounts) where c > 0 { maxEnd = max(maxEnd, o &+ c) }
            if jpegOff > 0 && jpegLen > 0 { maxEnd = max(maxEnd, jpegOff &+ jpegLen) }
            let next = u32(e, Int(len) - 4)
            if next != 0 { queue.append(next) }
        }
        if maxEnd > f.size { return .cut(format, "被截断：缺最后 \(humanBytes(maxEnd - f.size))", missing: maxEnd - f.size) }
        if outside { return .cut(format, "被截断：目录里提到的数据在文件之外") }
        return .ok(format)
    }

    // MARK: Fujifilm RAF

    static func raf(_ f: MediaFile, _ head: [UInt8]) -> MediaVerdict {
        guard head.count >= 108 else { return .cut("RAF", "被截断：文件头不完整") }
        var end: UInt64 = 0
        for at in [84, 92, 100] {
            let o = UInt64(mb32(head, at)), l = UInt64(mb32(head, at + 4))
            if o > 0 && l > 0 { end = max(end, o + l) }
        }
        if end > f.size {
            let short = end - f.size
            if short <= 512 { return .ok("RAF", "结尾比记录的只少 \(short) 字节，像是相机写文件的习惯，不算坏") }
            return .cut("RAF", "被截断：缺最后 \(humanBytes(short))", missing: short)
        }
        return .ok("RAF")
    }

    // MARK: RIFF (WAV, AVI) and RF64 / BW64

    static func riff(_ f: MediaFile, _ head: [UInt8]) throws -> MediaVerdict {
        let form = fourCC(head, 8)
        let format = form == "AVI " ? "AVI" : (form == "WEBP" ? "WebP" : "WAV")
        var declared = UInt64(ml32(head, 4)) + 8
        var dataSize64: UInt64?
        let rf64 = fourCC(head, 0) != "RIFF"
        if rf64 {
            guard fourCC(head, 12) == "ds64" else { return .damaged(format, "RF64 文件缺少 ds64 信息") }
            declared = ml64(head, 20) + 8
            dataSize64 = ml64(head, 28)
        }
        var pos: UInt64 = 12
        var sawData = false
        var steps = 0
        while pos + 8 <= f.size && steps < 100_000 {
            steps += 1
            let h = try f.read(pos, 8)
            guard h.count == 8 else { break }
            let id = fourCC(h, 0)
            if !isBoxType(h, 0) {
                if allZero(h) { break }
                return .damaged(format, "在第 \(humanBytes(pos)) 处结构乱了")
            }
            var size = UInt64(ml32(h, 4))
            if id == "data" {
                sawData = true
                if rf64, size == 0xFFFF_FFFF, let d = dataSize64 { size = d }
                if !rf64 && (size == 0 || size == 0xFFFF_FFFF) {
                    return .cut(format, "录音没有正常结束：头里记的长度不对（声音多半还在，改一下头就能用）")
                }
            }
            let end = pos + 8 + size
            if end > f.size {
                let what = id == "data" ? "声音数据" : "“\(id.trimmingCharacters(in: .whitespaces))”段"
                return .cut(format, "被截断：\(what)缺最后 \(humanBytes(end - f.size))", missing: end - f.size)
            }
            pos = end + (size & 1)
            if pos >= declared { break }
        }
        if format == "WAV" && !sawData { return .damaged(format, "找不到声音数据（data 段）") }
        if declared > f.size + 1 { return .cut(format, "被截断：缺最后 \(humanBytes(declared - f.size))", missing: declared - f.size) }
        return .ok(format)
    }

    // MARK: MXF

    static let mxfKey: [UInt8] = [0x06, 0x0E, 0x2B, 0x34, 0x02, 0x05, 0x01, 0x01, 0x0D, 0x01, 0x02, 0x01, 0x01]

    static func mxfStart(_ head: [UInt8]) -> Int? {
        if startsWith(head, mxfKey) { return 0 }
        // run-in of up to 64 KB before the header partition
        var i = 1
        while i + 16 <= min(head.count, 65536) {
            if head[i] == 0x06 && startsWith(head, mxfKey, at: i) && head[i + 13] == 0x02 { return i }
            i += 1
        }
        return nil
    }

    static func berLength(_ b: [UInt8], _ i: Int) -> (len: UInt64, size: Int)? {
        guard i < b.count else { return nil }
        let first = b[i]
        if first < 0x80 { return (UInt64(first), 1) }
        let n = Int(first & 0x7F)
        guard n > 0, n <= 8, i + 1 + n <= b.count else { return nil }
        var v: UInt64 = 0
        for k in 0 ..< n { v = v << 8 | UInt64(b[i + 1 + k]) }
        return (v, 1 + n)
    }

    static func mxf(_ f: MediaFile, _ head: [UInt8], runIn: Int) throws -> MediaVerdict {
        guard let (_, ls) = berLength(head, runIn + 16) else { return .damaged("MXF", "文件头坏了") }
        let v = runIn + 16 + ls
        let footer = mb64(head, v + 24)
        if footer > 0 {
            let fp = UInt64(runIn) + footer
            if fp + 16 > f.size { return .cut("MXF", "被截断：缺最后 \(humanBytes(fp + 16 - f.size)) 以上（结尾分区在文件之外）", missing: fp + 16 - f.size) }
            let k = try f.read(fp, 16)
            if startsWith(k, mxfKey) && k[13] == 0x04 { return .ok("MXF") }
            return .damaged("MXF", "结尾分区的位置上不是结尾分区")
        }
        // open header (written while recording): the random index pack at the very end says the file was closed
        if f.size > 20 {
            let t = try f.read(f.size - 4, 4)
            let l = UInt64(mb32(t, 0))
            if l >= 20 && l <= f.size {
                let k = try f.read(f.size - l, 16)
                if startsWith(k, mxfKey) && k[13] == 0x11 { return .ok("MXF") }
            }
        }
        return .cut("MXF", "没有结尾：录制没有正常结束，或者结尾被截掉了")
    }

    // MARK: MPEG transport stream

    static func tsPacket(_ head: [UInt8]) -> Int? {
        if head.count >= 188 * 4, head[0] == 0x47, head[188] == 0x47, head[376] == 0x47 { return 188 }
        if head.count >= 192 * 4, head[4] == 0x47, head[196] == 0x47, head[388] == 0x47 { return 192 }
        return nil
    }

    static func ts(_ f: MediaFile, _ ps: Int) throws -> MediaVerdict {
        let p = UInt64(ps), sync = ps == 192 ? 4 : 0
        let packets = f.size / p
        var at: [UInt64] = []
        for k in 0 ..< min(packets, 16) { at.append(k) }
        for k in 0 ..< 32 where packets > 0 { at.append(packets * UInt64(k) / 32) }
        if packets > 16 { for k in (packets - 16) ..< packets { at.append(k) } }
        for k in Set(at).sorted() {
            let b = try f.read(k * p, ps)
            if b.count == ps && b[sync] != 0x47 { return .damaged("MTS", "在第 \(humanBytes(k * p)) 处数据乱了") }
        }
        if f.size % p != 0 { return .cut("MTS", "被截断：最后一个数据包不完整") }
        return .ok("MTS")
    }

    // MARK: RED ('RED2' .R3D)

    static let redKnown: Set<String> = ["RDI\u{1}", "RDA\u{1}", "RDX\u{1}", "RDX\u{2}", "RII\u{1}", "RIA\u{1}", "RIX\u{1}", "RIX\u{2}", "REOF", "REOC", "REOB"]

    static func red(_ f: MediaFile, _ head: [UInt8]) throws -> MediaVerdict {
        let page: UInt64 = 4096
        let hl = UInt64(mb32(head, 0))
        var p = (hl + page - 1) / page * page
        var records = 0
        while records < 2_000_000 {
            if p >= f.size { return .cut("R3D", "被截断：没有结尾记录（这一段在第 \(humanBytes(f.size)) 处断了）") }
            let h = try f.read(p, 8)
            guard h.count == 8 else { return .cut("R3D", "被截断：没有结尾记录") }
            let len = UInt64(mb32(h, 0)), t = fourCC(h, 4)
            guard redKnown.contains(t) else {
                if allZero(h) { return .cut("R3D", "从第 \(humanBytes(p)) 起是 0，没有结尾记录") }
                return .damaged("R3D", "在第 \(humanBytes(p)) 处数据乱了")
            }
            guard len >= 48, len <= 256 << 20 else { return .damaged("R3D", "在第 \(humanBytes(p)) 处数据乱了") }
            if p + len > f.size { return .cut("R3D", "被截断：最后一帧不完整（在第 \(humanBytes(p)) 处）", missing: p + len - f.size) }
            if t == "REOF" || t == "REOC" || t == "REOB" { return .ok("R3D") }
            p = (p + len + page - 1) / page * page
            records += 1
        }
        return .ok("R3D")
    }

    // MARK: PNG, PDF, ZIP, AppleDouble, XML

    static func png(_ f: MediaFile) throws -> MediaVerdict {
        var pos: UInt64 = 8
        var steps = 0
        while pos + 12 <= f.size && steps < 100_000 {
            steps += 1
            let h = try f.read(pos, 8)
            let len = UInt64(mb32(h, 0)), t = fourCC(h, 4)
            guard isBoxType(h, 4) else { return .damaged("PNG", "在第 \(humanBytes(pos)) 处结构乱了") }
            if pos + 12 + len > f.size { return .cut("PNG", "被截断：缺最后 \(humanBytes(pos + 12 + len - f.size))", missing: pos + 12 + len - f.size) }
            if len <= 16 << 20 {
                let c = try f.read(pos + 4, Int(len) + 8)
                if crc32(c[0 ..< Int(len) + 4]) != mb32(c, Int(len) + 4) { return .damaged("PNG", "“\(t)”段的校验值不对：数据被改过") }
            }
            if t == "IEND" { return .ok("PNG") }
            pos += 12 + len
        }
        return .cut("PNG", "被截断：没有结尾（IEND）")
    }

    static func pdf(_ f: MediaFile) throws -> MediaVerdict {
        let n = Int(min(f.size, 1024))                 // the end marker has to be in the last 1024 bytes
        let t = try f.read(f.size - UInt64(n), n)
        return lastIndex(of: Array("%%EOF".utf8), in: t) != nil ? .ok("PDF") : .cut("PDF", "被截断：没有结尾（%%EOF）")
    }

    static func zip(_ f: MediaFile) throws -> MediaVerdict {
        let n = Int(min(f.size, 65557))
        let t = try f.read(f.size - UInt64(n), n)
        guard let i = lastIndex(of: [0x50, 0x4B, 0x05, 0x06], in: t) else { return .cut("ZIP", "被截断：没有结尾目录") }
        var cdSize = UInt64(ml32(t, i + 12)), cdOff = UInt64(ml32(t, i + 16))
        if (cdOff == 0xFFFF_FFFF || cdSize == 0xFFFF_FFFF), i >= 20, startsWith(t, [0x50, 0x4B, 0x06, 0x07], at: i - 20) {
            let z = ml64(t, i - 20 + 8)
            if z + 56 <= f.size {
                let e = try f.read(z, 56)
                if startsWith(e, [0x50, 0x4B, 0x06, 0x06]) { cdSize = ml64(e, 40); cdOff = ml64(e, 48) }
            }
        }
        if cdOff + cdSize > f.size { return .cut("ZIP", "被截断：目录在文件之外", missing: cdOff + cdSize - f.size) }
        return .ok("ZIP")
    }

    static func appleDouble(_ f: MediaFile, _ head: [UInt8]) -> MediaVerdict {
        guard startsWith(head, [0x00, 0x05, 0x16, 0x07]) else {
            return .damaged("AppleDouble", f.size == 0 ? "是空的" : "不是 macOS 的附加信息文件格式")
        }
        let n = Int(mb16(head, 24))
        for k in 0 ..< min(n, 64) {
            let o = UInt64(mb32(head, 26 + 12 * k + 4)), l = UInt64(mb32(head, 26 + 12 * k + 8))
            if o + l > f.size { return .cut("AppleDouble", "被截断", missing: o + l - f.size) }
        }
        return .ok("AppleDouble")
    }

    static func xml(_ f: MediaFile, _ head: [UInt8]) throws -> MediaVerdict {
        var s = head[...]
        if startsWith(head, [0xEF, 0xBB, 0xBF]) { s = head[3...] }
        let lead = s.drop { $0 == 0x20 || $0 == 0x0A || $0 == 0x0D || $0 == 0x09 }
        guard lead.first == 0x3C else { return .damaged("XML", "开头不是 XML") }
        let n = Int(min(f.size, 256))
        let t = try f.read(f.size - UInt64(n), n)
        let trimmed = t.reversed().drop { $0 == 0x20 || $0 == 0x0A || $0 == 0x0D || $0 == 0x09 || $0 == 0 }
        return trimmed.first == 0x3E ? .ok("XML") : .cut("XML", "被截断：没有结尾")
    }

    // MARK: deep: every byte

    struct DeepResult {
        var dirBlocks: [UInt64] = []        // 4 KB blocks holding exFAT directory entry sets (the first 20)
        var dirCount = 0                    // entry sets found
        var holes: [UInt64] = []            // starts of runs of all-zero 64 KB blocks inside the data (the first 20)
        var holeRuns = 0
        var holeBlocks = 0
    }

    static let zero64 = [UInt8](repeating: 0, count: 65536)

    /// Reads the whole file once.  Finds exFAT directory entry sets with a valid checksum (what the 16 TiB bug writes into
    /// a file), and - inside `ranges`, where the file's compressed data lies - 64 KB blocks that are all zero (an emptied
    /// folder cluster written over the data).  Throws where a part cannot be read.
    static func deepScan(_ f: MediaFile, ranges: [(UInt64, UInt64)]?, stop: StopFlag, pacer: Pacer?, progress: (UInt64) -> Void) throws -> DeepResult {
        f.noCache()
        let chunk = 8 << 20                  // a multiple of 64 KB, so every read starts on a 64 KB boundary
        var r = DeepResult()
        var lastBlock: UInt64 = .max
        var lastHoleEnd: UInt64 = .max
        var carry: [UInt8] = []              // bytes from the end of the last read that still have to be looked at
        var off: UInt64 = 0                  // where the next read starts
        let rs = ranges ?? []
        func inData(_ a: UInt64, _ e: UInt64) -> Bool {
            var lo = 0, hi = rs.count - 1, hit = -1
            while lo <= hi {
                let mid = (lo + hi) / 2
                if rs[mid].0 <= a { hit = mid; lo = mid + 1 } else { hi = mid - 1 }
            }
            return hit >= 0 && e <= rs[hit].1
        }
        while off < f.size {
            if stop.isSet { break }
            pacer?.tick()
            let b = try f.read(off, chunk)
            if b.isEmpty { throw MediaReadError(offset: off, code: 0) }
            // all-zero 64 KB blocks inside the data
            if !rs.isEmpty {
                b.withUnsafeBytes { p in
                    zero64.withUnsafeBytes { z in
                        var k = 0
                        while k + 65536 <= p.count {
                            let a = off + UInt64(k)
                            if memcmp(p.baseAddress! + k, z.baseAddress!, 65536) == 0 && inData(a, a + 65536) {
                                r.holeBlocks += 1
                                if a != lastHoleEnd {
                                    r.holeRuns += 1
                                    if r.holes.count < 20 { r.holes.append(a) }
                                }
                                lastHoleEnd = a + 65536
                            }
                            k += 65536
                        }
                    }
                }
            }
            let buf = carry.isEmpty ? b : carry + b
            let bufStart = off - UInt64(carry.count)
            let atEnd = off + UInt64(b.count) >= f.size
            // directory entries are 32-byte aligned within the file (a folder's cluster starts on a cluster boundary)
            var i = Int((32 - bufStart % 32) % 32)
            var resumeAt = -1
            while i + 32 <= buf.count {
                if buf[i] == 0x85 {
                    if i + 608 > buf.count && !atEnd { resumeAt = i; break }       // a set is at most 19 entries
                    let n = Int(buf[i + 1])
                    let setLen = 32 * (n + 1)
                    if n >= 2, n <= 18, i + setLen <= buf.count, buf[i + 32] == 0xC0, buf[i + 64] == 0xC1 {
                        var c: UInt16 = 0
                        for k in 0 ..< setLen where k != 2 && k != 3 {
                            c = ((c & 1) << 15 | c >> 1) &+ UInt16(buf[i + k])
                        }
                        if c == UInt16(buf[i + 2]) | UInt16(buf[i + 3]) << 8 {
                            r.dirCount += 1
                            let blk = (bufStart + UInt64(i)) & ~4095
                            if blk != lastBlock {
                                lastBlock = blk
                                if r.dirBlocks.count < 20 { r.dirBlocks.append(blk) }
                            }
                        }
                    }
                }
                i += 32
            }
            if resumeAt < 0 { resumeAt = i }
            carry = resumeAt < buf.count ? Array(buf[resumeAt...]) : []
            off += UInt64(b.count)
            progress(UInt64(b.count))
        }
        return r
    }
}

// MARK: - the run

public final class MediaChecker {
    public struct Options {
        public var roots: [String]
        public var deep = false
        public init(roots: [String], deep: Bool = false) { self.roots = roots; self.deep = deep }
    }

    public let options: Options
    public private(set) var stats = MediaCheckStats()
    public var onProgress: ((MediaCheckStats, String, String) -> Void)?   // stats, phase ("count" / "check"), current file
    public var onFinding: ((MediaFinding) -> Void)?
    let stop: StopFlag
    let pacer: Pacer?
    private let io: SourceIO
    private var lastProgress = Date.distantPast
    private var findings: [MediaFinding] = []

    static let skipDirs: Set<String> = [".Spotlight-V100", ".fseventsd", ".Trashes", ".TemporaryItems", ".DocumentRevisions-V100", ".MobileBackups", ".PKInstallSandboxManager"]
    static let skipFiles: Set<String> = [".DS_Store", ".localized", ".apdisk", ".VolumeIcon.icns"]

    public init(options: Options, pacer: Pacer?, stop: StopFlag, io: SourceIO = SourceIO()) {
        self.options = options
        self.pacer = pacer
        self.stop = stop
        self.io = io
    }

    /// Every regular file under a root (also "._" files; stays on the root's volume; symbolic links below it are not
    /// followed, the root may be one).  What cannot be looked at goes to `failed`.  `gone`, asked after anything went
    /// wrong: is the disk away?  Then that is the end.
    private func walk(_ root: String, gone: () -> Bool, _ visit: (Bytes, UInt64) -> Bool, failed: (Bytes, Int32) -> Void) {
        let top = Bytes(text: resolvedPath(root))
        func code(_ e: Error) -> Int32 { (e as? SysError)?.code ?? EIO }
        let dev: dev_t
        do {
            let st = try io.lstat(top)
            switch st.st_mode & S_IFMT {
            case S_IFREG: _ = visit(top, UInt64(max(0, st.st_size))); return
            case S_IFDIR: dev = st.st_dev
            default: return failed(top, EFTYPE)
            }
        } catch { return failed(top, code(error)) }
        var todo = [top]
        while let dir = todo.popLast() {
            if stop.isSet { return }
            var items: [(name: Bytes, type: UInt8)] = []
            do { items = try io.list(dir) } catch {
                failed(dir, code(error))
                if gone() { return }
                items = (error as? SysError)?.listed ?? []          // the part that came before the error
            }
            var below: [Bytes] = []
            for i in items {
                if stop.isSet { return }
                let p = dir.child(i.name), name = i.name.text
                do {
                    let st = try io.lstat(p)
                    switch st.st_mode & S_IFMT {
                    case S_IFDIR:
                        if st.st_dev == dev && !Self.skipDirs.contains(name) { below.append(p) }
                    case S_IFREG:
                        if !Self.skipFiles.contains(name), !visit(p, UInt64(max(0, st.st_size))), gone() { return }
                    default: break
                    }
                } catch {
                    // one that somebody deleted a moment ago is no longer in the folder either
                    if code(error) == ENOENT, let now = try? io.list(dir), !now.contains(where: { $0.name == i.name }) { continue }
                    failed(p, code(error))
                    if gone() { return }
                }
            }
            todo += below.reversed()
        }
    }

    private func report(_ phase: String, _ current: String, force: Bool = false) {
        let now = Date()
        if force || now.timeIntervalSince(lastProgress) >= 0.5 {
            lastProgress = now
            onProgress?(stats, phase, current)
        }
    }

    public func run() -> MediaCheckReport {
        let started = Date()
        func trouble(_ path: String, _ detail: String) {
            let f = MediaFinding(path: path, size: 0, format: "文件夹", status: .unreadable, detail: detail)
            stats.byStatus[MediaStatus.unreadable.rawValue, default: 0] += 1
            findings.append(f)
            onFinding?(f)
        }
        // the disk each place is on: is it still there when something cannot be read?
        let disks = options.roots.map { try? io.volume(of: Bytes(text: resolvedPath($0))) }
        func isAway(_ k: Int) -> Bool {
            guard let was = disks[k] else { return false }
            if was.node.hasPrefix("/dev/") && !io.nodeExists(was.node) { return true }
            guard let now = try? io.volume(of: Bytes(text: resolvedPath(options.roots[k]))) else { return true }
            return !now.id.isSameDisk(as: was.id)
        }
        for (k, root) in options.roots.enumerated() {
            walk(root, gone: { isAway(k) }, { _, size in
                stats.filesTotal += 1
                stats.bytesTotal = plus(stats.bytesTotal, size)
                report("count", "")
                return true
            }, failed: { _, _ in })                                 // said in the second round
        }
        report("count", "", force: true)
        var lost = false
        for (k, root) in options.roots.enumerated() {
            var away = false, quiet = false
            var firstError: Double?
            let done = stats.filesDone, before = findings.count
            walk(root, gone: {
                away = away || isAway(k)
                return away
            }, { path, size in
                pacer?.tick()
                let readable = check(path, size)
                if !readable { firstError = firstError ?? monotonic() }
                stats.filesDone += 1
                if !options.deep { stats.bytesDone = plus(stats.bytesDone, size) }
                report("check", path.text)
                return readable
            }, failed: { path, code in
                if isAway(k) { away = true; return }
                firstError = firstError ?? monotonic()
                trouble(path.text, "打不开（\(errorText(code))）：这里没有检查")
                quiet = true
            })
            // macOS goes on giving the names of a disk for a moment after it is gone
            while let t = firstError, !away, !stop.isSet, monotonic() - t < 2.5 {
                away = isAway(k)
                if !away { usleep(100_000) }
            }
            lost = lost || away
            if away { trouble(root, "检查到一半，盘断开了：后面的没有检查。接好以后，再检查一次") }
            else if !stop.isSet && !quiet && stats.filesDone == done && findings.count == before { trouble(root, "里面一个文件也没有：什么也没检查") }
        }
        if !stop.isSet && stats.notSeen > 0 && !findings.contains(where: { $0.format == "文件夹" }) {
            trouble(options.roots[0], "开始时清点到的 \(stats.notSeen) 个文件，轮到检查时不在了：被移走或删掉了？再检查一次")
        }
        report("check", "", force: true)
        findings.sort { a, b in
            a.status.severity != b.status.severity ? a.status.severity < b.status.severity : a.path.localizedStandardCompare(b.path) == .orderedAscending
        }
        return MediaCheckReport(version: ExFATDoctorVersion, roots: options.roots, deep: options.deep, startedAt: started,
                                finishedAt: Date(), stopped: stop.isSet, stats: stats, findings: findings, lostDisk: lost)
    }

    /// false: it could not be read
    private func check(_ path: Bytes, _ size: UInt64) -> Bool {
        let name = path.lastName.text
        var v: MediaVerdict
        var dirAt: [UInt64]?
        var holes: [UInt64]?
        var holeBytes: UInt64?
        do {
            let f = try MediaFile(path: path, io: io)
            if f.size == 0 {
                if name.hasPrefix("._") {
                    v = MediaVerdict(status: .empty, format: "AppleDouble", detail: "macOS 的附加信息文件是空的：Finder 标签等附加信息没了，影响不大")
                } else {
                    v = MediaVerdict(status: .empty, format: MediaFormats.formatName((name as NSString).pathExtension.lowercased()),
                                     detail: "0 字节：文件是空的（原来有内容的话，内容没了）")
                }
            } else {
                v = try MediaFormats.check(f, name: name)
                dirAt = v.dirBlocks
                if options.deep && !stop.isSet {
                    let r = try MediaFormats.deepScan(f, ranges: v.dataRanges, stop: stop, pacer: pacer) { n in
                        stats.bytesDone += n
                        report("check", path.text)
                    }
                    let what = ["JPEG", "HEIF"].contains(v.format) ? "照片数据" : "画面和声音数据"
                    let holeText = r.holeRuns > 0
                        ? "\(what)中间有 \(r.holeRuns) 段全是 0（共 \(humanBytes(UInt64(r.holeBlocks) * 65536))，第一段从 \(humanBytes(r.holes[0])) 起）" : ""
                    if r.holeRuns > 0 { holes = r.holes; holeBytes = UInt64(r.holeBlocks) * 65536 }
                    if r.dirCount > 0 && v.status == .dirData {
                        dirAt = r.dirBlocks             // already found in the index; the whole file was read now
                    } else if r.dirCount > 0 {
                        dirAt = r.dirBlocks
                        let first = r.dirBlocks.first.map { humanBytes($0) } ?? "?"
                        v = MediaVerdict(status: .dirData, format: v.format,
                                         detail: "里面夹着 \(r.dirCount) 条 exFAT 文件夹记录（从 \(first) 起）：这部分内容被 Mac 写错位置的文件夹数据盖掉了"
                                            + (holeText.isEmpty ? "" : "；" + holeText) + (v.status == .ok ? "" : "；另外：" + v.detail),
                                         missing: v.missing, playable: v.playable)
                    } else if r.holeRuns > 0 {
                        v = MediaVerdict(status: .holes, format: v.format,
                                         detail: holeText + "：这几处会花掉或缺失（像被清空的文件夹数据盖掉了）" + (v.status == .ok ? "" : "；另外：" + v.detail),
                                         missing: v.missing, playable: v.playable)
                    }
                }
            }
        } catch let e as MediaReadError {
            v = MediaVerdict(status: .unreadable, format: MediaFormats.formatName((name as NSString).pathExtension.lowercased()), detail: e.description)
        } catch {
            v = MediaVerdict(status: .unreadable, format: "其他", detail: "\(error)")
        }
        stats.byStatus[v.status.rawValue, default: 0] += 1
        stats.bytesByStatus[v.status.rawValue] = plus(stats.bytesByStatus[v.status.rawValue] ?? 0, size)
        stats.byFormat[v.format, default: 0] += 1
        if v.status == .unchecked {
            let ext = (name as NSString).pathExtension.lowercased()
            stats.uncheckedExtensions[ext.isEmpty ? "（无扩展名）" : ext, default: 0] += 1
        }
        if v.status.isProblem {
            let f = MediaFinding(path: path.text, size: size, format: v.format, status: v.status, detail: v.detail,
                                 missingBytes: v.missing, playable: v.playable, dirDataAt: dirAt, holesAt: holes, holeBytes: holeBytes)
            self.findings.append(f)
            self.onFinding?(f)
        }
        return v.status != .unreadable
    }
}

// MARK: - reports

extension MediaCheckReport {
    public var problemCount: Int { stats.problems }

    public var verdictLine: String {
        if stopped { return "检查到一半停下了：查了 \(stats.filesDone) / \(stats.filesTotal) 个文件，其中 \(stats.problems) 个有问题" }
        if stats.filesTotal == 0 { return "一个文件也没查到" }
        if lostDisk == true { return "没查完：检查到一半，盘断开了。清点到 \(stats.filesTotal) 个文件，轮到了 \(stats.filesDone) 个" }
        if stats.notSeen > 0 { return "没查完：清点到 \(stats.filesTotal) 个文件，只查了 \(stats.filesDone) 个，发现 \(stats.problems) 处问题" }
        if stats.problems == 0 { return "\(stats.filesDone) 个文件都查过了，没发现问题" }
        return "\(stats.filesDone) 个文件里有 \(stats.problems) 个有问题"
    }

    /// CSV for Excel / Numbers (UTF-8 with BOM, so Chinese shows correctly)
    public func csv() -> String {
        func q(_ s: String) -> String { "\"" + s.replacingOccurrences(of: "\"", with: "\"\"") + "\"" }
        var out = "\u{FEFF}文件,大小（字节）,格式,结果,说明,缺少（字节）,完整的比例,夹着文件夹数据的位置,全是 0 的段落起点\n"
        for f in findings {
            out += [q(f.path), "\(f.size)", q(f.format), q(f.status.title), q(f.detail),
                    f.missingBytes.map { "\($0)" } ?? "", f.playable.map { String(format: "%.3f", $0) } ?? "",
                    q((f.dirDataAt ?? []).map { "\($0)" }.joined(separator: " ")),
                    q((f.holesAt ?? []).map { "\($0)" }.joined(separator: " "))].joined(separator: ",") + "\n"
        }
        return out
    }

    public func markdown() -> String {
        let df = DateFormatter()
        df.locale = Locale(identifier: "zh_CN")
        df.dateFormat = "yyyy-MM-dd HH:mm"
        var s = "# 文件验收报告\n\n"
        s += "- 检查的位置：" + roots.map { "`\($0)`" }.joined(separator: "、") + "\n"
        s += "- 方式：" + (deep ? "彻底（每个字节都读了一遍）" : "快速（看文件结构）") + "\n"
        s += "- 时间：\(df.string(from: startedAt)) 到 \(df.string(from: finishedAt))\n"
        s += "- 结论：**\(verdictLine)**\n\n"
        s += "| 结果 | 文件数 | 大小 |\n|---|---:|---:|\n"
        for st in MediaStatus.allCases.sorted(by: { $0.severity < $1.severity }) {
            let n = stats.count(st)
            if n > 0 { s += "| \(st.title) | \(n) | \(humanBytes(stats.bytesByStatus[st.rawValue] ?? 0)) |\n" }
        }
        if !stats.uncheckedExtensions.isEmpty {
            let top = stats.uncheckedExtensions.sorted { $0.value > $1.value }.prefix(12).map { "\($0.key) \($0.value)" }
            s += "\n没检查的格式（只看了是不是空的、是不是全是 0）：" + top.joined(separator: "，") + "\n"
        }
        if !findings.isEmpty {
            s += "\n## 有问题的文件\n\n| 结果 | 文件 | 大小 | 说明 |\n|---|---|---:|---|\n"
            for f in findings.prefix(3000) {
                s += "| \(f.status.title) | `\(f.path.replacingOccurrences(of: "|", with: "\\|"))` | \(humanBytes(f.size)) | \(f.detail.replacingOccurrences(of: "|", with: "\\|")) |\n"
            }
            if findings.count > 3000 { s += "\n（只列出前 3000 个；完整清单在同名的 .csv 文件里）\n" }
        }
        s += "\n说明：这个检查只读文件，不改任何东西。“被截断”的视频可以用“修视频”试着修；“夹着文件夹数据”是 16 TiB 问题直接造成的损坏。\n"
        return s
    }
}
