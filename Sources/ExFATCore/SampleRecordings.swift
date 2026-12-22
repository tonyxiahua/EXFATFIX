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

    /// where each picture lies
    var pictures: [Range<Int>] {
        var out: [Range<Int>] = []
        tables[0].eachChunk { c, first, _ in
            var at = Int(c.offset)
            for k in first ..< first + c.count {
                let n = tables[0].sizes.isEmpty ? tables[0].frameBytes : Int(tables[0].sizes[k])
                out.append(at ..< at + n)
                at += n
            }
        }
        return out
    }

    /// A place near `at` to cut this recording at: the middle of a picture of ordinary size.  (What a cut leaves of a picture is
    /// counted by its bytes.  A key picture from the Mac's encoder can be as large as twenty others, a quarter of a second - how
    /// large is not the same every time when another program is encoding video, too.)
    func calm(_ at: Int) -> Int {
        let all = pictures, sizes = all.map(\.count).sorted()
        guard !sizes.isEmpty else { return at }
        let usual = sizes[sizes.count / 2]
        let near = all.filter { $0.count <= 2 * usual }.min { abs($0.lowerBound - at) < abs($1.lowerBound - at) }
        return near.map { $0.lowerBound + $0.count / 2 } ?? at
    }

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

        /// only the first n
        func first(_ n: Int) -> Takes {
            var t = self
            t.samples = Array(samples.prefix(n))
            return t
        }
        /// ProRes pictures say how fast they follow each other, and how their colours are meant: here other numbers are put in
        func saying(rate code: UInt8? = nil, lasting: Int? = nil, colours: [UInt8]? = nil) -> Takes {
            var t = self
            for k in t.samples.indices {
                if let code { t.samples[k].bytes[21] = t.samples[k].bytes[21] & 0xF0 | code }
                if let lasting { t.samples[k].lasting = lasting }
                if let colours { t.samples[k].bytes.replaceSubrange(22 ..< 25, with: colours) }
            }
            return t
        }
    }

    // MARK: building

    /// Writes the data of a file and notes where everything goes.
    private struct Composer {
        var out: [UInt8]
        var tables: [SampleTable]
        var rnd: TestScene.RNG
        /// the tracks whose samples all have one size, which the index notes as one number
        var alike: Set<Int> = []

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
        /// n moments of plain sound: a tone and a little noise, never silent at its end.  Every value has two or four bytes, the high
        /// one last.  `silent`: as still as a microphone gets - the lowest bit of every value, never a stretch of nothing but zeros
        /// (that is what a lost block of the disk looks like).
        mutating func sound(_ t: Int, _ n: Int, _ bytes: Int, silent: Bool = false) {
            let before = tables[t].count, wide = bytes == 4 ? 2 : 4
            tables[t].chunks.append(.init(offset: UInt64(out.count), count: n))
            tables[t].constantSize = bytes
            tables[t].frameBytes = bytes
            tables[t].count += n
            SampleTable.add(n, 1, to: &tables[t].durations)
            guard !silent else { for k in 0 ..< n * bytes { out.append(k % wide == 0 ? 1 : 0) }; return }
            var b = rnd.bytes(n * bytes)
            for k in 0 ..< n {
                let high = UInt8(bitPattern: Int8(40 * sin(2 * .pi * 440 * Double(before + k) / 48_000)))
                for i in stride(from: k * bytes, to: (k + 1) * bytes, by: wide) { b[i] |= 1; b[i + wide - 1] = high }
            }
            out += b
        }
        /// the last piece lasts so much longer
        mutating func longer(_ t: Int, _ more: Int) {
            guard let l = tables[t].durations.last else { return }
            tables[t].durations[tables[t].durations.count - 1].count -= 1
            tables[t].durations.removeAll { $0.count == 0 }
            SampleTable.add(1, l.value + more, to: &tables[t].durations)
        }
        mutating func border() { out += [UInt8](repeating: 0, count: (16384 - out.count % 16384) % 16384) }
        /// as an index wants it: no list where all are alike
        func finished() -> [SampleTable] {
            tables.indices.map { i in
                var t = tables[i]
                if alike.contains(i), let s = t.sizes.first { t.constantSize = Int(s); t.frameBytes = Int(s); t.sizes = [] }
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

    /// How a track is written: in units of its own, starting later than the picture, or with so many units in front that are not played.
    private struct Style { var timescale: Int?; var later = 0.0; var skipped = 0 }

    /// The box 'mdat' gets its length, the index goes behind it.
    private static func whole(_ c: Composer, mdat: Int, _ index: MovieIndex, _ styles: [Style], spares: [Int] = []) -> SampleRecording {
        var out = c.out
        let tables = c.finished()
        var n: [UInt8] = []
        n.append32(UInt32(out.count - mdat))
        out.replaceSubrange(mdat ..< mdat + 4, with: n)
        out += index.written(plan(tables, styles), created: 3_800_000_000, notes: true)
        return SampleRecording(bytes: out, tables: tables, spares: spares)
    }
    private static func plan(_ tables: [SampleTable], _ styles: [Style]) -> [NewTrack] {
        tables.indices.filter { tables[$0].count > 0 }.map {
            NewTrack(track: $0, samples: tables[$0], timescale: styles[$0].timescale, lead: styles[$0].later, mediaTime: styles[$0].skipped)
        }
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

    /// What one camera or recording has that another one has not.
    struct Camera {
        /// the camera's clock when the recording starts, in microseconds
        var clock = 71_300_000
        var model = "dvtm_test.proto"
        var bits = 8
        /// how it was held: the number the model has for it, and the degrees the picture is turned when it is shown
        var held: (number: Int, degrees: Int)?
        /// the camera could not keep up: behind this picture so many pieces of sound are left out
        var missed: (picture: Int, pieces: Int)?
        /// a program has put the recording together anew: some notes lie behind their picture
        var edited = false
        /// the sound is written so many seconds after its moment; action cameras are ahead of it: -1
        var late = 0.5
        /// where it was recorded, as the camera notes it in the index
        var place: String?
    }

    /// In front of every picture two notes, the first one with the camera's clock and the number of the picture; the sound right behind
    /// a picture, usually half a second after its moment; one timecode at the start.  Tracks: picture, sound if there is any, notes, notes,
    /// timecode.
    static func dji(_ v: Takes, _ a: Takes?, width: Int, height: Int, rate: Double, camera: Camera = Camera(), seed: UInt64) throws -> SampleRecording {
        let picture = v.track.box
        var time: [UInt8] = [0, 0, 0, 0, 0, 0, 0, 0]
        time.append32(30); time.append32(1); time += [30, 0]
        let boxes = [picture] + (a.map { [$0.track.box] } ?? [])
            + [track("meta", "djmd", [], after: picture), track("meta", "dbgi", [], after: picture), track("tmcd", "tmcd", time, after: picture)]
        var m = try index(v.movie, boxes)
        if let held = camera.held { m.turn(0, held.degrees) }
        if let place = camera.place {
            var note: [UInt8] = []
            note.append16(UInt16(place.utf8.count)); note.append16(0x15C7)
            note += Array(place.utf8)
            m.boxes.append(MovieBox(type: "udta", kids: [MovieBox(type: BoxType(0xA978_797A), body: note)]))
        }
        let note = boxes.count - 3
        let front = box("ftyp", words("isom") + [0, 0, 2, 0] + words("isom", "iso2", "mp41")) + box("free", []) + box("free", [UInt8](repeating: 0, count: 460))
        var c = Composer(front + words(BoxType(0), "mdat"), tracks: boxes.count, seed: seed)
        let lasting = v.samples[0].lasting
        let second = Double(v.track.timescale), piece = a.map { Double($0.samples[0].lasting) / Double($0.track.timescale) } ?? 1
        let held = camera.held.map { field(1, $0.number) } ?? []
        var heard = 0
        for (k, s) in v.samples.enumerated() {
            // (a number that is 0 is left out)
            let clock = (k > 0 ? field(1, k) : []) + field(2, camera.clock + Int(Double(k * lasting) / second * 1e6))
            var first = field(3, field(1, clock) + field(3, c.rnd.bytes(30 + Int(c.rnd.next() % 40))))
            if k == 0 {
                first = field(1, field(1, field(1, Array(camera.model.utf8)) + field(10, Array("DJI TestCam4".utf8))) + (camera.model == "dvtm_ac103.proto" ? field(9, held) : []))
                    + field(2, field(3, field(1, width) + field(2, height) + field(3, Float(rate)) + field(5, camera.bits) + field(8, v.track.codec == "hvc1" ? 1 : 0))
                            + (camera.model == "dvtm_PP-101.proto" ? field(5, held) : [])) + first
            }
            let late = camera.edited && k % 4 == 2
            if late { c.put(0, s) }
            c.put(note, Sample(bytes: first, lasting: lasting))
            c.put(note + 1, Sample(bytes: field(1, field(1, k + 1) + field(2, c.rnd.bytes(80 + Int(c.rnd.next() % 200)))), lasting: lasting))
            if k == 0 { c.put(note + 2, Sample(bytes: [0, 0, 0, 0], lasting: lasting * v.samples.count)) }
            if !late { c.put(0, s) }
            if let a {
                let over = Double((k + 1) * lasting) / second
                let until = k == v.samples.count - 1 ? a.samples.count : min(a.samples.count, Int(max(0, over - camera.late) / piece))
                for n in heard ..< max(heard, until) { c.put(1, a.samples[n], chunk: n == heard) }
                heard = max(heard, until)
                if let gap = camera.missed, gap.picture == k {
                    heard += gap.pieces
                    c.longer(1, gap.pieces * a.samples[0].lasting)
                }
            }
        }
        return whole(c, mdat: front.count, m, boxes.map { _ in Style() })
    }

    // MARK: iPhone

    /// Behind `spares` pictures there is a spare index: first a whole one, then what has come since.
    private static func spare(_ c: inout Composer, _ m: MovieIndex, _ styles: [Style], _ old: inout [SampleTable], number: Int) {
        let now = c.finished()
        var b: [UInt8] = []
        if number == 0 {
            let moov = m.written(plan(now, styles), created: 3_800_000_000, notes: true)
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
    /// index.  `own`: as the phone's own camera does it - two sound tracks, the first piece of any length, and notes.  `still`: this
    /// picture stays so many pictures longer, and the sound goes on.
    /// Tracks: picture, sound, or picture, sound, sound, notes.
    /// `sameSize`: all pictures have one size (the caller sees to that), and the index says so with one number.
    /// `early`: the sound begins so many moments before the first picture, and is written at the pace of the pictures: at any cut it
    /// ends that much before them (an app does that; the phone's own camera writes it up to the last picture).
    /// `late`: the sound is written so many moments behind the pictures, and all that is left behind the last one.
    /// `stopped`: the last piece of sound has just so many moments (a real phone writes what is left when the recording is stopped;
    /// the other pieces are multiples of 1104 moments).
    /// `codeBetween` (one sound track): the recorder writes its time code in front of what was left of the sound, as two of the
    /// real recordings have it - the last full piece, four bytes at the next border, `rest` moments of sound at the border after
    /// (1104 in one of them, 2208 in the other).  `less`: so many moments are not written at all (the sound ends before the pictures).
    static func phoneProRes(_ v: Takes, own: Bool, spares: [Int], silentAt: Int? = nil, still: (picture: Int, pictures: Int)? = nil, sameSize: Bool = false,
                            early ahead: Int? = nil, late: Int = 0, stopped: Int? = nil, codeBetween: (less: Int, rest: Int)? = nil, seed: UInt64) throws -> SampleRecording {
        let picture = v.track.box
        let sounds = own ? [8, 16] : [4]
        var boxes = [picture]
        for n in sounds { boxes.append(track("soun", "lpcm", plainSound(channels: n == 16 ? 4 : 2, bits: n == 4 ? 16 : 32), after: picture)) }
        if own { boxes.append(track("meta", "mebx", [], after: picture)) }
        let m = try index(v.movie, boxes)
        // (the phone's own camera starts with the sound a moment before the first picture)
        let early = ahead ?? (own ? 1200 : 0), one = Style(timescale: 48_000, skipped: early)
        let styles = own ? [Style(), one, one, Style()] : [Style(), one]
        let front = box("ftyp", words("qt  ", BoxType(0), "qt  ")) + box("wide", [])
        var c = Composer(front + words(BoxType(0), "mdat"), tracks: boxes.count, seed: seed)
        if sameSize { c.alike = [0] }
        var old = c.tables
        var heard = ahead == nil ? -early : 0, done = 0
        var behind: [Int] = []
        let perPicture = Double(v.samples[0].lasting) / Double(v.track.timescale) * 48_000
        let round = max(1, Int(near: 24_000 / perPicture))          // sound comes every half second
        var longer = 0
        for (k, s) in v.samples.enumerated() {
            c.border()
            if let still, still.picture == k { longer = still.pictures }
            c.put(0, Sample(bytes: s.bytes, lasting: s.lasting * (still?.picture == k ? 1 + longer : 1), late: s.late, key: s.key))
            if k % round == round - 1 || k == v.samples.count - 1 {
                // multiples of 1104 moments, so that the sound is never behind the picture
                let missing = Double(k + 1 + longer) * perPicture - Double(heard) - (k == v.samples.count - 1 ? 0 : Double(late))
                var n = max(1, Int((missing / 1104).rounded(.up))) * 1104
                if let stopped, k == v.samples.count - 1 { n = stopped }
                if own, heard < 0 { n -= 232 }
                if let code = codeBetween, !own, k == v.samples.count - 1, n >= code.rest + 1104 + code.less {
                    c.border(); c.sound(1, n - code.rest - code.less, sounds[0])
                    c.border(); c.out += [0x00, 0x13, 0x0f, 0xb0]
                    c.border(); c.sound(1, code.rest, sounds[0])
                } else {
                    for (i, b) in sounds.enumerated() { c.border(); c.sound(1 + i, n, b, silent: k / round == silentAt) }
                }
                heard += n
                if own {
                    c.border()
                    for i in 0 ..< 3 {
                        var note: [UInt8] = []
                        note.append32(24); note.append32(1)
                        note += c.rnd.bytes(16)
                        c.put(3, Sample(bytes: note, lasting: s.lasting * round / 3), chunk: i == 0)
                    }
                }
            }
            if done < spares.count, k + 1 == spares[done] {
                c.border()
                spare(&c, m, styles, &old, number: done)
                behind.append(c.out.count)
                done += 1
            }
        }
        return whole(c, mdat: front.count, m, styles, spares: behind)
    }

    /// The usual video of a phone: half a second of pictures, then half a second of sound.  Tracks: picture, sound.
    static func phone(_ v: Takes, _ a: Takes, spares: [Int], seed: UInt64) throws -> SampleRecording {
        let m = try index(v.movie, [v.track.box, a.track.box]), styles = [Style(), Style(later: 0.04)]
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
                spare(&c, m, styles, &old, number: done)
                behind.append(c.out.count)
                done += 1
            }
        }
        return whole(c, mdat: front.count, m, styles, spares: behind)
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

    /// One picture, one piece of coded sound or one chunk of plain sound: where it is, and when it is shown.
    private struct Shown { var from: UInt64; var to: UInt64; var time: Double; var perByte = 0.0 }
    private static func shown(_ m: MovieIndex, _ h: BoxType) -> [Shown] {
        guard let t = m.tracks.first(where: { $0.handler == h }) else { return [] }
        let s = t.samples, lasting = s.sizes.isEmpty ? [] : s.durations.flatMap { [Int](repeating: $0.value, count: $0.count) }
        var out: [Shown] = []
        var time = 0
        func now() -> Double { t.seconds(time - t.mediaTime) + Double(t.lead) / Double(m.timescale) }
        s.eachChunk { c, first, n in
            if s.sizes.isEmpty {
                out.append(Shown(from: c.offset, to: c.offset + UInt64(n), time: now(), perByte: t.seconds(1) / Double(max(1, s.frameBytes))))
                time += c.count
                return
            }
            var at = c.offset
            for k in first ..< first + c.count {
                out.append(Shown(from: at, to: at + UInt64(s.sizes[k]), time: now()))
                at += UInt64(s.sizes[k])
                time += lasting[k]
            }
        }
        return out
    }

    /// For a copy in which something is missing: how many of this recording's pictures are in it, how many of its pictures and pieces
    /// of sound are none, how many of the pictures are damaged ones, and how far picture and sound are apart, in seconds - both the
    /// usual piece and the worst one (nil: there is no sound behind `hole`).
    func steps(_ fixed: String, behind hole: Int) -> (pictures: Int, foreign: Int, torn: Int, usual: Double?, worst: Double?)? {
        guard let f = try? MediaFile(path: fixed), let new = try? MovieIndex.of(f), let mine = MovieIndex.inside(bytes) else { return nil }
        let v0 = Dictionary(uniqueKeysWithValues: Self.shown(mine, "vide").map { ($0.from, $0) })
        let a0 = Self.shown(mine, "soun").sorted { $0.from < $1.from }
        let v1 = Self.shown(new, "vide").sorted { $0.from < $1.from }, sound1 = Self.shown(new, "soun")
        /// when this recording has the sound that is at this place
        func heard(_ at: UInt64) -> Double? {
            var low = 0, high = a0.count
            while low < high { let m = (low + high) / 2; if a0[m].from <= at { low = m + 1 } else { high = m } }
            guard low > 0, case let s = a0[low - 1], at < s.to, s.perByte > 0 || at == s.from else { return nil }
            return s.time + Double(at - s.from) * s.perByte
        }
        func isMine(_ s: Shown) -> Bool { v0[s.from].map { $0.to == s.to } ?? false }
        func now(_ s: Shown) -> [UInt8] { (try? f.read(s.from, Int(s.to - s.from))) ?? [] }
        guard let last = v1.last, let one = v1.first(where: { isMine($0) && $0.from >= hole }) else { return nil }
        let own = v1.filter(isMine)
        // a picture at its place with other bytes in it is a damaged one
        let torn = own.filter { Int($0.to) > bytes.count || now($0)[...] != bytes[Int($0.from) ..< Int($0.to)] }.count
        // Sound that is none of this recording's.  Coded: in front of the last picture (silence that was put in lies behind everything
        // else).  Plain: wherever it is not silent.  And what lies at the place of this recording's sound with other bytes in it.
        let plain = sound1.contains { $0.perByte > 0 }
        func spoiled(_ s: Shown) -> Bool { Int(s.to) > bytes.count || now(s)[...] != bytes[Int(s.from) ..< Int(s.to)] }
        // (The silence that was put in is one piece of a few bytes behind everything else, played again and again.  Where the recording
        // was cut, a piece of its own sound can start at just that place: that is no foreign sound, and it is not out of step.)
        let a1 = sound1.filter { s in plain || s.from < last.to || s.to - s.from > 16 }
        let odd = a1.filter { s in heard(s.from) == nil ? (plain ? now(s).contains { $0 != 0 } : s.from < last.from) : spoiled(s) }.count
        var off: [Double]
        if plain {
            // Plain sound comes in pieces of half a second: the one at the hole cannot be in step from its first moment on.  Those
            // behind it have to be heard as much earlier than in the whole recording as the pictures there are shown.
            let earlier = v0[one.from]!.time - one.time
            off = a1.filter { $0.from > one.from }.compactMap { s in heard(s.from).map { abs($0 - s.time - earlier) } }
        } else {
            // Coded sound comes in pieces of a fiftieth of a second: each one is as much earlier as the picture that is shown then.
            let film = own.map { (time: $0.time, earlier: v0[$0.from]!.time - $0.time) }.sorted { $0.time < $1.time }
            func earlier(_ t: Double) -> Double { (film.last { $0.time <= t } ?? film[0]).earlier }
            off = a1.compactMap { s in heard(s.from).map { h in min(abs(h - s.time - earlier(s.time - 0.022)), abs(h - s.time - earlier(s.time + 0.022))) } }
            if !a1.contains(where: { $0.from > one.from && heard($0.from) != nil }) { off = [] }
        }
        off.sort()
        return (own.count, v1.count - own.count + odd, torn, off.isEmpty ? nil : off[off.count / 2], off.last)
    }

    /// A copy that starts somewhere else, so that every place is another one: is each of its pictures one of this recording's, in their
    /// order and without a gap, and each piece of coded sound, too?  The number of pictures; nil: no.
    func pictures(in fixed: String) -> Int? {
        guard let f = try? MediaFile(path: fixed), let new = try? MovieIndex.of(f), let mine = MovieIndex.inside(bytes) else { return nil }
        for h in ["soun", "vide"] as [BoxType] {
            var there: [ArraySlice<UInt8>: Int] = [:]
            for (k, s) in Self.shown(mine, h).enumerated() { there[bytes[Int(s.from) ..< Int(s.to)]] = k }
            let numbers = Self.shown(new, h).map { s in (try? f.read(s.from, Int(s.to - s.from))).flatMap { there[$0[...]] } }
            guard !numbers.contains(nil), zip(numbers, numbers.dropFirst()).allSatisfy({ $0! + 1 == $1! }) else { return nil }
            if h == "vide" { return numbers.count }
        }
        return nil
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
