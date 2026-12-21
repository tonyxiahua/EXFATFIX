import Foundation
import AppKit
import ExFATCore

/// Runs the bundled `exfat-doctor` tool, either as the user or - for reading the disk directly - with
/// administrator rights through osascript, so the user types the password into macOS' own dialog.
/// Runs as administrator report through a progress file; the app stops them with a stop file.
final class CLIRun {
    private let process = Process()
    private let queue = DispatchQueue(label: "exfatdoctor.cli")
    private var outBuffer = Data()
    private var errData = Data()
    var onLine: ((String) -> Void)?             // stdout lines, on the main thread
    var onExit: ((Int32, String) -> Void)?      // exit status and stderr, on the main thread
    private(set) var admin = false
    var isRunning: Bool { process.isRunning }
    /// The program of macOS that asks for an administrator's password.
    static var asker = "/usr/bin/osascript"

    func start(_ args: [String], admin: Bool, prompt: String = "", stderrFile: URL? = nil) throws {
        self.admin = admin
        let cli = AppPaths.cli
        guard FileManager.default.isExecutableFile(atPath: cli) else {
            throw NSError(domain: "exfatdoctor", code: 1, userInfo: [NSLocalizedDescriptionKey: "找不到程序的组成部分 exfat-doctor（\(cli)）。请重新安装 exFAT 硬盘医生。"])
        }
        if admin {
            var cmd = ([cli] + args).map(shellQuote).joined(separator: " ")
            cmd += " >/dev/null 2>>" + shellQuote(stderrFile?.path ?? "/dev/null") + "; exit 0"
            process.executableURL = URL(fileURLWithPath: Self.asker)
            process.arguments = ["-e", "do shell script \"\(appleScriptQuote(cmd))\" with prompt \"\(appleScriptQuote(prompt))\" with administrator privileges"]
        } else {
            process.executableURL = URL(fileURLWithPath: cli)
            process.arguments = args
        }
        let out = Pipe(), err = Pipe()
        process.standardOutput = out
        process.standardError = err
        process.standardInput = FileHandle.nullDevice
        out.fileHandleForReading.readabilityHandler = { [weak self] h in
            let d = h.availableData
            guard !d.isEmpty else { return }
            self?.queue.async { self?.feed(d) }
        }
        err.fileHandleForReading.readabilityHandler = { [weak self] h in
            let d = h.availableData
            guard !d.isEmpty else { return }
            self?.queue.async { if let s = self, s.errData.count < 1 << 20 { s.errData.append(d) } }
        }
        process.terminationHandler = { [weak self] p in
            guard let self = self else { return }
            self.queue.async {
                out.fileHandleForReading.readabilityHandler = nil
                err.fileHandleForReading.readabilityHandler = nil
                self.feed(out.fileHandleForReading.readDataToEndOfFile())
                self.errData.append(err.fileHandleForReading.readDataToEndOfFile())
                if !self.outBuffer.isEmpty { self.emit(self.outBuffer); self.outBuffer.removeAll() }
                let e = String(decoding: self.errData, as: UTF8.self)
                let status = p.terminationStatus
                DispatchQueue.main.async { self.onExit?(status, e) }
            }
        }
        try process.run()
    }

    /// Stops a run that belongs to the user (SIGTERM: the tool finishes the current piece and exits cleanly).
    func terminate() { if process.isRunning { process.terminate() } }

    private func feed(_ d: Data) {
        outBuffer.append(d)
        while let i = outBuffer.firstIndex(of: 0x0A) {
            let line = outBuffer[outBuffer.startIndex ..< i]
            emit(Data(line))
            outBuffer.removeSubrange(outBuffer.startIndex ... i)
        }
    }

    private func emit(_ d: Data) {
        let s = String(decoding: d, as: UTF8.self)
        DispatchQueue.main.async { self.onLine?(s) }
    }
}

/// Follows a progress file written by a run with administrator rights (one JSON object per line).
final class ProgressTail {
    let url: URL
    private var offset: UInt64 = 0
    private var buffer = Data()
    private var timer: Timer?
    var onEvent: (([String: Any], Data) -> Void)?

    init(url: URL) { self.url = url }

    func start() {
        timer = Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { [weak self] _ in self?.poll() }
    }

    func stop() {
        poll()
        timer?.invalidate()
        timer = nil
    }

    func poll() {
        guard let h = try? FileHandle(forReadingFrom: url) else { return }
        defer { try? h.close() }
        try? h.seek(toOffset: offset)
        let d = h.readDataToEndOfFile()
        offset += UInt64(d.count)
        buffer.append(d)
        while let i = buffer.firstIndex(of: 0x0A) {
            let line = Data(buffer[buffer.startIndex ..< i])
            buffer.removeSubrange(buffer.startIndex ... i)
            if let o = (try? JSONSerialization.jsonObject(with: line)) as? [String: Any] { onEvent?(o, line) }
        }
    }
}

private func adminPrompt(_ what: String) -> String {
    "“exFAT 硬盘医生”要\(what)。这一步只读取那块盘，不会写入任何东西。请输入你登录这台 Mac 用的密码。"
}

private func cancelledByUser(_ err: String) -> Bool { err.contains("-128") }

/// A clock that only runs forward, also while the Mac sleeps: says how long ago something was, and which of two things came first, whatever the
/// Mac's time is set to in between.
func uptime() -> TimeInterval { TimeInterval(clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)) / 1e9 }
/// The same without the time that the Mac has slept: for how long something could have answered.
func awake() -> TimeInterval { ProcessInfo.processInfo.systemUptime }

// MARK: - check

final class CheckJob: ObservableObject {
    enum State: Equatable { case idle, waitingForPassword, running, finished, stopped, failed(String) }
    @Published var state: State = .idle
    @Published var phase = ""
    @Published var detail = ""
    @Published var fraction: Double?
    /// How far it has got, 0…1, for a picture: only its first part knows how much there is; after that it goes on ever more slowly, and never back.
    @Published private(set) var reach = 0.0
    @Published var startedAt = Date()
    /// When the last check began (see `uptime`).
    private(set) var began: TimeInterval = 0
    private var run: CLIRun?
    private var tail: ProgressTail?
    private var stopURL: URL?
    private var stopRequested = false
    private var gotResult = false
    var onStart: (() -> Void)?
    var onReport: ((CheckReport, URL) -> Void)?

    var isActive: Bool { state == .running || state == .waitingForPassword }

    /// `asLastLook`: before the disk is erased, what macOS still has in memory for it is written first.
    func start(volume: MountedVolume, asLastLook: Bool = false) {
        guard !isActive else { return }
        began = uptime()
        onStart?()
        let base = "\(safeFileName(volume.name))_\(stamp())"
        let json = AppPaths.reports.appendingPathComponent(base + ".json")
        let md = AppPaths.reports.appendingPathComponent(base + ".md")
        let prog = AppPaths.work.appendingPathComponent(base + ".check.progress")
        let stop = AppPaths.work.appendingPathComponent(base + ".check.stop")
        let errf = AppPaths.work.appendingPathComponent(base + ".check.stderr")
        FileManager.default.createFile(atPath: prog.path, contents: nil)
        stopURL = stop
        stopRequested = false
        gotResult = false
        phase = ""; detail = ""; fraction = nil; reach = 0
        startedAt = Date()
        let admin = !FileManager.default.isReadableFile(atPath: volume.rawDevice)
        var args = ["check", volume.rawDevice, "--json", json.path, "--md", md.path, "--progress", prog.path,
                    "--stop-file", stop.path, "--while", "\(getpid())", "--owner", "\(getuid()):\(getgid())"]
        if let u = volume.uuid { args += ["--uuid", u] }
        if asLastLook { args.append("--flush") }
        let t = ProgressTail(url: prog)
        t.onEvent = { [weak self] ev, _ in self?.handle(ev, json: json) }
        tail = t
        let r = CLIRun()
        r.onExit = { [weak self] status, err in self?.finished(status: status, err: err, errFile: errf) }
        run = r
        state = admin ? .waitingForPassword : .running
        do {
            try r.start(args, admin: admin, prompt: adminPrompt("直接读取“\(volume.name)”做体检"), stderrFile: errf)
            t.start()
        } catch {
            state = .failed(error.localizedDescription)
        }
    }

    func stop() {
        stopRequested = true
        if let s = stopURL { FileManager.default.createFile(atPath: s.path, contents: nil) }
        if run?.admin == false { run?.terminate() }
    }

    private func handle(_ ev: [String: Any], json: URL) {
        switch ev["event"] as? String {
        case "progress":
            if state == .waitingForPassword { state = .running; startedAt = Date() }
            phase = ev["phase"] as? String ?? phase
            detail = ev["detail"] as? String ?? detail
            fraction = ev["fraction"] as? Double
            switch phase {
            case "fat": reach = max(reach, 0.35 * (fraction ?? 0))
            case "walk": reach = max(reach, 0.35) + (0.9 - max(reach, 0.35)) * 0.03
            default: reach = max(reach, 0.94)
            }
        case "done":
            gotResult = true
            if let d = try? Data(contentsOf: json), let r = try? JSONDecoder().decode(CheckReport.self, from: d) {
                state = .finished
                onReport?(r, json)
            } else {
                state = .failed("体检做完了，但读不了报告文件：\(json.path)")
            }
        case "error":
            gotResult = true
            state = .failed(ev["message"] as? String ?? "体检失败")
        default: break
        }
    }

    private func finished(status: Int32, err: String, errFile: URL) {
        tail?.stop()
        guard !gotResult else { return }
        if stopRequested { state = .stopped; return }
        if cancelledByUser(err) { state = .failed("没有输入密码，体检没有开始。"); return }
        let fileErr = (try? String(contentsOf: errFile, encoding: .utf8)) ?? ""
        let msg = (fileErr + err).trimmingCharacters(in: .whitespacesAndNewlines)
        state = .failed(msg.isEmpty ? "体检意外结束（代码 \(status)）。" : msg)
    }
}

// MARK: - copy

enum SpeedMode: String, CaseIterable, Identifiable {
    case auto, full, duty, pause
    var id: String { rawValue }
    var title: String {
        switch self {
        case .auto: return "自动"
        case .full: return "全速"
        case .duty: return "一直放慢"
        case .pause: return "暂停"
        }
    }
    var explanation: String {
        switch self {
        case .auto: return "你用电脑时放慢，离开就全速"
        case .full: return "别的程序用这块盘会很慢"
        case .duty: return "读 5 秒，歇 2 秒"
        case .pause: return "先不读这块盘，随时可以继续"
        }
    }
}

final class CopyJob: ObservableObject, Identifiable {
    enum State: Equatable {
        case starting, copying, verifying, finished(Int32), stopping, stopped, failed(String)
        /// The disk is plugged in under another name now: the copy can go on from there.
        case moved
        /// The app was gone in the middle of it.
        case cutOff
    }
    let id: UUID
    let source: MountedVolume
    @Published private(set) var place: JobPlace
    /// The disk that the copy is on.
    private(set) var target: Target
    /// The check whose findings the copy was given, and what the disk held then (see `CheckReport.key`).
    let report: URL?
    let key: String?
    /// What is in the disk's Trash is copied too.
    let trash: Bool
    let expectedBytes: UInt64
    @Published var state: State = .starting
    @Published var copy = CopyStats()
    @Published var verify = VerifyStats()
    @Published var current = ""
    @Published var eta: Double?
    /// Bytes a second over the last two minutes, and what the tool says of its pace ("auto: paced 5s/2s").
    @Published private(set) var rate: Double?
    private var pace = ""
    @Published var mode: SpeedMode = .auto { didSet { if mode == .pause, oldValue != .pause { modeBefore = oldValue }; writeControl() } }
    /// What it goes on with after a pause.
    private(set) var modeBefore = SpeedMode.auto
    /// What keeps the copy from going on with its disk: the disk is not there; or another one of that name is; or it is there, under another
    /// name; or it is there, but nothing can be read from it.
    enum Wait { case disk, otherDisk, otherName, answer }
    @Published private(set) var wait: Wait? { didSet { if oldValue == nil, wait != nil { onWait?() } } }
    var onWait: (() -> Void)?
    /// 0 while files are copied, 1 while the copies are checked.
    @Published private(set) var part = 0
    /// What a finished copy does not have as it was on the disk, and what tells its list from every other one.
    private(set) var lacks: CopyGaps?
    private(set) var mark: ListMark?
    /// Where the files are now; nil: not looked yet.
    @Published var found: Whereabouts?
    var sample: JobSample?
    /// What came of going through all of its list, since the files were last found where they are.
    @Published var counted: Tally?
    let startedAt: Date
    @Published var endedAt: Date?
    /// When it ended, checks and all (see `uptime`); infinite as long as it runs, 0 if that was before the app was opened.
    private(set) var ended = TimeInterval.infinity
    var onEnd: (() -> Void)?
    /// What else has to be found out before anybody hears of its end: asked for on the main thread, done in the background, and taken over
    /// on the main thread again.
    var atEnd: (() -> () -> () -> Void)?
    private var run: CLIRun?
    private var samples: [(Date, UInt64)] = []
    private var fatal = ""
    private var isMoved = false
    private var isOver = false

    var isActive: Bool {
        switch state {
        case .starting, .copying, .verifying, .stopping: return true
        default: return false
        }
    }
    /// It went through the whole disk, and what it copied was checked.
    var isFinished: Bool { if case .finished = state { return true }; return false }
    /// It has got to its first file.
    var hasFiles: Bool { isFinished || doneBytes > 0 }
    /// What it has copied is not to be found where it was, or not to be recognised.
    var isLost: Bool { hasFiles && found?.isLost == true }
    /// macOS did not let it look into the disk.
    var wasRefused: Bool { if case .failed(let m) = state { return m.hasPrefix("读不了要拷的盘") && m.contains("EPERM") }; return false }
    var doneBytes: UInt64 { copy.bytesCopied + copy.bytesSkipped }
    var speedText: String {
        guard state == .copying, !copy.waiting, mode != .pause else { return "" }
        let now = mode != .auto || !pace.hasPrefix("auto") ? nil : pace.contains("paced") ? "现在放慢" : "现在全速"
        return [now, rate.map { "\(sized(UInt64($0)))/秒" }].compactMap { $0 }.joined(separator: " · ")
    }
    var destination: String { place.files }
    var logDir: String { place.log }
    private var control: String { (logDir as NSString).appendingPathComponent("速度.txt") }
    /// The list of what was copied.
    var manifest: String { (logDir as NSString).appendingPathComponent("copy.manifest.tsv") }

    /// Where the copy of this disk goes in a folder: the place of an earlier run for it, or else a name that the copy of
    /// another disk does not have.
    static func place(in folder: URL, source: MountedVolume) -> JobPlace {
        JobPlace(in: folder.path, name: safeFileName(source.name), log: "_拷贝记录", tag: "copy", source: source.mountPoint)
    }

    /// `target`: the disk of `place`, if that is known - it may not be plugged in.  `forgetGone`: the person says that what could not be
    /// copied before, and is not on the disk any more, was deleted on purpose.
    init(source: MountedVolume, place: JobPlace, target: Target? = nil, report: URL?, key: String?, mode: SpeedMode, trash: Bool, forgetGone: Bool = false) {
        id = UUID()
        self.source = source
        self.place = place
        self.report = report
        self.key = key
        self.trash = trash
        _mode = Published(initialValue: mode)
        expectedBytes = source.usedBytes
        startedAt = Date()
        if missingDisk(of: place.log) == nil {                // else the tool says that the disk is not there
            try? FileManager.default.createDirectory(atPath: place.log, withIntermediateDirectories: true)
        }
        self.target = target ?? Target(of: place.log)
        writeControl()
        var args = ["copy", source.mountPoint, place.files, "--log", place.log, "--tag", "copy", "--control", control,
                    "--verify", "--progress-json", "--expected-bytes", String(expectedBytes)]
        if let r = report { args += ["--report", r.path] }
        if !trash { args.append("--no-trash") }
        if forgetGone { args.append("--forget-gone") }
        let r = CLIRun()
        r.onLine = { [weak self] l in self?.line(l) }
        r.onExit = { [weak self] status, err in self?.exited(status, err) }
        run = r
        do {
            try r.start(args, admin: false)
            state = .copying
        } catch {
            over(.failed(error.localizedDescription))
        }
    }

    /// A copy of another day, as it ended then.
    init(_ k: KeptDisk.Copy) {
        id = k.id
        source = k.source
        place = JobPlace(files: k.files, log: k.log)
        target = k.target
        report = k.report.map { URL(fileURLWithPath: $0) }
        key = k.key
        trash = k.trash
        _mode = Published(initialValue: SpeedMode(rawValue: k.mode) ?? .auto)
        expectedBytes = k.expected
        copy = k.copy.value
        verify = k.verify.value
        lacks = k.lacks
        mark = k.mark
        counted = k.amiss.map { Tally(list: $0, look: nil, at: 0, took: 0) }
        startedAt = k.began
        endedAt = k.ended
        ended = 0
        isOver = true
        switch k.how {
        case .running: state = .cutOff
        case .finished: state = .finished(k.code ?? 2)
        case .stopped: state = .stopped
        case .failed: state = .failed(k.message ?? "")
        }
        copy.waiting = false
    }

    var kept: KeptDisk.Copy {
        var k = KeptDisk.Copy(id: id, source: source, files: place.files, log: place.log, target: target, report: report?.path, key: key, trash: trash,
                              mode: mode.rawValue, expected: expectedBytes, began: startedAt, ended: isActive ? Date() : endedAt, how: .running,
                              copy: Numbers(copy), verify: Numbers(verify), lacks: lacks, mark: mark, amiss: counted?.old?.list)
        switch state {
        case .finished(let c): k.how = .finished; k.code = c
        case .stopping, .stopped, .moved: k.how = .stopped
        case .failed(let m): k.how = .failed; k.message = m
        case .starting, .copying, .verifying, .cutOff: break
        }
        return k
    }

    func stop() {
        guard isActive else { return }
        state = .stopping
        run?.terminate()
    }

    /// The disk with the copy has another name now, or its folder.
    func relocate(_ p: JobPlace, _ t: Target) {
        guard !isActive else { return }
        place = p
        target = t
    }

    private func writeControl() {
        let text = mode.rawValue + "\n# exFAT 硬盘医生的拷贝速度：auto（自动）、full（全速）、duty（一直放慢）、pause（暂停）\n"
        try? text.write(toFile: control, atomically: true, encoding: .utf8)
    }

    private func line(_ l: String) {
        guard let d = l.data(using: .utf8), let ev = (try? JSONSerialization.jsonObject(with: d)) as? [String: Any] else { return }
        switch ev["event"] as? String {
        case "progress":
            if ev["phase"] as? String == "verify" {
                if let v = try? JSONDecoder().decode(VerifyStats.self, from: d) { verify = v }
                part = 1
                if state == .copying { state = .verifying }
            } else if let c = try? JSONDecoder().decode(CopyStats.self, from: d) {
                if c.waiting { if wait == nil || wait == .answer { wait = .disk } } else if wait != .answer || c.bytesCopied != copy.bytesCopied { wait = nil }
                copy = c
                pace = ev["speed"] as? String ?? ""
                updateETA()
            }
            current = ev["current"] as? String ?? current
        case "copied":
            if let c = try? JSONDecoder().decode(CopyStats.self, from: d) { copy = c }
            // the copies are checked also when some items could not be copied
            if (ev["code"] as? Int ?? 2) < 2 && state != .stopping { state = .verifying; part = 1; current = "" }
        case "verified":
            if let v = try? JSONDecoder().decode(VerifyStats.self, from: d) { verify = v }
        case "log":
            let m = ev["message"] as? String ?? ""
            if m.hasPrefix("FATAL: ") { fatal = String(m.dropFirst(7)) }
            if m.hasPrefix("the source disk is mounted as ") { wait = .otherName }
            if m.hasPrefix("another disk is at ") { wait = .otherDisk }
            if m.hasPrefix("the source disk looks mounted, but") { wait = .answer }
        case "moved":
            isMoved = true
        case "error":
            fatal = ev["message"] as? String ?? fatal
        case "done":
            let code = Int32(ev["code"] as? Int ?? 2)
            over(code == 3 ? .stopped : code < 2 ? .finished(code) : isMoved ? .moved : .failed(fatal.isEmpty ? "拷贝出错停止了" : fatal))
        default: break
        }
    }

    private func exited(_ status: Int32, _ err: String) {
        let said = (fatal.isEmpty ? err : fatal).trimmingCharacters(in: .whitespacesAndNewlines)
        over(state == .stopping || status == 3 ? .stopped : .failed(said.isEmpty ? "拷贝程序意外结束（代码 \(status)）" : said))
    }

    /// It has ended.  What the page says of a finished copy is also in its list: that is read before anybody hears of the end.
    private func over(_ s: State) {
        guard !isOver else { return }
        isOver = true
        endedAt = Date()
        ended = uptime()
        copy.waiting = false
        func tell() { state = s; onEnd?() }
        guard case .finished = s else { tell(); return }
        let dir = logDir, list = manifest, n = copy.notShown, more = atEnd?()
        DispatchQueue.global(qos: .userInitiated).async {
            let lacks = CopyGaps(log: dir, notShown: n), mark = ListMark(list), some = JobSample(manifest: list), rest = more?()
            DispatchQueue.main.async { self.lacks = lacks; self.mark = mark; self.sample = some; rest?(); tell() }
        }
    }

    /// From what was really copied in the last two minutes (files that are there already go by much faster).
    private func updateETA() {
        let now = Date()
        samples.append((now, copy.bytesCopied))
        samples.removeAll { now.timeIntervalSince($0.0) > 120 }
        guard !copy.waiting, let first = samples.first, now.timeIntervalSince(first.0) > 10, copy.bytesCopied > first.1 else {
            rate = nil
            eta = nil
            return
        }
        let r = Double(copy.bytesCopied - first.1) / now.timeIntervalSince(first.0)
        rate = r
        eta = expectedBytes > doneBytes ? Double(expectedBytes - doneBytes) / r : nil
    }
}

/// In a few words, what a kind of line in a job's list of problems means.
func problemTitle(_ kind: String) -> String {
    switch kind {
    case "FAILED_STAT", "FAILED_OPEN", "FAILED_READ", "FAILED": return "没拷到：读不出来"
    case "FAILED_CHANGED": return "没拷到：拷的时候它还在被改动"
    case "FAILED_WRITE": return "没拷到：写不进目标盘"
    case "FAILED_LINK": return "替身（符号链接）没拷到"
    case "DIR_UNREADABLE": return "文件夹打不开：里面的没拷到"
    case "DIR_PARTLY": return "文件夹只读出一部分：后面的没拷到"
    case "DIR_UNWRITABLE": return "目标盘上建不了这个文件夹：里面的没拷到"
    case "DAMAGED": return "不完整：有一段读不出，用零补上了，或者可能是别的文件的"
    case "SHORT": return "不完整：后面的没读到"
    case "DIR_LOOP": return "文件夹坏了：打开又回到了上层"
    case "SHRUNK": return "以前没拷全，现在原盘上的又变小了"
    case "HALF_COPIED": return "只拷了一半，现在原盘上看不到它了"
    case "GONE_UNCOPIED": return "以前没拷到，现在盘上没有了"
    case JobProblems.gonePartly: return "以前没拷全，现在盘上没有了"
    case JobProblems.gone: return "以前没拷到或没拷全，现在盘上没有了"
    case "GONE_BOTH": return "以前拷过，现在盘上和拷贝里都没有了"
    case JobProblems.lostSince: return "拷贝里没有了，这次 Mac 又打不开它的文件夹"
    case JobProblems.spoiled: return "拷贝里的那份不对了，这次 Mac 又打不开它的文件夹"
    case "FAILED_XATTR": return "拷到了，但它的附加信息没读出来"
    case "OVERWRITTEN_IN_COPY": return "拷贝里的这一份，内容多半已是别的文件的"
    case "NOT_SHOWN": return "盘上有，Mac 没显示"
    case "EMPTY_SOURCE": return "没看到任何文件"
    case "ENTRY_DAMAGED", "entry_damaged": return "读出来了，但它的目录记录坏了：打开看看"
    case "NOT_FOUND": return "盘上没有这个路径"
    case "COPY_NOT_FINISHED": return "拷贝还没做完：缺的没有都读出来"
    case "COPY_OTHER_DISK": return "给的拷贝记录可能是另一块盘的"
    case "verify_MISMATCH": return "核对：拷贝和读到的内容不同"
    case "verify_SIZE_DIFF": return "核对：大小和拷的时候不一样"
    case "verify_MISSING": return "核对：拷贝里找不到它"
    case "verify_READ_ERROR": return "核对：拷贝读不出来"
    case "name_collision": return "重名：换了个名字存"
    case "name_changed": return "目标盘存不了原来的名字：换了个名字存"
    case "kept_aside": return "目标文件夹里原来就有的：没覆盖，改名留着"
    case "changed_in_copy": return "你在拷贝里改过的：保持你改的样子"
    case "empty_folder_now": return "上次读不出的文件夹，这次是空的"
    case "empty_now": return "原盘上变成了空文件：拷贝里留着有内容的那一份"
    case "dates": return "日期没带过来"
    case "flags": return "“锁定/隐藏”没带过来"
    case "xattr": return "标签等附加信息没带过来"
    case "not_regular_file": return "特殊文件：里面没有可拷的内容"
    case "skipped_overwritten": return "没读：它的位置已经给了别的文件，救不回了"
    case "place_free": return "读出来了，但它的位置标着“空闲”：打开看看"
    case "length_doubtful": return "读出来了，但它的长度可能记错了"
    case "same_folder": return "和另一个文件夹是同一个：里面的列在那边"
    case "unclaimed": return "盘上有一块内容找不到属于哪个文件"
    case "disk_incomplete": return "盘的一部分没看到"
    case "partly_overwritten": return "拷了，但可能有一段是别的文件的内容"
    case "hit_on_disk": return "拷了，但里面有一小段被盖坏了"
    case "trash_unread": return "废纸篓里的东西没拷"
    case "trash_partly": return "废纸篓只拷了你自己扔的"
    case "same_disk": return "拷贝和原盘在同一块硬盘上"
    case "exfat_over_16tib": return "拷之前没体检"
    case "gone_both": return "盘上和拷贝里都删了：不再找它"
    case "marks_differ": return "标签或注释和盘上的不一样：拷贝里的没动"
    case "skip_unmatched": return "说好不拷的，盘上没有这个"
    case "half_left": return "以前拷到一半的文件，还留在拷贝里"
    case JobProblems.renamed: return "换了名字：按新名字已经拷到了"
    // (what the app itself has found, see `CountJob` and `VolumeState.lost`)
    case "now_missing": return "现在不在那里了"
    case "now_changed": return "和当时写下的不一样了"
    case "lost_part": return "在盘上就坏了一段：拷贝里也一样"
    case "lost_maybe": return "在盘上可能就坏了一段：拷贝里也一样"
    case "lost_all": return "在盘上就没了内容：没法拷"
    case "lost_other": return "在盘上就没了内容：拷贝里的那份，多半是别的文件的内容"
    case "lost_hole": return "拷贝里的不完整：完整的在读出来的文件夹里"
    case "lost_theirs": return "拷贝里的改过了：盘上原来的那一份没有拷贝"
    case "lost_missing": return "拷贝里没有了"
    case "lost_readMissing": return "读出来的那份没有了"
    case "lost_readTheirs": return "读出来的改过了：盘上原来的那一份没有拷贝"
    case "lost_unread": return "没拷到，直接读盘也没找到"
    default: return kind
    }
}

// MARK: - extract

final class ExtractJob: ObservableObject {
    enum State: Equatable {
        case waitingForPassword, extracting, verifying, finished, stopping, stopped, failed(String)
        /// The app was gone in the middle of it.
        case cutOff
    }
    let id: UUID
    let source: MountedVolume
    @Published private(set) var place: JobPlace
    private(set) var target: Target
    /// The finished copy whose gaps are read too; nil: only what the Mac cannot see.
    let after: UUID?
    /// What that copy lacked.
    let asked: CopyGaps?
    /// What the last check said the disk holds (see `CheckReport.key`), and which one that was.
    let key: String?
    let report: URL?
    @Published var state: State = .waitingForPassword
    @Published var stats = ExtractStats()
    @Published var verify = VerifyStats()
    @Published var current = ""
    /// 0: everything that was to be read is read out completely; nil: not finished
    @Published var code: Int32?
    /// 0: all of it is right on the disk it was written to; nil: not checked
    @Published var verifyCode: Int32?
    /// In its list: files that were read out, but that the person has to look at; and everything else that is wrong.
    private(set) var toLookAt = 0
    private(set) var otherProblems = 0
    @Published private(set) var part = 0
    @Published var found: Whereabouts?
    var sample: JobSample?
    /// What came of going through all of its list, since the files were last found where they are.
    @Published var counted: Tally?
    private(set) var mark: ListMark?
    private(set) var endedAt: Date?
    private(set) var ended = TimeInterval.infinity
    var onEnd: (() -> Void)?
    /// The password was typed: now it reads.
    var onBegin: (() -> Void)?
    /// As with a copy.
    var atEnd: (() -> () -> () -> Void)?
    private var run: CLIRun?
    private var verifyRun: CLIRun?
    /// Nobody has typed the password: nothing was read.
    var wasRefused: Bool { if case .failed(let m) = state { return m == Self.noPassword }; return false }
    static let noPassword = "没有输入密码，没有开始读出。"
    private var tail: ProgressTail?
    private let stopURL: URL?
    private var gotResult = false
    private var isOver = false

    /// The kinds of lines that are about a file whose content is there: only the person can say whether it is what it should be.
    static let lookKinds: Set<String> = ["ENTRY_DAMAGED", "entry_damaged", "place_free", "length_doubtful"]

    var isActive: Bool {
        switch state {
        case .waitingForPassword, .extracting, .verifying, .stopping: return true
        default: return false
        }
    }

    var destination: String { place.files }
    var logDir: String { place.log }

    /// All that was to be read is there, and checked.  (It may have files in it that should be looked at.)
    var isComplete: Bool {
        state == .finished && verifyCode == 0 && (code == 0 || code == 1 && toLookAt > 0 && otherProblems == 0)
            && stats.failed + stats.foldersUnread + stats.damaged == 0
    }
    /// And nothing is left to say about it.
    var allGood: Bool { isComplete && toLookAt == 0 }
    /// What was read out is not to be found where it was, or not to be recognised.
    var isLost: Bool { stats.files > 0 && found?.isLost == true }

    /// `hidden`: what the last check has found that the Mac does not show: a read-out that does not say which disk it is of is known by it.
    static func place(in folder: URL, source: MountedVolume, hidden: [HiddenItem]) -> JobPlace {
        JobPlace(in: folder.path, name: safeFileName(source.name), files: "_Mac看不到的文件", log: "_Mac看不到的文件_记录",
                 tag: "extract", source: source.mountPoint, hidden: hidden)
    }

    init(source: MountedVolume, place: JobPlace, target: Target? = nil, after copy: CopyJob?, report: URL?, key: String?) {
        id = UUID()
        self.source = source
        self.place = place
        self.after = copy?.id
        asked = copy?.lacks
        self.report = report
        self.key = key
        if missingDisk(of: place.log) == nil {
            try? FileManager.default.createDirectory(atPath: place.log, withIntermediateDirectories: true)
        }
        self.target = target ?? Target(of: place.log)
        let base = "\(safeFileName(source.name))_\(stamp())"
        let prog = AppPaths.work.appendingPathComponent(base + ".extract.progress")
        let errf = AppPaths.work.appendingPathComponent(base + ".extract.stderr")
        let stop = AppPaths.work.appendingPathComponent(base + ".extract.stop")
        stopURL = stop
        FileManager.default.createFile(atPath: prog.path, contents: nil)
        let admin = !FileManager.default.isReadableFile(atPath: source.rawDevice)
        var args = ["extract", source.rawDevice, place.files, "--log", place.log, "--owner", "\(getuid()):\(getgid())",
                    "--progress", prog.path, "--stop-file", stop.path, "--while", "\(getpid())"]
        if let u = source.uuid { args += ["--uuid", u] }
        if let c = copy {
            args += ["--copied", c.manifest]
            if c.trash { args.append("--trash") }
        } else { args.append("--hidden-only") }             // (the copy that is made after it has the rest, and says what it lacks)
        let t = ProgressTail(url: prog)
        t.onEvent = { [weak self] ev, d in self?.handle(ev, d) }
        tail = t
        let r = CLIRun()
        r.onExit = { [weak self] status, err in self?.exited(status, err, errf) }
        run = r
        state = admin ? .waitingForPassword : .extracting
        do {
            try r.start(args, admin: admin, prompt: adminPrompt("直接从“\(source.name)”读出 Mac 看不到的文件"), stderrFile: errf)
            t.start()
        } catch {
            over(.failed(error.localizedDescription))
        }
    }

    /// A read-out of another day, as it ended then.
    init(_ k: KeptDisk.ReadOut) {
        id = k.id
        source = k.source
        place = JobPlace(files: k.files, log: k.log)
        target = k.target
        after = k.after
        asked = k.asked
        report = k.report.map { URL(fileURLWithPath: $0) }
        key = k.key
        code = k.code
        verifyCode = k.verifyCode
        stats = k.stats.value
        verify = k.verify.value
        toLookAt = k.toLookAt
        otherProblems = k.otherProblems
        mark = k.mark
        counted = k.amiss.map { Tally(list: $0, look: nil, at: 0, took: 0) }
        stopURL = k.stop.map { URL(fileURLWithPath: $0) }
        endedAt = k.ended
        ended = 0
        isOver = true
        switch k.how {
        case .running:
            state = .cutOff
            // as administrator the tool does not end with the app: it would still be at work, and nothing could go on as long as it is
            if let f = stopURL, !isOpenTwice { FileManager.default.createFile(atPath: f.path, contents: nil) }
        case .finished: state = .finished
        case .stopped: state = .stopped
        case .failed: state = .failed(k.message ?? "")
        }
    }

    var kept: KeptDisk.ReadOut {
        var k = KeptDisk.ReadOut(id: id, source: source, files: place.files, log: place.log, target: target, key: key, report: report?.path, after: after, asked: asked,
                                 ended: isActive ? Date() : endedAt, how: .running, code: code, verifyCode: verifyCode,
                                 stats: Numbers(stats), verify: Numbers(verify), toLookAt: toLookAt, otherProblems: otherProblems, mark: mark, stop: stopURL?.path,
                                 amiss: counted?.old?.list)
        switch state {
        case .finished: k.how = .finished
        case .stopping, .stopped: k.how = .stopped
        case .failed(let m): k.how = .failed; k.message = m
        case .waitingForPassword, .extracting, .verifying, .cutOff: break
        }
        return k
    }

    func stop() {
        guard isActive else { return }
        if state == .verifying { verifyRun?.terminate(); state = .stopping; return }
        state = .stopping
        if let f = stopURL { FileManager.default.createFile(atPath: f.path, contents: nil) }
        if run?.admin == false { run?.terminate() }
    }

    /// The disk with the files has another name now, or their folder.
    func relocate(_ p: JobPlace, _ t: Target) {
        guard !isActive else { return }
        place = p
        target = t
    }

    private func handle(_ ev: [String: Any], _ d: Data) {
        switch ev["event"] as? String {
        case "progress":
            begins()
            if let s = try? JSONDecoder().decode(ExtractStats.self, from: d) { stats = s }
            current = ev["current"] as? String ?? current
        case "log":
            begins()
            current = ev["message"] as? String ?? current
        case "done":
            gotResult = true
            if let s = try? JSONDecoder().decode(ExtractStats.self, from: d) { stats = s }
            let c = Int32(ev["code"] as? Int ?? 1)
            if c == 3 || state == .stopping { over(.stopped); return }
            code = c
            if stats.files + stats.damaged > 0 { startVerify() } else {
                verifyCode = c                                // nothing was read out: nothing to check
                over(.finished)
            }
        case "error":
            gotResult = true
            over(.failed(ev["message"] as? String ?? "读出失败"))
        default: break
        }
    }

    private func begins() {
        guard state == .waitingForPassword else { return }
        state = .extracting
        onBegin?()
    }

    private func exited(_ status: Int32, _ err: String, _ errFile: URL) {
        tail?.stop()
        guard !gotResult else { return }
        if state == .stopping { over(.stopped); return }
        if cancelledByUser(err) { over(.failed(Self.noPassword)); return }
        let fileErr = (try? String(contentsOf: errFile, encoding: .utf8)) ?? ""
        let msg = (fileErr + err).trimmingCharacters(in: .whitespacesAndNewlines)
        over(.failed(msg.isEmpty ? "读出意外结束（代码 \(status)）。" : msg))
    }

    /// Re-read what was written and compare with the checksums taken while reading the disk.
    private func startVerify() {
        state = .verifying
        part = 1
        current = ""
        let r = CLIRun()
        r.onLine = { [weak self] l in
            guard let self = self, let d = l.data(using: .utf8),
                  let ev = (try? JSONSerialization.jsonObject(with: d)) as? [String: Any] else { return }
            if let v = try? JSONDecoder().decode(VerifyStats.self, from: d), ev["event"] as? String != "done" { self.verify = v }
            if ev["event"] as? String == "progress" { self.current = ev["current"] as? String ?? "" }
            // ("done" would also say whether everything could be read out: that is known already)
            if ev["event"] as? String == "verified" { self.verifyCode = Int32(ev["code"] as? Int ?? 1) }
        }
        r.onExit = { [weak self] status, _ in
            guard let self = self else { return }
            self.over(self.state == .stopping || status == 3 ? .stopped : .finished)
        }
        verifyRun = r
        do { try r.start(["verify", destination, "--log", logDir, "--tag", "extract", "--progress-json"], admin: false) } catch {
            over(.failed(error.localizedDescription))
        }
    }

    /// It has ended; as with a copy, its list is read first.
    private func over(_ s: State) {
        guard !isOver else { return }
        isOver = true
        endedAt = Date()
        ended = uptime()
        func tell() { state = s; onEnd?() }
        guard s == .finished else { tell(); return }
        let dir = logDir, more = atEnd?()
        DispatchQueue.global(qos: .userInitiated).async {
            let list = (dir as NSString).appendingPathComponent("extract.manifest.tsv")
            let l = JobProblems(logDir: dir, tag: "extract", cap: 1), some = JobSample(manifest: list), mark = ListMark(list), rest = more?()
            let look = l.groups.filter { Self.lookKinds.contains($0.kind) }, other = l.groups.filter { !$0.isNote && !Self.lookKinds.contains($0.kind) }
            DispatchQueue.main.async {
                self.toLookAt = look.reduce(0) { $0 + $1.count }
                self.otherProblems = other.reduce(l.unreadable == nil ? 0 : 1) { $0 + $1.count }
                self.sample = some
                self.mark = mark
                rest?()
                tell()
            }
        }
    }
}

// MARK: - the last look at the copies

/// Looks for every file that the lists of a copy and of a read-out name: is it there, as large and as old as it was written?
final class CountJob: ObservableObject {
    @Published private(set) var done = 0
    @Published private(set) var all = 0
    private(set) var copy = ListCheck(), readOut = ListCheck()
    /// Why it did not come to its end.
    private(set) var failure: String?
    let copyID: UUID, readOutID: UUID?
    /// The check of the disk that it goes with (see `CheckJob.began`), if it is a part of the last look.
    let look: TimeInterval?
    /// It is not the last look, but goes over what that has seen once more.
    let isQuiet: Bool
    let began = uptime()
    private let flag = StopFlag()

    /// `then` hears of the end on the main thread, unless it was stopped.
    /// `lost`: what the check has found to have no content of its own on the disk any more.
    init(_ c: CopyJob, _ e: ExtractJob?, lost: [String], look: TimeInterval?, isQuiet: Bool, then: @escaping (CountJob) -> Void) {
        copyID = c.id
        readOutID = e?.id
        self.look = look
        self.isQuiet = isQuiet
        let a = c.place, b = e?.place, stop = flag
        DispatchQueue.global(qos: .utility).async {
            func tell(_ n: Int, _ m: Int) { DispatchQueue.main.async { self.done = n; self.all = m } }
            var copy = ListCheck(), readOut = ListCheck(), failure: String?
            do {
                copy = try ListCheck(log: a.log, tag: "copy", files: a.files, lost: lost, stop: stop, progress: tell)
                if let b { readOut = try ListCheck(log: b.log, tag: "extract", files: b.files, stop: stop, progress: tell) }
            } catch { failure = "\(error)" }
            DispatchQueue.main.async {
                guard !stop.isSet else { return }
                self.copy = copy
                self.readOut = readOut
                self.failure = failure
                then(self)
            }
        }
    }

    func stop() { flag.set() }

    /// For pictures, as below.
    init(posing n: Int, of m: Int, look t: TimeInterval) {
        (done, all, copyID, readOutID, look, isQuiet) = (n, m, UUID(), nil, t, false)
    }
}

// MARK: - pictures

// As if they were running (see DevHarness.swift).

extension CheckJob {
    func pose(_ s: State, _ share: Double, detail d: String = "") { (state, reach, phase, detail) = (s, share, d.isEmpty ? "" : "walk", d) }
}

extension CopyJob {
    func pose(_ s: State, part p: Int, rate r: Double, left: Double, mode m: SpeedMode, wait w: Wait?) {
        (state, part, rate, eta, mode, wait, ended) = (s, p, w == nil && m != .pause ? r : nil, w == nil && m != .pause ? left : nil, m, w, .infinity)
        pace = "auto: full"
    }
}

extension ExtractJob {
    func pose(_ s: State, part p: Int) { (state, part, ended) = (s, p, .infinity) }
}
