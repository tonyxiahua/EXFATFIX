import Foundation
import Darwin

// 重建索引 - the second way to repair a video that has lost its index, for the cameras untrunc cannot help.
//
// A camera writes the index of a recording last.  When the end is missing no player opens the file, although picture and
// sound are still in it.  Here they are found again from the data itself, and a new index is written behind a copy of them.
// Nothing is decoded or changed: every frame stays as the camera wrote it.  Three ways, the first one that fits is taken:
//
//   its own spare index   iPhones (and other programs that record with Apple's AVFoundation) leave an index inside the
//                         recording about every ten seconds ('hoov', then 'moof').  It is exact, and no other video is
//                         needed.  What comes behind the last one is found as in "borders" if the picture is ProRes.
//   groups                DJI: in front of every picture there is one note of each kind (djmd, dbgi), which says how long it
//                         is; a picture is a row of parts with their length in front; sound lies between a picture and the
//                         next group, and AACFrames finds its pieces.
//   borders               iPhone ProRes: everything starts at a multiple of 16 KB; a picture says how long it is; sound
//                         goes up to the zeros that fill the room to the next border.
//
// The last two need a reference: an intact recording of the same camera with the same settings.  It says how picture and
// sound are coded, and it shows what the data looks like.

public struct RebuildError: Error, Codable, Equatable, CustomStringConvertible {
    public enum Reason: String, Codable {
        /// a reference is needed, or this one cannot teach anything
        case reference
        /// the reference was recorded with other settings
        case settings
        /// this way of laying out the data is not known here: untrunc may do better
        case layout
        /// there is no complete picture in the file
        case nothing
        case read, write, stopped
    }
    public var reason: Reason
    public var message: String
    /// reading and writing: the system's number for what went wrong (0: the file is shorter than it was), and the file
    public var code: Int32 = 0
    public var path: String?

    public init(_ reason: Reason, _ message: String, code: Int32 = 0, path: String? = nil) {
        self.reason = reason; self.message = message; self.code = code; self.path = path
    }
    public var description: String { message }
}

public struct RebuildReport: Codable, Equatable {
    public enum Method: String, Codable { case own, groups, borders }
    public var method: Method
    public var codec = ""
    public var width = 0
    public var height = 0
    /// pictures per second
    public var rate = 0.0
    public var pictures = 0
    public var seconds = 0.0
    /// how long the sound is; nil: the recording has none
    public var sound: Double?
    /// the time that is not in the new file although there is data for it: what could not be read as picture and sound.
    /// At the end, and between two good parts.  Estimates: as if every second took the same room.
    public var lostAtEnd = 0.0
    public var lostInside = 0.0
    /// how often there was something foreign between two good parts
    public var holes = 0
    /// where that was, in the time of the new file, and about how many seconds are missing there
    public struct Gap: Codable, Equatable {
        public var at: Double
        public var lost: Double
        /// it cannot be told whether what follows is still this recording
        public var unsure = false
    }
    public var gaps: [Gap] = [] {
        didSet {
            holes = gaps.count
            lostInside = gaps.reduce(0) { $0 + $1.lost }
        }
    }
    /// the same in front of the first good part
    public var lostAtStart = 0.0
    /// ... and nothing shows that what follows is still the recording the file began with.  (A ProRes picture does not say whose it
    /// is.  A DJI picture does where the camera writes its clock into the notes: then the file's own first note, if it is still
    /// there, tells.  Where the longest of several recordings was taken, that is said in its own words.)
    public var startUnsure = false
    /// the rest of the file holds nothing: one and the same byte again and again
    public var blankAtEnd = false
    /// so much of `lostAtEnd` is that empty rest (with the one picture in front of it that the cut tore, if that is all there is)
    public var blank = 0.0
    /// other recordings of such a camera that lie in this file, too, and were left out: where the first whole picture of each is,
    /// and about how long it is
    public struct Other: Codable, Equatable { public var at: UInt64; public var seconds: Double }
    public var others: [Other] = []
    /// the start of the file is lost, so nothing says which of the recordings in it is its own: the longest one was taken
    public var tookLongest = false
    /// nothing in the recording says what it was made with (its start is lost, or it is a piece): the reference was not compared with
    /// it, and has to have exactly the same settings
    public var notCompared = false
    /// for so many seconds the pictures go on behind the last sound: a camera writes the sound of a moment behind its pictures, and
    /// the recording was cut in between (nothing that could be found again; said so that nobody takes the quiet end for a fault)
    public var silentEnd = 0.0
    /// where the picture stands still while the sound goes on, and for how many seconds: the recording app paused
    public struct Still: Codable, Equatable { public var at: Double; public var seconds: Double }
    public var stills: [Still] = []
    /// pictures in the new file that are damaged, and when the first one is shown
    public var badPictures = 0
    public var badAt: Double?
    /// pieces of sound that could not be read
    public var badSound = 0
    /// places where plain sound is nothing but zeros from one block border of the disk to another: a block was lost there (recorded
    /// silence does not keep to such borders).  How many, the seconds of all of them, and where the first one is in the new file.
    public var blankSound = 0
    public var blankSoundSeconds = 0.0
    public var blankSoundAt: Double?
    /// the reference stores its sound in another way, or has none: so this recording's could not be read
    public var otherSound = false
    /// so much longer than the picture the sound is (shorter: less than 0), if that is too much to be right
    public var soundOff: Double?
    public var bytesUsed: UInt64 = 0
    public var bytesOut: UInt64 = 0
    /// when the recording was made, if the file says so itself
    public var keptDate = false
    public var took = 0.0
}

/// What the page, the command line and its exit code call a result: one rule for all three.
extension RebuildReport {
    /// less than this many seconds at the end is not spoken of: a recording that was cut loses a moment there
    public static let worthTelling = 0.2

    /// Something is missing or doubtful.  The command line then ends with 1, and nobody calls the result repaired without a word.
    /// (Anything missing in front of the first picture counts, however little: a recording that was only cut loses nothing there.)
    public var hasLoss: Bool {
        holes > 0 || badSound > 0 || blankSound > 0 || badPictures > 0 || otherSound || soundOff != nil || !others.isEmpty
            || lostAtStart > 0 || lostAtEnd >= Self.worthTelling
    }

    /// Only a moment at the very end is missing and nothing else: still called repaired, with a note that says so.
    public var onlyTail: Bool {
        holes == 0 && badSound == 0 && blankSound == 0 && badPictures == 0 && !otherSound && soundOff == nil && others.isEmpty
            && lostAtStart == 0
            && lostAtEnd >= Self.worthTelling && lostAtEnd < 1 && lostAtEnd <= seconds * 0.05
    }

    /// So much of what is missing at the end is an empty rest of the file (never more than `lostAtEnd`).
    public var emptyTail: Double { blankAtEnd ? min(blank, lostAtEnd) : 0 }
    /// What is missing at the end is that empty rest and hardly anything else.
    public var tailIsEmpty: Bool { blankAtEnd && lostAtEnd >= Self.worthTelling && lostAtEnd - emptyTail < Self.worthTelling }
}

// MARK: - reading

/// Reads a file through a window, mostly from front to back.
final class WindowReader {
    let file: MediaFile
    /// nothing behind this place is looked at
    let end: UInt64
    private let window: Int
    private(set) var buf: [UInt8] = []
    private var base: UInt64 = 0

    init(_ file: MediaFile, end: UInt64, window: Int) {
        self.file = file
        self.end = min(end, file.size)
        self.window = window
    }

    /// Where in `buf` the byte at `pos` is, with at least n bytes from there on; nil: there are not so many before the end.
    func at(_ pos: UInt64, _ n: Int) throws -> Int? {
        guard pos <= end, UInt64(n) <= end - pos else { return nil }
        if pos >= base, pos - base <= UInt64(buf.count), UInt64(n) <= UInt64(buf.count) - (pos - base) { return Int(pos - base) }
        buf = try file.read(pos, Int(min(UInt64(max(window, n)), end - pos)))
        base = pos
        return buf.count >= n ? 0 : nil
    }

    /// up to n bytes
    func bytes(_ pos: UInt64, _ n: Int) throws -> [UInt8] {
        guard pos < end else { return [] }
        let n = Int(min(UInt64(n), end - pos))
        guard let i = try at(pos, n) else { return Array(buf) }         // the file has become shorter
        return Array(buf[i ..< i + n])
    }

    /// the first place in from ..< to that holds this byte
    func find(_ v: UInt8, _ from: UInt64, _ to: UInt64, each: (UInt64) throws -> Void = { _ in }) throws -> UInt64? {
        var p = from
        let to = min(to, end)
        while p < to {
            try each(p)
            guard let i = try at(p, 1) else { return nil }
            let n = min(buf.count - i, Int(clamping: to - p))
            let hit = buf.withUnsafeBytes { b -> Int? in
                guard let q = memchr(b.baseAddress! + i, Int32(v), n) else { return nil }
                return UnsafeRawPointer(q) - b.baseAddress! - i
            }
            if let hit { return p + UInt64(hit) }
            p += UInt64(n)
        }
        return nil
    }

    /// the first place in from ..< to where these bytes start
    func find(_ what: [UInt8], _ from: UInt64, _ to: UInt64, each: (UInt64) throws -> Void = { _ in }) throws -> UInt64? {
        var p = from
        let to = min(to, end)
        while p < to, let i = try at(p, what.count) {
            try each(p)
            let n = buf.count - i
            let hit = buf.withUnsafeBytes { b -> Int? in
                guard let q = memmem(b.baseAddress! + i, n, what, what.count) else { return nil }
                return UnsafeRawPointer(q) - b.baseAddress! - i
            }
            if let hit { return p + UInt64(hit) < to ? p + UInt64(hit) : nil }
            p += UInt64(max(1, n - what.count + 1))
        }
        return nil
    }

    func isZero(_ from: UInt64, _ to: UInt64) throws -> Bool {
        guard from < to else { return true }
        guard let i = try at(from, Int(to - from)) else { return false }
        return buf[i ..< i + Int(to - from)].allSatisfy { $0 == 0 }
    }
}

/// Where picture and sound lie in a file: the box 'mdat'.
struct DataPlace {
    /// the box in front of it, and its own head
    var before: MovieFile.Box?
    var box: MovieFile.Box
    var start: UInt64
    var end: UInt64
    /// the box is there up to its end: only the index is missing
    var whole: Bool
    /// so many bytes lie behind it in which there are more boxes of this kind: programs that write in fragments do so
    var more: UInt64 = 0

    init?(_ f: MediaFile) throws {
        let boxes = try MovieFile.boxes(f, limit: 64)
        guard let i = boxes.firstIndex(where: { $0.type == "mdat" }) else { return nil }
        before = i > 0 ? boxes[i - 1] : nil
        box = boxes[i]
        start = box.start + UInt64(box.head)
        whole = box.end <= f.size
        end = min(box.end, f.size)
        // A camera that lost its power may not have noted the length yet: then something else than a box follows.
        if whole, box.end < f.size, i == boxes.count - 1 { end = f.size; whole = false }
        if boxes[(i + 1)...].contains(where: { $0.type == "mdat" && $0.end - $0.start > 64 }) { more = f.size - box.end }
        guard start < f.size else { return nil }
    }
}

// MARK: - notes in the format of "protocol buffers"

enum Notes {
    /// a number of one to ten bytes; moves `p` behind it
    static func number(_ b: [UInt8], _ p: inout Int, _ end: Int) -> UInt64? {
        var v: UInt64 = 0
        for k in 0 ..< 10 {
            guard p < end else { return nil }
            let c = b[p]
            p += 1
            v |= UInt64(c & 0x7F) << UInt64(7 * k)
            if c & 0x80 == 0 { return v }
        }
        return nil
    }

    /// b[from ..< to] is exactly one message
    static func isMessage(_ b: [UInt8], _ from: Int, _ to: Int) -> Bool {
        var p = from
        while p < to {
            guard let tag = number(b, &p, to), tag >> 3 != 0 else { return false }
            switch tag & 7 {
            case 0: if number(b, &p, to) == nil { return false }
            case 1: p += 8
            case 5: p += 4
            case 2:
                guard let n = number(b, &p, to), n <= UInt64(to) else { return false }
                p += Int(n)
            default: return false
            }
        }
        return p == to
    }

    /// The place of the first field with this number that is a message of its own or a text.
    private static func part(_ b: [UInt8], _ n: UInt64, _ from: Int, _ to: Int) -> Range<Int>? {
        var p = from
        while p < to, let tag = number(b, &p, to) {
            switch tag & 7 {
            case 0: if number(b, &p, to) == nil { return nil }
            case 1: p += 8
            case 5: p += 4
            case 2:
                guard let long = number(b, &p, to), long <= UInt64(to - p) else { return nil }
                if tag >> 3 == n { return p ..< p + Int(long) }
                p += Int(long)
            default: return nil
            }
        }
        return nil
    }

    /// DJI, the first note of every picture: the camera's clock in seconds (3.1.2), and the number of the picture (3.1.1).  The
    /// clock starts when the camera is switched on, the number with every recording.
    static func clock(_ b: [UInt8], _ from: Int, _ to: Int) -> (seconds: Double, number: Double)? {
        guard let a = part(b, 3, from, to), let f = part(b, 1, a.lowerBound, a.upperBound) else { return nil }
        var p = f.lowerBound, micro: UInt64?, count: UInt64 = 0
        while p < f.upperBound, let tag = number(b, &p, f.upperBound), tag & 7 == 0, let v = number(b, &p, f.upperBound) {
            if tag >> 3 == 1 { count = v } else if tag >> 3 == 2 { micro = v }
        }
        guard let micro, micro < 1 << 53, count < 1 << 53 else { return nil }
        return (Double(micro) / 1e6, Double(count))
    }

    struct Field { var number: Int; var value: UInt64 = 0; var bytes: [UInt8]? }

    static func fields(_ b: [UInt8]) -> [Field] {
        var out: [Field] = []
        var p = 0
        while p < b.count, let tag = number(b, &p, b.count) {
            var f = Field(number: Int(truncatingIfNeeded: tag >> 3))
            switch tag & 7 {
            case 0: guard let v = number(b, &p, b.count) else { return out }; f.value = v
            case 1: guard p + 8 <= b.count else { return out }; f.value = ml64(b, p); p += 8
            case 5: guard p + 4 <= b.count else { return out }; f.value = UInt64(ml32(b, p)); p += 4
            case 2:
                guard let n = number(b, &p, b.count), n <= UInt64(b.count - p) else { return out }
                f.bytes = Array(b[p ..< p + Int(n)])
                p += Int(n)
            default: return out
            }
            out.append(f)
        }
        return out
    }

    /// the value at the end of a way of field numbers
    static func field(_ b: [UInt8], _ way: Int...) -> Field? {
        var b = b
        for (i, n) in way.enumerated() {
            guard let f = fields(b).first(where: { $0.number == n }) else { return nil }
            if i == way.count - 1 { return f }
            guard let next = f.bytes else { return nil }
            b = next
        }
        return nil
    }
}

// MARK: - what the first bytes say

/// What a recording says about itself at the very start of its data - also when its index is lost.
public struct ClipHead: Codable, Equatable {
    /// prores: an iPhone's (or another Apple recorder's)
    public enum Kind: String, Codable { case dji, prores }
    public var kind: Kind
    /// "DJI Osmo Pocket 3"
    public var camera: String?
    public var width: Int
    public var height: Int
    /// pictures per second
    public var rate: Double?
    /// bits per colour
    public var bits: Int?
    /// H.265 (HEVC) or H.264
    public var hevc: Bool?
    /// the model as the notes name it
    var model: String?
    /// ProRes: how long the description in front of every picture is, and the numbers of its colour settings
    var header: Int?
    var colours: [UInt8]?
    /// DJI: so many degrees the picture has to be turned because of how the camera was held; nil: not known
    var turn: Int?

    public enum Fit: String, Codable {
        case same
        /// not the same settings, but the new index can be made all the same
        case close
        case otherSize, otherRate, otherCodec, otherBits, otherColours, otherCamera, otherKind
        public var works: Bool { self == .same || self == .close }
    }

    /// How well an intact recording serves as the reference for this one.
    public func fit(_ reference: ClipHead) -> Fit {
        if kind != reference.kind { return .otherKind }
        if kind == .dji {
            if let a = model, let b = reference.model, a != b { return .otherCamera }
            if width != reference.width || height != reference.height { return .otherSize }
            if hevc != reference.hevc { return .otherCodec }
            if let a = rate, let b = reference.rate, abs(a - b) > 0.02 { return .otherRate }
            // the decoder's description is only in the index: H.264 has another one for 10 bits than for 8, H.265 the same
            if hevc == false, let a = bits, let b = reference.bits, a != b { return .otherBits }
            return bits == reference.bits && turn == reference.turn ? .same : .close
        }
        if width != reference.width || height != reference.height { return .otherSize }
        if header != reference.header { return .otherKind }
        if let a = colours, let b = reference.colours, a != b { return .otherColours }
        // the rate is in every single picture: another one does not matter
        return rate == reference.rate ? .same : .close
    }

    public static func of(_ path: String) throws -> ClipHead? {
        let f = try MediaFile(path: resolvedPath(path))
        guard let place = try DataPlace(f) else { return nil }
        return try of(f, place)
    }

    static func of(_ f: MediaFile, _ place: DataPlace) throws -> ClipHead? {
        let b = try f.read(place.start, 16384)
        if let h = dji(b) { return h }
        guard try isFromApple(f), let p = try firstProRes(f, place)?.picture else { return nil }
        return ClipHead(kind: .prores, width: p.width, height: p.height, rate: p.rate.map { Double($0.scale) / Double($0.time) }, header: p.header, colours: p.colours)
    }

    /// Files that iPhones and Macs record start like this; others that write QuickTime note a version behind the first name.
    static func isFromApple(_ f: MediaFile) throws -> Bool {
        let b = try f.read(0, 20)
        return mb32(b, 0) == 20 && BoxType(mb32(b, 4)) == "ftyp" && BoxType(mb32(b, 8)) == "qt  " && mb32(b, 12) == 0 && BoxType(mb32(b, 16)) == "qt  "
    }

    private static func dji(_ b: [UInt8]) -> ClipHead? {
        var p = 0
        var parts: [Int: [UInt8]] = [:]
        for _ in 0 ..< 8 where p < b.count {
            let tag = b[p]
            p += 1
            guard tag & 0x87 == 2, let n = Notes.number(b, &p, b.count), n <= UInt64(b.count - p) else { break }
            let number = Int(tag >> 3)
            if parts[number] == nil { parts[number] = Array(b[p ..< p + Int(n)]) }
            p += Int(n)
            if number == 3 { break }
        }
        guard let who = parts[1], let name = Notes.field(who, 1, 1)?.bytes, name.starts(with: Array("dvtm".utf8)),
              let stream = parts[2], let s = Notes.field(stream, 3)?.bytes else { return nil }
        let w = Int(clamping: Notes.field(s, 1)?.value ?? 0), h = Int(clamping: Notes.field(s, 2)?.value ?? 0)
        guard (16 ... 32768).contains(w), (16 ... 32768).contains(h) else { return nil }
        var head = ClipHead(kind: .dji, width: w, height: h)
        if let r = Notes.field(s, 3) {
            let v = Double(Float(bitPattern: UInt32(truncatingIfNeeded: r.value)))
            if v.isFinite, v > 0, v < 2000 { head.rate = (v * 1000).rounded() / 1000 }
        }
        head.bits = (Notes.field(s, 5)?.value).map { Int(clamping: $0) }
        head.hevc = (Notes.field(s, 8)?.value ?? 0) == 1
        head.model = String(decoding: name, as: UTF8.self)
        // how it was held (other models do not say it, or with numbers that are not known here: then it is as in the reference)
        switch head.model {
        case "dvtm_PP-101.proto": if let n = Notes.field(stream, 5) { head.turn = [0: 0, 1: 180, 5: 270][n.bytes.flatMap { Notes.field($0, 1)?.value } ?? 0] }
        case "dvtm_ac103.proto": head.turn = [1: 0, 3: 180][Notes.field(who, 9, 1)?.value ?? 1]
        default: break
        }
        if let c = Notes.field(who, 1, 10)?.bytes, !c.isEmpty, c.count < 64, c.allSatisfy({ $0 >= 0x20 && $0 < 0x7F }) {
            head.camera = spaced(String(decoding: c, as: UTF8.self))
        }
        return head
    }

    /// "DJI OsmoPocket3" -> "DJI Osmo Pocket 3"
    static func spaced(_ s: String) -> String {
        let c = Array(s)
        var out = ""
        for i in c.indices {
            if i > 0, c[i] != " ", c[i - 1] != " " {
                let wordStarts = c[i].isUppercase && i + 1 < c.count && c[i + 1].isLowercase
                if (c[i].isUppercase && c[i - 1].isLowercase) || (c[i].isNumber && c[i - 1].isLowercase) || (c[i - 1].isNumber && wordStarts) { out.append(" ") }
            }
            out.append(c[i])
        }
        return out
    }

    /// The first ProRes picture: at the start of the data, or at a border in the first megabyte.
    static func firstProRes(_ f: MediaFile, _ place: DataPlace) throws -> (at: UInt64, picture: ProResHead)? {
        try firstProRes(f, from: place.start, within: 1 << 20)
    }
    static func firstProRes(_ f: MediaFile, from start: UInt64, within: UInt64) throws -> (at: UInt64, picture: ProResHead)? {
        guard start < f.size else { return nil }
        let r = WindowReader(f, end: f.size, window: 1 << 20)
        if let p = ProResHead(try r.bytes(start, ProResHead.length), 0) { return (start, p) }
        var at = (start + 4095) & ~4095
        while at < start + within, at < f.size {
            if let p = ProResHead(try r.bytes(at, ProResHead.length), 0) { return (at, p) }
            at += 4096
        }
        return nil
    }
}

/// The description in front of every ProRes picture.
struct ProResHead: Equatable {
    var bytes: Int
    var header: Int
    var width: Int
    var height: Int
    var rateCode: Int
    /// as in the box 'colr': primaries, curve, matrix
    var colours: [UInt8]
    /// so many bytes of a picture are looked at
    static let length = 25

    init?(_ b: [UInt8], _ i: Int) {
        guard i + Self.length <= b.count, mb32(b, i + 4) == 0x6963_7066 else { return nil }   // 'icpf'
        bytes = Int(mb32(b, i))
        header = Int(mb16(b, i + 8))
        width = Int(mb16(b, i + 16))
        height = Int(mb16(b, i + 18))
        rateCode = Int(b[i + 21] & 15)
        colours = Array(b[i + 22 ..< i + 25])
        guard bytes > 8 + header, (20 ... 4096).contains(header), width > 0, height > 0 else { return nil }
    }

    func fits(_ o: ProResHead) -> Bool { header == o.header && width == o.width && height == o.height }

    /// Is this one picture from its first to its last byte?  A table in it says how long each of its many slices is, and every slice
    /// starts with the lengths of its own parts: both agree only if nothing in between has been written over.
    /// (696 real pictures of 116 recordings passed; with a hole of 4 KB or more anywhere in them one did.)
    static func isWhole(_ b: [UInt8], _ i: Int, _ n: Int) -> Bool {
        guard n >= 36, i + n <= b.count, let head = ProResHead(b, i), head.bytes == n else { return false }
        guard (b[i + 20] >> 2) & 3 == 0 else { return true }                    // two fields: not looked at
        let least = b[i + 25] & 15 == 0 ? 6 : 8                                 // (with transparency there is one part more)
        let p = i + 8 + head.header, end = i + n
        guard p + 8 <= end, b[p] >> 3 >= 8 else { return false }
        let table = p + Int(b[p] >> 3), size = Int(mb32(b, p + 1)), slices = Int(mb16(b, p + 5))
        var q = table + 2 * slices
        guard slices > 0, size <= end - p, q - p <= size else { return false }
        let stop = p + size
        for k in 0 ..< slices {
            let long = Int(mb16(b, table + 2 * k))
            guard long >= least, q + long <= stop else { return false }
            let front = Int(b[q] >> 3)
            guard (least ... long).contains(front), (1 ... 224).contains(b[q + 1]), front + Int(mb16(b, q + 2)) + Int(mb16(b, q + 4)) <= long else { return false }
            q += long
        }
        return true
    }

    /// A quick look in place of `isWhole`, for every picture while they are being found: the head, the table of the slices, and the
    /// last slice only.  A picture whose end was overwritten by something else - a hole, or another recording that goes on in the
    /// middle of it - does not pass (the last slice then starts with bytes that are no lengths: 1 in 10,000 pass by chance).
    /// `read`: up to so many bytes of the picture, from this byte of it on.
    static func endsWhole(_ n: Int, _ read: (Int, Int) throws -> [UInt8]) rethrows -> Bool {
        let h = try read(0, 36)
        guard n >= 36, h.count == 36, let head = ProResHead(h, 0), head.bytes == n else { return false }
        guard (h[20] >> 2) & 3 == 0 else { return true }                        // two fields: not looked at
        let least = h[25] & 15 == 0 ? 6 : 8
        let p = 8 + head.header
        guard p + 8 <= n else { return false }
        let ph = try read(p, 8)
        guard ph.count == 8, ph[0] >> 3 >= 8 else { return false }
        let table = p + Int(ph[0] >> 3), size = Int(mb32(ph, 1)), slices = Int(mb16(ph, 5))
        var q = table + 2 * slices
        guard slices > 0, size <= n - p, q - p <= size else { return false }
        let t = try read(table, 2 * slices)
        guard t.count == 2 * slices else { return false }
        let stop = p + size
        var long = 0
        for k in 0 ..< slices {
            q += long
            long = Int(mb16(t, 2 * k))
            guard long >= least, q + long <= stop else { return false }
        }
        let s = try read(q, 6)
        guard s.count == 6 else { return false }
        let front = Int(s[0] >> 3)
        return (least ... long).contains(front) && (1 ... 224).contains(s[1]) && front + Int(mb16(s, 2)) + Int(mb16(s, 4)) <= long
    }

    /// units per second, and how many of them one picture lasts
    var rate: (scale: Int, time: Int)? {
        switch rateCode {
        case 1: return (24000, 1001)
        case 2: return (600, 25)
        case 3: return (600, 24)
        case 4: return (30000, 1001)
        case 5: return (600, 20)
        case 6: return (600, 12)
        case 7: return (60000, 1001)
        case 8: return (600, 10)
        case 9: return (600, 6)
        case 10: return (120000, 1001)
        case 11: return (600, 5)
        default: return nil
        }
    }
}

// MARK: - what a reference teaches

/// What an intact recording, or the spare index of the broken one, says about tracks and data.
struct RecordingProfile {
    enum Picture { case hevc, avc, prores }

    /// DJI
    struct Groups {
        /// how short and how long it can be; `strict`: it is in order down to the last byte
        struct Note { var track: Int; var tag: UInt8; var least: Int; var limit: Int; var strict: Bool }
        /// in front of every picture, in this order
        var notes: [Note] = []
        /// only in front of the first one: track and bytes
        var once: [(track: Int, bytes: Int)] = []
        /// the largest part of a picture that is believed, and how far the next group may be
        var largestPart = 0
        var farthest = 0
        /// how many parts every picture has, if it is always the same number
        var parts: Int?
        var sound: AACFrames?
        /// a piece of sound is written so many seconds after the picture of its moment
        var late = 0.0
        /// so many seconds the camera's clock goes on from one picture to the next
        var step: Double?

        /// the usual step of the clock, from the clocks of pictures in their order
        static func step(_ clocks: [Double]) -> Double? {
            let all = zip(clocks, clocks.dropFirst()).map { $1 - $0 }.filter { $0 > 0 }.sorted()
            return all.count < 4 ? nil : all[all.count / 2]
        }
    }

    /// iPhone ProRes
    struct Borders {
        /// everything starts at a multiple of this
        var step: UInt64 = 0
        var first: ProResHead
        /// the smallest and the largest picture that is believed, and the smallest one of the reference
        var smallest = 0
        var largest = 0
        var least = 0
        /// the sound tracks in the order of the file, with the bytes of one moment of all channels
        var sounds: [(track: Int, bytes: Int)] = []
        /// the sound is whole numbers with the high byte last: it can be told from the data of pictures
        var plain = false
        /// the same for each of `sounds`
        var plains: [Bool] = []
        /// the number of moments in one piece is a multiple of this (1: not known), and their largest number
        var grid = 1
        var most = 0
        /// other notes may lie between sound and picture
        var others = false
        /// so many moments more than the pictures before them are written with a piece of sound
        var ahead = 0.0
        /// the most room that other notes take between two pictures
        var notes: UInt64 = 0
    }
    enum Layout { case groups(Groups), borders(Borders) }

    var index: MovieIndex
    var video: Int
    var sound: Int?
    var picture: Picture
    /// how long a picture lasts, in the units of its track
    var time: Int
    var layout: Layout

    private struct Piece { var offset: UInt64; var track: Int; var first: Int; var count: Int; var bytes: UInt64 }

    /// f: the file the index describes; `index` nil: its own.
    init(_ f: MediaFile, index given: MovieIndex? = nil) throws {
        guard let index = try given ?? MovieIndex.of(f) else { throw RebuildError(.reference, "这段参照视频自己也没有索引，教不了什么：换一段能正常播放的。") }
        self.index = index
        let tracks = index.tracks
        guard let v = tracks.firstIndex(where: { $0.handler == "vide" && $0.samples.count > 0 }) else { throw RebuildError(.reference, "参照视频里没有画面。") }
        video = v
        let vt = tracks[v]
        switch vt.codec {
        case "hvc1", "hev1": picture = .hevc
        case "avc1", "avc3": picture = .avc
        case "apch", "apcn", "apcs", "apco", "ap4h", "ap4x": picture = .prores
        default: throw RebuildError(.layout, "这种画面编码（\(vt.codec)）不会用这个办法修。")
        }
        guard vt.samples.delays.isEmpty else { throw RebuildError(.layout, "这种视频的画面不是按播放顺序存的，这个办法修不了。") }
        time = vt.usualDuration
        guard (0.0004 ... 1.1).contains(vt.seconds(time)) else { throw RebuildError(.reference, "参照视频的索引里，每帧多长不对：换一段能正常播放的。") }
        let sounds = tracks.indices.filter { tracks[$0].handler == "soun" && tracks[$0].samples.count > 0 }
        sound = sounds.first

        // the first pieces of the file, in their order
        let count = vt.samples.count
        let upTo = vt.samples.chunks.count > 700 ? vt.samples.chunks[700].offset : UInt64.max
        var pieces: [Piece] = []
        for (t, track) in tracks.enumerated() {
            track.samples.eachChunk { c, first, bytes in
                if c.offset < upTo { pieces.append(Piece(offset: c.offset, track: t, first: first, count: c.count, bytes: bytes)) }
            }
        }
        pieces.sort { ($0.offset, $0.track) < ($1.offset, $1.track) }

        let perPicture = tracks.indices.filter { t in
            let s = tracks[t].samples
            return t != v && !sounds.contains(t) && tracks[t].handler != "tmcd" && s.count > 1 && abs(s.count - count) <= 2 && s.chunks.count == s.count
        }
        if !perPicture.isEmpty, picture != .prores {
            layout = .groups(try Self.groups(f, tracks, v, sounds, perPicture, pieces, time, picture))
        } else if picture == .prores, sounds.allSatisfy({ MediaFormats.pcmCodecs.contains(tracks[$0].codec.description) }) {
            layout = .borders(try Self.borders(f, tracks, v, sounds, pieces, time))
        } else {
            throw RebuildError(.layout, "这种相机的视频不是这样排的，这个办法修不了。")
        }
    }

    private static func gcd(_ a: Int, _ b: Int) -> Int { b == 0 ? a : gcd(b, a % b) }
    private static func median(_ v: [Double]) -> Double { v.isEmpty ? 0 : v.sorted()[v.count / 2] }

    private static func groups(_ f: MediaFile, _ tracks: [MovieTrack], _ v: Int, _ sounds: [Int], _ perPicture: [Int], _ pieces: [Piece],
                               _ time: Int, _ picture: Picture) throws -> Groups {
        let other = RebuildError(.reference, "参照视频不是相机直接录出来的样子（剪过或转过？）：换一段原片。")
        var g = Groups()
        // what lies in front of each picture
        var order: [[Int]: Int] = [:]
        var firstOnes: [Int] = []
        var run: [Int] = []
        var pictures = 0
        for p in pieces {
            if p.track == v {
                guard p.count == 1 else { throw other }
                if pictures == 0 { firstOnes = run } else { order[run, default: 0] += 1 }
                pictures += 1
                run = []
            } else if sounds.contains(p.track) {
                guard run.isEmpty else { throw other }                   // sound comes right behind a picture
            } else {
                run.append(p.track)
            }
        }
        guard pictures >= 2, let usual = order.max(by: { $0.value < $1.value }), Set(usual.key) == Set(perPicture), usual.key.count == perPicture.count,
              Double(usual.value) >= 0.98 * Double(order.values.reduce(0, +)) else { throw other }
        for t in firstOnes where !usual.key.contains(t) {
            let s = tracks[t].samples
            guard s.count == 1, let c = pieces.first(where: { $0.track == t }), c.bytes > 0, c.bytes < 1 << 20 else { throw other }
            g.once.append((t, Int(c.bytes)))
        }

        let vs = tracks[v].samples
        let largest = vs.sizes.max().map(Int.init) ?? vs.frameBytes
        g.largestPart = max(8 << 20, min(4 * largest, 1 << 30))
        g.farthest = 64 << 10
        if let a = sounds.first {
            guard sounds.count == 1, tracks[a].codec == "mp4a", let sound = AudioConfig.of(tracks[a].entry).flatMap(AACFrames.init),
                  (0.001 ... 0.3).contains(tracks[a].seconds(tracks[a].usualDuration)) else {
                throw RebuildError(.layout, "这种声音格式不会用这个办法修。")
            }
            g.sound = sound
            var most: UInt64 = 0
            tracks[a].samples.eachChunk { _, _, n in most = max(most, n) }
            g.farthest = max(g.farthest, 3 * Int(min(most, 16 << 20)))
            g.late = late(pieces, v, a, Double(time) / Double(tracks[v].timescale), tracks[a].seconds(tracks[a].usualDuration))
        }

        // the notes say how long they are
        let r = WindowReader(f, end: f.size, window: 1 << 20)
        for t in usual.key {
            var seen: [(at: UInt64, bytes: Int)] = []
            var longest: UInt64 = 0, shortest = UInt64.max
            tracks[t].samples.eachChunk { c, i, n in
                longest = max(longest, n)
                shortest = min(shortest, n)
                if i < 120 { seen.append((c.offset, Int(clamping: n))) }
            }
            var tags: [UInt8: Int] = [:]
            for s in seen.dropFirst() { if let i = try r.at(s.at, 1) { tags[r.buf[i], default: 0] += 1 } }
            guard let tag = tags.max(by: { $0.value < $1.value })?.key, longest < 1 << 28 else { throw other }
            var note = Groups.Note(track: t, tag: tag, least: Int(clamping: shortest) / 2, limit: 2 * Int(longest) + 4096, strict: true)
            var good = 0
            for (i, s) in seen.enumerated() {
                let fits = try length(r, note, at: s.at, strict: false) == s.bytes
                if fits { good += 1 } else if i == 0 { throw other }
                if try note.strict && length(r, note, at: s.at, strict: true) != s.bytes { note.strict = false }
            }
            guard Double(good) >= 0.99 * Double(seen.count) else { throw other }
            g.notes.append(note)
            if g.notes.count == 1 {
                g.step = Groups.step(try seen.compactMap { s in try r.at(s.at, s.bytes).flatMap { Notes.clock(r.buf, $0, $0 + s.bytes)?.seconds } })
            }
        }

        // how many parts a picture has
        var parts: Set<Int> = []
        for p in pieces.filter({ $0.track == v }).prefix(40) {
            var n = 0
            var at = p.offset
            while at &+ 6 <= p.offset &+ p.bytes, let i = try r.at(at, 6) {
                if picture == .hevc ? (r.buf[i + 4] >> 1) & 63 < 32 : [1, 5].contains(r.buf[i + 4] & 31) { n += 1 }
                at += 4 + UInt64(mb32(r.buf, i))
            }
            parts.insert(n)
        }
        g.parts = parts.count == 1 ? parts.first : nil
        return g
    }

    /// How long after its picture a piece of sound is written: the pictures before it, less the sound before it.  The middle
    /// of many pieces, because single ones come a little sooner or later.
    private static func late(_ pieces: [Piece], _ v: Int, _ a: Int, _ picture: Double, _ sound: Double) -> Double {
        var pictures = 0, sounds = 0
        var seen: [Double] = []
        for p in pieces {
            if p.track == v { pictures += p.count }
            if p.track == a { seen.append(Double(pictures) * picture - Double(sounds) * sound); sounds += p.count }
        }
        return median(seen)
    }

    /// The length of the note at `at`: fields with their length in front, up to the one with the note's own tag.  (The first
    /// note of a file has others before that one.)  nil: there is no such note.
    static func length(_ r: WindowReader, _ n: Groups.Note, at: UInt64, strict: Bool) throws -> Int? {
        var p = at
        for _ in 0 ..< 16 {
            let h = try r.bytes(p, 11)
            guard h.count >= 2, h[0] & 0x87 == 2, h[0] >> 3 != 0 else { return nil }
            var k = 1
            guard let long = Notes.number(h, &k, h.count), long <= UInt64(n.limit) else { return nil }
            let to = p + UInt64(k) + long
            guard to <= r.end, to - at <= UInt64(n.limit) else { return nil }
            if strict {
                guard let i = try r.at(p, k + Int(long)), Notes.isMessage(r.buf, i + k, i + k + Int(long)) else { return nil }
            }
            p = to
            if h[0] == n.tag { return Int(p - at) >= n.least ? Int(p - at) : nil }
        }
        return nil
    }

    private static func borders(_ f: MediaFile, _ tracks: [MovieTrack], _ v: Int, _ sounds: [Int], _ pieces: [Piece], _ time: Int) throws -> Borders {
        let other = RebuildError(.reference, "参照视频不是手机直接录出来的样子（剪过或转过？）：换一段原片。")
        guard let start = pieces.first(where: { $0.track == v }) else { throw other }
        var step = 0
        for p in pieces { step = gcd(step, Int(clamping: p.offset)) }
        guard step & -step >= 4096 else { throw RebuildError(.layout, "这种视频不是这样排的，这个办法修不了。") }
        guard let head = ProResHead(try f.read(start.offset, ProResHead.length), 0) else { throw other }
        // (the power of two in it: a short clip may have a common multiple beyond the real step only by chance)
        var b = Borders(step: UInt64(min(step & -step, 1 << 20)), first: head)
        let vs = tracks[v].samples
        b.least = Int(vs.sizes.min() ?? UInt32(clamping: vs.frameBytes))
        b.smallest = b.least / 256                          // (a black picture takes 1/50 of a bright one)
        b.largest = min(Int(vs.sizes.max() ?? UInt32(clamping: vs.frameBytes)) * 3, 1 << 30)
        b.others = tracks.indices.contains { t in t != v && !sounds.contains(t) && tracks[t].samples.count > 1 }
        let inOrder = sounds.sorted { (tracks[$0].samples.chunks.first?.offset ?? 0) < (tracks[$1].samples.chunks.first?.offset ?? 0) }
        b.sounds = inOrder.map { ($0, tracks[$0].samples.frameBytes) }
        if let a = inOrder.first {
            guard b.sounds.allSatisfy({ s in
                let t = tracks[s.track]
                return s.bytes > 0 && s.bytes <= 1024 && t.samples.sizesAgree && (1000 ... 1_000_000).contains(t.timescale)
            }) else { throw other }
            let counts = tracks[a].samples.chunks.map(\.count)
            guard inOrder.allSatisfy({ tracks[$0].samples.chunks.map(\.count) == counts }) else { throw other }
            // the first and the last piece may have any length
            let usual = counts.count > 2 ? Array(counts[1 ..< counts.count - 1]) : counts
            let grid = usual.reduce(0, gcd)
            b.grid = grid >= 64 ? grid : 1
            b.most = counts.max() ?? 0
            func isPlain(_ e: [UInt8]) -> Bool { e.count >= 64 && mb32(e, 4) == BoxType("lpcm").code && mb16(e, 16) == 2 && mb32(e, 60) & 3 == 0 }
            b.plain = isPlain(tracks[a].entry)
            b.plains = b.sounds.map { isPlain(tracks[$0.track].entry) }
            let perPicture = Double(time) / Double(tracks[v].timescale) * Double(tracks[a].timescale)
            var pictures = 0, written = 0
            var seen: [Double] = []
            for p in pieces {
                if p.track == v { pictures += p.count }
                if p.track == a { written += p.count; seen.append(Double(written) - Double(pictures) * perPicture) }
            }
            b.ahead = median(seen)
        }
        var notes: UInt64 = 0
        for p in pieces {
            if p.track == v { b.notes = max(b.notes, notes); notes = 0 } else if !sounds.contains(p.track) { notes += (p.bytes + b.step - 1) / b.step * b.step }
        }
        return b
    }
}

/// The description of AAC sound inside a sample description ('esds').
enum AudioConfig {
    static func of(_ entry: [UInt8]) -> [UInt8]? {
        guard let i = (0 ..< max(0, entry.count - 8)).first(where: { mb32(entry, $0) == 0x6573_6473 }) else { return nil }     // 'esds'
        var p = i + 8
        func open(_ tag: UInt8) -> Int? {
            guard p < entry.count, entry[p] == tag else { return nil }
            p += 1
            var n = 0
            for _ in 0 ..< 4 {
                guard p < entry.count else { return nil }
                let c = entry[p]
                p += 1
                n = n << 7 | Int(c & 0x7F)
                if c & 0x80 == 0 { break }
            }
            return n
        }
        guard open(3) != nil, p + 3 <= entry.count else { return nil }
        let flags = entry[p + 2]
        p += 3
        if flags & 0x80 != 0 { p += 2 }
        if flags & 0x40 != 0 { p += 1 + Int(p < entry.count ? entry[p] : 0) }
        if flags & 0x20 != 0 { p += 2 }
        guard open(4) != nil else { return nil }
        p += 13
        guard let n = open(5), n > 0, p + n <= entry.count else { return nil }
        return Array(entry[p ..< p + n])
    }
}
