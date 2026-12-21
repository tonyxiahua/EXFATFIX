import Foundation
import Darwin

/// Makes a playable copy of a recording that has lost its index.  See IndexRebuild.swift for how.  Only reads the recording
/// and the reference; writes one new file.
public final class IndexRebuild {
    public struct Options {
        /// the file is a piece out of the middle of a recording: it has no start of its own.  The new one starts at the first
        /// picture that can be shown without the ones before.
        public var piece = false
        /// pieces: where to start looking
        public var start: UInt64 = 0
        /// when the recording was made, in seconds since 1970; nil: from the file's name or date
        public var created: Int64?
        /// borders: the sound starts so many seconds before the picture; nil: as in the reference
        public var soundAhead: Double?
        public init() {}
    }
    public enum Phase: String, Codable { case finding, writing }

    private let brokenPath: String
    private let referencePath: String?
    private let outPath: String
    private let options: Options
    private let stop: StopFlag
    /// which half it is in, and how far (0...1)
    private let progress: (Phase, Double) -> Void

    private var f: MediaFile!
    private var place: DataPlace?
    private var report = RebuildReport(method: .own)
    private var lastSaid = Date.distantPast

    public init(broken: String, reference: String?, output: String, options: Options = Options(), stop: StopFlag = StopFlag(),
                progress: @escaping (Phase, Double) -> Void = { _, _ in }) {
        brokenPath = resolvedPath(broken)
        referencePath = reference.map(resolvedPath)
        outPath = output
        self.options = options
        self.stop = stop
        self.progress = progress
    }

    /// What the new file is made of.
    private struct Draft {
        var index: MovieIndex
        var tracks: [NewTrack]
        /// the index is the recording's own: its dates and notes belong to it
        var own = false
        /// silence that belongs behind the data, for the places where sound is missing
        var silence: [UInt8] = []
        /// behind the last byte that is needed
        var end: UInt64 = 0
        /// the first one (pieces only; otherwise the file is taken from its start)
        var start: UInt64 = 0
        /// the seconds one byte of the recording stands for; nil: as in the whole new file
        var perByte: Double?
    }

    public func run() throws -> RebuildReport {
        let began = Date()
        let draft: Draft
        do {
            f = try MediaFile(path: brokenPath)
            place = options.piece ? nil : try DataPlace(f)
            draft = try make()
        } catch let e as MediaReadError {
            throw RebuildError(.read, "这段坏视频读不出来：\(e)", code: e.code, path: brokenPath)
        }
        let v = draft.tracks[0]
        // half a picture may lie in front of the empty rest
        report.blankAtEnd = isBlank(from: draft.end + UInt64(v.samples.sizes.max() ?? 0), to: dataEnd)
        let vt = draft.index.tracks[v.track]
        report.codec = vt.codec.description
        report.width = Int(mb16(vt.entry, 32))
        report.height = Int(mb16(vt.entry, 34))
        report.pictures = v.samples.count
        let scale = Double(v.timescale ?? vt.timescale)
        report.seconds = Double(v.samples.span) / scale
        report.rate = scale / Double(max(1, SampleTable.main(v.samples.durations)))
        if let s = draft.tracks.first(where: { draft.index.tracks[$0.track].handler == "soun" }) {
            report.sound = Double(max(0, s.samples.span - s.mediaTime)) / Double(draft.index.tracks[s.track].timescale)
        }
        report.bytesUsed = draft.end - draft.start
        if !report.blankAtEnd, report.bytesUsed > 0, dataEnd > draft.end {
            // half a picture at the end is what a cut leaves
            let lost = Double(dataEnd - draft.end) * (draft.perByte ?? report.seconds / Double(report.bytesUsed))
            report.lostAtEnd = lost > 2.5 / max(1, report.rate) ? lost : 0
        }
        report.keptDate = draft.own
        report.bytesOut = try write(draft)
        report.took = Date().timeIntervalSince(began)
        return report
    }

    private var dataStart: UInt64 { place?.start ?? options.start }
    private var dataEnd: UInt64 { min(place?.end ?? f.size, limit ?? .max) }
    /// only a trial: nothing behind this place is looked at
    private var limit: UInt64?

    /// Would this way get anything out of the recording with this reference?  Reads a little of both.
    public static func canTry(_ broken: String, with reference: String, stop: StopFlag = StopFlag()) -> Bool {
        let r = IndexRebuild(broken: broken, reference: reference, output: "", stop: stop)
        guard let f = try? MediaFile(path: r.brokenPath) else { return false }
        r.f = f
        r.place = try? DataPlace(f)                         // nil: even the file's very start is lost
        r.limit = r.dataStart + 64 << 20
        guard let d = try? r.make() else { return false }
        return d.tracks[0].samples.count >= 2
    }

    private func make() throws -> Draft {
        if let place, limit == nil {
            if let own = try OwnIndex.find(f, place, all: true, tick: { [self] in try tick(.finding, at: $0) }) {
                do { return try fromOwnIndex(own) } catch let e as RebuildError where e.reason == .nothing && referencePath != nil {
                    report = RebuildReport(method: .own)            // the reference may do
                }
            }
        }
        guard let referencePath else { throw RebuildError(.reference, "这段视频里没有备用索引，要有一段参照视频才能修。") }
        let mine = try place.flatMap { try ClipHead.of(f, $0) }
        let profile: RecordingProfile
        do {
            let r = try MediaFile(path: referencePath)
            if let mine { try Self.compare(mine, try DataPlace(r).flatMap { try ClipHead.of(r, $0) }) }
            profile = try RecordingProfile(r)
        } catch let e as MediaReadError {
            throw RebuildError(.read, "参照视频读不出来：\(e)", code: e.code, path: referencePath)
        }
        switch profile.layout {
        case .groups(let g): return try fromGroups(profile, g)
        case .borders(let b): return try fromBorders(profile, b)
        }
    }

    /// Both say what they were recorded with: does it fit?
    private static func compare(_ mine: ClipHead, _ head: ClipHead?) throws {
        switch head.map(mine.fit) ?? .otherKind {
        case .same, .close: break
        case .otherSize: throw RebuildError(.settings, "参照视频的画面大小不一样：坏的是 \(mine.width)×\(mine.height)，参照是 \(head!.width)×\(head!.height)。")
        case .otherRate: throw RebuildError(.settings, "参照视频的帧率不一样：坏的是 \(say(mine.rate)) 帧，参照是 \(say(head!.rate)) 帧。")
        case .otherCodec: throw RebuildError(.settings, "参照视频的编码不一样：坏的是 \(mine.hevc == true ? "H.265" : "H.264")。")
        case .otherCamera: throw RebuildError(.settings, "参照视频不是同一种机型拍的。")
        case .otherKind: throw RebuildError(.settings, "参照视频不是同一种相机、同样设置直接录出来的。")
        }
    }

    /// Is there nothing but one and the same byte?  A camera takes room for a recording before it fills it.  Looks at all of
    /// it, or at many places when it is long.
    private func isBlank(from: UInt64, to: UInt64) -> Bool {
        guard from < to else { return false }
        var pieces = [(from, min(to, from + 16 << 20))]
        if to - from > 16 << 20 {
            for i in 1 ... 64 { let a = from + (to - from) / 65 * UInt64(i); pieces.append((a, min(to, a + 256 << 10))) }
            pieces.append((to - min(to - from, 1 << 20), to))
        }
        var first: UInt8?
        for (a, e) in pieces {
            var p = a
            while p < e {
                guard let b = try? f.read(p, Int(min(e - p, 1 << 20))), let one = b.first else { return false }
                first = first ?? one
                if b.contains(where: { $0 != first }) { return false }
                p += UInt64(b.count)
            }
        }
        return true
    }

    private static func say(_ rate: Double?) -> String { rate.map { String(format: "%g", ($0 * 100).rounded() / 100) } ?? "？" }

    /// now and then: stop if the person wants it, and say how far it is
    private func tick(_ phase: Phase, at pos: UInt64) throws {
        if stop.isSet { throw RebuildError(.stopped, "已停止。") }
        let now = Date()
        guard now.timeIntervalSince(lastSaid) >= 0.25 else { return }
        lastSaid = now
        let a = phase == .finding ? dataStart : 0
        progress(phase, dataEnd > a ? min(1, Double(max(pos, a) - a) / Double(dataEnd - a)) : 1)
    }

    // MARK: - its own spare index

    private func fromOwnIndex(_ own: OwnIndex) throws -> Draft {
        report.method = .own
        var index = own.index
        report.gaps = own.gaps
        var silence: [UInt8] = []
        var dataUsed: UInt64 = 0
        var perByte: Double?
        // ProRes: what comes behind the last spare index is found by the borders
        if own.walked, let p = try? RecordingProfile(f, index: index), case .borders(let b) = p.layout {
            let scan = try scanBorders(b, from: own.end)
            let video = index.tracks[p.video]
            let before = video.seconds(video.samples.span), picture = Double(p.time) / Double(video.timescale)
            for s in scan.pictures {
                var at = s.offset
                for n in s.sizes {
                    index.tracks[p.video].samples.add(at: at, size: n, lasting: p.time)
                    if video.samples.keys != nil { index.tracks[p.video].samples.keys!.append(UInt32(index.tracks[p.video].samples.count)) }
                    at += UInt64(n)
                }
            }
            dataUsed = index.tracks.reduce(0) { max($0, $1.samples.place?.to ?? 0) }
            if let a = b.sounds.first {
                let beat = Beat(rate: Double(index.tracks[a.track].timescale), picture: picture, before: before)
                let rounds = try listen(b, scan, beat, first: false, already: index.tracks[a.track].samples.count)
                dataUsed = max(dataUsed, end(of: rounds, b))
                silence = lay(rounds, b, beat, silenceAt: dataUsed, to: &index)
            }
            perByte = tell(scan, beat: picture, before: before, from: dataStart, to: dataUsed)
        }
        var tracks: [NewTrack] = []
        guard let v = index.tracks.firstIndex(where: { $0.handler == "vide" && $0.samples.count > 0 }) else {
            throw RebuildError(.nothing, "这段视频里没有找到完整的画面。")
        }
        // The spare index notes when each track starts as "nothing for so long"; the picture starts the new file.
        let start = index.tracks[v].lead
        for i in [v] + index.tracks.indices.filter({ $0 != v }) where index.tracks[i].samples.count > 0 {
            let t = index.tracks[i]
            var n = NewTrack(track: i, samples: t.samples, mediaTime: t.mediaTime)
            let later = Double(t.lead - start) / Double(index.timescale)
            if later > 0 { n.lead = later } else { n.mediaTime += Int(near: -later * Double(t.timescale)) }
            tracks.append(n)
        }
        return Draft(index: index, tracks: tracks, own: true, silence: silence, end: silence.isEmpty ? try end(of: tracks, atMost: f.size) : dataUsed, perByte: perByte)
    }

    /// behind the last byte the tracks need; everything has to lie inside the file
    private func end(of tracks: [NewTrack], atMost size: UInt64) throws -> UInt64 {
        var to: UInt64 = 0
        for t in tracks { to = max(to, t.samples.place?.to ?? 0) }
        guard to > dataStart, to <= size else { throw RebuildError(.nothing, "备用索引指到了文件外面，用不了。") }
        return to
    }

    // MARK: - groups (DJI)

    private struct Group {
        var at: UInt64
        var notes: [UInt64] = []
        var noteBytes: [UInt32] = []
        var once = false
        var picture: UInt64 = 0
        var bytes = 0
        var key = false
        var end: UInt64 { picture + UInt64(bytes) }
    }

    /// `after`: so many groups are before it
    private struct SoundPiece { var at: UInt64; var sizes: [Int]; var after: Int }

    private func fromGroups(_ p: RecordingProfile, _ g: RecordingProfile.Groups) throws -> Draft {
        report.method = .groups
        let r = WindowReader(f, end: dataEnd, window: 1 << 20)
        let vt = p.index.tracks[p.video]

        // 1. find them
        var found: [Group] = []
        var sounds: [SoundPiece] = []
        var breaks: [Int] = []                              // these groups come behind something foreign
        var unheard: [Int] = []                             // some of the sound before these groups could not be read
        var skipped: [Int: UInt64] = [:]                    // the foreign bytes before these groups

        /// false: nothing here can be heard
        @discardableResult func soundPiece(_ from: UInt64, _ to: UInt64, whole: Bool) throws -> Bool {
            guard from < to else { return false }
            guard let s = g.sound else { if whole { report.badSound += 1 }; return false }
            let b = try r.bytes(from, Int(min(to - from, UInt64(g.farthest))))
            let sizes = (whole ? s.split(b[...]) : nil) ?? b.withUnsafeBufferPointer { s.lengths($0, at: 0, end: $0.count) }
            if !sizes.isEmpty { sounds.append(SoundPiece(at: from, sizes: sizes, after: found.count)) }
            if whole, sizes.isEmpty || UInt64(sizes.reduce(0, +)) < to - from { report.badSound += 1; unheard.append(found.count) }
            return !sizes.isEmpty
        }

        var next: Group?
        if place != nil {
            next = try group(r, g, p.picture, at: dataStart, first: true, strict: false)
            if next == nil { next = try nextGroup(r, g, p.picture, from: dataStart, to: dataEnd); breaks = [0] }
        } else {
            next = try nextGroup(r, g, p.picture, from: dataStart, to: dataEnd)
            breaks = [0]
        }
        guard next != nil else { throw RebuildError(.nothing, "这段视频里没有找到完整的画面。") }
        while let n = next {
            found.append(n)
            if found.count % 32 == 0 { try tick(.finding, at: n.end) }
            next = try group(r, g, p.picture, at: n.end, first: false, strict: false)
            if next != nil { continue }
            let near = min(dataEnd, n.end + UInt64(g.farthest))
            // Sound lies in between, and some of its bytes can look like a group.  The one that leaves nothing of the sound over
            // is the real one.
            var likely: Group?
            var from = n.end + 1
            while let m = try nextGroup(r, g, p.picture, from: from, to: near) {
                if let s = g.sound, s.split(try r.bytes(n.end, Int(m.at - n.end))[...]) != nil { next = m; break }
                if likely == nil, try goesOn(r, g, p.picture, m) { likely = m }
                from = m.at + 1
            }
            next = next ?? likely
            if let m = next { try soundPiece(n.end, m.at, whole: true); continue }
            // The trail is lost: the end of the data, or something foreign in the middle.
            let heard = try soundPiece(n.end, near, whole: false)
            guard near < dataEnd else { break }
            // what comes next is neither sound nor a note: then the last part of this picture is foreign, too
            let torn = try !heard && RecordingProfile.length(r, g.notes[0], at: n.end, strict: false) == nil
            let m = try nextGroup(r, g, p.picture, from: near, to: dataEnd, sure: true)
            if torn, found.count > 1 { found.removeLast() }
            guard let m else { break }
            if found.count > breaks.last ?? 0 { breaks.append(found.count) }
            skipped[found.count, default: 0] += m.at - (torn ? n.at : n.end)
            next = m
        }

        // 2. behind something foreign, the first pictures need others that are not there: go on at the next one that does not
        var keep = [Bool](repeating: true, count: found.count)
        for (i, b) in breaks.enumerated() {
            let to = i + 1 < breaks.count ? breaks[i + 1] : found.count
            for k in b ..< to { if found[k].key { break }; keep[k] = false }
        }
        var number = [Int](repeating: 0, count: found.count + 1)      // how many kept ones are before it
        for k in found.indices { number[k + 1] = number[k] + (keep[k] ? 1 : 0) }
        let pictures = number[found.count]
        guard pictures > 0 else { throw RebuildError(.nothing, "这段视频里没有找到完整的画面。") }
        let kept = found.indices.filter { keep[$0] }
        sounds.removeAll { $0.after > 0 && !keep[$0.after - 1] || $0.after == 0 && breaks.first == 0 }

        // 3. the tables
        let start = options.piece ? found[kept[0]].at : 0
        var end = found[kept[pictures - 1]].end
        for s in sounds { end = max(end, s.at + UInt64(s.sizes.reduce(0, +))) }
        var video = SampleTable()
        if vt.samples.keys != nil { video.keys = [] }
        for k in kept {
            video.add(at: found[k].picture, size: UInt32(found[k].bytes), lasting: p.time)
            if found[k].key { video.keys?.append(UInt32(video.count)) }
        }
        var tracks = [NewTrack(track: p.video, samples: video)]
        for (i, note) in g.notes.enumerated() {
            let t = p.index.tracks[note.track]
            var s = SampleTable()
            let per = Double(p.time) / Double(vt.timescale) * Double(t.timescale)
            for (n, k) in kept.enumerated() {
                let lasting = Int(near: Double(n + 1) * per) - Int(near: Double(n) * per)
                s.add(at: found[k].notes[i], size: found[k].noteBytes[i], lasting: lasting)
            }
            tracks.append(NewTrack(track: note.track, samples: s))
        }
        if found[0].once, keep[0] {
            var at = found[0].notes.last.map { $0 + UInt64(found[0].noteBytes.last!) } ?? found[0].at
            for o in g.once {
                let t = p.index.tracks[o.track]
                var s = SampleTable()
                s.constantSize = o.bytes
                s.frameBytes = o.bytes
                s.count = 1
                s.chunks = [.init(offset: at, count: 1)]
                s.durations = [.init(count: 1, value: Int(near: Double(pictures * p.time) / Double(vt.timescale) * Double(t.timescale)))]
                tracks.append(NewTrack(track: o.track, samples: s))
                at += UInt64(o.bytes)
            }
        }
        var draft = Draft(index: p.index, tracks: tracks, end: end, start: start)
        if let a = p.sound, let coder = g.sound, !sounds.isEmpty {
            // Where something is missing, sound and picture go on together again: silence is put in, or sound left out.
            let t = p.index.tracks[a]
            let piece = t.seconds(t.usualDuration), picture = Double(p.time) / Double(vt.timescale)
            let silence = coder.silence()
            var table = SampleTable()
            var lead = 0.0, mediaTime = 0
            var part = 0
            var lately: [Double] = []                       // how late the sound was written just before the hole
            let starts = Set([0] + breaks + unheard).sorted()
            for (i, b) in starts.enumerated() {
                let to = i + 1 < starts.count ? starts[i + 1] : Int.max
                var mine = sounds[part...].prefix { $0.after <= to || i == starts.count - 1 }.map { $0 }
                part += mine.count
                guard !mine.isEmpty else { continue }
                defer { if lately.count > 200 { lately.removeFirst(lately.count - 200) } }
                if b > 0 || options.piece || breaks.first == 0 {
                    // each piece tells where this stretch of sound starts: when its picture is shown, less the sound before it
                    var before = 0
                    var says: [Double] = []
                    for s in mine.prefix(400) { says.append(Double(number[s.after]) * picture - Double(before) * piece); before += s.sizes.count }
                    let begins = says.sorted()[says.count / 2] - (lately.count >= 8 ? lately.sorted()[lately.count / 2] : g.late)
                    let missing = begins - Double(table.count) * piece
                    if table.count == 0, missing > 0 {
                        lead = missing
                    } else if missing > piece / 2 {
                        let n = Int(near: missing / piece)
                        for _ in 0 ..< n { table.chunks.append(.init(offset: end, count: 1)); table.sizes.append(UInt32(silence.count)) }
                        table.count += n
                        SampleTable.add(n, t.usualDuration, to: &table.durations)
                        draft.silence = silence
                    } else if missing < 0 {
                        var n = Int(-missing / piece)
                        if table.count == 0 { mediaTime = max(0, Int(near: -missing * Double(t.timescale)) - n * t.usualDuration) }
                        while n > 0, !mine.isEmpty {
                            if mine[0].sizes.count > n { mine[0].at += UInt64(mine[0].sizes[..<n].reduce(0, +)); mine[0].sizes.removeFirst(n); n = 0 }
                            else { n -= mine[0].sizes.count; mine.removeFirst() }
                        }
                    }
                }
                for (k, s) in mine.enumerated() {
                    if k >= mine.count - 200 { lately.append(Double(number[s.after]) * picture - Double(table.count) * piece) }
                    table.chunks.append(.init(offset: s.at, count: s.sizes.count))
                    table.sizes += s.sizes.map { UInt32($0) }
                    table.count += s.sizes.count
                    SampleTable.add(s.sizes.count, t.usualDuration, to: &table.durations)
                }
            }
            if table.count > 0 { draft.tracks.append(NewTrack(track: a, samples: table, lead: lead, mediaTime: mediaTime)) }
        }

        // 4. what is missing
        // (the pictures that were left out are counted; for what is foreign, every second takes the same room)
        let picture = Double(p.time) / Double(vt.timescale)
        let good = Double(found[found.count - 1].end) - Double(found[0].at) - Double(skipped.values.reduce(0, +))
        let perByte = Double(found.count) * picture / max(1, good)
        draft.perByte = perByte
        if !options.piece {
            let foreign = Double(found[0].at) - Double(dataStart) + breaks.filter { $0 > 0 && $0 <= kept[0] }.reduce(0) { $0 + Double(skipped[$1] ?? 0) }
            report.lostAtStart = foreign * perByte + Double(kept[0]) * picture
        }
        for (i, b) in breaks.enumerated() where b > kept[0] && b <= kept[pictures - 1] {         // (behind those it is the end)
            let next = i + 1 < breaks.count ? breaks[i + 1] : found.count
            let dropped = (b ..< next).filter { !keep[$0] }.count
            report.gaps.append(.init(at: Double(number[b]) * picture, lost: Double(skipped[b] ?? 0) * perByte + Double(dropped) * picture))
        }
        return draft
    }

    /// The group at `at`.  `strict`: its notes have to be in order down to the last byte.
    private func group(_ r: WindowReader, _ g: RecordingProfile.Groups, _ kind: RecordingProfile.Picture, at: UInt64, first: Bool, strict: Bool) throws -> Group? {
        var out = Group(at: at)
        var p = at
        for n in g.notes {
            guard let long = try RecordingProfile.length(r, n, at: p, strict: strict && n.strict) else { return nil }
            out.notes.append(p)
            out.noteBytes.append(UInt32(long))
            p += UInt64(long)
        }
        let extra = UInt64(g.once.reduce(0) { $0 + $1.bytes })
        for once in first && extra > 0 ? [true, false] : [false] {
            let q = once ? p + extra : p
            if let (n, key) = try picture(r, g, kind, at: q) {
                out.once = once
                out.picture = q
                out.bytes = n
                out.key = key
                return out
            }
        }
        return nil
    }

    /// The next group in from ..< to.  `sure`: another one, or sound and another one, has to follow.
    private func nextGroup(_ r: WindowReader, _ g: RecordingProfile.Groups, _ kind: RecordingProfile.Picture, from: UInt64, to: UInt64, sure: Bool = false) throws -> Group? {
        var p = from
        var seen = 0
        while p < to {
            // the first note of a recording starts with another field than the others
            guard let c = try r.find(g.notes[0].tag, p, to) else { return nil }
            if let n = try group(r, g, kind, at: c, first: false, strict: true), try !sure || goesOn(r, g, kind, n) { return n }
            p = c + 1
            seen += 1
            if seen % 4096 == 0 { try tick(.finding, at: p) }
        }
        return nil
    }

    private func goesOn(_ r: WindowReader, _ g: RecordingProfile.Groups, _ kind: RecordingProfile.Picture, _ n: Group) throws -> Bool {
        if try group(r, g, kind, at: n.end, first: false, strict: true) != nil { return true }
        return try nextGroup(r, g, kind, from: n.end, to: min(r.end, n.end + UInt64(g.farthest))) != nil
    }

    /// One picture: parts with their length in front.  It ends where no part follows, or the first one of the next picture.
    /// nil: there is none, or the data ends before it is certain that it is whole.
    private func picture(_ r: WindowReader, _ g: RecordingProfile.Groups, _ kind: RecordingProfile.Picture, at: UInt64) throws -> (Int, Bool)? {
        var p = at
        var parts = 0
        var key = false
        func whole() -> (Int, Bool)? { parts > 0 && p - at < UInt64(UInt32.max) ? (Int(p - at), key) : nil }
        while true {
            guard let i = try r.at(p, 7) else { return parts == g.parts ? whole() : nil }
            let n = Int(mb32(r.buf, i)), a = r.buf[i + 4], b = r.buf[i + 5], c = r.buf[i + 6]
            guard n >= 2, n <= g.largestPart, a & 0x80 == 0 else { return whole() }
            let shows: Bool                                                          // a part of the picture itself
            if kind == .hevc {
                let type = (a >> 1) & 63
                if a & 1 != 0 || b >> 3 != 0 || b & 7 == 0 || (22 ... 31).contains(type) || type >= 41 { return whole() }
                shows = type < 32
                if shows, (parts > 0) == (c & 0x80 != 0) { return whole() }          // the next picture; or the start is missing
                if parts > 0, [32, 33, 34, 35, 39].contains(type) { return whole() }
                if (16 ... 21).contains(type) { key = true }
            } else {
                let type = a & 31
                if type == 0 || type >= 24 { return whole() }
                shows = type == 1 || type == 5
                if shows, (parts > 0) == (b & 0x80 != 0) { return whole() }
                if parts > 0, (6 ... 9).contains(type) { return whole() }
                if type == 5 { key = true }
            }
            guard UInt64(n) + 4 <= r.end - p else { return !shows && parts == g.parts ? whole() : nil }     // cut off
            if shows { parts += 1 }
            p += 4 + UInt64(n)
        }
    }

    // MARK: - borders (ProRes)

    private struct BorderScan {
        /// between two pictures: sound and notes.  `pictures`: so many are before it; `open`: the data ends in it
        struct Gap { var from: UInt64; var to: UInt64; var pictures: Int; var open = false }
        var pictures: [(offset: UInt64, sizes: [UInt32])] = []
        var gaps: [Gap] = []
        var count = 0
        /// something foreign in the middle: where, and how many pictures are before it
        var breaks: [Int] = []
        /// the foreign bytes there
        var skipped: [UInt64] = []
    }

    private enum Found { case whole(Int), cut, none }

    private func picture(_ r: WindowReader, _ b: RecordingProfile.Borders, at: UInt64) throws -> Found {
        guard let p = ProResHead(try r.bytes(at, 24), 0), p.fits(b.first), p.bytes >= b.smallest, p.bytes <= b.largest else { return .none }
        return UInt64(p.bytes) <= r.end - at ? .whole(p.bytes) : .cut
    }

    /// Is the end of a picture not as it was written: nothing but zeros at its end, or something else behind it?
    private func torn(_ r: WindowReader, _ end: UInt64, _ border: UInt64) throws -> Bool {
        let n = min(256, end)
        let last = try r.bytes(end - n, Int(n + min(border, dataEnd) - end))
        return last.prefix(Int(n)).allSatisfy { $0 == 0 } || last.dropFirst(Int(n)).contains { $0 != 0 }
    }

    private func scanBorders(_ b: RecordingProfile.Borders, from: UInt64) throws -> BorderScan {
        let r = WindowReader(f, end: dataEnd, window: 256 << 10)
        // a piece out of the middle has its borders counted from its own start
        let zero = place == nil ? options.start % b.step : 0
        func up(_ p: UInt64) -> UInt64 { (p - zero + b.step - 1) / b.step * b.step + zero }
        let farthest = b.sounds.reduce(UInt64(1 << 20)) { $0 + UInt64(b.most * $1.bytes) + 2 * b.step }
        var out = BorderScan()
        var pos = up(max(from, zero))
        var gap: UInt64?
        while pos < dataEnd {
            try tick(.finding, at: pos)
            switch try picture(r, b, at: pos) {
            case .cut:
                if let g = gap { out.gaps.append(.init(from: g, to: pos, pictures: out.count)) }
                return out
            case .whole(let n):
                if let g = gap {
                    if pos - g <= farthest { if out.count > 0 || from > dataStart { out.gaps.append(.init(from: g, to: pos, pictures: out.count)) } }
                    else if out.count > 0 {
                        var foreign = pos - g
                        // the last picture in front of something foreign may have been hit, too
                        let c = out.pictures.count - 1, n = UInt64(out.pictures[c].sizes.last!)
                        let end = out.pictures[c].offset + out.pictures[c].sizes.reduce(0) { $0 + UInt64($1) }
                        if out.count > 1, out.gaps.last.map({ $0.pictures < out.count }) ?? true, try torn(r, end, up(end)) {
                            out.pictures[c].sizes.removeLast()
                            if out.pictures[c].sizes.isEmpty { out.pictures.removeLast() }
                            out.count -= 1
                            foreign += n
                        }
                        out.breaks.append(out.count)
                        out.skipped.append(foreign)
                    }
                    gap = nil
                }
                var sizes = [UInt32(n)]
                var p = pos + UInt64(n)
                while case .whole(let m) = try picture(r, b, at: p) { sizes.append(UInt32(m)); p += UInt64(m) }
                out.pictures.append((pos, sizes))
                out.count += sizes.count
                pos = up(p)
            case .none:
                if let box = try OwnIndex.box(r, at: pos), pos + UInt64(box.bytes) <= dataEnd {
                    if let g = gap { out.gaps.append(.init(from: g, to: pos, pictures: out.count)); gap = nil }
                    pos = up(pos + UInt64(box.bytes))
                } else {
                    if gap == nil { gap = pos }
                    pos += b.step
                }
            }
        }
        // The data ends in a piece of sound.
        if let g = gap, dataEnd - g <= farthest { out.gaps.append(.init(from: g, to: dataEnd, pictures: out.count, open: true)) }
        return out
    }

    /// n moments of sound: those of the first track at `at`, and from the next border on the same ones of the next track
    /// - without `skip` of them at the start and `cut` at the end
    private struct SoundRound { var at: UInt64; var moments: Int; var skip = 0; var cut = 0; var used: Int { moments - skip - cut } }

    /// The sound between two pictures.  `first`: it may be the first one of the recording; `expected`: the number of moments
    /// that would keep step with the picture.  nil: this is no sound.
    private func soundRounds(_ b: RecordingProfile.Borders, _ gap: BorderScan.Gap, first: Bool, expected: Double) throws -> [SoundRound]? {
        let r = WindowReader(f, end: dataEnd, window: 1 << 20)
        let step = Int(b.step)
        guard gap.to > gap.from, gap.to - gap.from <= 256 << 20, let one = b.sounds.first else { return nil }
        let span = Int(gap.to - gap.from)
        guard let i = try r.at(gap.from, span) else { return nil }
        let d = r.buf[i ..< i + span]
        func up(_ p: Int) -> Int { (p + step - 1) / step * step }
        /// behind the last byte in a ..< e that is not zero
        func data(_ a: Int, _ e: Int) -> Int {
            var e = min(e, span)
            while e > a, d[d.startIndex + e - 1] == 0 { e -= 1 }
            return max(a, e)
        }
        /// does the sound go right up to here, or were there zeros before?
        func sounds(_ a: Int, _ e: Int, _ bytes: Int) -> Bool { let a = max(a, e - 64 * bytes); return data(a, e) > a }
        func round(_ p: Int, _ n: Int) -> SoundRound { SoundRound(at: gap.from + UInt64(p), moments: n) }

        if b.sounds.count == 1 {
            // Usually one piece; some programs write several, each from its own border.  Every piece ends where zeros follow up
            // to the next border.
            var rounds: [SoundRound] = []
            var p = 0
            while p < span {
                let end = data(p, span)
                if end <= p { break }
                if gap.open, data(p, min(up(p + 1), span)) - p < 16 { break }      // a short note, not sound
                var n = 0
                for m in stride(from: max(b.grid, 1), through: (span - p) / one.bytes, by: max(b.grid, 1)) {
                    let e = p + m * one.bytes
                    if b.grid == 1 {                        // any length: up to the first border that has zeros in front
                        let border = up(e)
                        if border <= span || gap.open, data(p, border) < min(border, span) || border == span { n = (data(p, border) - p + one.bytes - 1) / one.bytes; break }
                    } else if data(e, up(e)) == e, up(e) <= span || gap.open {
                        n = m
                        break
                    }
                }
                if n == 0 {
                    // the recording was cut in here, or the first piece has a length of its own
                    if gap.open { n = min((span - p) / one.bytes, 2 * max(b.most, 1)) }
                    else if first, rounds.isEmpty { n = (end - p + one.bytes - 1) / one.bytes }
                    if n > 0 { rounds.append(round(p, n)) }
                    p = span
                    break
                }
                rounds.append(round(p, n))
                p = up(p + n * one.bytes)
            }
            let total = rounds.reduce(0) { $0 + $1.moments }
            if total == 0, !gap.open {
                // Nothing but zeros: silence.  As many moments as fill the room up to the last border, as close to the picture as
                // they can be.
                let room = ((span - step) / one.bytes + 1 ... max((span - step) / one.bytes + 1, span / one.bytes)).filter { $0 > 0 && $0 % b.grid == 0 && $0 <= 2 * b.most }
                return room.min { abs(Double($0) - expected) < abs(Double($1) - expected) }.map { [round(0, $0)] }
            }
            guard total > 0, p >= span || gap.open || data(p, span) == p else { return nil }
            if b.grid > 1, !gap.open, span % step == 0 || rounds.count == 1 {
                // When the sound has silence of its own, one long piece looks like several, or like a shorter one: the one that
                // keeps step with the picture is right.
                let silent = rounds.count > 1 || !sounds(0, total * one.bytes, one.bytes)
                if silent {
                    var best = (abs(Double(total) - expected), rounds)
                    for m in stride(from: b.grid, through: span / one.bytes, by: b.grid) where up(m * one.bytes) >= up(span) && data(m * one.bytes, span) == m * one.bytes {
                        let off = abs(Double(m) - expected)
                        if off < best.0 { best = (off, [round(0, m)]) }
                    }
                    return best.1
                }
            }
            return rounds
        }

        /// do n moments of every track lead from border to border?
        func fits(_ n: Int) -> Bool {
            var p = 0
            for s in b.sounds {
                let e = p + n * s.bytes
                guard e <= span, data(e, up(e)) == e else { return false }
                p = up(e)
            }
            if p >= span { return p == up(span) }
            // an iPhone's notes start with their length and a small number
            guard b.others, p + 8 <= span else { return false }
            let h = Array(d[(d.startIndex + p) ..< (d.startIndex + p + 8)])
            return (8 ... 1 << 16).contains(mb32(h, 0)) && mb32(h, 4) < 256
        }
        func goes(_ n: Int) -> Bool {
            var p = 0
            for s in b.sounds { if sounds(p, p + n * s.bytes, s.bytes) { return true }; p = up(p + n * s.bytes) }
            return false
        }
        if gap.open {
            // The recording was cut in here: the first track is whole, the last one may not be.
            guard b.grid > 1, let last = b.sounds.last else { return nil }
            var best: (off: Double, round: SoundRound)?
            for n in stride(from: b.grid, through: min(span / one.bytes, 2 * b.most), by: b.grid) {
                var p = 0, whole = true
                for s in b.sounds.dropLast() {
                    let e = p + n * s.bytes
                    guard e <= span, data(e, up(e)) == e else { whole = false; break }
                    p = up(e)
                }
                guard whole, p < span, data(p, span) > p else { continue }
                var r = round(0, n)
                r.cut = n - min(n, (span - p) / last.bytes)
                let off = goes(n) ? -1 : abs(Double(n) - expected)
                if r.used > 0, off < best?.off ?? .infinity { best = (off, r) }
                if off < 0 { break }
            }
            return best.map { [$0.round] }
        }
        var usual: SoundRound?
        if b.grid > 1 {
            let all = stride(from: b.grid, through: span / b.sounds.reduce(0) { $0 + $1.bytes }, by: b.grid).filter(fits)
            if let least = all.first {
                if goes(least) { return [round(0, least)] }
                usual = round(0, all.min { abs(Double($0) - expected) < abs(Double($1) - expected) }!)
                if !first { return [usual!] }
            }
        }
        // The first piece has any length.  Its first track ends somewhere in front of a border: from the last byte there that is
        // not zero on, the smallest number that leaves only zeros behind every track.
        guard first || b.grid == 1 else { return nil }
        for border in stride(from: step, through: span, by: step) {
            let e = data(border - step, border)
            guard e > border - step else { continue }
            var n = (e + one.bytes - 1) / one.bytes
            while n <= border / one.bytes {
                var p = 0, next = n + 1
                for s in b.sounds {
                    let e = p + n * s.bytes, last = data(min(e, span), up(e))
                    if last > e { next = max(next, (last - p + s.bytes - 1) / s.bytes); break }
                    p = up(e)
                }
                if fits(n) { return [round(0, n)] }
                n = next
            }
        }
        return usual.map { [$0] }
    }

    private func addSound(_ b: RecordingProfile.Borders, _ r: SoundRound, to index: inout MovieIndex) {
        var p = r.at
        for s in b.sounds {
            let n = r.used
            if n > 0 {
                index.tracks[s.track].samples.chunks.append(.init(offset: p + UInt64(r.skip * s.bytes), count: n))
                index.tracks[s.track].samples.count += n
                SampleTable.add(n, 1, to: &index.tracks[s.track].samples.durations)
            }
            p = (p + UInt64(r.moments * s.bytes) + b.step - 1) / b.step * b.step
        }
    }

    /// `pictures`: so many of those that were found are before it; `broken`: something is missing in front of it
    private struct Round { var sound: SoundRound; var pictures: Int; var broken: Bool }

    /// How picture and sound go together: moments of sound per second, seconds per picture, and the seconds of the pictures
    /// in front of those that were found.
    private struct Beat {
        var rate: Double
        var picture: Double
        var before: Double
        /// the number of moments when so many pictures are over
        func moments(_ pictures: Int) -> Double { (before + Double(pictures) * picture) * rate }
    }

    /// The pieces of sound between the pictures.  `already`: so many moments are there before.
    private func listen(_ b: RecordingProfile.Borders, _ scan: BorderScan, _ beat: Beat, first: Bool, already: Int) throws -> [Round] {
        var rounds: [Round] = []
        var sound = already
        var breaks = scan.breaks[...]
        var broken = false
        for gap in scan.gaps {
            while let x = breaks.first, x <= gap.pictures { broken = true; breaks.removeFirst() }
            let expected = broken ? Double(b.most) : beat.moments(gap.pictures) + b.ahead - Double(sound)
            guard let found = try soundRounds(b, gap, first: first && rounds.isEmpty, expected: expected) else {
                if !gap.open { report.badSound += 1 }
                broken = true
                continue
            }
            for r in found { rounds.append(Round(sound: r, pictures: gap.pictures, broken: broken)); sound += r.used; broken = false }
        }
        return rounds
    }

    /// behind the last byte of these pieces
    private func end(of rounds: [Round], _ b: RecordingProfile.Borders) -> UInt64 {
        var end: UInt64 = 0
        for r in rounds {
            var p = r.sound.at
            for s in b.sounds {
                end = max(end, p + UInt64((r.sound.moments - r.sound.cut) * s.bytes))
                p = (p + UInt64(r.sound.moments * s.bytes) + b.step - 1) / b.step * b.step
            }
        }
        return end
    }

    /// Adds the pieces to their tracks.  Where something is missing, sound and picture go on together again: silence is put in,
    /// or sound left out.  Returns the silence; it belongs at `silenceAt`.
    private func lay(_ rounds: [Round], _ b: RecordingProfile.Borders, _ beat: Beat, silenceAt end: UInt64, to index: inout MovieIndex) -> [UInt8] {
        guard let a = b.sounds.first else { return [] }
        var silence: [UInt8] = []
        var ahead = b.ahead
        var lately: [Double] = []
        var sound = index.tracks[a.track].samples.count
        for (i, round) in rounds.enumerated() {
            var x = round
            let inStep = beat.moments(x.pictures)
            if x.broken, sound > 0 {
                if lately.count >= 4 { ahead = lately.sorted()[lately.count / 2] }
                // every piece up to the next break says where this stretch of sound begins
                var before = 0
                var says: [Double] = []
                for y in rounds[i...].prefix(200) {
                    if y.broken, !says.isEmpty { break }
                    before += y.sound.used
                    says.append(beat.moments(y.pictures) + ahead - Double(before))
                }
                let missing = Int(near: says.sorted()[says.count / 2]) - sound
                if missing > Int(beat.rate / 50) {
                    var left = missing
                    while left > 0 {
                        let n = min(left, 4800)
                        for s in b.sounds {
                            index.tracks[s.track].samples.chunks.append(.init(offset: end, count: n))
                            index.tracks[s.track].samples.count += n
                            SampleTable.add(n, 1, to: &index.tracks[s.track].samples.durations)
                        }
                        left -= n
                    }
                    sound += missing
                    silence = [UInt8](repeating: 0, count: 4800 * b.sounds.map(\.bytes).max()!)
                } else if missing < -Int(beat.rate / 50) {
                    x.sound.skip = min(-missing, x.sound.used)
                }
                lately = []
            }
            addSound(b, x.sound, to: &index)
            sound += x.sound.used
            lately.append(Double(sound) - inStep)
            if lately.count > 200 { lately.removeFirst(100) }
        }
        return silence
    }

    private func fromBorders(_ p: RecordingProfile, _ b: RecordingProfile.Borders) throws -> Draft {
        report.method = .borders
        let scan = try scanBorders(b, from: dataStart)
        guard let one = scan.pictures.first, let head = ProResHead(try f.read(one.offset, 24), 0) else {
            throw RebuildError(.nothing, "这段视频里没有找到完整的画面。")
        }
        var index = p.index
        let vt = index.tracks[p.video]
        // every picture says how fast they follow each other
        var scale = vt.timescale, time = p.time
        if head.rateCode != b.first.rateCode, let r = head.rate { (scale, time) = (r.scale, r.time) }
        let picture = Double(time) / Double(scale)

        var video = SampleTable()
        for c in scan.pictures {
            video.chunks.append(.init(offset: c.offset, count: c.sizes.count))
            video.sizes += c.sizes
            video.count += c.sizes.count
            SampleTable.add(c.sizes.count, time, to: &video.durations)
        }
        if vt.samples.keys != nil { video.keys = (1 ... UInt32(video.count)).map { $0 } }
        var tracks = [NewTrack(track: p.video, samples: video, timescale: scale)]
        let pictureEnd = video.place?.to ?? 0
        var silence: [UInt8] = []

        if let a = b.sounds.first {
            let rate = Double(index.tracks[a.track].timescale)
            for s in b.sounds {
                var empty = SampleTable()
                empty.constantSize = index.tracks[s.track].samples.constantSize
                empty.frameBytes = index.tracks[s.track].samples.frameBytes
                index.tracks[s.track].samples = empty
            }
            // find the pieces first: where silence goes is known when all of them are
            let beat = Beat(rate: rate, picture: picture, before: 0)
            let rounds = try listen(b, scan, beat, first: place != nil, already: 0)
            silence = lay(rounds, b, beat, silenceAt: max(pictureEnd, end(of: rounds, b)), to: &index)
            let sound = index.tracks[a.track].samples.count
            if sound > 0 {
                let at = index.tracks[a.track]
                let early = options.soundAhead ?? Double(at.mediaTime) / rate - Double(at.lead) / Double(index.timescale)
                var start = max(0, early), lead = max(0, -early)
                if place == nil {
                    // a piece out of the middle: each piece of sound tells where the sound belongs
                    var before = 0
                    var says: [Double] = []
                    for x in rounds.prefix(400) { before += x.sound.used; says.append((Double(x.pictures) * picture * rate + b.ahead - Double(before)) / rate) }
                    let begins = says.sorted()[says.count / 2] - early
                    start = max(0, -begins)
                    lead = max(0, begins)
                }
                for s in b.sounds {
                    tracks.append(NewTrack(track: s.track, samples: index.tracks[s.track].samples, lead: lead,
                                           mediaTime: Int(near: start * Double(index.tracks[s.track].timescale))))
                }
            }
        }
        let silent = UInt64(silence.count)
        var end = pictureEnd
        for t in tracks { end = max(end, t.samples.place?.to ?? 0) }
        if silent > 0 { end = tracks.dropFirst().reduce(pictureEnd) { r, t in t.samples.chunks.reduce(r) { max($0, $1.offset) } } }
        guard end <= dataEnd else { throw RebuildError(.nothing, "这段视频里没有找到完整的画面。") }
        let perByte = tell(scan, beat: picture, before: 0, from: one.offset, to: end)
        // (the first picture is at the first border)
        if !options.piece, one.offset > dataStart + 2 * b.step { report.lostAtStart = Double(one.offset - dataStart) * perByte }
        return Draft(index: index, tracks: tracks, silence: silence, end: end, start: place == nil ? one.offset : 0, perByte: perByte)
    }

    /// What was missing between the pictures that were found.  `before`: the seconds in front of them; `from`, `to`: the data
    /// that is in the new file.  Returns the seconds one byte stands for.
    private func tell(_ scan: BorderScan, beat picture: Double, before: Double, from: UInt64, to: UInt64) -> Double {
        let perByte = (before + Double(scan.count) * picture) / max(1, Double(to) - Double(from) - Double(scan.skipped.reduce(0, +)))
        report.gaps = zip(scan.breaks, scan.skipped).map { .init(at: before + Double($0) * picture, lost: Double($1) * perByte) }
        return perByte
    }

    // MARK: - writing

    /// The recording up to the last byte that is needed, the silence, and the new index.  Returns the new file's size.
    private func write(_ d: Draft) throws -> UInt64 {
        // the head of the data says how long it is
        let tail = d.end + UInt64(d.silence.count)
        var patches: [(UInt64, [UInt8])] = []
        var front: [UInt8] = []
        if let place, let p = Self.newHead(place, end: tail) {
            patches = p
        } else {
            // a piece without a start: one is made, as in the reference
            if place == nil, let r = referencePath.flatMap({ try? MediaFile(path: $0) }), let t = try? MovieFile.boxes(r, limit: 1).first,
               t.type == "ftyp", t.end <= 4096 { front = (try? r.read(0, Int(t.end))) ?? [] }
            if front.isEmpty { front = MovieFile.plainStart }
            front.append32(1); front.append32(BoxType("mdat").code); front.append64(16 + tail - d.start)
        }
        let shift = Int64(front.count) - Int64(front.isEmpty ? 0 : d.start)
        var tracks = d.tracks
        if shift != 0 {
            for t in tracks.indices { for c in tracks[t].samples.chunks.indices {
                tracks[t].samples.chunks[c].offset = UInt64(Int64(tracks[t].samples.chunks[c].offset) + shift)
            } }
        }
        let moov = d.index.written(tracks, created: d.own && options.created == nil ? nil : created(), notes: d.own)

        let out = open(outPath, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0o644)
        guard out >= 0 else { throw RebuildError(.write, "新文件建不了：\(errorText(errno))。", code: errno, path: outPath) }
        var open = true
        defer { if open { close(out) } }
        func put(_ b: [UInt8], at: UInt64) throws {
            do { try Sys.pwrite(out, b, at) } catch let e as SysError { throw RebuildError(.write, "新文件写不下去：\(errorText(e.code))。", code: e.code, path: outPath) }
        }
        do {
            try put(front, at: 0)
            let from = front.isEmpty ? 0 : d.start
            let source = try MediaFile(path: brokenPath)
            source.noCache()
            var p = from
            while p < d.end {
                try tick(.writing, at: p)
                let b = try source.read(p, Int(min(8 << 20, d.end - p)))
                guard !b.isEmpty else { throw MediaReadError(offset: p, code: 0) }
                try put(b, at: UInt64(Int64(p) + shift))
                p += UInt64(b.count)
            }
            let end = UInt64(Int64(d.end) + shift)
            try put(d.silence, at: end)
            try put(moov, at: end + UInt64(d.silence.count))
            for (at, b) in patches { try put(b, at: at) }
            guard fsync(out) == 0 || errno == ENOTSUP || errno == EINVAL else { throw RebuildError(.write, "新文件写不下去：\(errorText(errno))。", code: errno, path: outPath) }
            open = false
            guard close(out) == 0 else { throw RebuildError(.write, "新文件写不下去：\(errorText(errno))。", code: errno, path: outPath) }
            progress(.writing, 1)
            return end + UInt64(d.silence.count + moov.count)
        } catch let e as MediaReadError {
            unlink(outPath)
            throw RebuildError(.read, "这段坏视频读不出来：\(e)", code: e.code, path: brokenPath)
        } catch {
            unlink(outPath)                                 // half a file helps nobody
            throw error
        }
    }

    /// What has to be written over the copy's start so that the box 'mdat' ends at `end`.  nil: there is no room for such a
    /// large number.
    private static func newHead(_ p: DataPlace, end: UInt64) -> [(UInt64, [UInt8])]? {
        let name = BoxType("mdat").code
        var b: [UInt8] = []
        let n = end - p.box.start
        if p.box.head == 16 { b.append32(1); b.append32(name); b.append64(n); return [(p.box.start, b)] }
        if n <= UInt64(UInt32.max) { b.append32(UInt32(n)); b.append32(name); return [(p.box.start, b)] }
        guard let f = p.before, ["wide", "free", "skip"].contains(f.type), f.head == 8, f.end == p.box.start else { return nil }
        // the empty box in front gives eight bytes
        let room = f.end - f.start
        guard room == 8 || room >= 16 else { return nil }
        b.append32(1); b.append32(name); b.append64(n + 8)
        if room == 8 { return [(f.start, b)] }
        var less: [UInt8] = []
        less.append32(UInt32(room - 8)); less.append32(f.type.code)
        return [(f.start, less), (p.box.start - 8, b)]
    }

    /// When the recording was made, in seconds since 1904 (0: not known): what the person says, the time in DJI's file names,
    /// or the file's own date, which is the end of the recording.
    private func created() -> UInt64 {
        let epoch: Int64 = 2_082_844_800
        if let t = options.created { return t > 0 ? UInt64(t + epoch) : 0 }
        if options.piece { return 0 }
        if let t = Self.time(inName: (brokenPath as NSString).lastPathComponent) { return UInt64(max(0, t + epoch)) }
        var s = stat()
        // (Finder dates a copy it has not finished 1984)
        guard stat(brokenPath, &s) == 0, s.st_mtimespec.tv_sec > 978_307_200 else { return 0 }
        return UInt64(max(0, Int64(s.st_mtimespec.tv_sec) - Int64(Int(near: report.seconds)) + epoch))
    }

    /// DJI_20251230160135_0031_D.MP4: the camera's clock when the recording started
    static func time(inName name: String) -> Int64? {
        guard name.hasPrefix("DJI_") else { return nil }
        let d = name.dropFirst(4).prefix { $0.isASCII && $0.isNumber }
        guard d.count == 14 else { return nil }
        let df = DateFormatter()
        df.locale = Locale(identifier: "en_US_POSIX")
        df.calendar = Calendar(identifier: .gregorian)
        df.timeZone = .current
        df.dateFormat = "yyyyMMddHHmmss"
        df.isLenient = false
        guard let t = df.date(from: String(d))?.timeIntervalSince1970, t > 978_307_200 else { return nil }
        return Int64(t)
    }
}

extension MovieFile {
    /// the first box of a file made from nothing: plain MP4
    static let plainStart: [UInt8] = {
        var b: [UInt8] = []
        for v: BoxType in ["isom", "isom", "iso2", "mp41"] { if b.isEmpty { b.append32(24); b.append32(BoxType("ftyp").code); b.append32(v.code); b.append32(512) } else { b.append32(v.code) } }
        b[3] = UInt8(b.count)
        return b
    }()
}

// MARK: - the spare index of iPhones

/// The index an iPhone leaves inside a recording, with everything the later fragments add to it.
struct OwnIndex {
    var index: MovieIndex
    /// the pictures are ProRes: the boxes were found by going from border to border
    var walked: Bool
    /// behind the last box that counts; everything before it is in the index
    var end: UInt64
    /// where a later fragment could not be found between two others
    var gaps: [RebuildReport.Gap] = []

    /// the fragments are numbered from 1
    private static func number(_ moof: [UInt8]) -> Int { Int(mb32(moof, 20)) }

    /// A box between picture and sound: the spare index, a fragment, or filling.
    static func box(_ r: WindowReader, at: UInt64) throws -> (type: BoxType, bytes: Int)? {
        let h = try r.bytes(at, 16)
        guard h.count == 16 else { return nil }
        let t = BoxType(mb32(h, 4)), n = Int(mb32(h, 0))
        guard n >= 16, n <= 64 << 20 else { return nil }
        switch t {
        case "hoov": return BoxType(mb32(h, 12)) == "mvhd" ? (t, n) : nil
        case "moof": return BoxType(mb32(h, 12)) == "mfhd" ? (t, n) : nil
        case "free", "skip", "wide", "uuid", "mfra": return (t, n)
        default: return nil
        }
    }

    /// all false: only looks whether there is one.  nil: there is none.
    static func find(_ f: MediaFile, _ place: DataPlace, all: Bool, tick: (UInt64) throws -> Void = { _ in }) throws -> OwnIndex? {
        guard try ClipHead.isFromApple(f) else { return nil }
        if let (first, head) = try ClipHead.firstProRes(f, place) { return try walk(f, place, first, head, all, tick) }

        let r = WindowReader(f, end: place.end, window: 4 << 20)
        func next(_ name: String, _ from: UInt64, _ to: UInt64) throws -> (UInt64, [UInt8])? {
            var p = from
            while let at = try r.find(Array(name.utf8), p, to, each: tick) {
                if at >= place.start + 4, let b = try box(r, at: at - 4), at - 4 + UInt64(b.bytes) <= place.end {
                    return (at - 4, try f.read(at - 4, b.bytes))
                }
                p = at + 1
            }
            return nil
        }
        // the first one comes after ten seconds
        guard let (at, b) = try next("hoov", place.start, min(place.end, place.start + 400 << 20)), var index = MovieIndex(b),
              inside(index, place.start, at), likely(index) else { return nil }
        var end = at + UInt64(b.count), from = end
        var last = 0
        var gaps: [RebuildReport.Gap] = []
        while all, let (at, b) = try next("moof", from, place.end) {
            from = at + UInt64(b.count)
            // a damaged one costs only the ten seconds it stands for
            var more = index
            guard more.add(fragment: b, at: at), inside(more, place.start, at), likely(more, after: index) else { continue }
            // one comes every ten seconds (a number that does not go with the room in between is damaged, too)
            let missing = Double(number(b) - last - 1) * 10
            let room = index.seconds * Double(at - end) / Double(end - place.start)
            if missing > 0, missing < 2 * room + 10 { gaps.append(.init(at: index.seconds, lost: missing)) }
            last = number(b)
            index = more
            end = from
        }
        return OwnIndex(index: index, walked: false, end: end, gaps: gaps)
    }

    private static func walk(_ f: MediaFile, _ place: DataPlace, _ first: UInt64, _ head: ProResHead, _ all: Bool, _ tick: (UInt64) throws -> Void) throws -> OwnIndex? {
        let r = WindowReader(f, end: place.end, window: 64 << 10)
        let step = min(first & (~first &+ 1), 1 << 20)
        guard step >= 4096 else { return nil }
        func up(_ p: UInt64) -> UInt64 { (p + step - 1) / step * step }
        var found: MovieIndex?
        var last = 0
        var end: UInt64 = 0
        var pos = first
        var since = first                                   // the last place that was understood
        while pos < place.end, pos - since < 64 << 20 {
            try tick(pos)
            if let p = ProResHead(try r.bytes(pos, 24), 0), p.fits(head) {
                pos = up(pos + UInt64(p.bytes))
                since = pos
            } else if let b = try box(r, at: pos), pos + UInt64(b.bytes) <= place.end {
                if b.type == "hoov", found == nil {
                    guard let i = MovieIndex(try f.read(pos, b.bytes)), inside(i, place.start, pos), likely(i) else { return nil }
                    found = i
                    end = pos + UInt64(b.bytes)
                    if !all { break }
                } else if b.type == "moof", var i = found {
                    // (when one is missing, the borders tell more than the next one)
                    let m = try f.read(pos, b.bytes)
                    guard number(m) == last + 1, i.add(fragment: m, at: pos), inside(i, place.start, pos), likely(i, after: found) else { break }
                    last += 1
                    found = i
                    end = pos + UInt64(b.bytes)
                }
                pos = up(pos + UInt64(b.bytes))
                since = pos
            } else {
                pos += step
            }
        }
        return found.map { OwnIndex(index: $0, walked: true, end: end) }
    }

    /// About ten seconds of picture and sound are new each time: many minutes are the work of a damaged number.
    private static func likely(_ i: MovieIndex, after old: MovieIndex? = nil) -> Bool {
        func seconds(_ t: MovieTrack) -> Double { t.seconds(t.samples.span) }
        return i.tracks.indices.allSatisfy { k in
            let t = i.tracks[k]
            guard t.handler == "vide" || t.handler == "soun", t.samples.count > 0 else { return true }
            return t.samples.sizesAgree && seconds(t) > 0 && seconds(t) - (old.map { seconds($0.tracks[k]) } ?? 0) < 600
        }
    }

    /// does everything the index names lie in this part of the file?
    private static func inside(_ i: MovieIndex, _ start: UInt64, _ end: UInt64) -> Bool {
        i.tracks.allSatisfy { $0.samples.place.map { $0.from >= start && $0.to <= end } ?? true }
    }
}
