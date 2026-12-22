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
        cut = take.calm(take.bytes.count * 7 / 10)
    }

    // MARK: tools

    static func pictures(_ d: String, _ name: String, _ seconds: Int, _ seed: UInt64, _ hevc: Bool, _ w: Int, _ h: Int, inOrder: Bool = true) throws -> Take.Takes {
        let p = (d as NSString).appendingPathComponent(name)
        try SampleFiles.movie(p, mp4: false, seconds: seconds, seed: seed, codec: hevc ? .hevc : .h264, width: w, height: h, inOrder: inOrder, steady: true)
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
        guard s.torn == x.badPictures else { return "有 \(s.torn) 帧画面是坏的，说出来的是 \(x.badPictures) 帧；\(x)" }
        // (a piece of a DJI camera's sound lasts 0.021 s: half of that is as close as it can be)
        guard let usual = s.usual, let worst = s.worst, usual < 0.016, worst < 0.05 else { return "声音和画面对不上：\(s)；\(x)" }
        return nil
    }
    /// how many pictures of a recording lie whole in this part of it
    func count(_ t: Take, _ to: Int, from: Int = 0) -> Int { t.pictures.filter { $0.lowerBound >= from && $0.upperBound <= to }.count }

    // MARK: - DJI

    func dji() throws {
        try save(take.bytes.prefix(cut), "DJI_0002_D.MP4")
        try save(try Take.dji(other, sound2, width: w, height: h, rate: 30, camera: .init(clock: 12_000_000, place: "+31.2304+121.4737/"), seed: 12).bytes, "DJI_0004_D.MP4")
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
        func says(_ name: String) -> Bool? { (try? Data(contentsOf: URL(fileURLWithPath: p(name)))).map { $0.range(of: Data("+31.2304".utf8)) != nil } }
        check("DJI：参照视频里记的地点，不会带进修好的视频", says("DJI_0004_D.MP4") == true && says("DJI_修好的.mp4") == false)
        if modern {
            let old = try Take.dji(try Self.pictures(d, "画面_H264.mov", 5, 8, false, w, h), sound, width: w, height: h, rate: 30, seed: 14)
            let at = old.calm(old.bytes.count * 6 / 10)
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
            // (gone are the pictures the noise lies on, and behind them up to a second of those that need one of them)
            let hit = take.pictures.filter { $0.upperBound > hole && $0.lowerBound < hole + 300_000 }.count
            check("DJI：中间被盖掉一段，后面的照样找回来", x.holes == 1 && s.pictures == x.pictures && s.foreign == 0 && s.torn == 0 && s.pictures + hit + 32 > count(take, cut), "盖住 \(hit) 帧；\(x)，\(s)")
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
        if case .success(let x) = r, !x.blankAtEnd || x.blank < 2 || x.lostAtEnd < x.blank || x.pictures < count(take, full) - 1 || !x.tailIsEmpty { bad = "\(x)" }
        check("DJI：文件后面一大截是空的，算作没修出来，也说得出有多长", bad)
        // ... and a rest that is empty only at its end is called empty only there
        var all3 = 0.0
        if case .success(let x) = r { all3 = x.blank }
        try save(take.bytes.prefix(full) + [UInt8](repeating: 0, count: 1_000_000) + rnd.bytes(500_000) + [UInt8](repeating: 0, count: 1_500_000), "DJI_0182_D.MP4")
        r = repair("DJI_0182_D.MP4", "DJI_0004_D.MP4", "DJI_后面半空_修好的.mp4")
        bad = own(r, take, "DJI_后面半空_修好的.mp4")
        if case .success(let x) = r, !x.blankAtEnd || x.blank < 0.3 * all3 || x.blank > 0.7 * all3 || x.lostAtEnd < all3 || x.tailIsEmpty { bad = "空的 \(all3) 秒的一半；\(x)" }
        check("DJI：后面先是空的、又有数据、最后才全空：只把最后那截叫空的", bad)
        // ... also when the cut tore the largest picture shortly before its end: that is one picture, not data that nobody could read
        // (A large one, but not the largest of all: the program takes a torn rest for one picture when it is no larger than the
        // largest picture it found.  How large the Mac's encoder makes each test picture is not the same every time.)
        let most = take.pictures.filter { $0.upperBound <= cut / 3 }.map(\.count).max() ?? 0
        if let big = take.pictures.filter({ $0.lowerBound > cut / 3 && $0.upperBound < cut && $0.count * 10 <= most * 9 }).max(by: { $0.count < $1.count }) {
            try save(take.bytes.prefix(big.upperBound - 100) + [UInt8](repeating: 0, count: 3_000_000), "DJI_0162_D.MP4")
            r = repair("DJI_0162_D.MP4", "DJI_0004_D.MP4", "DJI_断在大帧里_修好的.mp4")
            bad = own(r, take, "DJI_断在大帧里_修好的.mp4")
            // (the torn picture is part of what is called empty: the two numbers are the same)
            if case .success(let x) = r, !x.tailIsEmpty || x.lostAtEnd < 2 || abs(x.blank - x.lostAtEnd) > 0.01 { bad = "空的 \(x.blank) 秒，少了 \(x.lostAtEnd) 秒；\(x)" }
            check("DJI：断在一帧大画面快写完的地方，后面全空：也只说是空的", bad)
        } else { check("DJI：断在一帧大画面快写完的地方，后面全空：也只说是空的", false, "样片里没有这样的画面") }
        // the file goes on in a second box of data, which is not looked at: what is in there counts as missing
        let mdat = Array("mdat".utf8)
        if let m = (4 ..< 4096).first(where: { Array(take.bytes[$0 ..< $0 + 4]) == mdat }) {
            let mid = take.pictures[count(take, cut) / 2].lowerBound
            var two = Array(take.bytes[..<mid]), size: [UInt8] = [], next: [UInt8] = []
            size.append32(UInt32(mid - (m - 4)))
            two.replaceSubrange(m - 4 ..< m, with: size)
            next.append32(UInt32(cut - mid + 8))
            try save(two + next + mdat + take.bytes[mid ..< cut], "DJI_0152_D.MP4")
            r = repair("DJI_0152_D.MP4", "DJI_0004_D.MP4", "DJI_两个数据盒_修好的.mp4")
            bad = own(r, take, "DJI_两个数据盒_修好的.mp4") ?? clean(r, "DJI_两个数据盒_修好的.mp4")
            if case .success(let x) = r, x.lostAtEnd < 0.2 || x.pictures > count(take, mid) || x.pictures < count(take, mid) - 1 { bad = "该有 \(count(take, mid)) 帧；\(x)" }
            check("DJI：数据分在两个盒子里，后一个没看的那部分算没修出来", bad)
        } else { check("DJI：数据分在两个盒子里，后一个没看的那部分算没修出来", false, "样片里没找到数据盒") }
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
        // (the clock in that first note proves that what follows is the file's own: no "may be another recording" here)
        if case .success(let x) = r, x.others.count != 1 || x.startUnsure || !x.hasLoss
            || abs(x.lostAtStart - Double(take.pictures.filter { $0.upperBound <= end }.count - x.pictures) / 30) > 0.05 { bad = "\(x)" }
        check("DJI：开头被另一段盖掉，只剩第一条记录，也认得出哪段才是它自己的", bad)
        // ... and with nothing of its own behind that first note: the picture behind it is torn, and all that follows is the other
        // recording.  Both clocks are there and say that these are two recordings: not called repaired, and the warning is there.
        let tear = take.pictures[0].lowerBound + 100
        try save(take.bytes[..<tear] + next.bytes[tear ..< next.bytes.count * 19 / 20], "DJI_0332_D.MP4")
        r = repair("DJI_0332_D.MP4", "DJI_0004_D.MP4", "DJI_只剩第一条记录_修好的.mp4")
        bad = own(r, next, "DJI_只剩第一条记录_修好的.mp4")
        if case .success(let x) = r, x.lostAtStart <= 0 || !x.startUnsure || !x.hasLoss || x.onlyTail || x.tookLongest { bad = "\(x)" }
        check("DJI：只有第一条记录是它自己的、后面全是另一段录像，不说修好了，提醒可能是另一段", bad)
        // ... and with that first note gone as well, and two recordings in the file: nothing says which one is the file's own.  The
        // longest is taken, and that is said in its own words (which say more than "may be another recording").
        let top = Int(take.tables.compactMap { $0.chunks.first?.offset }.min() ?? 0)
        try save(take.bytes[..<top] + take.bytes[6000 ..< 7000 - top] + next.bytes[1000 ..< joint] + take.bytes[joint ..< end], "DJI_0342_D.MP4")
        r = repair("DJI_0342_D.MP4", "DJI_0004_D.MP4", "DJI_开头没了有两段_修好的.mp4")
        bad = own(r, take, "DJI_开头没了有两段_修好的.mp4")
        if case .success(let x) = r, !x.tookLongest || x.others.count != 1 || x.startUnsure || x.lostAtStart <= 0 || !x.hasLoss || x.onlyTail { bad = "\(x)" }
        check("DJI：开头的记录也没了、文件里有两段，修出最长的那段，照实说", bad)
        // ... and a recording that begins with its very first picture behind bytes that are nobody's.  The camera's count says that
        // nothing of that recording is missing, but the start of the file is: nobody may call this repaired, and nothing says that
        // it is the recording the file began with.
        let data = Int(next.tables.compactMap { $0.chunks.first?.offset }.min() ?? 0), key = take.pictures[0].lowerBound + 100, cut = next.bytes.count * 19 / 20
        // (without the time code that this made-up camera writes once behind its first note: with it, as with some real cameras, a
        // first note is only read at the start of the data, a second of pictures goes, and that has always been told)
        let code = Int(next.tables.last?.chunks.first?.offset ?? 0)
        try save(next.bytes[..<data] + take.bytes[key ..< key + 5000] + next.bytes[data ..< code] + next.bytes[code + 4 ..< cut], "DJI_0322_D.MP4")
        r = repair("DJI_0322_D.MP4", "DJI_0004_D.MP4", "DJI_开头是废数据_修好的.mp4")
        bad = clean(r, "DJI_开头是废数据_修好的.mp4")
        if case .success(let x) = r, x.lostAtStart <= 0 || x.lostAtStart >= RebuildReport.worthTelling || !x.startUnsure || !x.hasLoss || x.onlyTail
            || x.pictures + 32 < count(next, cut, from: data) { bad = "\(count(next, cut, from: data)) 帧；\(x)" }
        check("DJI：开头一小块是废数据、后面是一段从第一帧开始的录像，不说修好了", bad)
        // The rule itself, on made-up reports of a minute of video.  (The recordings made up here last four seconds: none of them can
        // lose "a little at the end", which is 0.2 s to 1 s and at most a twentieth.)
        var wrong: [String] = []
        func rule(_ what: String, loss: Bool, tail: Bool, _ change: (inout RebuildReport) -> Void) {
            var x = RebuildReport(method: .groups)
            x.pictures = 1800; x.seconds = 60
            change(&x)
            if x.hasLoss != loss || x.onlyTail != tail { wrong.append(what) }
        }
        rule("什么都没少", loss: false, tail: false) { _ in }
        rule("结尾少了不到 0.2 秒", loss: false, tail: false) { $0.lostAtEnd = 0.19 }
        rule("结尾少了 0.3 秒", loss: true, tail: true) { $0.lostAtEnd = 0.3 }
        rule("结尾少了 2 秒", loss: true, tail: false) { $0.lostAtEnd = 2 }
        rule("开头少了一点", loss: true, tail: false) { $0.lostAtStart = 0.01 }
        rule("开头少了一点，结尾少了 0.3 秒", loss: true, tail: false) { $0.lostAtStart = 0.01; $0.lostAtEnd = 0.3 }
        check("怎么算修好：开头少一点就不算；结尾只少一点，才说只差结尾", wrong.isEmpty, wrong.joined(separator: "；"))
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
        // (when the start is lost, only the camera's clock tells how fast the pictures follow each other: here they really do so more slowly)
        var slow = few
        slow.samples = few.samples.map { Take.Sample(bytes: $0.bytes, lasting: $0.lasting * 6 / 5, late: $0.late * 6 / 5, key: $0.key) }
        try save(try Take.dji(slow, sound2, width: w, height: h, rate: 25, seed: 45).bytes, "DJI_参照_真25帧.MP4")
        let blind = repair("DJI_0042_D.MP4", "DJI_参照_真25帧.MP4", "不该有_开头没了.mp4")
        check("DJI：连文件头都没了，帧率不一样的参照照样认得出来，不用", reason(blind) == .settings, said(blind))
        try refuse("别的机型", "DJI_0002_D.MP4", Take.dji(few, sound2, width: w, height: h, rate: 30, camera: .init(model: "dvtm_other.proto"), seed: 42))
        let old = modern ? try Take.Takes(p("画面_H264_2.mov"), "vide").first(45) : few
        if modern { try refuse("别的编码", "DJI_0002_D.MP4", Take.dji(old, sound2, width: w, height: h, rate: 30, seed: 43)) }
        // H.264: how many bits a colour has stands only in the index
        try refuse("H.264的10位", modern ? "DJI_0012_D.MP4" : "DJI_0002_D.MP4", Take.dji(old, sound2, width: w, height: h, rate: 30, camera: .init(bits: 10), seed: 44))
        check("DJI：帧率、编码、机型、H.264 的色彩位数不一样的参照，一律不用", wrong.isEmpty, wrong.joined(separator: "；"))
        // put together anew by a program: with sound, and without
        try save(try Take.dji(few, sound2, width: w, height: h, rate: 30, camera: .init(edited: true), seed: 40).bytes, "DJI_参照_剪过.MP4")
        try save(try Take.dji(few, nil, width: w, height: h, rate: 30, camera: .init(edited: true), seed: 39).bytes, "DJI_参照_剪过_没声音.MP4")
        check("DJI：剪过的参照，顺序不是相机录的样子，不用", reason(repair("DJI_0002_D.MP4", "DJI_参照_剪过.MP4", "不该有_剪过.mp4")) == .reference
              && reason(repair("DJI_0002_D.MP4", "DJI_参照_剪过_没声音.MP4", "不该有_剪过2.mp4")) == .reference)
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
        let mute = try Take.dji(one, nil, width: w, height: h, rate: 30, seed: 47), to = mute.calm(mute.bytes.count * 8 / 10)
        try save(mute.bytes.prefix(to), "DJI_0202_D.MP4")
        r = repair("DJI_0202_D.MP4", "DJI_参照_没声音.MP4", "DJI_本来没声音_修好的.mp4")
        check("DJI：本来就没有声音的，修好了也不提声音", exact(r, .groups, mute, "DJI_本来没声音_修好的.mp4", cut: to))

        // how the camera was held is this recording's own matter
        wrong = []
        for (k, (model, mine, its)) in [("dvtm_PP-101.proto", (5, 270), (0, 0)), ("dvtm_PP-101.proto", (0, 0), (1, 180)), ("dvtm_ac103.proto", (3, 180), (1, 0))].enumerated() {
            let t = try Take.dji(few, sound2, width: w, height: h, rate: 30, camera: .init(model: model, held: mine), seed: 48), out = "DJI_方向\(k + 1)_修好的.mp4"
            try save(t.bytes.prefix(t.calm(t.bytes.count * 8 / 10)), "DJI_0212_D.MP4")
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
        // one part of the spare index is gone: what it stood for, and everything behind it, is found by the borders
        let four = try Take.phoneProRes(pro, own: false, spares: [30, 60, 90, 120], seed: 37)
        let upTo = four.spares[3] + (four.bytes.count - four.spares[3]) / 2
        var holed = Array(four.bytes.prefix(upTo))
        let name = Array("moof".utf8)
        if let part = (four.spares[2] - 8192 ..< four.spares[2] - 4).last(where: { Array(four.bytes[$0 ..< $0 + 4]) == name }) { noise(&holed, part - 4 ..< part + 60) }
        try save(holed, "IMG_0082.MOV")
        r = repair("IMG_0082.MOV", nil, "IMG_0082_修好的.mov")
        var short = own(r, four, "IMG_0082_修好的.mov") ?? clean(r, "IMG_0082_修好的.mov")
        if case .success(let x) = r, x.method != .own || x.pictures < count(four, upTo) - 1 || x.holes > 0 || x.badSound > 0 { short = "该有 \(count(four, upTo)) 帧；\(x)" }
        check("iPhone ProRes：备用索引缺了一份，照边界把它管的和后面的都找回来", short)
        // its own first spare index is gone, and another recording's comes later in the file: what that one names lies somewhere else
        try save(four.bytes.prefix(four.pictures[28].lowerBound) + spared.bytes[spared.pictures[20].lowerBound ..< spared.spares[0]], "IMG_0272.MOV")
        let odd = try ClipLook.of(p("IMG_0272.MOV"))
        r = repair("IMG_0272.MOV", nil, "不该有6.mov")
        check("iPhone ProRes：自己的备用索引没了，文件里躺着别的录像的那一份：不拿来用", !odd.spareIndex && reason(r) == .reference, "\(odd)；\(said(r))")
        // every picture has the same size, so the spare index notes one number for all of them; those found behind it have their own
        var alike = pro
        alike.samples = pro.samples.map { Take.Sample(bytes: pro.samples[0].bytes, lasting: $0.lasting, late: $0.late, key: $0.key) }
        let even = try Take.phoneProRes(alike, own: false, spares: [45], sameSize: true, seed: 59)
        let to = even.spares[0] + (even.bytes.count - even.spares[0]) / 2
        try save(even.bytes.prefix(to), "IMG_0232.MOV")
        r = repair("IMG_0232.MOV", nil, "IMG_0232_修好的.mov")
        short = clean(r, "IMG_0232_修好的.mov")
        if case .success(let x) = r, x.method != .own || x.pictures < count(even, to) - 1 || x.pictures <= 45 { short = "该有 \(count(even, to)) 帧；\(x)" }
        check("iPhone ProRes：备用索引里所有画面一样大，后面找到的照样接得上", short)
        // (2) cut before the first one
        let plain = try Take.phoneProRes(pro, own: true, spares: [], silentAt: 3, seed: 32), end = plain.bytes.count * 6 / 10
        try save(plain.bytes.prefix(end), "IMG_0012.MOV")
        try save(try Take.phoneProRes(pro2, own: true, spares: [], seed: 33).bytes, "IMG_0011.MOV")
        check("iPhone ProRes：没有备用索引时说要参照视频", reason(repair("IMG_0012.MOV", nil, "不该有3.mov")) == .reference)
        r = repair("IMG_0012.MOV", "IMG_0011.MOV", "IMG_0012_修好的.mov")
        check("iPhone ProRes：照参照视频修，断点前的画面和声音都在", exact(r, .borders, plain, "IMG_0012_修好的.mov", cut: end) ?? clean(r, "IMG_0012_修好的.mov"))
        // the phone writes the sound of half a second behind its pictures: cut right in front of it, the last pictures have none
        // (the sound begins 1200 moments before the first picture)
        let quietCut = plain.pictures[73].upperBound
        try save(plain.bytes.prefix(quietCut), "IMG_0282.MOV")
        r = repair("IMG_0282.MOV", "IMG_0011.MOV", "IMG_0282_修好的.mov")
        if case .success(let x) = r {
            let heard = plain.tables[1].chunks.filter { Int($0.offset) + $0.count * plain.tables[1].frameBytes <= quietCut }.reduce(0) { $0 + $1.count }
            let quiet = 74.0 / 30 - Double(heard - 1200) / 48_000
            check("iPhone ProRes：断点前最后那点画面还没有声音，说得出有多长",
                  exact(r, .borders, plain, "IMG_0282_修好的.mov", cut: quietCut) == nil && quiet > 0.3 && abs(x.silentEnd - quiet) < 0.04 && !x.hasLoss,
                  "该是 \(quiet) 秒，说的是 \(x.silentEnd) 秒；\(exact(r, .borders, plain, "IMG_0282_修好的.mov", cut: quietCut) ?? "")")
        } else { check("iPhone ProRes：断点前最后那点画面还没有声音，说得出有多长", false, said(r)) }
        // (and where the sound is all there, nothing is said about a quiet end)
        if case .success(let x) = repair("IMG_0012.MOV", "IMG_0011.MOV", "IMG_0012_再修一次.mov") {
            check("iPhone ProRes：声音齐全的时候，不说结尾没有声音", x.silentEnd < RebuildReport.worthTelling, "\(x.silentEnd)")
        } else { check("iPhone ProRes：声音齐全的时候，不说结尾没有声音", false) }
        // A block of the disk that was lost lies inside the sound only.  Zeros play as silence, and no check stumbles over them:
        // the repair has to say so itself - where, and how long.  (The sound begins 1200 moments before the first picture.)
        // (in the second of its two sound tracks: each one is listened to)
        let voice = plain.tables[2], third = voice.chunks[2], heardBefore = voice.chunks.prefix(2).reduce(0) { $0 + $1.count }
        var wiped = Array(plain.bytes.prefix(end))
        for i in Int(third.offset) + 8192 ..< Int(third.offset) + 8192 + 196_608 { wiped[i] = 0 }      // (blocks of 4 KB)
        wiped[Int(third.offset) + 8191] = 0         // the value in front of it is a quiet one: its high byte is zero, and it is sound
        try save(wiped, "IMG_0302.MOV")
        r = repair("IMG_0302.MOV", "IMG_0011.MOV", "IMG_0302_修好的.mov")
        var blank = exact(r, .borders, plain, "IMG_0302_修好的.mov", cut: end)
        if case .success(let x) = r {
            let at = Double(heardBefore - 1200 + 8192 / voice.frameBytes) / 48_000, long = Double(196_608 / voice.frameBytes) / 48_000
            if x.blankSound != 1 || abs(x.blankSoundSeconds - long) > 0.005 || abs((x.blankSoundAt ?? -9) - at) > 0.005 || !x.hasLoss {
                blank = "该是 \(at) 秒处的 \(long) 秒；说的是 \(x.blankSound) 处，\(x.blankSoundAt ?? -1) 秒处的 \(x.blankSoundSeconds) 秒"
            }
        }
        check("iPhone ProRes：只有声音里丢了一小块，说得出在哪里、有多长", blank)
        // ... and the same with the recording's own spare index, where the sound is not listened to at all
        var wiped2 = Array(spared.bytes.prefix(at))
        let second = spared.tables[1].chunks[1]
        for i in Int(second.offset) + 4096 ..< Int(second.offset) + 4096 + 32_768 { wiped2[i] = 0 }
        try save(wiped2, "IMG_0312.MOV")
        r = repair("IMG_0312.MOV", nil, "IMG_0312_修好的.mov")
        blank = clean(r, "IMG_0312_修好的.mov")
        if case .success(let x) = r, x.method != .own || x.blankSound != 1 || abs(x.blankSoundSeconds - 32_768 / 4 / 48_000.0) > 0.005 || !x.hasLoss || x.badPictures > 0 { blank = "\(x)" }
        check("iPhone ProRes：照备用索引修，声音里丢的一小块也说得出来", blank)
        // An app that begins with the sound more than a second before the first picture and writes both at the same pace: at every
        // cut the sound ends that much before the pictures.  That is a quiet end, said with its length - not sound out of step.
        let ahead = try Take.phoneProRes(pro, own: false, spares: [45, 90], early: 57_600, seed: 58)
        try save(ahead.bytes.prefix(ahead.spares[1]), "IMG_0332.MOV")
        r = repair("IMG_0332.MOV", nil, "IMG_0332_修好的.mov")
        blank = clean(r, "IMG_0332_修好的.mov")
        if case .success(let x) = r, x.method != .own || x.pictures != 90 || x.soundOff != nil || x.hasLoss || abs(x.silentEnd - 1.2) > 0.1 { blank = "\(x)" }
        check("iPhone：声音比画面早开始一秒多的 App，断点上声音短这一截，不说成对不上", blank)
        // One whole piece of sound wiped, and nothing else: it begins on a block border, and the sound before and behind it is there.
        var onePiece = Array(plain.bytes.prefix(end))
        let fourthOfFirst = plain.tables[1].chunks[3], goneBytes = fourthOfFirst.count * plain.tables[1].frameBytes
        for i in Int(fourthOfFirst.offset) ..< Int(fourthOfFirst.offset) + goneBytes { onePiece[i] = 0 }
        try save(onePiece, "IMG_0362.MOV")
        r = repair("IMG_0362.MOV", "IMG_0011.MOV", "IMG_0362_修好的.mov")
        blank = exact(r, .borders, plain, "IMG_0362_修好的.mov", cut: end) ?? clean(r, "IMG_0362_修好的.mov")
        if case .success(let x) = r {
            let long = Double(fourthOfFirst.count) / 48_000
            if x.blankSound != 1 || abs(x.blankSoundSeconds - long) > 0.005 || !x.hasLoss || x.badPictures > 0 || !x.gaps.isEmpty { blank = "\(x)" }
        }
        if Int(fourthOfFirst.offset) + goneBytes + 65_536 > end { blank = "样本对不上" }
        check("iPhone ProRes：整整一小段声音被清空，前后都有声音，说得出来", blank)
        // A sound track that is zeros from its first to its last byte was recorded that way: nothing is missing.  (Cut right behind
        // a picture: zeros at the very end of a file are an empty rest.)
        var mute = Array(plain.bytes.prefix(quietCut))
        for t in 1 ... 2 {
            for c in plain.tables[t].chunks where Int(c.offset) < quietCut {
                for i in Int(c.offset) ..< min(quietCut, Int(c.offset) + c.count * plain.tables[t].frameBytes) { mute[i] = 0 }
            }
        }
        try save(mute, "IMG_0322.MOV")
        r = repair("IMG_0322.MOV", "IMG_0011.MOV", "IMG_0322_修好的.mov")
        // (where a piece of such sound ends cannot be read from it: its length is right to a few thousandths of a second only)
        blank = clean(r, "IMG_0322_修好的.mov")
        if case .success(let x) = r, x.method != .borders || x.pictures != 74 || x.blankSound > 0 || x.hasLoss || abs((x.sound ?? 0) - 2.02) > 0.05 { blank = "\(x)" }
        check("iPhone ProRes：整条声音本来就是静音的，不当成丢了", blank)
        // ... nor a stretch that the recording itself is still for: it does not keep to the disk's block borders, and it goes on from
        // one piece of sound into the next (real recordings of an app have such stretches, up to whole pieces)
        var still = Array(plain.bytes.prefix(end))
        let one = plain.tables[1], fourth = one.chunks[3], fifth = one.chunks[4]
        let size4 = fourth.count * one.frameBytes, tail = (Int(fourth.offset) + size4 - 24_000) / 4096 * 4096
        // (and a piece that is still from end to end, behind one that is still at its end: the stillness goes on, nothing is lost)
        let piece2 = one.chunks[1], piece3 = one.chunks[2]
        for i in Int(piece2.offset) + piece2.count * one.frameBytes - 10_000 ..< Int(piece3.offset) + piece3.count * one.frameBytes
        where i >= Int(piece3.offset) || i < Int(piece2.offset) + piece2.count * one.frameBytes { still[i] = 0 }
        for i in Int(fourth.offset) + 8000 ..< Int(fourth.offset) + 38_000 { still[i] = 0 }
        for i in tail ..< Int(fourth.offset) + size4 { still[i] = 0 }
        for i in Int(fifth.offset) ..< Int(fifth.offset) + 73_728 { still[i] = 0 }
        try save(still, "IMG_0352.MOV")
        r = repair("IMG_0352.MOV", "IMG_0011.MOV", "IMG_0352_修好的.mov")
        blank = exact(r, .borders, plain, "IMG_0352_修好的.mov", cut: end) ?? clean(r, "IMG_0352_修好的.mov")
        if case .success(let x) = r, x.blankSound > 0 || x.hasLoss { blank = "\(x)" }
        if Int(fifth.offset) + 73_728 + 4096 > end || Int(fifth.offset) % 4096 != 0 || size4 < 80_000 { blank = "样本对不上" }
        check("iPhone ProRes：录的时候本来就安静的几小段，不当成丢了", blank)
        check("别的相机的参照视频：不拿来乱修", reason(repair("IMG_0012.MOV", "DJI_0004_D.MP4", "不该有4.mov")) != nil
              && !IndexRebuild.canTry(p("DJI_0032_D.MP4"), with: p("IMG_0011.MOV")))
        // ... and one whose rest is empty
        try save(plain.bytes.prefix(end) + [UInt8](repeating: 0, count: 6_000_000), "IMG_0192.MOV")
        r = repair("IMG_0192.MOV", "IMG_0011.MOV", "IMG_0192_修好的.mov")
        var empty = own(r, plain, "IMG_0192_修好的.mov") ?? clean(r, "IMG_0192_修好的.mov")
        if case .success(let x) = r, !x.tailIsEmpty || x.holes > 0 || x.pictures < count(plain, end) - 1 || (x.sound ?? 9) > x.seconds + 0.1 { empty = "该有 \(count(plain, end)) 帧；\(x)" }
        check("iPhone ProRes：文件后面一大截是空的，算作没修出来，也只说是空的", empty)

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
            $0.pictures == 130 && $0.gaps.count == 1 && abs($0.gaps[0].at - 65.0 / 30) < 0.05 && abs($0.gaps[0].lost - 5.0 / 30) < 0.15 && !$0.notCompared
        }
        let gone = pictures.filter { $0 > sounds[4] }[1]
        try hurt("连声音一起坏了，补上一样长的安静，后面的照样对得上", "IMG_0122", sounds[4] - 3000 ..< gone + 500, behind: gone + 500) {
            $0.badSound == 1 && $0.gaps.count == 1 && $0.pictures >= 131
        }
        try hurt("开头坏了，从下一帧好的修起，声音照样对得上", "IMG_0132", 2000 ..< pictures[9] + 500, behind: 0) {
            $0.pictures == 125 && $0.holes == 0 && abs($0.lostAtStart - 10.0 / 30) < 0.15 && $0.notCompared
        }
        try hurt("坏了一大段，是从一帧画面的中间开始的：那半帧不要", "IMG_0142", pictures[40] + 20_000 ..< pictures[52] + 500, behind: pictures[53]) {
            $0.pictures == 122 && $0.badPictures == 0 && $0.gaps.count == 1
        }
        // (a piece of sound is due in there: what lies at its place now is no sound)
        try hurt("最后一截被盖掉：那里的数据不当成声音", "IMG_0152", pictures[116] ..< long, behind: 0) {
            $0.pictures == 116 && $0.holes == 0 && $0.lostAtEnd > 0.4 && ($0.sound ?? 9) <= $0.seconds + 0.1
        }
        // only a piece of sound is overwritten, between two whole pictures, and its length still fits: it is listened to all the same
        for (name, t) in [("IMG_0252", 1), ("IMG_0262", 2)] {
            let c = plain.tables[t].chunks[6], hole = Int(c.offset) ..< Int(c.offset) + c.count * plain.tables[t].frameBytes
            try hurt("只有第 \(t) 路的一段声音被盖掉，长度还对得上：不当成声音", name, hole, behind: pictures.first { $0 > hole.upperBound } ?? long) {
                $0.pictures == 135 && $0.badSound + $0.holes >= 1
            }
        }
        // a piece out of the middle, as it is taken from the free space of a disk: its borders count from where it starts
        var piece = IndexRebuild.Options()
        piece.piece = true
        piece.start = 5000
        try save(rnd.bytes(5000) + plain.bytes[pictures[40] ..< long], "IMG_片段.MOV")
        r = repair("IMG_片段.MOV", "IMG_0011.MOV", "IMG_片段_修好的.mov", piece)
        let got = plain.pictures(in: p("IMG_片段_修好的.mov"))
        check("iPhone ProRes：从中间取出来的一段，起点不在整格上，画面和两路声音都对", got == 95 ? clean(r, "IMG_片段_修好的.mov") : "\(got ?? -1) 帧；\(said(r))")

        // ---- references
        let other = try Take.phoneProRes(pro2, own: false, spares: [], seed: 51)
        try save(other.bytes, "IMG_参照_别的声音.MOV")
        // ... and one that begins in the sound right in front of a spare index
        let hoov = Array("hoov".utf8)
        if let box = (spared.spares[0] - 65536 ..< spared.spares[0] - 4).last(where: { Array(spared.bytes[$0 ..< $0 + 4]) == hoov }) {
            let from = (box - 4) - 16384
            try save(spared.bytes[from ..< at], "IMG_片段_索引前.MOV")
            piece.start = 0
            r = repair("IMG_片段_索引前.MOV", "IMG_参照_别的声音.MOV", "IMG_片段_索引前_修好的.mov", piece)
            var bad = clean(r, "IMG_片段_索引前_修好的.mov")
            if case .success(let x) = r, x.pictures < count(spared, at, from: from) - 1 || (x.sound ?? 0) > x.seconds + 0.6 { bad = "该有 \(count(spared, at, from: from)) 帧；\(x)" }
            check("iPhone ProRes：取出来的一段从备用索引前面的声音里开始，不出错，也不把画面当声音", bad)
        } else { check("iPhone ProRes：取出来的一段从备用索引前面的声音里开始，不出错，也不把画面当声音", false, "样片里没找到备用索引") }
        // The recording ends with a piece of sound, and that piece is overwritten: what lies there now must not be played.  (With two
        // sound tracks the zeros in front of the border tell; with one, nothing but the way it sounds.)
        let lone = try Take.phoneProRes(pro, own: false, spares: [], seed: 57)
        var spoilt: [String] = []
        for (name, take, reference) in [("IMG_0172", plain, "IMG_0011.MOV"), ("IMG_0182", lone, "IMG_参照_别的声音.MOV")] {
            let pictures = take.pictures.map(\.lowerBound), sounds = take.tables[1].chunks.map { Int($0.offset) }
            guard sounds.count > 7, let after = pictures.first(where: { $0 > sounds[7] }) else { spoilt.append("\(name)：样片里没有这样的地方"); continue }
            var torn = Array(take.bytes.prefix(after))
            noise(&torn, sounds[7] ..< after)
            try save(torn, name + ".MOV")
            r = repair(name + ".MOV", reference, name + "_修好的.mov")
            var bad = own(r, take, name + "_修好的.mov") ?? clean(r, name + "_修好的.mov")
            if case .success(let x) = r, x.pictures != count(take, sounds[7]) || x.holes > 0 || (x.sound ?? 9) > x.seconds { bad = "该有 \(count(take, sounds[7])) 帧；\(x)" }
            if let bad { spoilt.append("\(name)：\(bad)") }
        }
        check("iPhone ProRes：断点前最后那段声音被盖掉，那里的数据不当成声音", spoilt.isEmpty, spoilt.joined(separator: "；"))
        r = repair("IMG_0012.MOV", "IMG_参照_别的声音.MOV", "IMG_没修声音的.mov")
        var bad = clean(r, "IMG_没修声音的.mov")
        if case .success(let x) = r, !x.otherSound || x.sound != nil || x.holes > 0 || x.pictures < count(plain, end) - 1 { bad = "\(x)" }
        check("iPhone ProRes：参照视频的声音格式不一样，只修画面，不拿噪音充数", bad)
        // ... and the other way round: one sound track in the recording, two in the reference
        let cutLone = lone.bytes.count * 6 / 10
        try save(lone.bytes.prefix(cutLone), "IMG_0202.MOV")
        r = repair("IMG_0202.MOV", "IMG_0011.MOV", "IMG_0202_没修声音的.mov")
        bad = clean(r, "IMG_0202_没修声音的.mov")
        if case .success(let x) = r, !x.otherSound || x.sound != nil || x.holes > 0 || x.pictures < count(lone, cutLone) - 1 { bad = "\(x)" }
        check("iPhone ProRes：参照视频多一路声音，也只修画面", bad)
        var wrong: [String] = []
        let tiny = try proRes("画面_ProRes_小.mov", 1, 22, 480, 270)
        for (what, t) in [("别的大小", tiny), ("别的颜色", pro2.saying(colours: [9, 18, 9]))] {
            try save(try Take.phoneProRes(t, own: true, spares: [], seed: 52).bytes, "IMG_参照_\(what).MOV")
            r = repair("IMG_0012.MOV", "IMG_参照_\(what).MOV", "不该有_\(what).mov")
            if reason(r) != .settings { wrong.append("\(what)：\(said(r))") }
        }
        check("iPhone ProRes：画面大小、颜色设置不一样的参照，一律不用", wrong.isEmpty, wrong.joined(separator: "；"))
        // (its start is overwritten: the first picture that is left says what the colours are)
        r = repair("IMG_0132.MOV", "IMG_参照_别的颜色.MOV", "不该有_开头没了.mov")
        check("iPhone ProRes：开头没了，颜色设置不一样的参照照样认得出来，不用", reason(r) == .settings, said(r))
        // behind the hundredth picture the file goes on with a recording of another size
        let little = try Take.phoneProRes(tiny, own: true, spares: [], seed: 56)
        try save(plain.bytes[..<pictures[100]] + little.bytes[little.pictures[3].lowerBound ..< little.pictures.last!.upperBound], "IMG_0162.MOV")
        r = repair("IMG_0162.MOV", "IMG_0011.MOV", "IMG_0162_修好的.mov")
        bad = own(r, plain, "IMG_0162_修好的.mov")
        if case .success(let x) = r, x.pictures != 100 || x.lostAtEnd <= 0 { bad = "\(x)" }
        check("iPhone ProRes：后面接着另一种大小的录像，不放进来", bad)
        // ... or with one of the same settings, joined at a border of 32 KB inside a picture, as a disk's clusters do it.  Its pictures
        // do not say whose they are: the picture that is torn at the seam goes, and the place is told as one that another recording
        // may follow.
        let twin = try Take.phoneProRes(pro2, own: true, spares: [], seed: 57)
        func inside(_ t: Take, from k: Int) -> Int? {
            for x in t.pictures.dropFirst(k) { let at = (x.lowerBound + 2048 + 32767) / 32768 * 32768; if at + 2048 < x.upperBound { return at } }
            return nil
        }
        if let seam = inside(plain, from: 60), let from = inside(twin, from: 30) {
            try save(plain.bytes[..<seam] + twin.bytes[from ..< twin.pictures.last!.upperBound], "IMG_0292.MOV")
            r = repair("IMG_0292.MOV", "IMG_0011.MOV", "IMG_0292_修好的.mov")
            bad = clean(r, "IMG_0292_修好的.mov")
            let before = count(plain, seam), behind = count(twin, twin.bytes.count, from: from)
            if case .success(let x) = r, x.badPictures > 0 || x.pictures != before + behind || x.gaps.count != 1 || !x.gaps[0].unsure
                || abs(x.gaps[0].at - Double(before) / 30) > 0.05 || !x.hasLoss { bad = "接缝前 \(before) 帧，后面 \(behind) 帧；\(x)" }
            check("iPhone ProRes：后面接着同样设置的另一段录像，接缝说得出来，撕开的那一帧不放进来", bad)
        } else { check("iPhone ProRes：后面接着同样设置的另一段录像，接缝说得出来，撕开的那一帧不放进来", false, "样本里没有够大的画面") }
        // ... and the other recording brings its own spare index along, while none of this recording's lies before the seam.  At the
        // places that index names, the start of this file holds other pictures: it is not this recording's.  So a reference is asked
        // for, and with one the seam is told as above.
        let indexed = try Take.phoneProRes(pro2, own: true, spares: [45, 90], seed: 59)
        if let seam = inside(plain, from: 20), seam < indexed.spares[0], indexed.pictures[0].lowerBound == plain.pictures[0].lowerBound {
            try save(plain.bytes[..<seam] + indexed.bytes[seam ..< indexed.spares[1]], "IMG_0342.MOV")
            let alone = repair("IMG_0342.MOV", nil, "不该有5.mov")
            r = repair("IMG_0342.MOV", "IMG_0011.MOV", "IMG_0342_修好的.mov")
            bad = reason(alone) == .reference ? clean(r, "IMG_0342_修好的.mov") : "没给参照视频时：" + said(alone)
            if bad == nil, case .success(let x) = r, x.method != .borders || x.badPictures > 0 || !x.gaps.contains(where: { $0.unsure }) || !x.hasLoss { bad = "\(x)" }
            check("iPhone ProRes：后面那段录像带着它自己的备用索引，不拿来修前面这段", bad)
        } else { check("iPhone ProRes：后面那段录像带着它自己的备用索引，不拿来修前面这段", false, "样本对不上") }
        // ... and the seam lies in the very first picture: no picture of this recording is left in front of it, the torn one goes, and
        // all that is in the new file may be the other recording.  Nobody may call that repaired because only a moment is missing.
        let head = plain.pictures[0], torn = (head.lowerBound + 2048 + 4095) / 4096 * 4096
        if torn + 2048 < head.upperBound, twin.pictures[0].lowerBound == head.lowerBound, twin.pictures[1].lowerBound > head.lowerBound + 32_768 {
            try save(plain.bytes[..<torn] + twin.bytes[torn ..< twin.pictures.last!.upperBound], "IMG_0422.MOV")
            r = repair("IMG_0422.MOV", "IMG_0011.MOV", "IMG_0422_修好的.mov")
            bad = clean(r, "IMG_0422_修好的.mov")
            let behind = count(twin, twin.bytes.count, from: torn)
            if case .success(let x) = r, x.badPictures > 0 || x.pictures != behind || x.lostAtStart <= 0 || x.lostAtStart >= RebuildReport.worthTelling
                || !x.startUnsure || !x.hasLoss || x.onlyTail { bad = "后面 \(behind) 帧；\(x)" }
            check("iPhone ProRes：第一帧就被撕开、后面全是同样设置的另一段录像，不说修好了", bad)
        } else { check("iPhone ProRes：第一帧就被撕开、后面全是同样设置的另一段录像，不说修好了", false, "样本对不上") }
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
        // The recording is there to its end, and a box follows its last piece of sound.  That piece holds more than the others: a
        // recorder that writes the sound a little behind the pictures writes all that is left when it stops.  No picture stood still.
        // (The program learns from the reference how far behind: it comes from the same kind of recorder.)
        let flushed = try Take.phoneProRes(pro, own: false, spares: [], late: 7200, seed: 60)
        try save(try Take.phoneProRes(pro2, own: false, spares: [], late: 7200, seed: 61).bytes, "IMG_参照_声音晚写.MOV")
        if let s = flushed.tables[1].chunks.last {
            var all = Array(flushed.bytes.prefix(Int(s.offset) + s.count * flushed.tables[1].frameBytes))
            all += [UInt8](repeating: 0, count: (16384 - all.count % 16384) % 16384)
            all += [0, 0, 16, 0] + Array("free".utf8) + [UInt8](repeating: 0, count: 4088)
            try save(all, "IMG_0372.MOV")
            r = repair("IMG_0372.MOV", "IMG_参照_声音晚写.MOV", "IMG_0372_修好的.mov")
            bad = own(r, flushed, "IMG_0372_修好的.mov") ?? clean(r, "IMG_0372_修好的.mov")
            if case .success(let x) = r, !x.stills.isEmpty || x.pictures != pro.samples.count || x.hasLoss || x.badSound > 0
                || abs(x.seconds - Double(x.pictures) / max(1, x.rate)) > 0.01 { bad = "\(x)" }
            check("iPhone ProRes：录到头的，最后一段声音比平时多，不说成画面停住", bad)
            // The same from an app that keeps a time code: its four bytes lie behind the last piece of sound, from the next border
            // on.  They are not sound: the repaired video has the pieces of sound of the recording and no more.
            var coded = Array(flushed.bytes.prefix(Int(s.offset) + s.count * flushed.tables[1].frameBytes))
            coded += [UInt8](repeating: 0, count: (16384 - coded.count % 16384) % 16384)
            coded += [0x00, 0x13, 0x0f, 0xb0] + [UInt8](repeating: 0, count: 16380)
            coded += [0, 0, 16, 0] + Array("free".utf8) + [UInt8](repeating: 0, count: 4088)
            try save(coded, "IMG_0373.MOV")
            r = repair("IMG_0373.MOV", "IMG_参照_声音晚写.MOV", "IMG_0373_修好的.mov")
            bad = own(r, flushed, "IMG_0373_修好的.mov") ?? clean(r, "IMG_0373_修好的.mov")
            if bad == nil, case .success(let x) = r, !x.stills.isEmpty || x.pictures != pro.samples.count || x.hasLoss || x.badSound > 0 { bad = "\(x)" }
            if bad == nil, let t = index("IMG_0373_修好的.mov")?.tracks.first(where: { $0.handler == "soun" })?.samples {
                if t.count != flushed.tables[1].count || t.chunks.last?.offset != s.offset || t.chunks.last?.count != s.count {
                    bad = "声音 \(t.count) 拍，最后一段 \(t.chunks.last.map { "\($0.offset) 起 \($0.count) 拍" } ?? "没有")；该是 \(flushed.tables[1].count) 拍，\(s.offset) 起 \(s.count) 拍"
                }
            } else if bad == nil { bad = "修好的文件里没有声音" }
            check("iPhone ProRes：录到头的，声音后面的时间码不当成声音", bad)
            // Another order, as two of the 17 real recordings with a time code have it: the last full piece of sound, the time code
            // at the next border, and what was left of the sound (here 1104 moments) at the border after that; then the box.
            let between = try Take.phoneProRes(pro, own: false, spares: [], late: 7200, codeBetween: (less: 0, rest: 1104), seed: 66)
            if between.tables[1].chunks.count >= 2, let z = between.tables[1].chunks.last, z.count == 1104,
               case let y = between.tables[1].chunks[between.tables[1].chunks.count - 2], Int(z.offset) >= Int(y.offset) + y.count * between.tables[1].frameBytes + 16384 {
                var both = Array(between.bytes.prefix(Int(z.offset) + z.count * between.tables[1].frameBytes))
                both += [UInt8](repeating: 0, count: (16384 - both.count % 16384) % 16384)
                both += [0, 0, 16, 0] + Array("free".utf8) + [UInt8](repeating: 0, count: 4088)
                try save(both, "IMG_0375.MOV")
                r = repair("IMG_0375.MOV", "IMG_参照_声音晚写.MOV", "IMG_0375_修好的.mov")
                bad = own(r, between, "IMG_0375_修好的.mov") ?? clean(r, "IMG_0375_修好的.mov")
                if bad == nil, case .success(let x) = r, !x.stills.isEmpty || x.pictures != pro.samples.count || x.hasLoss || x.badSound > 0 { bad = "\(x)" }
                if bad == nil, let t = index("IMG_0375_修好的.mov")?.tracks.first(where: { $0.handler == "soun" })?.samples {
                    let want = between.tables[1].chunks.suffix(2).map { "\($0.offset) 起 \($0.count) 拍" }, got = t.chunks.suffix(2).map { "\($0.offset) 起 \($0.count) 拍" }
                    if t.count != between.tables[1].count || t.chunks.count != between.tables[1].chunks.count || got != want {
                        bad = "声音 \(t.count) 拍、\(t.chunks.count) 段，最后两段 \(got)；该是 \(between.tables[1].count) 拍、\(between.tables[1].chunks.count) 段，最后两段 \(want)"
                    }
                } else if bad == nil { bad = "修好的文件里没有声音" }
                check("iPhone ProRes：录到头的，时间码夹在最后两段声音中间，也不当成声音", bad)
            } else {
                check("iPhone ProRes：录到头的，时间码夹在最后两段声音中间，也不当成声音", false, "样本对不上：\(between.tables[1].chunks.suffix(3).map { "\($0.offset) 起 \($0.count) 拍" })")
            }
            // The same with 2208 moments behind the time code (the other real one), and the sound ends 0.14 s before the pictures
            // (the recorder had less left to write): more sound is due behind the last picture than there is.  The place must
            // not be read as one long piece with silence in it (21 x 1104 moments would fit, nearer to what is due than the
            // 14 + 2 that are there): that piece would hold the time code and 0.1 s of nothing in front of the last piece of sound.
            let scant = try Take.phoneProRes(pro, own: false, spares: [], codeBetween: (less: 6 * 1104, rest: 2 * 1104), seed: 67)
            if scant.tables[1].chunks.count >= 2, let z = scant.tables[1].chunks.last, z.count == 2 * 1104,
               case let y = scant.tables[1].chunks[scant.tables[1].chunks.count - 2], Int(z.offset) >= Int(y.offset) + y.count * scant.tables[1].frameBytes + 16384 {
                var both = Array(scant.bytes.prefix(Int(z.offset) + z.count * scant.tables[1].frameBytes))
                both += [UInt8](repeating: 0, count: (16384 - both.count % 16384) % 16384)
                both += [0, 0, 16, 0] + Array("free".utf8) + [UInt8](repeating: 0, count: 4088)
                try save(both, "IMG_0376.MOV")
                r = repair("IMG_0376.MOV", "IMG_参照_别的声音.MOV", "IMG_0376_修好的.mov")
                bad = own(r, scant, "IMG_0376_修好的.mov") ?? clean(r, "IMG_0376_修好的.mov")
                if bad == nil, case .success(let x) = r, !x.stills.isEmpty || x.pictures != pro.samples.count || x.hasLoss || x.badSound > 0 { bad = "\(x)" }
                if bad == nil, let t = index("IMG_0376_修好的.mov")?.tracks.first(where: { $0.handler == "soun" })?.samples {
                    let want = scant.tables[1].chunks.suffix(2).map { "\($0.offset) 起 \($0.count) 拍" }, got = t.chunks.suffix(2).map { "\($0.offset) 起 \($0.count) 拍" }
                    if t.count != scant.tables[1].count || t.chunks.count != scant.tables[1].chunks.count || got != want {
                        bad = "声音 \(t.count) 拍、\(t.chunks.count) 段，最后两段 \(got)；该是 \(scant.tables[1].count) 拍、\(scant.tables[1].chunks.count) 段，最后两段 \(want)"
                    }
                } else if bad == nil { bad = "修好的文件里没有声音" }
                check("iPhone ProRes：录到头的，时间码夹在中间、声音又比画面短的，不读成一长段声音", bad)
            } else {
                check("iPhone ProRes：录到头的，时间码夹在中间、声音又比画面短的，不读成一长段声音", false, "样本对不上：\(scant.tables[1].chunks.suffix(3).map { "\($0.offset) 起 \($0.count) 拍" })")
            }
            // A short recording (three pieces of sound), learned from a reference that was stopped in the middle of a half second:
            // none of the reference's pieces is as long as the last one here.  Behind the last picture up to twice the longest one
            // is believed.  (In a longer recording the piece is also found on the way that looks for a picture that stood still.)
            let group = max(1, Int((24_000 / (Double(pro.samples[0].lasting) / Double(pro.track.timescale) * 48_000)).rounded()))
            let short = try Take.phoneProRes(pro2.first((pro2.samples.count / group - 1) * group + group / 2), own: false, spares: [], late: 7200, seed: 64)
            let brief = try Take.phoneProRes(pro.first(3 * group), own: false, spares: [], late: 7200, seed: 65)
            try save(short.bytes, "IMG_参照_声音晚写_短.MOV")
            if let e = brief.tables[1].chunks.last, let longest = short.tables[1].chunks.map(\.count).max(), e.count > longest + 1104, brief.tables[1].chunks.count == 3 {
                var few = Array(brief.bytes.prefix(Int(e.offset) + e.count * brief.tables[1].frameBytes))
                few += [UInt8](repeating: 0, count: (16384 - few.count % 16384) % 16384)
                few += [0, 0, 16, 0] + Array("free".utf8) + [UInt8](repeating: 0, count: 4088)
                try save(few, "IMG_0374.MOV")
                r = repair("IMG_0374.MOV", "IMG_参照_声音晚写_短.MOV", "IMG_0374_修好的.mov")
                bad = own(r, brief, "IMG_0374_修好的.mov") ?? clean(r, "IMG_0374_修好的.mov")
                if bad == nil, case .success(let x) = r, !x.stills.isEmpty || x.pictures != 3 * group || x.hasLoss || x.badSound > 0 { bad = "\(x)" }
                if bad == nil, let t = index("IMG_0374_修好的.mov")?.tracks.first(where: { $0.handler == "soun" })?.samples {
                    if t.count != brief.tables[1].count || t.chunks.last?.count != e.count { bad = "声音 \(t.count) 拍，最后一段 \(t.chunks.last?.count ?? 0) 拍；该是 \(brief.tables[1].count) 拍，最后一段 \(e.count) 拍" }
                } else if bad == nil { bad = "修好的文件里没有声音" }
                check("iPhone ProRes：录到头的，最后一段声音比那段好的里哪一段都长，也整段认出来", bad)
            } else {
                check("iPhone ProRes：录到头的，最后一段声音比那段好的里哪一段都长，也整段认出来", false,
                      "样本对不上：\(brief.tables[1].chunks.map(\.count))；参照 \(short.tables[1].chunks.map(\.count))")
            }
        } else {
            check("iPhone ProRes：录到头的，最后一段声音比平时多，不说成画面停住", false, "样本里没有声音")
            check("iPhone ProRes：录到头的，声音后面的时间码不当成声音", false, "样本里没有声音")
            check("iPhone ProRes：录到头的，时间码夹在最后两段声音中间，也不当成声音", false, "样本里没有声音")
            check("iPhone ProRes：录到头的，时间码夹在中间、声音又比画面短的，不读成一长段声音", false, "样本里没有声音")
            check("iPhone ProRes：录到头的，最后一段声音比那段好的里哪一段都长，也整段认出来", false, "样本里没有声音")
        }
        // The phone's own camera, stopped: the last piece of sound is as long as what was left to write (any length), and the notes
        // follow it.  Only the index is gone.  Every moment of the sound is found, and no note is played as sound.
        //  - the data ends behind the notes;
        //  - a box follows them (in a real recording: its own spare index, when that one cannot be used).
        // (21 x 1104 - 800 moments: none of the usual lengths fits into the zeros behind it, as in half of the real recordings.)
        try stoppedChecks(pro, moments: 21 * 1104 - 800, seed: 62, files: ["IMG_0382", "IMG_0392"],
                          names: ["iPhone ProRes：录到头的，最后一段声音不管多长都整段认出来，后面的附注不当成声音", "iPhone ProRes：录到头、后面还跟着一块别的数据的，最后一段声音也整段认出来"])
        // (22 x 1104 - 800 moments: the next usual length, 22 x 1104, fits as well, as in the other half of the real recordings -
        // its end lies in the zeros behind the notes.  Taken, it would have 800 moments too many, the last ones of the second
        // track read from the padding and the notes.)
        try stoppedChecks(pro, moments: 22 * 1104 - 800, seed: 63, files: ["IMG_0402", "IMG_0412"],
                          names: ["iPhone ProRes：录到头的，平常的长度凑巧也放得下，最后一段声音照样不多认", "iPhone ProRes：录到头、后面还跟着一块别的数据的，平常的长度凑巧也放得下，最后一段声音照样不多认"])
    }

    /// A recording of the phone's own camera that was stopped, with a last piece of sound of so many moments: once with the data
    /// ending behind the notes, once with a box behind them (the reference is IMG_0011.MOV).
    func stoppedChecks(_ pro: Take.Takes, moments: Int, seed: UInt64, files: [String], names: [String]) throws {
        var r: Mended
        var bad: String?
        var names = names
        let stopped = try Take.phoneProRes(pro, own: true, spares: [], stopped: moments, seed: seed)
        if let end = dataEnd(stopped), let a = stopped.tables[1].chunks.last, let a2 = stopped.tables[2].chunks.last, a.count % 1104 != 0 {
            var boxed = Array(stopped.bytes.prefix(end))
            boxed += [UInt8](repeating: 0, count: (16384 - boxed.count % 16384) % 16384)
            boxed += [0, 0, 16, 0] + Array("free".utf8) + [UInt8](repeating: 0, count: 4088)
            for (name, bytes) in [(files[0], Array(stopped.bytes.prefix(end))), (files[1], boxed)] {
                try save(bytes, name + ".MOV")
                r = repair(name + ".MOV", "IMG_0011.MOV", name + "_修好的.mov")
                bad = own(r, stopped, name + "_修好的.mov") ?? clean(r, name + "_修好的.mov")
                if bad == nil, case .success(let x) = r, x.method != .borders || x.pictures != pro.samples.count || x.hasLoss || x.badSound > 0 || !x.stills.isEmpty
                    || x.silentEnd >= 0.1 { bad = "\(x)" }
                if bad == nil, let m = index(name + "_修好的.mov"), m.tracks.filter({ $0.handler == "soun" }).count == 2 {
                    // the last piece of each sound track: where it is in the recording, and all of it
                    let sounds = m.tracks.filter { $0.handler == "soun" }
                    for (t, c) in [(1, a), (2, a2)] where bad == nil {
                        let s = sounds[t - 1].samples
                        if s.count != stopped.tables[t].count || s.chunks.last?.offset != c.offset || s.chunks.last?.count != c.count {
                            bad = "第 \(t) 条声音：\(s.count) 拍，最后一段 \(s.chunks.last.map { "\($0.offset) 起 \($0.count) 拍" } ?? "没有")；该是 \(stopped.tables[t].count) 拍，\(c.offset) 起 \(c.count) 拍"
                        }
                    }
                } else if bad == nil { bad = "修好的文件里没有两条声音" }
                check(names.removeFirst(), bad)
            }
        } else { for n in names { check(n, false, "样本对不上") } }
    }

    /// where the data of a made-up recording ends: its index follows there
    func dataEnd(_ t: Take) -> Int? {
        var p = 0
        while p + 8 <= t.bytes.count {
            let n = Int(mb32(t.bytes, p))
            guard n >= 8 else { return nil }
            if Array(t.bytes[p + 4 ..< p + 8]) == Array("mdat".utf8) { return p + n }
            p += n
        }
        return nil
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
        // the spare index says that every picture lasts for days: what the later parts add is not believed
        var mad = Array(usual.bytes.prefix(last))
        let trex = Array("trex".utf8)
        if let at = (usual.spares[0] - 20_000 ..< usual.spares[0] - 24).first(where: { Array(usual.bytes[$0 ..< $0 + 4]) == trex }) {
            mad.replaceSubrange(at + 16 ..< at + 20, with: [0x10, 0, 0, 0])
        }
        try save(mad, "IMG_0092.MOV")
        let r9 = repair("IMG_0092.MOV", nil, "IMG_0092_修好的.mov")
        if case .success(let x) = r9 { check("iPhone：备用索引里的时间不像话，那几份就不算数", mad != Array(usual.bytes.prefix(last)) && x.pictures == 45 && x.seconds < 3 && x.lostAtEnd > 0, "\(x)") }
        else { check("iPhone：备用索引里的时间不像话，那几份就不算数", false, said(r9)) }
        let behind = count(usual, last, from: usual.spares[1])
        if case .success(let x) = r {
            // (worked out from the bytes that are left: about right, between half and twice the time)
            check("iPhone 普通视频：最后一份备用索引后面少了多久，说得出来", x.lostAtEnd > Double(behind) / 60 && x.lostAtEnd < Double(behind) / 15 && x.holes == 0, "后面有 \(behind) 帧；\(x)")
        } else { check("iPhone 普通视频：最后一份备用索引后面少了多久，说得出来", false, said(r)) }
        // the third of four parts of the spare index is damaged: only what it stands for is lost
        let parts = try Take.phone(shots, sound, spares: [30, 60, 90, 120], seed: 35)
        var torn = Array(parts.bytes.prefix(parts.spares[3]))
        noise(&torn, parts.spares[2] - 400 ..< parts.spares[2] - 200)
        try save(torn, "IMG_0032.MOV")
        r = repair("IMG_0032.MOV", nil, "IMG_0032_修好的.mov")
        if case .success(let x) = r {
            check("iPhone 普通视频：备用索引坏了一份，只少那一份管的画面，也说后面可能是别的录像", x.method == .own && x.pictures == 90 && x.gaps.count == 1
                  && abs(x.gaps[0].at - 2) < 0.1 && abs(x.gaps[0].lost - 1) < 0.2 && x.gaps[0].unsure, "\(x)")
        } else { check("iPhone 普通视频：备用索引坏了一份，只少那一份管的画面，也说后面可能是别的录像", false, said(r)) }
        // behind its second part another recording goes on, with parts of its own spare index that have the next numbers
        let alien = try Take.phone(try Self.pictures(d, "画面_手机_2.mov", 5, 23, modern, w, h, inOrder: false), sound2, spares: [35, 70, 105], seed: 36)
        try save(parts.bytes[..<parts.spares[1]] + alien.bytes[alien.spares[0] ..< alien.spares[2]], "IMG_0042.MOV")
        r = repair("IMG_0042.MOV", nil, "IMG_0042_修好的.mov")
        var bad = own(r, parts, "IMG_0042_修好的.mov") ?? clean(r, "IMG_0042_修好的.mov")
        // (70 pictures of the other recording follow: how long that is, is worked out from the bytes)
        if case .success(let x) = r, x.pictures != 60 || x.lostAtEnd < 0.7 { bad = "\(x)" }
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
        // behind what the last part does not name any more, the file is empty
        try save(usual.bytes.prefix(last) + [UInt8](repeating: 0, count: 3_000_000), "IMG_0072.MOV")
        r = repair("IMG_0072.MOV", nil, "IMG_0072_修好的.mov")
        if case .success(let x) = r {
            check("iPhone：文件后面一大截是空的，算作没修出来", x.blankAtEnd && x.blank > 3 && x.lostAtEnd > x.blank && x.pictures == 90 && !x.tailIsEmpty, "\(x)")
        } else { check("iPhone：文件后面一大截是空的，算作没修出来", false, said(r)) }
        // ... and right behind the last part: then nothing but emptiness is missing
        try save(usual.bytes.prefix(usual.spares[1]) + [UInt8](repeating: 0, count: 3_000_000), "IMG_0102.MOV")
        r = repair("IMG_0102.MOV", nil, "IMG_0102_修好的.mov")
        if case .success(let x) = r {
            check("iPhone：最后一份备用索引后面全是空的，就只说是空的", x.tailIsEmpty && x.lostAtEnd > 3 && x.pictures == 90 && x.holes == 0, "\(x)")
        } else { check("iPhone：最后一份备用索引后面全是空的，就只说是空的", false, said(r)) }
        // its own first part is gone, and another recording's lies further back in the file: what that one names is somewhere else
        try save(usual.bytes.prefix(usual.pictures[20].lowerBound) + rnd.bytes(300_000) + alien.bytes.prefix(alien.spares[0]), "IMG_0242.MOV")
        let seen = try ClipLook.of(p("IMG_0242.MOV"))
        r = repair("IMG_0242.MOV", nil, "不该有5.mov")
        check("iPhone：自己的备用索引没了，文件里躺着别的录像的那一份：不拿来用", !seen.spareIndex && reason(r) == .reference, "\(seen)；\(said(r))")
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
