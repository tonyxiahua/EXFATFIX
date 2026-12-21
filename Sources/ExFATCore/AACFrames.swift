import Foundation

// Where does one piece of AAC sound end and the next one begin?
//
// MP4 files hold AAC frames without any length in front: the lengths are only in the index.  When the index is lost, the
// end of a frame is found by reading it to its end mark, code word by code word.  Nothing is decoded: only as much is
// looked at as is needed to know how long everything is (ISO/IEC 14496-3, 4.4.2).  AAC-LC, which cameras and phones use.
// A frame that breaks one of the format's own rules counts as "no frame here".

final class AACFrames {
    /// The sound format as the sample description has it (AudioSpecificConfig).
    let rateIndex: Int
    let channels: Int
    /// the order of the parts of every frame: 0 one channel, 1 a pair, 3 the low one; empty: any
    private let layout: [Int]

    private let longBands: [Int]
    private let shortBands: [Int]
    private var bits = Bits()
    // the channel that is being read
    private var short = false
    private var bandCount = 0
    private var groups = [Int](repeating: 0, count: 8)
    private var groupCount = 0
    private var sections = [(book: Int, group: Int, from: Int, to: Int)]()

    init?(config: [UInt8]) {
        let found: (Int, Int)? = config.withUnsafeBufferPointer { p in
            var b = Bits()
            b.start(p, 0, p.count)
            func object() -> Int { let t = b.read(5); return t == 31 ? 32 + b.read(6) : t }
            func rate() -> Int { let i = b.read(4); if i == 15 { b.skip(24) }; return i }
            var type = object()
            let index = rate(), channels = b.read(4)
            if type == 5 || type == 29 { _ = rate(); type = object() }     // AAC-LC with an extension for the highs
            let short = b.read(1)                                          // frames of 960 values
            return type == 2 && index < 13 && short == 0 && !b.over ? (index, channels) : nil
        }
        guard let (index, count) = found else { return nil }
        let layouts = [[], [0], [1], [0, 1], [0, 1, 0], [0, 1, 1], [0, 1, 1, 3], [0, 1, 1, 1, 3]]
        guard count < layouts.count else { return nil }
        rateIndex = index
        channels = count == 7 ? 8 : count
        layout = layouts[count]
        longBands = AACCodes.longBands[[0, 0, 1, 2, 2, 3, 4, 4, 5, 5, 5, 6, 6][index]]
        shortBands = AACCodes.shortBands[[0, 0, 0, 1, 1, 1, 2, 2, 3, 3, 3, 4, 4][index]]
    }

    /// How many bytes the frame at `at` has; nil: there is none, or it goes on behind `end`.
    func length(_ b: UnsafeBufferPointer<UInt8>, at: Int, end: Int) -> Int? {
        guard at >= 0, at < end, end <= b.count else { return nil }
        bits.start(b, at, end)
        var part = 0
        while !bits.over {
            let kind = bits.read(3)
            switch kind {
            case 0, 1, 3:
                bits.skip(4)
                guard layout.isEmpty ? true : part < layout.count && layout[part] == kind else { return nil }
                part += 1
                guard kind == 1 ? pair() : channel(shared: false) else { return nil }
            case 4:                                         // other data
                bits.skip(4)
                let align = bits.read(1)
                var n = bits.read(8)
                if n == 255 { n += bits.read(8) }
                if align == 1 { bits.align() }
                bits.skip(8 * n)
            case 5:
                programme()
            case 6:                                         // filling, or the highs
                var n = bits.read(4)
                if n == 15 { n += bits.read(8) - 1 }
                bits.skip(8 * n)
            case 7:
                guard part > 0, layout.isEmpty || part == layout.count else { return nil }
                bits.align()
                return bits.over ? nil : bits.at / 8 - at
            default:                                        // 2: a coupling channel, which no camera writes
                return nil
            }
        }
        return nil
    }

    /// The lengths of the frames one behind the other from `at`; stops where there is no complete one.
    func lengths(_ b: UnsafeBufferPointer<UInt8>, at: Int, end: Int, limit: Int = .max) -> [Int] {
        var out: [Int] = []
        var p = at
        while p < end, out.count < limit, let n = length(b, at: p, end: end) { out.append(n); p += n }
        return out
    }

    /// The frames that make up the whole of `b`.  Zeros behind the last one belong to it: some cameras fill up.  nil: it is
    /// not AAC frames only.
    func split(_ b: ArraySlice<UInt8>) -> [Int]? {
        b.withUnsafeBufferPointer { p in
            var out = lengths(p, at: 0, end: p.count)
            let end = out.reduce(0, +)
            guard !out.isEmpty else { return nil }
            if end < p.count {
                guard p[end...].allSatisfy({ $0 == 0 }) else { return nil }
                out[out.count - 1] += p.count - end
            }
            return out
        }
    }

    /// A frame in which nothing is heard.
    func silence() -> [UInt8] {
        var b: [UInt8] = []
        var bits = 0
        func put(_ v: Int, _ n: Int) {
            for k in stride(from: n - 1, through: 0, by: -1) {
                if bits % 8 == 0 { b.append(0) }
                if v >> k & 1 == 1 { b[b.count - 1] |= UInt8(0x80 >> (bits % 8)) }
                bits += 1
            }
        }
        for kind in layout.isEmpty ? [channels > 1 ? 1 : 0] : layout {
            put(kind, 3)
            put(0, 4)
            if kind == 1 { put(0, 1) }
            // no loudness, one long window, no bands, no pulses, no noise shaping, no gain control
            for _ in 0 ..< (kind == 1 ? 2 : 1) { put(0, 8); put(0, 11); put(0, 3) }
        }
        put(7, 3)
        return b
    }

    // MARK: the parts of a frame

    private func pair() -> Bool {
        let shared = bits.read(1) == 1
        if shared {
            guard window() else { return false }
            let mask = bits.read(2)
            if mask == 1 { bits.skip(groupCount * bandCount) }
            if mask == 3 { return false }
        }
        return channel(shared: shared) && channel(shared: shared)
    }

    /// how the time is cut up: one long stretch, or eight short ones in groups
    private func window() -> Bool {
        guard bits.read(1) == 0 else { return false }
        short = bits.read(2) == 2
        bits.skip(1)
        groups[0] = 1
        groupCount = 1
        if short {
            bandCount = bits.read(4)
            let g = bits.read(7)
            for i in 0 ..< 7 {
                if g >> (6 - i) & 1 == 1 { groups[groupCount - 1] += 1 } else { groups[groupCount] = 1; groupCount += 1 }
            }
            return bandCount < shortBands.count
        }
        bandCount = bits.read(6)
        // prediction is not part of AAC-LC
        return bits.read(1) == 0 && bandCount < longBands.count
    }

    private func channel(shared: Bool) -> Bool {
        let loudness = bits.read(8)
        if !shared, !window() { return false }
        guard sectionData(), scaleFactors(loudness) else { return false }
        if bits.read(1) == 1, !pulses() { return false }
        if bits.read(1) == 1, !noiseShaping() { return false }
        guard bits.read(1) == 0 else { return false }       // gain control is not part of AAC-LC
        return values()
    }

    /// which code book each band uses
    private func sectionData() -> Bool {
        sections.removeAll(keepingCapacity: true)
        let width = short ? 3 : 5
        let more = 1 << width - 1
        for g in 0 ..< groupCount {
            var k = 0
            while k < bandCount {
                let book = bits.read(4)
                guard book != 12 else { return false }
                var to = k
                while true {
                    let n = bits.read(width)
                    to += n
                    if n != more { break }
                    if bits.over { return false }
                }
                guard to <= bandCount, to > k else { return false }
                sections.append((book, g, k, to))
                k = to
            }
        }
        return !bits.over
    }

    private func scaleFactors(_ loudness: Int) -> Bool {
        var value = loudness
        var firstNoise = true
        for s in sections where s.book != 0 {
            for _ in s.from ..< s.to {
                if s.book == 13 && firstNoise { firstNoise = false; bits.skip(9); continue }
                let d = AACCodes.scaleFactorTable.next(&bits)
                if s.book < 13 {
                    value += d - 60
                    guard (0 ... 255).contains(value) else { return false }
                }
            }
            if bits.over { return false }
        }
        return true
    }

    private func pulses() -> Bool {
        guard !short else { return false }
        let n = bits.read(2) + 1, band = bits.read(6)
        guard band < longBands.count - 1 else { return false }
        var at = longBands[band]
        for _ in 0 ..< n {
            at += bits.read(5)
            guard at < 1024 else { return false }
            bits.skip(4)
        }
        return true
    }

    private func noiseShaping() -> Bool {
        for _ in 0 ..< (short ? 8 : 1) {
            let filters = bits.read(short ? 1 : 2)
            guard filters > 0 else { continue }
            let fine = bits.read(1)
            for _ in 0 ..< filters {
                bits.skip(short ? 4 : 6)
                let order = bits.read(short ? 3 : 5)
                guard order <= (short ? 7 : 12) else { return false }
                if order > 0 {
                    bits.skip(1)
                    let packed = bits.read(1)
                    bits.skip(order * (3 + fine - packed))
                }
            }
        }
        return true
    }

    private func values() -> Bool {
        for s in sections where s.book != 0 && s.book < 12 {
            let bands = short ? shortBands : longBands
            let n = (bands[s.to] - bands[s.from]) * groups[s.group] / (s.book < 5 ? 4 : 2)
            let table = AACCodes.tables[s.book - 1]
            for _ in 0 ..< n {
                let e = table.next(&bits)
                bits.skip(e & 7)                            // the signs
                for _ in 0 ..< e >> 3 {                     // a large value: ones, a zero, the value
                    var ones = 0
                    while bits.read(1) == 1 { ones += 1; if ones > 8 { return false } }
                    bits.skip(ones + 4)
                }
            }
            if bits.over { return false }
        }
        return !bits.over
    }

    /// a description of the channels inside the sound
    private func programme() {
        bits.skip(4 + 2 + 4)
        let front = bits.read(4), side = bits.read(4), back = bits.read(4), low = bits.read(2), data = bits.read(3), coupled = bits.read(4)
        if bits.read(1) == 1 { bits.skip(4) }
        if bits.read(1) == 1 { bits.skip(4) }
        if bits.read(1) == 1 { bits.skip(3) }
        bits.skip(5 * (front + side + back + coupled) + 4 * (low + data))
        bits.align()
        bits.skip(8 * bits.read(8))
    }

    // MARK: bits

    /// Reads bits, the highest of each byte first.  Behind the end there are zeros, and `over` is true.
    struct Bits {
        private var p = UnsafeBufferPointer<UInt8>(start: nil, count: 0)
        private var endByte = 0
        private(set) var at = 0                             // in bits

        var over: Bool { at > endByte * 8 }

        mutating func start(_ b: UnsafeBufferPointer<UInt8>, _ from: Int, _ to: Int) { p = b; at = from * 8; endByte = to }

        /// the next 32 bits
        var ahead: UInt32 {
            @inline(__always) get {
                let i = at >> 3
                if i + 8 <= endByte {
                    let v = UInt64(bigEndian: UnsafeRawPointer(p.baseAddress! + i).loadUnaligned(as: UInt64.self))
                    return UInt32(truncatingIfNeeded: (v << UInt64(at & 7)) >> 32)
                }
                var v: UInt64 = 0
                for k in 0 ..< 5 { v = v << 8 | (i + k < endByte ? UInt64(p[i + k]) : 0) }
                return UInt32(truncatingIfNeeded: v >> UInt64(8 - at & 7))
            }
        }

        /// up to 24 bits
        @inline(__always) mutating func read(_ n: Int) -> Int {
            guard n > 0 else { return 0 }
            let v = Int(ahead >> UInt32(32 - n))
            at += n
            return v
        }

        @inline(__always) mutating func skip(_ n: Int) { at += n }
        mutating func align() { at = (at + 7) & ~7 }
    }

    /// A code book, made for looking up: the first bits lead to the code word.
    struct Book {
        static let direct = 10
        private var first = [UInt32](repeating: 0, count: 1 << direct)     // length << 16 | value; 0: the code word is longer
        private var long: [(code: UInt32, mask: UInt32, entry: UInt32)] = []

        /// codes: length << 20 | code word
        init(_ codes: [UInt32], value: (Int) -> Int) {
            for (i, c) in codes.enumerated() {
                let n = Int(c >> 20), word = c & 0xF_FFFF
                let entry = UInt32(n << 16 | value(i))
                if n <= Self.direct {
                    let from = Int(word) << (Self.direct - n)
                    for k in from ..< from + 1 << (Self.direct - n) { first[k] = entry }
                } else {
                    long.append((word << UInt32(32 - n), ~UInt32(0) << UInt32(32 - n), entry))
                }
            }
        }

        /// the value of the next code word
        @inline(__always) func next(_ b: inout Bits) -> Int {
            let v = b.ahead
            var e = first[Int(v >> UInt32(32 - Self.direct))]
            if e == 0 { for l in long where v & l.mask == l.code { e = l.entry; break } }
            b.skip(Int(e >> 16))
            return Int(e & 0xFFFF)
        }
    }
}

/// The code books and the borders of the bands (ISO/IEC 14496-3, tables 4.A.1 to 4.A.12 and 4.129 to 4.147).
enum AACCodes {
    static let scaleFactorTable = AACFrames.Book(scaleFactor) { $0 }
    /// what a code word means for the length: the number of signs that follow it, and above that (<< 3) of large values
    static let tables: [AACFrames.Book] = spectral.enumerated().map { k, codes in
        AACFrames.Book(codes) { i in
            switch k + 1 {
            case 3, 4: return [i / 27, i / 9 % 3, i / 3 % 3, i % 3].filter { $0 != 0 }.count
            case 7, 8: return [i / 8, i % 8].filter { $0 != 0 }.count
            case 9, 10: return [i / 13, i % 13].filter { $0 != 0 }.count
            case 11: return [i / 17, i % 17].filter { $0 != 0 }.count | [i / 17, i % 17].filter { $0 == 16 }.count << 3
            default: return 0                               // these code words hold the signs
            }
        }
    }

    // length << 20 | code word
    static let spectral: [[UInt32]] = [
        [0x0B007F8, 0x09001F1, 0x0B007FD, 0x0A003F5, 0x0700068, 0x0A003F0, 0x0B007F7, 0x09001EC, 0x0B007F5, 0x0A003F1, 0x0700072, 0x0A003F4,
         0x0700074, 0x0500011, 0x0700076, 0x09001EB, 0x070006C, 0x0A003F6, 0x0B007FC, 0x09001E1, 0x0B007F1, 0x09001F0, 0x0700061, 0x09001F6,
         0x0B007F2, 0x09001EA, 0x0B007FB, 0x09001F2, 0x0700069, 0x09001ED, 0x0700077, 0x0500017, 0x070006F, 0x09001E6, 0x0700064, 0x09001E5,
         0x0700067, 0x0500015, 0x0700062, 0x0500012, 0x0100000, 0x0500014, 0x0700065, 0x0500016, 0x070006D, 0x09001E9, 0x0700063, 0x09001E4,
         0x070006B, 0x0500013, 0x0700071, 0x09001E3, 0x0700070, 0x09001F3, 0x0B007FE, 0x09001E7, 0x0B007F3, 0x09001EF, 0x0700060, 0x09001EE,
         0x0B007F0, 0x09001E2, 0x0B007FA, 0x0A003F3, 0x070006A, 0x09001E8, 0x0700075, 0x0500010, 0x0700073, 0x09001F4, 0x070006E, 0x0A003F7,
         0x0B007F6, 0x09001E0, 0x0B007F9, 0x0A003F2, 0x0700066, 0x09001F5, 0x0B007FF, 0x09001F7, 0x0B007F4],
        [0x09001F3, 0x070006F, 0x09001FD, 0x08000EB, 0x0600023, 0x08000EA, 0x09001F7, 0x08000E8, 0x09001FA, 0x08000F2, 0x060002D, 0x0700070,
         0x0600020, 0x0500006, 0x060002B, 0x070006E, 0x0600028, 0x08000E9, 0x09001F9, 0x0700066, 0x08000F8, 0x08000E7, 0x060001B, 0x08000F1,
         0x09001F4, 0x070006B, 0x09001F5, 0x08000EC, 0x060002A, 0x070006C, 0x060002C, 0x050000A, 0x0600027, 0x0700067, 0x060001A, 0x08000F5,
         0x0600024, 0x0500008, 0x060001F, 0x0500009, 0x0300000, 0x0500007, 0x060001D, 0x050000B, 0x0600030, 0x08000EF, 0x060001C, 0x0700064,
         0x060001E, 0x050000C, 0x0600029, 0x08000F3, 0x060002F, 0x08000F0, 0x09001FC, 0x0700071, 0x09001F2, 0x08000F4, 0x0600021, 0x08000E6,
         0x08000F7, 0x0700068, 0x09001F8, 0x08000EE, 0x0600022, 0x0700065, 0x0600031, 0x0400002, 0x0600026, 0x08000ED, 0x0600025, 0x070006A,
         0x09001FB, 0x0700072, 0x09001FE, 0x0700069, 0x060002E, 0x08000F6, 0x09001FF, 0x070006D, 0x09001F6],
        [0x0100000, 0x0400009, 0x08000EF, 0x040000B, 0x0500019, 0x08000F0, 0x09001EB, 0x09001E6, 0x0A003F2, 0x040000A, 0x0600035, 0x09001EF,
         0x0600034, 0x0600037, 0x09001E9, 0x09001ED, 0x09001E7, 0x0A003F3, 0x09001EE, 0x0A003ED, 0x0D01FFA, 0x09001EC, 0x09001F2, 0x0B007F9,
         0x0B007F8, 0x0A003F8, 0x0C00FF8, 0x0400008, 0x0600038, 0x0A003F6, 0x0600036, 0x0700075, 0x0A003F1, 0x0A003EB, 0x0A003EC, 0x0C00FF4,
         0x0500018, 0x0700076, 0x0B007F4, 0x0600039, 0x0700074, 0x0A003EF, 0x09001F3, 0x09001F4, 0x0B007F6, 0x09001E8, 0x0A003EA, 0x0D01FFC,
         0x08000F2, 0x09001F1, 0x0C00FFB, 0x0A003F5, 0x0B007F3, 0x0C00FFC, 0x08000EE, 0x0A003F7, 0x0F07FFE, 0x09001F0, 0x0B007F5, 0x0F07FFD,
         0x0D01FFB, 0x0E03FFA, 0x100FFFF, 0x08000F1, 0x0A003F0, 0x0E03FFC, 0x09001EA, 0x0A003EE, 0x0E03FFB, 0x0C00FF6, 0x0C00FFA, 0x0F07FFC,
         0x0B007F2, 0x0C00FF5, 0x100FFFE, 0x0A003F4, 0x0B007F7, 0x0F07FFB, 0x0C00FF7, 0x0C00FF9, 0x0F07FFA],
        [0x0400007, 0x0500016, 0x08000F6, 0x0500018, 0x0400008, 0x08000EF, 0x09001EF, 0x08000F3, 0x0B007F8, 0x0500019, 0x0500017, 0x08000ED,
         0x0500015, 0x0400001, 0x08000E2, 0x08000F0, 0x0700070, 0x0A003F0, 0x09001EE, 0x08000F1, 0x0B007FA, 0x08000EE, 0x08000E4, 0x0A003F2,
         0x0B007F6, 0x0A003EF, 0x0B007FD, 0x0400005, 0x0500014, 0x08000F2, 0x0400009, 0x0400004, 0x08000E5, 0x08000F4, 0x08000E8, 0x0A003F4,
         0x0400006, 0x0400002, 0x08000E7, 0x0400003, 0x0400000, 0x070006B, 0x08000E3, 0x0700069, 0x09001F3, 0x08000EB, 0x08000E6, 0x0A003F6,
         0x070006E, 0x070006A, 0x09001F4, 0x0A003EC, 0x09001F0, 0x0A003F9, 0x08000F5, 0x08000EC, 0x0B007FB, 0x08000EA, 0x070006F, 0x0A003F7,
         0x0B007F9, 0x0A003F3, 0x0C00FFF, 0x08000E9, 0x070006D, 0x0A003F8, 0x070006C, 0x0700068, 0x09001F5, 0x0A003EE, 0x09001F2, 0x0B007F4,
         0x0B007F7, 0x0A003F1, 0x0C00FFE, 0x0A003ED, 0x09001F1, 0x0B007F5, 0x0B007FE, 0x0A003F5, 0x0B007FC],
        [0x0D01FFF, 0x0C00FF7, 0x0B007F4, 0x0B007E8, 0x0A003F1, 0x0B007EE, 0x0B007F9, 0x0C00FF8, 0x0D01FFD, 0x0C00FFD, 0x0B007F1, 0x0A003E8,
         0x09001E8, 0x08000F0, 0x09001EC, 0x0A003EE, 0x0B007F2, 0x0C00FFA, 0x0C00FF4, 0x0A003EF, 0x09001F2, 0x08000E8, 0x0700070, 0x08000EC,
         0x09001F0, 0x0A003EA, 0x0B007F3, 0x0B007EB, 0x09001EB, 0x08000EA, 0x050001A, 0x0400008, 0x0500019, 0x08000EE, 0x09001EF, 0x0B007ED,
         0x0A003F0, 0x08000F2, 0x0700073, 0x040000B, 0x0100000, 0x040000A, 0x0700071, 0x08000F3, 0x0B007E9, 0x0B007EF, 0x09001EE, 0x08000EF,
         0x0500018, 0x0400009, 0x050001B, 0x08000EB, 0x09001E9, 0x0B007EC, 0x0B007F6, 0x0A003EB, 0x09001F3, 0x08000ED, 0x0700072, 0x08000E9,
         0x09001F1, 0x0A003ED, 0x0B007F7, 0x0C00FF6, 0x0B007F0, 0x0A003E9, 0x09001ED, 0x08000F1, 0x09001EA, 0x0A003EC, 0x0B007F8, 0x0C00FF9,
         0x0D01FFC, 0x0C00FFC, 0x0C00FF5, 0x0B007EA, 0x0A003F3, 0x0A003F2, 0x0B007F5, 0x0C00FFB, 0x0D01FFE],
        [0x0B007FE, 0x0A003FD, 0x09001F1, 0x09001EB, 0x09001F4, 0x09001EA, 0x09001F0, 0x0A003FC, 0x0B007FD, 0x0A003F6, 0x09001E5, 0x08000EA,
         0x070006C, 0x0700071, 0x0700068, 0x08000F0, 0x09001E6, 0x0A003F7, 0x09001F3, 0x08000EF, 0x0600032, 0x0600027, 0x0600028, 0x0600026,
         0x0600031, 0x08000EB, 0x09001F7, 0x09001E8, 0x070006F, 0x060002E, 0x0400008, 0x0400004, 0x0400006, 0x0600029, 0x070006B, 0x09001EE,
         0x09001EF, 0x0700072, 0x060002D, 0x0400002, 0x0400000, 0x0400003, 0x060002F, 0x0700073, 0x09001FA, 0x09001E7, 0x070006E, 0x060002B,
         0x0400007, 0x0400001, 0x0400005, 0x060002C, 0x070006D, 0x09001EC, 0x09001F9, 0x08000EE, 0x0600030, 0x0600024, 0x060002A, 0x0600025,
         0x0600033, 0x08000EC, 0x09001F2, 0x0A003F8, 0x09001E4, 0x08000ED, 0x070006A, 0x0700070, 0x0700069, 0x0700074, 0x08000F1, 0x0A003FA,
         0x0B007FF, 0x0A003F9, 0x09001F6, 0x09001ED, 0x09001F8, 0x09001E9, 0x09001F5, 0x0A003FB, 0x0B007FC],
        [0x0100000, 0x0300005, 0x0600037, 0x0700074, 0x08000F2, 0x09001EB, 0x0A003ED, 0x0B007F7, 0x0300004, 0x040000C, 0x0600035, 0x0700071,
         0x08000EC, 0x08000EE, 0x09001EE, 0x09001F5, 0x0600036, 0x0600034, 0x0700072, 0x08000EA, 0x08000F1, 0x09001E9, 0x09001F3, 0x0A003F5,
         0x0700073, 0x0700070, 0x08000EB, 0x08000F0, 0x09001F1, 0x09001F0, 0x0A003EC, 0x0A003FA, 0x08000F3, 0x08000ED, 0x09001E8, 0x09001EF,
         0x0A003EF, 0x0A003F1, 0x0A003F9, 0x0B007FB, 0x09001ED, 0x08000EF, 0x09001EA, 0x09001F2, 0x0A003F3, 0x0A003F8, 0x0B007F9, 0x0B007FC,
         0x0A003EE, 0x09001EC, 0x09001F4, 0x0A003F4, 0x0A003F7, 0x0B007F8, 0x0C00FFD, 0x0C00FFE, 0x0B007F6, 0x0A003F0, 0x0A003F2, 0x0A003F6,
         0x0B007FA, 0x0B007FD, 0x0C00FFC, 0x0C00FFF],
        [0x050000E, 0x0400005, 0x0500010, 0x0600030, 0x070006F, 0x08000F1, 0x09001FA, 0x0A003FE, 0x0400003, 0x0300000, 0x0400004, 0x0500012,
         0x060002C, 0x070006A, 0x0700075, 0x08000F8, 0x050000F, 0x0400002, 0x0400006, 0x0500014, 0x060002E, 0x0700069, 0x0700072, 0x08000F5,
         0x060002F, 0x0500011, 0x0500013, 0x060002A, 0x0600032, 0x070006C, 0x08000EC, 0x08000FA, 0x0700071, 0x060002B, 0x060002D, 0x0600031,
         0x070006D, 0x0700070, 0x08000F2, 0x09001F9, 0x08000EF, 0x0700068, 0x0600033, 0x070006B, 0x070006E, 0x08000EE, 0x08000F9, 0x0A003FC,
         0x09001F8, 0x0700074, 0x0700073, 0x08000ED, 0x08000F0, 0x08000F6, 0x09001F6, 0x09001FD, 0x0A003FD, 0x08000F3, 0x08000F4, 0x08000F7,
         0x09001F7, 0x09001FB, 0x09001FC, 0x0A003FF],
        [0x0100000, 0x0300005, 0x0600037, 0x08000E7, 0x09001DE, 0x0A003CE, 0x0A003D9, 0x0B007C8, 0x0B007CD, 0x0C00FC8, 0x0C00FDD, 0x0D01FE4,
         0x0D01FEC, 0x0300004, 0x040000C, 0x0600035, 0x0700072, 0x08000EA, 0x08000ED, 0x09001E2, 0x0A003D1, 0x0A003D3, 0x0A003E0, 0x0B007D8,
         0x0C00FCF, 0x0C00FD5, 0x0600036, 0x0600034, 0x0700071, 0x08000E8, 0x08000EC, 0x09001E1, 0x0A003CF, 0x0A003DD, 0x0A003DB, 0x0B007D0,
         0x0C00FC7, 0x0C00FD4, 0x0C00FE4, 0x08000E6, 0x0700070, 0x08000E9, 0x09001DD, 0x09001E3, 0x0A003D2, 0x0A003DC, 0x0B007CC, 0x0B007CA,
         0x0B007DE, 0x0C00FD8, 0x0C00FEA, 0x0D01FDB, 0x09001DF, 0x08000EB, 0x09001DC, 0x09001E6, 0x0A003D5, 0x0A003DE, 0x0B007CB, 0x0B007DD,
         0x0B007DC, 0x0C00FCD, 0x0C00FE2, 0x0C00FE7, 0x0D01FE1, 0x0A003D0, 0x09001E0, 0x09001E4, 0x0A003D6, 0x0B007C5, 0x0B007D1, 0x0B007DB,
         0x0C00FD2, 0x0B007E0, 0x0C00FD9, 0x0C00FEB, 0x0D01FE3, 0x0D01FE9, 0x0B007C4, 0x09001E5, 0x0A003D7, 0x0B007C6, 0x0B007CF, 0x0B007DA,
         0x0C00FCB, 0x0C00FDA, 0x0C00FE3, 0x0C00FE9, 0x0D01FE6, 0x0D01FF3, 0x0D01FF7, 0x0B007D3, 0x0A003D8, 0x0A003E1, 0x0B007D4, 0x0B007D9,
         0x0C00FD3, 0x0C00FDE, 0x0D01FDD, 0x0D01FD9, 0x0D01FE2, 0x0D01FEA, 0x0D01FF1, 0x0D01FF6, 0x0B007D2, 0x0A003D4, 0x0A003DA, 0x0B007C7,
         0x0B007D7, 0x0B007E2, 0x0C00FCE, 0x0C00FDB, 0x0D01FD8, 0x0D01FEE, 0x0E03FF0, 0x0D01FF4, 0x0E03FF2, 0x0B007E1, 0x0A003DF, 0x0B007C9,
         0x0B007D6, 0x0C00FCA, 0x0C00FD0, 0x0C00FE5, 0x0C00FE6, 0x0D01FEB, 0x0D01FEF, 0x0E03FF3, 0x0E03FF4, 0x0E03FF5, 0x0C00FE0, 0x0B007CE,
         0x0B007D5, 0x0C00FC6, 0x0C00FD1, 0x0C00FE1, 0x0D01FE0, 0x0D01FE8, 0x0D01FF0, 0x0E03FF1, 0x0E03FF8, 0x0E03FF6, 0x0F07FFC, 0x0C00FE8,
         0x0B007DF, 0x0C00FC9, 0x0C00FD7, 0x0C00FDC, 0x0D01FDC, 0x0D01FDF, 0x0D01FED, 0x0D01FF5, 0x0E03FF9, 0x0E03FFB, 0x0F07FFD, 0x0F07FFE,
         0x0D01FE7, 0x0C00FCC, 0x0C00FD6, 0x0C00FDF, 0x0D01FDE, 0x0D01FDA, 0x0D01FE5, 0x0D01FF2, 0x0E03FFA, 0x0E03FF7, 0x0E03FFC, 0x0E03FFD,
         0x0F07FFF],
        [0x0600022, 0x0500008, 0x060001D, 0x0600026, 0x070005F, 0x08000D3, 0x09001CF, 0x0A003D0, 0x0A003D7, 0x0A003ED, 0x0B007F0, 0x0B007F6,
         0x0C00FFD, 0x0500007, 0x0400000, 0x0400001, 0x0500009, 0x0600020, 0x0700054, 0x0700060, 0x08000D5, 0x08000DC, 0x09001D4, 0x0A003CD,
         0x0A003DE, 0x0B007E7, 0x060001C, 0x0400002, 0x0500006, 0x050000C, 0x060001E, 0x0600028, 0x070005B, 0x08000CD, 0x08000D9, 0x09001CE,
         0x09001DC, 0x0A003D9, 0x0A003F1, 0x0600025, 0x050000B, 0x050000A, 0x050000D, 0x0600024, 0x0700057, 0x0700061, 0x08000CC, 0x08000DD,
         0x09001CC, 0x09001DE, 0x0A003D3, 0x0A003E7, 0x070005D, 0x0600021, 0x060001F, 0x0600023, 0x0600027, 0x0700059, 0x0700064, 0x08000D8,
         0x08000DF, 0x09001D2, 0x09001E2, 0x0A003DD, 0x0A003EE, 0x08000D1, 0x0700055, 0x0600029, 0x0700056, 0x0700058, 0x0700062, 0x08000CE,
         0x08000E0, 0x08000E2, 0x09001DA, 0x0A003D4, 0x0A003E3, 0x0B007EB, 0x09001C9, 0x070005E, 0x070005A, 0x070005C, 0x0700063, 0x08000CA,
         0x08000DA, 0x09001C7, 0x09001CA, 0x09001E0, 0x0A003DB, 0x0A003E8, 0x0B007EC, 0x09001E3, 0x08000D2, 0x08000CB, 0x08000D0, 0x08000D7,
         0x08000DB, 0x09001C6, 0x09001D5, 0x09001D8, 0x0A003CA, 0x0A003DA, 0x0B007EA, 0x0B007F1, 0x09001E1, 0x08000D4, 0x08000CF, 0x08000D6,
         0x08000DE, 0x08000E1, 0x09001D0, 0x09001D6, 0x0A003D1, 0x0A003D5, 0x0A003F2, 0x0B007EE, 0x0B007FB, 0x0A003E9, 0x09001CD, 0x09001C8,
         0x09001CB, 0x09001D1, 0x09001D7, 0x09001DF, 0x0A003CF, 0x0A003E0, 0x0A003EF, 0x0B007E6, 0x0B007F8, 0x0C00FFA, 0x0A003EB, 0x09001DD,
         0x09001D3, 0x09001D9, 0x09001DB, 0x0A003D2, 0x0A003CC, 0x0A003DC, 0x0A003EA, 0x0B007ED, 0x0B007F3, 0x0B007F9, 0x0C00FF9, 0x0B007F2,
         0x0A003CE, 0x09001E4, 0x0A003CB, 0x0A003D8, 0x0A003D6, 0x0A003E2, 0x0A003E5, 0x0B007E8, 0x0B007F4, 0x0B007F5, 0x0B007F7, 0x0C00FFB,
         0x0B007FA, 0x0A003EC, 0x0A003DF, 0x0A003E1, 0x0A003E4, 0x0A003E6, 0x0A003F0, 0x0B007E9, 0x0B007EF, 0x0C00FF8, 0x0C00FFE, 0x0C00FFC,
         0x0C00FFF],
        [0x0400000, 0x0500006, 0x0600019, 0x070003D, 0x080009C, 0x08000C6, 0x09001A7, 0x0A00390, 0x0A003C2, 0x0A003DF, 0x0B007E6, 0x0B007F3,
         0x0C00FFB, 0x0B007EC, 0x0C00FFA, 0x0C00FFE, 0x0A0038E, 0x0500005, 0x0400001, 0x0500008, 0x0600014, 0x0700037, 0x0700042, 0x0800092,
         0x08000AF, 0x0900191, 0x09001A5, 0x09001B5, 0x0A0039E, 0x0A003C0, 0x0A003A2, 0x0A003CD, 0x0B007D6, 0x08000AE, 0x0600017, 0x0500007,
         0x0500009, 0x0600018, 0x0700039, 0x0700040, 0x080008E, 0x08000A3, 0x08000B8, 0x0900199, 0x09001AC, 0x09001C1, 0x0A003B1, 0x0A00396,
         0x0A003BE, 0x0A003CA, 0x080009D, 0x070003C, 0x0600015, 0x0600016, 0x060001A, 0x070003B, 0x0700044, 0x0800091, 0x08000A5, 0x08000BE,
         0x0900196, 0x09001AE, 0x09001B9, 0x0A003A1, 0x0A00391, 0x0A003A5, 0x0A003D5, 0x0800094, 0x080009A, 0x0700036, 0x0700038, 0x070003A,
         0x0700041, 0x080008C, 0x080009B, 0x08000B0, 0x08000C3, 0x090019E, 0x09001AB, 0x09001BC, 0x0A0039F, 0x0A0038F, 0x0A003A9, 0x0A003CF,
         0x0800093, 0x08000BF, 0x070003E, 0x070003F, 0x0700043, 0x0700045, 0x080009E, 0x08000A7, 0x08000B9, 0x0900194, 0x09001A2, 0x09001BA,
         0x09001C3, 0x0A003A6, 0x0A003A7, 0x0A003BB, 0x0A003D4, 0x080009F, 0x09001A0, 0x080008F, 0x080008D, 0x0800090, 0x0800098, 0x08000A6,
         0x08000B6, 0x08000C4, 0x090019F, 0x09001AF, 0x09001BF, 0x0A00399, 0x0A003BF, 0x0A003B4, 0x0A003C9, 0x0A003E7, 0x08000A8, 0x09001B6,
         0x08000AB, 0x08000A4, 0x08000AA, 0x08000B2, 0x08000C2, 0x08000C5, 0x0900198, 0x09001A4, 0x09001B8, 0x0A0038C, 0x0A003A4, 0x0A003C4,
         0x0A003C6, 0x0A003DD, 0x0A003E8, 0x08000AD, 0x0A003AF, 0x0900192, 0x08000BD, 0x08000BC, 0x090018E, 0x0900197, 0x090019A, 0x09001A3,
         0x09001B1, 0x0A0038D, 0x0A00398, 0x0A003B7, 0x0A003D3, 0x0A003D1, 0x0A003DB, 0x0B007DD, 0x08000B4, 0x0A003DE, 0x09001A9, 0x090019B,
         0x090019C, 0x09001A1, 0x09001AA, 0x09001AD, 0x09001B3, 0x0A0038B, 0x0A003B2, 0x0A003B8, 0x0A003CE, 0x0A003E1, 0x0A003E0, 0x0B007D2,
         0x0B007E5, 0x08000B7, 0x0B007E3, 0x09001BB, 0x09001A8, 0x09001A6, 0x09001B0, 0x09001B2, 0x09001B7, 0x0A0039B, 0x0A0039A, 0x0A003BA,
         0x0A003B5, 0x0A003D6, 0x0B007D7, 0x0A003E4, 0x0B007D8, 0x0B007EA, 0x08000BA, 0x0B007E8, 0x0A003A0, 0x09001BD, 0x09001B4, 0x0A0038A,
         0x09001C4, 0x0A00392, 0x0A003AA, 0x0A003B0, 0x0A003BC, 0x0A003D7, 0x0B007D4, 0x0B007DC, 0x0B007DB, 0x0B007D5, 0x0B007F0, 0x08000C1,
         0x0B007FB, 0x0A003C8, 0x0A003A3, 0x0A00395, 0x0A0039D, 0x0A003AC, 0x0A003AE, 0x0A003C5, 0x0A003D8, 0x0A003E2, 0x0A003E6, 0x0B007E4,
         0x0B007E7, 0x0B007E0, 0x0B007E9, 0x0B007F7, 0x0900190, 0x0B007F2, 0x0A00393, 0x09001BE, 0x09001C0, 0x0A00394, 0x0A00397, 0x0A003AD,
         0x0A003C3, 0x0A003C1, 0x0A003D2, 0x0B007DA, 0x0B007D9, 0x0B007DF, 0x0B007EB, 0x0B007F4, 0x0B007FA, 0x0900195, 0x0B007F8, 0x0A003BD,
         0x0A0039C, 0x0A003AB, 0x0A003A8, 0x0A003B3, 0x0A003B9, 0x0A003D0, 0x0A003E3, 0x0A003E5, 0x0B007E2, 0x0B007DE, 0x0B007ED, 0x0B007F1,
         0x0B007F9, 0x0B007FC, 0x0900193, 0x0C00FFD, 0x0A003DC, 0x0A003B6, 0x0A003C7, 0x0A003CC, 0x0A003CB, 0x0A003D9, 0x0A003DA, 0x0B007D3,
         0x0B007E1, 0x0B007EE, 0x0B007EF, 0x0B007F5, 0x0B007F6, 0x0C00FFC, 0x0C00FFF, 0x090019D, 0x09001C2, 0x08000B5, 0x08000A1, 0x0800096,
         0x0800097, 0x0800095, 0x0800099, 0x08000A0, 0x08000A2, 0x08000AC, 0x08000A9, 0x08000B1, 0x08000B3, 0x08000BB, 0x08000C0, 0x090018F,
         0x0500004],
    ]
    static let scaleFactor: [UInt32] = [
         0x123FFE8, 0x123FFE6, 0x123FFE7, 0x123FFE5, 0x137FFF5, 0x137FFF1, 0x137FFED, 0x137FFF6, 0x137FFEE, 0x137FFEF, 0x137FFF0, 0x137FFFC,
         0x137FFFD, 0x137FFFF, 0x137FFFE, 0x137FFF7, 0x137FFF8, 0x137FFFB, 0x137FFF9, 0x123FFE4, 0x137FFFA, 0x123FFE3, 0x111FFEF, 0x111FFF0,
         0x100FFF5, 0x111FFEE, 0x100FFF2, 0x100FFF3, 0x100FFF4, 0x100FFF1, 0x0F07FF6, 0x0F07FF7, 0x0E03FF9, 0x0E03FF5, 0x0E03FF7, 0x0E03FF3,
         0x0E03FF6, 0x0E03FF2, 0x0D01FF7, 0x0D01FF5, 0x0C00FF9, 0x0C00FF7, 0x0C00FF6, 0x0B007F9, 0x0C00FF4, 0x0B007F8, 0x0A003F9, 0x0A003F7,
         0x0A003F5, 0x09001F8, 0x09001F7, 0x08000FA, 0x08000F8, 0x08000F6, 0x0700079, 0x060003A, 0x0600038, 0x050001A, 0x040000B, 0x0300004,
         0x0100000, 0x040000A, 0x040000C, 0x050001B, 0x0600039, 0x060003B, 0x0700078, 0x070007A, 0x08000F7, 0x08000F9, 0x09001F6, 0x09001F9,
         0x0A003F4, 0x0A003F6, 0x0A003F8, 0x0B007F5, 0x0B007F4, 0x0B007F6, 0x0B007F7, 0x0C00FF5, 0x0C00FF8, 0x0D01FF4, 0x0D01FF6, 0x0D01FF8,
         0x0E03FF8, 0x0E03FF4, 0x100FFF0, 0x0F07FF4, 0x100FFF6, 0x0F07FF5, 0x123FFE2, 0x137FFD9, 0x137FFDA, 0x137FFDB, 0x137FFDC, 0x137FFDD,
         0x137FFDE, 0x137FFD8, 0x137FFD2, 0x137FFD3, 0x137FFD4, 0x137FFD5, 0x137FFD6, 0x137FFF2, 0x137FFDF, 0x137FFE7, 0x137FFE8, 0x137FFE9,
         0x137FFEA, 0x137FFEB, 0x137FFE6, 0x137FFE0, 0x137FFE1, 0x137FFE2, 0x137FFE3, 0x137FFE4, 0x137FFE5, 0x137FFD7, 0x137FFEC, 0x137FFF4,
         0x137FFF3]

    static let longBands: [[Int]] = [
        [0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 64, 72, 80, 88, 96, 108, 120, 132, 144, 156, 172, 188, 212, 240, 276, 320, 384, 448, 512, 576, 640, 704, 768, 832, 896, 960, 1024],
        [0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 64, 72, 80, 88, 100, 112, 124, 140, 156, 172, 192, 216, 240, 268, 304, 344, 384, 424, 464, 504, 544, 584, 624, 664, 704, 744, 784, 824, 864, 904, 944, 984, 1024],
        [0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 48, 56, 64, 72, 80, 88, 96, 108, 120, 132, 144, 160, 176, 196, 216, 240, 264, 292, 320, 352, 384, 416, 448, 480, 512, 544, 576, 608, 640, 672, 704, 736, 768, 800, 832, 864, 896, 928, 1024],
        [0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 48, 56, 64, 72, 80, 88, 96, 108, 120, 132, 144, 160, 176, 196, 216, 240, 264, 292, 320, 352, 384, 416, 448, 480, 512, 544, 576, 608, 640, 672, 704, 736, 768, 800, 832, 864, 896, 928, 960, 992, 1024],
        [0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 52, 60, 68, 76, 84, 92, 100, 108, 116, 124, 136, 148, 160, 172, 188, 204, 220, 240, 260, 284, 308, 336, 364, 396, 432, 468, 508, 552, 600, 652, 704, 768, 832, 896, 960, 1024],
        [0, 8, 16, 24, 32, 40, 48, 56, 64, 72, 80, 88, 100, 112, 124, 136, 148, 160, 172, 184, 196, 212, 228, 244, 260, 280, 300, 320, 344, 368, 396, 424, 456, 492, 532, 572, 616, 664, 716, 772, 832, 896, 960, 1024],
        [0, 12, 24, 36, 48, 60, 72, 84, 96, 108, 120, 132, 144, 156, 172, 188, 204, 220, 236, 252, 268, 288, 308, 328, 348, 372, 396, 420, 448, 476, 508, 544, 580, 620, 664, 712, 764, 820, 880, 944, 1024],
    ]
    static let shortBands: [[Int]] = [
        [0, 4, 8, 12, 16, 20, 24, 32, 40, 48, 64, 92, 128],
        [0, 4, 8, 12, 16, 20, 28, 36, 44, 56, 68, 80, 96, 112, 128],
        [0, 4, 8, 12, 16, 20, 24, 28, 36, 44, 52, 64, 76, 92, 108, 128],
        [0, 4, 8, 12, 16, 20, 24, 28, 32, 40, 48, 60, 72, 88, 108, 128],
        [0, 4, 8, 12, 16, 20, 24, 28, 36, 44, 52, 60, 72, 88, 108, 128],
    ]
}
