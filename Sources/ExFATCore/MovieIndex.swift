import Foundation

// The index of an MP4 / QuickTime file: the 'moov' box, which cameras write last.  It says which tracks there are, how
// picture and sound are coded, and where in the file every single frame lies.
//
// Here it is read (from a whole file, and from the spare indexes that iPhones leave inside their recordings every ten
// seconds: 'hoov', then 'moof'), and a new one is written.  Everything comes from files that may be damaged: numbers that
// do not fit are cut to what is there, nothing is trusted.

struct BoxType: Hashable, ExpressibleByStringLiteral, CustomStringConvertible {
    let code: UInt32
    init(_ code: UInt32) { self.code = code }
    init(stringLiteral s: String) { code = s.unicodeScalars.prefix(4).reduce(0) { $0 << 8 | $1.value & 0xFF } }
    var description: String {
        String(String.UnicodeScalarView((0 ..< 4).map { Unicode.Scalar(UInt8(truncatingIfNeeded: code >> UInt32(24 - 8 * $0))) }))
    }
}

/// One box of the index: a container with other boxes in it, or bytes.
struct MovieBox {
    var type: BoxType
    var body: [UInt8] = []
    var kids: [MovieBox]?

    private static let containers: Set<BoxType> = ["moov", "hoov", "trak", "edts", "mdia", "minf", "stbl", "mvex", "moof", "traf"]

    /// the boxes in b[from ..< to]
    static func read(_ b: [UInt8], _ from: Int, _ to: Int, depth: Int = 0) -> [MovieBox] {
        var out: [MovieBox] = []
        var p = from
        while p + 8 <= to {
            var n = Int(mb32(b, p)), head = 8
            if n == 1 {
                guard p + 16 <= to else { break }
                n = Int(clamping: mb64(b, p + 8)); head = 16
            } else if n == 0 {
                n = to - p
            }
            guard n >= head, n <= to - p else { break }
            let type = BoxType(mb32(b, p + 4))
            if containers.contains(type), depth < 8 {
                out.append(MovieBox(type: type, kids: read(b, p + head, p + n, depth: depth + 1)))
            } else {
                out.append(MovieBox(type: type, body: Array(b[p + head ..< p + n])))
            }
            p += n
        }
        return out
    }

    func write(to out: inout [UInt8]) {
        let at = out.count
        out.append32(0)
        out.append32(type.code)
        if let kids { for k in kids { k.write(to: &out) } } else { out.append(contentsOf: body) }
        let n = UInt32(clamping: out.count - at)
        for k in 0 ..< 4 { out[at + k] = UInt8(truncatingIfNeeded: n >> UInt32(24 - 8 * k)) }
    }

    subscript(_ t: BoxType) -> MovieBox? { kids?.first { $0.type == t } }
    func all(_ t: BoxType) -> [MovieBox] { kids?.filter { $0.type == t } ?? [] }
}

extension Array where Element == UInt8 {
    mutating func append16(_ v: UInt16) { append(UInt8(v >> 8)); append(UInt8(truncatingIfNeeded: v)) }
    mutating func append32(_ v: UInt32) { for k in 0 ..< 4 { append(UInt8(truncatingIfNeeded: v >> UInt32(24 - 8 * k))) } }
    mutating func append64(_ v: UInt64) { append32(UInt32(truncatingIfNeeded: v >> 32)); append32(UInt32(truncatingIfNeeded: v)) }
}

extension Int {
    /// The nearest whole number.  Damaged files hold any number: what is beyond all measure is cut.
    init(near v: Double) { self = v.isNaN ? 0 : Int(Swift.min(Swift.max(v.rounded(), -4e15), 4e15)) }
}

/// Where the samples of one track lie - a sample is one picture, one piece of sound or one note - and how long each lasts.
struct SampleTable {
    struct Chunk: Equatable { var offset: UInt64; var count: Int; var description = 1 }
    /// the same value for several samples in a row
    struct Run: Equatable { var count: Int; var value: Int }

    var chunks: [Chunk] = []
    var count = 0
    /// the bytes of every sample; empty when all have the same size
    var sizes: [UInt32] = []
    /// the size the index gives for all samples (0: see `sizes`), and the bytes one sample really has.  Old QuickTime
    /// sound has 1 there, and means one moment of sound of all channels.
    var constantSize = 0
    var frameBytes = 0
    /// the index and the description of the sound say the same about that
    var sizesAgree: Bool { constantSize <= 1 || constantSize == frameBytes }
    var durations: [Run] = []
    /// how much later than it is decoded a sample is shown
    var delays: [Run] = []
    /// the numbers (from 1) of the pictures that can be shown without the ones before; nil: all of them
    var keys: [UInt32]?
    /// which description each sample has (0: none) of how decoding starts there ('sync'), or how much before it has to be
    /// decoded, too ('roll', 'prol').  Without them Apple's programs cannot jump to some pictures, and play AAC too early.
    var groups: [BoxType: [Run]] = [:]
    static let groupKinds: [BoxType] = ["sync", "roll", "prol"]

    /// the time all samples last together, in the track's own units
    var span: Int { Int(near: durations.reduce(0.0) { $0 + Double($1.count) * Double($1.value) }) }

    /// when the last one is over: pictures can be shown later than they are decoded
    var shownEnd: Int {
        guard !delays.isEmpty else { return span }
        var end = 0
        eachTime { time, late, long in end = max(end, time + late + long) }
        return end
    }

    /// For tables with delays: when every sample is decoded, how much later it is shown, and how long.
    func eachTime(_ visit: (_ time: Int, _ late: Int, _ long: Int) -> Void) {
        var time = 0, d = 0, left = durations.first?.count ?? 0
        for r in delays {
            for _ in 0 ..< r.count {
                let long = d < durations.count ? durations[d].value : 0
                visit(time, r.value, long)
                time += long
                left -= 1
                if left <= 0 { d += 1; left = d < durations.count ? durations[d].count : .max }
            }
        }
    }

    static func add(_ n: Int, _ value: Int, to runs: inout [Run]) {
        guard n > 0 else { return }
        if let last = runs.last, last.value == value { runs[runs.count - 1].count += n } else { runs.append(Run(count: n, value: value)) }
    }

    /// the most frequent value
    static func main(_ runs: [Run]) -> Int {
        var n: [Int: Int] = [:]
        for r in runs { n[r.value, default: 0] += r.count }
        return n.max { ($0.value, -$0.key) < ($1.value, -$1.key) }?.key ?? 0
    }

    /// Goes through the chunks: which samples are in them, and how many bytes.
    func eachChunk(_ visit: (_ chunk: Chunk, _ first: Int, _ bytes: UInt64) -> Void) {
        var first = 0
        for c in chunks {
            var n: UInt64 = 0
            if sizes.isEmpty { n = UInt64(c.count) &* UInt64(frameBytes) }
            else { for k in first ..< min(sizes.count, first + c.count) { n += UInt64(sizes[k]) } }
            visit(c, first, n)
            first += c.count
        }
    }

    /// from the first byte to behind the last one
    var place: (from: UInt64, to: UInt64)? {
        var r: (UInt64, UInt64)?
        eachChunk { c, _, n in
            let (e, over) = c.offset.addingReportingOverflow(n)
            r = (min(r?.0 ?? .max, c.offset), over ? .max : max(r?.1 ?? 0, e))
        }
        return r
    }

    /// One more sample in a chunk of its own.
    mutating func add(at offset: UInt64, size: UInt32, lasting: Int) {
        if constantSize > 0 {                               // from now on every sample has a size of its own
            sizes = [UInt32](repeating: UInt32(clamping: frameBytes), count: count)
            constantSize = 0
            frameBytes = 0
        }
        chunks.append(Chunk(offset: offset, count: 1))
        sizes.append(size)
        count += 1
        Self.add(1, lasting, to: &durations)
    }

    /// from the box 'stbl'
    init?(_ stbl: MovieBox, handler: BoxType, codec: BoxType, entry: [UInt8]) {
        guard let co = stbl["stco"] ?? stbl["co64"] else { return nil }
        let wide = co.type == "co64"
        let offsets = min(Int(mb32(co.body, 4)), max(0, co.body.count - 8) / (wide ? 8 : 4))
        if let sz = stbl["stsz"]?.body {
            constantSize = Int(mb32(sz, 4))
            count = Int(mb32(sz, 8))
            if constantSize == 0 {
                count = min(count, max(0, sz.count - 12) / 4)
                sizes = (0 ..< count).map { mb32(sz, 12 + 4 * $0) }
            }
        } else if let sz = stbl["stz2"]?.body, sz.count >= 12 {
            let bits = Int(sz[7])
            guard bits == 4 || bits == 8 || bits == 16 else { return nil }
            count = min(Int(mb32(sz, 8)), (sz.count - 12) * 8 / bits)
            sizes = (0 ..< count).map { i in
                switch bits {
                case 4: return UInt32(i % 2 == 0 ? sz[12 + i / 2] >> 4 : sz[12 + i / 2] & 15)
                case 8: return UInt32(sz[12 + i])
                default: return UInt32(mb16(sz, 12 + 2 * i))
                }
            }
        } else { return nil }
        frameBytes = constantSize
        if handler == "soun", constantSize == 1 || MediaFormats.pcmCodecs.contains(codec.description), constantSize > 0 {
            frameBytes = Self.soundFrameBytes(entry) ?? constantSize
        }
        // chunks: from this one on, so many samples in each
        let sc = stbl["stsc"]?.body ?? []
        let entries = min(Int(mb32(sc, 4)), max(0, sc.count - 8) / 12)
        var left = count
        var k = 0
        chunks.reserveCapacity(offsets)
        for i in 0 ..< offsets {
            while k + 1 < entries, Int(mb32(sc, 8 + 12 * (k + 1))) <= i + 1 { k += 1 }
            let n = entries > 0 ? min(left, Int(mb32(sc, 8 + 12 * k + 4))) : min(left, 1)
            guard n > 0 else { break }
            chunks.append(Chunk(offset: wide ? mb64(co.body, 8 + 8 * i) : UInt64(mb32(co.body, 8 + 4 * i)), count: n,
                                description: entries > 0 ? Int(mb32(sc, 8 + 12 * k + 8)) : 1))
            left -= n
        }
        count -= left
        if !sizes.isEmpty { sizes.removeLast(sizes.count - count) }
        durations = Self.runs(stbl["stts"]?.body, limit: count, signed: false)
        let d = Self.runs(stbl["ctts"]?.body, limit: count, signed: true)
        if count < 1 << 26, d.contains(where: { $0.value != 0 }) { delays = d }
        if let ss = stbl["stss"]?.body {
            keys = (0 ..< min(Int(mb32(ss, 4)), max(0, ss.count - 8) / 4)).map { mb32(ss, 8 + 4 * $0) }
        }
        join(stbl.all("sbgp"), from: 0)
    }

    /// Adds the boxes 'sbgp' that describe the samples from number `first` (from 0) on.
    mutating func join(_ boxes: [MovieBox], from first: Int) {
        var new: [BoxType: [Run]] = [:]
        for b in boxes.map(\.body) {
            let kind = BoxType(mb32(b, 4)), at = b.first == 1 ? 12 : 8
            guard Self.groupKinds.contains(kind) else { continue }
            var runs: [Run] = [], left = count - first
            for i in 0 ..< min(Int(mb32(b, at)), max(0, b.count - at - 4) / 8) where left > 0 {
                let n = min(left, Int(mb32(b, at + 4 + 8 * i))), group = Int(mb32(b, at + 8 + 8 * i))
                // (from here on a number means a list in the fragment itself, which is not kept)
                Self.add(n, group < 0x1_0000 ? group : 0, to: &runs)
                left -= n
            }
            Self.add(left, 0, to: &runs)
            new[kind] = runs
        }
        for kind in Self.groupKinds where new[kind] != nil || groups[kind] != nil {
            var all = groups[kind] ?? []
            if all.isEmpty { Self.add(first, 0, to: &all) }
            for r in new[kind] ?? [Run(count: count - first, value: 0)] { Self.add(r.count, r.value, to: &all) }
            groups[kind] = all
        }
    }

    init() {}

    private static func runs(_ b: [UInt8]?, limit: Int, signed: Bool) -> [Run] {
        guard let b else { return [] }
        var out: [Run] = []
        var left = limit
        for i in 0 ..< min(Int(mb32(b, 4)), max(0, b.count - 8) / 8) where left > 0 {
            let n = min(left, Int(mb32(b, 8 + 8 * i))), v = mb32(b, 12 + 8 * i)
            add(n, signed ? Int(Int32(bitPattern: v)) : Int(v), to: &out)
            left -= n
        }
        add(left, main(out), to: &out)                      // too few: the box is damaged
        return out
    }

    /// uncompressed sound: the bytes of one moment of all channels, from the sample description
    private static func soundFrameBytes(_ e: [UInt8]) -> Int? {
        switch mb16(e, 16) {
        case 1: return mb32(e, 44) > 0 ? Int(mb32(e, 44)) : nil
        case 2: return mb32(e, 64) > 0 && mb32(e, 68) > 0 ? Int(mb32(e, 64) / mb32(e, 68)) : nil
        default: let n = Int(mb16(e, 24)) * Int(mb16(e, 26)) / 8; return n > 0 ? n : nil
        }
    }
}

struct MovieTrack {
    var id: UInt32
    var handler: BoxType
    var codec: BoxType
    /// units per second
    var timescale: Int
    /// the first sample description, from its length on
    var entry: [UInt8]
    var samples: SampleTable
    /// the start of the track: nothing for so long (in the movie's units), then from here on (in the track's units)
    var lead = 0
    var mediaTime = 0
    var box: MovieBox

    init?(_ trak: MovieBox) {
        guard let tk = trak["tkhd"]?.body, let mdia = trak["mdia"], let md = mdia["mdhd"]?.body, let hd = mdia["hdlr"]?.body,
              let stbl = mdia["minf"]?["stbl"], let sd = stbl["stsd"]?.body, sd.count >= 16 else { return nil }
        id = mb32(tk, tk.first == 1 ? 20 : 12)
        timescale = Int(mb32(md, md.first == 1 ? 20 : 12))
        handler = BoxType(mb32(hd, 8))
        let n = min(Int(mb32(sd, 8)), sd.count - 8)
        guard timescale > 0, n >= 16 else { return nil }
        entry = Array(sd[8 ..< 8 + n])
        codec = BoxType(mb32(entry, 4))
        guard let s = SampleTable(stbl, handler: handler, codec: codec, entry: entry) else { return nil }
        samples = s
        box = trak
        if let el = trak["edts"]?["elst"]?.body {
            let wide = el.first == 1
            var p = 8
            for _ in 0 ..< min(Int(mb32(el, 4)), max(0, el.count - 8) / (wide ? 20 : 12)) {
                let d = wide ? Int(clamping: mb64(el, p)) : Int(mb32(el, p))
                let t = wide ? Int(Int64(bitPattern: mb64(el, p + 8))) : Int(Int32(bitPattern: mb32(el, p + 4)))
                if t >= 0 { mediaTime = min(t, 1 << 40); break }
                lead = min(lead + min(d, 1 << 40), 1 << 40)
                p += wide ? 20 : 12
            }
        }
    }

    /// how long one sample usually lasts, in the track's units
    var usualDuration: Int { SampleTable.main(samples.durations) }
    func seconds(_ units: Int) -> Double { Double(units) / Double(timescale) }
}

struct MovieIndex {
    var boxes: [MovieBox]
    var tracks: [MovieTrack] = []
    /// units per second of the whole movie
    let timescale: Int
    /// how long its pictures last
    var seconds: Double { tracks.first { $0.handler == "vide" }.map { $0.seconds($0.samples.span) } ?? 0 }

    /// what a fragment's samples are like unless it says something else
    private struct Usual { var description = 1, duration = 0, size = 0; var flags: UInt32 = 0 }
    private var usual: [UInt32: Usual] = [:]

    /// b: a whole 'moov' or 'hoov' box
    init?(_ b: [UInt8]) {
        guard let top = MovieBox.read(b, 0, b.count).first, let kids = top.kids, let mv = top["mvhd"]?.body else { return nil }
        boxes = kids
        timescale = Int(mb32(mv, mv.first == 1 ? 20 : 12))
        guard timescale > 0 else { return nil }
        for t in kids where t.type == "trak" {
            // the number of a track is its place among the boxes
            guard let track = MovieTrack(t) else { return nil }
            tracks.append(track)
        }
        for t in top["mvex"]?.all("trex") ?? [] {
            usual[mb32(t.body, 4)] = Usual(description: Int(mb32(t.body, 8)), duration: Int(mb32(t.body, 12)),
                                           size: Int(mb32(t.body, 16)), flags: mb32(t.body, 20))
        }
    }

    /// Says how the pictures are turned when they are shown: 0, 90, 180 or 270 degrees.
    mutating func turn(_ track: Int, _ degrees: Int) {
        let traks = boxes.indices.filter { boxes[$0].type == "trak" }
        guard track < traks.count, let k = boxes[traks[track]].kids?.firstIndex(where: { $0.type == "tkhd" }) else { return }
        var b = boxes[traks[track]].kids![k].body
        let at = b.first == 1 ? 52 : 40
        guard b.count >= at + 44 else { return }
        let w = Int32(bitPattern: mb32(b, at + 36)), h = Int32(bitPattern: mb32(b, at + 40)), one: Int32 = 1 << 16
        let m: [Int32]
        switch degrees {
        case 0: m = [one, 0, 0, 0, one, 0, 0, 0]
        case 90: m = [0, one, 0, -one, 0, 0, h, 0]
        case 180: m = [-one, 0, 0, 0, -one, 0, w, h]
        case 270: m = [0, -one, 0, one, 0, 0, 0, w]
        default: return
        }
        var new: [UInt8] = []
        for v in m + [1 << 30] { new.append32(UInt32(bitPattern: v)) }
        b.replaceSubrange(at ..< at + 36, with: new)
        boxes[traks[track]].kids![k].body = b
    }

    /// the index of a whole file; nil: it has none
    static func of(_ f: MediaFile) throws -> MovieIndex? {
        guard let m = try MovieFile.boxes(f).first(where: { $0.type == "moov" }), m.end <= f.size, m.end - m.start <= 512 << 20 else { return nil }
        return MovieIndex(try f.read(m.start, Int(m.end - m.start)))
    }

    /// Adds what a fragment says: the samples since the one before.  b: the 'moof' box, `at`: its place in the file.
    /// false: it does not belong here, and nothing is added.
    mutating func add(fragment b: [UInt8], at: UInt64) -> Bool {
        guard let top = MovieBox.read(b, 0, b.count).first, top.type == "moof" else { return false }
        var new = tracks
        for traf in top.all("traf") {
            guard let h = traf["tfhd"]?.body, let k = new.firstIndex(where: { $0.id == mb32(h, 4) }) else { return false }
            let flags = mb32(h, 0) & 0xFF_FFFF
            var u = usual[new[k].id] ?? Usual()
            var p = 8
            func next() -> UInt32 { defer { p += 4 }; return mb32(h, p) }
            var base = at
            if flags & 0x1 != 0 { base = mb64(h, p); p += 8 } else if flags & 0x2_0000 == 0 { return false }
            if flags & 0x2 != 0 { u.description = Int(next()) }
            if flags & 0x8 != 0 { u.duration = Int(next()) }
            if flags & 0x10 != 0 { u.size = Int(next()) }
            if flags & 0x20 != 0 { u.flags = next() }
            var place = base
            let before = new[k].samples.count
            for run in traf.all("trun") {
                guard new[k].samples.add(run: run.body, base: base, place: &place, room: at, description: u.description, duration: u.duration,
                                         size: u.size, flags: u.flags, sound: new[k].handler == "soun") else { return false }
            }
            if !new[k].samples.delays.contains(where: { $0.value != 0 }) { new[k].samples.delays = [] }
            new[k].samples.join(traf.all("sbgp"), from: before)
        }
        tracks = new
        return true
    }
}

private extension SampleTable {
    /// One 'trun' box: a chunk.  `room`: so many bytes are there for all samples.
    mutating func add(run b: [UInt8], base: UInt64, place: inout UInt64, room: UInt64, description: Int, duration: Int, size: Int, flags: UInt32, sound: Bool) -> Bool {
        let has = mb32(b, 0) & 0xFF_FFFF
        let n = Int(mb32(b, 4))
        var p = 8
        if has & 0x1 != 0 {
            let d = Int64(Int32(bitPattern: mb32(b, p)))
            place = d >= 0 ? base &+ UInt64(d) : base &- UInt64(-d)
            p += 4
        }
        var first: UInt32?
        if has & 0x4 != 0 { first = mb32(b, p); p += 4 }
        let fields = [0x100, 0x200, 0x400, 0x800].filter { has & UInt32($0) != 0 }.count
        guard n > 0 else { return true }
        guard n < 1 << (sound ? 28 : 24), fields == 0 || n <= (b.count - p) / (4 * fields) else { return false }
        // (every one needs a byte at least: a damaged number would cost gigabytes of memory)
        guard UInt64(count + n) <= room else { return false }
        if count == 0, has & 0x200 == 0, size > 0 { constantSize = size; frameBytes = size }
        if fields == 0, constantSize > 0, size == constantSize || size == frameBytes {
            if !sound || keys != nil { mark(keyed: first ?? flags, then: flags, n) }       // all samples alike
            chunks.append(Chunk(offset: place, count: n, description: description))
            Self.add(n, duration, to: &durations)
            if !delays.isEmpty { Self.add(n, 0, to: &delays) }
            count += n
            place &+= UInt64(n) &* UInt64(frameBytes)
            return true
        }
        guard has & 0x200 != 0 || size > 0 else { return false }
        if constantSize > 0 {                               // from now on every sample has a size of its own
            guard count < 1 << 24 else { return false }
            sizes = [UInt32](repeating: UInt32(clamping: frameBytes), count: count)
            constantSize = 0
            frameBytes = 0
        }
        chunks.append(Chunk(offset: place, count: n, description: description))
        if has & 0x800 != 0 && delays.isEmpty { Self.add(count, 0, to: &delays) }
        for i in 0 ..< n {
            func next() -> UInt32 { defer { p += 4 }; return mb32(b, p) }
            let d = has & 0x100 != 0 ? Int(next()) : duration
            let s = has & 0x200 != 0 ? next() : UInt32(clamping: size)
            var fl = i == 0 ? first ?? flags : flags
            if has & 0x400 != 0 { fl = next() }
            let late = has & 0x800 != 0 ? Int(Int32(bitPattern: next())) : 0
            if !sound || keys != nil { mark(keyed: fl, then: fl, 1) }
            sizes.append(s)
            Self.add(1, d, to: &durations)
            if has & 0x800 != 0 || !delays.isEmpty { Self.add(1, late, to: &delays) }
            count += 1
            place &+= UInt64(s)
        }
        return true
    }

    /// notes which of the next n samples can be shown without the ones before
    private mutating func mark(keyed first: UInt32, then rest: UInt32, _ n: Int) {
        func key(_ f: UInt32) -> Bool { f & 0x1_0000 == 0 }
        if keys == nil {
            if key(first) && (n == 1 || key(rest)) { return }
            keys = (0 ..< count).map { UInt32($0 + 1) }
        }
        for i in 0 ..< n where key(i == 0 ? first : rest) { keys!.append(UInt32(clamping: count + i + 1)) }
    }
}

/// The outside of an MP4 / QuickTime file.
enum MovieFile {
    struct Box: Equatable { var type: BoxType; var start: UInt64; var end: UInt64; var head: Int }

    /// The boxes one behind the other; the last one may go on behind the end of a cut file.
    static func boxes(_ f: MediaFile, limit: Int = 100_000) throws -> [Box] {
        var out: [Box] = []
        var pos: UInt64 = 0
        while f.size >= 8, pos <= f.size - 8, out.count < limit {
            let h = try f.read(pos, 16)
            var n = UInt64(mb32(h, 0)), head = 8
            if n == 1 { n = mb64(h, 8); head = 16 } else if n == 0 { n = f.size - pos }
            guard n >= UInt64(head), isBoxType(h, 4), pos &+ n > pos else { break }
            out.append(Box(type: BoxType(mb32(h, 4)), start: pos, end: pos + n, head: head))
            pos += n
        }
        return out
    }
}

// MARK: - writing an index

/// One track of the new file: whose description it takes, and where its samples lie.
struct NewTrack {
    var track: Int
    var samples: SampleTable
    /// units per second, if not as in the track it is made after
    var timescale: Int?
    /// nothing for so many seconds at the start; then it begins here, in the track's units
    var lead = 0.0
    var mediaTime = 0
}

extension MovieIndex {
    /// A whole 'moov' box.  `created` (seconds since 1904) nil: the dates stay; `notes`: date, place and camera of this index
    /// belong to the new file, too.
    func written(_ plan: [NewTrack], created: UInt64?, notes: Bool) -> [UInt8] {
        let ids = Set(plan.map { tracks[$0.track].id })
        var out: [MovieBox] = []
        var longest = 0
        var number = -1
        for b in boxes {
            switch b.type {
            case "trak":
                number += 1
                guard let new = plan.first(where: { $0.track == number }) else { continue }
                let old = tracks[number]
                let ts = new.timescale ?? old.timescale
                let lead = max(0, Int(near: new.lead * Double(timescale)))
                let shown = Self.scale(max(0, new.samples.shownEnd - new.mediaTime), timescale, ts)
                longest = max(longest, lead + shown)
                out.append(trak(b, new, ts, lead: lead, shown: shown, created: created, others: ids, notes: notes))
            case "mvex", "free", "skip", "wide": continue           // the new file has no fragments
            case "udta", "meta": if notes { out.append(b) }
            default: out.append(b)
            }
        }
        for i in out.indices where out[i].type == "mvhd" {
            out[i].body = Self.dated(out[i].body, middle: 4, created: created, lasting: longest, timescale: nil)
        }
        var bytes: [UInt8] = []
        MovieBox(type: "moov", kids: out).write(to: &bytes)
        return bytes
    }

    private static func scale(_ v: Int, _ a: Int, _ b: Int) -> Int { Int(near: Double(v) * Double(a) / Double(max(1, b))) }

    private func trak(_ b: MovieBox, _ new: NewTrack, _ ts: Int, lead: Int, shown: Int, created: UInt64?, others: Set<UInt32>, notes: Bool) -> MovieBox {
        var edits: [(Int, Int)] = lead > 0 ? [(lead, -1)] : []
        edits.append((shown, max(0, new.mediaTime)))
        let wide = edits.contains { $0.0 > Int(UInt32.max) || $0.1 > Int(Int32.max) }
        var el: [UInt8] = [wide ? 1 : 0, 0, 0, 0]
        el.append32(UInt32(edits.count))
        for (d, t) in edits {
            if wide { el.append64(UInt64(d)); el.append64(UInt64(bitPattern: Int64(t))) }
            else { el.append32(UInt32(d)); el.append32(UInt32(bitPattern: Int32(t))) }
            el.append32(0x1_0000)
        }
        let edts = MovieBox(type: "edts", kids: [MovieBox(type: "elst", body: el)])
        let needed = b["edts"] != nil || lead > 0 || new.mediaTime > 0
        var kids: [MovieBox] = []
        for k in b.kids ?? [] {
            switch k.type {
            case "tkhd":
                kids.append(MovieBox(type: k.type, body: Self.dated(k.body, middle: 8, created: created, lasting: lead + shown, timescale: nil)))
                if needed { kids.append(edts) }
            case "edts": continue
            case "tref":                                    // only to tracks that are there
                let refs: [MovieBox] = MovieBox.read(k.body, 0, k.body.count).compactMap { r in
                    var left: [UInt8] = []
                    for i in stride(from: 0, to: r.body.count - 3, by: 4) where others.contains(mb32(r.body, i)) { left.append32(mb32(r.body, i)) }
                    return left.isEmpty ? nil : MovieBox(type: r.type, body: left)
                }
                if !refs.isEmpty {
                    var body: [UInt8] = []
                    for r in refs { r.write(to: &body) }
                    kids.append(MovieBox(type: k.type, body: body))
                }
            case "mdia":
                var m = k
                for i in m.kids!.indices {
                    if m.kids![i].type == "mdhd" {
                        m.kids![i].body = Self.dated(m.kids![i].body, middle: 4, created: created, lasting: new.samples.span, timescale: ts)
                    }
                    guard m.kids![i].type == "minf", let j = m.kids![i].kids!.firstIndex(where: { $0.type == "stbl" }) else { continue }
                    m.kids![i].kids![j] = new.samples.written(after: m.kids![i].kids![j])
                }
                kids.append(m)
            case "meta", "udta": if notes { kids.append(k) }         // (lens and the like: those of the reference)
            default: kids.append(k)
            }
        }
        return MovieBox(type: b.type, kids: kids)
    }

    /// mvhd, tkhd or mdhd with other dates and another length.  `middle`: bytes between the dates and the length.
    private static func dated(_ b: [UInt8], middle: Int, created: UInt64?, lasting: Int, timescale: Int?) -> [UInt8] {
        let w = b.first == 1 ? 8 : 4
        guard b.count >= 4 + 3 * w + middle else { return b }
        func number(_ i: Int) -> UInt64 { w == 8 ? mb64(b, i) : UInt64(mb32(b, i)) }
        let dates = created.map { [$0, $0] } ?? [number(4), number(4 + w)]
        let values = dates + [UInt64(max(0, lasting))]
        let wide = w == 8 || values.contains { $0 > UInt64(UInt32.max) }
        var out: [UInt8] = [wide ? 1 : 0] + b[1 ..< 4]
        func put(_ v: UInt64) { if wide { out.append64(v) } else { out.append32(UInt32(v)) } }
        put(values[0]); put(values[1])
        if middle == 4, let timescale { out.append32(UInt32(clamping: timescale)) } else { out += b[4 + 2 * w ..< 4 + 2 * w + middle] }
        put(values[2])
        out += b[(4 + 3 * w + middle)...]
        return out
    }
}

private extension SampleTable {
    /// the box 'stbl', with the descriptions of the old one
    func written(after old: MovieBox) -> MovieBox {
        func full(_ t: BoxType, _ fill: (inout [UInt8]) -> Void) -> MovieBox {
            var b: [UInt8] = [0, 0, 0, 0]
            fill(&b)
            return MovieBox(type: t, body: b)
        }
        func runs(_ t: BoxType, _ r: [Run]) -> MovieBox {
            full(t) { b in
                b.append32(UInt32(r.count))
                for x in r { b.append32(UInt32(clamping: x.count)); b.append32(UInt32(truncatingIfNeeded: x.value)) }
            }
        }
        var kids = [old["stsd"] ?? MovieBox(type: "stsd")]
        kids.append(runs("stts", durations))
        if !delays.isEmpty {
            kids.append(runs("ctts", delays))
            if old["cslg"] != nil { kids.append(full("cslg", shownRange)) }
        }
        if let keys {
            kids.append(full("stss") { b in
                b.append32(UInt32(keys.count))
                for k in keys { b.append32(k) }
            })
        }
        for kind in Self.groupKinds {
            guard let says = old.all("sgpd").first(where: { BoxType(mb32($0.body, 4)) == kind }) else { continue }
            // a table made from nothing (not from the spare index): the old one tells only when it says the same of all samples
            var of = groups[kind] ?? []
            if of.isEmpty, let b = old.all("sbgp").first(where: { BoxType(mb32($0.body, 4)) == kind })?.body, b.first == 0, mb32(b, 8) == 1 { of = [Run(count: count, value: Int(mb32(b, 16)))] }
            var fit: [Run] = [], left = count
            for r in of where left > 0 { Self.add(min(left, r.count), r.value, to: &fit); left -= min(left, r.count) }
            Self.add(left, 0, to: &fit)
            guard fit.contains(where: { $0.value != 0 }) else { continue }
            kids.append(says)
            kids.append(full("sbgp") { b in
                b.append32(kind.code)
                b.append32(UInt32(fit.count))
                for r in fit { b.append32(UInt32(clamping: r.count)); b.append32(UInt32(clamping: r.value)) }
            })
        }
        kids.append(full("stsc") { b in
            var list: [(Int, Chunk)] = []
            for (i, c) in chunks.enumerated() where list.last.map({ $0.1.count != c.count || $0.1.description != c.description }) ?? true { list.append((i + 1, c)) }
            b.append32(UInt32(list.count))
            for (i, c) in list { b.append32(UInt32(i)); b.append32(UInt32(clamping: c.count)); b.append32(UInt32(clamping: c.description)) }
        })
        kids.append(full("stsz") { b in
            b.append32(UInt32(clamping: constantSize))
            b.append32(UInt32(clamping: count))
            for s in sizes { b.append32(s) }
        })
        let wide = chunks.contains { $0.offset > UInt64(UInt32.max) }
        kids.append(full(wide ? "co64" : "stco") { b in
            b.append32(UInt32(chunks.count))
            for c in chunks { if wide { b.append64(c.offset) } else { b.append32(UInt32(c.offset)) } }
        })
        return MovieBox(type: "stbl", kids: kids)
    }

    /// 'cslg': how far the pictures are shown before and after they are decoded, and when the first and the last one
    func shownRange(_ b: inout [UInt8]) {
        var least = Int.max, most = Int.min, start = Int.max, end = Int.min
        eachTime { time, late, long in
            least = min(least, late)
            most = max(most, late)
            start = min(start, time + late)
            end = max(end, time + late + long)
        }
        for v in [max(0, -least), least, most, start, end] { b.append32(UInt32(bitPattern: Int32(clamping: v))) }
    }
}
