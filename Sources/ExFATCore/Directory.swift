import Foundation
import Darwin

/// One file or folder entry set (0x85 File + 0xC0 Stream Extension + 0xC1 File Name entries).
public struct DirEntry {
    public var name: String
    public var nameOK: Bool           // as it stands on the disk: is it a name that a file can have?
    public var nameHash: UInt16       // of the name in upper case, by whoever wrote it
    public var attributes: UInt16
    public var firstCluster: UInt32
    public var dataLength: UInt64
    public var validDataLength: UInt64
    public var noFatChain: Bool
    public var created: Double        // seconds since 1970 (0 = unknown)
    public var modified: Double
    public var dateBits: UInt64       // the same as it stands there: without a time zone in it, the other depends on that of this Mac
    public var slot: Int              // index of the 0x85 entry in the directory data
    public var secondaryCount: Int
    public var checksumOK: Bool

    public var isDirectory: Bool { attributes & 0x10 != 0 }
    public var slotsUsed: Int { secondaryCount + 1 }
    public var isWhole: Bool { checksumOK && nameOK }
}

/// What the slots of a folder hold.
public struct DirScan {
    public var entries: [DirEntry] = []
    /// The checksum is wrong (but all else fits), or the name: the Mac does not show it, the file can be found all the same.
    public var damaged: [DirEntry] = []
    /// Behind the slot that says "the folder ends here": nobody shows them.  Files that were lost, or rubbish from long ago.
    public var behindEnd: [DirEntry] = []
    /// Of files and folders that were deleted: whole, but for the "in use" bits.
    public var deleted: [DirEntry] = []
    /// Places before the end marker with something that is in use, but not to be understood: a file or folder is (or was) recorded there.
    public var broken = 0
    /// The number of slots before the end marker.
    public var end = 0
}

/// What macOS shows for a folder, judged from the bytes it actually reads for it.
public enum MacListing: String, Codable {
    case empty          // first slot is 0x00: the folder looks empty
    case entries        // valid entries are there: the folder opens and shows them
    case unreadable     // anything else (usually file data): Finder reports error -50 / "Invalid argument"
}

public enum DirectoryParser {
    public static func setChecksum<C: Collection>(_ b: C) -> UInt16 where C.Element == UInt8 {
        var cs: UInt16 = 0
        var i = 0
        for x in b {
            if i != 2 && i != 3 { cs = ((cs << 15) | (cs >> 1)) &+ UInt16(x) }
            i += 1
        }
        return cs
    }

    /// exFAT 32-bit timestamp + 10 ms increment + UTC offset byte -> seconds since 1970.
    public static func timestamp(_ ts: UInt32, _ tenMs: UInt8, _ tz: UInt8) -> Double {
        let sec = Int32(ts & 0x1F) * 2, mi = Int32((ts >> 5) & 0x3F), hr = Int32((ts >> 11) & 0x1F)
        let day = Int32((ts >> 16) & 0x1F), mon = Int32((ts >> 21) & 0x0F), yr = Int32((ts >> 25) & 0x7F) + 1980
        guard (1 ... 12).contains(mon), (1 ... 31).contains(day), hr < 24, mi < 60, sec < 60 else { return 0 }
        var t = tm()
        t.tm_year = yr - 1900; t.tm_mon = mon - 1; t.tm_mday = day
        t.tm_hour = hr; t.tm_min = mi; t.tm_sec = sec; t.tm_isdst = -1
        var base: Double
        if tz & 0x80 != 0 {
            var off = Int(tz & 0x7F)
            if off >= 0x40 { off -= 0x80 }
            base = Double(timegm(&t)) - Double(off * 15 * 60)
        } else {
            base = Double(mktime(&t))          // written without a zone: the writer's local time, read as ours
        }
        return base + Double(min(tenMs, 199)) / 100.0
    }

    /// The entry set that begins in slot `i`; also one that was deleted: then the "in use" bits of its slots were cleared, no more.
    static func parseSet(_ d: [UInt8], _ i: Int) -> DirEntry? {
        let n = d.count / 32
        let o = i * 32
        let sc = Int(d[o + 1]), deleted = d[o] < 0x80
        guard sc >= 2, sc <= 18, i + sc < n, d[o + 32] == 0xC0 || (deleted && d[o + 32] == 0x40) else { return nil }
        if deleted {
            var b = Array(d[o ..< o + 32 * (sc + 1)])
            for k in 0 ... sc { b[32 * k] |= 0x80 }
            guard var e = parseSet(b, 0), e.checksumOK else { return nil }
            e.slot = i
            return e
        }
        let stored = le16(d, o + 2)
        let ok = setChecksum(d[o ..< o + 32 * (sc + 1)]) == stored
        let s = o + 32
        let nameLen = Int(d[s + 3])
        var units: [UInt16] = []
        units.reserveCapacity(sc * 15)
        for k in 2 ... sc {
            let e = o + 32 * k
            if d[e] == 0xC1 {
                var j = 2
                while j < 32 { units.append(le16(d, e + j)); j += 2 }
            }
        }
        // no name has a NUL or a "/" in it; whatever else the entry says, the file gets one that can be used
        let raw = units.prefix(nameLen).prefix { $0 != 0 }
        var name = String(decoding: raw, as: UTF16.self)
        let nameOK = !raw.isEmpty && !raw.contains(0x2F) && name != "." && name != ".." && (raw.count == nameLen || !ok)
        if !nameOK { name = "（名字坏了）" + name.replacingOccurrences(of: "/", with: ":") }
        return DirEntry(
            name: name, nameOK: nameOK, nameHash: le16(d, s + 4),
            attributes: le16(d, o + 4),
            firstCluster: le32(d, s + 20),
            dataLength: le64(d, s + 24),
            validDataLength: le64(d, s + 8),
            noFatChain: d[s + 1] & 2 != 0,
            created: timestamp(le32(d, o + 8), d[o + 20], d[o + 22]),
            modified: timestamp(le32(d, o + 12), d[o + 21], d[o + 23]),
            dateBits: UInt64(le32(d, o + 12)) << 16 | UInt64(d[o + 21]) << 8 | UInt64(d[o + 23]),
            slot: i, secondaryCount: sc, checksumOK: ok)
    }

    /// Apart from the checksum, does the set look like one?  Then only a few bytes of it changed.
    private static func isPlausible(_ d: [UInt8], _ e: DirEntry) -> Bool {
        let s = (e.slot + 1) * 32, names = (Int(d[s + 3]) + 14) / 15
        return e.nameOK && names < e.secondaryCount
            && (1 ..< e.secondaryCount).allSatisfy { $0 <= names ? d[s + 32 * $0] == 0xC1 : d[s + 32 * $0] >= 0xC0 }
            && !e.name.unicodeScalars.contains { $0.value < 0x20 || $0.value == 0xFFFD }
    }

    /// Goes through all slots of a folder.  `everywhere`: a folder beyond 16 TiB, where the Mac's driver may have written entries
    /// anywhere, among anything: there every whole set counts, also behind the end marker.
    /// `fits`: can the first cluster and the size of a damaged entry be right?
    public static func scan(_ d: [UInt8], everywhere: Bool = false, fits: (DirEntry) -> Bool = { _ in false }) -> DirScan {
        /// What stands before a slot: can it explain a slot that belongs to a set, but has none?
        enum Before { case nothing, set, free, junk }        // a set: names left over from a longer name; a deleted one: all of it
        let n = d.count / 32
        var r = DirScan(), i = 0, before = Before.nothing
        r.end = n
        func junk(_ explained: Bool) {                       // counted once, not for each of its slots
            if !explained && before != .junk { r.broken += 1 }
            before = .junk
        }
        while i < n {
            let t = d[i * 32], isOver = r.end < n, counts = everywhere || !isOver
            i += 1
            switch t {
            case 0x00:
                if !isOver { r.end = i - 1 }
            case 0x85:
                let e = parseSet(d, i - 1)
                if let e = e, e.checksumOK || (counts && isPlausible(d, e) && fits(e)) {
                    if !counts { r.behindEnd.append(e) } else if e.isWhole { r.entries.append(e) } else { r.damaged.append(e) }
                    i += e.secondaryCount
                    before = .set
                } else {
                    before = .nothing
                    junk(isOver)
                }
            case 0x05:
                if let e = parseSet(d, i - 1) { r.deleted.append(e); i += e.secondaryCount }
                before = .free
            case 0x81 ... 0x83, 0xA0 ... 0xBF, 0x7F:          // the volume's own; to be skipped, says the specification; could not be read
                before = .free
            case 0xC0 ... 0xFE:
                if before != .free && (before != .set || t == 0xC0) { junk(isOver) }
            case 0x80...: junk(isOver)
            case 0x40, 0x41: break                           // a free slot of a set
            default: before = .nothing
            }
        }
        return r
    }

    public static func macListing(_ d: [UInt8]) -> (MacListing, [DirEntry]) {
        let r = scan(d)
        if !r.entries.isEmpty { return (.entries, r.entries) }
        // nothing valid before the end marker: only "free" slots (type < 0x80) means an empty-looking folder
        return ((0 ..< r.end).allSatisfy { d[$0 * 32] < 0x80 } ? .empty : .unreadable, [])
    }

    /// The byte range (from the first to the end of the last entry set) that entries occupy in a cluster.
    public static func entrySpan(_ ents: [DirEntry]) -> (start: Int, length: Int)? {
        guard let a = ents.map({ $0.slot }).min(), let b = ents.map({ $0.slot + $0.slotsUsed }).max() else { return nil }
        return (a * 32, (b - a) * 32)
    }
}
