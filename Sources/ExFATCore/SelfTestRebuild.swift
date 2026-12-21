import Foundation
import Darwin

extension SelfTest {
    /// The cameras untrunc cannot help: recordings like those of DJI and iPhones are made, cut or damaged, repaired with IndexRebuild,
    /// and compared piece by piece with what was there.
    func rebuildChecks(framecheck: String) throws -> [TestScene.Check] {
        let b = try RebuildBench(self, framecheck)
        try b.dji()
        try b.djiMixed()
        try b.djiReferences()
        try b.phones()
        try b.phonesDamaged()
        try b.files()
        return b.checks
    }
}

/// One folder with made recordings, broken copies of them and what was repaired.
private final class RebuildBench {
    typealias Mended = Swift.Result<RebuildReport, RebuildError>
    typealias Take = SampleRecording

    let test: SelfTest
    let framecheck: String
    let d: String
    let fm = FileManager.default
    private(set) var checks: [TestScene.Check] = []
    private var rnd = TestScene.RNG(s: 99)

    // pictures and sound
    let w = 960, h = 540
    /// this Mac can write H.265; if not, everything is tested with H.264 alone
    let modern: Bool
    let one: Take.Takes, other: Take.Takes, small: Take.Takes
    let sound: Take.Takes, sound2: Take.Takes

    /// six seconds of a DJI camera, and how much of it is left; "DJI_0002_D.MP4"
    let take: Take
    let cut: Int

    init(_ test: SelfTest, _ framecheck: String) throws {
        self.test = test
        self.framecheck = framecheck
        let d = try test.dir("4_修视频", "重建索引")
        self.d = d
        test.say(.video, "录几段像 DJI 和 iPhone 那样的视频")
        let first = try? Self.pictures(d, "画面_H265.mov", 6, 3, true, w, h)
        modern = first != nil
        one = try first ?? Self.pictures(d, "画面_H264.mov", 6, 3, false, w, h)
        other = try Self.pictures(d, "画面_2.mov", 5, 4, modern, w, h)
        small = try Self.pictures(d, "画面_小.mov", 5, 5, modern, 640, 360)
        func heard(_ name: String, _ seconds: Int, _ seed: UInt64) throws -> Take.Takes {
            let p = (d as NSString).appendingPathComponent(name)
            try SampleFiles.aac(p, seconds: seconds, seed: seed)
            return try Take.Takes(p, "soun")
        }
        sound = try heard("声音.m4a", 6, 6)
        sound2 = try heard("声音_2.m4a", 5, 7)
        take = try Take.dji(one, sound, width: w, height: h, rate: 30, seed: 11)
        cut = take.bytes.count * 7 / 10
    }

    // MARK: tools

    static func pictures(_ d: String, _ name: String, _ seconds: Int, _ seed: UInt64, _ hevc: Bool, _ w: Int, _ h: Int, inOrder: Bool = true) throws -> Take.Takes {
        let p = (d as NSString).appendingPathComponent(name)
        try SampleFiles.movie(p, mp4: false, seconds: seconds, seed: seed, codec: hevc ? .hevc : .h264, width: w, height: h, inOrder: inOrder)
        return try Take.Takes(p, "vide")
    }
    func proRes(_ name: String, _ seconds: Int, _ seed: UInt64, _ w: Int = 640, _ h: Int = 360) throws -> Take.Takes {
        try SampleFiles.movie(p(name), mp4: false, seconds: seconds, seed: seed, codec: .proRes422, width: w, height: h)
        return try Take.Takes(p(name), "vide")
    }

    func p(_ n: String) -> String { (d as NSString).appendingPathComponent(n) }
    func check(_ what: String, _ ok: Bool, _ detail: @autoclosure () -> String = "") { checks.append(TestScene.Check(what, ok, ok ? "" : detail())) }
    /// `bad`: what is wrong; nil: nothing
    func check(_ what: String, _ bad: String?) { check(what, bad == nil, bad ?? "") }
    func save(_ b: some Sequence<UInt8>, _ name: String) throws { try Data(b).write(to: URL(fileURLWithPath: p(name))) }
    func noise(_ b: inout [UInt8], _ r: Range<Int>) { b.replaceSubrange(r, with: rnd.bytes(r.count)) }
    func nothing(_ b: inout [UInt8], _ r: Range<Int>) { b.replaceSubrange(r, with: [UInt8](repeating: 0, count: r.count)) }

    func repair(_ broken: String, _ reference: String?, _ fixed: String, _ options: IndexRebuild.Options = .init(),
                progress: @escaping (IndexRebuild.Phase, Double) -> Void = { _, _ in }) -> Mended {
        do { return .success(try IndexRebuild(broken: p(broken), reference: reference.map(p), output: p(fixed), options: options, progress: progress).run()) }
        catch let e as RebuildError { return .failure(e) } catch { return .failure(RebuildError(.read, "\(error)")) }
    }
    func reason(_ r: Mended) -> RebuildError.Reason? { if case .failure(let e) = r { return e.reason }; return nil }
    func said(_ r: Mended) -> String { switch r { case .success(let x): return "\(x)"; case .failure(let e): return "\(e.reason)：\(e.message)" } }
    func index(_ fixed: String) -> MovieIndex? { (try? MediaFile(path: p(fixed))).flatMap { try? MovieIndex.of($0) } }

    /// repaired as it should be: the right way, nothing missing, every piece in its place
    func exact(_ r: Mended, _ way: RebuildReport.Method, _ take: Take, _ fixed: String, cut: Int, upTo: Int? = nil) -> String? {
        guard case .success(let x) = r, x.method == way, x.holes == 0, x.badSound == 0, x.badPictures == 0, x.others.isEmpty, !x.otherSound, x.soundOff == nil,
              upTo != nil || x.lostAtEnd == 0 else { return said(r) }
        return take.differs(p(fixed), cut: cut, upTo: upTo)
    }
    func clean(_ r: Mended, _ fixed: String) -> String? {
        guard case .success(let x) = r else { return said(r) }
        let (opened, errors, frames) = test.decoded(framecheck, p(fixed))
        return opened && errors == 0 && frames == x.pictures ? nil : "错误 \(errors)，\(frames) / \(x.pictures) 帧"
    }
    /// Only this recording's own pictures and sound are in it, and they are together from `behind` on.
    func own(_ r: Mended, _ take: Take, _ fixed: String, behind: Int = 0) -> String? {
        guard case .success(let x) = r else { return said(r) }
        guard let s = take.steps(p(fixed), behind: behind) else { return "后面没有画面：\(x)" }
        guard s.foreign == 0, s.pictures == x.pictures else { return "混进了 \(s.foreign) 份别的数据；\(x)" }
        // (a piece of a DJI camera's sound lasts 0.021 s: half of that is as close as it can be)
        guard let usual = s.usual, let worst = s.worst, usual < 0.016, worst < 0.05 else { return "声音和画面对不上：\(s)；\(x)" }
        return nil
    }
    /// how many pictures of a recording lie whole in this part of it
    func count(_ t: Take, _ to: Int, from: Int = 0) -> Int { t.pictures.filter { $0.lowerBound >= from && $0.upperBound <= to }.count }

    // MARK: - DJI

    func dji() throws {
        try save(take.bytes.prefix(cut), "DJI_0002_D.MP4")
        try save(try Take.dji(other, sound2, width: w, height: h, rate: 30, camera: .init(clock: 12_000_000), seed: 12).bytes, "DJI_0004_D.MP4")
        try save(try Take.dji(small, sound2, width: 640, height: 360, rate: 30, seed: 13).bytes, "DJI_0003_D.MP4")
        // (next to it lies one that has no sound)
        try save(try Take.dji(other, nil, width: w, height: h, rate: 30, seed: 18).bytes, "DJI_0001_D.MP4")
        let sha = test.fileSHA(p("DJI_0002_D.MP4"))
        let look = try ClipLook.of(p("DJI_0002_D.MP4"))
        check("DJI：认得出相机、画面大小和帧率", look.head?.kind == .dji && look.head?.camera == "DJI Test Cam 4" && look.head?.width == w && look.head?.height == h
              && look.head?.rate == 30 && look.head?.hevc == modern && !look.spareIndex, "\(look)")
        let found = look.head.flatMap { ClipLook.reference(for: p("DJI_0002_D.MP4"), $0) }
        check("DJI：在旁边找到设置一样、也有声音的参照视频", found == p("DJI_0004_D.MP4"), found ?? "没找到")
        test.say(.video, "修 DJI 的")
        check("DJI：没有参照视频时说要一段", reason(repair("DJI_0002_D.MP4", nil, "不该有1.mp4")) == .reference)
        check("DJI：参照视频设置不一样时说出来", reason(repair("DJI_0002_D.MP4", "DJI_0003_D.MP4", "不该有2.mp4")) == .settings)
        var r = repair("DJI_0002_D.MP4", "DJI_0004_D.MP4", "DJI_修好的.mp4")
        check("DJI：断点前的画面、声音和记录都在，位置分毫不差", exact(r, .groups, take, "DJI_修好的.mp4", cut: cut))
        check("DJI：修好的逐帧检查没有错误", clean(r, "DJI_修好的.mp4"))
        check("DJI：坏视频本身没有被改动", sha != nil && sha == test.fileSHA(p("DJI_0002_D.MP4")))
        if modern {
            let old = try Take.dji(try Self.pictures(d, "画面_H264.mov", 5, 8, false, w, h), sound, width: w, height: h, rate: 30, seed: 14)
            let at = old.bytes.count * 6 / 10
            try save(old.bytes.prefix(at), "DJI_0012_D.MP4")
            try save(try Take.dji(try Self.pictures(d, "画面_H264_2.mov", 5, 9, false, w, h), sound2, width: w, height: h, rate: 30, seed: 15).bytes, "DJI_0011_D.MP4")
            r = repair("DJI_0012_D.MP4", "DJI_0011_D.MP4", "DJI_H264_修好的.mp4")
            check("DJI：H.264 的也修得好", exact(r, .groups, old, "DJI_H264_修好的.mp4", cut: at) ?? clean(r, "DJI_H264_修好的.mp4"))
        }

        // ---- damaged places
        var torn = Array(take.bytes.prefix(cut))
        let hole = cut * 4 / 10
        noise(&torn, hole ..< hole + 300_000)
        try save(torn, "DJI_0022_D.MP4")
        r = repair("DJI_0022_D.MP4", "DJI_0004_D.MP4", "DJI_中间坏了_修好的.mp4")
        if case .success(let x) = r, let s = take.steps(p("DJI_中间坏了_修好的.mp4"), behind: hole + 300_000) {
            check("DJI：中间被盖掉一段，后面的照样找回来", x.holes == 1 && s.pictures == x.pictures && s.foreign == 0 && s.pictures + 45 > count(take, cut), "\(x)，\(s)")
            check("DJI：坏的那段之后，声音和画面对得上", own(r, take, "DJI_中间坏了_修好的.mp4", behind: hole + 300_000))
            // (30 pictures a second; the numbers of those before and behind the hole are known)
            let before = take.pictures.filter { $0.lowerBound < hole }.count, gone = count(take, cut) - x.pictures
            check("DJI：说得出坏的是哪一段、有多长", x.gaps.count == 1 && abs(x.gaps[0].at - Double(before) / 30) < 0.1 && abs(x.gaps[0].lost - Double(gone) / 30) < 0.1,
                  "\(x.gaps)，前面有 \(before) 帧，少了 \(gone) 帧")
        } else { check("DJI：中间被盖掉一段，后面的照样找回来", false, said(r)) }
        // an action camera writes the sound a second ahead: some of what lies in front of the hole belongs to the lost pictures, too
        let ahead = try Take.dji(one, sound, width: w, height: h, rate: 30, camera: .init(late: -1), seed: 19)
        torn = Array(ahead.bytes.prefix(cut))
        noise(&torn, hole ..< hole + 300_000)
        try save(torn, "DJI_0092_D.MP4")
        try save(try Take.dji(other, sound2, width: w, height: h, rate: 30, camera: .init(late: -1), seed: 20).bytes, "DJI_0091_D.MP4")
        r = repair("DJI_0092_D.MP4", "DJI_0091_D.MP4", "DJI_声音在前_修好的.mp4")
        check("DJI：声音写在画面前面的机型，坏的那段前后也对得上", own(r, ahead, "DJI_声音在前_修好的.mp4", behind: hole + 300_000) ?? clean(r, "DJI_声音在前_修好的.mp4"))
        // a hole that reaches behind the last picture that can be shown without the ones before: there the new file ends
        let all = take.pictures, keys = (take.tables[0].keys ?? []).map { Int($0) }
        if keys.count > 3, all.count > keys[3] + 20 {
            torn = Array(take.bytes.prefix(all[keys[3] + 20].lowerBound))
            noise(&torn, all[20].lowerBound ..< all[keys[3] + 2].lowerBound)
            try save(torn, "DJI_0052_D.MP4")
            r = repair("DJI_0052_D.MP4", "DJI_0004_D.MP4", "DJI_坏了一大段_修好的.mp4")
            var bad = clean(r, "DJI_坏了一大段_修好的.mp4")
            if case .success(let x) = r, x.pictures < 19 || x.pictures > 20 || x.holes > 0 || x.lostAtEnd < 1 { bad = "\(x)" }
            check("DJI：坏了一大段，后面又没有完整画面，就停在坏之前", bad)
        } else { check("DJI：坏了一大段，后面又没有完整画面，就停在坏之前", false, "样片的关键画面太少：\(keys)") }
        // the start is gone: in one copy what the camera says about itself, in the other the first bytes of the file, too
        for (from, name, what) in [(512, "DJI_0032_D", "开头被盖掉"), (0, "DJI_0042_D", "连文件头都没了")] {
            torn = Array(take.bytes.prefix(cut))
            noise(&torn, from ..< 40_000)
            try save(torn, name + ".MP4")
            let blind = try ClipLook.of(p(name + ".MP4"))
            check("DJI：\(what)，看不出是什么相机，也能试出这个办法行", !blind.rebuilds && IndexRebuild.canTry(p(name + ".MP4"), with: p("DJI_0004_D.MP4")), "\(blind)")
            r = repair(name + ".MP4", "DJI_0004_D.MP4", name + "_修好的.mp4")
            var bad = clean(r, name + "_修好的.mp4")
            if from > 0 { bad = bad ?? own(r, take, name + "_修好的.mp4") }
            if case .success(let x) = r {
                // (with a new head everything lies somewhere else)
                if from == 0, take.pictures(in: p(name + "_修好的.mp4")) != x.pictures { bad = "混进了别的数据；\(x)" }
                let gone = count(take, cut) - x.pictures
                if gone > 45 || abs(x.lostAtStart - Double(gone) / 30) > 0.1 { bad = "少了 \(gone) 帧；\(x)" }
            }
            check("DJI：\(what)，从下一个能看的地方修起", bad)
        }
        // a wiped part inside one picture: its length is right, so it is in the new file - and has to be told
        let k = 40, middle = (all[k].lowerBound + all[k].upperBound) / 2
        torn = Array(take.bytes.prefix(cut))
        nothing(&torn, middle ..< middle + 1000)
        try save(torn, "DJI_0072_D.MP4")
        r = repair("DJI_0072_D.MP4", "DJI_0004_D.MP4", "DJI_一帧坏了_修好的.mp4")
        if case .success(let x) = r { check("DJI：一帧画面里有一小块是空的，数得出来", x.badPictures == 1 && abs((x.badAt ?? -1) - Double(k) / 30) < 0.02 && x.holes == 0, "\(x)") }
        else { check("DJI：一帧画面里有一小块是空的，数得出来", false, said(r)) }
        // from some place on the file is empty
        let full = cut * 6 / 10
        try save(take.bytes.prefix(full) + [UInt8](repeating: 0, count: 3_000_000), "DJI_0082_D.MP4")
        r = repair("DJI_0082_D.MP4", "DJI_0004_D.MP4", "DJI_后面是空的_修好的.mp4")
        var bad = own(r, take, "DJI_后面是空的_修好的.mp4")
        if case .success(let x) = r, !x.blankAtEnd || x.blank < 2 || x.lostAtEnd < x.blank || x.pictures < count(take, full) - 1 { bad = "\(x)" }
        check("DJI：文件后面一大截是空的，算作没修出来，也说得出有多长", bad)
    }

    /// What the damage of exFAT looks like most often: somewhere the file goes on with another recording of the same camera.
    func djiMixed() throws {
        test.say(.video, "修混进了另一段录像的")
        let next = try Take.dji(other, sound2, width: w, height: h, rate: 30, camera: .init(clock: 905_000_000), seed: 16)
        // (1) to the end
        let joint = take.bytes.count * 4 / 10
        try save(take.bytes[..<joint] + next.bytes[joint...], "DJI_0102_D.MP4")
        var r = repair("DJI_0102_D.MP4", "DJI_0004_D.MP4", "DJI_接着另一段_修好的.mp4")
        var bad = own(r, take, "DJI_接着另一段_修好的.mp4") ?? clean(r, "DJI_接着另一段_修好的.mp4")
        var there: UInt64?
        if case .success(let x) = r {
            there = x.others.first?.at
            if x.others.count != 1 || x.pictures < count(take, joint) - 1 || x.lostAtEnd < 1 || x.holes > 0 { bad = "\(x)" }
        }
        check("DJI：后面接着另一段录像，只留自己的，别的算没修出来", bad)
        // ... and the other one can be had, too
        var piece = IndexRebuild.Options()
        piece.piece = true
        piece.start = there ?? 0
        r = repair("DJI_0102_D.MP4", "DJI_0004_D.MP4", "DJI_另一段_取出来的.mp4", piece)
        let got = next.pictures(in: p("DJI_另一段_取出来的.mp4"))
        check("DJI：从说出来的位置，能把另一段单独取出来", there == nil ? "没有说位置" : got == nil || got! + 32 < count(next, next.bytes.count, from: joint) ? "\(got ?? -1) 帧；\(said(r))" : clean(r, "DJI_另一段_取出来的.mp4"))
        // (2) in the middle
        let back = joint + take.bytes.count / 6, end = take.bytes.count * 19 / 20
        try save(take.bytes[..<joint] + next.bytes[joint ..< back] + take.bytes[back ..< end], "DJI_0112_D.MP4")
        r = repair("DJI_0112_D.MP4", "DJI_0004_D.MP4", "DJI_中间是另一段_修好的.mp4")
        bad = own(r, take, "DJI_中间是另一段_修好的.mp4", behind: back) ?? clean(r, "DJI_中间是另一段_修好的.mp4")
        if case .success(let x) = r {
            let gone = count(take, end) - x.pictures
            if x.others.count != 1 || x.gaps.count != 1 || x.gaps[0].unsure || abs(x.gaps[0].lost - Double(gone) / 30) > 0.05 || gone > 80 { bad = "少了 \(gone) 帧；\(x)" }
        }
        check("DJI：中间混进另一段录像，接回自己的画面，缺多少按相机时钟算", bad)
        // (3) it starts with another one: then that is the recording, as far as the file can tell
        try save(next.bytes[..<joint] + take.bytes[joint ..< end], "DJI_0122_D.MP4")
        r = repair("DJI_0122_D.MP4", "DJI_0004_D.MP4", "DJI_开头是另一段_修好的.mp4")
        bad = own(r, next, "DJI_开头是另一段_修好的.mp4")
        if case .success(let x) = r, x.others.count != 1 || x.lostAtEnd < 1 { bad = "\(x)" }
        check("DJI：一个文件里有两段，修出从头开始的那一段，另一段也说出来", bad)
        // ... unless the very first note is still its own
        try save(take.bytes[..<1000] + next.bytes[1000 ..< joint] + take.bytes[joint ..< end], "DJI_0142_D.MP4")
        r = repair("DJI_0142_D.MP4", "DJI_0004_D.MP4", "DJI_开头被另一段盖掉_修好的.mp4")
        bad = own(r, take, "DJI_开头被另一段盖掉_修好的.mp4")
        if case .success(let x) = r, x.others.count != 1 || abs(x.lostAtStart - Double(take.pictures.filter { $0.upperBound <= end }.count - x.pictures) / 30) > 0.05 { bad = "\(x)" }
        check("DJI：开头被另一段盖掉，只剩第一条记录，也认得出哪段才是它自己的", bad)
        // (4) the camera itself left out some of the sound
        let slow = try Take.dji(one, sound, width: w, height: h, rate: 30, camera: .init(missed: (60, 12)), seed: 17)
        let whole = slow.bytes.count - 60_000
        try save(slow.bytes.prefix(whole), "DJI_0132_D.MP4")
        r = repair("DJI_0132_D.MP4", "DJI_0004_D.MP4", "DJI_相机漏录声音_修好的.mp4")
        bad = own(r, slow, "DJI_相机漏录声音_修好的.mp4")
        if case .success(let x) = r, x.badSound != 1 || x.holes > 0 || x.pictures < count(slow, whole) - 1 { bad = "\(x)" }
        check("DJI：相机自己漏录了一小段声音，后面的照样对得上，也说出来", bad)
    }

    /// Which intact recordings may serve as the reference.
    func djiReferences() throws {
        test.say(.video, "换几种参照视频")
        let few = other.first(45)
        var wrong: [String] = []
        func refuse(_ what: String, _ broken: String, _ t: Take) throws {
            try save(t.bytes, "DJI_参照_\(what).MP4")
            let r = repair(broken, "DJI_参照_\(what).MP4", "不该有_\(what).mp4")
            if reason(r) != .settings { wrong.append("\(what)：\(said(r))") }
        }
        try refuse("25帧", "DJI_0002_D.MP4", Take.dji(few, sound2, width: w, height: h, rate: 25, seed: 41))
        try refuse("别的机型", "DJI_0002_D.MP4", Take.dji(few, sound2, width: w, height: h, rate: 30, camera: .init(model: "dvtm_other.proto"), seed: 42))
        let old = modern ? try Take.Takes(p("画面_H264_2.mov"), "vide").first(45) : few
        if modern { try refuse("别的编码", "DJI_0002_D.MP4", Take.dji(old, sound2, width: w, height: h, rate: 30, seed: 43)) }
        // H.264: how many bits a colour has stands only in the index
        try refuse("H.264的10位", modern ? "DJI_0012_D.MP4" : "DJI_0002_D.MP4", Take.dji(old, sound2, width: w, height: h, rate: 30, camera: .init(bits: 10), seed: 44))
        check("DJI：帧率、编码、机型、H.264 的色彩位数不一样的参照，一律不用", wrong.isEmpty, wrong.joined(separator: "；"))
        try save(try Take.dji(few, sound2, width: w, height: h, rate: 30, camera: .init(edited: true), seed: 40).bytes, "DJI_参照_剪过.MP4")
        check("DJI：剪过的参照，顺序不是相机录的样子，不用", reason(repair("DJI_0002_D.MP4", "DJI_参照_剪过.MP4", "不该有_剪过.mp4")) == .reference)
        if modern {
            try save(try Take.dji(few, sound2, width: w, height: h, rate: 30, camera: .init(bits: 10), seed: 45).bytes, "DJI_参照_10位.MP4")
            let r = repair("DJI_0002_D.MP4", "DJI_参照_10位.MP4", "DJI_照10位修的.mp4")
            check("DJI：H.265 的参照位数不一样，照样修得好", exact(r, .groups, take, "DJI_照10位修的.mp4", cut: cut) ?? clean(r, "DJI_照10位修的.mp4"))
        }

        // the reference has no sound
        try save(try Take.dji(few, nil, width: w, height: h, rate: 30, seed: 46).bytes, "DJI_参照_没声音.MP4")
        var r = repair("DJI_0002_D.MP4", "DJI_参照_没声音.MP4", "DJI_没修声音的.mp4")
        var bad = clean(r, "DJI_没修声音的.mp4")
        if case .success(let x) = r, !x.otherSound || x.sound != nil || x.holes > 0 || x.lostAtEnd > 0 || x.pictures < count(take, cut) - 1 { bad = "\(x)" }
        check("DJI：参照视频没有声音，画面照样修齐，也说出声音没修", bad)
        let mute = try Take.dji(one, nil, width: w, height: h, rate: 30, seed: 47), to = mute.bytes.count * 8 / 10
        try save(mute.bytes.prefix(to), "DJI_0202_D.MP4")
        r = repair("DJI_0202_D.MP4", "DJI_参照_没声音.MP4", "DJI_本来没声音_修好的.mp4")
        check("DJI：本来就没有声音的，修好了也不提声音", exact(r, .groups, mute, "DJI_本来没声音_修好的.mp4", cut: to))

        // how the camera was held is this recording's own matter
        wrong = []
        for (k, (model, mine, its)) in [("dvtm_PP-101.proto", (5, 270), (0, 0)), ("dvtm_PP-101.proto", (0, 0), (1, 180)), ("dvtm_ac103.proto", (3, 180), (1, 0))].enumerated() {
            let t = try Take.dji(few, sound2, width: w, height: h, rate: 30, camera: .init(model: model, held: mine), seed: 48), out = "DJI_方向\(k + 1)_修好的.mp4"
            try save(t.bytes.prefix(t.bytes.count * 8 / 10), "DJI_0212_D.MP4")
            try save(try Take.dji(few, sound2, width: w, height: h, rate: 30, camera: .init(model: model, held: its), seed: 49).bytes, "DJI_0211_D.MP4")
            r = repair("DJI_0212_D.MP4", "DJI_0211_D.MP4", out)
            func turned(_ i: MovieIndex?) -> [UInt8]? { i?.boxes.first { $0.type == "trak" }?["tkhd"]?.body }
            var want = index(out)
            want?.turn(0, mine.1)
            if turned(index(out)) == nil || turned(index(out)) != turned(want) { wrong.append("\(model) \(mine.1)°：\(said(r))") }
        }
        check("DJI：参照拿着的方向不一样，修出来还是自己的方向", wrong.isEmpty, wrong.joined(separator: "；"))
    }

    // MARK: - iPhone

    func phones() throws {
        test.say(.video, "修 iPhone 的")
        let pro = try proRes("画面_ProRes.mov", 5, 20), pro2 = try proRes("画面_ProRes_2.mov", 4, 21)
        // (1) with a spare index after 1.5 and 3 seconds, cut after four: what comes behind the last one is found, too
        let spared = try Take.phoneProRes(pro, own: false, spares: [45, 90], silentAt: 6, seed: 31)
        let at = spared.spares[1] + (spared.bytes.count - spared.spares[1]) / 2
        try save(spared.bytes.prefix(at), "IMG_0002.MOV")
        let phone = try ClipLook.of(p("IMG_0002.MOV"))
        check("iPhone ProRes：认得出，也看得到里面的备用索引", phone.head?.kind == .prores && phone.head?.width == 640 && phone.spareIndex, "\(phone)")
        var r = repair("IMG_0002.MOV", nil, "IMG_0002_修好的.mov")
        check("iPhone ProRes：照备用索引修，后面没写进索引的也找回来", exact(r, .own, spared, "IMG_0002_修好的.mov", cut: at) ?? clean(r, "IMG_0002_修好的.mov"))
        // (2) cut before the first one
        let plain = try Take.phoneProRes(pro, own: true, spares: [], silentAt: 3, seed: 32), end = plain.bytes.count * 6 / 10
        try save(plain.bytes.prefix(end), "IMG_0012.MOV")
        try save(try Take.phoneProRes(pro2, own: true, spares: [], seed: 33).bytes, "IMG_0011.MOV")
        check("iPhone ProRes：没有备用索引时说要参照视频", reason(repair("IMG_0012.MOV", nil, "不该有3.mov")) == .reference)
        r = repair("IMG_0012.MOV", "IMG_0011.MOV", "IMG_0012_修好的.mov")
        check("iPhone ProRes：照参照视频修，断点前的画面和声音都在", exact(r, .borders, plain, "IMG_0012_修好的.mov", cut: end) ?? clean(r, "IMG_0012_修好的.mov"))
        check("别的相机的参照视频：不拿来乱修", reason(repair("IMG_0012.MOV", "DJI_0004_D.MP4", "不该有4.mov")) != nil
              && !IndexRebuild.canTry(p("DJI_0032_D.MP4"), with: p("IMG_0011.MOV")))

        // ---- damaged places in one without a spare index
        let pictures = plain.pictures.map(\.lowerBound), sounds = plain.tables[1].chunks.map { Int($0.offset) }, long = pictures[135]
        func hurt(_ what: String, _ name: String, _ hole: Range<Int>, behind: Int, _ fits: (RebuildReport) -> Bool) throws {
            var torn = Array(plain.bytes.prefix(long))
            noise(&torn, hole)
            try save(torn, name + ".MOV")
            r = repair(name + ".MOV", "IMG_0011.MOV", name + "_修好的.mov")
            var bad = own(r, plain, name + "_修好的.mov", behind: behind) ?? clean(r, name + "_修好的.mov")
            if case .success(let x) = r, !fits(x) { bad = "\(x)" }
            check("iPhone ProRes：" + what, bad)
        }
        try hurt("中间坏了几帧，说得出来，后面的声音照样对得上", "IMG_0112", pictures[65] ..< pictures[69] + 500, behind: pictures[70]) {
            $0.pictures == 130 && $0.gaps.count == 1 && abs($0.gaps[0].at - 65.0 / 30) < 0.05 && abs($0.gaps[0].lost - 5.0 / 30) < 0.15
        }
        let gone = pictures.filter { $0 > sounds[4] }[1]
        try hurt("连声音一起坏了，补上一样长的安静，后面的照样对得上", "IMG_0122", sounds[4] - 3000 ..< gone + 500, behind: gone + 500) {
            $0.badSound == 1 && $0.gaps.count == 1 && $0.pictures >= 131
        }
        try hurt("开头坏了，从下一帧好的修起，声音照样对得上", "IMG_0132", 2000 ..< pictures[9] + 500, behind: 0) {
            $0.pictures == 125 && $0.holes == 0 && abs($0.lostAtStart - 10.0 / 30) < 0.15
        }

        // ---- references
        let other = try Take.phoneProRes(pro2, own: false, spares: [], seed: 51)
        try save(other.bytes, "IMG_参照_别的声音.MOV")
        r = repair("IMG_0012.MOV", "IMG_参照_别的声音.MOV", "IMG_没修声音的.mov")
        var bad = clean(r, "IMG_没修声音的.mov")
        if case .success(let x) = r, !x.otherSound || x.sound != nil || x.holes > 0 || x.pictures < count(plain, end) - 1 { bad = "\(x)" }
        check("iPhone ProRes：参照视频的声音格式不一样，只修画面，不拿噪音充数", bad)
        var wrong: [String] = []
        for (what, t) in [("别的大小", try proRes("画面_ProRes_小.mov", 1, 22, 480, 270)), ("别的颜色", pro2.saying(colours: [9, 18, 9]))] {
            try save(try Take.phoneProRes(t, own: true, spares: [], seed: 52).bytes, "IMG_参照_\(what).MOV")
            r = repair("IMG_0012.MOV", "IMG_参照_\(what).MOV", "不该有_\(what).mov")
            if reason(r) != .settings { wrong.append("\(what)：\(said(r))") }
        }
        check("iPhone ProRes：画面大小、颜色设置不一样的参照，一律不用", wrong.isEmpty, wrong.joined(separator: "；"))
        // every picture says how fast they follow each other
        let film = try Take.phoneProRes(pro.saying(rate: 2, lasting: pro.samples[0].lasting * 30 / 24), own: true, spares: [], seed: 53), half = film.bytes.count / 2
        try save(film.bytes.prefix(half), "IMG_0212.MOV")
        try save(try Take.phoneProRes(pro2.saying(rate: 5), own: true, spares: [], seed: 54).bytes, "IMG_0211.MOV")
        r = repair("IMG_0212.MOV", "IMG_0211.MOV", "IMG_0212_修好的.mov")
        bad = exact(r, .borders, film, "IMG_0212_修好的.mov", cut: half)
        if case .success(let x) = r, abs(x.rate - 24) > 0.01 { bad = "\(x)" }
        check("iPhone ProRes：参照是 30 帧，自己是 24 帧，修出来还是 24 帧", bad)
        // the recording app paused: the picture stands still, and the sound goes on
        let held = try Take.phoneProRes(pro, own: false, spares: [], still: (80, 45), seed: 55), stop = held.bytes.count * 9 / 10
        try save(held.bytes.prefix(stop), "IMG_0222.MOV")
        r = repair("IMG_0222.MOV", "IMG_参照_别的声音.MOV", "IMG_0222_修好的.mov")
        bad = own(r, held, "IMG_0222_修好的.mov")
        if case .success(let x) = r, x.stills.count != 1 || abs(x.stills[0].seconds - 1.5) > 0.05 || x.badSound > 0 || x.holes > 0 { bad = "\(x)" }
        check("iPhone ProRes：画面停住一秒半、声音还在走的，修出来一样停住", bad)
    }

    /// Recordings with a spare index that is not the whole truth.
    func phonesDamaged() throws {
        // the usual video of a phone: pictures stored in another order than they are shown
        let shots = try Self.pictures(d, "画面_手机.mov", 5, 22, modern, w, h, inOrder: false)
        let usual = try Take.phone(shots, sound, spares: [45, 90], seed: 34)
        let last = usual.spares[1] + (usual.bytes.count - usual.spares[1]) / 2
        try save(usual.bytes.prefix(last), "IMG_0022.MOV")
        var r = repair("IMG_0022.MOV", nil, "IMG_0022_修好的.mov")
        check("iPhone 普通视频：照备用索引修，一帧不差", exact(r, .own, usual, "IMG_0022_修好的.mov", cut: last, upTo: usual.spares[1]) ?? clean(r, "IMG_0022_修好的.mov"))
        let behind = count(usual, last, from: usual.spares[1])
        if case .success(let x) = r {
            check("iPhone 普通视频：最后一份备用索引后面少了多久，说得出来", abs(x.lostAtEnd - Double(behind) / 30) < 0.3 && x.lostAtEnd > 0 && x.holes == 0, "后面有 \(behind) 帧；\(x)")
        } else { check("iPhone 普通视频：最后一份备用索引后面少了多久，说得出来", false, said(r)) }
        // the third of four parts of the spare index is damaged: only what it stands for is lost
        let parts = try Take.phone(shots, sound, spares: [30, 60, 90, 120], seed: 35)
        var torn = Array(parts.bytes.prefix(parts.spares[3]))
        noise(&torn, parts.spares[2] - 400 ..< parts.spares[2] - 200)
        try save(torn, "IMG_0032.MOV")
        r = repair("IMG_0032.MOV", nil, "IMG_0032_修好的.mov")
        if case .success(let x) = r {
            check("iPhone 普通视频：备用索引坏了一份，只少那一份管的画面", x.method == .own && x.pictures == 90 && x.gaps.count == 1 && abs(x.gaps[0].at - 2) < 0.1
                  && abs(x.gaps[0].lost - 1) < 0.2, "\(x)")
        } else { check("iPhone 普通视频：备用索引坏了一份，只少那一份管的画面", false, said(r)) }
        // behind its second part another recording goes on, with parts of its own spare index that have the next numbers
        let alien = try Take.phone(try Self.pictures(d, "画面_手机_2.mov", 5, 23, modern, w, h, inOrder: false), sound2, spares: [35, 70, 105], seed: 36)
        try save(parts.bytes[..<parts.spares[1]] + alien.bytes[alien.spares[0] ..< alien.spares[2]], "IMG_0042.MOV")
        r = repair("IMG_0042.MOV", nil, "IMG_0042_修好的.mov")
        var bad = own(r, parts, "IMG_0042_修好的.mov") ?? clean(r, "IMG_0042_修好的.mov")
        if case .success(let x) = r, x.pictures != 60 || x.lostAtEnd < 1.5 { bad = "\(x)" }
        check("iPhone：后面接着另一段录像，它的备用索引不算数", bad)
        // one cluster inside a picture is wiped: the index still names it
        torn = Array(usual.bytes.prefix(last))
        let one = usual.pictures[50], middle = (one.lowerBound + one.upperBound) / 2
        nothing(&torn, middle ..< middle + 600)
        try save(torn, "IMG_0052.MOV")
        r = repair("IMG_0052.MOV", nil, "IMG_0052_修好的.mov")
        if case .success(let x) = r { check("iPhone：备用索引说有、其实被清空了一块的画面，数得出来", x.badPictures == 1 && x.pictures == 90, "\(x)") }
        else { check("iPhone：备用索引说有、其实被清空了一块的画面，数得出来", false, said(r)) }
        // the start is gone, and the spare index is there
        torn = Array(usual.bytes.prefix(last))
        noise(&torn, 0 ..< 3000)
        try save(torn, "IMG_0062.MOV")
        r = repair("IMG_0062.MOV", nil, "IMG_0062_修好的.mov")
        if case .success(let x) = r {
            let opens = test.decoded(framecheck, p("IMG_0062_修好的.mov"))
            check("iPhone：连文件头都没了，备用索引还在，照样修，坏的那帧也说出来", x.method == .own && x.pictures == 90 && x.badPictures == 1 && opens.opened && opens.frames >= 60, "\(opens)；\(x)")
        } else { check("iPhone：连文件头都没了，备用索引还在，照样修，坏的那帧也说出来", false, said(r)) }
        // everything behind the last part is empty
        try save(usual.bytes.prefix(last) + [UInt8](repeating: 0, count: 3_000_000), "IMG_0072.MOV")
        r = repair("IMG_0072.MOV", nil, "IMG_0072_修好的.mov")
        if case .success(let x) = r { check("iPhone：文件后面一大截是空的，算作没修出来", x.blankAtEnd && x.blank > 3 && x.lostAtEnd > x.blank && x.pictures == 90, "\(x)") }
        else { check("iPhone：文件后面一大截是空的，算作没修出来", false, said(r)) }
    }

    // MARK: - the new file

    func files() throws {
        // when it was recorded
        let name = "DJI_20250102030405_0002_D.MP4"
        try save(take.bytes.prefix(cut), name)
        var c = DateComponents()
        (c.year, c.month, c.day, c.hour, c.minute, c.second) = (2025, 1, 2, 3, 4, 5)
        let then = Calendar(identifier: .gregorian).date(from: c)!
        try fm.setAttributes([.modificationDate: then.addingTimeInterval(Double(count(take, cut)) / 30 + 1)], ofItemAtPath: p(name))
        var r = repair(name, "DJI_0004_D.MP4", "DJI_日期.mp4")
        let mvhd = index("DJI_日期.mp4")?.boxes.first { $0.type == "mvhd" }?.body ?? []
        let says = mvhd.count >= 12 ? Int64(mvhd[0] == 1 ? mb64(mvhd, 4) : UInt64(mb32(mvhd, 4))) - 2_082_844_800 : 0
        // (the camera's clock is set to another zone, three hours from here)
        let wall = IndexRebuild.time(inName: name, ended: then.timeIntervalSince1970 + 3 * 3600 + 4, lasting: 4)
        check("修好的视频还记得是什么时候拍的", says == Int64(then.timeIntervalSince1970) && wall == Int64(then.timeIntervalSince1970) + 3 * 3600,
              "\(says)，\(wall ?? 0)，该是 \(Int64(then.timeIntervalSince1970))；\(said(r))")

        // nothing that is there is overwritten: neither what was there before, nor what comes while it is working
        let mine = Data("别人的文件".utf8), early = URL(fileURLWithPath: p("早就有的.mp4")), late = URL(fileURLWithPath: p("刚刚有的.mp4"))
        try mine.write(to: early)
        func refused(_ r: Mended, _ u: URL) -> Bool { if case .failure(let e) = r { return e.reason == .write && e.code == EEXIST && (try? Data(contentsOf: u)) == mine }; return false }
        r = repair("DJI_0002_D.MP4", "DJI_0004_D.MP4", "早就有的.mp4")
        let r2 = repair("DJI_0002_D.MP4", "DJI_0004_D.MP4", "刚刚有的.mp4") { _, _ in if !FileManager.default.fileExists(atPath: late.path) { try? mine.write(to: late) } }
        check("已经有同名的文件：不覆盖，也不删", refused(r, early) && refused(r2, late), "\(said(r))；\(said(r2))")

        // the broken video is still changed by another program while it is repaired
        var bad: [String] = []
        for shorter in [false, true] {
            let name = shorter ? "DJI_0312_D.MP4" : "DJI_0302_D.MP4", all = cut
            try save(take.bytes.prefix(cut), name)
            var done = false
            r = repair(name, "DJI_0004_D.MP4", "不该有_变了.mp4") { [path = p(name)] _, _ in
                guard !done, let h = FileHandle(forWritingAtPath: path) else { return }
                done = true
                if shorter { try? h.truncate(atOffset: UInt64(all / 2)) } else { h.seekToEndOfFile(); h.write(Data(count: 1000)) }
                try? h.close()
            }
            if !done || reason(r) != .read { bad.append(said(r)) }
        }
        check("修的时候坏视频还在变：停下来说清楚", bad.isEmpty, bad.joined(separator: "；"))

        // more than 4 GB: the length of the data, and the places of everything, need more room
        let far: UInt64 = 5 << 30
        bad = []
        for name in ["IMG_0012.MOV", "DJI_0002_D.MP4"] {
            let f = try MediaFile(path: p(name))
            guard let place = try DataPlace(f), let head = IndexRebuild.newHead(place, end: far) else { bad.append("\(name)：没有地方"); continue }
            var b = try f.read(0, 4096), at = 0, ends: UInt64 = 0
            for (to, new) in head { b.replaceSubrange(Int(to) ..< Int(to) + new.count, with: new) }
            while at + 16 <= b.count, mb32(b, at) >= 8 || mb32(b, at) == 1 {
                let n = mb32(b, at) == 1 ? mb64(b, at + 8) : UInt64(mb32(b, at))
                if BoxType(mb32(b, at + 4)) == "mdat" { ends = UInt64(at) + n; break }
                at += Int(n)
            }
            if ends != far || at + 16 != Int(place.start) { bad.append("\(name)：到 \(ends) 为止") }
        }
        var t = take.tables[0]
        for k in t.chunks.indices { t.chunks[k].offset += far }
        let again = MovieIndex.inside(take.bytes).flatMap { MovieIndex($0.written([NewTrack(track: 0, samples: t)], created: nil, notes: true)) }
        if again?.tracks.first?.samples.chunks != t.chunks { bad.append("位置不对") }
        check("超过 4 GB 的视频：数据有多长、每一帧在哪里，都写得下", bad.isEmpty, bad.joined(separator: "；"))

        // nothing half done is left
        let made = (try? fm.contentsOfDirectory(atPath: d)) ?? []
        check("修不了的时候不留下空文件", !made.contains { $0.hasPrefix("不该有") }, "\(made.filter { $0.hasPrefix("不该有") })")
        var before = rlimit()
        getrlimit(RLIMIT_FSIZE, &before)
        let old = signal(SIGXFSZ, SIG_IGN)
        var less = before
        less.rlim_cur = 1 << 20                             // to the program that is like a disk that takes no more
        setrlimit(RLIMIT_FSIZE, &less)
        r = repair("DJI_0002_D.MP4", "DJI_0004_D.MP4", "写不下的.mp4")
        setrlimit(RLIMIT_FSIZE, &before)
        signal(SIGXFSZ, old)
        check("重建索引写不进去：停下来，也不留半个文件", reason(r) == .write && !fm.fileExists(atPath: p("写不下的.mp4")), said(r))
    }
}
