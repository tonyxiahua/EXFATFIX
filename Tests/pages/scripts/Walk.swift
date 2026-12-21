import SwiftUI
import AppKit
import ExFATCore

/// What a person can do, in any order, and what can happen to the disks meanwhile; after every step the page is held against what is true.
/// Name: x_walk_NUMBER (the number decides what happens).  Phase "again": the app was gone, and is opened again.
struct WalkMemo: Codable {
    var x: UInt64 = 0, n = 0
    var extra: [String: String] = [:]
    var names: [String: String] = [:]
    var settled = false
    var aside: [[String]] = []
    var disks: [[String]] = []
    var texts: [String] = []
    var go = false
    var image = "", inJob = false, used: UInt64 = 104_857_600
    /// The disk was used at another computer, and no check has been made since: what the last one had found.
    var before: String?
    /// When a file was taken out of a copy (see `uptime`): the app sees that at the next last look.
    var moved: Double?
}

@MainActor final class Walk {
    let seed: UInt64, name: String
    var image: String { get { m.image } set { m.image = newValue } }
    var m = WalkMemo()
    let memo = R + "/walk.json"
    let uuidDisk = uuidA
    var s: VolumeState!
    let closed: [String]
    let isLocked: Bool
    var isDead = false

    init() {
        seed = UInt64(what.split(separator: "_").last!)!
        let images = ["drop", "problems", "mixed", "grown", "drop", "trash", "base", "drop"], image = images[Int(seed) % images.count]
        name = image.uppercased()
        m.image = image
        closed = ["drop": ["Win0", "Win1", "Win2", "Win3"], "problems": ["Win"], "mixed": ["Wedding"], "grown": ["Wedding", "Untitled", "FromWindows"], "trash": [".Trashes"]][image] ?? []
        isLocked = (seed / 8) % 2 == 1
        m.x = seed &* 0x9E37_79B9_7F4A_7C15 &+ 0x1234_5678_9ABC
        m.names = [uuidT: "T", uuidU: "U"]
    }

    func r(_ n: Int) -> Int { m.x ^= m.x << 13; m.x ^= m.x >> 7; m.x ^= m.x << 17; return Int(m.x % UInt64(n)) }
    func save() { try! JSONEncoder().encode(m).write(to: URL(fileURLWithPath: memo)) }

    // MARK: the world

    var top: String { mountPoint(name) }
    func isIn(_ uuid: String) -> Bool { plugged.contains { $0.uuid == uuid } }
    /// Where the files of a target lie, plugged in or not.
    func place(_ uuid: String) -> String { plugged.first { $0.uuid == uuid }.map { mountPoint($0.name) } ?? shelf(uuid, "") }
    func gaps() -> [String] { var g: [String] = []; withoutFaults { g = missing(image, isDead ? [place(uuidU)] : [place(uuidT), place(uuidU)]) }; return g }
    func setFaults(_ more: String...) {
        let base = closed.map { "refuse \(name == "TRASH" ? 1 : 22) \(top)/\($0)" } + (isLocked ? ["locked"] : [])
        faults((base + m.extra.keys.sorted().map { m.extra[$0]! } + more).joined(separator: "\n"))
    }
    func files(_ d: String) -> [String] {
        var f: [String] = []
        withoutFaults { f = (fm.subpaths(atPath: d) ?? []).filter { ($0.hasSuffix(".mov") || $0.hasSuffix(".JPG")) && !$0.contains("记录") }.sorted() }
        return f
    }

    // MARK: what is held against the truth

    static let noWay = ["在访达中显示", "看清单", "看问题清单", "看拷贝的清单", "看读出来的清单", "换格式", "看拷贝", "看拷贝进度", "返回", "先看怎么换", "还是要看怎么换", "打开磁盘工具", "打开系统设置", "看过了"]
    func offers() -> [StepButton] {
        let p = Seen.shown(s)
        return (p.buttons + p.more + p.rows.flatMap { $0.buttons }).filter { $0.enabled }
    }
    var lastLine = ""

    func claims(_ after: String) {
        guard !s.isBusy else { print("   (busy)"); return }
        let g = gaps()
        let at = s.step
        _ = Seen.counts(every: 0)
        // (they are not counted more often than every twenty times as long as that takes)
        if s.isSafe, let t = s.basis?.counted { let end = Date().addingTimeInterval(10); while uptime() - t.at <= 20 * t.took + 0.1 && Date() < end { wait(0.1) } }
        s.countAgain(); wait(0.1)
        let end = Date().addingTimeInterval(15)
        while s.counting != nil && Date() < end { wait(0.05) }
        Seen.ready(s)
        s.go(.save)
        let p = Seen.shown(s), t = p.title, text = Seen.text(s), green = s.isSafe, tick = s.mark(.save) == .done
        let ways = offers().map { $0.title }.filter { !Self.noWay.contains($0) }
        lastLine = "\(t) | missing \(g.count) | \(tick ? "tick" : "-") | \(green ? "GREEN" : "open") | now \(s.currentStep) | \(p.key)"
        print("   [\(m.n)] after \(after): \(lastLine)")
        func wrong(_ w: String) { failed += 1; print("  WRONG \(w) after \(after): missing \(g.prefix(4)) (\(g.count)) | T \(isIn(uuidT) ? "in" : "away") U \(isIn(uuidU) ? "in" : "away") | \(text)") }
        // (what came to the disk elsewhere, the app cannot know before it has looked at it again: the last look is for that)
        if let b = m.before, (s.report?.contentKey ?? "") != b { m.before = nil }
        if let t = m.moved, min(s.basis?.counted?.at ?? 0, s.extractJob.map { $0.stats.files > 0 ? $0.counted?.at ?? 0 : .infinity } ?? .infinity) > t { m.moved = nil }
        let isUnseen = m.before != nil || m.moved != nil
        if isUnseen {
            if !g.isEmpty && green { wrong("GREEN") }
        } else if !m.settled && !g.isEmpty {
            if t.hasPrefix("都拷好了") || t.hasPrefix("能救的都拷好了") { wrong("ALL-WELL") }
            if green { wrong("GREEN") }
            if tick { wrong("TICK") }
            // (the disk that is gone for good can have it: the page says that it is not plugged in)
            var all = g
            if isDead { withoutFaults { all = missing(image, [place(uuidT), place(uuidU)]) } }
            if text.contains("上有一份完整的拷贝") && !all.isEmpty { wrong("COMPLETE-ELSEWHERE") }
            let hidden = Set((s.report?.hidden ?? []).map { $0.path })
            if t.hasPrefix("第 1 段做完了") && g.contains(where: hidden.contains) || t == "读出来了，校验全部一致" { wrong("TITLE") }
        }
        if let r = t.range(of: "还差 [0-9]+", options: .regularExpression), let n = Int(t[r].dropFirst(3)), n != g.count { print("   NUMBER says \(n), missing \(g.count): \(t)") }
        if !g.isEmpty && s.isHere && ways.isEmpty && !s.isWeighing && p.extra == .none { wrong("NO-WAY") }
        if !g.isEmpty && !m.settled && !isUnseen && s.isHere && p.buttons.contains(where: { $0.main && $0.title == "换格式" }) { wrong("MAIN-IS-FORMAT") }
        // the page of the last step, too: it has to say what is open
        s.go(.format)
        if !s.isOpen(.format) { s.step = at; return }
        let f = Seen.text(s)
        if !g.isEmpty && !m.settled && (!isUnseen && f.hasPrefix("抹掉之前，再看一眼") || f.hasPrefix("这块盘以后接")) { wrong("FORMAT-PAGE <\(f.prefix(60))>") }
        s.step = at
    }

    // MARK: what is done

    static let real = ["再试没拷好的", "再拷一次", "全部重拷", "读出来", "再读一次", "接着读", "再输一次密码", "先拷其余的", "再体检一次", "再看一眼", "开始体检", "体检一下", "再试一次"]
    func isReal(_ b: StepButton) -> Bool { b.title == "接着拷" || Self.real.contains { b.title.hasPrefix($0) } }

    /// Something has been started: let it run, or stop it, or pull a disk out.
    func run(_ what: String, _ fate: Int) {
        if fate > 0 {
            // (slow, so that there is time)
            setFaults("slow Volumes/\(name)/ 250", "slow _Mac看不到的文件/ 60", "rawslow 15")
            wait(0.3 + Double(r(12)) * 0.12)
            if s.isBusy {
                if fate == 3 {
                    print("   … the app is gone in the middle of it")
                    m.go = true; m.inJob = true; m.texts = []; m.n += 1
                    leave()
                }
                if fate == 1 { print("   … stopped"); s.check.stop(); s.copyJob?.stop(); s.extractJob?.stop() } else {
                    let u = [uuidT, uuidU, uuidDisk][r(3)]
                    if isIn(u) { print("   … \(u == uuidT ? "T" : u == uuidU ? "U" : "the disk") is pulled out"); pull(u)
                        wait(1.5)
                        if u == uuidDisk && s.isBusy {
                            if r(3) > 0 { print("   … and plugged in again"); putIn(u) } else { print("   … stopped"); s.check.stop(); s.copyJob?.stop(); s.extractJob?.stop() }
                        }
                    }
                }
            }
        }
        waitFor(what) { s.isBusy }
        setFaults()
        Seen.ready(s)
    }
    func leave() -> Never {
        m.disks = plugged.map { [$0.name, $0.image, $0.uuid, "\($0.used)", "\($0.size)", $0.fs] }
        save()
        crash()
    }
    func pull(_ u: String) {
        if u == uuidDisk { m.used = plugged.first { $0.uuid == u }!.used; unplug(name) } else { unplug(m.names[u]!) }
    }
    func putIn(_ u: String) {
        if u == uuidDisk { plug(name, image, used: m.used); looksAgain(); if let x = Seen.find(name) { s = x } } else { plugTarget(m.names[u]!, uuid: u) }
    }
    /// Everything goes there, as with the button “开始拷”.
    func saveTo(_ u: String, _ fate: Int) {
        let f = folder(place(u))
        s.step = 2
        setFaults(fate > 0 ? "slow Volumes/\(name)/ 250" : "")
        s.save(to: f, at: CopyJob.place(in: f, source: s.volume), mode: .full, trash: true)
        run("save", fate)
    }
    func readTo(_ u: String, _ fate: Int) {
        s.step = 3
        s.startExtract(to: folder(place(u)))
        run("read out", fate)
    }
    func target() -> String? { let t = [uuidT, uuidU].filter(isIn); return t.isEmpty ? nil : t[r(t.count)] }

    /// One thing that the person does, or that happens.
    func step() -> String {
        let fate = [0, 0, 0, 0, 0, 1, 2, 3][r(8)]
        _ = Seen.canAskForPassword(r(5) == 0 ? "no" : "yes")
        switch r(24) {
        case 0 ..< 11:
            // a button of the page that the app shows now, or of one of the others
            s.step = nil
            if r(3) == 0 { let g = Stage.allCases.filter { s.isOpen($0) }; s.go(g[r(g.count)]) }
            Seen.ready(s)
            let p = Seen.shown(s)
            if p.key == "where" || p.extra == .targets {
                guard s.isHere, let u = target() else { return "nothing (no target)" }
                print("-- everything to \(m.names[u]!) (fate \(fate))"); saveTo(u, fate); return "everything to \(m.names[u]!)"
            }
            let b = offers()
            if let x = b.first(where: { $0.title.hasPrefix("换个地方拷") }), x.enabled, r(5) == 0, let u = target() {
                print("-- somewhere else: \(m.names[u]!) (fate \(fate))"); saveTo(u, fate); return "somewhere else: \(m.names[u]!)"
            }
            if let x = b.first(where: { $0.title.hasPrefix("换个地方读") }), x.enabled, r(3) == 0, let u = target() {
                print("-- read out somewhere else: \(m.names[u]!) (fate \(fate))"); readTo(u, fate); return "read out somewhere else: \(m.names[u]!)"
            }
            if let x = b.first(where: { $0.title.hasPrefix("选个文件夹") }), x.enabled, r(2) == 0, let u = target() {
                let isRead = p.key == "readEnded"
                print("-- choose a folder: \(m.names[u]!), \(isRead ? "read-out" : "copy") (fate \(fate))")
                if isRead { readTo(u, fate) } else { saveTo(u, fate) }
                return "choose a folder: \(m.names[u]!)"
            }
            var c = b.filter(isReal)
            if r(12) == 0, let x = b.first(where: { $0.title == "看过了" }) { print("-- 看过了"); m.settled = true; x.run(); return "看过了" }
            if let x = c.first(where: { $0.main }), r(2) == 0 { c = [x] }
            guard !c.isEmpty else { return "nothing (\(p.title): \(b.map { $0.title }))" }
            let x = c[r(c.count)]
            print("-- “\(x.title)” on “\(p.title)” (fate \(fate))")
            if fate > 0 { setFaults("slow Volumes/\(name)/ 250", "rawslow 15") }
            let n = s.currentStep; if n == 2 || n == 3 { s.step = n }
            x.run()
            run(x.title, fate)
            return "“\(x.title)”"
        case 11:
            print("-- another check (fate \(fate))")
            guard s.isHere else { return "nothing" }
            s.startCheck(); run("check", fate); return "another check"
        case 12, 13:
            let out = [uuidT, uuidU, uuidDisk].filter { !isIn($0) }
            let u = !out.isEmpty && r(3) > 0 ? out[r(out.count)] : [uuidT, uuidU, uuidDisk][r(3)]
            print("-- \(isIn(u) ? "pull out" : "plug in") \(u == uuidDisk ? name : m.names[u]!)")
            let was = isIn(u); if was { pull(u) } else { putIn(u) }
            looksAgain(); wait(0.5)
            return "\(was ? "pulled out" : "plugged in") \(u == uuidDisk ? name : m.names[u]!)"
        case 14:
            let f = files(top)
            guard isIn(uuidDisk), !f.isEmpty else { return "nothing" }
            if m.extra["file"] != nil { m.extra["file"] = nil; print("-- that file can be read again") } else {
                let x = f[r(f.count)]
                m.extra["file"] = r(2) == 0 ? "refuse 13 \(top)/\(x)" : "bad Volumes/\(name)/\(x) 4096 4096"
                print("-- from now on: \(m.extra["file"]!.suffix(60))")
            }
            setFaults(); return "a file that the Mac cannot read, or can again"
        case 15:
            guard image == "drop" else { return "nothing" }
            if m.extra["raw"] != nil { m.extra["raw"] = nil; print("-- that spot can be read again") } else {
                let o = offsets("drop"); m.extra["raw"] = "raw 5 \(o[r(o.count)]) 262144"
                print("-- from now on: \(m.extra["raw"]!)")
            }
            setFaults(); return "a spot of the disk that cannot be read, or can again"
        case 16:
            if let a = m.aside.popLast() {
                print("-- put back \(a[1].suffix(40))")
                withoutFaults { let to = place(a[0]) + "/" + a[1]; if !fm.fileExists(atPath: to) { try? fm.createDirectory(atPath: (to as NSString).deletingLastPathComponent, withIntermediateDirectories: true); _ = rename(a[2], to) } }
            } else {
                guard let u = target() else { return "nothing" }
                let f = files(place(u)); guard !f.isEmpty else { return "nothing" }
                let x = f[r(f.count)], to = R + "/aside/\(m.n)_\(r(1000))"
                print("-- taken out of \(m.names[u]!): \(x.suffix(50))")
                withoutFaults { _ = folder(R + "/aside"); precondition(rename(place(u) + "/" + x, to) == 0) }
                m.aside.append([u, x, to])
                m.moved = uptime()
            }
            looksAgain(); wait(1); return "a file of the copy moved"
        case 17:
            guard isIn(uuidDisk) else { return "nothing" }
            print("-- macOS writes a little to the disk")
            used(name, more: Int64(cluster)); looksAgain(); return "a little written"
        case 19:
            // used at another computer
            guard isIn(uuidDisk), image == "drop" || image == "base", r(2) == 0 else { return "nothing" }
            let new = image == "drop" ? "drop2" : "later"
            print("-- \(name) is used at another computer: \(new)")
            become(name, new, more: 9 * Int64(cluster)); image = new
            m.before = s.report?.contentKey ?? ""
            if new == "drop2" { withoutFaults { mkdir(top + "/Win3", 0o755) } }
            pull(uuidDisk); wait(0.3); putIn(uuidDisk); looksAgain(); wait(0.5)
            return "use at another computer"
        case 20:
            guard let u = target() else { return "nothing" }
            if m.extra["full"] != nil { m.extra["full"] = nil; print("-- there is room again") } else { m.extra["full"] = "full Volumes/\(m.names[u]!)/"; print("-- \(m.names[u]!) is full") }
            setFaults(); return "a full disk, or not any more"
        case 21:
            guard let u = target() else { return "nothing" }
            let f = files(place(u)); guard !f.isEmpty else { return "nothing" }
            if m.extra["flip"] != nil { m.extra["flip"] = nil; print("-- reads are right again") } else {
                let x = f[r(f.count)]; m.extra["flip"] = "flip Volumes/\(m.names[u]!)/\(x)"; print("-- what is read of it on \(m.names[u]!) is wrong from now on: \(x.suffix(40))")
            }
            setFaults(); return "a copy that does not read as it was written, or does again"
        case 18:
            let u = [uuidT, uuidU][r(2)]
            guard isIn(u) else { return "nothing" }
            let old = m.names[u]!, new = old.hasSuffix("2") ? String(old.dropLast()) : old + "2"
            print("-- \(old) is called \(new) now")
            renameDisk(old, new); m.names[u] = new; looksAgain(); wait(0.5); return "\(old) renamed"
        default:
            // the app is closed, and opened again
            print("-- the app is closed")
            m.go = true
            return "quit"
        }
    }

    /// The person who does what the page puts forward: the main button of the page that the app shows by itself.
    func followPage(_ to: String) -> [String] {
        var done: [String] = [], seen: [String: Int] = [:]
        s.step = nil
        while done.count < 24 {
            looksAgain()
            Seen.ready(s)
            if s.isSafe { break }
            let p = Seen.shown(s), sign = p.key + p.title + "\(gaps().count)" + (p.buttons.last?.title ?? "")
            seen[sign, default: 0] += 1
            if seen[sign]! > 3 { done.append("LOOP at “\(p.title)”"); break }
            if p.extra == .targets || p.key == "where" { done.append("开始拷"); saveTo(to, 0); s.step = nil; continue }
            guard let b = p.buttons.last(where: { $0.main && $0.enabled }) else {
                // (no main button: what the lines offer)
                // (the disk with what was read out is away: it is asked for, and the other way is beside that)
                if p.buttons.contains(where: { $0.enabled && $0.title.hasPrefix("换个地方读") }) { done.append("换个地方读…"); readTo(to, 0); s.step = nil; continue }
                if let x = p.rows.flatMap({ $0.buttons }).first(where: { $0.enabled && $0.title != "看过了" }) { done.append("(\(x.title))"); x.run(); waitFor(x.title) { s.isBusy }; continue }
                if p.key != "ended" && s.currentStep != 4 { s.go(.save) } else if let x = p.buttons.first(where: { $0.enabled && isReal($0) }) { done.append(x.title); x.run(); waitFor(x.title) { s.isBusy }; s.step = nil; continue }
                done.append("STUCK at “\(p.title)”"); break
            }
            if b.title.hasPrefix("选个文件夹") { done.append(b.title); if p.key == "readEnded" { readTo(to, 0) } else { saveTo(to, 0) }; s.step = nil; continue }
            done.append(b.title)
            if Seen.outside.contains(b.title) { break }
            let n = s.currentStep
            if isReal(b) && (n == 2 || n == 3) { s.step = n }
            b.run()
            waitFor(b.title) { s.isBusy }
            if isReal(b) { s.step = nil }
        }
        return done
    }

    func go() {
        if phase == "again" {
            m = try! JSONDecoder().decode(WalkMemo.self, from: Data(contentsOf: URL(fileURLWithPath: memo)))
            setFaults()
            for d in m.disks { plug(d[0], d[1], uuid: d[2], used: UInt64(d[3])!, size: UInt64(d[4])!, fs: d[5], quiet: true) }
            AppModel.shared.refresh(); wait(1)
        } else {
            setFaults()
            plug(name, image); plugTarget("T", uuid: uuidT); plugTarget("U", uuid: uuidU)
        }
        s = state(name)
        if phase == "again" {
            looksAgain(); wait(1); Seen.ready(s)
            s.go(.save)
            let now = Seen.text(s)
            if m.inJob { print("   the page after the app was gone in the middle: \(now.prefix(300))") }
            m.inJob = false
            if !m.texts.isEmpty && now != m.texts[0] { print("   OTHER after the app was opened again:\n      was: \(m.texts[0])\n      is:  \(now)") }
            claims("opening the app again")
            m.go = false; m.n += 1
        } else if r(6) > 0 { check(s); claims("the first check") }
        var idle = 0
        while m.n < 14 && idle < 60 {
            let w = step()
            if m.go {
                if s == nil { break }
                Seen.ready(s)
                s.go(.save)
                m.texts = [Seen.text(s)]
                if !isIn(uuidDisk) { m.go = false; m.n += 1; continue }                 // (nothing to see then)
                leave()
            }
            if w.hasPrefix("nothing") { idle += 1; continue }
            claims(w)
            m.n += 1
        }
        save()
        finish()
    }

    /// All that was in the way is over.  Does the page lead to the end?
    func finish() {
        print("-- the end: nothing is in the way any more")
        m.extra = [:]
        _ = Seen.canAskForPassword("yes")
        setFaults()
        for u in [uuidDisk, uuidT, uuidU] where !isIn(u) { putIn(u) }
        looksAgain(); wait(1); Seen.ready(s)
        claims("putting everything in")
        // every third: one of the targets is gone for good
        if seed % 3 == 0, !gaps().isEmpty || seed % 2 == 0 {
            isDead = true
            print("-- T is gone for good")
            unplug(m.names[uuidT]!); looksAgain(); wait(0.5)
            s.go(.save); Seen.ready(s)
            print("   page: " + Seen.text(s))
            if offers().contains(where: { $0.title.hasPrefix("换个地方拷") }) && !gaps().isEmpty { print("-- 换个地方拷… → \(m.names[uuidU]!)"); saveTo(uuidU, 0); claims("everything to U") }
        }
        let done = followPage(uuidU)
        print("   followed the page:", done)
        Seen.ready(s)
        let g = gaps()
        s.go(.save)
        let text = Seen.text(s)
        if !g.isEmpty && !m.settled {
            failed += 1
            print("  WRONG END the page does not lead to a copy of everything: missing \(g.prefix(5)) (\(g.count)), \(s.isSafe ? "GREEN" : "open") | \(text)")
            for q in s.openPoints { print("      open: \(q.text)") }
            // another way?
            for w in ["再试没拷好的", "再读一次", "读出来", "再体检一次"] {
                s.go(.save)
                guard !gaps().isEmpty, let b = offers().first(where: { $0.title.hasPrefix(w) }) else { continue }
                b.run(); waitFor(w) { s.isBusy }; Seen.ready(s)
                print("      “\(b.title)”: missing \(gaps().count)")
            }
        } else if !s.isSafe && !m.settled { print("   NOT GREEN at the end: \(s.openPoints.map { $0.text }) | \(text)") } else { passed += 1 }
    }
}
