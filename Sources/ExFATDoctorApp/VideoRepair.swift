import Foundation
import AppKit
import Combine
import ExFATCore

// 「修视频」: cameras write the index of an MP4 / MOV video (the 'moov' box: where every frame is) when recording
// ends, usually at the end of the file.  A video cut short - recording or copying interrupted - loses it and will not
// open, although the pictures and sound before the cut are still there.  There are two ways to get them back, and the
// page takes the one that fits the camera: "exfat-doctor rebuild-index" (ExFATCore/IndexRebuild.swift) for DJI and
// iPhones, untrunc for the others.  Both write a new index, with a good video from the same camera as the model; some
// iPhone videos carry a spare index and need no model.  framecheck then decodes every frame of the result.  All three
// helpers sit next to the app's executable (untrunc and framecheck: scripts/build_video_tools.sh; licences and sources in
// Resources/开源组件).  The videos are only read; the repaired one is a new file in a folder the user picks, never on an
// affected exFAT disk.

enum VideoTools {
    static func path(_ name: String) -> String {
        if let u = Bundle.main.url(forAuxiliaryExecutable: name) { return u.path }
        return Bundle.main.executableURL!.deletingLastPathComponent().appendingPathComponent(name).path
    }
    static let untrunc = path("untrunc")
    static let framecheck = path("framecheck")
    /// licences and sources of the two open-source programs inside the app
    static var openSourceFolder: URL? { Bundle.main.resourceURL?.appendingPathComponent("开源组件", isDirectory: true) }

    static let missing: String? = {
        let gone = [untrunc, framecheck, AppPaths.cli].filter { !FileManager.default.isExecutableFile(atPath: $0) }
        if gone.isEmpty { return nil }
        return "找不到软件的组成部分 \(gone.map { ($0 as NSString).lastPathComponent }.joined(separator: "、"))。请重新安装 exFAT 硬盘医生。"
    }()
}

// MARK: - words for numbers

/// "3.1 秒", "42 秒", "1 分 30 秒", "1 小时 2 分 3 秒": the length of a clip.
func clipTime(_ s: Double) -> String {
    guard s.isFinite, s >= 0 else { return "—" }
    if s < 10 { return String(format: "%.1f 秒", s) }
    let t = Int(s.rounded())
    if t < 60 { return "\(t) 秒" }
    if t < 3600 { return "\(t / 60) 分 \(t % 60) 秒" }
    return "\(t / 3600) 小时 \((t % 3600) / 60) 分 \(t % 60) 秒"
}

/// 25, 29.97, 59.94, 23.98
func fpsText(_ f: Double) -> String {
    let r = (f * 100).rounded() / 100
    if abs(r - r.rounded()) < 0.001 { return String(Int(r.rounded())) }
    var s = String(format: "%.2f", r)
    if s.hasSuffix("0") { s.removeLast() }
    return s
}

func codecName(_ c: String) -> String {
    let names = ["h264": "H.264", "hevc": "HEVC", "prores": "ProRes", "av1": "AV1", "vp9": "VP9", "mjpeg": "Motion JPEG",
                 "dnxhd": "DNxHD", "mpeg2video": "MPEG-2", "mpeg4": "MPEG-4", "aac": "AAC", "alac": "ALAC", "mp3": "MP3",
                 "ac3": "AC-3", "eac3": "E-AC-3", "opus": "Opus", "flac": "FLAC"]
    if let n = names[c] { return n }
    if c.hasPrefix("pcm_") {
        let bits = c.dropFirst(4).filter(\.isNumber)
        return bits.isEmpty ? "PCM" : "PCM \(bits) 位"
    }
    return c.uppercased()
}

// MARK: - what framecheck prints (VideoTools/framecheck.c)

struct FCStream: Decodable, Equatable {
    var index: Int
    var type: String
    var codec: String
    var tag: String?
    var width: Int?
    var height: Int?
    var fps: Double?
    var sampleRate: Int?
    var channels: Int?
    var frames: Int64?
    var indexEntries: Int64?
    var beyondEnd: Int64?
    var insideUntil: Double?
    var duration: Double?
    var bitRate: Int64?
    var attachedPic: Bool?
}

struct FCInfo: Decodable, Equatable {
    var file: String
    var size: Int64
    var format: String
    var duration: Double?
    var bitRate: Int64?
    var streams: [FCStream]

    var video: FCStream? { streams.first { $0.type == "video" && $0.attachedPic != true } }
    var audio: FCStream? { streams.first { $0.type == "audio" } }
    /// some entries of the index point past the end of the file: the file was cut after its index was written
    var isCut: Bool { streams.contains { ($0.type == "video" || $0.type == "audio") && ($0.beyondEnd ?? 0) > 0 } }
    var insideUntil: Double? { video?.insideUntil ?? audio?.insideUntil }
    var length: Double? { duration ?? video?.duration ?? audio?.duration }
    var hasPicturesOrSound: Bool { video != nil || audio != nil }

    /// "HEVC · 3840 × 2160 · 59.94 帧/秒 · 1 分 30 秒 · 声音 PCM 16 位"
    var summary: String {
        var parts: [String] = []
        if let v = video {
            parts.append(codecName(v.codec))
            if let w = v.width, let h = v.height, w > 0 { parts.append("\(w) × \(h)") }
            if let f = v.fps, f > 0 { parts.append("\(fpsText(f)) 帧/秒") }
        }
        if let l = length { parts.append(clipTime(l)) }
        if let a = audio { parts.append("声音 " + codecName(a.codec)) } else if video != nil { parts.append("没有声音") }
        return parts.joined(separator: " · ")
    }
}

struct FCStreamResult: Decodable, Equatable {
    var index: Int
    var type: String
    var codec: String
    var decoded: Bool
    var packets: Int64
    var frames: Int64
    var corruptPackets: Int64
    var errors: Int64
    var loggedErrors: Int64
    var firstErrorAt: Double?
    var lastFrameAt: Double?
    var note: String?
}

struct FCDone: Decodable, Equatable {
    var ok: Bool
    var probe: Bool
    var opened: Bool
    var stopped: Bool
    var cut: Bool
    var errors: Int64
    var readErrors: Int64
    var decodedUntil: Double?
    var elapsed: Double?
    var streams: [FCStreamResult]
    var messages: [String]

    var videoFrames: Int64 { streams.filter { $0.type == "video" }.reduce(0) { $0 + $1.frames } }
    var anyFrames: Bool { streams.contains { $0.frames > 0 } }
    var firstErrorAt: Double? { streams.compactMap { $0.firstErrorAt }.min() }
    var skipped: Int { streams.filter { !$0.decoded }.count }
    var noIndex: Bool { messages.contains { $0.contains("moov atom not found") } }
    /// the file could not be read to its end: the disk is gone, or has a bad spot.  That says nothing about the video.
    var readFailed: Bool { readErrors > 0 || messages.contains { $0.contains("cannot read the file") } }
}

enum FCEvent {
    case info(FCInfo)
    case progress(fraction: Double?, seconds: Double?)
    case done(FCDone)
}

func decodeFCEvent(_ line: String) -> FCEvent? {
    guard line.hasPrefix("{"), let d = line.data(using: .utf8),
          let o = (try? JSONSerialization.jsonObject(with: d)) as? [String: Any], let ev = o["event"] as? String else { return nil }
    let dec = JSONDecoder()
    dec.keyDecodingStrategy = .convertFromSnakeCase
    switch ev {
    case "info": return (try? dec.decode(FCInfo.self, from: d)).map { .info($0) }
    case "progress": return .progress(fraction: o["fraction"] as? Double, seconds: o["seconds"] as? Double)
    case "done": return (try? dec.decode(FCDone.self, from: d)).map { .done($0) }
    default: return nil
    }
}

struct FCProbe: Equatable {
    var info: FCInfo?
    var done: FCDone?
    var opened: Bool { done?.opened == true && info != nil }
}

/// `framecheck --probe`: opens the file and says what is in it (a fraction of a second), off the main thread.
func probeVideo(_ url: URL, done: @escaping (FCProbe) -> Void) {
    DispatchQueue.global(qos: .userInitiated).async {
        var r = FCProbe()
        let p = Process()
        p.executableURL = URL(fileURLWithPath: VideoTools.framecheck)
        p.arguments = ["--probe", url.path]
        let out = Pipe()
        p.standardOutput = out
        p.standardError = FileHandle.nullDevice
        p.standardInput = FileHandle.nullDevice
        if (try? p.run()) != nil {
            let d = out.fileHandleForReading.readDataToEndOfFile()
            p.waitUntilExit()
            for line in String(decoding: d, as: UTF8.self).split(separator: "\n") {
                switch decodeFCEvent(String(line)) {
                case .info(let i)?: r.info = i
                case .done(let x)?: r.done = x
                default: break
                }
            }
        }
        DispatchQueue.main.async { done(r) }
    }
}

// MARK: - running a helper

/// Runs one of the helpers.  Its output (stdout and stderr together) arrives line by line on the main thread,
/// split at \n and at the \r untrunc ends its percentages with; then onExit, once the output is all read.
final class ToolRun {
    private let process = Process()
    private let queue = DispatchQueue(label: "exfatdoctor.videotool")
    private var buffer = Data()
    private var lastLine = ""
    private var gotEOF = false
    private var status: Int32?
    private var reported = false
    var onLine: ((String) -> Void)?
    var onExit: ((Int32) -> Void)?
    var isRunning: Bool { process.isRunning }

    func start(_ tool: String, _ args: [String]) throws {
        guard FileManager.default.isExecutableFile(atPath: tool) else {
            throw NSError(domain: "exfatdoctor", code: 1, userInfo: [NSLocalizedDescriptionKey: VideoTools.missing ?? "找不到 \(tool)"])
        }
        process.executableURL = URL(fileURLWithPath: tool)
        process.arguments = args
        let out = Pipe()
        process.standardOutput = out
        process.standardError = out
        process.standardInput = FileHandle.nullDevice
        out.fileHandleForReading.readabilityHandler = { [weak self] h in
            let d = h.availableData
            if d.isEmpty { h.readabilityHandler = nil }
            self?.queue.async {
                if d.isEmpty { self?.gotEOF = true; self?.finishIfDone() } else { self?.feed(d) }
            }
        }
        process.terminationHandler = { [weak self] p in
            let s = p.terminationStatus
            self?.queue.async { self?.status = s; self?.finishIfDone() }
        }
        do {
            try process.run()
        } catch {
            out.fileHandleForReading.readabilityHandler = nil
            throw error
        }
    }

    /// SIGCONT first: a helper resting for the read pacer would not act on the SIGTERM until it runs again.
    func stop() {
        guard process.isRunning else { return }
        kill(process.processIdentifier, SIGCONT)
        process.terminate()
    }

    func signal(_ s: Int32) { if process.isRunning { kill(process.processIdentifier, s) } }

    private func feed(_ d: Data) {
        buffer.append(d)
        while let i = buffer.firstIndex(where: { $0 == 0x0A || $0 == 0x0D }) {
            let line = buffer[buffer.startIndex ..< i]
            buffer.removeSubrange(buffer.startIndex ... i)
            if !line.isEmpty { emit(Data(line)) }
        }
    }

    private func emit(_ d: Data) {
        let s = String(decoding: d, as: UTF8.self)
        guard s != lastLine else { return }      // untrunc prints the same percentage many times
        lastLine = s
        DispatchQueue.main.async { self.onLine?(s) }
    }

    private func finishIfDone() {
        guard gotEOF, let s = status, !reported else { return }
        reported = true
        if !buffer.isEmpty { emit(buffer); buffer.removeAll() }
        DispatchQueue.main.async { self.onExit?(s) }
    }
}

/// macOS' user-space exFAT driver can make Finder hang while a program reads a file on such a disk without pause.  So
/// while someone uses the Mac, a helper that reads a file on an exFAT disk runs 5 s and rests 2 s (like the copy's
/// "自动" speed); after 5 minutes without keyboard or mouse input it runs at full speed.
final class ReadPacer {
    private weak var run: ToolRun?
    private var timer: Timer?
    private var since = Date()
    private var resting = false

    init(_ run: ToolRun) {
        self.run = run
        let t = Timer(timeInterval: 0.25, repeats: true) { [weak self] _ in self?.tick() }
        RunLoop.main.add(t, forMode: .common)       // also while a menu or an open panel is up
        timer = t
    }

    private func tick() {
        guard let r = run, r.isRunning else { stop(); return }
        let now = Date()
        let inUse = Pacer.userIdleSeconds() < 300
        if resting {
            if now.timeIntervalSince(since) >= 2 || !inUse { r.signal(SIGCONT); resting = false; since = now }
        } else if inUse && now.timeIntervalSince(since) >= 5 {
            r.signal(SIGSTOP)
            resting = true
            since = now
        }
    }

    func stop() {
        timer?.invalidate()
        timer = nil
        if resting { run?.signal(SIGCONT); resting = false }
    }
}

func isOnExFAT(_ url: URL) -> Bool { ExFATCore.volume(containing: url.path)?.fsType == "exfat" }

/// The size of the file (through a symbolic link, if it is one).
func fileSize(_ url: URL) -> UInt64 {
    var st = stat()
    return stat(url.path, &st) == 0 ? UInt64(st.st_size) : 0
}

/// Two paths for the same file (also through links)?
func sameFile(_ a: URL, _ b: URL) -> Bool {
    var x = stat(), y = stat()
    guard stat(a.path, &x) == 0, stat(b.path, &y) == 0 else { return a.standardizedFileURL == b.standardizedFileURL }
    return x.st_dev == y.st_dev && x.st_ino == y.st_ino
}

/// `folder/stem.ext`, or `stem 2.ext`, `stem 3.ext` ... if that name is taken.
func freeName(in folder: URL, stem: String, ext: String) -> URL {
    let e = ext.isEmpty ? "" : "." + ext
    var u = folder.appendingPathComponent(stem + e)
    var n = 2
    while FileManager.default.fileExists(atPath: u.path) {
        u = folder.appendingPathComponent("\(stem) \(n)\(e)")
        n += 1
    }
    return u
}

// MARK: - the repair

/// The two ways to repair.
enum RepairWay { case untrunc, rebuild }

/// The parts of a repair as they are shown.
struct RepairParts: Equatable {
    var names: [String]
    var icons: [String]
    static let withReference = RepairParts(names: ["看那段好的", "找画面", "写出文件", "逐帧检查"],
                                           icons: ["eye", "magnifyingglass", "square.and.arrow.down", "checkmark.seal"])
    /// an iPhone's spare index is inside
    static let withSpareIndex = RepairParts(names: ["读备用的目录", "写出文件", "逐帧检查"],
                                            icons: ["list.bullet", "square.and.arrow.down", "checkmark.seal"])

    func number(of p: VideoRepairJob.Phase) -> Int {
        let i: Int
        switch p {
        case .reference: i = 0
        case .finding: i = 1
        case .writing: i = 2
        case .checking: i = 3
        }
        return max(0, i - (4 - names.count))
    }
}

/// How a repair came out, in plain numbers (also drawn with made-up numbers for development pictures).
struct RepairOutcome {
    enum Kind { case good, partial, withErrors }
    var kind: Kind
    var seconds: Double?
    var estimate: Double?
    var frames: Int64
    var errors: Int64
    var firstErrorAt: Double?
    /// about how many seconds the repair program could not make sense of, at the end
    var unknown: Double?
    /// about how many seconds in the middle hold nothing at all
    var blank: Double?
    /// about how many seconds in the middle are damaged; what is before and behind them follows on directly
    var gap: Double?
    /// about how many seconds at the start are damaged
    var start: Double?
    /// where on the whole length (`estimate`) the parts are that are missing at the start and in the middle
    var holes: [ClosedRange<Double>] = []
    /// the reference has sound, this one has none
    var noSound = false
    /// this many short pieces of sound are missing
    var soundGaps = 0
    /// so many places in the sound are nothing but zeros (the disk lost a block there): where the first one is, the seconds of all
    var blankSound = 0
    var blankSoundAt: Double?
    var blankSoundSeconds = 0.0
    /// what is missing at the end was not in the video's own spare index yet: no other reference can help
    var bySpareIndex = false

    /// far shorter than the video must be, though nothing says what is missing
    var tooShort = false

    // what rebuild-index says besides (RebuildReport)
    /// what is missing at the end is not in the file at all: its rest is empty
    var emptyEnd = false
    /// so much of what is missing at the end is empty, if not all of it is
    var emptyPart: Double?
    /// so many other recordings lie in the file as well; they were left out
    var others = 0
    /// the start of the file is lost, so the longest recording in it was taken
    var tookLongest = false
    /// what follows a damaged place may belong to another recording
    var unsure = false
    /// pictures that are damaged themselves
    var badPictures = 0
    /// the reference stores its sound in another way, or has none: only the pictures were repaired
    var otherSound = false
    /// an iPhone's recording: how its sound is stored depends on the app that recorded it
    var fromPhone = false
    /// the start of the recording is lost, so nothing said what it was made with: the reference was not compared with it
    var notCompared = false
    /// the last pictures have no sound, for so many seconds: the recording was cut before their sound was written
    var silentEnd: Double?
    /// so much longer than the picture the sound is (shorter: below 0), too much to be right
    var soundOff: Double?
    /// where the picture stood still while the sound went on, and for how long: the recording app paused
    var stills: [RebuildReport.Still] = []
    /// the check of every frame was stopped: only what the repair itself said is known
    var unchecked = false

    /// a few pictures of a whole video
    var hardlyAnything: Bool { kind != .good && (seconds ?? 0) < min(0.5, 0.1 * (estimate ?? 0)) }

    /// how long the whole video would be, as far as something is known to be missing
    var whole: Double {
        let s = seconds ?? 0
        return unknown != nil || blank != nil || gap != nil || start != nil || tooShort ? max(estimate ?? s, s) : s
    }

    /// where a place of the repaired video is on the whole length: what is missing before it counts, too
    func place(_ t: Double) -> Double {
        holes.reduce(t) { $1.lowerBound <= $0 ? $0 + $1.upperBound - $1.lowerBound : $0 }
    }

    /// the whole length is there, but not all of the sound
    var onlySoundMissing: Bool {
        (noSound || soundGaps > 0 || blankSound > 0 || otherSound || soundOff != nil) && unknown == nil && blank == nil && gap == nil && start == nil
            && others == 0 && badPictures == 0 && (seconds ?? 0) >= 0.9 * (estimate ?? 0)
    }
}

final class VideoRepairJob: ObservableObject {
    enum Phase: Equatable { case reference, finding, writing, checking }
    enum State: Equatable { case running(Phase), stopping, finished, stopped, failed(String) }
    let broken: URL
    /// nil: the video's own spare index does
    let reference: URL?
    let folder: URL
    let way: RepairWay
    /// how long the repaired video should be: the broken file's size at the reference's bytes per second
    let estimatedSeconds: Double?
    /// what the reference has, so the repaired video should have it, too
    let wantsPicture: Bool
    let wantsSound: Bool
    private(set) var output: URL
    private let temp: URL
    @Published var state: State = .running(.reference)
    @Published var fraction: Double?
    @Published var checkedUntil: Double?
    @Published var paced = false
    @Published var log: [String] = []
    @Published var info: FCInfo?
    @Published var done: FCDone?
    @Published var keptOutput = false          // stopped while checking: the repaired file was kept
    @Published var trashedTemp = false
    @Published var endedAt: Date?
    let startedAt = Date()
    private var run: ToolRun?
    private var pacer: ReadPacer?
    private var stopRequested = false
    private var checking = false
    /// asked once: the video may have been moved, or its disk be gone, when the result is drawn again
    private let brokenBytes: UInt64
    private var settled = false                // the app is quitting and has put the files in place
    private var lastError = ""
    private var says = UntruncSays.Run()
    /// there is nothing behind the place where the repair program gave up
    private var restIsBlank = false
    /// what rebuild-index says at its end
    private var report: RebuildReport?
    private var trouble: RebuildError?
    /// this way did not get much out of it, and the other one may
    @Published var otherWayHelps = false
    /// an iPhone's own video without a spare index: no other reference helps
    let onlySpareIndexHelps: Bool
    /// what rebuild-index says went wrong
    private(set) var failure: RebuildError.Reason?
    /// why it failed: nothing to be found in the video (with this reference); or a disk, or a file that is not where it was
    private enum Fault { case video, disk }
    private var fault: Fault?

    var parts: RepairParts { reference == nil ? .withSpareIndex : .withReference }

    var isActive: Bool {
        switch state {
        case .running, .stopping: return true
        default: return false
        }
    }

    init(way: RepairWay, broken: URL, reference: URL?, folder: URL, estimatedSeconds: Double?, wantsPicture: Bool, wantsSound: Bool, onlySpareIndexHelps: Bool = false) {
        self.way = way
        self.onlySpareIndexHelps = onlySpareIndexHelps
        self.wantsPicture = wantsPicture
        self.wantsSound = wantsSound
        self.broken = broken
        brokenBytes = fileSize(broken)
        self.reference = reference
        self.folder = folder
        self.estimatedSeconds = estimatedSeconds
        let stem = broken.deletingPathExtension().lastPathComponent
        let ext = broken.pathExtension.isEmpty ? "mp4" : broken.pathExtension
        output = freeName(in: folder, stem: stem + "_修复", ext: ext)
        temp = freeName(in: folder, stem: stem + "_修复中（没写完）", ext: ext)
        startRepair()
    }

    private func startRepair() {
        let r = ToolRun()
        r.onLine = { [weak self] l in self?.repairLine(l) }
        r.onExit = { [weak self] status in self?.repairExited(status) }
        run = r
        do {
            switch way {
            case .untrunc:
                // -n: never wait for Enter; -dst: write exactly here (by default it writes next to the broken file)
                try r.start(VideoTools.untrunc, ["-n", "-dst", temp.path, reference?.path ?? "", broken.path])
            case .rebuild:
                try r.start(AppPaths.cli, ["rebuild-index", broken.path, temp.path, "--progress-json"]
                            + (reference.map { ["--reference", $0.path] } ?? []))
            }
            if isOnExFAT(broken) || reference.map(isOnExFAT) == true { pacer = ReadPacer(r); paced = true }
        } catch {
            fail(error.localizedDescription)
        }
    }

    private func note(_ l: String) {
        log.append(l)
        if log.count > 400 { log.removeFirst(log.count - 400) }
    }

    /// a line of rebuild-index: one JSON object
    private func rebuildLine(_ l: String) {
        guard let d = l.data(using: .utf8), let o = (try? JSONSerialization.jsonObject(with: d)) as? [String: Any], let event = o["event"] as? String else {
            note(l)
            return
        }
        switch event {
        case "progress":
            guard !stopRequested else { return }
            let now: Phase = o["phase"] as? String == "writing" ? .writing : .finding
            if state != .running(now) { state = .running(now) }
            fraction = o["part"] as? Double
        case "done": report = try? JSONDecoder().decode(RebuildReport.self, from: d); note(l)
        case "error": trouble = try? JSONDecoder().decode(RebuildError.self, from: d)
        default: note(l)
        }
    }

    private func repairLine(_ raw: String) {
        let l = raw.trimmingCharacters(in: .whitespaces)
        if l.isEmpty { return }
        if way == .rebuild { rebuildLine(l); return }
        // a percentage: "12.3%" after a \r, sometimes behind a short prefix
        if l.hasSuffix("%"), let last = l.split(separator: " ").last, let p = Double(last.dropLast()) {
            let f = min(max(p / 100, 0), 1)
            if f != fraction { fraction = f }
            return
        }
        if !stopRequested {
            if l.hasPrefix("Info: reading mdat from truncated file") { state = .running(.finding); fraction = 0 }
            if l.hasPrefix("Info: saving ") { state = .running(.writing); fraction = nil }
        }
        if let a = l.range(of: "Error: ") { lastError = String(l[a.upperBound...]) }
        says.hear(l)
        note(l)
    }

    private func repairExited(_ status: Int32) {
        pacer?.stop()
        pacer = nil
        guard !settled else { return }
        if stopRequested { trashTemp(); finish(.stopped); return }
        if way == .rebuild {
            if report != nil, fileSize(temp) > 0 { startCheck(); return }
            // (the name was free at the start; if rebuild-index found it taken, the file there is somebody else's)
            if trouble?.code != EEXIST { trashTemp() }
            if let t = trouble {
                failure = t.reason
                if t.reason == .read || t.reason == .write {
                    let f = t.path.map { UntruncSays.Failure(path: $0, writing: t.reason == .write, code: t.code) }
                    fail(f.map(words) ?? t.message, f.map(isLostReference) == true ? .video : .disk)
                } else {
                    fail(t.message, .video)
                }
            } else {
                fail("修复工具中途出错停下了，代码 \(status)。", .video)
            }
            return
        }
        if let f = says.failure {
            trashTemp()
            fail(words(f), isLostReference(f) ? .video : .disk)
            return
        }
        let said = lastError.isEmpty ? "" : "（修复工具说：\(lastError)）"
        if status != 0 {
            trashTemp()
            fail("修复工具中途出错停下了，代码 \(status)。" + said, .video)
            return
        }
        guard fileSize(temp) > 0 else {
            trashTemp()
            if !failedDisk() { fail("在坏视频里没认出和那段好的对得上的画面，没写出视频。" + said, .video) }
            return
        }
        guard let p = says.gaveUpAt, p < 1 else { startCheck(); return }
        // is there anything behind the place where it gave up?
        let path = broken.path
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let blank = UntruncSays.isBlank(path, from: p) == true
            DispatchQueue.main.async {
                guard let self = self, !self.settled else { return }
                self.restIsBlank = blank
                if self.stopRequested { self.trashTemp(); self.finish(.stopped) } else { self.startCheck() }
            }
        }
    }

    /// Just repaired, but the disk with the new video is gone?  Says so.
    private func failedDisk() -> Bool {
        guard let v = missingDisk(of: temp.path) else { return false }
        fail("刚修完，修好的视频所在的盘“\((v as NSString).lastPathComponent)”断开了。接好线，再修一次。", .disk)
        return true
    }

    /// The reference is not where it was, though its disk is there: the same again would fail the same way, another one has to be chosen.
    private func isLostReference(_ f: UntruncSays.Failure) -> Bool {
        !f.writing && f.code == ENOENT && f.path == reference?.path && missingDisk(of: f.path) == nil
    }

    /// What to say when a video could not be read to its end, or the repaired one not be written.
    private func words(_ f: UntruncSays.Failure) -> String {
        let u = URL(fileURLWithPath: f.path)
        let which = f.writing ? "修好的视频" : reference.map { sameFile(u, $0) || u.path == $0.path } == true ? "那段好的视频" : "坏视频"
        if let v = missingDisk(of: f.path) {
            return "修到一半，\(which)所在的盘“\((v as NSString).lastPathComponent)”断开了。接好线，再修一次。"
        }
        if f.writing { return f.diskFull ? "存修好视频的盘满了。换一个文件夹，再修一次。" : "修好的视频写不进去：\(f.why)。换一个文件夹，再修一次。" }
        if f.code == ENOENT { return "\(which)不在原来的地方了：移走了，或者改了名。重新选它，再修一次。" }
        if f.code == 0 { return "修的时候，\(which)变了：有别的程序在改它。等它弄完，再修一次。" }
        return "\(which)有一段读不出来：\(f.why)。多半是盘或者线的问题：换根线再修一次；还是不行，先把它拷到别的盘，修拷出来的那一份。"
    }

    private func startCheck() {
        checking = true
        state = .running(.checking)
        fraction = 0
        let r = ToolRun()
        r.onLine = { [weak self] l in self?.checkLine(l) }
        r.onExit = { [weak self] status in self?.checkExited(status) }
        run = r
        do {
            try r.start(VideoTools.framecheck, [temp.path])
            paced = isOnExFAT(temp)
            if paced { pacer = ReadPacer(r) }
        } catch {
            keepOutput()
            note("framecheck: \(error.localizedDescription)")
            fail("修出来的视频已经存好，但逐帧检查没能开始。" + (VideoTools.missing == nil ? "可以再查一遍。" : "请重新安装 exFAT 硬盘医生，再查它。"))
        }
    }

    private func checkLine(_ l: String) {
        switch decodeFCEvent(l) {
        case .info(let i)?: info = i
        case .progress(let f, let s)?:
            fraction = f
            if let s { checkedUntil = s }
        case .done(let d)?: done = d
        default: note(l)
        }
    }

    private func checkExited(_ status: Int32) {
        pacer?.stop()
        pacer = nil
        guard !settled else { return }
        if stopRequested {
            keepOutput()
            keptOutput = true
            finish(.stopped)
            return
        }
        if let d = done, d.readFailed {
            let gone = missingDisk(of: temp.path)
            keepOutput()
            fail("视频修完了，但逐帧检查时读不下去了："
                 + (gone.map { "“\(($0 as NSString).lastPathComponent)”断开了。接好线，再修一次。" }
                    ?? "它所在的盘有一段读不出来。换一个文件夹，再修一次。"), .disk)
            return
        }
        if done == nil, missingDisk(of: temp.path) == nil {
            keepOutput()
            fail("修出来的视频已经存好，但检查程序意外停下了（代码 \(status)）。可以再查一遍。")
            return
        }
        guard let d = done, d.opened, d.anyFrames, d.videoFrames > 0 || !wantsPicture else {
            trashTemp()
            if !failedDisk() {
                fail(done?.opened == true && says.gaveUpAt != nil
                     ? "在坏视频里没认出画面。" + (onlySpareIndexHelps ? "iPhone 自带相机录的普通视频，没有备用的目录就修不出来，换一段好的也一样。" : "换一段好的再试：同一台机器、同样设置拍的。")
                     : "修出来的文件打不开，里面没有能播放的画面。", .video)
            }
            return
        }
        keepOutput()
        finish(.finished)
    }

    func stop() {
        guard isActive, !stopRequested else { return }
        stopRequested = true
        state = .stopping
        run?.stop()
    }

    /// The app is quitting: stop, and put the files in place now (the main thread will not run again).
    func quitNow() {
        guard isActive else { return }
        stopRequested = true
        settled = true
        run?.stop()
        pacer?.stop()
        if checking { keepOutput() } else { trashTemp() }
    }

    /// The check was stopped: what the repair itself said is missing.
    var uncheckedOutcome: RepairOutcome? {
        guard keptOutput, report != nil || info != nil else { return nil }
        var o = outcome(of: nil)
        o.unchecked = true
        return o
    }

    var outcome: RepairOutcome? { state == .finished && done != nil ? outcome(of: done) : nil }

    private func outcome(of d: FCDone?) -> RepairOutcome {
        let secs = d?.decodedUntil ?? info?.length
        if let r = report { return outcome(d, r) }
        var o = RepairOutcome(kind: .good, seconds: secs, estimate: estimatedSeconds, frames: d?.videoFrames ?? 0,
                              errors: d?.errors ?? 0, firstErrorAt: d?.firstErrorAt, bySpareIndex: onlySpareIndexHelps)
        if let s = secs {
            var lost = says.lost(saved: s, of: Int64(clamping: brokenBytes))
            // a moment alone does not tell how much room a second takes: there the reference knows better
            if lost.unknown > 0, let est = estimatedSeconds, s < 2, s < est * 0.5 { lost.unknown = max(est - s - lost.blank, 0.1) }
            if lost.blank > 0 { o.blank = max(lost.blank, 0.1) }
            // (a last picture that is only half there is nothing to speak of)
            if !restIsBlank, lost.unknown >= 1 || (lost.unknown >= 0.2 && lost.unknown > s * 0.05) { o.unknown = lost.unknown }
            if o.blank != nil || o.unknown != nil { o.estimate = s + (o.blank ?? 0) + (o.unknown ?? 0) }
            let known = Double(brokenBytes) * (says.gaveUpAt ?? 1)
            if known > 0 { o.holes = says.blanks.map { Double($0.lowerBound) / known * (s + lost.blank) ... Double($0.upperBound) / known * (s + lost.blank) } }
        }
        o.noSound = wantsSound && d?.streams.contains { $0.type == "audio" && $0.frames > 0 } == false
        if o.unknown == nil, !restIsBlank, says.blankAtEnd == 0, let est = estimatedSeconds, let s = secs, s < est * 0.5 {
            o.tooShort = true
            o.estimate = max(est, o.estimate ?? 0)
        }
        if let d, !d.ok {
            o.kind = .withErrors
            o.errors = max(d.errors, 1)
        } else if o.blank != nil || o.unknown != nil || o.noSound || o.tooShort {
            o.kind = .partial
        }
        return o
    }

    /// rebuild-index says itself what it could not read.  `d` nil: the check of every frame was stopped.
    private func outcome(_ d: FCDone?, _ r: RebuildReport) -> RepairOutcome {
        let s = r.seconds, told = RebuildReport.worthTelling
        var o = RepairOutcome(kind: .good, seconds: s, estimate: s + r.lostAtStart + r.lostInside + r.lostAtEnd, frames: d?.videoFrames ?? Int64(r.pictures),
                              errors: d?.errors ?? 0, firstErrorAt: d?.firstErrorAt, soundGaps: r.badSound, bySpareIndex: r.method == .own)
        if r.lostAtEnd >= told {
            o.unknown = r.lostAtEnd
            o.emptyEnd = r.tailIsEmpty
            if !r.tailIsEmpty, r.emptyTail >= told { o.emptyPart = r.emptyTail }
        }
        // (however little: a recording that was only cut loses nothing at its start; shown as 0.1 s at least, like a gap)
        if r.lostAtStart > 0 { o.start = max(r.lostAtStart, 0.1) }
        if r.holes > 0 { o.gap = max(r.lostInside, 0.1) }
        o.others = r.others.count
        o.tookLongest = r.tookLongest
        o.unsure = r.startUnsure || r.gaps.contains { $0.unsure }
        o.badPictures = r.badPictures
        (o.blankSound, o.blankSoundAt, o.blankSoundSeconds) = (r.blankSound, r.blankSoundAt, r.blankSoundSeconds)
        o.otherSound = r.otherSound
        o.fromPhone = r.method != .groups
        o.notCompared = r.notCompared
        if r.silentEnd >= told, r.sound != nil, r.soundOff == nil, r.badSound == 0, !r.otherSound { o.silentEnd = r.silentEnd }
        o.soundOff = r.soundOff
        o.stills = r.stills
        var gone = r.lostAtStart                            // so much is missing before this place
        if o.start != nil { o.holes.append(0 ... gone) }
        for g in r.gaps {
            o.holes.append(g.at + gone ... g.at + gone + g.lost)
            gone += g.lost
        }
        // A few hundredths of a second that happened to be recognised are no sound; and more than one unknown place in every second
        // is sound that the reference does not have.  (A drone's recording has none: one damaged place there is not missing sound.)
        let heard = d?.streams.contains { $0.type == "audio" && $0.frames > 0 } ?? (r.sound != nil)
        // (A DJI recording keeps its sound between its pictures: where nothing lies there, it was recorded without sound, whatever the
        // reference has.  The command line says the same.)
        let expected = wantsSound && r.method != .groups
        o.noSound = (expected || r.sound != nil || Double(r.badSound) > s) && (!heard || r.badSound > 0 && (r.sound ?? 0) < s / 2)
        if o.noSound || r.otherSound { o.soundGaps = 0 }
        if d?.ok == false || r.badPictures > 0 {
            o.kind = .withErrors
            o.errors = max(d?.errors ?? 0, d?.ok == false ? 1 : 0)
            // (the repair reads the pictures themselves and knows the first damaged one, also where the decoder hides it)
            if let at = r.badAt { o.firstErrorAt = min(at, o.firstErrorAt ?? at) }
        } else if r.hasLoss && !r.onlyTail || o.noSound {
            // (only a moment at the very end: the hint under the result is enough; the same rule as the command line's)
            o.kind = .partial
        }
        return o
    }

    /// the repaired video was kept, under `output` (asked once: a disk that hangs must not stop the window)
    @Published private(set) var outputExists = false

    private func keepOutput() {
        guard FileManager.default.fileExists(atPath: temp.path) else { return }
        if (try? FileManager.default.moveItem(at: temp, to: output)) == nil { output = temp }
        outputExists = true
    }

    private func trashTemp() {
        guard FileManager.default.fileExists(atPath: temp.path) else { return }
        trashedTemp = (try? FileManager.default.trashItem(at: temp, resultingItemURL: nil)) != nil
    }

    private func finish(_ s: State) {
        endedAt = Date()
        state = s
        seeWhetherOtherWayHelps()
    }

    private func fail(_ m: String, _ fault: Fault? = nil) {
        self.fault = fault
        finish(.failed(m))
    }

    /// A disk was the trouble, or the person stopped it: the same again may well work.
    var againHelps: Bool { state == .stopped && !keptOutput || fault == .disk }
    /// Another reference may get more out of it.  (What lies behind the last spare index, was overwritten, is empty or belongs to
    /// another recording, no reference finds.)
    var otherReferenceHelps: Bool {
        // (a video that is there and only was not checked needs no other reference)
        guard reference != nil, !onlySpareIndexHelps, outcome != nil || !outputExists else { return false }
        guard way == .rebuild, let o = outcome else { return true }
        return o.unknown != nil && !o.bySpareIndex && !o.emptyEnd && o.others == 0 || o.noSound || o.otherSound || o.soundOff != nil
            || o.kind == .withErrors && o.badPictures == 0 || o.notCompared
    }

    /// Little or nothing came out of untrunc: would the other way get more?
    private func seeWhetherOtherWayHelps() {
        guard let r = reference, !stopRequested else { return }
        if way == .rebuild {
            otherWayHelps = failure == .layout              // (it is not known whether untrunc can do it)
            return
        }
        if state == .finished {
            guard let o = outcome, o.kind != .good, let s = o.seconds, s < (o.estimate ?? 0) * 0.8 else { return }
        } else {
            guard fault == .video else { return }
        }
        let b = broken.path
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let yes = IndexRebuild.canTry(b, with: r.path)
            DispatchQueue.main.async { self?.otherWayHelps = yes }
        }
    }
}

// MARK: - checking one video

/// What checking a video found (also drawn with made-up numbers for development pictures).
struct CheckVerdict {
    enum Kind { case good, cut, errors, noIndex, cannotOpen, nothingChecked, unreadable }
    var kind: Kind
    var seconds: Double?
    var indexSeconds: Double?
    var frames: Int64 = 0
    var errors: Int64 = 0
    var firstErrorAt: Double?
    var skipped = 0
}

final class VideoCheckJob: ObservableObject {
    enum State: Equatable { case running, stopping, finished, stopped, failed(String) }
    let file: URL
    @Published var state: State = .running
    @Published var fraction: Double?
    @Published var checkedUntil: Double?
    @Published var info: FCInfo?
    @Published var done: FCDone?
    @Published var paced = false
    @Published var endedAt: Date?
    let startedAt = Date()
    private var run: ToolRun?
    private var pacer: ReadPacer?
    private var stopRequested = false

    var isActive: Bool { state == .running || state == .stopping }

    init(file: URL) {
        self.file = file
        let r = ToolRun()
        r.onLine = { [weak self] l in self?.line(l) }
        r.onExit = { [weak self] status in self?.exited(status) }
        run = r
        do {
            try r.start(VideoTools.framecheck, [file.path])
            if isOnExFAT(file) { pacer = ReadPacer(r); paced = true }
        } catch {
            state = .failed(error.localizedDescription)
        }
    }

    func stop() {
        guard state == .running else { return }
        stopRequested = true
        state = .stopping
        run?.stop()
    }

    private func line(_ l: String) {
        switch decodeFCEvent(l) {
        case .info(let i)?: info = i
        case .progress(let f, let s)?:
            fraction = f
            if let s { checkedUntil = s }
        case .done(let d)?: done = d
        default: break
        }
    }

    private func exited(_ status: Int32) {
        pacer?.stop()
        pacer = nil
        endedAt = Date()
        if stopRequested || status == 3 { state = .stopped; return }
        if done == nil { state = .failed("检查程序意外停下了（代码 \(status)）。"); return }
        state = .finished
    }

    var verdict: CheckVerdict? {
        guard state == .finished, let d = done else { return nil }
        var v = CheckVerdict(kind: .good, seconds: d.decodedUntil, indexSeconds: info?.length, frames: d.videoFrames,
                             errors: d.errors, firstErrorAt: d.firstErrorAt, skipped: d.skipped)
        if d.readFailed { v.kind = .unreadable }
        else if !d.opened { v.kind = d.noIndex ? .noIndex : .cannotOpen }
        else if !d.anyFrames { v.kind = .nothingChecked }
        else if d.cut { v.kind = .cut }
        else if !d.ok { v.kind = .errors; v.errors = max(d.errors, 1) }
        return v
    }
}

// MARK: - the page's state

/// What the broken video is like, from `framecheck --probe`.
enum BrokenKind: Equatable {
    case empty
    case noIndex                    // will not open, no index: what untrunc repairs
    case complete(FCInfo)           // opens and is whole: nothing to repair
    case cutWithIndex(FCInfo)       // opens (its index is at the start) but the end is missing
    case unreadable(String)
}

/// Whether a folder can take the repaired video.
struct VideoDestinationCheck {
    var volume: MountedVolume?
    var errors: [String] = []

    init(folder: URL, needBytes: UInt64) {
        let path = folder.standardizedFileURL.path
        volume = ExFATCore.volume(containing: path)
        if !FileManager.default.isWritableFile(atPath: path) {
            errors.append("这个文件夹不能写入（没有权限或者是只读的盘）。请选另一个文件夹。")
        }
        guard let v = volume else { return }
        if v.risk == .exfatLarge || AppModel.shared.atRisk.contains(where: { $0.mountPoint == v.mountPoint }) {
            errors.append("“\(v.name)”" + (v.risk == .exfatLarge ? "是大于 16 TiB 的 exFAT 盘，有风险" : "上体检查出了损坏") + "，不能往上面写。请选另一块硬盘上的文件夹。")
            return
        }
        if v.fsType == "msdos" && needBytes >= 4_000_000_000 {
            errors.append("“\(v.name)”是 FAT32 格式，存不下 4 GB 以上的文件。请选另一块硬盘上的文件夹。")
        }
        if v.freeBytes < needBytes + (1 << 30) {
            errors.append("“\(v.name)”只剩 \(sized(v.freeBytes))，不够：修好的视频大约要 \(sized(needBytes))，另外要空着 1 GB。")
        }
    }
}

final class VideoRepairState: ObservableObject {
    @Published var broken: URL?
    @Published var brokenKind: BrokenKind?
    @Published var brokenSize: UInt64 = 0
    @Published var brokenProbing = false
    /// what the broken video tells about itself although its index is lost
    @Published var look: ClipLook?
    /// the way to repair, if the person chose another one than fits the camera
    @Published var way: RepairWay?
    @Published var reference: URL?
    @Published var referenceProbe: FCProbe?
    @Published var referenceProbing = false
    /// what the reference says about itself
    @Published var referenceHead: ClipHead?
    /// a reference is being looked for next to the broken video; the one chosen was found there
    @Published var referenceSearching = false
    @Published var referenceFound = false
    private var search: StopFlag?
    /// the two videos are one file: asked once, and not by the main thread (a disk that hangs must not stop the window)
    @Published private(set) var sameVideo = false
    /// the disk the broken video is on
    private var brokenVolume: MountedVolume?
    @Published var destination: URL?
    @Published var destinationCheck: VideoDestinationCheck?
    @Published var repairJob: VideoRepairJob?
    @Published var checkJob: VideoCheckJob?
    /// 0: a video is looked at on its own, frame by frame; nil: the one to repair is on the page.
    @Published var step: Int?
    /// the folder was filled in from the broken video's folder, not picked
    private var destinationIsDefault = false
    private var jobSubs: [ObjectIdentifier: AnyCancellable] = [:]

    var isBusy: Bool { repairJob?.isActive == true || checkJob?.isActive == true }

    /// DJI and iPhone videos are repaired with rebuild-index, the others with untrunc.
    var repairWay: RepairWay { way ?? (look?.rebuilds == true ? .rebuild : .untrunc) }
    var needsReference: Bool { !(repairWay == .rebuild && look?.spareIndex == true) }

    // step 1
    func chooseBroken() {
        if let u = chooseMovie(message: "选打不开的那个视频") { step = nil; setBroken(u) }
    }

    /// Files were dropped on the page: the one to repair; or, while a good one is asked for, that.
    func take(_ all: [URL]) {
        guard let u = all.first, !isBusy else { return }
        let asks = step == nil && repairJob == nil && brokenKind == .noIndex && needsReference && referenceInfo == nil && !referenceSearching
        step = nil
        if asks { setReference(u) } else { setBroken(u) }
    }

    /// What the repaired video will be called.
    var outputName: String {
        guard let b = broken else { return "" }
        return b.deletingPathExtension().lastPathComponent + "_修复" + (b.pathExtension.isEmpty ? "" : "." + b.pathExtension)
    }

    func setBroken(_ u: URL) {
        guard repairJob?.isActive != true else { return }
        repairJob = nil                 // a finished repair's result belongs to the earlier choice
        broken = u
        brokenKind = nil
        look = nil
        way = nil
        stopSearch()
        if let r = reference, fileSize(r) == 0 { forgetReference() }        // deleted or moved since the last video
        compareVideos()
        brokenVolume = ExFATCore.volume(containing: u.path)
        brokenSize = fileSize(u)
        recheckDestination()
        if brokenSize == 0 { brokenProbing = false; brokenKind = .empty; return }
        brokenProbing = true
        probeVideo(u) { [weak self] p in
            guard let self = self, self.broken == u else { return }
            let kind = Self.classify(u, p)
            if self.destination == nil || self.destinationIsDefault {
                let folder = u.deletingLastPathComponent()
                if self.brokenOnCard {                  // not back onto the card: the lost part may still lie in its free room
                    self.destination = nil
                    self.destinationCheck = nil
                    self.destinationIsDefault = false
                } else if VideoDestinationCheck(folder: folder, needBytes: self.brokenSize).errors.isEmpty {
                    self.setDestination(folder)
                    self.destinationIsDefault = true
                }
            }
            guard kind == .noIndex else {
                self.brokenProbing = false
                self.brokenKind = kind
                return
            }
            // which camera, and is there a spare index inside?
            DispatchQueue.global(qos: .userInitiated).async { [weak self] in
                let look = (try? ClipLook.of(u.path)) ?? ClipLook()
                DispatchQueue.main.async {
                    guard let self = self, self.broken == u, self.brokenProbing else { return }
                    self.brokenProbing = false
                    self.brokenKind = kind
                    self.look = look
                    self.findReference()
                }
            }
        }
    }

    /// Looks for a reference in the broken video's folder, unless the one chosen before fits.
    private func findReference() {
        guard let u = broken else { return }
        let fits = look?.head.flatMap { h in referenceHead.map { h.fit($0).works } } ?? false
        // one that was found for another video is no choice of the person's
        if referenceFound, !fits { forgetReference() }
        guard let head = look?.head, needsReference else { return }
        if reference != nil, fits || referenceProbing { return }
        forgetReference()
        let flag = StopFlag()
        search = flag
        referenceSearching = true
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let found = ClipLook.reference(for: u.path, head, stop: flag)
            DispatchQueue.main.async {
                guard let self = self, self.search === flag, !flag.isSet else { return }
                self.stopSearch()
                if let f = found {
                    self.setReference(URL(fileURLWithPath: f))
                    self.referenceFound = true
                }
            }
        }
    }

    private func compareVideos() {
        sameVideo = false
        guard let b = broken, let r = reference else { return }
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let same = sameFile(r, b)
            DispatchQueue.main.async {
                guard let self = self, self.broken == b, self.reference == r else { return }
                self.sameVideo = same
            }
        }
    }

    private func stopSearch() {
        search?.set()
        search = nil
        referenceSearching = false
    }

    private func forgetReference() {
        stopSearch()
        reference = nil
        referenceFound = false
        referenceProbe = nil
        referenceProbing = false
        referenceHead = nil
    }

    static func classify(_ u: URL, _ p: FCProbe) -> BrokenKind {
        if p.opened, let i = p.info {
            if !i.hasPicturesOrSound { return .unreadable("这个文件里没有画面也没有声音，不是这里能修的视频。") }
            return i.isCut ? .cutWithIndex(i) : .complete(i)
        }
        if p.done?.noIndex == true || looksLikeMovie(u) { return .noIndex }
        return .unreadable(FileManager.default.isReadableFile(atPath: u.path)
                           ? "它不像是 MP4 或 MOV 视频（这里只能修 MP4、MOV 这一类视频）。"
                           : "读不了这个文件：没有读取权限，或者它所在的盘已经推出。")
    }

    /// An MP4 / MOV file starts with a box: 4 bytes of length, then a known box name.
    static func looksLikeMovie(_ u: URL) -> Bool {
        guard let h = try? FileHandle(forReadingFrom: u) else { return false }
        defer { try? h.close() }
        guard let d = try? h.read(upToCount: 12), d.count >= 8 else { return false }
        let name = String(decoding: d[d.startIndex + 4 ..< d.startIndex + 8], as: UTF8.self)
        return ["ftyp", "mdat", "moov", "wide", "free", "skip", "uuid", "pnot"].contains(name)
    }

    /// Reading the broken video from an exFAT disk is paced.
    var brokenReadNote: String? {
        guard brokenKind == .noIndex, let v = brokenVolume, v.fsType == "exfat" else { return nil }
        return "视频在 exFAT 盘“\(v.name)”上：修的时候会放慢读取，免得访达卡住。急的话先拷到别的盘再修。"
    }

    // step 2
    func chooseReference() {
        if let u = chooseMovie(message: "选一段好的视频：同一台机器、同样设置拍的") { setReference(u) }
    }

    func setReference(_ u: URL) {
        guard repairJob?.isActive != true else { return }
        repairJob = nil
        stopSearch()
        reference = u
        compareVideos()
        referenceFound = false
        referenceProbe = nil
        referenceHead = nil
        referenceProbing = true
        probeVideo(u) { [weak self] p in
            DispatchQueue.global(qos: .userInitiated).async {
                let head = (try? ClipLook.of(u.path))?.head
                DispatchQueue.main.async {
                    guard let self = self, self.reference == u else { return }
                    self.referenceProbing = false
                    self.referenceProbe = p
                    self.referenceHead = head
                }
            }
        }
    }

    var referenceInfo: FCInfo? {
        guard referenceProblem == nil, let p = referenceProbe, p.opened, let i = p.info else { return nil }
        return i
    }

    var referenceProblem: String? {
        guard reference != nil, let p = referenceProbe else { return nil }
        if sameVideo { return "选的就是那个坏视频。请另选一段好的。" }
        guard p.opened, let i = p.info else { return "它自己也打不开。请选一段能正常播放的。" }
        if i.isCut { return "它也不完整，后面缺了一段。请选一段完整的。" }
        if i.video == nil { return "里面没有画面。请选一段视频。" }
        if repairWay == .rebuild, let mine = look?.head { return Self.misfit(mine, referenceHead, i) }
        return nil
    }

    /// Why a video cannot be the reference for a DJI or iPhone video; nil: it can.
    static func misfit(_ broken: ClipHead, _ reference: ClipHead?, _ info: FCInfo) -> String? {
        let again = "换一段同样设置拍的。"
        switch reference.map(broken.fit) ?? .otherKind {
        case .same, .close: return nil
        case .otherSize:
            return "画面大小不一样：坏的是 \(broken.width) × \(broken.height)，这段是 \(reference!.width) × \(reference!.height)。" + again
        case .otherRate: return "帧率不一样：坏的是 \(fpsText(broken.rate ?? 0))，这段是 \(fpsText(reference!.rate ?? 0))。" + again
        case .otherCodec: return "编码不一样：坏的是 \(broken.hevc == true ? "H.265" : "H.264")，这段不是。" + again
        case .otherBits: return "色彩位数不一样：坏的是 \(broken.bits ?? 0) 位，这段是 \(reference!.bits ?? 0) 位。" + again
        case .otherColours: return "颜色设置不一样（比如一段是 Log，一段不是）。" + again
        case .otherCamera: return "不是同一种机型拍的。换一段同一台相机、同样设置拍的。"
        case .otherKind: return "这段不是\(broken.kind == .dji ? "大疆相机" : "手机用 ProRes ")直接录出来的（剪过、转过的也不行）。换一段原片。"
        }
    }

    /// An iPhone's own camera recorded the reference (it notes "mebx"), H.265 or H.264: without a spare index nothing finds such pictures.
    /// (Its ProRes recordings are found by their borders, also when the start of the broken one is lost and nothing says what it is.)
    var onlySpareIndexHelps: Bool {
        repairWay == .untrunc && referenceInfo?.streams.contains { $0.tag == "mebx" } == true && referenceInfo?.video?.codec != "prores"
    }

    /// The broken video is on a camera's card: the lost part may still lie there, and writing could overwrite it.
    private var brokenOnCard: Bool { ["exfat", "msdos"].contains(brokenVolume?.fsType ?? "") }
    var cardWarning: String? {
        guard brokenOnCard, destination == nil || destinationCheck?.volume?.mountPoint == brokenVolume?.mountPoint else { return nil }
        return "存到别的盘：丢掉的那段可能还在这张卡上，先别往上面写。"
    }

    var pairWarning: String? {
        if onlySpareIndexHelps { return "iPhone 自带相机录的普通视频，没有备用的目录就修不出来。这段里没找到。" }
        // (a DJI or iPhone reference has been compared with the broken video already)
        guard let b = broken, let r = reference, referenceInfo != nil, repairWay == .untrunc || look?.head == nil else { return nil }
        let x = b.pathExtension.lowercased(), y = r.pathExtension.lowercased()
        if !x.isEmpty, !y.isEmpty, x != y {
            return "两个文件的类型不一样（.\(b.pathExtension) 和 .\(r.pathExtension)），可能不是同一台机器、同样的设置拍的。"
        }
        return nil
    }

    // step 3
    func chooseDestination() {
        if let u = chooseFolder(message: "修好的视频存到哪个文件夹？") {
            setDestination(u)
            destinationIsDefault = false
        }
    }

    func setDestination(_ u: URL) {
        destination = u
        recheckDestination()
    }

    private func recheckDestination() {
        if let d = destination { destinationCheck = VideoDestinationCheck(folder: d, needBytes: brokenSize) }
    }

    private var lookingAgain = false
    /// The folder may be different by now: made writable, plugged in again, filled up.  Called when the app comes to the front and
    /// when a disk comes or goes.  Not on the main thread: a disk that does not answer must not freeze the window.
    func lookAtDestinationAgain() {
        guard let d = destination, !isBusy, !lookingAgain else { return }
        lookingAgain = true
        let need = brokenSize
        DispatchQueue.global(qos: .utility).async { [weak self] in
            let c = VideoDestinationCheck(folder: d, needBytes: need)
            DispatchQueue.main.async { [weak self] in
                guard let s = self else { return }
                s.lookingAgain = false
                if s.destination == d, s.brokenSize == need, !s.isBusy { s.destinationCheck = c }
            }
        }
    }

    var notReadyReason: String? {
        if let m = VideoTools.missing { return m }
        guard broken != nil else { return "先选打不开的视频。" }
        if brokenProbing { return "正在看选好的视频…" }
        guard brokenKind == .noIndex else { return "选的视频不用修，或者修不了。" }
        if needsReference {
            if referenceProbing || referenceSearching { return "正在看选好的视频…" }
            guard reference != nil else { return "先选一段好的视频。" }
            guard referenceInfo != nil else { return "选的那段好的不能用。" }
        }
        guard destination != nil else { return "先选存到哪个文件夹。" }
        guard destinationCheck?.errors.isEmpty ?? false else { return "这个文件夹不能用。" }
        return nil
    }

    var canStart: Bool { notReadyReason == nil && repairJob?.isActive != true }

    func startRepair() {
        recheckDestination()        // free space may have changed since the folder was picked
        guard canStart, let b = broken, let d = destination else { return }
        let r = needsReference ? reference : nil, info = needsReference ? referenceInfo : nil
        var est: Double?
        if let i = info, let len = i.length, len > 0, i.size > 0 {
            est = Double(brokenSize) / (Double(i.size) / len)
        }
        let job = VideoRepairJob(way: repairWay, broken: b, reference: r, folder: d, estimatedSeconds: est,
                                 wantsPicture: info?.video != nil || r == nil, wantsSound: info?.audio != nil, onlySpareIndexHelps: r != nil && onlySpareIndexHelps)
        follow(job)
        repairJob = job
    }

    /// "修另一个": the reference and the folder stay, they are usually the same for clips of one camera.
    func clearRepair() {
        repairJob = nil
        broken = nil
        brokenKind = nil
        brokenSize = 0
        look = nil
        way = nil
        stopSearch()
        recheckDestination()
    }

    /// "换一种修法再试": the same two videos, repaired the other way.
    func retryTheOtherWay() {
        guard let j = repairJob, !j.isActive else { return }
        way = j.way == .untrunc ? .rebuild : .untrunc
        startRepair()
        if repairJob === j { repairJob = nil }                  // it could not start: the page with the folder says why
    }

    /// Is the other way worth a try after this repair?  Only once: then both have been tried.
    func otherWayHelps(_ j: VideoRepairJob) -> Bool { way == nil && j.reference != nil && j.otherWayHelps }

    /// The same, and it is certain: a short try has got pictures out of it.
    func otherWayWorks(_ j: VideoRepairJob) -> Bool { otherWayHelps(j) && j.way == .untrunc }

    /// "再修一次": the same again; the folder can be changed before.
    func retry() {
        guard repairJob?.isActive != true else { return }
        repairJob = nil
        recheckDestination()
    }

    /// 「换一段好的再试」: the same broken video again, with another reference.
    func retryWithOtherReference() {
        repairJob = nil
        forgetReference()
    }

    /// 「用一段好的视频再试」: the spare index inside was of no use.
    func retryWithoutSpareIndex() {
        repairJob = nil
        look?.spareIndex = false
        findReference()
    }

    // checking one video
    func chooseAndCheck() {
        if let u = chooseMovie(message: "选要检查的视频") { startCheck(u) }
    }

    func startCheck(_ u: URL) {
        guard checkJob?.isActive != true else { return }
        let job = VideoCheckJob(file: u)
        follow(job)
        checkJob = job
    }

    func runningJobNames() -> [String] {
        var out: [String] = []
        if let j = repairJob, j.isActive { out.append("修视频“\(j.broken.lastPathComponent)”") }
        if let j = checkJob, j.isActive { out.append("检查视频“\(j.file.lastPathComponent)”") }
        return out
    }

    /// The app is quitting.
    func quitNow() {
        repairJob?.quitNow()
        checkJob?.stop()
    }

    /// re-publish a job's changes, so views showing this state (the sidebar row) update
    private func follow<J: ObservableObject>(_ job: J) where J.ObjectWillChangePublisher == ObservableObjectPublisher {
        jobSubs[ObjectIdentifier(J.self)] = job.objectWillChange.sink { [weak self] _ in self?.objectWillChange.send() }
    }
}
