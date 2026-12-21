import SwiftUI
import AppKit
import WebKit
import ExFATCore

/// Development aid: shows the pages without anyone clicking, and takes pictures of them.  Does nothing unless EXFATDOCTOR_SNAPSHOT is set.
/// (design/new_ui_screens/tools/shoot_pages.sh and shoot_tools.sh use it.)
///
/// which page
///   EXFATDOCTOR_SNAPSHOT=DIR              save pictures of the window in DIR, then quit
///   EXFATDOCTOR_SELECT=NAME|video|media|guide|toolbox|selftest   the disk, the tool or the window to show
///   EXFATDOCTOR_STEP=N                    the step of a disk's page: 1 体检, 2 拷出来, 3 the same, with what the Mac cannot see, 4 换格式
///                                         (on the video page 0 is the check of one video)
///   EXFATDOCTOR_CHOICE=mac|windows        the answer in 换格式
///   EXFATDOCTOR_SHEET=copy                choose another folder, though there is a copy
///   EXFATDOCTOR_DETAILS=1                 the column with the technical details is open
///   EXFATDOCTOR_EXPAND=1                  what can be unfolded is unfolded, and the whole report is open (with DETAILS)
///   EXFATDOCTOR_WRONG=1                   show how the Mac goes wrong
///   EXFATDOCTOR_TB_GROUP / _TB_QUERY / _TB_OPEN=a|b / _TB_PRINT=a|b   what the toolbox shows, and the commands that it would copy
/// made-up disks and work; nothing is read from them, and nothing is written
///   EXFATDOCTOR_EXTRA=DEVICE|NAME|BYTES[|FSTYPE[|FREE]][;...]   lists a disk that is not there, or an attached test image
///   EXFATDOCTOR_ONLY_EXTRA=1              only these, not the disks that are really there
///   EXFATDOCTOR_RISKY=NAME                treat that disk as an affected exFAT disk
///   EXFATDOCTOR_REPORT=FILE               what a check of the disk has found
///   EXFATDOCTOR_DEMO=KIND[:SHARE]         what is being done with it (see `pose`)
///   EXFATDOCTOR_TARGET=NAME               the disk that its files go to
/// real work
///   EXFATDOCTOR_ACTION=check | copy:DIR | extract:DIR    start that on the disk
///   EXFATDOCTOR_ACTION=repair | repair-other | vcheck:FILE      on the video page: start the repair (and after it the other way, when
///                                         the page offers it), or check FILE
///   EXFATDOCTOR_ACTION=mcheck | mcheck-deep | selftest   start the file check, or the self-test
///   EXFATDOCTOR_VIDEO=BROKEN|REFERENCE|FOLDER   for the video page; any part may be empty
///   EXFATDOCTOR_MEDIA=FOLDER|FOLDER       for the file check
///   EXFATDOCTOR_SPEED=auto|full|duty|pause, EXFATDOCTOR_SPEED_LATER=SECONDS:MODE   how fast the copy goes, at first and later
///   EXFATDOCTOR_REPORTS=DIR, EXFATDOCTOR_TOOLBOX=DIR, EXFATDOCTOR_HELPERS=DIR   where things are instead of in their usual place
/// the pictures
///   EXFATDOCTOR_AT=2,8,20                 seconds after the start (default 3)
///   EXFATDOCTOR_PAGES=N                   at the last time, also scroll down for N pictures in all
///   EXFATDOCTOR_LOOK=light|dark|both      (default light)
///   EXFATDOCTOR_SIZE=980x650              of the window
///   EXFATDOCTOR_STILL=1                   nothing moves
///   EXFATDOCTOR_OLD=1                     without what macOS 13 has not got
enum DevHarness {
    static let env = ProcessInfo.processInfo.environment
    static let active = env["EXFATDOCTOR_SNAPSHOT"] != nil
    private static func has(_ k: String) -> Bool { active && env["EXFATDOCTOR_" + k] != nil }
    static var openMore: Bool { has("EXPAND") }
    static var step: Int? { active ? env["EXFATDOCTOR_STEP"].flatMap { Int($0) } : nil }
    static var formatChoice: FormatTarget? { active ? env["EXFATDOCTOR_CHOICE"].flatMap { FormatTarget(rawValue: $0) } : nil }
    /// What a disk's page shows is made up: nobody must look whether it is so.
    static let poses = has("DEMO") || has("REPORT")
    static let isStill = has("STILL")
    static func wrongPlace(on name: String) -> Bool { has("WRONG") && env["EXFATDOCTOR_SELECT"] == name }

    // MARK: made-up disks

    /// Those of EXFATDOCTOR_EXTRA that are not there.
    static let madeUp: [MountedVolume] = extra.filter { !FileManager.default.fileExists(atPath: $0.device) }

    private static let extra: [MountedVolume] = !active ? [] : (env["EXFATDOCTOR_EXTRA"] ?? "").split(separator: ";").compactMap { e in
        let p = e.split(separator: "|", omittingEmptySubsequences: false).map(String.init)
        guard p.count >= 3, let n = UInt64(p[2]), p[0].hasPrefix("/dev/disk") else { return nil }
        let fs = p.count > 3 && !p[3].isEmpty ? p[3] : "exfat", free = p.count > 4 ? UInt64(p[4]) ?? 0 : 0
        return MountedVolume(mountPoint: FileManager.default.fileExists(atPath: p[0]) ? p[0] : "/Volumes/" + p[1], device: p[0], rawDevice: "/dev/r" + p[0].dropFirst(5), fsType: fs,
                             name: p[1], totalBytes: n, freeBytes: free, readOnly: true, risk: fs != "exfat" ? .notExFAT : n + (1 << 30) >= sixteenTiB ? .exfatLarge : .exfatSmall)
    }

    static func adjust(_ vols: inout [MountedVolume]) {
        guard active else { return }
        if env["EXFATDOCTOR_ONLY_EXTRA"] != nil { vols.removeAll() }
        vols += extra
        if let r = env["EXFATDOCTOR_RISKY"], let i = vols.firstIndex(where: { $0.name == r }) { vols[i].risk = .exfatLarge }
    }

    // MARK: made-up work

    /// EXFATDOCTOR_DEMO: the page as it is in the middle of something, or after it, without any of it having happened.
    ///   password, scan                           the check;  recheck: made once more, it did not get to its end
    ///   read, readPassword, readVerify           the first part of 拷出来;  refused, readStopped: it did not get to its end
    ///   copy, paused, gone, again                the second part, going on, paused, without its disk, and going over it again;  verify
    ///   stopped, full, forbidden, holes          how a copy can end;  next: the Mac could not see all of it;  unchecked: it was made without a check
    ///   readFailed, readGone, settle             what was read out is not all there, or not any more; or somebody has to look at it
    ///   done, open, look, looking, safe          all is there; what is still to be done before it is erased; the last look; it can be erased
    private static func pose(_ s: VolumeState, _ m: AppModel) {
        func file(_ k: String) -> Data? { env[k].flatMap { try? Data(contentsOf: URL(fileURLWithPath: $0)) } }
        let r = file("EXFATDOCTOR_REPORT").flatMap { try? JSONDecoder().decode(CheckReport.self, from: $0) }, v = s.volume
        let d = (env["EXFATDOCTOR_DEMO"] ?? "").split(separator: ":").map(String.init), kind = d.first ?? "", q = d.count > 1 ? Double(d[1]) ?? 0.4 : 0.4
        let goal = m.volumes.first { $0.name == env["EXFATDOCTOR_TARGET"] } ?? m.volumes.filter { $0.id != v.id }.max { $0.freeBytes < $1.freeBytes } ?? v
        let target = Target(uuid: goal.uuid, mount: goal.mountPoint), top = goal.mountPoint + "/" + v.name, all = v.usedBytes
        let hidden = r?.totals.hiddenFiles ?? 0, hiddenBytes = max(r?.totals.hiddenBytes ?? 0, 1), files = (r?.canBeSaved ?? 128_403) - hidden, fresh = Date().addingTimeInterval(-93_600)

        func copied(_ how: KeptDisk.How, _ q: Double, code: Int32 = 0, message: String? = nil, lacks: CopyGaps? = CopyGaps(), change: (inout CopyStats, inout VerifyStats) -> Void = { _, _ in }) -> CopyJob {
            var c = CopyStats(), y = VerifyStats()
            c.bytesCopied = UInt64(Double(all) * q)
            c.filesCopied = Int(Double(files) * q)
            c.pass = 1
            if how == .finished { y.ok = files; y.filesTotal = files; y.bytes = all; y.bytesTotal = all }
            change(&c, &y)
            return CopyJob(KeptDisk.Copy(id: UUID(), source: v, files: top, log: top + "_拷贝记录", target: target, key: r?.key, trash: true, mode: "auto", expected: all, began: fresh,
                                         ended: how == .running ? nil : Date(), how: how, code: code, message: message, copy: Numbers(c), verify: Numbers(y), lacks: lacks))
        }
        func readOut(_ how: KeptDisk.How, _ q: Double, message: String? = nil, look: Int = 0, change: (inout ExtractStats, inout VerifyStats) -> Void = { _, _ in }) -> ExtractJob {
            var x = ExtractStats(), y = VerifyStats()
            x.filesTotal = hidden; x.bytesTotal = hiddenBytes; x.hidden = hidden
            x.files = Int(Double(hidden) * q); x.bytes = UInt64(Double(hiddenBytes) * q); x.notes = look
            change(&x, &y)
            let isOver = how == .finished
            return ExtractJob(KeptDisk.ReadOut(id: UUID(), source: v, files: top + "_Mac看不到的文件", log: top + "_Mac看不到的文件_记录", target: target, key: r?.key, how: how,
                                               code: isOver ? x.failed + x.damaged > 0 ? 1 : 0 : nil, verifyCode: isOver ? 0 : nil, message: message,
                                               stats: Numbers(x), verify: Numbers(y), toLookAt: look, otherProblems: 0))
        }
        let then = VolumeState.NextCopy(place: JobPlace(files: top, log: top + "_拷贝记录"), mode: .auto, trash: true), read = hidden > 0 ? readOut(.finished, 1) : nil
        func running(_ j: CopyJob, _ state: CopyJob.State = .copying, part: Int = 0, mode: SpeedMode = .auto, wait: CopyJob.Wait? = nil) -> CopyJob {
            if part == 1 { j.verify.ok = Int(Double(files) * q); j.verify.filesTotal = files; j.verify.bytesTotal = all; j.verify.bytes = UInt64(Double(all) * q) }
            j.pose(state, part: part, rate: 182e6, left: Double(all - min(j.doneBytes, all)) / 182e6, mode: mode, wait: wait)
            return j
        }
        func reading(_ e: ExtractJob, _ state: ExtractJob.State = .extracting, part: Int = 0) -> ExtractJob {
            if part == 1 { e.verify.ok = Int(Double(hidden) * q); e.verify.filesTotal = hidden; e.verify.bytesTotal = hiddenBytes; e.verify.bytes = UInt64(Double(hiddenBytes) * q) }
            e.pose(state, part: part)
            return e
        }
        switch kind {
        case "password": s.pose(nil); s.check.pose(.waitingForPassword, 0)
        case "scan": s.pose(nil); s.check.pose(.running, q, detail: "已读 \(counted(9_184)) 个文件夹，\(counted(Int(128_403 * q))) 个项目")
        case "recheck": s.pose(r); s.check.pose(.failed("这块盘断开了：接回来以后再来一次"), 0)
        case "read": s.pose(r, readOut: reading(readOut(.running, q)), next: then)
        case "readPassword": s.pose(r, readOut: reading(readOut(.running, 0), .waitingForPassword), next: then)
        case "readVerify": s.pose(r, readOut: reading(readOut(.running, 1), .verifying, part: 1), next: then)
        case "refused": s.pose(r, readOut: readOut(.failed, 0, message: ExtractJob.noPassword), next: then)
        case "readStopped": s.pose(r, readOut: readOut(.stopped, q), next: then)
        case "copy": s.pose(r, copy: running(copied(.running, q)), readOut: read)
        case "paused": s.pose(r, copy: running(copied(.running, q), mode: .pause), readOut: read)
        case "gone": s.pose(r, copy: running(copied(.running, q), wait: .disk), readOut: read); s.left()
        case "again": s.pose(r, copy: running(copied(.running, q) { c, _ in c.pass = 2; c.filesFailed = 2; c.filesDamaged = 1; c.dirsFailed = 3 }), readOut: read)
        case "verify": s.pose(r, copy: running(copied(.running, 1), .verifying, part: 1), readOut: read)
        case "stopped": s.pose(r, copy: copied(.stopped, q), readOut: read)
        case "full": s.pose(r, copy: copied(.failed, q, message: "目标盘写满了：No space left on device"), readOut: read)
        case "forbidden": s.pose(r, copy: copied(.failed, 0, message: "读不了要拷的盘：EPERM"), readOut: read, isClosed: true)
        case "holes": s.pose(r, copy: copied(.finished, 1, code: 1, lacks: nil) { c, y in c.filesFailed = 2; c.filesDamaged = 3; c.problems = 5; y.mismatch = 1; y.problems = 1 }, readOut: read)
        case "next": s.pose(r, copy: copied(.finished, 1, code: 1, lacks: nil) { c, _ in c.notShown = hidden; c.problems = hidden })
        case "readFailed": s.pose(r, copy: copied(.finished, 1), readOut: readOut(.finished, 1) { x, _ in x.failed = 2; x.damaged = 1; x.files -= min(3, x.files) })
        case "readGone": s.pose(r, copy: copied(.finished, 1), readOut: read); s.extractJob?.found = .gone
        case "settle": s.pose(r, copy: copied(.finished, 1), readOut: readOut(.finished, 1, look: 2))
        case "unchecked": s.pose(nil, copy: copied(.finished, 1, code: 1, lacks: nil) { c, _ in c.dirsFailed = 3; c.problems = 3 })
        case "done", "look": s.pose(r, copy: copied(.finished, 1), readOut: read)
        case "open": s.pose(r, copy: copied(.finished, 1, code: 1, lacks: nil) { c, y in c.filesDamaged = 3; c.problems = 3; y.mismatch = 1; y.problems = 1 }, readOut: readOut(.stopped, q))
        case "looking", "safe": s.pose(r, copy: copied(.finished, 1), readOut: read, last: kind == "safe" ? 1 : q)
        default: s.pose(r)
        }
        s.step = step
    }

    // MARK: -

    static func run() {
        guard let dir = env["EXFATDOCTOR_SNAPSHOT"] else { return }
        NSApp.setActivationPolicy(.accessory)
        let sel = env["EXFATDOCTOR_SELECT"] ?? "guide", id = ["guide", "toolbox", "selftest"].contains(sel) ? sel : "main"
        let times = (env["EXFATDOCTOR_AT"] ?? "3").split(separator: ",").compactMap { Double($0) }
        let looks = ["both": ["light", "dark"], "dark": ["dark"]][env["EXFATDOCTOR_LOOK"] ?? ""] ?? ["light"], pages = Int(env["EXFATDOCTOR_PAGES"] ?? "1") ?? 1
        dress(looks[0])
        hide()
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
            let m = AppModel.shared
            m.take(mountedVolumes())
            show(sel, m)
            DispatchQueue.main.async(execute: hide)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.4, execute: hide)
        }
        for (k, t) in times.enumerated() {
            DispatchQueue.main.asyncAfter(deadline: .now() + max(1.5, t)) {
                for w in NSApp.windows where w.isVisible && w.styleMask.contains(.titled) { wake(w) }
                // (the title bar is drawn anew only when something about it changes)
                dress(looks[0] == "dark" ? "light" : "dark")
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { dress(looks[0]) }
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 1 + t) {
                let isLast = k == times.count - 1, name = "\(safeFileName(sel))_t\(Int(t))"
                func take(_ n: Int) {
                    guard n < looks.count else { return isLast ? quit() : dress(looks[0]) }
                    if n > 0 { dress(looks[n]) }
                    DispatchQueue.main.asyncAfter(deadline: .now() + (n > 0 ? 0.8 : 0)) {
                        snap(id, dir, name + (looks[n] == "dark" ? "_dark" : ""), pages: isLast ? pages : 1) { take(n + 1) }
                    }
                }
                take(0)
            }
        }
    }

    private static func dress(_ look: String) { NSApp.appearance = NSAppearance(named: look == "dark" ? .darkAqua : .aqua) }

    private static func quit() {
        // an open sheet would keep the app from quitting (also while it is on its way out)
        for w in NSApp.windows {
            w.preventsApplicationTerminationWhenModal = false
            if let s = w.attachedSheet { w.endSheet(s) }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { NSApp.terminate(nil) }
    }

    /// Where a window is out of the way, but not gone: two points of it are in the corner of a screen.  (macOS 27 draws the veil that belongs
    /// under the title bar over the whole list at the left when a window is nowhere on a screen, and macOS gives no picture of it then.)
    private static func corner(_ s: CGSize) -> CGPoint {
        let f = NSScreen.screens.max { $0.frame.maxX < $1.frame.maxX }?.frame ?? .zero
        return CGPoint(x: f.maxX - 2, y: f.minY - s.height + 2)
    }

    /// Every window is out of the way, and does not remember where it is.
    private static func hide() {
        free()
        let size = (env["EXFATDOCTOR_SIZE"] ?? "").split(separator: "x").compactMap { Double($0) }
        for w in NSApp.windows where w.isVisible && w.sheetParent == nil && w.styleMask.contains(.titled) {
            w.setFrameAutosaveName("")
            let isMain = w.identifier?.rawValue.hasPrefix("main") ?? false
            let s = size.count == 2 ? CGSize(width: size[0], height: size[1]) : isMain ? CGSize(width: 980 + (has("DETAILS") ? 232 : 0), height: 650) : w.frame.size
            w.setFrame(NSRect(origin: corner(s), size: s), display: true)
        }
    }

    /// macOS would bring back a window of which so little can be seen.
    private static func free() {
        for w in NSApp.windows {
            guard let c: AnyClass = object_getClass(w), freed.insert(NSStringFromClass(c)).inserted else { continue }
            let keep = imp_implementationWithBlock({ _, r, _ in r } as @convention(block) (AnyObject, NSRect, NSScreen?) -> NSRect), place = #selector(NSWindow.constrainFrameRect(_:to:))
            if let m = class_getInstanceMethod(c, place) { class_replaceMethod(c, place, keep, method_getTypeEncoding(m)) }
        }
    }
    private static var freed = Set<String>()

    /// A window that is not in front is drawn in grey.  (Not before it has been laid out: macOS 27 then draws the veil that belongs under the
    /// title bar over the whole list at the left.)
    private static func wake(_ w: NSWindow) {
        guard let c: AnyClass = object_getClass(w), woken.insert(NSStringFromClass(c)).inserted else { return }
        let yes = imp_implementationWithBlock({ _ in true } as @convention(block) (AnyObject) -> Bool)
        for s in ["isKeyWindow", "isMainWindow", "hasKeyAppearance", "_hasKeyAppearance", "_hasActiveAppearance", "hasMainAppearance", "_hasMainAppearance"] { class_replaceMethod(c, NSSelectorFromString(s), yes, "B@:") }
    }
    private static var woken = Set<String>()

    private static func show(_ sel: String, _ m: AppModel) {
        let action = env["EXFATDOCTOR_ACTION"] ?? ""
        switch sel {
        case "video":
            startVideoPage(m.video, action)
            m.selection = .videoRepair
        case "media":
            if let f = env["EXFATDOCTOR_MEDIA"] { m.media.take(f.split(separator: "|").map { URL(fileURLWithPath: String($0)) }) }
            m.media.deep = action == "mcheck-deep"
            if action.hasPrefix("mcheck") { m.media.start() }
            m.selection = .mediaCheck
        case "selftest":
            if action == "selftest" { m.selfTest.start() }
            m.openWindow(sel)
        case "toolbox":
            m.toolbox.group = env["EXFATDOCTOR_TB_GROUP"]
            m.toolbox.query = env["EXFATDOCTOR_TB_QUERY"] ?? ""
            if let o = env["EXFATDOCTOR_TB_OPEN"] { m.toolbox.open = Set(o.split(separator: "|").map(String.init)) }
            for f in (env["EXFATDOCTOR_TB_PRINT"] ?? "").split(separator: "|").map(String.init) {
                if let t = m.toolbox.index?.tools.first(where: { $0.file == f }) { print(m.toolbox.command(t)) }
            }
            m.openWindow(sel)
        default:
            guard let st = m.disks.first(where: { $0.volume.name == sel }) else { return m.openWindow("guide") }
            m.selection = .volume(st.id)
            if poses { pose(st, m) }
            if action == "check" { st.startCheck() } else if action.hasPrefix("copy:") {
                st.startCopy(to: URL(fileURLWithPath: String(action.dropFirst(5))), mode: SpeedMode(rawValue: env["EXFATDOCTOR_SPEED"] ?? "full") ?? .full)
            } else if action.hasPrefix("extract:") { st.startExtract(to: URL(fileURLWithPath: String(action.dropFirst(8)))) }
            if let later = env["EXFATDOCTOR_SPEED_LATER"]?.split(separator: ":"), later.count == 2, let t = Double(later[0]), let mode = SpeedMode(rawValue: String(later[1])) {
                DispatchQueue.main.asyncAfter(deadline: .now() + t) { st.copyJob?.mode = mode }
            }
        }
    }

    /// EXFATDOCTOR_VIDEO and EXFATDOCTOR_ACTION on the video page
    private static func startVideoPage(_ vs: VideoRepairState, _ action: String) {
        let p = (env["EXFATDOCTOR_VIDEO"] ?? "").split(separator: "|", omittingEmptySubsequences: false).map(String.init)
        if p.count > 2, !p[2].isEmpty { vs.setDestination(URL(fileURLWithPath: p[2])) }
        if p.count > 0, !p[0].isEmpty { vs.setBroken(URL(fileURLWithPath: p[0])) }
        if p.count > 1, !p[1].isEmpty { vs.setReference(URL(fileURLWithPath: p[1])) }
        if let s = step { vs.step = s }
        if action.hasPrefix("vcheck:") { vs.step = 0 }
        // after the two videos have been looked at (and a reference found, if none was given)
        func repair(_ tries: Int) {
            if vs.canStart || tries == 0 { vs.startRepair(); return }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { repair(tries - 1) }
        }
        // once the repair is over and the other way is offered: that one, too, a few seconds later
        func other(_ tries: Int) {
            if let j = vs.repairJob, !j.isActive, vs.otherWayHelps(j) {
                DispatchQueue.main.asyncAfter(deadline: .now() + 5) { vs.retryTheOtherWay() }
            } else if tries > 0 { DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { other(tries - 1) } }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) {
            if action.hasPrefix("repair") { repair(40) }
            if action == "repair-other" { other(1200) }
            if action.hasPrefix("vcheck:") { vs.startCheck(URL(fileURLWithPath: String(action.dropFirst(7)))) }
        }
    }

    // MARK: pictures

    /// A picture of one part of a page, drawn without a window.
    @MainActor static func saveStill<V: View>(_ view: V, dir: String, file: String) {
        let r = ImageRenderer(content: view.environment(\.stillPictures, true))
        r.scale = 2
        guard let tiff = r.nsImage?.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff), let png = rep.representation(using: .png, properties: [:]) else { return }
        try? png.write(to: URL(fileURLWithPath: (dir as NSString).appendingPathComponent(file)))
    }

    /// Pictures as macOS shows the window, with its glass: for that it has to be on a screen, if only with a corner, and the screen must not be locked.
    private static func snap(_ id: String, _ dir: String, _ name: String, pages: Int, done: @escaping () -> Void) {
        let all = NSApp.windows.filter { $0.isVisible && $0.sheetParent == nil && $0.styleMask.contains(.titled) }
        guard let w = all.first(where: { $0.identifier?.rawValue.hasPrefix(id) ?? false }), let root = w.contentView?.superview else {
            print("no window \(id): \(all.map { $0.identifier?.rawValue ?? "?" })")
            return done()
        }
        func shoot(_ w: NSWindow, _ file: String, then: @escaping () -> Void) {
            let f = w.frame
            w.setFrameOrigin(corner(f.size))
            // (the window server has to hear of it first)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) {
                let p = Process(), to = (dir as NSString).appendingPathComponent(file)
                p.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture")
                p.arguments = ["-x", "-o", "-l", "\(w.windowNumber)", to]
                try? p.run()
                p.waitUntilExit()
                // (with the screen locked macOS gives no picture of a window: the app draws one itself then, without glass and shadows)
                if p.terminationStatus != 0 || !FileManager.default.fileExists(atPath: to), let v = w.contentView?.superview ?? w.contentView { draw(v, to); print("drawn by the app itself: \(file)") }
                w.setFrameOrigin(f.origin)
                then()
            }
        }
        let web = inside(root, WKWebView.self).first, scroll = inside(root, NSScrollView.self).filter { ($0.documentView?.frame.height ?? 0) > $0.contentView.bounds.height + 1 }
            .max { $0.frame.width * $0.frame.height < $1.frame.width * $1.frame.height }
        func page(_ i: Int) {
            if i > 0, let s = scroll, let doc = s.documentView {
                let h = s.contentView.bounds.height, step = h * 0.9 * CGFloat(i)
                s.contentView.scroll(to: NSPoint(x: 0, y: doc.isFlipped ? min(step, max(0, doc.frame.height - h)) : max(0, doc.frame.height - h - step)))
                s.reflectScrolledClipView(s.contentView)
            }
            if i > 0 { web?.evaluateJavaScript("window.scrollTo(0, \(i) * window.innerHeight * 0.9)", completionHandler: nil) }
            DispatchQueue.main.asyncAfter(deadline: .now() + (i > 0 ? 0.6 : 0.1)) {
                shoot(w, "\(name)_p\(i + 1).png") {
                    let next = { i + 1 < pages ? page(i + 1) : done() }
                    guard i == 0, let s = w.attachedSheet else { return next() }
                    free()
                    wake(s)
                    shoot(s, "\(name)_sheet.png", then: next)
                }
            }
        }
        page(0)
    }

    private static func draw(_ v: NSView, _ file: String) {
        let w = Int(v.bounds.width) * 2, h = Int(v.bounds.height) * 2
        guard let g = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return }
        g.scaleBy(x: 2, y: 2)
        NSApp.effectiveAppearance.performAsCurrentDrawingAppearance {
            g.setFillColor(NSColor(DG.win).cgColor)
            g.fill(v.bounds)
            v.layer?.render(in: g)
        }
        guard let i = g.makeImage() else { return }
        try? NSBitmapImageRep(cgImage: i).representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: file))
    }

    private static func inside<V: NSView>(_ v: NSView, _ kind: V.Type) -> [V] { (v as? V).map { [$0] } ?? v.subviews.flatMap { inside($0, kind) } }

    /// What a window looks like when it is in front.
    struct Front: ViewModifier {
        @ViewBuilder func body(content: Content) -> some View {
            if DevHarness.active { content.environment(\.controlActiveState, .key).environment(\.stillPictures, DevHarness.isStill) } else { content }
        }
    }
}
