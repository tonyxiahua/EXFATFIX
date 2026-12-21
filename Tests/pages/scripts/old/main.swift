// The app's own code (without App.swift) driven without a window, on disks that vm.dylib plays.
//   PageTest SCENARIO OUT [PHASE]
import SwiftUI
import AppKit
import ExFATCore

setvbuf(stdout, nil, _IOLBF, 0)
let fm = FileManager.default
let what = CommandLine.arguments.dropFirst().first ?? ""
let OUT = CommandLine.arguments.dropFirst(2).first ?? ""
let phase = CommandLine.arguments.dropFirst(3).first ?? ""
let R = OUT + "/" + what
let uuidA = "AAAAAAAA-1111-4111-8111-AAAAAAAAAAAA", uuidB = "BBBBBBBB-2222-4222-8222-BBBBBBBBBBBB"
let uuidT = "CCCCCCCC-3333-4333-8333-CCCCCCCCCCCC", uuidU = "DDDDDDDD-4444-4444-8444-DDDDDDDDDDDD"
var passed = 0, failed = 0

func expect(_ what: String, _ ok: Bool, _ detail: @autoclosure () -> String = "") {
    if ok { passed += 1; print("  ok    " + what) } else { failed += 1; print("  WRONG " + what + "  <" + detail() + ">") }
}
func same<T: Equatable>(_ what: String, _ a: T, _ b: T) { expect(what, a == b, "is \(a), should be \(b)") }

// MARK: disks

/// `label`: what is written on it, if that is not what it is called here (the second disk of a name is mounted as "NAME 1").
struct Plugged { var name: String; var image: String; var uuid: String; var node: String; var used: UInt64; var size: UInt64; var fs: String; var label: String? }
var plugged: [Plugged] = []
let total: UInt64 = 17_985_402_044_416
let cluster: UInt64 = 262_144

func mountPoint(_ name: String) -> String { R + "/Volumes/" + name }
func writeTable() {
    let t = plugged.map { "\(mountPoint($0.name))\t\($0.node)\t\(OUT)/img/\($0.image).vimg\t\($0.uuid)\t\($0.fs)\t\($0.size)\t\($0.size - $0.used)\t\($0.label ?? $0.name)\n" }.joined()
    try! t.write(toFile: ProcessInfo.processInfo.environment["VM_TABLE"]!, atomically: true, encoding: .utf8)
}
/// What the tests do to the disks is not disturbed by the faults.
func withoutFaults(_ f: () -> Void) {
    let u = URL(fileURLWithPath: ProcessInfo.processInfo.environment["VM_FAULTS"]!)
    let d = (try? Data(contentsOf: u)) ?? Data()
    try! Data().write(to: u, options: .atomic)
    f()
    try! d.write(to: u, options: .atomic)
}
/// Nobody but the system makes a folder among the mount points.
func mounting(_ f: () -> Void) { withoutFaults { amongMounts(f) } }
func amongMounts(_ f: () -> Void) {
    try! fm.createDirectory(atPath: R, withIntermediateDirectories: true)
    if !fm.fileExists(atPath: R + "/Volumes") { mkdir(R + "/Volumes", 0o755) }
    chmod(R + "/Volumes", 0o755)
    f()
    chmod(R + "/Volumes", 0o555)
}
/// Where the contents of a disk lie while it is not plugged in.
func shelf(_ uuid: String, _ name: String) -> String { R + "/disks/" + (uuid.isEmpty ? name : String(uuid.prefix(4))) }

/// Plug a disk in: the app hears of it as from macOS.  `image`: what is on it; "-": an empty disk to copy to.
func plug(_ name: String, _ image: String, uuid: String = uuidA, used: UInt64 = 104_857_600, size: UInt64 = total, fs: String = "exfat", quiet: Bool = false) {
    mounting {
        let to = mountPoint(name), from = shelf(uuid, name)
        if fm.fileExists(atPath: from) { precondition(rename(from, to) == 0, "cannot plug in \(name)") }
        else if !fm.fileExists(atPath: to) {
            if image == "-" { mkdir(to, 0o755) } else { try! fm.copyItem(atPath: OUT + "/shown/" + image, toPath: to) }
        }
    }
    let n = [uuidA: 97, uuidB: 98, uuidT: 95, uuidU: 94][uuid] ?? 93
    let node = plugged.contains { $0.uuid == uuid } ? 92 : n                 // two disks with one number
    let own = name.split(separator: " ").dropLast().joined(separator: " ")
    let label = name.split(separator: " ").last.flatMap { Int($0) } != nil && plugged.contains { $0.name == own } ? own : nil
    plugged.append(Plugged(name: name, image: image, uuid: uuid, node: "/dev/disk\(node)s1", used: used, size: size, fs: fs, label: label))
    writeTable()
    if !quiet { post(NSWorkspace.didMountNotification) }
}
/// A disk that copies go to, of Mac OS's own format, with so much free on it.
func plugTarget(_ name: String = "T", uuid: String = uuidT, free: UInt64 = 8_000_000_000_000, quiet: Bool = false) {
    plug(name, "-", uuid: uuid, used: 24_000_000_000_000 - free, size: 24_000_000_000_000, fs: "hfs", quiet: quiet)
}
func unplug(_ name: String) {
    let p = plugged.first { $0.name == name }!
    plugged.removeAll { $0.name == name }
    writeTable()
    try! fm.createDirectory(atPath: R + "/disks", withIntermediateDirectories: true)
    mounting { precondition(rename(mountPoint(name), shelf(p.uuid, name)) == 0, "cannot unplug \(name)") }
    post(NSWorkspace.didUnmountNotification)
}
/// The disk gets another name, as in Finder.
func renameDisk(_ old: String, _ new: String) {
    mounting { precondition(rename(mountPoint(old), mountPoint(new)) == 0) }
    let i = plugged.firstIndex { $0.name == old }!
    plugged[i].name = new
    plugged[i].label = nil
    writeTable()
    post(NSWorkspace.didRenameVolumeNotification)
}
/// Somebody works on the disk: it has the contents of another image now, and so much more (or less) is in use.  The app does
/// not hear of that by itself.
func become(_ name: String, _ image: String, more: Int64 = 0) { withoutFaults { changeContents(name, image, more) } }
func changeContents(_ name: String, _ image: String, _ more: Int64) {
    let top = mountPoint(name), from = OUT + "/shown/" + image, old = R + "/old"
    try! fm.createDirectory(atPath: old, withIntermediateDirectories: true)
    func files(_ d: String) -> Set<String> {
        Set((fm.subpaths(atPath: d) ?? []).filter { var dir: ObjCBool = false; return fm.fileExists(atPath: d + "/" + $0, isDirectory: &dir) && !dir.boolValue })
    }
    let now = files(top), then = files(from)
    var away: [String] = []
    for f in now where !then.contains(f) || !fm.contentsEqual(atPath: top + "/" + f, andPath: from + "/" + f) {
        away.append(old + "/\(UUID().uuidString)")
        precondition(rename(top + "/" + f, away.last!) == 0)
    }
    func date(_ p: String) -> Date? { (try? fm.attributesOfItem(atPath: p))?[.modificationDate] as? Date }
    for f in then where !fm.fileExists(atPath: top + "/" + f) {
        try! fm.createDirectory(atPath: ((top + "/" + f) as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
        // (one that only has another name now is still the same file, with its number)
        if let i = away.firstIndex(where: { date($0) == date(from + "/" + f) && fm.contentsEqual(atPath: $0, andPath: from + "/" + f) }) {
            precondition(rename(away.remove(at: i), top + "/" + f) == 0)
        } else { try! fm.copyItem(atPath: from + "/" + f, toPath: top + "/" + f) }
    }
    let i = plugged.firstIndex { $0.name == name }!
    plugged[i].image = image
    plugged[i].used = UInt64(Int64(plugged[i].used) + more)
    writeTable()
}
func used(_ name: String, more: Int64) {
    let i = plugged.firstIndex { $0.name == name }!
    plugged[i].used = UInt64(Int64(plugged[i].used) + more)
    writeTable()
}
func faults(_ lines: String...) {
    try! lines.map { $0 + "\n" }.joined().write(toFile: ProcessInfo.processInfo.environment["VM_FAULTS"]!, atomically: true, encoding: .utf8)
}
func post(_ n: Notification.Name) {
    NSWorkspace.shared.notificationCenter.post(name: n, object: NSWorkspace.shared)
    waitForLook(0.5)
}
/// The app looks at its disks again, as it does when any disk comes or goes, and when the person comes back to it.
func looksAgain() { AppModel.shared.refresh(); waitForLook(0.8) }
/// The app asks for the list of disks in the background: whoever asks after it, and is no more urgent, has the answer later.  (On a busy Mac that takes a while.)
func waitForLook(_ s: Double) {
    var isDone = false
    DispatchQueue.global(qos: .utility).async {
        _ = mountedVolumes()
        DispatchQueue.main.async { isDone = true }
    }
    let end = Date().addingTimeInterval(20)
    while !isDone && Date() < end { wait(0.02) }
    wait(s)
}
func wait(_ s: Double) { RunLoop.main.run(until: Date().addingTimeInterval(s)) }
@discardableResult
func waitFor(_ what: String, _ limit: Double = 180, _ busy: () -> Bool) -> Bool {
    let end = Date().addingTimeInterval(limit)
    while busy() && Date() < end { wait(0.05) }
    if busy() { expect("in time: " + what, false, "still busy after \(limit) s"); return false }
    wait(0.3)
    return true
}
/// Stops the copy once these files are in place in it, while the next one is being read.  (The tool says only once a second how many there are.)
@MainActor
func stopCopy(_ s: VolumeState, with files: [String], in dir: String = R + "/target/BASE") {
    waitFor("\(files) in the copy") { s.copyJob!.isActive && !files.allSatisfy { fm.fileExists(atPath: dir + "/" + $0) } }
    s.copyJob!.stop()
    waitFor("stop") { s.copyJob!.isActive }
    same("stopped in the middle", s.copyJob!.state, .stopped)
}
func offsets(_ image: String) -> [UInt64] {
    try! JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: OUT + "/img/\(image).offsets.json"))) as! [UInt64]
}

// MARK: the programs that the app has started

@discardableResult
func sh(_ exe: String, _ a: [String]) -> (Int32, String) {
    let p = Process(), o = Pipe()
    p.executableURL = URL(fileURLWithPath: exe); p.arguments = a
    p.standardOutput = o; p.standardError = o
    try! p.run()
    let d = o.fileHandleForReading.readDataToEndOfFile()
    p.waitUntilExit()
    return (p.terminationStatus, String(decoding: d, as: UTF8.self))
}
func tools() -> [Int32] {
    sh("/bin/ps", ["-axo", "pid=,ppid=,comm="]).1.split(separator: "\n").compactMap { l in
        let c = l.split(separator: " ", maxSplits: 2, omittingEmptySubsequences: true)
        return c.count == 3 && Int32(c[1]) == getpid() && c[2].contains("exfat-doctor") ? Int32(c[0]) : nil
    }
}
func killTools() { for p in tools() { kill(p, SIGKILL) } }
/// How many programs read this scenario's disks directly, whoever has started them.
func readers() -> Int {
    sh("/bin/ps", ["-axo", "command="]).1.split(separator: "\n").filter { $0.contains("exfat-doctor extract") && $0.contains(R + "/") && !$0.contains("/bin/sh") }.count
}
/// The app is gone from one moment to the next.
func crash() -> Never { print("   the app is gone"); sums(); fflush(stdout); _exit(failed > 0 ? 1 : 0) }

// MARK: the steps

@MainActor func state(_ name: String) -> VolumeState {
    if Page.find(name) == nil { waitFor("“\(name)” in the app's list", 30) { Page.find(name) == nil } }           // (a busy Mac takes its time)
    return Page.find(name)!
}
func check(_ s: VolumeState) { s.step = 1; s.check.start(volume: s.volume); waitFor("check") { s.check.isActive } }
func folder(_ p: String) -> URL {
    try! fm.createDirectory(atPath: p, withIntermediateDirectories: true)
    return URL(fileURLWithPath: p)
}
func start(_ s: VolumeState, _ to: String = R + "/target", trash: Bool = true) {
    s.step = 2                                                            // (as the buttons of the page do)
    s.startCopy(to: folder(to), mode: .full, trash: trash)
}
func copy(_ s: VolumeState, _ to: String = R + "/target", trash: Bool = true) {
    start(s, to, trash: trash)
    waitFor("copy") { s.copyJob!.isActive }
}
func again(_ s: VolumeState) { s.step = 2; s.copyAgain(s.copyJob!); waitFor("copy again") { s.copyJob!.isActive } }
func readOut(_ s: VolumeState, _ to: String = R + "/target") {
    s.step = 3
    s.startExtract(to: folder(to))
    waitFor("read-out") { s.extractJob!.isActive }
}
func readAgain(_ s: VolumeState) { s.step = 3; s.extractAgain(s.extractJob!); waitFor("read-out again") { s.extractJob!.isActive } }
/// Press a button of the page; false if there is none of that name.
@MainActor @discardableResult
func press(_ button: String, _ s: VolumeState) -> Bool {
    let n = s.currentStep, there = Page.press(button, s)
    if there && (n == 2 || n == 3) { s.step = n }
    expect("there is the button “\(button)”", there, "\(Page.copyButtons(s)) \(Page.readButtons(s))")
    if there { waitFor(button) { s.isBusy } }
    return there
}

/// Does what the page puts forward, step after step, until the disk is safe to format or only the person can go on.
@MainActor @discardableResult
func follow(_ s: VolumeState, _ to: String = R + "/target", limit: Int = 8) -> [String] {
    var done: [String] = []
    while done.count < limit && !Page.green(s) {
        let n = s.currentStep
        if n == 1 { check(s); done.append("体检") }
        else if n == 2 && s.copyJob == nil { copy(s, to); done.append("拷贝") }
        else if n == 3 && s.extractJob == nil { readOut(s, to); done.append("读出") }
        else if n == 4 { guard Page.asksToLook(s) else { break }; Page.look(s); done.append("再看一眼") }
        else {
            guard let b = Page.mainButton(s) else { break }
            done.append(b)
            if b.hasPrefix("查看") { break }                               // (what is in the list, only the person can settle)
            if b == "选择目标文件夹…" { if n == 2 { copy(s, to) } else { readOut(s, to) } } else if !press(b, s) { break }
        }
    }
    print("   followed the page:", done)
    return done
}

// MARK: what came of it

/// Every file of the disk, byte for byte somewhere in the target?
func missing(_ image: String, _ targets: [String] = [R + "/target"]) -> [String] {
    let d = try! Data(contentsOf: URL(fileURLWithPath: OUT + "/img/\(image).files.json"))
    let want = try! JSONSerialization.jsonObject(with: d) as! [String: [Any]]
    var have = Set<String>()
    for t in targets {
        for case let p as String in fm.enumerator(atPath: t) ?? FileManager.DirectoryEnumerator() {
            var isDir: ObjCBool = false
            fm.fileExists(atPath: t + "/" + p, isDirectory: &isDir)
            if !isDir.boolValue, let b = try? Data(contentsOf: URL(fileURLWithPath: t + "/" + p)) {
                var h = SHA256Stream()
                b.withUnsafeBytes { h.update($0) }
                have.insert(h.hexDigest())
            }
        }
    }
    return want.filter { !have.contains($0.value[0] as! String) }.map { $0.key }.sorted()
}
func allThere(_ image: String, _ targets: [String] = [R + "/target"]) {
    let m = missing(image, targets)
    expect("every file of the disk is in the target, byte for byte", m.isEmpty, "missing: " + m.prefix(5).joined(separator: ", ") + " (\(m.count))")
}
func names(_ dir: String) -> [String] { ((try? fm.contentsOfDirectory(atPath: dir)) ?? []).sorted() }
func list(_ dir: String, _ tag: String) -> [String] {
    JobProblems(logDir: dir, tag: tag).groups.map { "\($0.kind)×\($0.count)\($0.isNote ? " (note)" : "")" }
}

/// What is open in step 4, and that it is not called safe.
@MainActor func notSafe(_ s: VolumeState, _ why: String) {
    expect("not called safe to format (\(why))", !Page.green(s))
    expect("step 4 says what is open: \(why)", Page.points(s).contains { $0.contains(why) }, "\(Page.points(s))")
}
/// Nothing is open: the page asks for one more look at the disk, and is green after it.
@MainActor func safe(_ s: VolumeState) {
    same("nothing open", Page.points(s), [])
    if Page.hasLook {
        expect("not green before the last look", !Page.green(s))
        expect("the last look is the thing to do", Page.asksToLook(s))
        Page.look(s)
    }
    expect("safe to format", Page.green(s), "\(Page.points(s))")
}
/// The last check was made after everything else: no further look is asked for.
@MainActor func safeAlready(_ s: VolumeState) {
    same("nothing open", Page.points(s), [])
    expect("no second check of the same", !Page.asksToLook(s))
    expect("safe to format", Page.green(s))
}

var pages = 0
@MainActor func page(_ title: String, _ s: VolumeState) {
    print("== \(title)")
    print("   \(s.volume.name)\(Page.isHere(s) ? "" : " (not plugged in)"), in the list: “\(VolumeRow(state: s).status)”")
    print("   steps:", zip(["check", "copy", "read-out", "format"], s.route).map { "\($0.0)=\($0.1)" }.joined(separator: " "), "| now", s.currentStep, "shown", s.shown,
          "| next after 1:", s.next(after: 1).map(String.init) ?? "-", "2:", s.next(after: 2).map(String.init) ?? "-", "3:", s.next(after: 3).map(String.init) ?? "-",
          "| step 4:", Page.green(s) ? "GREEN" : Page.asksToLook(s) ? "look once more" : "open")
    if let r = s.report {
        let f = Finding.summary(in: r)
        print("   report:", r.verdict.title, "| hidden", r.totals.hiddenFiles, "unread", r.unreadFolders, "unclaimed", r.unclaimedBytes, "| tiles:",
              f.tiles.map { $0.value + $0.label + ($0.badge.map { " [\($0.text)]" } ?? "") }.joined(separator: " ; "))
    } else { print("   report: none", s.outdated.map { "(outdated: \($0))" } ?? "") }
    if let j = s.copyJob {
        print("   copy: \(j.state) “\(Page.copyHead(s))” | lacking \(s.lacking) damaged \(s.damaged) wrong \(s.badCopies) |", CopyProgressView(job: j, state: s).resultBadges.map { $0.text }.joined(separator: " ; "))
        if !j.isActive { print("   copy list:", list(j.logDir, "copy")) } else if !Page.hint(s).isEmpty { print("   does not go on:", Page.hint(s)) }
    }
    print("   copy buttons:", Page.copyButtons(s))
    if let j = s.extractJob {
        print("   read-out: \(j.state) “\(Page.readHead(s))” code", j.code.map(String.init(describing:)) ?? "-", "verify", j.verifyCode.map(String.init(describing:)) ?? "-", "| files", j.stats.files, "of", j.stats.filesTotal,
              "hidden", j.stats.hidden, "|", ExtractProgressView(job: j, state: s).badges.map { $0.text }.joined(separator: " ; "))
        if !j.isActive { print("   read-out list:", list(j.logDir, "extract")) }
        print("   read-out buttons:", Page.readButtons(s))
    }
    print("   open points:", Page.points(s))
    pages += 1
    let v = VolumeView(state: s), file = "page_\(phase)\(pages)_" + title.replacingOccurrences(of: " ", with: "_") + ".png"
    let all = HStack(alignment: .top, spacing: 16) {
        ForEach(1 ..< 5, id: \.self) { i in
            VStack(alignment: .leading, spacing: 12) {
                Text("step \(i)\(i == s.shown ? "  (on screen)" : "")").font(.system(size: 11)).foregroundStyle(.gray)
                if i == 1 { v.checkSection } else if i == 2 { v.copySection } else if i == 3 { v.extractSection } else { v.reformatSection }
            }.frame(width: 560)
        }
    }.font(DGFont.body).lineSpacing(3).foregroundStyle(DG.ink).padding(20).background(Color.white)
    DevHarness.saveStill(all, dir: R, file: file)
    Page.picture(s, "whole_" + file)
}

func sums() { print("### \(what) \(phase): \(passed) ok, \(failed) wrong") }
print("### \(what) \(phase)")
func plain(_ p: String) -> String { p.hasPrefix("/private/") ? String(p.dropFirst(8)) : p }
guard plain(AppPaths.support.path).hasPrefix(plain(OUT) + "/") else { print("!! the home folder is not redirected, stopping"); exit(2) }
MainActor.assumeIsolated { Page.setUp(); scenario() }
sums()
exit(failed > 0 ? 1 : 0)
