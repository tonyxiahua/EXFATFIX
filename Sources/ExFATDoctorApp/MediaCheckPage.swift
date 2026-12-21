import SwiftUI
import AppKit
import Combine
import ExFATCore

// The page 「检查文件」 (文件验收): folders or files are chosen, usually the copy, and the app reads every file's own structure (and, on
// request, every byte) and lists those that are empty, cut short or broken, or have pieces overwritten.
// It runs `exfat-doctor media-check` as the user; it only reads.

extension AppPaths {
    static var mediaReports: URL {
        let u = ProcessInfo.processInfo.environment["EXFATDOCTOR_REPORTS"].map { URL(fileURLWithPath: $0, isDirectory: true) }
            ?? support.appendingPathComponent("验收报告", isDirectory: true)
        try? FileManager.default.createDirectory(at: u, withIntermediateDirectories: true)
        return u
    }
}

struct ReportFiles: Equatable {
    let json: URL
    var csv: URL { json.deletingPathExtension().appendingPathExtension("csv") }
    var md: URL { json.deletingPathExtension().appendingPathExtension("md") }
}

// MARK: - the job

final class MediaCheckJob: ObservableObject {
    enum State: Equatable { case running, stopping, finished, stopped, failed(String) }
    @Published var state: State = .running
    @Published var phase = "count"
    @Published var stats = MediaCheckStats()
    @Published var current = ""
    @Published var speed = ""
    @Published var report: MediaCheckReport?
    let folders: [URL]
    let deep: Bool
    let startedAt = Date()
    let files: ReportFiles
    private let run = CLIRun()
    private let control: URL
    var onDone: ((MediaCheckJob) -> Void)?

    var isActive: Bool { state == .running || state == .stopping }

    /// On an exFAT disk it reads with breaks, as long as somebody works on the Mac.
    var paced: Bool { speed.hasPrefix("auto: paced") || speed.hasPrefix("duty") }

    var fraction: Double? {
        guard phase == "check" else { return nil }
        if deep, stats.bytesTotal > 0 { return Double(stats.bytesDone) / Double(stats.bytesTotal) }
        return stats.filesTotal > 0 ? Double(stats.filesDone) / Double(stats.filesTotal) : nil
    }

    init(folders: [URL], deep: Bool) {
        self.folders = folders
        self.deep = deep
        let name = stamp() + "_" + safeFileName(folders.first?.lastPathComponent ?? "检查")
        files = ReportFiles(json: AppPaths.mediaReports.appendingPathComponent(name).appendingPathExtension("json"))
        control = AppPaths.work.appendingPathComponent("media_\(stamp()).control")
        start()
    }

    private func start() {
        var args = ["media-check"] + folders.map { $0.path }
        args += ["--progress-json", "--json", files.json.path, "--csv", files.csv.path, "--md", files.md.path, "--control", control.path]
        if deep { args.append("--deep") }
        run.onLine = { [weak self] l in self?.line(l) }
        run.onExit = { [weak self] code, err in self?.exited(code, err) }
        do {
            try run.start(args, admin: false)
        } catch {
            state = .failed("\(error.localizedDescription)")
        }
    }

    private func line(_ l: String) {
        let d = Data(l.utf8)
        guard let o = (try? JSONSerialization.jsonObject(with: d)) as? [String: Any], let ev = o["event"] as? String else { return }
        switch ev {
        case "progress":
            if let s = try? JSONDecoder().decode(MediaCheckStats.self, from: d) { stats = s }
            phase = o["phase"] as? String ?? phase
            current = o["current"] as? String ?? ""
            speed = o["speed"] as? String ?? ""
        default:
            break
        }
    }

    private func exited(_ code: Int32, _ err: String) {
        let dec = JSONDecoder()
        dec.dateDecodingStrategy = .iso8601
        if let d = try? Data(contentsOf: files.json), let r = try? dec.decode(MediaCheckReport.self, from: d) {
            report = r
            stats = r.stats
            state = r.stopped ? .stopped : .finished
        } else if state == .stopping {
            state = .stopped
        } else {
            let msg = err.trimmingCharacters(in: .whitespacesAndNewlines)
            state = .failed(msg.isEmpty ? "检查没有完成（代码 \(code)）。" : msg)
        }
        onDone?(self)
    }

    func stop() {
        guard state == .running else { return }
        state = .stopping
        run.terminate()
    }
}

// MARK: - the page's state

final class MediaCheckState: ObservableObject {
    @Published var folders: [URL] = [] { didSet { if folders != oldValue { lookAtDisks() } } }
    @Published var deep = false
    @Published var job: MediaCheckJob?
    /// The newest result, also one of another day; it is on the page only when it was just made, or asked for.
    @Published var report: MediaCheckReport?
    @Published var reportFiles: ReportFiles?
    @Published var showsResult = false
    /// Some of the folders are on an exFAT disk larger than 16 TiB.
    @Published private(set) var isOnRiskyDisk = false
    private var sub: AnyCancellable?

    init() { loadLatest() }

    var isRunning: Bool { job?.isActive == true }

    func addFolder() {
        guard let u = chooseFolder(message: "选要检查的文件夹：通常是拷出来、准备留着用的那一份", prompt: "选择") else { return }
        take([u])
    }

    /// Folders or files to look at; after a result they are for a new run.
    func take(_ all: [URL]) {
        guard !isRunning else { return }
        if showsResult || hasFailed { restart() }
        for u in all where !folders.contains(u) { folders.append(u) }
    }

    func remove(_ u: URL) { folders.removeAll { $0 == u } }

    /// To the beginning; the last result stays to be seen.
    func restart() {
        guard !isRunning else { return }
        job = nil
        folders = []
        showsResult = false
    }

    var hasFailed: Bool { if case .failed? = job?.state { return true }; return false }

    func start() {
        guard !folders.isEmpty, !isRunning else { return }
        showsResult = false
        let j = MediaCheckJob(folders: folders, deep: deep)
        sub = j.objectWillChange.sink { [weak self] _ in self?.objectWillChange.send() }
        j.onDone = { [weak self] j in
            guard let self, let r = j.report else { return }
            self.report = r
            self.reportFiles = j.files
            self.showsResult = true
            if !r.stopped { Bell.ring(MediaCheckView.title(r), r.roots.map { ($0 as NSString).lastPathComponent }.joined(separator: "、")) }
        }
        job = j
    }

    /// The newest saved report, from an earlier run.
    func loadLatest() {
        guard let names = try? FileManager.default.contentsOfDirectory(atPath: AppPaths.mediaReports.path) else { return }
        let dec = JSONDecoder()
        dec.dateDecodingStrategy = .iso8601
        for n in names.filter({ $0.hasSuffix(".json") }).sorted(by: >) {
            let u = AppPaths.mediaReports.appendingPathComponent(n)
            if let d = try? Data(contentsOf: u), let r = try? dec.decode(MediaCheckReport.self, from: d) {
                report = r
                reportFiles = ReportFiles(json: u)
                return
            }
        }
    }

    func runningJobNames() -> [String] { isRunning ? ["检查文件"] : [] }

    func quitNow() { job?.stop() }

    private func lookAtDisks() { isOnRiskyDisk = folders.contains { ExFATCore.volume(containing: $0.path)?.risk == .exfatLarge } }
}

// MARK: - the page

/// What is on the page just now.
private struct MediaSheet {
    var key: String
    var title: String
    var text = ""
    var link: PageLink?
    /// The files; nil: no picture.
    var files: FileSheet?
    var drop = ""
    var asksHow = false
    var showsKinds = false
    var rows: [PageRow] = []
    var facts: [Fact] = []
    var buttons: [StepButton] = []
}

struct MediaCheckView: View {
    @ObservedObject var state: MediaCheckState
    @EnvironmentObject private var model: AppModel
    @State private var showsKinds = DevHarness.openMore

    var body: some View {
        let s = sheet
        Page(key: s.key, title: s.title, text: s.text, link: s.link) {
            if let f = s.files { DropZone(text: s.drop, takes: !state.isRunning, drop: { state.take($0) }) { f } }
        } under: {
            VStack(spacing: 14) {
                if s.asksHow { how }
                if s.showsKinds { DamageKinds() }
                RowList(s.rows)
            }
        } foot: { PageFoot(buttons: s.buttons) { Facts(s.facts) } }
    }

    private static let onlyReads = Fact(icon: "lock", text: "只读，不改文件")

    private var sheet: MediaSheet {
        if let j = state.job {
            if j.isActive { return running(j) }
            if case .failed(let m) = j.state {
                return MediaSheet(key: "failed", title: "没查成", text: m, files: FileSheet(bad: [], lit: 0, words: "没查成"),
                                  buttons: [StepButton(title: "返回") { state.restart() }, StepButton(title: "再查一次", main: true) { state.start() }])
            }
        }
        if state.showsResult, let r = state.report { return result(r) }
        return state.folders.isEmpty ? start : ready
    }

    // MARK: before

    private var start: MediaSheet {
        var s = MediaSheet(key: "start", title: "看看文件是不是都完好", text: "拷好、修好以后，一个一个查一遍。坏在哪，列成一张表。",
                           link: PageLink(title: showsKinds ? "收起" : "认得哪些文件") { showsKinds.toggle() },
                           files: FileSheet(words: "一排文件，有两个是坏的"), drop: "把文件夹拖到这里，单个文件也行", showsKinds: showsKinds)
        if showsKinds {
            s.rows.append(PageRow(id: "kinds", icon: "photo.on.rectangle", title: "认得", detail: "MP4、MOV、HEIC、CR3、JPEG、RAW、RAF、WAV、MXF、MTS、R3D、PNG、PDF"))
        }
        if let r = state.report {
            s.rows.append(PageRow(id: "last", icon: "clock.arrow.circlepath", title: "上次查了\(Self.names(r))", detail: "\(r.finishedAt.dayAndTime()) · \(Self.sum(r))",
                                  buttons: [StepButton(title: "看结果") { state.showsResult = true }]))
        }
        s.facts = [Self.onlyReads, Fact(icon: "clock", text: "快速几分钟，彻底要和拷贝一样久")]
        s.buttons = [StepButton(title: "选文件夹…", main: true) { state.addFolder() }]
        return s
    }

    private var ready: MediaSheet {
        var s = MediaSheet(key: "ready", title: "查多细？", text: "每个文件都按它自己的格式核对一遍。", files: FileSheet(bad: [], words: "要检查的文件"), asksHow: true)
        s.rows = state.folders.map { u in
            PageRow(id: u.path, icon: Self.isFolder(u) ? "folder" : "doc", title: u.lastPathComponent, detail: TargetList.short(u.deletingLastPathComponent().path),
                    buttons: [StepButton(title: "移除") { state.remove(u) }], help: u.path)
        }
        if state.isOnRiskyDisk { s.rows.append(.note("exclamationmark.triangle", "这里有大于 17.59 TB 的 exFAT 盘上的：最好查拷出来的那一份", .warning)) }
        if case .stopped? = state.job?.state { s.rows.append(.note("pause.circle", "刚才停下了，还没有结果")) }
        s.facts = [Self.onlyReads]
        s.buttons = [StepButton(title: "返回") { state.restart() }, StepButton(title: "再加一个…") { state.addFolder() }, StepButton(title: "开始检查", main: true) { state.start() }]
        return s
    }

    private var how: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 12) {
                ChoiceCard(icon: "hare", title: "快速", text: "只看每个文件的结构，几分钟到半小时", isChosen: !state.deep) { state.deep = false }
                ChoiceCard(icon: "tortoise", title: "彻底", text: "每个字节读一遍，和拷贝一样久", isChosen: state.deep) { state.deep = true }
            }
            Text(state.deep ? "还能找出中间被抹成 0 的，和夹进了文件夹数据的。" : "找得出空的、断掉的、打不开的。").font(.system(size: 12)).foregroundStyle(DG.ink2).padding(.leading, 2)
        }
    }

    // MARK: while it runs

    private func running(_ j: MediaCheckJob) -> MediaSheet {
        let isCounting = j.phase == "count", n = j.stats
        var s = MediaSheet(key: "running", title: j.state == .stopping ? "正在停下…" : isCounting ? "正在数有多少文件…" : "正在检查")
        s.text = isCounting ? "\(counted(n.filesTotal)) 个文件。" : "查了 \(counted(n.filesDone)) 个，一共 \(counted(n.filesTotal)) 个" + (j.deep ? "；读了 \(sized(n.bytesDone))，一共 \(sized(n.bytesTotal))。" : "。")
        s.files = FileSheet(bad: FileSheet.places(n.problems, of: max(n.filesTotal, 1)), lit: j.fraction ?? 0, words: s.title + (j.fraction.map { "，\(Int($0 * 100))%" } ?? ""))
        if n.problems > 0 { s.rows.append(PageRow(id: "problems", icon: "exclamationmark.triangle", tone: .warning, title: "已经找到 \(counted(n.problems)) 个有问题的")) }
        if !j.current.isEmpty { s.rows.append(PageRow(id: "current", icon: "doc", title: (j.current as NSString).lastPathComponent, help: j.current)) }
        if j.paced { s.rows.append(PageRow(id: "paced", icon: "tortoise", title: "读 5 秒，歇 2 秒", detail: "在 exFAT 盘上，访达才不会卡住")) }
        s.facts = [Self.onlyReads, Fact(icon: "clock", text: "已经 \(durationText(Date().timeIntervalSince(j.startedAt)))")]
        s.buttons = [StepButton(title: "停下", enabled: j.state == .running) { j.stop() }]
        return s
    }

    // MARK: after

    /// What came of it.  (Never that all is well when something was not looked at.)
    static func title(_ r: MediaCheckReport) -> String {
        if r.lostDisk == true { return "没查完：盘断开了" }
        if r.stopped { return "查到一半停下了" }
        if r.stats.filesTotal == 0 { return "一个文件也没查到" }
        // (that they are not there any more is one of the problems, too)
        if r.stats.notSeen > 0 { return "没查完：还有 \(counted(r.stats.notSeen)) 个没看到" }
        if r.stats.problems > 0 { return "\(counted(r.stats.problems)) 个文件有问题" }
        return "没发现有问题的文件"
    }

    private static func sum(_ r: MediaCheckReport) -> String {
        isNothing(r) ? "一个文件也没查到" : r.stopped || r.lostDisk == true || r.stats.notSeen > 0 ? "没查完" + (r.stats.problems > 0 ? "，已有 \(counted(r.stats.problems)) 个有问题" : "")
            : r.stats.problems > 0 ? "\(counted(r.stats.problems)) 个有问题" : "没发现有问题的"
    }

    /// It was gone through, and there was not one file in it.
    private static func isNothing(_ r: MediaCheckReport) -> Bool { r.stats.filesTotal == 0 && !r.stopped && r.lostDisk != true }

    private static func names(_ r: MediaCheckReport) -> String {
        let n = r.roots.map { ($0 as NSString).lastPathComponent }
        return "“\(n.first ?? "")”" + (n.count > 1 ? "等 \(n.count) 处" : "")
    }

    private static func isFolder(_ u: URL) -> Bool { (try? u.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) ?? u.hasDirectoryPath }

    private func result(_ r: MediaCheckReport) -> MediaSheet {
        let n = r.stats, seen = n.filesDone
        var s = MediaSheet(key: "result", title: Self.title(r))
        s.text = Self.isNothing(r) ? "\(Self.names(r))里没有能查的文件。是不是选错了？" : "\(r.deep ? "彻底" : "快速")查了\(Self.names(r))里的 \(counted(seen)) 个文件，\(r.finishedAt.dayAndTime())。"
        s.files = FileSheet(bad: FileSheet.places(n.problems, of: max(n.filesTotal, 1)), lit: n.filesTotal > 0 ? Double(seen) / Double(n.filesTotal) : 0, words: Self.title(r))
        for k in MediaStatus.allCases.filter({ $0.isProblem && n.count($0) > 0 }).sorted(by: { $0.severity < $1.severity }) {
            let all = r.findings.filter { $0.status == k }
            s.rows.append(PageRow(id: k.rawValue, icon: k.icon, tone: .warning, title: "\(counted(n.count(k))) 个\(k.said)",
                                  detail: n.bytesByStatus[k.rawValue].flatMap { $0 > 0 ? sized($0) : nil } ?? "",
                                  inside: { AnyView(FindingList(all: all, repair: { u in
                                      model.video.take([u])
                                      model.selection = .videoRepair
                                  })) }))
        }
        if n.count(.unchecked) > 0 {
            let kinds = n.uncheckedExtensions.sorted { $0.value != $1.value ? $0.value > $1.value : $0.key < $1.key }
            s.rows.append(PageRow(id: "unchecked", icon: "questionmark.circle", title: "\(counted(n.count(.unchecked))) 个没查", detail: "这里不认识它们的格式",
                                  names: kinds.map { "\($0.key.isEmpty ? "没有后缀" : "." + $0.key) · \(counted($0.value)) 个" }))
        }
        if n.count(.ok) > 0 { s.rows.append(PageRow(id: "ok", icon: "checkmark.circle", tone: .success, title: "\(counted(n.count(.ok))) 个完好")) }
        if Self.isNothing(r) {
            s.buttons = [StepButton(title: "查别的", main: true) { state.restart() }]
            return s
        }
        s.facts = [Fact(icon: "tablecells", text: "每个文件都在表格里")]
        s.buttons = [StepButton(title: "查别的") { state.restart() }]
        if let f = state.reportFiles {
            s.buttons.append(StepButton(title: "在访达中显示") { revealInFinder(f.md.path) })
            s.buttons.append(StepButton(title: "打开表格", main: n.problems > 0) { NSWorkspace.shared.open(f.csv) })
        }
        return s
    }
}

extension MediaStatus {
    var icon: String {
        switch self {
        case .ok: return "checkmark.circle"
        case .unchecked: return "questionmark.circle"
        case .empty: return "doc"
        case .zeroFilled: return "circle.dashed"
        case .cut: return "scissors"
        case .damaged: return "xmark.octagon"
        case .holes: return "square.dashed"
        case .dirData: return "folder.badge.questionmark"
        case .unreadable: return "exclamationmark.octagon"
        }
    }

    /// After “3 个”.
    var said: String {
        switch self {
        case .empty: return "是空的"
        case .zeroFilled: return "里面全是 0"
        case .cut: return "断掉了"
        case .damaged: return "结构坏了"
        default: return title
        }
    }
}

// MARK: - what was found

/// The files with the same trouble.
private struct FindingList: View {
    let all: [MediaFinding]
    let repair: (URL) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ForEach(Array(all.prefix(200).enumerated()), id: \.offset) { i, f in
                if i > 0 { RowLine() }
                row(f)
            }
            if all.count > 200 { Text("这里只列前 200 个，别的在表格里。").font(.system(size: 12)).foregroundStyle(DG.ink2).padding(.top, 6) }
        }
    }

    private func row(_ f: MediaFinding) -> some View {
        HStack(alignment: .center, spacing: 10) {
            VStack(alignment: .leading, spacing: 3) {
                Text((f.path as NSString).lastPathComponent).font(.system(size: 12, weight: .semibold)).foregroundStyle(DG.ink).lineLimit(1).truncationMode(.middle).help(f.path)
                Text(f.detail + (f.size > 0 ? " · \(sized(f.size))" : "")).font(.system(size: 12)).foregroundStyle(DG.ink2).fixedSize(horizontal: false, vertical: true)
                if FileMap.shows(f) { FileMap(f: f).padding(.vertical, 2) }
            }
            .textSelection(.enabled)
            Spacer(minLength: 8)
            if f.status == .cut, ["MP4/MOV", "M4A"].contains(f.format) { Button("试着修") { repair(URL(fileURLWithPath: f.path)) }.buttonStyle(.small) }
            Button("在访达中显示") { revealInFinder(f.path) }.buttonStyle(.small)
        }
        .padding(.vertical, 7)
    }
}

/// A file drawn as a strip of pieces: blue ones are its data; a dashed one is missing, a “0” holds only zeros, a cross is broken, a folder is
/// folder data in the middle of it.
private struct FileStripOf: View {
    let kind: MediaStatus
    private enum Part { case data, lost, zero, broken, folder }

    private var parts: [Part] {
        let d = Part.data
        switch kind {
        case .ok, .unchecked: return Array(repeating: d, count: 8)
        case .empty: return Array(repeating: .lost, count: 8)
        case .zeroFilled: return Array(repeating: .zero, count: 8)
        case .cut: return [d, d, d, d, d, .lost, .lost, .lost]
        case .damaged: return [.broken, d, d, d, d, d, d, d]
        case .holes: return [d, d, d, .zero, .zero, d, d, d]
        case .dirData: return [d, d, d, .folder, d, d, d, d]
        case .unreadable: return [d, d, d, .broken, .lost, .lost, .lost, .lost]
        }
    }

    var body: some View {
        HStack(spacing: 2) { ForEach(Array(parts.enumerated()), id: \.offset) { i, p in part(p, i).frame(width: 12, height: 18) } }.accessibilityHidden(true)
    }

    @ViewBuilder private func part(_ p: Part, _ i: Int) -> some View {
        let shape = RoundedRectangle(cornerRadius: 3, style: .continuous)
        switch p {
        case .data: shape.fill(i % 5 == 4 ? Piece.dark : i % 3 == 2 ? Piece.light : Piece.plain)
        case .lost: shape.strokeBorder(DG.orange, style: StrokeStyle(lineWidth: 1, dash: [2, 2]))
        case .zero, .broken, .folder:
            shape.strokeBorder(DG.orange, lineWidth: 1.2)
                .overlay { if p == .zero { Text("0").font(.system(size: 10, weight: .bold, design: .rounded)) } else { Image(systemName: p == .broken ? "xmark" : "folder.fill").font(.system(size: 7, weight: .bold)) } }
                .foregroundStyle(DG.orangeInk)
        }
    }
}

/// What it can find, each with its picture.
private struct DamageKinds: View {
    var body: some View {
        ListBox {
            HStack(alignment: .top, spacing: 0) {
                ForEach([MediaStatus.empty, .cut, .damaged, .holes, .dirData], id: \.self) { k in
                    VStack(spacing: 8) {
                        FileStripOf(kind: k)
                        Text(k == .empty ? "空的" : k == .cut ? "断掉的" : k == .damaged ? "结构坏的" : k == .holes ? "中间是 0 的" : "夹着文件夹的").font(.system(size: 12)).foregroundStyle(DG.ink)
                    }
                    .frame(maxWidth: .infinity)
                    .accessibilityElement(children: .combine)
                }
            }
            .padding(.vertical, 14).padding(.horizontal, 8)
        }
        .accessibilityElement(children: .contain)
        .accessibilityLabel("找得出这几种")
    }
}

/// Where in the file the trouble is: a thin bar for the whole file; what is there is blue, what is missing is dashed, and the places that are zeros
/// or folder data are orange.
struct FileMap: View {
    let f: MediaFinding
    var width: CGFloat = 220
    private let height: CGFloat = 8

    static func shows(_ f: MediaFinding) -> Bool {
        switch f.status {
        case .cut: return f.missingBytes != nil || f.playable != nil
        case .holes: return !(f.holesAt ?? []).isEmpty && f.size > 0
        case .dirData: return !(f.dirDataAt ?? []).isEmpty && f.size > 0
        default: return false
        }
    }

    var body: some View {
        let total = Double(f.size) + Double(f.missingBytes ?? 0)
        let there = f.status == .cut ? (f.missingBytes != nil ? Double(f.size) / max(total, 1) : (f.playable ?? 1)) : 1
        HStack(spacing: 8) {
            ZStack(alignment: .leading) {
                Capsule(style: .continuous).strokeBorder(DG.orange, style: StrokeStyle(lineWidth: 1, dash: [2, 2]))
                Capsule(style: .continuous).fill(Piece.plain).frame(width: max(height, width * CGFloat(there)))
                ForEach(Array(marks.enumerated()), id: \.offset) { _, m in
                    Rectangle().fill(DG.orange).frame(width: max(2, width * CGFloat(m.1)), height: height).offset(x: width * CGFloat(m.0))
                }
            }
            .frame(width: width, height: height)
            .clipShape(Capsule(style: .continuous))
            Text(caption).font(.system(size: 11)).foregroundStyle(DG.ink2).monospacedDigit()
        }
        .accessibilityHidden(true)
    }

    /// (start, length) as parts of the file
    private var marks: [(Double, Double)] {
        let n = Double(max(f.size, 1))
        switch f.status {
        case .holes:
            let each = Double(f.holeBytes ?? 65536) / Double(max(f.holesAt?.count ?? 1, 1))
            return (f.holesAt ?? []).map { (Double($0) / n, each / n) }
        case .dirData: return (f.dirDataAt ?? []).map { (Double($0) / n, 4096 / n) }
        default: return []
        }
    }

    private var caption: String {
        switch f.status {
        case .cut:
            if let m = f.missingBytes { return "缺 \(sized(m))" }
            return f.playable.map { "约 \(Int(($0 * 100).rounded()))% 还在" } ?? ""
        case .holes: return "共 \(sized(f.holeBytes ?? 0)) 是 0"
        case .dirData: return "\(f.dirDataAt?.count ?? 0) 处"
        default: return ""
        }
    }
}
