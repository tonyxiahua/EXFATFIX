import SwiftUI
import AppKit
import Combine
import UserNotifications
import ExFATCore

// What the pages of 「拷出来」 and 「换格式」 are made of: the disks to choose from, the speed, the two ways to format, and the word that all is done.

// MARK: - where to

/// Where the files can go: the disks that are there, with the room on each of them, the places of earlier copies, and any other folder.
final class Targets: ObservableObject {
    final class Option: Identifiable {
        let id: String
        let folder: URL
        /// The whole disk, or a folder on it.
        let volume: MountedVolume?
        let look = FolderChoice()
        init(_ folder: URL, _ volume: MountedVolume?) { id = folder.standardizedFileURL.path; self.folder = folder; self.volume = volume }
        var check: DestinationCheck? { look.answer?.check }
        var goesOn: Bool { look.answer?.place.goesOn == true && look.answer?.place.filesGone == false }
        var fits: Bool { look.isGood && check?.short == 0 }
    }

    @Published private(set) var options: [Option] = []
    /// What the person has picked; until then the best one is.
    @Published private var picked: String?
    /// The place that the person wants to leave: it is still there, but another one is put forward.
    private var left: String?
    private var subs: [AnyCancellable] = [], made = ""

    var chosen: Option? { options.first { $0.id == picked } ?? best }
    var look: FolderChoice? { chosen?.look }
    /// A copy that was begun goes on; or else the disk with the most room on it, if all of it fits there.
    private var best: Option? {
        let all = options.filter { $0.id != left }
        return all.first { $0.goesOn && $0.look.isGood } ?? all.filter { $0.fits && $0.volume != nil }.max { rank($0) < rank($1) }
    }
    private func rank(_ o: Option) -> (Int, UInt64) { (["apfs", "hfs"].contains(o.volume?.fsType ?? "") ? 1 : 0, o.check?.free ?? 0) }

    /// The disks that are shown: those with room first.  (With many of them, the others can be reached by 「别的文件夹…」.)
    var shown: [Option] {
        let sorted = options.sorted { a, b in
            func place(_ o: Option) -> Int { o.goesOn ? 0 : o.volume == nil ? 1 : o.fits ? 2 : o.look.isGood || o.look.answer == nil ? 3 : 4 }
            return place(a) != place(b) ? place(a) < place(b) : (a.check?.free ?? a.volume?.freeBytes ?? 0) > (b.check?.free ?? b.volume?.freeBytes ?? 0)
        }
        return sorted.enumerated().filter { $0.offset < 4 || $0.element.id == chosen?.id }.map { $0.element }
    }

    func pick(_ o: Option) { picked = o.id }
    func leave(_ folder: String) {
        left = URL(fileURLWithPath: folder).standardizedFileURL.path
        picked = nil
    }

    /// `known`: folders that something of this disk was brought to before.
    func update(_ s: VolumeState, volumes: [MountedVolume]) {
        let v = s.volume
        let known = (s.strays.map { $0.files } + [s.copyJob?.place.files, s.extractJob?.place.files].compactMap { $0 }).map { ($0 as NSString).deletingLastPathComponent }
        let disks = volumes.filter { $0.mountPoint != v.mountPoint && $0.mountPoint != "/" && !$0.mountPoint.hasPrefix("/System/") }
        let key = ([v.mountPoint, "\(v.usedBytes >> 24)"] + disks.map { "\($0.mountPoint) \($0.freeBytes >> 24)" } + known).joined(separator: "\n")
        guard key != made else { return }
        made = key
        var all: [Option] = disks.map { Option(URL(fileURLWithPath: $0.mountPoint), $0) }
        for k in known where !all.contains(where: { $0.id == k }) && FileManager.default.fileExists(atPath: k) { all.append(Option(URL(fileURLWithPath: k), nil)) }
        // (what the person has chosen in the panel stays)
        if let own = options.first(where: { o in o.volume == nil && !all.contains { $0.id == o.id } }) { all.append(Option(own.folder, nil)) }
        show(all, v)
    }

    func add(_ folder: URL, _ source: MountedVolume) {
        let o = Option(folder, nil)
        if !options.contains(where: { $0.id == o.id }) { show(options + [o], source) }
        picked = o.id
    }

    private func show(_ all: [Option], _ source: MountedVolume) {
        options = all
        subs = all.map { o in o.look.objectWillChange.sink { [weak self] _ in DispatchQueue.main.async { self?.objectWillChange.send() } } }
        for o in all where o.look.folder == nil { o.look.choose(o.folder, source: source, need: source.usedBytes) { CopyJob.place(in: $0, source: $1) } }
    }
}

struct TargetList: View {
    @ObservedObject var state: VolumeState
    @ObservedObject var targets: Targets
    @Binding var trash: Bool
    @EnvironmentObject private var model: AppModel

    var body: some View {
        let shown = targets.shown, chosen = targets.chosen?.id
        VStack(spacing: 10) {
            ListBox {
                ForEach(Array(shown.enumerated()), id: \.element.id) { i, o in
                    let can = o.volume == nil || o.goesOn || o.fits
                    ChoiceRow(isFirst: i == 0, isChosen: o.id == chosen, enabled: can, icon: o.volume == nil ? "folder" : "externaldrive", title: o.volume?.name ?? Self.short(o.id),
                              detail: Self.detail(o), choose: { targets.pick(o) })
                        .help(o.id)
                }
                ChoiceRow(isFirst: shown.isEmpty, isChosen: false, title: "别的文件夹…") {
                    if let u = chooseFolder(message: "选一个文件夹，放“\(state.volume.name)”里的全部内容（要在另一块硬盘上）") { targets.add(u, state.volume) }
                }
                .accessibilityRemoveTraits(.isSelected)
            }
            Toggle("废纸篓里的也拷", isOn: $trash).toggleStyle(.checkbox).font(.system(size: 12)).foregroundStyle(DG.ink2)
                .frame(maxWidth: .infinity, alignment: .leading).padding(.leading, 14)
                .help("macOS 可能只让看你自己扔的；拷不到的，拷完会说")
        }
        .onAppear { targets.update(state, volumes: model.disks.filter { $0.isHere }.map { $0.volume }) }
        .onReceive(model.objectWillChange.receive(on: DispatchQueue.main)) { _ in targets.update(state, volumes: model.disks.filter { $0.isHere }.map { $0.volume }) }
    }

    /// “新盘 › 素材”
    static func short(_ path: String) -> String { path.hasPrefix("/Volumes/") ? path.dropFirst("/Volumes/".count).replacingOccurrences(of: "/", with: " › ") : (path as NSString).abbreviatingWithTildeInPath }

    private static func detail(_ o: Targets.Option) -> String {
        guard let a = o.look.answer else { return o.volume.map { "剩 \(sized($0.freeBytes))" } ?? "" }
        if !a.check.errors.isEmpty { return a.check.why }
        if o.goesOn { return "接着上次拷，已有 \(sized(a.place.doneBytes))" + (a.check.short > 0 ? "，还差 \(sized(a.check.short))" : "") }
        return "剩 \(sized(a.check.free))，" + (a.check.short > 0 ? "还差 \(sized(a.check.short))" : "放得下")
    }
}

// MARK: - how fast

/// The speed of the copy, and what the chosen one does: a menu that looks like the buttons of the same row.
struct SpeedMenu: View {
    @ObservedObject var job: CopyJob

    var body: some View {
        HStack(spacing: 14) {
            // (a pause has its own button)
            Menu {
                Picker("速度", selection: $job.mode) { ForEach(SpeedMode.allCases.filter { $0 != .pause }) { Text($0.title).tag($0) } }.pickerStyle(.inline).labelsHidden()
            } label: { Text("速度：" + job.mode.title) }
                .menuStyle(.button).modifier(SystemButton()).fixedSize()
                .help("改了以后，最多 15 秒生效")
            Text([job.mode.explanation, job.speedText].filter { !$0.isEmpty }.joined(separator: " · "))
                .font(.system(size: 12)).monospacedDigit().foregroundStyle(DG.ink2).lineLimit(2)
        }
    }
}

// MARK: - what becomes of the disk

/// Where the disk will be used once it is formatted again: that decides how.
enum FormatTarget: String { case mac, windows }

struct FormatCards: View {
    @ObservedObject var state: VolumeState
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        let n = state.parts
        VStack(spacing: 14) {
            HStack(spacing: 12) {
                card(.mac, "laptopcomputer", "只接 Mac", "一整块，用起来最省心")
                card(.windows, "pc", "也接 Windows", n == 1 ? "不用分区" : "分成\(DiskPage.few(n))个区")
            }
            if let f = state.formatFor {
                HStack(alignment: .top, spacing: 12) { ForEach(Array(steps(f, n).enumerated()), id: \.offset) { i, s in step(i + 1, s) } }
                    .id(f).transition(.opacity)
            }
        }
        .animation(reduceMotion ? nil : .easeOut(duration: 0.16), value: state.formatFor)
    }

    /// In the Disk Utility.  (It cannot divide a disk that is exFAT: that has to become something else first.)
    private func steps(_ f: FormatTarget, _ n: Int) -> [String] {
        let choose = "左边选“\(state.nameOnDisk.isEmpty ? state.volume.name : state.nameOnDisk)”"
        if f == .mac { return [choose, "点“抹掉”", "格式选“APFS”"] }
        return n == 1 ? [choose, "点“抹掉”", "格式选“exFAT”"] : [choose, "点“抹掉”，先选“Mac OS 扩展”", "点“分区”分\(DiskPage.few(n))个，都选“exFAT”"]
    }

    private func step(_ n: Int, _ text: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            Text("\(n)").font(.system(size: 11, weight: .semibold)).foregroundStyle(DG.ink).frame(width: 18, height: 18).background(Circle().fill(DG.wash2))
            Text(text).font(.system(size: 13)).foregroundStyle(DG.ink).fixedSize(horizontal: false, vertical: true)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
    }

    private func card(_ f: FormatTarget, _ icon: String, _ title: String, _ text: String) -> some View {
        ChoiceCard(icon: icon, title: title, text: text, isChosen: state.formatFor == f) { state.formatFor = f }
    }
}

// MARK: - the word that it is done

extension VolumeState {
    /// Something that has taken long is over.  (What is still lacking is clear only a moment later.)  Whoever has stopped it knows.
    func tellEnd(of j: CopyJob) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self, weak j] in
            guard let self, let j, j === self.copyJob, !j.isActive, j.state != .stopped, j.state != .moved else { return }
            // (what the copy lacks may have been read out before it)
            Bell.ring(self.basis === j ? self.endTitle ?? CopyStory(job: j, state: self).head.title : CopyStory(job: j, state: self).head.title, "“\(self.volume.name)” → “\(j.target.name)”")
        }
    }
    func tellEnd(of e: ExtractJob) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self, weak e] in
            guard let self, let e, e === self.extractJob, !e.isActive, e.state != .stopped, !e.wasRefused else { return }
            Bell.ring(self.endTitle ?? ReadOutStory(job: e, state: self).head.title, "“\(self.volume.name)” → “\(e.target.name)”")
        }
    }
    /// What the page says that rests on a finished copy; nil: there is no such copy, or it is not in order.
    var endTitle: String? {
        guard copyEnded else { return nil }
        switch saving {
        case .nothing: return savedTitle
        case .read where report != nil: return readTitle
        default: return nil
        }
    }
    /// It cannot go on without somebody: the disk has come off, say.  (Not told when it is back at once.)
    func tellWait(of j: CopyJob) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 5) { [weak self, weak j] in
            guard let self, let j, j === self.copyJob, j.isActive, let w = CopyStory(job: j, state: self).waiting else { return }
            Bell.ring(w.text, w.hint.isEmpty ? "拷好的都留着" : w.hint)
        }
    }
}

/// Tells when something is done that has taken hours: the window may be closed then.  macOS asks the person once whether it may; if not,
/// the icon in the Dock still jumps.
enum Bell {
    /// macOS has been told that it may.
    private(set) static var rings = false
    /// (a program that is not an app has no such thing, and pictures must not ask for anything)
    private static var center: UNUserNotificationCenter? { DevHarness.active || Bundle.main.bundleIdentifier == nil ? nil : .current() }

    static func look() {
        center?.getNotificationSettings { s in
            let may = s.authorizationStatus == .authorized || s.authorizationStatus == .provisional
            DispatchQueue.main.async { rings = may }
        }
        if DevHarness.active { rings = true }
    }

    /// Asked for when a copy is begun, never before: it is clear then what for.
    static func ask() {
        center?.requestAuthorization(options: [.alert, .sound]) { may, _ in
            DispatchQueue.main.async {
                rings = may
                AppModel.shared.objectWillChange.send()
            }
        }
    }

    static func ring(_ title: String, _ text: String) {
        guard !DevHarness.active, let app = NSApp else { return }            // (no app: a test runs this code)
        if !app.isActive { app.requestUserAttention(.informationalRequest) }
        guard rings, !app.isActive || app.windows.allSatisfy({ !$0.isVisible }) else { return }
        let c = UNMutableNotificationContent()
        c.title = title
        c.body = text
        c.sound = .default
        center?.add(UNNotificationRequest(identifier: UUID().uuidString, content: c, trigger: nil))
    }
}
