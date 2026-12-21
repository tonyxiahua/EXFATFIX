import SwiftUI
import AppKit
import Combine
import ExFATCore

// The window 「自检」: the app makes its own test material in a temporary folder - a damaged exFAT disk past 16 TiB (a
// sparse file), a folder to copy, damaged photos and videos, a cut video - runs its tools on it and scores the
// answers (`exfat-doctor selftest`).  No disk is touched, nothing is mounted, no password.

extension AppPaths {
    static var selfTests: URL {
        let u = ProcessInfo.processInfo.environment["EXFATDOCTOR_REPORTS"].map { URL(fileURLWithPath: $0).appendingPathComponent("自检记录", isDirectory: true) }
            ?? support.appendingPathComponent("自检记录", isDirectory: true)
        try? FileManager.default.createDirectory(at: u, withIntermediateDirectories: true)
        return u
    }
}

extension SelfTest.Part {
    var icon: String {
        switch self {
        case .disk: return "externaldrive"
        case .copy: return "doc.on.doc"
        case .media: return "checklist"
        case .video: return "film"
        }
    }

    /// what the part makes and does, in a few words
    var exam: String {
        switch self {
        case .disk: return "造一块假的坏盘，体检、读出"
        case .copy: return "拷一遍、核对，再故意弄坏一个"
        case .media: return "坏视频、坏照片，看认不认得出"
        case .video: return "录一段、剪断、修好、逐帧检查"
        }
    }
}

// MARK: - the job

final class SelfTestJob: ObservableObject {
    enum State: Equatable { case running, stopping, finished, stopped, failed(String) }
    @Published var state: State = .running
    @Published var current: SelfTest.Part?
    @Published var message = ""
    @Published var results: [SelfTest.Part: SelfTest.PartResult] = [:]
    let parts: [SelfTest.Part]
    let work: URL
    let resultFile: URL
    let startedAt = Date()
    private let run = CLIRun()
    var onDone: ((SelfTestJob) -> Void)?

    var isActive: Bool { state == .running || state == .stopping }
    var failed: Int { results.values.reduce(0) { $0 + $1.failed } }
    var passed: Int { results.values.reduce(0) { $0 + $1.passed } }

    init(parts: [SelfTest.Part]) {
        self.parts = parts
        let s = stamp()
        work = FileManager.default.temporaryDirectory.appendingPathComponent("exfat-doctor-自检_" + s, isDirectory: true)
        resultFile = AppPaths.selfTests.appendingPathComponent(s + ".json")
        var args = ["selftest", "--progress-json", "--work", work.path, "--json", resultFile.path,
                    "--parts", parts.map { $0.rawValue }.joined(separator: ",")]
        if let h = ProcessInfo.processInfo.environment["EXFATDOCTOR_HELPERS"] { args += ["--helpers", h] }
        run.onLine = { [weak self] l in self?.line(l) }
        run.onExit = { [weak self] code, err in self?.exited(code, err) }
        do { try run.start(args, admin: false) } catch { state = .failed(error.localizedDescription) }
    }

    private func line(_ l: String) {
        let d = Data(l.utf8)
        guard let o = (try? JSONSerialization.jsonObject(with: d)) as? [String: Any], let ev = o["event"] as? String else { return }
        switch ev {
        case "progress":
            current = (o["part"] as? String).flatMap(SelfTest.Part.init(rawValue:))
            message = o["message"] as? String ?? ""
        case "part":
            if let r = try? JSONDecoder().decode(SelfTest.PartResult.self, from: d) { results[r.part] = r }
        default:
            break
        }
    }

    private func exited(_ code: Int32, _ err: String) {
        if state == .stopping {
            state = .stopped
        } else if results.count == parts.count {
            state = .finished
        } else {
            let m = err.trimmingCharacters(in: .whitespacesAndNewlines)
            state = .failed(m.isEmpty ? "自检没有做完（代码 \(code)）。" : m)
        }
        current = nil
        onDone?(self)
    }

    func stop() {
        guard state == .running else { return }
        state = .stopping
        run.terminate()
    }
}

final class SelfTestState: ObservableObject {
    @Published var job: SelfTestJob?
    @Published var last: SelfTest.Result?
    private var sub: AnyCancellable?

    init() { loadLast() }

    func start() {
        guard job?.isActive != true else { return }
        let j = SelfTestJob(parts: SelfTest.Part.allCases)
        sub = j.objectWillChange.sink { [weak self] _ in self?.objectWillChange.send() }
        j.onDone = { [weak self] _ in self?.loadLast() }
        job = j
    }

    func loadLast() {
        guard let names = try? FileManager.default.contentsOfDirectory(atPath: AppPaths.selfTests.path) else { return }
        let dec = JSONDecoder()
        dec.dateDecodingStrategy = .iso8601
        for n in names.filter({ $0.hasSuffix(".json") }).sorted(by: >) {
            if let d = try? Data(contentsOf: AppPaths.selfTests.appendingPathComponent(n)),
               let r = try? dec.decode(SelfTest.Result.self, from: d) {
                last = r
                return
            }
        }
    }

    func runningJobNames() -> [String] { job?.isActive == true ? ["自检"] : [] }
    func quitNow() { job?.stop() }
}

// MARK: - the page

struct SelfTestView: View {
    @ObservedObject var state: SelfTestState

    var body: some View {
        let j = state.job, isBusy = j?.isActive == true, how = summary
        Page(key: isBusy ? "running" : shown.isEmpty ? "start" : "result", title: how.title, text: how.text) {
            Grid(horizontalSpacing: 12, verticalSpacing: 12) {
                GridRow { tile(.disk); tile(.copy) }
                GridRow { tile(.media); tile(.video) }
            }
        } under: { RowList(rows) } foot: {
            PageFoot(buttons: buttons) {
                Facts([Fact(icon: "lock", text: "不碰任何硬盘，不用密码")] + (isBusy ? [Fact(icon: "clock", text: "已经 \(durationText(Date().timeIntervalSince(j!.startedAt)))")] : []))
            }
        }
    }

    /// What the tiles show: the results of the run that goes on, or the last ones that were saved.
    private var shown: [SelfTest.Part: SelfTest.PartResult] {
        if let j = state.job, j.isActive || !j.results.isEmpty { return j.results }
        var out: [SelfTest.Part: SelfTest.PartResult] = [:]
        for r in state.last?.parts ?? [] { out[r.part] = r }
        return out
    }

    private var summary: (title: String, text: String) {
        if let j = state.job {
            if j.isActive { return (j.state == .stopping ? "正在停下…" : "正在自检", j.message.isEmpty ? "自己出题，自己考。" : j.message) }
            if case .failed(let m) = j.state { return ("自检没做完", m) }
            if j.state == .stopped { return ("停下了", "没考的还没考。") }
        }
        let rs = Array(shown.values)
        guard !rs.isEmpty else { return ("每样功能都管用吗？", "自己出题，自己考，几分钟。") }
        let failed = rs.reduce(0) { $0 + $1.failed }, passed = rs.reduce(0) { $0 + $1.passed }, hasError = rs.contains { $0.error != nil }
        let left = SelfTest.Part.allCases.count - rs.filter { $0.skipped == nil }.count
        let when = state.job == nil ? state.last.map { "，" + $0.finishedAt.dayAndTime() } ?? "" : ""
        return (failed > 0 ? "有 \(failed) 项没通过" : hasError ? "有一样没考完" : left > 0 ? "考过的都通过了" : "全部通过",
                "\(passed) 项通过\(when)。" + (left > 0 ? "有 \(left) 样没考。" : ""))
    }

    /// One of the four parts: what it does, and how it went.
    private func tile(_ p: SelfTest.Part) -> some View {
        let r = shown[p], isNow = state.job?.isActive == true && state.job?.current == p
        return HStack(spacing: 13) {
            Image(systemName: p.icon).font(.system(size: 19, weight: .medium)).foregroundStyle(DG.blueInk).frame(width: 26).accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 3) {
                Text(p.title).font(.system(size: 14, weight: .semibold)).foregroundStyle(DG.ink)
                Text(p.exam).font(.system(size: 12)).foregroundStyle(DG.ink2).fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 6)
            if isNow { ProgressView().controlSize(.small).accessibilityLabel("正在考") } else if let r {
                let isBad = r.failed > 0 || r.error != nil, tone: Tone = isBad ? .warning : r.skipped != nil ? .neutral : .success
                HStack(spacing: 5) {
                    Image(systemName: isBad ? "xmark.circle.fill" : r.skipped != nil ? "minus.circle" : "checkmark.circle.fill").font(.system(size: 14, weight: .medium))
                    Text(isBad ? r.failed > 0 ? "\(r.failed) 项没过" : "没考完" : r.skipped != nil ? "没考" : "\(r.passed) 项").font(.system(size: 12, weight: .semibold)).monospacedDigit()
                }
                .foregroundStyle(tone == .neutral ? DG.ink2 : tone.text)
                .fixedSize()
            }
        }
        .padding(.horizontal, 15).padding(.vertical, 13)
        .frame(maxWidth: .infinity, minHeight: 66, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 14, style: .continuous).fill(DG.sheet))
        .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).strokeBorder(isNow ? DG.blue2 : .clear, lineWidth: 2))
        .accessibilityElement(children: .combine)
    }

    private var rows: [PageRow] {
        var out: [PageRow] = []
        let rs = SelfTest.Part.allCases.compactMap { shown[$0] }
        for r in rs {
            if let s = r.skipped { out.append(PageRow(id: "skipped " + r.part.rawValue, icon: "minus.circle", title: "\(r.part.title)没考", advice: s)) }
            if let e = r.error { out.append(PageRow(id: "error " + r.part.rawValue, icon: "xmark.octagon", tone: .warning, title: "\(r.part.title)没考完", advice: e)) }
            for (i, c) in r.checks.enumerated() where !c.ok {
                out.append(PageRow(id: "\(r.part.rawValue) \(i)", icon: "xmark.circle", tone: .warning, title: c.what, advice: c.detail))
            }
        }
        if rs.contains(where: { !$0.checks.isEmpty }) {
            out.append(PageRow(id: "all", icon: "list.bullet", title: "看每一项", inside: { AnyView(EveryCheck(results: rs)) }))
        }
        return out
    }

    private var buttons: [StepButton] {
        if let j = state.job, j.isActive { return [StepButton(title: "停下", enabled: j.state == .running) { j.stop() }] }
        var b: [StepButton] = []
        if let w = state.job?.work ?? state.last.map({ URL(fileURLWithPath: $0.work) }), FileManager.default.fileExists(atPath: w.path) {
            b.append(StepButton(title: "看测试用的文件") { revealInFinder(w.path) })
        }
        return b + [StepButton(title: shown.isEmpty ? "开始自检" : "再自检一次", main: true) { state.start() }]
    }
}

/// Every single check, part by part.
private struct EveryCheck: View {
    let results: [SelfTest.PartResult]

    var body: some View {
        LazyVStack(alignment: .leading, spacing: 4) {
            ForEach(results, id: \.part) { r in
                if !r.checks.isEmpty {
                    Text(r.part.title).font(.system(size: 12, weight: .semibold)).foregroundStyle(DG.ink).padding(.top, 6)
                    ForEach(Array(r.checks.enumerated()), id: \.offset) { _, c in
                        HStack(alignment: .firstTextBaseline, spacing: 6) {
                            Image(systemName: c.ok ? "checkmark" : "xmark").font(.system(size: 9, weight: .bold)).foregroundStyle(c.ok ? DG.greenInk : DG.orangeInk).frame(width: 12)
                            Text(c.what).font(.system(size: 12)).foregroundStyle(DG.ink2).fixedSize(horizontal: false, vertical: true)
                        }
                        .accessibilityElement(children: .combine)
                        .accessibilityValue(c.ok ? "通过" : "没通过")
                    }
                }
            }
        }
    }
}
