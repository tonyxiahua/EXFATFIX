import Foundation
import AVFoundation

// Recordings laid out as DJI cameras and iPhones write them, made here: so the self-test can cut and repair them without any
// real footage.  Picture and sound come from the Mac's own encoders; where they lie in the file, the notes between them and
// the spare index are as those cameras do it.

/// One whole file, and where every picture, piece of sound and note in it lies.
struct SampleRecording {
    var bytes: [UInt8]
    /// as in its index, in the order of the tracks
    var tables: [SampleTable]
    /// behind the spare indexes, if there are any
    var spares: [Int] = []

    /// One picture or piece of sound, coded.
    struct Sample { var bytes: [UInt8]; var lasting: Int; var late = 0; var key = true }

    /// What an encoder made, piece by piece, and the track it wrote.
    struct Takes {
        var movie: MovieIndex
        var track: MovieTrack
        var samples: [Sample] = []

        init(_ path: String, _ handler: BoxType) throws {
            let f = try MediaFile(path: path)
            guard let m = try MovieIndex.of(f), let t = m.tracks.first(where: { $0.handler == handler }) else {
                throw SampleFiles.Failed(description: "读不了测试视频")
            }
            movie = m
            track = t
            let s = t.samples
            var places: [(UInt64, Int)] = []
            s.eachChunk { c, first, _ in
                var at = c.offset
                for k in first ..< first + c.count {
                    let n = s.sizes.isEmpty ? s.frameBytes : Int(s.sizes[k])
                    places.append((at, n))
                    at += UInt64(n)
                }
            }
            let lasting = s.durations.flatMap { [Int](repeating: $0.value, count: $0.count) }
            let late = s.delays.flatMap { [Int](repeating: $0.value, count: $0.count) }
            let keys = s.keys.map(Set.init)
            for (k, p) in places.enumerated() {
                samples.append(Sample(bytes: try f.read(p.0, p.1), lasting: k < lasting.count ? lasting[k] : lasting.last ?? 1,
                                      late: k < late.count ? late[k] : 0, key: keys?.contains(UInt32(k + 1)) ?? true))
            }
        }
    }

    // MARK: building

    /// Writes the data of a file and notes where everything goes.
    private struct Composer {
        var out: [UInt8]
        var tables: [SampleTable]
        var rnd: TestScene.RNG

        init(_ front: [UInt8], tracks: Int, seed: UInt64) { out = front; tables = Array(repeating: SampleTable(), count: tracks); rnd = TestScene.RNG(s: seed) }

        /// `chunk`: it starts a new chunk
        mutating func put(_ t: Int, _ s: Sample, chunk: Bool = true) {
            if chunk { tables[t].chunks.append(.init(offset: UInt64(out.count), count: 1)) } else { tables[t].chunks[tables[t].chunks.count - 1].count += 1 }
            tables[t].sizes.append(UInt32(s.bytes.count))
            tables[t].count += 1
            SampleTable.add(1, s.lasting, to: &tables[t].durations)
            SampleTable.add(1, s.late, to: &tables[t].delays)
            if s.key { tables[t].keys = (tables[t].keys ?? []) + [UInt32(tables[t].count)] }
            out += s.bytes
        }
        /// n moments of plain sound: noise, never silent at its end
        mutating func sound(_ t: Int, _ n: Int, _ bytes: Int, silent: Bool = false) {
            tables[t].chunks.append(.init(offset: UInt64(out.count), count: n))
            tables[t].constantSize = bytes
            tables[t].frameBytes = bytes
            tables[t].count += n
            SampleTable.add(n, 1, to: &tables[t].durations)
            out += silent ? [UInt8](repeating: 0, count: n * bytes) : rnd.bytes(n * bytes).map { $0 | 1 }
        }
        mutating func border() { out += [UInt8](repeating: 0, count: (16384 - out.count % 16384) % 16384) }
        /// as an index wants it: no list where all are alike
        func finished() -> [SampleTable] {
            tables.map { t in
                var t = t
                if t.keys?.count == t.count { t.keys = nil }
                if !t.delays.contains(where: { $0.value != 0 }) { t.delays = [] }
                return t
            }
        }
    }

    static func box(_ t: BoxType, _ body: [UInt8]) -> [UInt8] {
        var b: [UInt8] = []
        MovieBox(type: t, body: body).write(to: &b)
        return b
    }
    private static func words(_ w: BoxType...) -> [UInt8] { w.reduce(into: []) { $0.append32($1.code) } }

    /// A track for plain sound or notes, made after the one of the picture.
    private static func track(_ handler: BoxType, _ codec: BoxType, _ rest: [UInt8], after picture: MovieBox) -> MovieBox {
        var sd: [UInt8] = []
        sd.append32(0); sd.append32(1); sd.append32(UInt32(16 + rest.count)); sd.append32(codec.code)
        sd += [0, 0, 0, 0, 0, 0, 0, 1] + rest
        return picture.changed("hdlr") { if BoxType(mb32($0.body, 8)) == "vide" { $0.body.replaceSubrange(8 ..< 12, with: words(handler)) } }
            .changed("vmhd") { $0 = handler == "soun" ? MovieBox(type: "smhd", body: [UInt8](repeating: 0, count: 8)) : MovieBox(type: "nmhd", body: [0, 0, 0, 0]) }
            .changed("stsd") { $0.body = sd }
            .changed("tkhd") { let n = $0.body.count; if n >= 8 { $0.body.replaceSubrange(n - 8 ..< n, with: [UInt8](repeating: 0, count: 8)) } }
    }
    /// the description of plain sound as iPhones write it
    private static func plainSound(channels: Int, bits: Int) -> [UInt8] {
        var b: [UInt8] = []
        b.append16(2); b.append16(0); b.append32(0); b.append16(3); b.append16(16); b.append16(0xFFFE); b.append16(0); b.append32(0x1_0000)
        b.append32(72); b.append64((48_000.0).bitPattern); b.append32(UInt32(channels)); b.append32(0x7F00_0000); b.append32(UInt32(bits))
        b.append32(12); b.append32(UInt32(channels * bits / 8)); b.append32(1)
        return b
    }

    /// An index that names these tracks, numbered from 1.
    private static func index(_ movie: MovieIndex, _ tracks: [MovieBox]) throws -> MovieIndex {
        var kids = movie.boxes.filter { $0.type == "mvhd" }
        for (i, t) in tracks.enumerated() {
            kids.append(t.changed("tkhd") { b in
                var id: [UInt8] = []
                id.append32(UInt32(i + 1))
                let at = b.body.first == 1 ? 20 : 12
                b.body.replaceSubrange(at ..< at + 4, with: id)
            })
        }
        var b: [UInt8] = []
        MovieBox(type: "moov", kids: kids).write(to: &b)
        guard let m = MovieIndex(b) else { throw SampleFiles.Failed(description: "做不了测试视频的索引") }
        return m
    }

    /// The box 'mdat' gets its length, the index goes behind it.
    private static func whole(_ c: Composer, mdat: Int, _ index: MovieIndex, timescales: [Int?], spares: [Int] = []) -> SampleRecording {
        var out = c.out
        let tables = c.finished()
        var n: [UInt8] = []
        n.append32(UInt32(out.count - mdat))
        out.replaceSubrange(mdat ..< mdat + 4, with: n)
        out += index.written(plan(tables, timescales), created: 3_800_000_000, notes: true)
        return SampleRecording(bytes: out, tables: tables, spares: spares)
    }
    private static func plan(_ tables: [SampleTable], _ timescales: [Int?]) -> [NewTrack] {
        tables.indices.filter { tables[$0].count > 0 }.map { NewTrack(track: $0, samples: tables[$0], timescale: timescales[$0]) }
    }

    // MARK: DJI

    /// Notes are fields with a number, and their length in front.
    private static func number(_ v: UInt64) -> [UInt8] {
        var v = v
        var b: [UInt8] = []
        while v > 127 { b.append(UInt8(v & 127) | 128); v >>= 7 }
        return b + [UInt8(v)]
    }
    private static func field(_ n: Int, _ b: [UInt8]) -> [UInt8] { number(UInt64(n << 3 | 2)) + number(UInt64(b.count)) + b }
    private static func field(_ n: Int, _ v: Int) -> [UInt8] { number(UInt64(n << 3)) + number(UInt64(v)) }
    private static func field(_ n: Int, _ v: Float) -> [UInt8] { number(UInt64(n << 3 | 5)) + (0 ..< 4).map { UInt8(truncatingIfNeeded: v.bitPattern >> UInt32(8 * $0)) } }

    /// In front of every picture two notes; the sound right behind a picture, half a second after its moment; one timecode at
    /// the start.  Tracks: picture, sound, notes, notes, timecode.
    static func dji(_ v: Takes, _ a: Takes, width: Int, height: Int, rate: Double, seed: UInt64) throws -> SampleRecording {
        let picture = v.track.box
        var time: [UInt8] = [0, 0, 0, 0, 0, 0, 0, 0]
        time.append32(30); time.append32(1); time += [30, 0]
        let m = try index(v.movie, [picture, a.track.box, track("meta", "djmd", [], after: picture), track("meta", "dbgi", [], after: picture),
                                    track("tmcd", "tmcd", time, after: picture)])
        let front = box("ftyp", words("isom") + [0, 0, 2, 0] + words("isom", "iso2", "mp41")) + box("free", []) + box("free", [UInt8](repeating: 0, count: 460))
        var c = Composer(front + words(BoxType(0), "mdat"), tracks: 5, seed: seed)
        let lasting = v.samples[0].lasting
        let second = Double(v.track.timescale), piece = Double(a.samples[0].lasting) / Double(a.track.timescale)
        var heard = 0
        for (k, s) in v.samples.enumerated() {
            var note = field(3, field(1, k + 1) + field(2, k * 33_333) + field(3, c.rnd.bytes(30 + Int(c.rnd.next() % 40))))
            if k == 0 {
                note = field(1, field(1, field(1, Array("dvtm_test.proto".utf8)) + field(10, Array("DJI TestCam4".utf8))))
                    + field(2, field(3, field(1, width) + field(2, height) + field(3, Float(rate)) + field(5, 8) + field(8, v.track.codec == "hvc1" ? 1 : 0))) + note
            }
            c.put(2, Sample(bytes: note, lasting: lasting))
            c.put(3, Sample(bytes: field(1, field(1, k + 1) + field(2, c.rnd.bytes(80 + Int(c.rnd.next() % 200)))), lasting: lasting))
            if k == 0 { c.put(4, Sample(bytes: [0, 0, 0, 0], lasting: lasting * v.samples.count)) }
            c.put(0, s)
            if k % 15 == 14 || k == v.samples.count - 1 {
                let until = k == v.samples.count - 1 ? a.samples.count : min(a.samples.count, Int((Double((k - 14) * lasting) / second / piece)))
                for n in heard ..< max(heard, until) { c.put(1, a.samples[n], chunk: n == heard) }
                heard = max(heard, until)
            }
        }
        return whole(c, mdat: front.count, m, timescales: [nil, nil, nil, nil, nil])
    }

    // MARK: iPhone

    /// Behind `spares` pictures there is a spare index: first a whole one, then what has come since.
    private static func spare(_ c: inout Composer, _ m: MovieIndex, _ timescales: [Int?], _ old: inout [SampleTable], number: Int) {
        let now = c.finished()
        var b: [UInt8] = []
        if number == 0 {
            let moov = m.written(plan(now, timescales), created: 3_800_000_000, notes: true)
            var top = MovieBox.read(moov, 0, moov.count)[0]
            top.type = "hoov"
            var extends: [MovieBox] = []
            for (i, t) in now.enumerated() {
                var x: [UInt8] = [0, 0, 0, 0]
                x.append32(UInt32(i + 1)); x.append32(1); x.append32(UInt32(t.durations.first?.value ?? 1)); x.append32(UInt32(t.constantSize)); x.append32(0)
                extends.append(MovieBox(type: "trex", body: x))
            }
            top.kids!.append(MovieBox(type: "mvex", kids: extends))
            top.write(to: &b)
        } else {
            var kids: [MovieBox] = []
            var x: [UInt8] = [0, 0, 0, 0]
            x.append32(UInt32(number))
            kids.append(MovieBox(type: "mfhd", body: x))
            for (i, t) in c.tables.enumerated() {
                let from = old[i].chunks.count
                guard from < t.chunks.count else { continue }
                let base = t.chunks[from].offset
                var h: [UInt8] = [0, 0, 0, 1]
                h.append32(UInt32(i + 1)); h.append64(base)
                var runs = [MovieBox(type: "tfhd", body: h)]
                let late = t.delays.flatMap { [Int](repeating: $0.value, count: $0.count) }, keys = Set(t.keys ?? [])
                var k = old[i].count
                for chunk in t.chunks[from...] {
                    var r: [UInt8] = []
                    r.append32(t.sizes.isEmpty ? 0x1 : 0xE01); r.append32(UInt32(chunk.count)); r.append32(UInt32(chunk.offset - base))
                    if !t.sizes.isEmpty {
                        for n in k ..< k + chunk.count {
                            r.append32(t.sizes[n]); r.append32(keys.contains(UInt32(n + 1)) ? 0 : 0x1_0000); r.append32(UInt32(bitPattern: Int32(late[n])))
                        }
                    }
                    k += chunk.count
                    runs.append(MovieBox(type: "trun", body: r))
                }
                kids.append(MovieBox(type: "traf", kids: runs))
            }
            MovieBox(type: "moof", kids: kids).write(to: &b)
        }
        old = c.tables
        c.out += b
    }

    /// ProRes: everything starts at a multiple of 16 KB, the sound is plain.  `spares`: behind so many pictures there is a spare
    /// index.  `own`: as the phone's own camera does it - two sound tracks, the first piece of any length, and notes.
    /// Tracks: picture, sound, or picture, sound, sound, notes.
    static func phoneProRes(_ v: Takes, own: Bool, spares: [Int], silentAt: Int? = nil, seed: UInt64) throws -> SampleRecording {
        let picture = v.track.box
        let sounds = own ? [8, 16] : [4]
        var boxes = [picture]
        for n in sounds { boxes.append(track("soun", "lpcm", plainSound(channels: n == 16 ? 4 : 2, bits: n == 4 ? 16 : 32), after: picture)) }
        if own { boxes.append(track("meta", "mebx", [], after: picture)) }
        let m = try index(v.movie, boxes)
        let timescales: [Int?] = own ? [nil, 48_000, 48_000, nil] : [nil, 48_000]
        let front = box("ftyp", words("qt  ", BoxType(0), "qt  ")) + box("wide", [])
        var c = Composer(front + words(BoxType(0), "mdat"), tracks: boxes.count, seed: seed)
        var old = c.tables
        var heard = 0, done = 0
        var behind: [Int] = []
        let perPicture = Double(v.samples[0].lasting) / Double(v.track.timescale) * 48_000
        for (k, s) in v.samples.enumerated() {
            c.border()
            c.put(0, s)
            if k % 15 == 14 || k == v.samples.count - 1 {
                // multiples of 1104 moments, so that the sound is never behind the picture
                let missing = Double(k + 1) * perPicture - Double(heard)
                var n = max(1, Int((missing / 1104).rounded(.up))) * 1104
                if own, heard == 0 { n -= 232 }
                for (i, b) in sounds.enumerated() { c.border(); c.sound(1 + i, n, b, silent: k / 15 == silentAt) }
                heard += n
                if own {
                    c.border()
                    for i in 0 ..< 3 {
                        var note: [UInt8] = []
                        note.append32(24); note.append32(1)
                        note += c.rnd.bytes(16)
                        c.put(3, Sample(bytes: note, lasting: s.lasting * 5), chunk: i == 0)
                    }
                }
            }
            if done < spares.count, k + 1 == spares[done] {
                c.border()
                spare(&c, m, timescales, &old, number: done)
                behind.append(c.out.count)
                done += 1
            }
        }
        return whole(c, mdat: front.count, m, timescales: timescales, spares: behind)
    }

    /// The usual video of a phone: half a second of pictures, then half a second of sound.  Tracks: picture, sound.
    static func phone(_ v: Takes, _ a: Takes, spares: [Int], seed: UInt64) throws -> SampleRecording {
        let m = try index(v.movie, [v.track.box, a.track.box])
        let front = box("ftyp", words("qt  ", BoxType(0), "qt  ")) + box("wide", [])
        var c = Composer(front + words(BoxType(0), "mdat"), tracks: 2, seed: seed)
        var old = c.tables
        var heard = 0, done = 0
        var behind: [Int] = []
        let piece = Double(a.samples[0].lasting) / Double(a.track.timescale)
        for (k, s) in v.samples.enumerated() {
            c.put(0, s, chunk: k % 15 == 0)
            if k % 15 == 14 || k == v.samples.count - 1 {
                let until = min(a.samples.count, Int(Double((k + 1) * s.lasting) / Double(v.track.timescale) / piece))
                for n in heard ..< max(heard, until) { c.put(1, a.samples[n], chunk: n == heard) }
                heard = max(heard, until)
            }
            if done < spares.count, k + 1 == spares[done] {
                spare(&c, m, [nil, nil], &old, number: done)
                behind.append(c.out.count)
                done += 1
            }
        }
        return whole(c, mdat: front.count, m, timescales: [nil, nil], spares: behind)
    }

    // MARK: comparing

    /// What a repaired copy has too much, too little or in the wrong place, compared with this recording cut at `cut`;
    /// nil: nothing.  One picture, note and piece of sound at the cut may be missing.  `upTo`: only what lies before is expected.
    func differs(_ fixed: String, cut: Int, upTo: Int? = nil) -> String? {
        let cut = upTo ?? cut
        guard let f = try? MediaFile(path: fixed), let new = try? MovieIndex.of(f), let mine = MovieIndex.inside(bytes) else { return "没有索引" }
        func places(_ s: SampleTable) -> [(UInt64, Int)] {
            var out: [(UInt64, Int)] = []
            s.eachChunk { c, first, n in
                if s.sizes.isEmpty {                        // plain sound: pieces, joined
                    if let l = out.last, l.0 + UInt64(l.1) == c.offset { out[out.count - 1].1 += Int(n) } else { out.append((c.offset, Int(n))) }
                } else {
                    var at = c.offset
                    for k in first ..< first + c.count { out.append((at, Int(s.sizes[k]))); at += UInt64(s.sizes[k]) }
                }
            }
            return out
        }
        for t in mine.tracks where t.codec != "mebx" {
            guard let n = new.tracks.first(where: { $0.id == t.id }) else { return "少了 \(t.codec)" }
            guard t.codec == "mp4a" ? AudioConfig.of(n.entry) == AudioConfig.of(t.entry) : n.entry == t.entry, n.timescale == t.timescale else { return "\(t.codec) 的说明不一样" }
            let a = places(t.samples), b = places(n.samples)
            if t.samples.sizes.isEmpty, t.handler == "soun" {
                var left = b.reduce(0) { $0 + $1.1 }
                let there = a.reduce(0) { $0 + min($1.1, max(0, cut - Int($1.0))) }
                if there - left >= 1104 * t.samples.frameBytes || left > there { return "声音多了或少了：\(left) / \(there)" }
                for (x, y) in zip(a, b) {
                    if x.0 != y.0 || (y.1 != x.1 && y.1 != left) { return "声音的位置不对：\(y) / \(x)" }
                    left -= y.1
                }
                continue
            }
            let there = a.prefix { Int($0.0) + $0.1 <= cut }.count
            guard zip(a, b).allSatisfy({ $0.0 == $1.0 && $0.1 == $1.1 }) else { return "\(t.codec) 的位置不对" }
            guard b.count <= there, b.count >= there - 1 else { return "\(t.codec) 有 \(b.count) 个，该有 \(there) 个" }
            if t.handler == "vide" {
                guard (n.samples.keys ?? []) == (t.samples.keys ?? []).filter({ $0 <= UInt32(b.count) }) else { return "关键画面的名单不对" }
            }
            func times(_ r: [SampleTable.Run]) -> [Int] { Array(r.flatMap { [Int](repeating: $0.value, count: $0.count) }.prefix(b.count)) }
            guard t.handler == "tmcd" || times(n.samples.durations) == times(t.samples.durations) else { return "\(t.codec) 的时间不对" }
            guard times(n.samples.delays).filter({ $0 != 0 }) == times(t.samples.delays).filter({ $0 != 0 }) else { return "画面的先后不对" }
            guard abs(Double(n.mediaTime - t.mediaTime) / Double(t.timescale) - Double(n.lead - t.lead) / Double(new.timescale)) < 0.001 else { return "\(t.codec) 开始的时间不对" }
        }
        return nil
    }

    /// For a copy in which something is missing in the middle: how many of this recording's pictures are in it, how many of its
    /// pictures and pieces of sound are none, and how far picture and sound are apart behind `hole`, in seconds - both the
    /// usual piece and the worst one.
    func steps(_ fixed: String, behind hole: Int) -> (pictures: Int, foreign: Int, usual: Double, worst: Double)? {
        guard let f = try? MediaFile(path: fixed), let new = try? MovieIndex.of(f), let mine = MovieIndex.inside(bytes) else { return nil }
        func moments(_ m: MovieIndex, _ h: BoxType) -> [UInt64: Double] {
            guard let t = m.tracks.first(where: { $0.handler == h }) else { return [:] }
            let lasting = t.samples.durations.flatMap { [Int](repeating: $0.value, count: $0.count) }
            var out: [UInt64: Double] = [:]
            var time = 0
            t.samples.eachChunk { c, first, _ in
                var at = c.offset
                for k in first ..< first + c.count {
                    out[at] = t.seconds(time - t.mediaTime) + Double(t.lead) / Double(m.timescale)
                    at += UInt64(t.samples.sizes[k])
                    time += lasting[k]
                }
            }
            return out
        }
        let v0 = moments(mine, "vide"), v1 = moments(new, "vide"), a0 = moments(mine, "soun"), a1 = moments(new, "soun")
        // how much earlier than in the whole recording a picture and a piece of sound are shown behind the hole
        let pictures = v1.keys.filter { v0[$0] != nil && $0 > hole }.sorted()
        guard let one = pictures.first else { return nil }
        let earlier = v0[one]! - v1[one]!
        let off = a1.keys.filter { a0[$0] != nil && $0 > one }.map { abs(a0[$0]! - a1[$0]! - earlier) }.sorted()
        guard !off.isEmpty else { return nil }
        // (silence that was put in lies behind everything else)
        let end = v1.keys.max()!
        return (v1.keys.filter { v0[$0] != nil }.count, v1.keys.filter { v0[$0] == nil }.count + a1.keys.filter { a0[$0] == nil && $0 < end }.count,
                off[off.count / 2], off.last!)
    }
}

extension MovieIndex {
    /// the index of a file that is held in memory
    static func inside(_ b: [UInt8]) -> MovieIndex? {
        var p = 0
        while p + 8 <= b.count {
            let n = Int(mb32(b, p))
            guard n >= 8, p + n <= b.count else { return nil }
            if BoxType(mb32(b, p + 4)) == "moov" { return MovieIndex(Array(b[p ..< p + n])) }
            p += n
        }
        return nil
    }
}

private extension MovieBox {
    /// with every box of this type inside changed
    func changed(_ t: BoxType, _ change: (inout MovieBox) -> Void) -> MovieBox {
        var b = self
        if b.type == t { change(&b) }
        b.kids = b.kids?.map { $0.changed(t, change) }
        return b
    }
}
