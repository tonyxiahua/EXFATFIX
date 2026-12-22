import Foundation
import Darwin
import ExFATCore

// exfat-doctor - command-line side of "exFAT 硬盘医生".  The app runs these same commands.

let usage = """
exfat-doctor \(ExFATDoctorVersion) - check exFAT disks larger than 16 TiB for the macOS directory bug and copy their data off safely

  exfat-doctor list [--json]
        mounted disks and whether they are affected
  exfat-doctor check DISK [--json FILE] [--md FILE] [--progress FILE] [--owner UID:GID] [--stop-file FILE] [--uuid UUID]
                    [--while PID] [--flush]
        read-only check.  DISK = /Volumes/NAME, /dev/diskNsM or an image file.  Reading the disk directly
        needs administrator rights (sudo) unless the device is readable.  --while: stop when this process is not there
        any more.  --flush: macOS first writes what it still holds in memory for this disk (never beyond 16 TiB).
  exfat-doctor copy SOURCE DEST --log DIR [--tag NAME] [--skip REL]... [--report REPORT.json] [--no-trash]
                    [--speed auto|duty|full] [--control FILE] [--no-xattrs] [--expected-bytes N]
                    [--verify] [--forget-gone] [--progress-json]
        copy the contents of SOURCE into DEST with a SHA-256 of every file; resumable.  If the source disk drops out,
        it waits until that disk is back and goes on.  --report: the check of this disk: what other files have
        overwritten is left out, and what the Mac does not show although it should is reported.  --forget-gone: what
        could not be copied before and is not on SOURCE any more was deleted on purpose.
  exfat-doctor verify DEST --log DIR [--tag NAME] [--fresh] [--progress-json]
        re-read DEST and compare with the checksums taken while copying.  Goes on with a verify that was stopped; after one
        that went through, it reads everything again (--fresh: also after a stop).  Exit code 1 also if the copy itself
        ended with problems: what is in the list can be right while something is missing.
  exfat-doctor extract DISK DEST --log DIR [--copied COPY.manifest.tsv | --hidden-only] [--trash] [--path REL]...
                    [--uuid UUID] [--owner UID:GID] [--progress FILE] [--stop-file FILE] [--while PID]
        copy the files the Mac cannot see, or refuses to open, straight from the disk (needs administrator rights).
        --copied: the list of the finished copy: everything on the disk that it lacks is read.  --hidden-only: before the
        copy is made: only what the Mac cannot see, the rest is left to the copy.  --path: only this file or folder, as
        Finder or the Terminal show it ("/": the whole disk).  Run it again to go on after a stop.
        --while: stop when this process is not there any more.

  exfat-doctor media-check FOLDER... [--deep] [--json FILE] [--csv FILE] [--md FILE] [--progress-json]
                    [--speed auto|duty|full] [--control FILE]
        文件验收: read every file's own structure (MP4/MOV, HEIF, CR3, JPEG, raw photos, WAV, MXF, MTS, R3D ...) and
        list the files that are empty, all zero, cut short or broken; --deep also reads every byte and finds exFAT
        folder data written into files (what the 16 TiB bug does).  Only reads.
  exfat-doctor rebuild-index BROKEN OUT [--reference VIDEO] [--piece] [--start BYTE] [--time UNIX] [--sound-ahead MS]
                    [--progress-json]
        修视频, DJI and iPhone: BROKEN is a recording whose end, and with it the index, is missing.  Finds picture and
        sound in what is left and writes a playable copy to OUT (a new file).  --reference: an intact recording of the same
        camera with the same settings; not needed when an iPhone left a spare index inside.  --piece: BROKEN comes out of
        the middle of a recording (--start: look from this byte on).  --time: when it was made, in seconds since 1970.
        --sound-ahead: iPhone ProRes pieces: the sound starts so many milliseconds before the picture.
        Ends with 0 only when nothing is missing; 1: a part could not be found again, or belongs to another recording
        (the lines below the first one say which); 2: nothing written; 3: stopped.
  exfat-doctor clip-info VIDEO... [--reference VIDEO] [--json]
        what the data of a DJI or iPhone recording says about camera, size and rate (also when the index is missing), and
        whether there is a spare index inside.  --reference: also tries on a few seconds whether rebuild-index would get
        something out of it with that reference
  exfat-doctor selftest [--parts disk,copy,media,video] [--work DIR] [--helpers DIR] [--json FILE] [--progress-json]
        自检: build a damaged >16 TiB exFAT image (sparse, on APFS), a folder to copy, damaged photos and videos and
        a cut video in a new folder (default: the system's temporary folder), run the tools on them and score the
        answers.  Nothing is attached or mounted; no disk is touched.  --helpers: where untrunc and framecheck are
        (default: next to this program).
Exit codes: 0 all is well, 1 finished with problems, 2 it could not go on, 3 stopped.
The source disk is only ever read.  Speed modes: auto = pause 2 s after every 5 s of reading while the Mac is in
use, full speed after 5 minutes without keyboard/mouse input; duty = always paced; full = never paced.
The control file's first word (auto|duty|full|pause) changes the mode while the copy runs.
"""

var args = Array(CommandLine.arguments.dropFirst())

func option(_ name: String) -> String? {
    guard let i = args.firstIndex(of: name) else { return nil }
    guard i + 1 < args.count, !args[i + 1].hasPrefix("--") else { die("“\(name)”后面缺一个值") }
    let v = args[i + 1]
    args.removeSubrange(i ... i + 1)
    return v
}

func options(_ name: String) -> [String] {
    var out: [String] = []
    while let v = option(name) { out.append(v) }
    return out
}

func flag(_ name: String) -> Bool {
    guard let i = args.firstIndex(of: name) else { return false }
    args.remove(at: i)
    return true
}

/// None of these may be made on an exFAT disk beyond 16 TiB.
func refuse(largeExFAT files: [String?]) {
    for f in files.compactMap({ $0 }) { do { try refuseLargeExFAT("“\(f)”", resolvedPath(f)) } catch { die("\(error)") } }
}

/// What is left once the options are taken out.  A misspelled option must not be taken for nothing, or for a folder.
func places(_ count: ClosedRange<Int>) -> [String] {
    if let u = args.first(where: { $0.hasPrefix("-") }) { die("不认识“\(u)”。运行 exfat-doctor 看用法") }
    if !count.contains(args.count) { die(usage) }
    return args
}

/// Writes all of it, or returns false.  (FileHandle ends the whole program when a disk is full or nobody listens any more.)
@discardableResult
func put(_ d: Data, _ fd: Int32) -> Bool {
    d.withUnsafeBytes { b in
        var done = 0
        while done < b.count {
            let n = write(fd, b.baseAddress! + done, b.count - done)
            if n < 0 {
                if errno == EINTR { continue }
                return false
            }
            done += n
        }
        return true
    }
}

func say(_ m: String) { put(Data(m.utf8), 2) }

func die(_ m: String, _ code: Int32 = 2) -> Never {
    say(m + "\n")
    exit(code)
}

/// No sleep while this program runs.
func keepAwake() {
    let p = Process()
    p.executableURL = URL(fileURLWithPath: "/usr/bin/caffeinate")
    p.arguments = ["-ims", "-w", "\(getpid())"]
    try? p.run()
}

let stopFlag = StopFlag()
signal(SIGPIPE, SIG_IGN)
var signalSources: [DispatchSourceSignal] = []
for sig in [SIGINT, SIGTERM, SIGHUP] {
    signal(sig, SIG_IGN)
    let s = DispatchSource.makeSignalSource(signal: sig, queue: .global())
    s.setEventHandler { stopFlag.set() }
    s.resume()
    signalSources.append(s)
}

let outLock = NSLock()
func emit(_ obj: [String: Any]) {
    // (the objects behind it would pile up until the program ends)
    guard var d = autoreleasepool(invoking: { try? JSONSerialization.data(withJSONObject: obj) }) else { return }
    d.append(0x0A)
    outLock.lock()
    defer { outLock.unlock() }
    if !put(d, 1) { stopFlag.set() }            // the app that listened is gone: finish the piece and stop
}

/// A read that hangs in a dying disk cannot be interrupted.  15 s after the person has stopped, the program ends all the
/// same: whatever a later run needs is on the disk at any moment.
func endSoonAfterStop(_ seconds: Double = 15, _ last: @escaping () -> Void) {
    Thread.detachNewThread {
        while !stopFlag.isSet { Thread.sleep(forTimeInterval: 0.5) }
        Thread.sleep(forTimeInterval: seconds)
        last()
        _exit(3)
    }
}

func encodeDict<T: Encodable>(_ v: T) -> [String: Any] {
    (try? JSONSerialization.jsonObject(with: JSONEncoder().encode(v))) as? [String: Any] ?? [:]
}

/// Progress written to a file (used when the app runs a command with administrator rights through osascript,
/// which gives no live output).
final class ProgressFile {
    let path: String?
    // The app creates the file first (as the user) so it stays the user's when this runs as root.
    init(_ p: String?) { path = p; if let p = p, !FileManager.default.fileExists(atPath: p) { FileManager.default.createFile(atPath: p, contents: nil) } }
    func write(_ obj: [String: Any]) {
        guard let p = path, let d = autoreleasepool(invoking: { try? JSONSerialization.data(withJSONObject: obj) }) else { return }
        let fd = open(p, O_WRONLY | O_APPEND | O_CLOEXEC)
        guard fd >= 0 else { return }
        defer { close(fd) }
        let end = lseek(fd, 0, SEEK_END)
        if !put(d + Data("\n".utf8), fd) { ftruncate(fd, end) }       // the disk is full: no half lines
    }
}

/// Commands run with administrator rights cannot be signalled by the app; it creates this file to stop them.
/// The app stops a run as administrator with a file, and such a run has to end with the app, too: nobody would see it any more,
/// and it would keep the next one from going on.
func watchStopFile(_ path: String?, _ app: String?, exitAtOnce: Bool) {
    let pid = app.map { a -> pid_t in pid_t(a) ?? { die("--while 后面要写进程的号码") }() }
    Thread.detachNewThread {
        while true {
            if let p = path, FileManager.default.fileExists(atPath: p) { stopFlag.set() }
            if let p = pid, kill(p, 0) != 0, errno == ESRCH { stopFlag.set() }
            if stopFlag.isSet {
                if exitAtOnce { exit(3) }
                return
            }
            Thread.sleep(forTimeInterval: 0.5)
        }
    }
}

/// What rebuild-index says below its first line: what is missing from the new file, and what it left out.
func rebuildNotes(_ r: RebuildReport, broken: String) -> [String] {
    var out: [String] = []
    let told = RebuildReport.worthTelling
    if r.lostAtStart > 0 {
        // (however little: a recording that was only cut loses nothing at its start)
        out.append("开头" + (r.lostAtStart < 0.05 ? "有不到 0.1 秒" : String(format: "约 %.1f 秒", r.lostAtStart)) + "没能找回"
                   + (r.startUnsure ? "；后面接着的也可能是另一段视频" : ""))
    }
    if r.notCompared {
        out.append("这段视频自己说不出是怎么拍的（开头坏了，或者是取出来的一段），没法和参照视频核对：参照的画面大小、帧率、编码、拿法要是不完全一样，修出来的画面会不对。")
    }
    for g in r.gaps {
        // (one lost picture is not "0.0 seconds")
        out.append(String(format: "新文件 %.1f 秒处：原来这里", g.at) + (g.lost < 0.05 ? "有不到 0.1 秒" : String(format: "约有 %.1f 秒", g.lost)) + "认不出来"
                   + (g.unsure ? "；后面接着的也可能是另一段视频" : ""))
    }
    if r.lostAtEnd >= told {
        let again = "原盘还在的话，重新拷一次再修。"
        if r.tailIsEmpty { out.append(String(format: "后面约 %.1f 秒是空的，没有画面可修。", r.lostAtEnd) + again) } else {
            out.append(String(format: "结尾约 %.1f 秒没能找回", r.lostAtEnd)
                       + (r.emptyTail >= told ? String(format: "，其中约 %.1f 秒是空的，没有画面可修。", r.emptyTail) + again : ""))
        }
    }
    if !r.others.isEmpty {
        out.append(r.tookLongest ? "这个文件的开头坏了，里面有不止一段视频：修出来的是最长的那一段，别的没有放进来。"
                                 : "后面接着的是盘上另一段视频，没有放进来。这个文件里有两段不同的视频，修出来的是从头开始的那一段。")
        for o in r.others {
            out.append(String(format: "  另一段约 %.1f 秒，从第 \(o.at) 字节起。要取它：exfat-doctor rebuild-index \(broken) 新文件 --reference 参照视频 --piece --start \(o.at)", o.seconds))
        }
    }
    if r.badPictures > 0 {
        out.append("有 \(r.badPictures) 帧画面是坏的" + (r.badAt.map { String(format: "，第一帧在 %.1f 秒", $0) } ?? "") + "：那里会花屏")
    }
    if r.otherSound {
        // (ProRes: what lies between two pictures is read by the sound; without it a small picture that is missing there is not seen)
        out.append("参照视频的声音格式和这段不一样（或者没有声音），所以只修了画面"
                   + (r.method == .groups ? "：换一段同样设置、有声音的" : "，中间要是少了一两帧也不一定看得出来：换一段用同一个 App、同样设置拍的") + "参照视频再试。")
    } else if r.badSound > 0 {
        out.append(r.sound == nil ? "声音没认出来，只有画面" : "有 \(r.badSound) 小处认不出来：少了一两帧画面，或者一小段声音")
    }
    if r.blankSound > 0 {
        // (zeros play as silence, without any error: nothing but these lines says so)
        let many = r.blankSound > 1, long = r.blankSoundSeconds < 0.05 ? "不到 0.1 秒" : String(format: "约 %.1f 秒", r.blankSoundSeconds)
        out.append("声音有 \(r.blankSound) 处是空的（\(many ? "一共" : "")\(long)）" + (r.blankSoundAt.map { String(format: many ? "，第一处在 %.1f 秒" : "，在 %.1f 秒处", $0) } ?? "")
                   + "：那里听不到声音。原盘还在的话，重新拷一次再修。")
    }
    if let off = r.soundOff { out.append(String(format: "声音比画面\(off > 0 ? "长" : "短") %.1f 秒，对不上：声音和画面可能不同步", abs(off))) }
    // (no loss: it was never written)
    if r.silentEnd >= told, r.sound != nil, r.soundOff == nil, r.badSound == 0 {
        out.append(String(format: "最后约 %.1f 秒的画面没有声音：断的时候这一小段的声音还没写完，不是修坏的", r.silentEnd))
    }
    for s in r.stills { out.append(String(format: "%.1f 秒处画面停了 %.1f 秒，声音照常：录的时候停顿过，不是修坏的", s.at, s.seconds)) }
    if r.onlyTail { out.append("只差结尾这一点；原视频先别删。") }
    return out
}

func parseOwner(_ o: String?) -> Owner? {
    guard let o = o else { return nil }
    let p = o.split(separator: ":")
    guard p.count == 2, let u = UInt32(p[0]), let g = UInt32(p[1]) else { die("--owner 要写成 UID:GID") }
    return (u, g)
}

/// The part of a check report that `copy` needs.
struct ReportForCopy: Decodable {
    var volumeUUID: String?
    var volumeLabel: String
    var volumeBytes: UInt64
    var skipForCopy: [String]
    var partlyOverwritten: [String]?
    var doubtful: [String]?
    struct Hit: Decodable { var verdict: String; var ownerPath: String?; var damageOffset: UInt64?; var damageLength: Int? }
    var wrapFindings: [Hit]?
    struct Hidden: Decodable { var path: String; var isDirectory: Bool; var size: UInt64; var modified: Double }
    var hidden: [Hidden]?
    struct Totals: Decodable { var hiddenFiles: Int? }
    var totals: Totals?
    var createdAt: String?
}

/// Takes over what the check of the disk that `source` is on found, with paths from `source` instead of the top of the disk.
func use(report path: String, for source: String, in o: inout CopyOptions) {
    guard let d = try? Data(contentsOf: URL(fileURLWithPath: path)), let r = try? JSONDecoder().decode(ReportForCopy.self, from: d) else {
        die("读不了体检报告 \(path)")
    }
    let real = resolvedPath(source)
    guard let disk = try? volumeID(of: Bytes(text: real)).id else { die("找不到要拷的文件夹 \(source)") }
    guard r.doubtful != nil else { die("这份体检报告是旧版本做的，看不出是哪块盘的：请重新体检") }
    // without a UUID on either side, the size has to do (what macOS gives is a little less than the whole partition)
    let same = r.volumeUUID == disk.uuid && (r.volumeUUID != nil || abs(Double(r.volumeBytes) - Double(disk.size)) < 0.02 * Double(disk.size))
    if !same { die("这份体检报告是另一块盘（\(r.volumeLabel)）的：请先给这块盘体检") }
    let folder = pathOnVolume(real, disk), top = folder.isEmpty ? "" : folder + "/"
    func inside(_ p: [String]) -> [String] { top.isEmpty ? p : p.filter { $0.hasPrefix(top) }.map { String($0.dropFirst(top.count)) } }
    var f = CheckFindings()
    f.when = r.createdAt ?? ""
    f.overwritten = inside(r.skipForCopy)
    f.partlyOverwritten = inside(r.partlyOverwritten ?? [])
    f.expected = inside(r.doubtful ?? [])
    let hidden = (r.hidden ?? []).filter { !$0.isDirectory }
    for h in hidden {
        guard let p = inside([h.path]).first else { continue }
        f.hidden.append(CheckFindings.Hidden(path: p, size: Int64(clamping: h.size), modified: abs(h.modified) < 1e12 ? Int64(h.modified) : 0))
    }
    f.hiddenMore = max(min(max(r.totals?.hiddenFiles ?? 0, 0), 1_000_000_000) - hidden.count, 0)
    for h in r.wrapFindings ?? [] where h.verdict == WrapVerdict.fileOverwritten.rawValue {
        guard let p = h.ownerPath.map({ inside([$0]) })?.first else { continue }
        let place = h.damageOffset.map { "（第 \($0) 字节起\(h.damageLength.map { "，\($0) 字节" } ?? "")）" } ?? ""
        f.hit[p] = (f.hit[p].map { $0 + "；" } ?? "体检发现 Mac 把文件夹内容写进了它里面：照原样拷了，坏的是") + "那一小段" + place
    }
    o.found = f
}

/// The check reads the disk, not what macOS remembers of it.  Where that cannot be had it has to be said.
func fromMemory(_ s: VerifyStats) -> String {
    s.fromMemory == 0 ? "" : "\n其中 \(s.fromMemory) 个文件，系统不让重新从盘上读：核对的可能是内存里的内容。推出这块盘、再接上，然后用 --fresh 校验一次就是从盘上读的"
}

guard let cmd = args.first else { print(usage); exit(0) }
args.removeFirst()

switch cmd {
case "version", "--version":
    print("exfat-doctor \(ExFATDoctorVersion)")

case "list":
    let asJSON = flag("--json")
    _ = places(0 ... 0)
    let vols = mountedVolumes()
    if asJSON {
        let d = try JSONEncoder().encode(vols)
        print(String(data: d, encoding: .utf8)!)
    } else {
        for v in vols {
            let risk: String
            switch v.risk {
            case .exfatLarge: risk = "有风险（exFAT，大于 16 TiB）"
            case .exfatSmall: risk = "不受影响（exFAT，小于 16 TiB）"
            case .notExFAT: risk = "不受影响（\(v.formatName)）"
            }
            print("\(v.name)\t\(humanBytes(v.totalBytes))\t\(v.device)\t\(risk)")
        }
    }

case "check":
    let jsonOut = option("--json"), mdOut = option("--md")
    let prog = ProgressFile(option("--progress"))
    let owner = parseOwner(option("--owner"))
    watchStopFile(option("--stop-file"), option("--while"), exitAtOnce: true)
    let uuid = option("--uuid"), flush = flag("--flush")
    let target = places(1 ... 1)[0]
    guard let (dev, mp) = resolveDevice(target) else { die("找不到 \(target)") }
    keepAwake()
    do {
        for f in [jsonOut, mdOut].compactMap({ $0 }) { try refuseLargeExFAT("要写的报告", resolvedPath(f)) }
        let report = try Checker.run(device: dev, mountPoint: mp, uuid: uuid, flush: flush) { phase, frac, detail in
            var o: [String: Any] = ["event": "progress", "phase": phase, "detail": detail]
            if let f = frac { o["fraction"] = f }
            prog.write(o)
            if prog.path == nil { say("\r\(detail)        ") }
        }
        if prog.path == nil { say("\n") }
        let enc = JSONEncoder()
        enc.outputFormatting = [.prettyPrinted, .sortedKeys]
        if let j = jsonOut { try enc.encode(report).write(to: URL(fileURLWithPath: j)) }
        if let m = mdOut { try report.markdown().write(toFile: m, atomically: true, encoding: .utf8) }
        if let o = owner { for f in [jsonOut, mdOut].compactMap({ $0 }) { lchown(f, o.uid, o.gid) } }
        print("结论：\(report.verdict.title)")
        for p in report.verdict.points { print("  - \(p)") }
        let code = report.verdict.level == .damaged ? 1 : 0
        prog.write(["event": "done", "code": code, "level": report.verdict.level.rawValue])
        exit(Int32(code))
    } catch {
        prog.write(["event": "error", "message": "\(error)"])
        die("检查失败：\(error)")
    }

case "copy":
    guard let log = option("--log") else { die("copy 需要 --log 文件夹") }
    let tag = option("--tag") ?? "copy"
    let skips = options("--skip")
    let report = option("--report") ?? option("--skip-from")
    let speed = option("--speed") ?? "auto"
    guard let mode = Pacer.Mode(rawValue: speed), mode != .pause else { die("--speed: auto, duty, full") }
    let control = option("--control")
    let noX = flag("--no-xattrs"), noTrash = flag("--no-trash"), forgetGone = flag("--forget-gone")
    let expected = UInt64(option("--expected-bytes") ?? "0") ?? 0
    let doVerify = flag("--verify")
    let json = flag("--progress-json")
    let p = places(2 ... 2)
    var o = CopyOptions(source: p[0], destination: p[1], logDir: log)
    o.tag = tag
    o.skipPaths = skips
    if let r = report { use(report: r, for: p[0], in: &o) }
    o.copyXattrs = !noX
    o.forgetGone = forgetGone
    o.expectedBytes = expected
    if noTrash { o.trashName = nil }
    let pacer = Pacer(on: 5, off: 2, idleFull: 300, controlFile: control, defaultMode: mode)
    keepAwake()
    endSoonAfterStop {                                            // (also while the disk is looked at for the first time)
        if json {
            emit(["event": "log", "message": "the disk does not answer - stopped without waiting for it any longer"])
            emit(["event": "done", "code": 3])
        }
    }
    do {
        let c = try Copier(options: o, pacer: pacer, stop: stopFlag)
        c.onLog = { m in if json { emit(["event": "log", "message": m]) } else { print(m) } }
        c.onProgress = { s, cur in
            if json {
                var d = encodeDict(s)
                d["event"] = "progress"; d["phase"] = "copy"; d["current"] = cur
                d["speed"] = pacer.describe; d["expectedBytes"] = expected
                emit(d)
            }
        }
        var rc = c.run()
        if json, let m = c.movedTo { emit(["event": "moved", "mount": m]) }
        if json { var d = encodeDict(c.stats); d["event"] = "copied"; d["code"] = Int(rc); emit(d) }
        else if rc < 2 { print("copy: \(c.stats.filesCopied + c.stats.filesSkipped) files, problems \(c.stats.problems) - see \(tag).problems.tsv") }
        if rc < 2 && doVerify {
            let v = try Verifier(manifest: (log as NSString).appendingPathComponent("\(tag).manifest.tsv"),
                                 destination: p[1], outDir: log, tag: tag + "_verify", stop: stopFlag)
            v.copier = c
            v.onLog = { m in if json { emit(["event": "log", "message": m]) } else { print(m) } }
            v.onProgress = { s, cur in
                if json { var d = encodeDict(s); d["event"] = "progress"; d["phase"] = "verify"; d["current"] = cur; emit(d) }
            }
            let vc: Int32
            do { vc = try v.run() } catch { throw Trouble.fatal("拷完了，但校验没能进行：\(error)") }
            if json { var d = encodeDict(v.stats); d["event"] = "verified"; d["code"] = Int(vc); emit(d) }
            else { print("verify: ok \(v.stats.ok) (\(v.stats.alreadyVerified) of them read and found right at an earlier run), changed since \(v.stats.changed), problems \(v.stats.problems)\(fromMemory(v.stats))") }
            rc = max(rc, vc)
        }
        if json { emit(["event": "done", "code": Int(rc)]) }
        exit(rc)
    } catch {
        if json { emit(["event": "error", "message": "\(error)"]) }
        die("拷贝没有完成：\(error)")
    }

case "verify":
    guard let log = option("--log") else { die("verify 需要 --log 文件夹") }
    let tag = option("--tag") ?? "copy"
    let json = flag("--progress-json")
    // --fresh: check everything again instead of continuing an earlier verify (the old results are kept)
    let fresh = flag("--fresh")
    let dst = places(1 ... 1)[0]
    keepAwake()
    endSoonAfterStop { if json { emit(["event": "done", "code": 3]) } }
    do {
        let v = try Verifier(manifest: (log as NSString).appendingPathComponent("\(tag).manifest.tsv"),
                             destination: dst, outDir: log, tag: tag + "_verify", stop: stopFlag, fresh: fresh)
        v.onLog = { m in if json { emit(["event": "log", "message": m]) } else { print(m) } }
        v.onProgress = { s, cur in
            if json { var d = encodeDict(s); d["event"] = "progress"; d["phase"] = "verify"; d["current"] = cur; emit(d) }
        }
        let vc = try v.run()
        // what is in the list can be right while the copy is not complete, or while the list itself has lost lines
        let copy = CopyOutcome.load(logDir: log, tag: tag)
        let finished = copy?.isWhole(lines: v.lines) ?? false, open = copy?.problems ?? 0
        let rc = vc == 0 && (!finished || open > 0) ? 1 : vc
        if json {
            var d = encodeDict(v.stats)
            d["event"] = "verified"; d["code"] = Int(vc); d["copyFinished"] = finished; d["copyProblems"] = open
            emit(d)
            emit(["event": "done", "code": Int(rc)])
        } else {
            print("ok \(v.stats.ok), damaged \(v.stats.damaged), changed since \(v.stats.changed), mismatch \(v.stats.mismatch), size \(v.stats.sizeDiff), missing \(v.stats.missing), read errors \(v.stats.readError), not copied \(v.stats.notCopied)\(fromMemory(v.stats))")
            if vc == 3 { print("停下了：再运行一次就接着校验") }
            else if !finished { print("这份拷贝还没做完（或者是旧版本做的，或者清单缺了几行）：接着拷一次，再校验") }
            else if open > 0 { print("拷的时候有 \(open) 个问题，没有都拷全：见 \(tag).problems.tsv") }
        }
        exit(rc)
    } catch {
        if json { emit(["event": "error", "message": "\(error)"]) }
        die("校验没能进行：\(error)")
    }

case "extract":
    guard let log = option("--log") else { die("extract 需要 --log 文件夹") }
    let prog = ProgressFile(option("--progress"))
    let paths = options("--path")
    if paths.contains("") { die("--path 后面是空的：要写盘上的一个文件或文件夹，整块盘就写 /") }
    let copied = option("--copied"), uuid = option("--uuid")
    let trash = flag("--trash"), hiddenOnly = flag("--hidden-only")
    if hiddenOnly && copied != nil { die("--hidden-only 和 --copied 只能用一个：前一个是拷贝之前用的，后一个是拷完以后用的") }
    let owner = parseOwner(option("--owner"))
    watchStopFile(option("--stop-file"), option("--while"), exitAtOnce: false)
    let p = places(2 ... 2)
    guard let (dev, mp) = resolveDevice(p[0]) else { die("找不到 \(p[0])") }
    var o = Extractor.Options(device: dev, destination: p[1], logDir: log)
    o.owner = owner
    o.onlyPaths = paths
    o.copied = copied
    o.trash = trash
    o.hiddenOnly = hiddenOnly
    o.mountPoint = mp
    o.uuid = uuid
    keepAwake()
    // (nothing is begun in one run and used in the next but whole files: there is nothing to wait for)
    endSoonAfterStop(1) { prog.write(["event": "done", "code": 3]) }
    let e = Extractor(options: o, stop: stopFlag)
    e.onLog = { m in prog.write(["event": "log", "message": m]); if prog.path == nil { print(m) } }
    e.onProgress = { s, cur in var d = encodeDict(s); d["event"] = "progress"; d["phase"] = "extract"; d["current"] = cur; prog.write(d) }
    do {
        let rc = try e.run()
        var d = encodeDict(e.stats); d["event"] = "done"; d["code"] = Int(rc); prog.write(d)
        print("extracted \(e.stats.files) files, \(humanBytes(e.stats.bytes)), damaged \(e.stats.damaged), failed \(e.stats.failed), unreadable folders \(e.stats.foldersUnread)")
        if e.stats.skippedOverwritten > 0 { print("没有读 \(e.stats.skippedOverwritten) 个：它们的位置已经给了别的文件（见 \(o.tag).problems.tsv）") }
        let notes = e.stats.notes - e.stats.skippedOverwritten
        if notes > 0 { print("还有 \(notes) 条提示：见 \(o.tag).problems.tsv") }
        if rc == 1 { print("问题清单里有 \(e.stats.problems) 个：见 \(o.tag).problems.tsv") }
        exit(rc)
    } catch {
        prog.write(["event": "error", "message": "\(error)"])
        die("读出没能进行：\(error)")
    }

case "media-check":
    let deep = flag("--deep")
    let jsonOut = option("--json"), csvOut = option("--csv"), mdOut = option("--md")
    let json = flag("--progress-json")
    let speed = option("--speed") ?? "auto"
    let control = option("--control")
    let roots = places(1 ... 1000).map { ($0 as NSString).standardizingPath }
    keepAwake()
    for r in roots where !FileManager.default.fileExists(atPath: r) { die("找不到 \(r)") }
    refuse(largeExFAT: [jsonOut, csvOut, mdOut])
    // folders on an exFAT disk are read paced (the Mac's exFAT driver can make Finder hang under steady reading)
    let onExFAT = roots.contains { volume(containing: $0)?.fsType == "exfat" }
    let pacer: Pacer? = onExFAT ? Pacer(on: 5, off: 2, idleFull: 300, controlFile: control,
                                        defaultMode: Pacer.Mode(rawValue: speed) ?? .auto) : nil
    pacer?.shouldStop = { stopFlag.isSet }
    let mc = MediaChecker(options: .init(roots: roots, deep: deep), pacer: pacer, stop: stopFlag)
    mc.onProgress = { s, phase, cur in
        if json {
            var d = encodeDict(s)
            d["event"] = "progress"; d["phase"] = phase; d["current"] = cur; d["speed"] = pacer?.describe ?? "full"
            emit(d)
        } else {
            say("\r\(phase == "count" ? "清点" : "检查") \(s.filesDone)/\(s.filesTotal)        ")
        }
    }
    mc.onFinding = { f in if json { var d = encodeDict(f); d["event"] = "finding"; emit(d) } }
    let rep = mc.run()
    if !json { say("\n") }
    let enc = JSONEncoder()
    enc.outputFormatting = [.prettyPrinted, .sortedKeys]
    enc.dateEncodingStrategy = .iso8601
    do {
        if let j = jsonOut { try enc.encode(rep).write(to: URL(fileURLWithPath: j)) }
        if let c = csvOut { try rep.csv().write(toFile: c, atomically: true, encoding: .utf8) }
        if let m = mdOut { try rep.markdown().write(toFile: m, atomically: true, encoding: .utf8) }
    } catch {
        die("写报告失败：\(error)")
    }
    if json {
        emit(["event": "done", "code": rep.stats.problems > 0 ? 1 : 0, "stopped": rep.stopped])
    } else {
        print(rep.verdictLine)
        for f in rep.findings.prefix(50) { print("\(f.status.title)\t\(f.path)\t\(f.detail)") }
        if rep.findings.count > 50 { print("……共 \(rep.findings.count) 个，完整清单在报告里") }
    }
    exit(rep.stopped ? 3 : (rep.stats.problems > 0 ? 1 : 0))

case "rebuild-index":
    var o = IndexRebuild.Options()
    let json = flag("--progress-json")
    let reference = option("--reference")
    o.piece = flag("--piece")
    func number(_ name: String) -> Double? {
        guard let v = option(name) else { return nil }
        guard let n = Double(v), abs(n) < 1e15 else { die("“\(name)”后面要写一个数") }
        return n
    }
    if let n = number("--start") { if !o.piece || n < 0 { die("--start 只和 --piece 一起用") }; o.start = UInt64(n) }
    if let n = number("--time") { o.created = Int64(n) }
    if let n = number("--sound-ahead") { o.soundAhead = n / 1000 }
    let p = places(2 ... 2)
    keepAwake()
    refuse(largeExFAT: [p[1]])
    // (a write that hangs in a dying disk: the half file cannot be taken away from here without hanging, too)
    let wasThere = FileManager.default.fileExists(atPath: p[1])
    endSoonAfterStop {
        if json { emit(["event": "error", "reason": "stopped", "message": "已停止。", "code": 0]); return }
        say("\n已停止。" + (!wasThere && FileManager.default.fileExists(atPath: p[1]) ? "没写完的文件留在 \(p[1])，可以删掉。" : "") + "\n")
    }
    do {
        let r = try IndexRebuild(broken: p[0], reference: reference, output: p[1], options: o, stop: stopFlag) { phase, part in
            if json { emit(["event": "progress", "phase": phase.rawValue, "part": part]) }
            else { say("\r\(phase == .finding ? "找画面和声音" : "写新文件") \(Int(part * 100))%   ") }
        }.run()
        if json {
            var d = encodeDict(r)
            d["event"] = "done"
            emit(d)
        } else {
            say("\n")
            // (the same rule as the page: RebuildReport.hasLoss)
            print((r.hasLoss && !r.onlyTail ? "只修出一部分：" : "修好了：") + "\(r.codec) \(r.width)×\(r.height)，\(r.pictures) 帧，\(String(format: "%.2f", r.seconds)) 秒"
                  + (r.sound.map { String(format: "，声音 %.2f 秒", $0) } ?? "，没有声音"))
            for l in rebuildNotes(r, broken: p[0]) { print(l) }
        }
        exit(r.hasLoss ? 1 : 0)
    } catch {
        let e = error as? RebuildError ?? RebuildError(.read, "\(error)")
        if json {
            var d = encodeDict(e)
            d["event"] = "error"
            emit(d)
        }
        die((json ? "" : "\n") + e.message, e.reason == .stopped ? 3 : 2)
    }

case "clip-info":
    let json = flag("--json"), reference = option("--reference")
    var bad = false
    let clips = places(1 ... 10_000)
    // (a read that hangs in a dying disk cannot be interrupted)
    endSoonAfterStop { }
    // a reference that is not there would look like one that does not fit
    if let r = reference { do { _ = try ClipLook.of(r, stop: stopFlag) } catch { die(stopFlag.isSet ? "已停止。" : "参照视频读不出来：\(error)", stopFlag.isSet ? 3 : 2) } }
    for p in clips {
        do {
            var st = stat()
            if stat(p, &st) == 0, st.st_mode & S_IFMT == S_IFREG, st.st_size == 0 {
                if json { emit(["path": p, "empty": true, "spareIndex": false, "rebuilds": false]) } else { print("\(p)\t是空文件（0 字节），里面什么都没有，修不了") }
                continue
            }
            let look = try ClipLook.of(p, stop: stopFlag), h = look.head, own = look.spareIndex
            let works = reference.map { own || IndexRebuild.canTry(p, with: $0, stop: stopFlag) }
            // (after a stop the answers would be untrue)
            if stopFlag.isSet { die("已停止。", 3) }
            if json {
                var d = h.map(encodeDict) ?? [:]
                if h?.hevc == true { d["bits"] = nil }
                d["path"] = p; d["spareIndex"] = own; d["rebuilds"] = look.rebuilds
                if let works { d["worksWithReference"] = works }
                emit(d)
            } else {
                var say: [String] = []
                if let h {
                    say = [h.camera ?? (h.kind == .dji ? "DJI" : "ProRes"), "\(h.width)×\(h.height)"]
                    if let r = h.rate { say.append(String(format: "%g 帧", r)) }
                    if let b = h.bits, h.hevc != true { say.append("\(b) 位") }
                    if let x = h.hevc { say.append(x ? "H.265" : "H.264") }
                }
                if own { say.append("里面有备用索引") }
                if let works, !own { say.append(works ? "用这段参照视频可以重建" : "用这段参照视频重建不了") }
                print("\(p)\t" + (say.isEmpty ? "看不出来" : say.joined(separator: " · ")))
            }
        } catch {
            if stopFlag.isSet { die("已停止。", 3) }
            bad = true
            if json { emit(["path": p, "error": "\(error)"]) } else { print("\(p)\t读不出来：\(error)") }
        }
    }
    exit(bad ? 2 : 0)

case "selftest":
    let json = flag("--progress-json")
    let names = (option("--parts") ?? SelfTest.Part.allCases.map { $0.rawValue }.joined(separator: ","))
        .split(separator: ",").map { String($0).trimmingCharacters(in: .whitespaces) }
    let parts = names.compactMap { SelfTest.Part(rawValue: $0) }
    if parts.count != names.count { die("--parts: disk, copy, media, video") }
    let stampF = DateFormatter()
    stampF.dateFormat = "yyyyMMdd_HHmmss"
    let work = option("--work") ?? (NSTemporaryDirectory() as NSString).appendingPathComponent("exfat-doctor-自检_" + stampF.string(from: Date()))
    if FileManager.default.fileExists(atPath: work), let c = try? FileManager.default.contentsOfDirectory(atPath: work), !c.isEmpty {
        die("\(work) 里已经有东西了；换一个新的文件夹")
    }
    let me = URL(fileURLWithPath: CommandLine.arguments[0]).resolvingSymlinksInPath().deletingLastPathComponent().path
    let helpers = option("--helpers") ?? me, jsonOut = option("--json")
    _ = places(0 ... 0)
    refuse(largeExFAT: [work, jsonOut])
    let st = SelfTest(work: work, helpers: helpers)
    st.onProgress = { part, m in
        if json { emit(["event": "progress", "part": part.rawValue, "message": m]) }
        else { say("[\(part.title)] \(m)\n") }
    }
    st.onPart = { r in
        if json { var d = encodeDict(r); d["event"] = "part"; emit(d); return }
        print("== \(r.part.title)：" + (r.skipped.map { "跳过（\($0)）" } ?? "\(r.passed) 项通过，\(r.failed) 项没通过") + String(format: "（%.0f 秒）", r.seconds))
        if let e = r.error { print("  出错：\(e)") }
        for c in r.checks where !c.ok { print("  没通过：\(c.what)" + (c.detail.isEmpty ? "" : "（\(c.detail)）")) }
    }
    let res = st.run(parts)
    if let j = jsonOut {
        let enc = JSONEncoder()
        enc.outputFormatting = [.prettyPrinted, .sortedKeys]
        enc.dateEncodingStrategy = .iso8601
        try? enc.encode(res).write(to: URL(fileURLWithPath: j))
    }
    if json { emit(["event": "done", "passed": res.passed, "failed": res.failed, "work": work]) }
    else { print("自检：\(res.passed) 项通过，\(res.failed) 项没通过。测试用的东西在 \(work)") }
    exit(res.failed > 0 ? 1 : 0)

default:
    die(usage)
}
