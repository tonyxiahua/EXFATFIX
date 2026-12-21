import Foundation
import Darwin

extension SelfTest {
    private typealias Mended = Swift.Result<RebuildReport, RebuildError>

    /// The cameras untrunc cannot help: recordings like those of DJI and iPhones are made, cut, repaired with IndexRebuild, and
    /// compared piece by piece with what was there.
    func rebuildChecks(framecheck: String) throws -> [TestScene.Check] {
        let d = try dir("4_修视频", "重建索引")
        func p(_ n: String) -> String { (d as NSString).appendingPathComponent(n) }
        var checks: [TestScene.Check] = []
        func check(_ what: String, _ ok: Bool, _ detail: String = "") { checks.append(TestScene.Check(what, ok, ok ? "" : detail)) }
        func save(_ b: some Sequence<UInt8>, _ name: String) throws { try Data(b).write(to: URL(fileURLWithPath: p(name))) }
        func repair(_ broken: String, _ reference: String?, _ fixed: String) -> Mended {
            do { return .success(try IndexRebuild(broken: p(broken), reference: reference.map(p), output: p(fixed)).run()) } catch let e as RebuildError { return .failure(e) } catch {
                return .failure(RebuildError(.read, "\(error)"))
            }
        }
        func reason(_ r: Mended) -> RebuildError.Reason? { if case .failure(let e) = r { return e.reason }; return nil }
        func said(_ r: Mended) -> String { switch r { case .success(let x): return "\(x)"; case .failure(let e): return "\(e.reason)：\(e.message)" } }
        /// repaired as it should be: the right way, nothing missing, every piece in its place
        func exact(_ r: Mended, _ way: RebuildReport.Method, _ take: SampleRecording, _ fixed: String, cut: Int, upTo: Int? = nil) -> String? {
            guard case .success(let x) = r, x.method == way, x.holes == 0, x.badSound == 0, upTo != nil || x.lostAtEnd == 0 else { return said(r) }
            return take.differs(p(fixed), cut: cut, upTo: upTo)
        }
        func clean(_ r: Mended, _ fixed: String) -> String? {
            guard case .success(let x) = r else { return said(r) }
            let (opened, errors, frames) = decoded(framecheck, p(fixed))
            return opened && errors == 0 && frames == x.pictures ? nil : "错误 \(errors)，\(frames) / \(x.pictures) 帧"
        }

        // ---- pictures and sound
        say(.video, "录几段像 DJI 和 iPhone 那样的视频")
        let w = 960, h = 540
        func pictures(_ name: String, _ seconds: Int, _ seed: UInt64, _ hevc: Bool, w: Int = w, h: Int = h, inOrder: Bool = true) throws -> SampleRecording.Takes {
            try SampleFiles.movie(p(name), mp4: false, seconds: seconds, seed: seed, codec: hevc ? .hevc : .h264, width: w, height: h, inOrder: inOrder)
            return try SampleRecording.Takes(p(name), "vide")
        }
        // (a Mac without an encoder for H.265 is tested with H.264 alone)
        let modern = (try? pictures("画面_H265.mov", 6, 3, true))
        let one = try modern ?? pictures("画面_H264.mov", 6, 3, false), other = try pictures("画面_2.mov", 5, 4, modern != nil)
        let small = try pictures("画面_小.mov", 5, 5, modern != nil, w: 640, h: 360)
        try SampleFiles.aac(p("声音.m4a"), seconds: 6, seed: 6)
        try SampleFiles.aac(p("声音_2.m4a"), seconds: 5, seed: 7)
        let sound = try SampleRecording.Takes(p("声音.m4a"), "soun"), sound2 = try SampleRecording.Takes(p("声音_2.m4a"), "soun")

        // ---- DJI
        let take = try SampleRecording.dji(one, sound, width: w, height: h, rate: 30, seed: 11)
        let cut = take.bytes.count * 7 / 10
        try save(take.bytes.prefix(cut), "DJI_0002_D.MP4")
        try save(try SampleRecording.dji(other, sound2, width: w, height: h, rate: 30, seed: 12).bytes, "DJI_0001_D.MP4")
        try save(try SampleRecording.dji(small, sound2, width: 640, height: 360, rate: 30, seed: 13).bytes, "DJI_0003_D.MP4")
        let sha = fileSHA(p("DJI_0002_D.MP4"))
        let look = try ClipLook.of(p("DJI_0002_D.MP4"))
        check("DJI：认得出相机、画面大小和帧率", look.head?.kind == .dji && look.head?.camera == "DJI Test Cam 4" && look.head?.width == w && look.head?.height == h
              && look.head?.rate == 30 && look.head?.hevc == (modern != nil) && !look.spareIndex, "\(look)")
        let found = look.head.flatMap { ClipLook.reference(for: p("DJI_0002_D.MP4"), $0) }
        check("DJI：在旁边找到设置一样的参照视频", found == p("DJI_0001_D.MP4"), found ?? "没找到")
        say(.video, "修 DJI 的")
        check("DJI：没有参照视频时说要一段", reason(repair("DJI_0002_D.MP4", nil, "不该有1.mp4")) == .reference)
        check("DJI：参照视频设置不一样时说出来", reason(repair("DJI_0002_D.MP4", "DJI_0003_D.MP4", "不该有2.mp4")) == .settings)
        var r = repair("DJI_0002_D.MP4", "DJI_0001_D.MP4", "DJI_修好的.mp4")
        var bad = exact(r, .groups, take, "DJI_修好的.mp4", cut: cut)
        check("DJI：断点前的画面、声音和记录都在，位置分毫不差", bad == nil, bad ?? "")
        bad = clean(r, "DJI_修好的.mp4")
        check("DJI：修好的逐帧检查没有错误", bad == nil, bad ?? "")
        check("DJI：坏视频本身没有被改动", sha != nil && sha == fileSHA(p("DJI_0002_D.MP4")))
        if modern != nil {
            let old = try SampleRecording.dji(try pictures("画面_H264.mov", 5, 8, false), sound, width: w, height: h, rate: 30, seed: 14)
            let at = old.bytes.count * 6 / 10
            try save(old.bytes.prefix(at), "DJI_0012_D.MP4")
            try save(try SampleRecording.dji(try pictures("画面_H264_2.mov", 5, 9, false), sound2, width: w, height: h, rate: 30, seed: 15).bytes, "DJI_0011_D.MP4")
            r = repair("DJI_0012_D.MP4", "DJI_0011_D.MP4", "DJI_H264_修好的.mp4")
            bad = exact(r, .groups, old, "DJI_H264_修好的.mp4", cut: at) ?? clean(r, "DJI_H264_修好的.mp4")
            check("DJI：H.264 的也修得好", bad == nil, bad ?? "")
        }
        var torn = Array(take.bytes.prefix(cut))
        var rnd = TestScene.RNG(s: 99)
        let hole = cut * 4 / 10
        torn.replaceSubrange(hole ..< hole + 300_000, with: rnd.bytes(300_000))
        try save(torn, "DJI_0022_D.MP4")
        r = repair("DJI_0022_D.MP4", "DJI_0001_D.MP4", "DJI_中间坏了_修好的.mp4")
        if case .success(let x) = r, let s = take.steps(p("DJI_中间坏了_修好的.mp4"), behind: hole + 300_000) {
            check("DJI：中间被盖掉一段，后面的照样找回来", x.holes == 1 && s.pictures == x.pictures && s.foreign == 0 && s.pictures + 45 > take.tables[0].chunks.filter { $0.offset < cut }.count, "\(x)，\(s)")
            check("DJI：坏的那段之后，声音和画面对得上", s.usual < 0.03 && s.worst < 0.06, "\(s)")
            // (30 pictures a second; the numbers of those before and behind the hole are known)
            let here = take.tables[0].chunks, before = here.filter { $0.offset < hole }.count, gone = here.filter { $0.offset < cut }.count - x.pictures
            check("DJI：说得出坏的是哪一段、有多长", x.gaps.count == 1 && abs(x.gaps[0].at - Double(before) / 30) < 0.1 && abs(x.gaps[0].lost - Double(gone) / 30) < 0.5,
                  "\(x.gaps)，前面有 \(before) 帧，少了 \(gone) 帧")
        } else { check("DJI：中间被盖掉一段，后面的照样找回来", false, said(r)) }
        // a hole that reaches behind the last picture that can be shown without the ones before: there the new file ends
        let all = take.tables[0].chunks, keys = (take.tables[0].keys ?? []).map { Int($0) }
        if keys.count > 3, all.count > keys[3] + 20 {
            let from = Int(all[20].offset), to = Int(all[keys[3] + 2].offset)
            torn = Array(take.bytes.prefix(Int(all[keys[3] + 20].offset)))
            torn.replaceSubrange(from ..< to, with: rnd.bytes(to - from))
            try save(torn, "DJI_0052_D.MP4")
            r = repair("DJI_0052_D.MP4", "DJI_0001_D.MP4", "DJI_坏了一大段_修好的.mp4")
            bad = clean(r, "DJI_坏了一大段_修好的.mp4")
            if case .success(let x) = r, x.pictures < 19 || x.pictures > 20 || x.holes > 0 || x.lostAtEnd < 1 { bad = "\(x)" }
            check("DJI：坏了一大段，后面又没有完整画面，就停在坏之前", bad == nil, bad ?? "")
        } else { check("DJI：坏了一大段，后面又没有完整画面，就停在坏之前", false, "样片的关键画面太少：\(keys)") }
        // the start is gone: in one copy what the camera says about itself, in the other the first bytes of the file, too
        for (from, name, what) in [(512, "DJI_0032_D", "开头被盖掉"), (0, "DJI_0042_D", "连文件头都没了")] {
            torn = Array(take.bytes.prefix(cut))
            torn.replaceSubrange(from ..< 40_000, with: rnd.bytes(40_000 - from))
            try save(torn, name + ".MP4")
            let blind = try ClipLook.of(p(name + ".MP4"))
            check("DJI：\(what)，看不出是什么相机，也能试出这个办法行", !blind.rebuilds && IndexRebuild.canTry(p(name + ".MP4"), with: p("DJI_0001_D.MP4")), "\(blind)")
            r = repair(name + ".MP4", "DJI_0001_D.MP4", name + "_修好的.mp4")
            bad = clean(r, name + "_修好的.mp4")
            if case .success(let x) = r {
                let gone = take.tables[0].chunks.filter({ $0.offset < cut }).count - x.pictures
                if gone > 45 || abs(x.lostAtStart - Double(gone) / 30) > 0.5 { bad = "少了 \(gone) 帧；\(x)" }
            }
            check("DJI：\(what)，从下一个能看的地方修起", bad == nil, bad ?? "")
        }

        // ---- iPhone
        say(.video, "修 iPhone 的")
        try SampleFiles.movie(p("画面_ProRes.mov"), mp4: false, seconds: 5, seed: 20, codec: .proRes422, width: 640, height: 360)
        try SampleFiles.movie(p("画面_ProRes_2.mov"), mp4: false, seconds: 4, seed: 21, codec: .proRes422, width: 640, height: 360)
        let pro = try SampleRecording.Takes(p("画面_ProRes.mov"), "vide"), pro2 = try SampleRecording.Takes(p("画面_ProRes_2.mov"), "vide")
        // (1) with a spare index after 1.5 and 3 seconds, cut after four: what comes behind the last one is found, too
        let spared = try SampleRecording.phoneProRes(pro, own: false, spares: [45, 90], silentAt: 6, seed: 31)
        let at = spared.spares[1] + (spared.bytes.count - spared.spares[1]) / 2
        try save(spared.bytes.prefix(at), "IMG_0002.MOV")
        let phone = try ClipLook.of(p("IMG_0002.MOV"))
        check("iPhone ProRes：认得出，也看得到里面的备用索引", phone.head?.kind == .prores && phone.head?.width == 640 && phone.spareIndex, "\(phone)")
        r = repair("IMG_0002.MOV", nil, "IMG_0002_修好的.mov")
        bad = exact(r, .own, spared, "IMG_0002_修好的.mov", cut: at) ?? clean(r, "IMG_0002_修好的.mov")
        check("iPhone ProRes：照备用索引修，后面没写进索引的也找回来", bad == nil, bad ?? "")
        // (2) cut before the first one
        let plain = try SampleRecording.phoneProRes(pro, own: true, spares: [], silentAt: 3, seed: 32), end = plain.bytes.count * 6 / 10
        try save(plain.bytes.prefix(end), "IMG_0012.MOV")
        try save(try SampleRecording.phoneProRes(pro2, own: true, spares: [], seed: 33).bytes, "IMG_0011.MOV")
        check("iPhone ProRes：没有备用索引时说要参照视频", reason(repair("IMG_0012.MOV", nil, "不该有3.mov")) == .reference)
        r = repair("IMG_0012.MOV", "IMG_0011.MOV", "IMG_0012_修好的.mov")
        bad = exact(r, .borders, plain, "IMG_0012_修好的.mov", cut: end) ?? clean(r, "IMG_0012_修好的.mov")
        check("iPhone ProRes：照参照视频修，断点前的画面和声音都在", bad == nil, bad ?? "")
        check("别的相机的参照视频：不拿来乱修", reason(repair("IMG_0012.MOV", "DJI_0001_D.MP4", "不该有4.mov")) != nil
              && !IndexRebuild.canTry(p("DJI_0032_D.MP4"), with: p("IMG_0011.MOV")))
        // (3) the usual video of a phone: pictures stored in another order than they are shown
        let shots = try pictures("画面_手机.mov", 5, 22, modern != nil, inOrder: false)
        let usual = try SampleRecording.phone(shots, sound, spares: [45, 90], seed: 34)
        let last = usual.spares[1] + (usual.bytes.count - usual.spares[1]) / 2
        try save(usual.bytes.prefix(last), "IMG_0022.MOV")
        r = repair("IMG_0022.MOV", nil, "IMG_0022_修好的.mov")
        bad = exact(r, .own, usual, "IMG_0022_修好的.mov", cut: last, upTo: usual.spares[1]) ?? clean(r, "IMG_0022_修好的.mov")
        check("iPhone 普通视频：照备用索引修，一帧不差", bad == nil, bad ?? "")
        // (4) the third of four parts of the spare index is damaged: only what it stands for is lost
        let parts = try SampleRecording.phone(shots, sound, spares: [30, 60, 90, 120], seed: 35)
        torn = Array(parts.bytes.prefix(parts.spares[3]))
        torn.replaceSubrange(parts.spares[2] - 400 ..< parts.spares[2] - 200, with: rnd.bytes(200))
        try save(torn, "IMG_0032.MOV")
        r = repair("IMG_0032.MOV", nil, "IMG_0032_修好的.mov")
        if case .success(let x) = r {
            check("iPhone 普通视频：备用索引坏了一份，只少那一份管的画面", x.method == .own && x.pictures == 90 && x.gaps.count == 1 && abs(x.gaps[0].at - 2) < 0.1, "\(x)")
        } else { check("iPhone 普通视频：备用索引坏了一份，只少那一份管的画面", false, said(r)) }

        // ---- nothing half done is left
        let made = (try? fm.contentsOfDirectory(atPath: d)) ?? []
        check("修不了的时候不留下空文件", !made.contains { $0.hasPrefix("不该有") }, "\(made.filter { $0.hasPrefix("不该有") })")
        var before = rlimit()
        getrlimit(RLIMIT_FSIZE, &before)
        let old = signal(SIGXFSZ, SIG_IGN)
        var less = before
        less.rlim_cur = 1 << 20                             // to the program that is like a disk that takes no more
        setrlimit(RLIMIT_FSIZE, &less)
        r = repair("DJI_0002_D.MP4", "DJI_0001_D.MP4", "写不下的.mp4")
        setrlimit(RLIMIT_FSIZE, &before)
        signal(SIGXFSZ, old)
        check("重建索引写不进去：停下来，也不留半个文件", reason(r) == .write && !fm.fileExists(atPath: p("写不下的.mp4")), said(r))
        return checks
    }
}
