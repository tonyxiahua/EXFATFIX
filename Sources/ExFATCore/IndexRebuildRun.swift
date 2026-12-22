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
    /// the recording as it was when it was opened
    private var atFirst = stat()
    private var place: DataPlace?
    private var report = RebuildReport(method: .own)
    private var lastSaid = Date.distantPast
    /// the part of the bar that the search takes now
    private var share = (from: 0.0, to: 1.0)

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
        /// how long the sound should be, in seconds; nil: as long as the picture
        var soundDue: Double?
        /// so many seconds shorter it may be besides: the recorder began with the sound that long before the first picture
        var soundEarly = 0.0
    }

    public func run() throws -> RebuildReport {
        let began = Date()
        // what will not work in the end is said before the whole recording is searched
        var there = stat()
        if lstat(outPath, &there) == 0 { throw cannotMake(EEXIST) }
        let folder = (outPath as NSString).deletingLastPathComponent
        if access(folder.isEmpty ? "." : folder, W_OK) != 0 { throw cannotMake(errno) }
        let draft: Draft
        do {
            f = try MediaFile(path: brokenPath)
            guard fstat(f.fd, &atFirst) == 0 else { throw MediaReadError(offset: 0, code: errno) }
            place = options.piece ? nil : try DataPlace(f)
            draft = try make()
        } catch let e as MediaReadError {
            throw RebuildError(.read, "这段坏视频读不出来：\(e)", code: e.code, path: brokenPath)
        }
        let v = draft.tracks[0]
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
        if let sound = report.sound {
            let off = sound - (draft.soundDue ?? report.seconds), limit = max(1, 0.01 * report.seconds)
            if off > limit || off < -limit - draft.soundEarly { report.soundOff = off }
        }
        // where every track ends in the new film
        let ends = draft.tracks.filter { draft.index.tracks[$0.track].handler == "soun" }.map {
            $0.lead + Double(max(0, $0.samples.span - $0.mediaTime)) / Double($0.timescale ?? draft.index.tracks[$0.track].timescale)
        }
        if let first = ends.min() { report.silentEnd = max(0, v.lead + Double(max(0, v.samples.span - v.mediaTime)) / scale - first) }
        report.bytesUsed = draft.end - draft.start
        let perByte = draft.perByte ?? report.seconds / Double(max(1, report.bytesUsed))
        if dataEnd > draft.end {
            // half a picture at the end is what a cut leaves
            let lost = Double(dataEnd - draft.end) * perByte
            report.lostAtEnd = lost > 2.5 / max(1, report.rate) ? lost : 0
            // (it may lie in front of an empty rest, too: one torn picture is nothing that anybody could have read)
            let torn = UInt64(v.samples.sizes.max() ?? 0)
            if let empty = emptyFrom(draft.end, torn: torn) {
                report.blankAtEnd = true
                report.blank = Double(dataEnd - (empty - draft.end <= torn ? draft.end : empty)) * perByte
            }
        }
        // a program that writes in fragments goes on in another box, which is not looked at here
        if let more = place?.more, more > 0 { report.lostAtEnd += Double(more) * perByte }
        report.keptDate = draft.own
        report.bytesOut = try write(draft)
        report.took = Date().timeIntervalSince(began)
        return report
    }

    private func cannotMake(_ code: Int32) -> RebuildError { RebuildError(.write, "新文件建不了：\(errorText(code))。", code: code, path: outPath) }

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
        if !options.piece, limit == nil {
            // (its places are counted from the start of the file, so it helps even if that is lost)
            if referencePath != nil { share = (0, 0.5) }
            var searched = false
            if let own = try OwnIndex.find(f, place, all: true, tick: { [self] in searched = true; try tick(.finding, at: $0) }) {
                do { return try fromOwnIndex(own) } catch let e as RebuildError where e.reason == .nothing && referencePath != nil {
                    report = RebuildReport(method: .own)            // the reference may do
                }
            }
            share = (searched ? 0.5 : 0, 1)
        }
        guard let referencePath else {
            throw RebuildError(.reference, place == nil && !options.piece ? "这段视频的开头坏了，看不出是什么设备拍的，要有一段参照视频才能修。"
                                                                         : "这段视频里没有备用索引，要有一段参照视频才能修。")
        }
        let mine = try place.flatMap { try ClipHead.of(f, $0) }
        report.notCompared = mine == nil
        var profile: RecordingProfile
        do {
            let r = try MediaFile(path: referencePath)
            if let mine { try Self.compare(mine, try DataPlace(r).flatMap { try ClipHead.of(r, $0) }) }
            profile = try RecordingProfile(r)
        } catch let e as MediaReadError {
            throw RebuildError(.read, "参照视频读不出来：\(e)", code: e.code, path: referencePath)
        }
        // how the camera was held is this recording's own matter
        if let turn = mine?.turn { profile.index.turn(profile.video, turn) }
        switch profile.layout {
        case .groups(let g): return try fromGroups(profile, g, known: mine != nil)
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
        case .otherBits: throw RebuildError(.settings, "参照视频的色彩位数不一样：坏的是 \(mine.bits ?? 0) 位，参照是 \(head!.bits ?? 0) 位。")
        case .otherColours: throw RebuildError(.settings, "参照视频的颜色设置不一样（比如一段是 Log，一段不是）。")
        case .otherCamera: throw RebuildError(.settings, "参照视频不是同一种机型拍的。")
        case .otherKind: throw RebuildError(.settings, "参照视频不是同一种相机、同样设置直接录出来的。")
        }
    }

    /// Where the empty rest begins: from there on the file holds nothing but one and the same byte.  nil: its last megabyte, or all
    /// there is behind the picture that the cut may have torn (`torn` bytes at most, behind `end`), holds something.  A long rest is
    /// looked at in many places only; where it begins is then found to the byte, down to `end`.
    private func emptyFrom(_ end: UInt64, torn: UInt64) -> UInt64? {
        let to = dataEnd, from = end + torn
        guard from < to, let byte = (try? f.read(to - 1, 1))?.first else { return nil }
        func isEmpty(_ a: UInt64, _ n: UInt64) -> Bool {
            var p = a
            let e = min(to, a + n)
            while p < e {
                guard let b = try? f.read(p, Int(min(e - p, 1 << 20))), !b.isEmpty, !b.contains(where: { $0 != byte }) else { return false }
                p += UInt64(b.count)
            }
            return true
        }
        let last = to - min(to - from, 1 << 20), step: UInt64 = 64 << 10
        guard isEmpty(last, to - last) else { return nil }
        var low = from, high = last                         // from `high` on it is empty, as far as is known
        for _ in 0 ..< 64 {
            while high - low > step { let m = low + (high - low) / 2; if isEmpty(m, step) { high = m } else { low = m } }
            if isEmpty(low, high - low) { high = low }
            // is it really, or does something lie behind it?
            guard let odd = (1 ... 64).map({ high + (last - high) / 65 * UInt64($0) }).last(where: { !isEmpty($0, step) }) else { break }
            (low, high) = (odd, last)
        }
        // to the byte: it may begin inside the picture that was torn, or right behind the last whole one
        while high > end {
            let a = high - min(high - end, step)
            guard let b = try? f.read(a, Int(high - a)), b.count == Int(high - a) else { break }
            if let i = b.lastIndex(where: { $0 != byte }) { return a + UInt64(i) + 1 }
            high = a
        }
        return high
    }

    private static func say(_ rate: Double?) -> String { rate.map { String(format: "%g", ($0 * 100).rounded() / 100) } ?? "？" }

    /// now and then: stop if the person wants it, and say how far it is
    private func tick(_ phase: Phase, at pos: UInt64) throws {
        if stop.isSet { throw RebuildError(.stopped, "已停止。") }
        let now = Date()
        guard now.timeIntervalSince(lastSaid) >= 0.25 else { return }
        lastSaid = now
        let a = phase == .finding ? dataStart : 0
        let part = dataEnd > a ? min(1, Double(max(pos, a) - a) / Double(dataEnd - a)) : 1
        progress(phase, phase == .finding ? share.from + part * (share.to - share.from) : part)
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
            var scan = try scanBorders(b, from: own.end)
            let video = index.tracks[p.video]
            var beat = Beat(rate: 1, picture: Double(p.time) / Double(video.timescale), before: video.seconds(video.samples.span))
            var rounds: [Round] = []
            if let a = b.sounds.first {
                beat.rate = Double(index.tracks[a.track].timescale)
                rounds = try listen(b, &scan, beat, already: index.tracks[a.track].samples.count, own: true)
            }
            add(scan, to: &index.tracks[p.video].samples, lasting: p.time, beat)
            dataUsed = index.tracks.reduce(0) { max($0, $1.samples.place?.to ?? 0) }
            if !b.sounds.isEmpty {
                dataUsed = max(dataUsed, end(of: rounds, b))
                silence = lay(rounds, b, beat, scan, silenceAt: dataUsed, to: &index)
            }
            perByte = tell(scan, beat, from: dataStart, to: dataUsed)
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
        var draft = Draft(index: index, tracks: tracks, own: true, silence: silence, end: silence.isEmpty ? try end(of: tracks, atMost: f.size) : dataUsed, perByte: perByte)
        // A recorder writes sound and picture at the same pace.  Where it began with the sound before the first picture (one app: more
        // than a second), that much lies in front of the film, and at a cut the sound ends as much before the pictures.  That is the
        // quiet end, told with its length - not sound out of step.
        if let s = tracks.first(where: { index.tracks[$0.track].handler == "soun" }) {
            draft.soundEarly = Double(max(0, s.mediaTime)) / Double(index.tracks[s.track].timescale)
        }
        return draft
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
        /// so many parts of the picture itself
        var parts = 0
        var key = false
        /// what its first note says: the camera's clock in seconds, and the number of the picture
        var clock: Double?
        var number = 0.0
        /// the sound right behind it
        var sound: (at: UInt64, sizes: [Int])?
        /// so many bytes in front of it are foreign, or of pictures that are lost
        var foreign: UInt64?
        /// some of the sound in front of it could not be read
        var unheard = false
        /// sound or a note follows right behind it; if not, its end may be foreign
        var followed = true
        var end: UInt64 { picture + UInt64(bytes) }
    }

    /// `after`: so many groups are before it
    private struct SoundPiece {
        var at: UInt64
        var sizes: [Int]
        var after: Int

        /// Takes n frames out of these pieces, behind the first `keep` ones.
        static func drop(_ n: Int, behind keep: Int, of all: inout [SoundPiece]) {
            var keep = max(0, keep), n = n
            guard n > 0 else { return }
            var out: [SoundPiece] = []
            for s in all {
                let front = min(keep, s.sizes.count), gone = min(n, s.sizes.count - front)
                if front > 0 { out.append(SoundPiece(at: s.at, sizes: Array(s.sizes[..<front]), after: s.after)) }
                if front + gone < s.sizes.count {
                    out.append(SoundPiece(at: s.at + UInt64(s.sizes[..<(front + gone)].reduce(0, +)), sizes: Array(s.sizes[(front + gone)...]), after: s.after))
                }
                keep -= front
                n -= gone
            }
            all = out
        }
    }

    /// `known`: the recording says itself what it was recorded with
    private func fromGroups(_ p: RecordingProfile, _ g: RecordingProfile.Groups, known: Bool) throws -> Draft {
        report.method = .groups
        let r = WindowReader(f, end: dataEnd, window: 1 << 20)
        let vt = p.index.tracks[p.video]
        let picture = Double(p.time) / Double(vt.timescale)

        // 1. find them
        var found: [Group] = []

        /// The sound behind the last group, from its end up to `to`; `whole`: there should be nothing else.  Returns the bytes that
        /// were heard.
        func hear(_ to: UInt64, whole: Bool) throws -> UInt64 {
            let k = found.count - 1, from = found[k].end
            guard from < to, let s = g.sound else { return 0 }
            let b = try r.bytes(from, Int(min(to - from, UInt64(g.farthest))))
            let sizes = (whole ? s.split(b[...]) : nil) ?? b.withUnsafeBufferPointer { s.lengths($0, at: 0, end: $0.count) }
            if !sizes.isEmpty { found[k].sound = (from, sizes) }
            return UInt64(sizes.reduce(0, +))
        }

        var next: Group?
        if place != nil { next = try group(r, g, p.picture, at: dataStart, first: true, strict: false) }
        if next == nil {
            next = try nextGroup(r, g, p.picture, from: dataStart, to: dataEnd)
            if let m = next { next!.foreign = m.at - dataStart }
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
            if let m = next {
                let heard = try hear(m.at, whole: true)
                guard heard < m.at - n.end else { continue }
                // Something else is in between: the end of this picture, a piece of sound, or whole pictures.  The camera's clock
                // tells whether any are missing.
                found[found.count - 1].followed = heard > 0
                if heard == 0, g.parts.map({ $0 != n.parts }) ?? (g.sound == nil) {
                    found.removeLast()
                    next!.foreign = m.at - n.at + (n.foreign ?? 0)
                } else if let a = n.clock, let b = m.clock, b - a > 1.6 * (g.step ?? picture) {
                    next!.foreign = m.at - n.end - heard
                } else {
                    next!.unheard = true
                }
                continue
            }
            // The trail is lost: the end of the data, or something foreign in the middle.
            let heard = try hear(near, whole: false)
            // what comes next is neither sound nor a note: then the last part of this picture is foreign, too
            let torn = try heard == 0 && n.end < dataEnd && RecordingProfile.length(r, g.notes[0], at: n.end, strict: false) == nil
            found[found.count - 1].followed = !torn
            guard near < dataEnd else { break }
            next = try nextGroup(r, g, p.picture, from: near, to: dataEnd, sure: true)
            if torn, found.count > 1 || next != nil { found.removeLast() }
            if let m = next { next!.foreign = torn ? m.at - n.at + (n.foreign ?? 0) : m.at - n.end - heard }
        }

        // The reference has no sound.  If something lies behind very many pictures, this recording has some (behind at least every
        // twelfth one, in 509 real ones); behind a few, it is the end of a damaged picture.
        if g.sound == nil {
            if found.count(where: \.unheard) * 20 > found.count { report.otherSound = true } else {
                var whole: [Group] = []
                for var n in found {
                    if n.unheard, let l = whole.popLast() { n.foreign = n.at - l.at + (l.foreign ?? 0); n.unheard = false }
                    whole.append(n)
                }
                found = whole
            }
        }

        // 1a. when the start is lost, which names the settings: the camera's clock tells how fast the pictures follow each other, too
        let clocks = found.compactMap(\.clock)
        let step = RecordingProfile.Groups.step(clocks) ?? g.step ?? picture
        if !known, let its = g.step, clocks.count >= 5, abs(step / its - 1) > 0.01 {
            throw RebuildError(.settings, "参照视频的帧率不一样：坏的是 \(Self.say(1 / step)) 帧，参照是 \(Self.say(1 / its)) 帧。")
        }
        // 1b. and it tells the pictures of another recording, which look just like these.  (The first note of the file says which one it
        // is, even if the picture behind it is lost.)
        var first = Group(at: dataStart)
        if place != nil, let long = try RecordingProfile.length(r, g.notes[0], at: dataStart, strict: false), let i = try r.at(dataStart, long),
           let c = Notes.clock(r.buf, i, i + long) { (first.clock, first.number) = c }
        found = onlyOwn(found, first, step, picture)

        // 2. behind something foreign, the first pictures need others that are not there: go on at the next one that does not
        let breaks = found.indices.filter { found[$0].foreign != nil }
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
        let sounds = kept.compactMap { k in found[k].sound.map { SoundPiece(at: $0.at, sizes: $0.sizes, after: k + 1) } }

        // 3. what is missing: the clock tells it exactly; without one, as if every second took the same room
        let room = found.reduce(0.0) { $0 + Double($1.end - $1.at) + Double($1.sound?.sizes.reduce(0, +) ?? 0) }
        let perByte = Double(found.count) * picture / max(1, room)
        let head = first                                // the file's own first note, where it is still there
        if !options.piece {
            let first = found[kept[0]]
            let foreign = found[...kept[0]].reduce(0.0) { $0 + Double($1.foreign ?? 0) }
            report.lostAtStart = foreign * perByte + Double(kept[0]) * picture
            // (the pictures of a recording are numbered from 0)
            let told = first.number * picture
            // (A recording that begins with its number 0 behind bytes that are nobody's has lost nothing itself, but the start of
            // the file is lost all the same: that stays told.)
            if report.lostAtStart > 0, first.clock != nil, told > 0, told > report.lostAtStart / 2 - 1, told < report.lostAtStart * 2 + 1 { report.lostAtStart = told }
            // Is what follows surely the recording the file began with?  Only the camera's clock can say: the one in the file's own
            // first note (it is read even where the picture behind it is lost) and the one of the first picture that is kept.
            let proven = head.clock != nil && first.clock != nil && oneRecording(head, first, step)
            report.startUnsure = report.lostAtStart > 0 && !report.tookLongest && !proven
        }
        var gaps: [Int: Double] = [:]                                   // in front of these kept ones
        for (a, b) in zip(kept, kept.dropFirst()) where found[(a + 1) ... b].contains(where: { $0.foreign != nil }) {
            let bytes = found[(a + 1) ... b].reduce(0.0) { $0 + Double($1.foreign ?? 0) }
            var lost = bytes * perByte + Double(b - a - 1) * picture
            if let x = found[a].clock, let y = found[b].clock { lost = max(0, y - x - step) / step * picture }
            guard lost > picture / 2 else { continue }
            gaps[b] = lost
            report.gaps.append(.init(at: Double(number[b]) * picture, lost: lost, unsure: found[a].clock == nil || found[b].clock == nil))
        }
        let unheard = kept.filter { found[$0].unheard }
        report.badSound = unheard.count

        // 4. the tables
        let start = options.piece ? kept.map { found[$0].at }.min()! : 0
        var end = kept.reduce(0) { max($0, found[$1].end) }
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
            let per = picture * Double(t.timescale)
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
                s.durations = [.init(count: 1, value: Int(near: Double(pictures) * picture * Double(t.timescale)))]
                tracks.append(NewTrack(track: o.track, samples: s))
                at += UInt64(o.bytes)
            }
        }
        var draft = Draft(index: p.index, tracks: tracks, end: end, start: start, perByte: perByte)
        guard let a = p.sound, let coder = g.sound, !sounds.isEmpty else { return draft }

        // 5. Where something is missing, sound and picture go on together again: silence is put in, or sound left out.
        let t = p.index.tracks[a]
        let piece = t.seconds(t.usualDuration)
        func middle(_ v: some Collection<Double>) -> Double { v.isEmpty ? 0 : v.sorted()[v.count / 2] }
        /// how late these pieces are written: the pictures before each one, less the sound before it
        func late(_ all: ArraySlice<SoundPiece>) -> [Double] {
            var before = 0
            return all.map { s in defer { before += s.sizes.count }; return Double(number[s.after]) * picture - Double(before) * piece }
        }
        /// the pieces behind each of these groups, up to the next one
        func stretches(_ starts: [Int]) -> [Range<Int>] {
            var from = 0
            return starts.indices.map { i in
                var to = from
                while to < sounds.count, i == starts.count - 1 || sounds[to].after <= starts[i + 1] { to += 1 }
                defer { from = to }
                return from ..< to
            }
        }
        let certain = Set([0] + gaps.keys + unheard).sorted()
        var quiet: [Int] = []
        for range in stretches(certain) {
            quiet += Self.pauses(late(sounds[range]), sounds[range].map(\.sizes.count), piece: piece).map { sounds[range.lowerBound + $0].after - 1 }
        }
        report.badSound += quiet.count
        let starts = Set(certain + quiet).sorted()
        let silence = coder.silence()
        var laid: [SoundPiece] = [], total = 0              // one after the other, and the frames in them; silence lies at `end`
        var lead = 0.0, mediaTime = 0
        var lately: [Double] = []                           // how late the sound was written just before the hole
        for (b, range) in zip(starts, stretches(starts)) {
            if let lost = gaps[b] {
                // Action cameras write it up to a second ahead of its picture: the last of it in front of the hole belongs to the
                // pictures that are lost.
                let over = Double(total) * piece - Double(number[b]) * picture, n = Int(near: min(lost, over) / piece)
                if n > 0 {
                    var last: [SoundPiece] = [], held = 0, keep = Int(near: over / piece)
                    while held < keep, let s = laid.popLast() { last.append(s); held += s.sizes.count }
                    last.reverse()
                    keep = held - keep
                    SoundPiece.drop(n, behind: keep, of: &last)
                    laid += last
                    total -= min(n, held - keep)
                }
            }
            if range.isEmpty { continue }
            var mine = Array(sounds[range])
            if b > 0 || options.piece || found[0].foreign != nil {
                // each piece tells where this stretch of sound starts: when its picture is shown, less the sound before it
                var begins = middle(late(sounds[range].prefix(400))) - (lately.count >= 8 ? middle(lately) : g.late)
                if let lost = gaps[b] {
                    // As sound is written a little later than its picture, the first of it still belongs to the pictures that are lost.
                    let before = Double(number[b]) * picture - begins, n = Int(near: min(lost, before) / piece)
                    if n > 0 {
                        SoundPiece.drop(n, behind: Int(near: (before - lost) / piece), of: &mine)
                        begins += Double(n) * piece
                    }
                }
                let missing = begins - Double(total) * piece
                if total == 0, missing > 0 {
                    lead = missing
                } else if missing > piece / 2 {
                    let n = Int(near: missing / piece)
                    laid += [SoundPiece](repeating: SoundPiece(at: end, sizes: [silence.count], after: b), count: n)
                    total += n
                } else if missing < 0 {
                    let n = Int(-missing / piece)
                    if total == 0 { mediaTime = max(0, Int(near: -missing * Double(t.timescale)) - n * t.usualDuration) }
                    SoundPiece.drop(n, behind: 0, of: &mine)
                }
            }
            for (k, s) in mine.enumerated() {
                if k >= mine.count - 200 { lately.append(Double(number[s.after]) * picture - Double(total) * piece) }
                laid.append(s)
                total += s.sizes.count
            }
            if lately.count > 200 { lately.removeFirst(lately.count - 200) }
        }
        var table = SampleTable()
        for s in laid {
            table.chunks.append(.init(offset: s.at, count: s.sizes.count))
            table.sizes += s.sizes.map { UInt32($0) }
            if s.at == end { draft.silence = silence }
        }
        table.count = table.sizes.count
        if table.count > 0 {
            SampleTable.add(table.count, t.usualDuration, to: &table.durations)
            draft.tracks.append(NewTrack(track: a, samples: table, lead: lead, mediaTime: mediaTime))
        }
        draft.soundDue = Double(pictures) * picture - g.late
        return draft
    }

    /// Something foreign in a recording can be another one of the same camera: its pictures look just like these.  But every first
    /// note tells the camera's clock and the number of its picture, and both together when its recording began.  Returns the pictures
    /// of one recording in their order; the others are only told.  `first`: what the file itself starts with.
    /// Are they of one recording, as far as the camera's clock says?  (In 545 real ones the number runs ahead of the clock by up to
    /// 0.5 % of the time, and falls behind it by 0.1 s at most.)
    private func oneRecording(_ a: Group, _ b: Group, _ step: Double) -> Bool {
        guard let x = a.clock, let y = b.clock else { return true }
        let t = abs(y - x), ahead = (y > x ? b.number - a.number : a.number - b.number) * step - t
        return ahead > -0.2 - 0.002 * t && ahead < 0.2 + 0.01 * t
    }

    private func onlyOwn(_ all: [Group], _ first: Group, _ step: Double, _ picture: Double) -> [Group] {
        func same(_ a: Group, _ b: Group) -> Bool { oneRecording(a, b, step) }
        // rows in which the clock goes on
        var rows: [Range<Int>] = []
        var from = 0
        var last: Group?
        for k in all.indices where all[k].clock != nil {
            if let l = last, !same(l, all[k]) || all[k].clock! <= l.clock! { rows.append(from ..< k); from = k }
            last = all[k]
        }
        rows.append(from ..< all.count)
        guard rows.count > 1 else { return all }

        // the rows of each recording, the first one of the file first
        var kinds: [[Int]] = []
        for (i, row) in rows.enumerated() {
            let a = all[row.lowerBound], z = all[row.upperBound - 1]
            let k = kinds.firstIndex { $0.suffix(16).contains { j in
                let b = all[rows[j].lowerBound], y = all[rows[j].upperBound - 1]
                if let i = a.clock, let j = y.clock, i >= j { return same(y, a) }
                if let i = z.clock, let j = b.clock, i <= j { return same(z, b) }
                return same(a, b)
            } }
            if let k { kinds[k].append(i) } else { kinds.append([i]) }
        }
        let count = kinds.map { $0.reduce(0) { $0 + rows[$1].count } }
        // What the file starts with is its own, or what stands at the place that was named; if the start is lost, the longest one.
        let mine: Int
        if place != nil ? all[0].at == dataStart : options.start > 0 { mine = 0 }
        else if first.clock != nil, let k = kinds.firstIndex(where: { $0.contains { all[rows[$0].lowerBound].clock != nil && same(first, all[rows[$0].lowerBound]) } }) { mine = k }
        else { mine = count.indices.max { count[$0] < count[$1] }!; report.tookLongest = kinds.count > 1 }
        for k in kinds.indices where k != mine && count[k] >= 3 {
            report.others.append(.init(at: all[rows[kinds[k][0]].lowerBound].at, seconds: Double(count[k]) * picture))
        }

        var own: [(index: Int, clock: Double)] = []
        for i in kinds[mine] {
            var row = rows[i]
            // the end of the last picture in front of something foreign may be foreign, too
            if row.upperBound < all.count, !all[row.upperBound - 1].followed { row = row.lowerBound ..< row.upperBound - 1 }
            for k in row { own.append((k, all[k].clock ?? own.last?.clock ?? 0)) }
        }
        // A part of it may stand in the file twice, or too early: the clock knows the order.
        own.sort { ($0.clock, $0.index) < ($1.clock, $1.index) }
        var out: [Group] = []
        var before: (index: Int, clock: Double)?
        for o in own {
            var n = all[o.index]
            if let b = before {
                if o.index != b.index + 1 {
                    guard n.clock == nil || o.clock - b.clock > step / 2 else { continue }           // the same picture once more
                    let goesOn = n.clock != nil && o.clock - b.clock < 1.6 * step
                    n.unheard = goesOn
                    n.foreign = goesOn ? nil : n.at > all[b.index].end ? n.at - all[b.index].end : 0
                }
            } else if o.index > 0 {
                n.foreign = n.at - dataStart
                n.unheard = false
            }
            out.append(n)
            before = o
        }
        return out
    }

    /// A camera that cannot keep up leaves some of the sound out, and tells so only in the index: from there on every piece is
    /// written later after its picture than before.  Returns the numbers of the pieces behind such places.  `late`: how late each one
    /// is; `frames`: how many are in it.
    /// (Played through on 509 real recordings, whole and cut at 19 places: no false alarm.  In the last second of a recording all the
    /// pictures are written before the rest of the sound: so enough of it has to follow.)
    static func pauses(_ late: [Double], _ frames: [Int], piece: Double, limit: Double = 0.1) -> [Int] {
        let long = max(20, Int(near: 2.13 / piece))          // so many frames have to follow, and so many before are looked at
        // the least late one of those that follow each piece; nil: not enough do
        var least = [Double?](repeating: nil, count: late.count)
        var line: [Int] = [], head = 0                      // the candidates, the least late one first
        var to = late.count, held = 0
        for j in late.indices.reversed() {
            while line.count > head, late[line[line.count - 1]] >= late[j] { line.removeLast() }
            line.append(j)
            held += frames[j]
            while held - frames[to - 1] >= long { to -= 1; held -= frames[to] }
            while line[head] >= to { head += 1 }
            if held >= long { least[j] = late[line[head]] }
        }
        var out: [Int] = []
        var shift = 0.0                                     // so much later than at the start is usual by now
        var recent: [(piece: Int, late: Double)] = []
        (head, held) = (0, 0)
        var first = 0, total = 0
        for j in late.indices {
            guard let most = least[j] else { break }
            if total >= 20 {
                let more = most - shift - recent[head].late
                if more > limit { out.append(j); shift += more }
            }
            while recent.count > head, recent[recent.count - 1].late >= late[j] - shift { recent.removeLast() }
            recent.append((j, late[j] - shift))
            held += frames[j]
            total += frames[j]
            while held - frames[first] >= long { held -= frames[first]; first += 1 }
            while recent[head].piece < first { head += 1 }
        }
        return out
    }

    /// The group at `at`.  `strict`: its notes have to be in order down to the last byte.
    private func group(_ r: WindowReader, _ g: RecordingProfile.Groups, _ kind: RecordingProfile.Picture, at: UInt64, first: Bool, strict: Bool) throws -> Group? {
        var out = Group(at: at)
        var p = at
        for n in g.notes {
            guard let long = try RecordingProfile.length(r, n, at: p, strict: strict && n.strict) else { return nil }
            if out.notes.isEmpty, let i = try r.at(p, long), let c = Notes.clock(r.buf, i, i + long) { (out.clock, out.number) = c }
            out.notes.append(p)
            out.noteBytes.append(UInt32(long))
            p += UInt64(long)
        }
        let extra = UInt64(g.once.reduce(0) { $0 + $1.bytes })
        for once in first && extra > 0 ? [true, false] : [false] {
            let q = once ? p + extra : p
            if let (n, key, parts) = try picture(r, g, kind, at: q) {
                out.once = once
                out.picture = q
                out.bytes = n
                out.key = key
                out.parts = parts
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
            guard let c = try r.find(g.notes[0].tag, p, to, each: { try tick(.finding, at: $0) }) else { return nil }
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
    private func picture(_ r: WindowReader, _ g: RecordingProfile.Groups, _ kind: RecordingProfile.Picture, at: UInt64) throws -> (bytes: Int, key: Bool, parts: Int)? {
        var p = at
        var parts = 0
        var key = false
        func whole() -> (Int, Bool, Int)? { parts > 0 && p - at < UInt64(UInt32.max) ? (Int(p - at), key, parts) : nil }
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
        /// something foreign in the middle: how many pictures are before it, how many bytes it has, and where it starts
        var breaks: [(pictures: Int, bytes: UInt64, at: UInt64)] = []
        /// the picture stood still here while the sound went on: how many are before it, and for how many moments
        var still: [(pictures: Int, moments: Int)] = []

        /// the end of the last picture
        var end: UInt64 { pictures.last.map { $0.offset + $0.sizes.reduce(0) { $0 + UInt64($1) } } ?? 0 }

        mutating func dropLast() {
            pictures[pictures.count - 1].sizes.removeLast()
            if pictures[pictures.count - 1].sizes.isEmpty { pictures.removeLast() }
            count -= 1
        }
    }

    /// `torn`: a picture starts here, but its end is something else
    private enum Found { case whole(Int), torn, cut, none }

    private func picture(_ r: WindowReader, _ b: RecordingProfile.Borders, at: UInt64) throws -> Found {
        guard let p = ProResHead(try r.bytes(at, ProResHead.length), 0), p.fits(b.first), p.bytes >= b.smallest, p.bytes <= b.largest else { return .none }
        guard UInt64(p.bytes) <= r.end - at else { return .cut }
        // A picture does not say whose it is, and another recording of the same settings can go on in the middle of one: a disk's
        // clusters are a multiple of the borders.  The picture that is torn there shows the place.
        return try ProResHead.endsWhole(p.bytes, { try r.bytes(at + UInt64($0), $1) }) ? .whole(p.bytes) : .torn
    }

    /// The first border from here on.  A piece out of the middle has its borders counted from its own start.
    private func border(_ p: UInt64, _ b: RecordingProfile.Borders) -> UInt64 {
        let zero = place == nil ? options.start % b.step : 0
        return (max(p, zero) - zero + b.step - 1) / b.step * b.step + zero
    }

    private func scanBorders(_ b: RecordingProfile.Borders, from: UInt64) throws -> BorderScan {
        let r = WindowReader(f, end: dataEnd, window: 256 << 10)
        // (so a picture that is not recognised any more may be taken for sound: listen() has a closer look)
        let farthest = b.sounds.reduce(UInt64(1 << 20)) { $0 + UInt64(b.most * $1.bytes) + 2 * b.step }
        var out = BorderScan()
        var pos = border(from, b)
        var gap: UInt64?
        var torn = false                                    // the gap starts with a torn picture: no sound, however short it is

        /// Something foreign starts at g: the last picture in front of it may have been hit, too.  Returns where it starts then.
        func dropTorn(_ g: UInt64) throws -> UInt64 {
            guard out.count > 1, out.gaps.last.map({ $0.pictures < out.count }) ?? true, let n = out.pictures.last?.sizes.last else { return g }
            let at = out.end - UInt64(n)
            if ProResHead.isWhole(try f.read(at, Int(n)), 0, Int(n)) { return g }
            out.dropLast()
            return at
        }
        /// no picture from g up to pos: sound, or something foreign
        func close(_ g: UInt64, _ pos: UInt64) throws {
            defer { torn = false }
            guard out.count > 0 || from > dataStart else { return }
            if !torn, pos - g <= farthest { out.gaps.append(.init(from: g, to: pos, pictures: out.count)); return }
            let at = try dropTorn(g)
            out.breaks.append((out.count, pos - at, at))
        }

        scan: while pos < dataEnd {
            try tick(.finding, at: pos)
            switch try picture(r, b, at: pos) {
            case .cut:
                if let g = gap { try close(g, pos) }
                gap = nil
                break scan
            case .whole(let n):
                if let g = gap { try close(g, pos); gap = nil }
                var sizes = [UInt32(n)]
                var p = pos + UInt64(n)
                var next = try picture(r, b, at: p)
                while case .whole(let m) = next {
                    sizes.append(UInt32(m))
                    p += UInt64(m)
                    next = try picture(r, b, at: p)
                }
                out.pictures.append((pos, sizes))
                out.count += sizes.count
                if case .torn = next { (gap, torn, pos) = (p, true, border(p + 1, b)) } else { pos = border(p, b) }
            case .torn:
                // (sound in front of it is sound all the same)
                if let g = gap, !torn { try close(g, pos); gap = nil }
                if gap == nil { (gap, torn) = (pos, true) }
                pos += b.step
            case .none:
                if let box = try OwnIndex.box(r, at: pos), pos + UInt64(box.bytes) <= dataEnd {
                    if let g = gap { try close(g, pos); gap = nil }
                    pos = border(pos + UInt64(box.bytes), b)
                } else {
                    if gap == nil { gap = pos }
                    pos += b.step
                }
            }
        }
        if let g = gap {
            // The data ends in a piece of sound, or in something foreign.
            if !torn, dataEnd - g <= farthest { out.gaps.append(.init(from: g, to: dataEnd, pictures: out.count, open: true)) } else { _ = try dropTorn(g) }
        }
        // (behind the last picture nothing is missing in the middle any more, but at the end)
        while let x = out.breaks.last, x.pictures >= out.count {
            out.gaps.removeAll { $0.from > x.at }
            out.breaks.removeLast()
        }
        return out
    }

    /// n moments of sound: those of the first track at `at`, and from the next border on the same ones of the next track
    /// - without `skip` of them at the start and `cut` at the end
    private struct SoundRound { var at: UInt64; var moments: Int; var skip = 0; var cut = 0; var used: Int { moments - skip - cut } }

    /// The sound between two pictures.  `first`: it may be the first one of the recording; `ending`: no picture follows, it may be
    /// the last one of a recording that was stopped (for recordings with several sound tracks); `coded`: no picture follows and
    /// the recording has one sound track: a time code may lie between its last pieces; `expected`: the number of moments that
    /// would keep step with the picture; `longest`: the most that is believed.  nil: this is no sound.
    private func soundRounds(_ b: RecordingProfile.Borders, _ gap: BorderScan.Gap, first: Bool, ending: Bool = false, coded: Bool = false, expected: Double, longest: Int) throws -> [SoundRound]? {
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
            var noted = false
            while p < span {
                let end = data(p, span)
                if end <= p { break }
                if gap.open, data(p, min(up(p + 1), span)) - p < 16 { break }      // a short note, not sound
                // A recorder that keeps a time code writes it when it stops: four bytes at a border.  Mostly behind the last piece
                // of sound (listen() takes that off the gap), but it can also lie in front of what was left of the sound (two of
                // 17 real recordings: sound, time code, 1104 or 2208 moments of sound, box).  Not sound: the next piece starts
                // at the next border.
                if coded, !gap.open, case let lead = data(p, min(up(p + 1), span)) - p, lead > 0, lead < 16 {
                    noted = true
                    p = up(p + 1)
                    continue
                }
                var n = 0
                for m in stride(from: max(b.grid, 1), through: min((span - p) / one.bytes, longest), by: max(b.grid, 1)) {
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
                    else if first, rounds.isEmpty, (end - p) / one.bytes <= longest { n = (end - p + one.bytes - 1) / one.bytes }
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
                // they can be.  (If it is something else, it has to sound.)
                let room = ((span - step) / one.bytes + 1 ... max((span - step) / one.bytes + 1, span / one.bytes)).filter { $0 > 0 && $0 % b.grid == 0 && $0 <= longest }
                guard let n = room.min(by: { abs(Double($0) - expected) < abs(Double($1) - expected) }) else { return nil }
                return try data(0, span) == 0 || jump(round(0, n), b).map({ $0 <= 20 }) ?? false ? [round(0, n)] : nil
            }
            guard total > 0, p >= span || gap.open || data(p, span) == p else { return nil }
            if b.grid > 1, !gap.open, !noted, span % step == 0 || rounds.count == 1 {
                // When the sound has silence of its own, one long piece looks like several, or like a shorter one: the one that
                // keeps step with the picture is right.
                let silent = rounds.count > 1 || !sounds(0, total * one.bytes, one.bytes)
                if silent {
                    var best = (abs(Double(total) - expected), rounds)
                    for m in stride(from: b.grid, through: min(span / one.bytes, longest), by: b.grid) where up(m * one.bytes) >= up(span) && data(m * one.bytes, span) == m * one.bytes {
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
        /// A whole piece of any length.  Its first track ends somewhere in front of a border: from the last byte there that is not
        /// zero on, the smallest number that leaves only zeros behind every track.
        func anyLength() -> SoundRound? {
            for border in stride(from: step, through: longest < span / one.bytes ? longest * one.bytes + step : span, by: step) where border <= span {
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
                    if fits(n) { return round(0, n) }
                    n = next
                }
            }
            return nil
        }
        if gap.open {
            // The data ends in here.  A recording that was stopped ends with a whole piece of any length, what was left to write,
            // and its notes.  (Tried with the usual lengths only, one of them can leave zeros in front of a border by chance: then
            // the last track's sound would be read from where the notes lie.)
            if let whole = anyLength() { return [whole] }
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
        // Behind the last picture of a recording that was stopped: the whole piece of any length first.
        if ending, let whole = anyLength() { return [whole] }
        var usual: SoundRound?
        if b.grid > 1 {
            let all = stride(from: b.grid, through: min(span / b.sounds.reduce(0) { $0 + $1.bytes }, longest), by: b.grid).filter(fits)
            if let least = all.first {
                if goes(least) { return [round(0, least)] }
                usual = round(0, all.min { abs(Double($0) - expected) < abs(Double($1) - expected) }!)
                if !first { return [usual!] }
            }
        }
        // The first piece has any length, and so has the last one of a recording that was stopped.
        guard first || ending || b.grid == 1 else { return nil }
        return (anyLength() ?? usual).map { [$0] }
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
            p = border(p + UInt64(r.moments * s.bytes), b)
        }
    }

    /// How far the sound jumps from one moment to the next, in the high byte of its numbers: sound goes on smoothly, in the data of a
    /// picture every byte jumps.  (3,053 real pieces: 4.8 at most; pictures: 46 at least, dark ones too.)  nil: it cannot be told.
    /// The worst of all tracks.
    private func jump(_ r: SoundRound, _ b: RecordingProfile.Borders) throws -> Double? {
        guard b.plain, r.used > 1 else { return nil }
        var worst: Double?
        var p = r.at
        for (k, s) in b.sounds.enumerated() {
            if k < b.plains.count, b.plains[k], let j = Self.jump(try f.read(p + UInt64(r.skip * s.bytes), min(r.used * s.bytes, 4 << 20))[...], s.bytes) {
                worst = max(worst ?? j, j)
            }
            p = border(p + UInt64(r.moments * s.bytes), b)
        }
        return worst
    }
    private static func jump(_ d: ArraySlice<UInt8>, _ bytes: Int) -> Double? {
        var sum = 0, n = 0
        for i in stride(from: d.startIndex + 2 * bytes - 1, to: d.endIndex, by: bytes) {
            sum += abs(Int(Int8(bitPattern: d[i])) - Int(Int8(bitPattern: d[i - bytes])))
            n += 1
        }
        return n > 0 ? Double(sum) / Double(n) : nil
    }
    /// Is there sound in every tenth of a second of it?
    private func sounds(_ r: SoundRound, _ b: RecordingProfile.Borders) throws -> Bool {
        guard b.plain, let one = b.sounds.first else { return false }
        let d = try f.read(r.at, r.used * one.bytes), part = 4800 * one.bytes
        return stride(from: 0, to: d.count, by: part).allSatisfy { a in
            let x = d[a ..< min(a + part, d.count)]
            return x.contains { $0 != 0 } && (Self.jump(x, one.bytes) ?? 0) <= 20
        }
    }

    /// `pictures`: so many of those that were found are before it; `broken`: something is missing in front of it; `told`: that has been
    /// counted as bad sound
    private struct Round { var sound: SoundRound; var pictures: Int; var broken: Bool; var told = false }

    /// How picture and sound go together: moments of sound per second, seconds per picture, and the seconds of the pictures
    /// in front of those that were found.
    private struct Beat {
        var rate: Double
        var picture: Double
        var before: Double
        /// the number of moments when so many pictures are over; `still`: places where the picture stood still
        func moments(_ pictures: Int, _ still: [(pictures: Int, moments: Int)]) -> Double {
            (before + Double(pictures) * picture) * rate + still.reduce(0.0) { $0 + ($1.pictures <= pictures ? Double($1.moments) : 0) }
        }
    }

    /// A recorder that keeps a time code writes it behind the last piece of sound, from the next border on: four bytes, and
    /// nothing but zeros behind them up to the box that follows.  Returns where it lies in this gap.
    private func timeCode(_ gap: BorderScan.Gap, _ b: RecordingProfile.Borders) throws -> UInt64? {
        guard gap.to > gap.from, gap.to - gap.from <= 16 << 20 else { return nil }
        let d = try f.read(gap.from, Int(gap.to - gap.from)), step = Int(b.step)
        guard let e = d.lastIndex(where: { $0 != 0 }) else { return nil }
        let at = e / step * step
        return e - at < 16 ? gap.from + UInt64(at) : nil
    }

    /// The pieces of sound between the pictures.  `already`: so many moments are there before; `startLost`: the recording starts with
    /// something foreign; `own`: the profile is the recording's own.  Where much more lies between two pictures than the sound that
    /// is due there, a picture is not recognised any more: that place becomes a break.
    private func listen(_ b: RecordingProfile.Borders, _ scan: inout BorderScan, _ beat: Beat, already: Int, startLost: Bool = false, own: Bool = false) throws -> [Round] {
        let first = place != nil && already == 0 && !own
        var rounds: [Round] = []
        var sound = already
        var breaks = scan.breaks[...]
        var ahead = b.ahead
        var broken = startLost                              // something is missing in front of the next piece
        var adrift = startLost || place == nil && already == 0       // how much sound is due is not known
        var told = startLost
        var bad = 0
        var lost: [(pictures: Int, bytes: UInt64, at: UInt64)] = []
        var any = b                                         // pieces of any length
        any.grid = 1
        // How far the sound is ahead of the pictures after each piece: always the same to 0.023 s (24 clips of iPhones, the longest
        // one with 97,000 pictures).  More than that means that the picture stood still.
        var steps: [Double] = []
        func inStep() -> Bool { steps.count >= 4 && steps.max()! - steps.min()! < beat.rate / 20 }
        // (an iPhone's notes are short)
        let picture = max(UInt64(b.least / 2), b.notes + b.step)
        for gap in scan.gaps {
            while let x = breaks.first, x.at < gap.from { broken = true; adrift = true; breaks.removeFirst() }
            let due = beat.moments(gap.pictures, scan.still) + ahead - Double(sound)
            let expected = adrift ? Double(b.most) : due
            let start = first && rounds.isEmpty
            // (Behind the last picture none can stand still.  A recorder that writes the sound a little behind the pictures writes
            // all that is left when it stops: more than usual.)
            let last = gap.pictures >= scan.count
            var gap = gap
            // A recorder that keeps a time code writes it behind the last piece of sound, from the next border on: four bytes, not
            // sound.  (Here a box follows; where the data ends in the gap, soundRounds sees it.)
            if last, !gap.open, b.sounds.count == 1, let note = try timeCode(gap, b) {
                gap.to = note
                if gap.to <= gap.from { continue }             // nothing but that behind the last picture
            }
            // (the time code can also lie between the last two pieces of sound: soundRounds steps over it there)
            let coded = last && !gap.open && b.sounds.count == 1
            func look(first: Bool) throws -> [SoundRound] {
                try soundRounds(b, gap, first: first, coded: coded, expected: expected, longest: first ? 2 * b.most : b.most + b.grid) ?? []
            }
            func whole() throws -> [SoundRound] { try soundRounds(b, gap, first: false, ending: true, coded: coded, expected: expected, longest: 2 * b.most) ?? [] }
            var found: [SoundRound] = []
            // The last piece of a recording that was stopped has any length; here something of its own follows it, a box.  With
            // several sound tracks that is looked for first: one of the usual lengths can fit as well by chance, and then the end
            // of the last track's sound would be read from where the notes lie.
            if last, !gap.open, b.sounds.count > 1 { found = try whole() }
            if found.isEmpty { found = try look(first: start && !startLost) }
            // (when the start is lost, this may be the first one all the same)
            if found.isEmpty, start, startLost { found = try look(first: true) }
            if found.isEmpty, last, !gap.open, b.sounds.count == 1 { found = try whole() }
            var still = false
            if found.isEmpty, !gap.open, !adrift, inStep(), b.sounds.count == 1 {
                // far more than usual, in pieces of another length: if all of it sounds, the picture stood still for long
                for x in [b, any] where !still {
                    found = try soundRounds(x, gap, first: false, expected: expected, longest: .max) ?? []
                    still = try !found.isEmpty && found.allSatisfy { try sounds($0, b) }
                }
                if !still { found = [] }
            }
            var n = 0
            var rest = gap.from                             // where the sound in here ends
            var foreign = false
            for r in found {
                let much = Double(n + r.used) > max(0, expected) + Double(b.most)
                // This is no sound.  (Every piece is listened to: one that was overwritten can have the right length by chance.)
                if let j = try jump(r, b), j > 40 { foreign = true; break }
                if much, !still, !gap.open, try rounds.count < 4 || !sounds(r, b) { foreign = true; break }
                rounds.append(Round(sound: r, pictures: gap.pictures, broken: broken, told: told))
                n += r.used
                sound += r.used
                (broken, told) = (false, false)
                rest = r.at
                for s in b.sounds { rest = border(rest + UInt64(r.moments * s.bytes), b) }
            }
            let more = Double(n) - due, one = beat.picture * beat.rate
            if !still, n > 0, !foreign, !adrift, !gap.open, !last, more > beat.rate / 10, inStep() { still = try found.allSatisfy { try sounds($0, b) } }
            if still, !last, more > one / 2 {
                let long = (more / one).rounded() * one
                scan.still.append((gap.pictures, Int(near: long)))
                // (what is less than a picture stays as it is)
                ahead += more - long
                steps = steps.map { $0 + more - long }
            }
            if n > 0, adrift { ahead = Double(sound) - beat.moments(gap.pictures, scan.still); adrift = false; steps = [] }
            if n > 0 { steps.append(Double(sound) - beat.moments(gap.pictures, scan.still)) }
            if steps.count > 50 { steps.removeFirst() }
            rest = min(rest, gap.to)
            if !gap.open, gap.to - rest > picture { foreign = true }
            if foreign, !gap.open { lost.append((gap.pictures, gap.to - rest, rest)) } else if n == 0, !gap.open { bad += 1; told = true }
            if foreign || n == 0 { broken = true; adrift = true }
        }
        // The reference may store its sound in another way: then far more lies at most places than the sound that is due, or next to
        // nothing is recognised.  Noise instead of sound would be worse than none.
        let heard = Double(sound - already) / beat.rate, seen = Double(scan.count) * beat.picture + Double(scan.still.reduce(0) { $0 + $1.moments }) / beat.rate
        if !own, lost.count > scan.gaps.count / 2 || bad > max(2, rounds.count) || rounds.isEmpty && bad > 0 || heard > 1.2 * seen + 1 {
            report.otherSound = scan.gaps.count >= 2
            report.badSound += max(1, scan.gaps.count)
            scan.still = []
            return []
        }
        report.badSound += bad
        if !lost.isEmpty { scan.breaks = (scan.breaks + lost).sorted { $0.at < $1.at } }
        return rounds
    }

    /// behind the last byte of these pieces
    private func end(of rounds: [Round], _ b: RecordingProfile.Borders) -> UInt64 {
        var end: UInt64 = 0
        for r in rounds {
            var p = r.sound.at
            for s in b.sounds {
                end = max(end, p + UInt64((r.sound.moments - r.sound.cut) * s.bytes))
                p = border(p + UInt64(r.sound.moments * s.bytes), b)
            }
        }
        return end
    }

    /// Adds the pieces to their tracks.  Where something is missing, sound and picture go on together again: silence is put in,
    /// or sound left out.  Returns the silence; it belongs at `silenceAt`.
    private func lay(_ rounds: [Round], _ b: RecordingProfile.Borders, _ beat: Beat, _ scan: BorderScan, silenceAt end: UInt64, to index: inout MovieIndex) -> [UInt8] {
        guard let a = b.sounds.first else { return [] }
        var silence: [UInt8] = []
        var ahead = b.ahead
        var lately: [Double] = []
        var sound = index.tracks[a.track].samples.count
        var over = 0                                        // so many moments have to be left out
        for (i, round) in rounds.enumerated() {
            var x = round
            let inStep = beat.moments(x.pictures, scan.still)
            if x.broken, sound > 0 || place != nil {
                if lately.count >= 4 { ahead = lately.sorted()[lately.count / 2] }
                // every piece up to the next break says where this stretch of sound begins
                var before = 0
                var says: [Double] = []
                for y in rounds[i...].prefix(200) {
                    if y.broken, !says.isEmpty { break }
                    before += y.sound.used
                    says.append(beat.moments(y.pictures, scan.still) + ahead - Double(before))
                }
                let missing = Int(near: says.sorted()[says.count / 2]) - sound
                over = 0
                if missing > Int(beat.rate / 50) {
                    if !x.told { report.badSound += 1 }                  // the pictures of this moment are there, its sound is not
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
                    over = -missing
                }
                lately = []
            }
            x.sound.skip = min(over, x.sound.used)
            over -= x.sound.skip
            addSound(b, x.sound, to: &index)
            sound += x.sound.used
            lately.append(Double(sound) - inStep)
            if lately.count > 200 { lately.removeFirst(100) }
        }
        return silence
    }

    /// The pictures that were found, behind those that are there.  `time`: how long one lasts.
    private func add(_ scan: BorderScan, to s: inout SampleTable, lasting time: Int, _ beat: Beat) {
        // (the spare index may note one size for all its pictures; those found here have their own)
        if !scan.pictures.isEmpty { s.listSizes() }
        var still = scan.still[...]
        var count = 0                                       // so many of them have been added
        for c in scan.pictures {
            s.chunks.append(.init(offset: c.offset, count: c.sizes.count))
            s.sizes += c.sizes
            if s.keys != nil { s.keys! += (1 ... c.sizes.count).map { UInt32(s.count + $0) } }
            s.count += c.sizes.count
            count += c.sizes.count
            // (the sound that goes on while the picture stands still comes right behind it)
            if let x = still.first, x.pictures <= count {
                let more = Int(near: Double(x.moments) / beat.rate / beat.picture) * time
                SampleTable.add(c.sizes.count - 1, time, to: &s.durations)
                SampleTable.add(1, time + more, to: &s.durations)
                still.removeFirst()
            } else { SampleTable.add(c.sizes.count, time, to: &s.durations) }
        }
    }

    private func fromBorders(_ p: RecordingProfile, _ b: RecordingProfile.Borders) throws -> Draft {
        report.method = .borders
        var scan = try scanBorders(b, from: dataStart)
        guard let one = scan.pictures.first, let head = ProResHead(try f.read(one.offset, ProResHead.length), 0) else {
            throw RebuildError(.nothing, "这段视频里没有找到完整的画面。")
        }
        // (when the start of the recording is lost, nobody has compared its colours with the reference's yet)
        guard head.colours == b.first.colours else { throw RebuildError(.settings, "参照视频的颜色设置不一样（比如一段是 Log，一段不是）。") }
        var index = p.index
        let vt = index.tracks[p.video]
        // every picture says how fast they follow each other
        var scale = vt.timescale, time = p.time
        if head.rateCode != b.first.rateCode, let r = head.rate { (scale, time) = (r.scale, r.time) }
        let picture = Double(time) / Double(scale)

        // find the pieces of sound first: where silence goes is known when all of them are
        var beat = Beat(rate: 1, picture: picture, before: 0)
        var rounds: [Round] = []
        if let a = b.sounds.first {
            beat.rate = Double(index.tracks[a.track].timescale)
            // (the first picture is at the first border)
            rounds = try listen(b, &scan, beat, already: 0, startLost: place != nil && one.offset > dataStart + 2 * b.step)
        } else if Double(scan.gaps.reduce(0) { $0 + $1.to - $1.from }) > 150_000 * picture * Double(scan.count) {
            // the reference has no sound, but between these pictures lies far more than an iPhone's notes
            report.badSound = scan.gaps.count
            report.otherSound = true
        }
        var video = SampleTable()
        if vt.samples.keys != nil { video.keys = [] }
        add(scan, to: &video, lasting: time, beat)
        var tracks = [NewTrack(track: p.video, samples: video, timescale: scale)]
        let pictureEnd = video.place?.to ?? 0
        var silence: [UInt8] = []
        var due: Double?

        if let a = b.sounds.first {
            let rate = beat.rate
            for s in b.sounds {
                var empty = SampleTable()
                empty.constantSize = index.tracks[s.track].samples.constantSize
                empty.frameBytes = index.tracks[s.track].samples.frameBytes
                index.tracks[s.track].samples = empty
            }
            silence = lay(rounds, b, beat, scan, silenceAt: max(pictureEnd, end(of: rounds, b)), to: &index)
            let sound = index.tracks[a.track].samples.count
            if sound > 0 {
                let at = index.tracks[a.track]
                let early = options.soundAhead ?? Double(at.mediaTime) / rate - Double(at.lead) / Double(index.timescale)
                var start = max(0, early), lead = max(0, -early)
                if place == nil {
                    // a piece out of the middle: each piece of sound tells where the sound belongs
                    var before = 0
                    var says: [Double] = []
                    for x in rounds.prefix(400) { before += x.sound.used; says.append((beat.moments(x.pictures, scan.still) + b.ahead - Double(before)) / rate) }
                    let begins = says.sorted()[says.count / 2] - early
                    start = max(0, -begins)
                    lead = max(0, begins)
                }
                for s in b.sounds {
                    tracks.append(NewTrack(track: s.track, samples: index.tracks[s.track].samples, lead: lead,
                                           mediaTime: Int(near: start * Double(index.tracks[s.track].timescale))))
                }
                due = (beat.moments(scan.count, scan.still) + b.ahead) / rate - start
            }
        }
        var end = pictureEnd
        if silence.isEmpty { for t in tracks { end = max(end, t.samples.place?.to ?? 0) } }
        else { end = tracks.dropFirst().reduce(pictureEnd) { r, t in t.samples.chunks.reduce(r) { max($0, $1.offset) } } }
        guard end <= dataEnd else { throw RebuildError(.nothing, "这段视频里没有找到完整的画面。") }
        let perByte = tell(scan, beat, from: one.offset, to: end)
        // (a ProRes picture does not say whose it is: with the start gone, what follows may be another recording)
        if !options.piece, one.offset > dataStart + 2 * b.step { report.lostAtStart = Double(one.offset - dataStart) * perByte; report.startUnsure = report.lostAtStart > 0 }
        return Draft(index: index, tracks: tracks, silence: silence, end: end, start: place == nil ? one.offset : 0, perByte: perByte, soundDue: due)
    }

    /// What was missing between the pictures that were found.  `from`, `to`: the data that is in the new file.  Returns the seconds
    /// one byte stands for.
    private func tell(_ scan: BorderScan, _ beat: Beat, from: UInt64, to: UInt64) -> Double {
        let perByte = (beat.before + Double(scan.count) * beat.picture) / max(1, Double(to) - Double(from) - Double(scan.breaks.reduce(0) { $0 + $1.bytes }))
        // (a ProRes picture does not say whose it is)
        report.gaps = scan.breaks.map { .init(at: beat.moments($0.pictures, scan.still) / beat.rate, lost: Double($0.bytes) * perByte, unsure: true) }
        for x in scan.still {
            let long = Double(x.moments) / beat.rate, at = beat.moments(x.pictures, scan.still) / beat.rate - long
            // (the sound of one pause may come in two pieces)
            if let l = report.stills.last, at - l.at - l.seconds < 0.5 { report.stills[report.stills.count - 1].seconds += long } else { report.stills.append(.init(at: at, seconds: long)) }
        }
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
            if d.own { front = []; for v: UInt32 in [20, BoxType("ftyp").code, BoxType("qt  ").code, 0, BoxType("qt  ").code] { front.append32(v) } }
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
        guard out >= 0 else { throw cannotMake(errno) }
        var open = true
        defer { if open { close(out) } }
        func put(_ b: [UInt8], at: UInt64) throws {
            do { try Sys.pwrite(out, b, at) } catch let e as SysError { throw RebuildError(.write, "新文件写不下去：\(errorText(e.code))。", code: e.code, path: outPath) }
        }
        do {
            try put(front, at: 0)
            let from = front.isEmpty ? 0 : d.start
            f.noCache()
            var p = from
            var check = PictureCheck(d), heard = SoundCheck(d)
            while p < d.end {
                try tick(.writing, at: p)
                let b = try f.read(p, Int(min(8 << 20, d.end - p)))
                guard !b.isEmpty else { throw MediaReadError(offset: p, code: 0) }
                check.look(b, at: p)
                heard.look(b, at: p)
                try put(b, at: UInt64(Int64(p) + shift))
                p += UInt64(b.count)
            }
            report.badPictures = check.bad
            report.badAt = check.first.map { Double($0) / max(1, report.rate) }
            (report.blankSound, report.blankSoundSeconds, report.blankSoundAt) = heard.told
            let end = UInt64(Int64(d.end) + shift)
            try put(d.silence, at: end)
            try put(moov, at: end + UInt64(d.silence.count))
            for (at, b) in patches { try put(b, at: at) }
            guard fsync(out) == 0 || errno == ENOTSUP || errno == EINVAL else { throw RebuildError(.write, "新文件写不下去：\(errorText(errno))。", code: errno, path: outPath) }
            // (the date of the last change of its content: names and attributes do not matter)
            var now = stat()
            guard fstat(f.fd, &now) == 0, now.st_size == atFirst.st_size, now.st_mtimespec.tv_sec == atFirst.st_mtimespec.tv_sec,
                  now.st_mtimespec.tv_nsec == atFirst.st_mtimespec.tv_nsec else {
                throw RebuildError(.read, "修的时候，这段坏视频变了：有别的程序在改它。等它弄完，再修一次。", code: 0, path: brokenPath)
            }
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

    /// Looks at every picture while it is copied: is it one from its first to its last byte?  ProRes: see ProResHead.  H.264 and H.265:
    /// its parts fill it, and none of them has three zero bytes in a row, which the format forbids: so a wiped cluster is noticed, too.
    /// (Other bytes inside one part are not: only a decoder may stumble over them.)
    private struct PictureCheck {
        private var pictures: [(at: UInt64, size: Int, number: Int)] = []
        private let prores: Bool
        private var k = 0
        private var buf: [UInt8] = []
        private var start: UInt64 = 0                       // the place of buf[0]
        private(set) var bad = 0
        /// the number of the first damaged one, from 0 on
        private(set) var first: Int?

        init(_ d: Draft) {
            let v = d.tracks[0], codec = d.index.tracks[v.track].codec
            prores = ["apch", "apcn", "apcs", "apco", "ap4h", "ap4x"].contains(codec)
            guard prores || ["hvc1", "hev1", "dvh1", "dvhe", "avc1", "avc3"].contains(codec) else { return }
            pictures.reserveCapacity(v.samples.count)
            v.samples.eachChunk { c, first, _ in
                var at = c.offset
                for i in first ..< first + c.count {
                    let n = v.samples.sizes.isEmpty ? v.samples.frameBytes : Int(v.samples.sizes[i])
                    if n > 0, n < 256 << 20 { pictures.append((at, n, i)) } else { note(i) }
                    at += UInt64(n)
                }
            }
            pictures.sort { $0.at < $1.at }
        }

        private mutating func note(_ number: Int) { bad += 1; first = min(first ?? number, number) }

        mutating func look(_ b: [UInt8], at p: UInt64) {
            guard k < pictures.count else { return }
            if buf.isEmpty { buf = b; start = p } else { buf += b }
            let end = start + UInt64(buf.count)
            while k < pictures.count, pictures[k].at + UInt64(pictures[k].size) <= end {
                let x = pictures[k]
                if x.at < start || !isPicture(Int(x.at - start), x.size) { note(x.number) }
                k += 1
            }
            let need = k < pictures.count ? max(pictures[k].at, start) : end
            if need >= end { buf = [] } else { buf.removeFirst(Int(need - start)); start = need }
        }

        private func isPicture(_ i: Int, _ size: Int) -> Bool {
            if prores { return ProResHead.isWhole(buf, i, size) }
            return buf.withUnsafeBytes { b in
                var p = i
                let end = i + size
                while p < end {
                    guard p + 4 <= end else { return false }
                    let to = p + 4 + Int(mb32(buf, p))
                    guard to > p + 4, to <= end else { return false }
                    var q = p + 4
                    while q + 3 <= to, let z = memchr(b.baseAddress! + q, 0, to - q) {
                        q = UnsafeRawPointer(z) - b.baseAddress! + 1
                        if q + 2 <= to, b[q] == 0, b[q + 1] == 0 { return false }
                    }
                    p = to
                }
                return true
            }
        }
    }

    /// Listens to plain (uncompressed) sound while it is copied, for a block that the disk lost or that was never written: zeros play as
    /// silence without any error, so nothing else notices it.  Recorded sound can be nothing but zeros, too (16-bit sound of an app in a
    /// quiet room: stretches of 10 KB, whole pieces).  What tells a lost block from that:
    ///  - it lies on the disk's block borders: its first silent moment begins at a multiple of 4 KB in the file (or less than a moment
    ///    behind one), its last one ends at one (or less than a moment before).  Recorded silence does so once in a million;
    ///  - it does not go on in the same track's piece before or behind (silence that reaches a piece's border does; a lost block that
    ///    does lies over the pictures in between as well, and is told through them);
    ///  - a piece that is silent from its first to its last moment counts when it begins on a block border and the pieces before and
    ///    behind it sound at the joint.
    /// Whole moments are compared, not bytes: the high byte of a quiet value is zero, and belongs to the sound.
    private struct SoundCheck {
        static let block = 4096
        private struct Piece { var at: UInt64; var size: Int; var track: Int; var time: Double }
        private var pieces: [Piece] = []
        /// of every track that is looked at: the bytes of one moment and the seconds one byte lasts; whether its last piece ended with
        /// zeros (nil: there was none yet); a stretch at the end of that piece, which counts if the next piece does not begin with zeros
        private var moment: [Int] = []
        private var perByte: [Double] = []
        private var endedBlank: [Bool?] = []
        private var waiting: [ClosedRange<Double>?] = []
        private var found: [ClosedRange<Double>] = []
        private var k = 0
        private var buf: [UInt8] = []
        private var start: UInt64 = 0                       // the place of buf[0]

        init(_ d: Draft) {
            for t in d.tracks {
                let x = d.index.tracks[t.track], s = t.samples, scale = Double(t.timescale ?? x.timescale)
                guard x.handler == "soun", ["lpcm", "sowt", "twos", "in24", "in32", "fl32", "fl64", "ipcm", "fpcm"].contains(x.codec),
                      s.sizes.isEmpty, s.frameBytes > 0, s.frameBytes <= 256, s.durations.count == 1, let step = s.durations.first?.value, step > 0, scale > 0 else { continue }
                let n = perByte.count
                moment.append(s.frameBytes); perByte.append(Double(step) / scale / Double(s.frameBytes)); endedBlank.append(nil); waiting.append(nil)
                s.eachChunk { c, first, bytes in
                    // (silence that the repair itself puts in lies behind the data, and is not copied from the recording)
                    guard bytes > 0, bytes <= 64 << 20, c.offset >= d.start, c.offset + bytes <= d.end else { return }
                    pieces.append(Piece(at: c.offset, size: Int(bytes), track: n, time: t.lead + (Double(first * step) - Double(t.mediaTime)) / scale))
                }
            }
            pieces.sort { $0.at < $1.at }
        }

        mutating func look(_ b: [UInt8], at p: UInt64) {
            guard k < pieces.count else { return }
            if buf.isEmpty { buf = b; start = p } else { buf += b }
            let end = start + UInt64(buf.count)
            while k < pieces.count, pieces[k].at + UInt64(pieces[k].size) <= end {
                if pieces[k].at >= start { hear(pieces[k], Int(pieces[k].at - start)) }
                k += 1
            }
            let need = k < pieces.count ? max(pieces[k].at, start) : end
            if need >= end { buf = [] } else { buf.removeFirst(Int(need - start)); start = need }
        }

        private mutating func hear(_ x: Piece, _ i: Int) {
            let per = perByte[x.track], one = moment[x.track], step = Self.block / 2, edge = min(64, x.size)
            var runs: [Range<Int>] = []
            var beginsBlank = true, endsBlank = true
            buf.withUnsafeBufferPointer { b in
                for j in 0 ..< edge where b[i + j] != 0 { beginsBlank = false; break }
                for j in x.size - edge ..< x.size where b[i + j] != 0 { endsBlank = false; break }
                var p = step - 1                            // every stretch of nearly a block's length holds one of these places
                while p < x.size {
                    if b[i + p] == 0 {
                        var from = p, to = p + 1
                        while from > 0, b[i + from - 1] == 0 { from -= 1 }
                        while to < x.size, b[i + to] == 0 { to += 1 }
                        let first = (from + one - 1) / one * one, last = to / one * one      // whole moments
                        if last - first >= Self.block - one { runs.append(first ..< last) }
                        while p + step < to { p += step }
                    }
                    p += step
                }
            }
            if let w = waiting[x.track], !beginsBlank { found.append(w) }
            waiting[x.track] = nil
            let block = UInt64(Self.block), near = UInt64(one)
            for r in runs {
                let atStart = r.lowerBound == 0, atEnd = r.upperBound == x.size
                let a = x.at + UInt64(r.lowerBound), e = x.at + UInt64(r.upperBound)
                let fromBorder = a % block < near, toBorder = (block - e % block) % block < near
                guard atStart ? endedBlank[x.track] == false && (!atEnd || fromBorder) : fromBorder, atEnd || toBorder else { continue }
                let place = x.time + Double(r.lowerBound) * per ... x.time + Double(r.upperBound) * per
                if atEnd { waiting[x.track] = place } else { found.append(place) }
            }
            endedBlank[x.track] = endsBlank
        }

        /// how many places there are, the seconds of all of them, and where the first one is
        var told: (Int, Double, Double?) {
            var places: [ClosedRange<Double>] = []          // (two tracks lie side by side: the same moment is one place)
            for r in found.sorted(by: { $0.lowerBound < $1.lowerBound }) {
                if let l = places.last, r.lowerBound <= l.upperBound + 0.001 { places[places.count - 1] = l.lowerBound ... max(l.upperBound, r.upperBound) }
                else { places.append(r) }
            }
            return (places.count, places.reduce(0) { $0 + $1.upperBound - $1.lowerBound }, places.first.map { max(0, $0.lowerBound) })
        }
    }

    /// What has to be written over the copy's start so that the box 'mdat' ends at `end`.  nil: there is no room for such a
    /// large number.
    static func newHead(_ p: DataPlace, end: UInt64) -> [(UInt64, [UInt8])]? {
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
        // (Finder dates a copy it has not finished 1984)
        let ended = atFirst.st_mtimespec.tv_sec > 978_307_200 ? Double(atFirst.st_mtimespec.tv_sec) : nil
        if let t = Self.time(inName: (brokenPath as NSString).lastPathComponent, ended: ended, lasting: report.seconds) { return UInt64(max(0, t + epoch)) }
        return ended.map { UInt64(max(0, Int64(Int(near: $0 - report.seconds)) + epoch)) } ?? 0
    }

    /// DJI_20250102030405_0002_D.MP4: the camera's clock when the recording started.  It may be set to another time zone than this Mac,
    /// or not know of summer time: the file's own date, the end of the recording, tells the full hours.
    static func time(inName name: String, ended: Double? = nil, lasting: Double = 0) -> Int64? {
        guard name.hasPrefix("DJI_") else { return nil }
        let d = name.dropFirst(4).prefix { $0.isASCII && $0.isNumber }
        guard d.count == 14 else { return nil }
        let df = DateFormatter()
        df.locale = Locale(identifier: "en_US_POSIX")
        df.calendar = Calendar(identifier: .gregorian)
        df.dateFormat = "yyyyMMddHHmmss"
        df.isLenient = false
        func time(_ zone: TimeZone) -> Double? { df.timeZone = zone; return df.date(from: String(d))?.timeIntervalSince1970 }
        guard let here = time(.current), here > 978_307_200 else { return nil }
        guard let ended, let wall = TimeZone(secondsFromGMT: 0).flatMap(time) else { return Int64(here) }
        // (it may have gone on for longer than what is left of it)
        let left = ended - lasting
        if (-60 ..< 3600).contains(left - here) { return Int64(here) }
        let hours = ((left - wall + 60) / 3600).rounded(.down)
        return Int64(abs(hours) <= 14 ? wall + hours * 3600 : here)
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

    /// all false: only looks whether there is one.  nil: there is none.  `place` nil: the start of the file is lost (places are counted
    /// from there all the same).
    static func find(_ f: MediaFile, _ place: DataPlace?, all: Bool, tick: (UInt64) throws -> Void = { _ in }) throws -> OwnIndex? {
        guard try place == nil || ClipHead.isFromApple(f) else { return nil }
        let start = place?.start ?? 0, stop = place?.end ?? f.size
        if let (first, head) = try ClipHead.firstProRes(f, from: start, within: place == nil ? 64 << 20 : 1 << 20) {
            return try walk(f, start, stop, first, head, all, tick)
        }

        let r = WindowReader(f, end: stop, window: 4 << 20)
        func next(_ name: String, _ from: UInt64, _ to: UInt64) throws -> (UInt64, [UInt8])? {
            var p = from
            while let at = try r.find(Array(name.utf8), p, to, each: tick) {
                if at >= start + 4, let b = try box(r, at: at - 4), at - 4 + UInt64(b.bytes) <= stop {
                    return (at - 4, try f.read(at - 4, b.bytes))
                }
                p = at + 1
            }
            return nil
        }
        // The first one comes after ten seconds, right behind what it names.  One that names other places is another recording's
        // that lies in this file: it does not count.  (Real recordings: no byte in between; ProRes, at a border: 14 KB at most.)
        var whole: (at: UInt64, bytes: [UInt8], index: MovieIndex)?
        var look = start
        while whole == nil, let (at, b) = try next("hoov", look, min(stop, start + 400 << 20)) {
            if let i = MovieIndex(b), inside(i, start, at), ends(i, at), likely(i) { whole = (at, b, i) } else { look = at + 8 }
        }
        guard let (at, b, one) = whole else { return nil }
        var index = one
        var end = at + UInt64(b.count), from = end
        var last = 0, read = 1.0
        var gaps: [RebuildReport.Gap] = []
        while all, let (at, b) = try next("moof", from, stop) {
            from = at + UInt64(b.count)
            // a damaged one costs only the seconds it stands for
            var more = index
            guard more.add(fragment: b, at: at), inside(more, start, at), likely(more, after: index), number(b) > last,
                  let first = begins(more, after: index, from: end, to: at) else { continue }
            // One comes every ten seconds (other apps may do it at other times, but always the same), and what it names starts right
            // behind the one before.  Otherwise some are missing in between; if their number does not go with the room, it may be another
            // recording that goes on here.
            let each = index.seconds / read, missing = Double(number(b) - last - 1) * each
            let room = index.seconds * Double(first - end) / Double(end - start)
            if missing > 0 || first - end > near {
                let fits = missing > 0 && missing < 2 * room + each && first - end > near
                // (a fragment says nothing about its pictures: one of another recording at fitting places would look the same)
                gaps.append(.init(at: index.seconds, lost: fits ? missing : room, unsure: true))
            }
            last = number(b)
            read += 1
            index = more
            end = from
        }
        return OwnIndex(index: index, walked: false, end: end, gaps: gaps)
    }

    private static func walk(_ f: MediaFile, _ start: UInt64, _ stop: UInt64, _ first: UInt64, _ head: ProResHead, _ all: Bool, _ tick: (UInt64) throws -> Void) throws -> OwnIndex? {
        let r = WindowReader(f, end: stop, window: 64 << 10)
        // (when the start is lost, the first picture that is left may lie at a higher border only by chance)
        let step = min(first & (~first &+ 1), start == 0 ? 16 << 10 : 1 << 20)
        guard step >= 4096 else { return nil }
        func up(_ p: UInt64) -> UInt64 { (p + step - 1) / step * step }
        var found: MovieIndex?
        var last = 0
        var end: UInt64 = 0
        var pos = first
        var since = first                                   // the last place that was understood
        while pos < stop, pos - since < 64 << 20 {
            try tick(pos)
            if let p = ProResHead(try r.bytes(pos, ProResHead.length), 0), p.fits(head) {
                pos = up(pos + UInt64(p.bytes))
                since = pos
            } else if let b = try box(r, at: pos), pos + UInt64(b.bytes) <= stop {
                if b.type == "hoov", found == nil {
                    guard let i = MovieIndex(try f.read(pos, b.bytes)), inside(i, start, pos), ends(i, pos), likely(i), names(i, first, head.bytes) else { return nil }
                    found = i
                    end = pos + UInt64(b.bytes)
                    if !all { break }
                } else if b.type == "moof", var i = found {
                    // (when one is missing, the borders tell more than the next one)
                    let m = try f.read(pos, b.bytes)
                    guard number(m) == last + 1, i.add(fragment: m, at: pos), inside(i, start, pos), likely(i, after: found),
                          let first = begins(i, after: found!, from: end, to: pos), first - end <= near else { break }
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

    /// What a fragment names starts right behind the one before, and ends right in front of itself.
    private static let near: UInt64 = 64 << 10

    /// Where the samples start that a fragment adds; nil: they do not lie between the one before it and itself.  (Places are counted from
    /// the start of the file: those of another recording that was written over this one point somewhere else.)
    private static func begins(_ i: MovieIndex, after old: MovieIndex, from: UInt64, to: UInt64) -> UInt64? {
        var first = UInt64.max, last: UInt64 = 0
        for (t, was) in zip(i.tracks, old.tracks) where t.samples.chunks.count > was.samples.chunks.count {
            for c in t.samples.chunks[was.samples.chunks.count...] { first = min(first, c.offset) }
            last = max(last, t.samples.place?.to ?? 0)
        }
        guard last > 0 else { return from }                 // it adds nothing
        return first >= from && last <= to && to - last <= near ? first : nil
    }

    /// Is the picture that lies at this place of the file in the index, with this length?  If the index names another picture there,
    /// or none, it is the index of another recording that goes on further back in this file - at the same places, so that everything
    /// else about it fits.
    private static func names(_ i: MovieIndex, _ at: UInt64, _ bytes: Int) -> Bool {
        guard let v = i.tracks.first(where: { $0.handler == "vide" })?.samples else { return false }
        var named = false
        v.eachChunk { c, first, n in
            guard !named, c.offset <= at, at < c.offset + n else { return }
            var p = c.offset
            for k in first ..< first + c.count where p <= at {
                let size = v.sizes.isEmpty ? v.frameBytes : Int(v.sizes[k])
                if p == at { named = size == bytes }
                p += UInt64(size)
            }
        }
        return named
    }

    /// does what the index names end right in front of the index itself?
    private static func ends(_ i: MovieIndex, _ at: UInt64) -> Bool {
        let last = i.tracks.reduce(UInt64(0)) { max($0, $1.samples.place?.to ?? 0) }
        return last > 0 && last <= at && at - last <= near
    }

    /// does everything the index names lie in this part of the file?
    private static func inside(_ i: MovieIndex, _ start: UInt64, _ end: UInt64) -> Bool {
        i.tracks.allSatisfy { $0.samples.place.map { $0.from >= start && $0.to <= end } ?? true }
    }
}
