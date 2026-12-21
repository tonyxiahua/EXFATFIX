import SwiftUI
import AppKit
import WebKit
import ExFATCore

// The window: the list of disks and tools at the left, the page, and at its right, when asked for, the technical details.
// List, toolbar, inspector, menus and buttons are those of macOS, so they look the way they do elsewhere on that Mac.

struct ContentView: View {
    @EnvironmentObject private var model: AppModel
    @Environment(\.openWindow) private var openWindow
    @State private var showsDetails = DevHarness.env["EXFATDOCTOR_DETAILS"] != nil && DevHarness.active

    var body: some View {
        NavigationSplitView {
            Sidebar().navigationSplitViewColumnWidth(min: 190, ideal: 212, max: 300).modifier(NoToggle())
        } detail: { detail }
            .onAppear { model.openWindow = { openWindow(id: $0) } }
    }

    @ViewBuilder private var detail: some View {
        switch model.selection {
        case .volume(let id)?:
            if let s = model.disks.first(where: { $0.id == id }) {
                DiskPage(state: s).id(id)
                    .navigationTitle(s.volume.name).navigationSubtitle(s.volume.subtitle)
                    .modifier(Details(state: s, isShown: $showsDetails))
            } else { NoDisk(title: "这块盘拔掉了", text: "接上它，就回到这里。").modifier(EmptyBar()) }
        case .videoRepair?:
            VideoRepairView(state: model.video).navigationTitle("修视频").navigationSubtitle("MP4、MOV").modifier(EmptyBar())
        case .mediaCheck?:
            MediaCheckView(state: model.media).navigationTitle("检查文件").navigationSubtitle("照片、视频、录音、PDF").modifier(EmptyBar())
        case nil: NoDisk(title: "接上要看的硬盘", text: "它会出现在左边。大于 17.59 TB 的 exFAT 盘，这里会提醒你。").modifier(EmptyBar())
        }
    }
}

/// With nothing in it the toolbar would shrink to a low title bar, and the page would jump when another is chosen.
private struct EmptyBar: ViewModifier {
    func body(content: Content) -> some View {
        content.toolbar {
            if #available(macOS 26.0, *) { ToolbarItem(placement: .primaryAction) { nothing }.sharedBackgroundVisibility(.hidden) } else { ToolbarItem(placement: .primaryAction) { nothing } }
        }
    }

    private var nothing: some View { Color.clear.frame(width: 1, height: 28).accessibilityHidden(true) }
}

/// The steps are in the list: so nothing on the window invites to put it away.  (The menu can, 显示 → 隐藏边栏.)
private struct NoToggle: ViewModifier {
    @ViewBuilder func body(content: Content) -> some View {
        if #available(macOS 14.0, *), !OldLook.on { content.toolbar(removing: .sidebarToggle) } else { content }
    }
}

private struct NoDisk: View {
    let title: String, text: String

    var body: some View {
        Page(key: title, title: title, text: text) {
            BigDisk(picture: DiskPicture(name: "", isSilver: true, cells: DiskPicture.cells(free: 1.1))).compositingGroup().opacity(0.55).accessibilityHidden(true)
        } under: { EmptyView() } foot: { EmptyView() }
            .navigationTitle("exFAT 硬盘医生").navigationSubtitle("")
    }
}

// MARK: - the list at the left

/// A line of the list.
private enum Line: Hashable {
    case disk(String), step(String, Stage), tool(SidebarItem)
}

struct Sidebar: View {
    @EnvironmentObject private var model: AppModel
    /// The line that was clicked just now.  The list has marked it already; if it heard at once that another one is chosen (a disk at risk
    /// is always on one of its steps) it would mark that as well.  So it is told a moment later.
    @State private var clicked: Line?

    var body: some View {
        List(selection: chosen) {
            Section {
                if model.disks.isEmpty { Text("还没接上").foregroundStyle(DG.ink2) }
                ForEach(model.disks, id: \.id) { d in
                    SideLine { DiskLine(state: d) }.tag(Line.disk(d.id))
                    if d.atRisk { ForEach(Stage.allCases) { s in StepLine(state: d, stage: s, isChosen: model.selection == .volume(d.id) && d.stage == s) } }
                }
            } header: { title("硬盘") }
            Section {
                SideLine { VideoLine(state: model.video) }.tag(Line.tool(.videoRepair))
                SideLine { MediaLine(state: model.media) }.tag(Line.tool(.mediaCheck))
            } header: { title("工具") }
        }
        .listStyle(.sidebar)
        .background(Unfocused())
    }

    /// (macOS would draw it too pale to read easily)
    private func title(_ s: String) -> some View { Text(s).foregroundStyle(DG.sideInk2) }

    private var current: Line? {
        switch model.selection {
        case .volume(let id)?: return model.disks.first { $0.id == id }.map { $0.atRisk ? .step(id, $0.stage) : .disk(id) }
        case let t?: return .tool(t)
        case nil: return nil
        }
    }

    private var chosen: Binding<Line?> {
        Binding { clicked ?? current } set: { l in
            clicked = l
            DispatchQueue.main.async { clicked = nil }
            switch l {
            case .disk(let id)?:
                // (to what is to be done now)
                model.disks.first { $0.id == id }?.step = nil
                model.selection = .volume(id)
            case .step(let id, let s)?:
                guard let d = model.disks.first(where: { $0.id == id }), d.isOpen(s) else { return }
                if d.stage != s { d.go(s) }
                model.selection = .volume(id)
            case .tool(let t)?: model.selection = t
            case nil: break
            }
            Unfocused.afterClick()
        }
    }
}

/// After a click the list gives the keyboard back, as in the Finder: what is chosen is grey then, and the one blue thing is the button
/// of the page.  Whoever goes through the list with the arrow keys keeps it.
struct Unfocused: NSViewRepresentable {
    func makeNSView(context: Context) -> NSView { First() }
    func updateNSView(_ v: NSView, context: Context) {}

    static func afterClick() {
        guard let e = NSApp.currentEvent, [.leftMouseDown, .leftMouseUp].contains(e.type), let w = e.window else { return }
        DispatchQueue.main.async { if w.firstResponder is NSTableView { w.makeFirstResponder(nil) } }
    }

    /// When the window comes up, nobody has touched the list yet.
    private final class First: NSView {
        private var isDone = false
        override func viewDidMoveToWindow() {
            guard window != nil, !isDone else { return }
            isDone = true
            for t in [0, 0.1, 0.4] { DispatchQueue.main.asyncAfter(deadline: .now() + t) { [weak self] in if let w = self?.window, w.firstResponder is NSTableView { w.makeFirstResponder(nil) } } }
        }
    }
}

private struct OnBlueKey: EnvironmentKey { static let defaultValue = false }
private extension EnvironmentValues {
    /// The line that this stands in is blue: it is the chosen one, and the list has the keyboard.
    var onBlue: Bool {
        get { self[OnBlueKey.self] }
        set { self[OnBlueKey.self] = newValue }
    }
}

/// A line of a list at the left.  (On macOS 13 nothing tells what it stands on: its words change their colour by themselves there too.)
struct SideLine<Content: View>: View {
    @ViewBuilder let content: Content

    var body: some View {
        if #available(macOS 14.0, *), !OldLook.on { Told(content: content) } else { content }
    }

    @available(macOS 14.0, *) private struct Told: View {
        let content: Content
        @Environment(\.backgroundProminence) private var prominence
        var body: some View { content.environment(\.onBlue, prominence == .increased) }
    }
}

/// Its symbol and its name.
struct SideLabel: View {
    let title: String
    let icon: String
    var isDim = false
    @Environment(\.onBlue) private var onBlue

    var body: some View {
        Label {
            Text(title).foregroundStyle(isDim && !onBlue ? DG.sideInk2 : Color.primary)
        } icon: { Image(systemName: icon).foregroundStyle(onBlue ? Color.white : isDim ? DG.sideInk2 : DG.blueInk) }
            .lineLimit(1)
    }
}

private struct DiskLine: View {
    @ObservedObject var state: VolumeState

    var body: some View {
        // (until everything on it is safe)
        let warns = state.atRisk && !state.allSaved
        HStack(spacing: 4) {
            SideLabel(title: state.volume.name, icon: state.isHere ? "externaldrive" : "externaldrive.badge.xmark", isDim: !state.isHere)
            Spacer(minLength: 4)
            if warns {
                Image(systemName: "exclamationmark").font(.system(size: 10, weight: .heavy)).foregroundStyle(Color(hex: 0x241200))
                    .frame(width: 16, height: 16).background(Circle().fill(DG.orange)).accessibilityHidden(true)
            }
        }
        .help(state.status)
        .accessibilityElement(children: .combine)
        .accessibilityValue(state.status)
    }
}

private struct StepLine: View {
    @ObservedObject var state: VolumeState
    let stage: Stage
    let isChosen: Bool

    var body: some View {
        let mark = state.mark(stage), isOpen = state.isOpen(stage)
        SideLine { Words(title: stage.title, mark: mark, isOpen: isOpen, isChosen: isChosen) }
        .padding(.leading, 11)
        .tag(Line.step(state.id, stage))
        .modifier(CanBeChosen(isOpen))
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("第 \(stage.rawValue + 1) 步，\(stage.title)")
        .accessibilityValue(words(mark) + (isOpen ? "" : "，还不能点"))
        .accessibilityAddTraits(.isStaticText)                          // (without a kind its value is not read)
    }

    private struct Words: View {
        let title: String, mark: Stage.Mark, isOpen: Bool, isChosen: Bool
        @Environment(\.onBlue) private var onBlue

        var body: some View {
            HStack(spacing: 8) {
                StepMark(mark: mark, isOpen: isOpen)
                Text(title).fontWeight(isChosen ? .semibold : .regular).foregroundStyle(isOpen || onBlue ? Color.primary : DG.sideInk2)
                Spacer(minLength: 4)
                if case .running(let q?) = mark { Text("\(Int(q * 100))%").font(.system(size: 11)).monospacedDigit().foregroundStyle(onBlue ? Color.white : isChosen ? Color.primary : DG.sideInk2) }
            }
        }
    }

    private func words(_ m: Stage.Mark) -> String {
        switch m {
        case .todo: return "还没做"
        case .now: return "现在做这一步"
        case .running(let q): return "正在做" + (q.map { "，\(Int($0 * 100))%" } ?? "")
        case .done: return "做好了"
        case .partly: return stage == .save && !state.toSettle.isEmpty ? "拷完了，还有事要你看" : "有一部分没看到"
        }
    }
}

private struct CanBeChosen: ViewModifier {
    let can: Bool
    init(_ c: Bool) { can = c }
    @ViewBuilder func body(content: Content) -> some View {
        if #available(macOS 14.0, *), !OldLook.on { content.selectionDisabled(!can) } else { content }
    }
}

/// How far a step is: a ring, a dot in it, a piece of the ring, a tick; or the sign that a disk at risk has.
struct StepMark: View {
    let mark: Stage.Mark
    let isOpen: Bool
    @Environment(\.onBlue) private var onBlue

    var body: some View {
        ZStack {
            switch mark {
            case .done:
                Circle().fill(DG.tick)
                Image(systemName: "checkmark").font(.system(size: 8, weight: .heavy)).foregroundStyle(.white)
            case .partly:
                Circle().fill(DG.orange)
                Image(systemName: "exclamationmark").font(.system(size: 9, weight: .heavy)).foregroundStyle(Color(hex: 0x241200))
            case .now: Circle().strokeBorder(onBlue ? Color.white : DG.blue2, lineWidth: 4)
            case .running(let q):
                Circle().strokeBorder(onBlue ? Color.white.opacity(0.35) : DG.wash2, lineWidth: 2.5)
                Circle().inset(by: 1.25).trim(from: 0, to: max(q ?? 0.25, 0.04)).stroke(onBlue ? Color.white : DG.blue2, style: StrokeStyle(lineWidth: 2.5, lineCap: .round)).rotationEffect(.degrees(-90))
            case .todo: Circle().strokeBorder(onBlue ? Color.white : isOpen ? DG.ink2 : DG.ink3, lineWidth: 1.5)
            }
        }
        .frame(width: 14, height: 14)
        .accessibilityHidden(true)
    }
}

private struct ToolLine: View {
    let title: String
    let icon: String
    let isBusy: Bool

    var body: some View {
        HStack(spacing: 4) {
            SideLabel(title: title, icon: icon)
            Spacer(minLength: 4)
            if isBusy { ProgressView().controlSize(.mini).accessibilityHidden(true) }
        }
        .accessibilityElement(children: .combine)
        .accessibilityValue(isBusy ? "正在做" : "")
    }
}

private struct VideoLine: View {
    @ObservedObject var state: VideoRepairState
    var body: some View { ToolLine(title: "修视频", icon: "film", isBusy: state.isBusy) }
}

private struct MediaLine: View {
    @ObservedObject var state: MediaCheckState
    var body: some View { ToolLine(title: "检查文件", icon: "checklist", isBusy: state.isRunning) }
}

// MARK: - the technical details

private struct Details: ViewModifier {
    @ObservedObject var state: VolumeState
    @Binding var isShown: Bool
    static let width: CGFloat = 232

    func body(content: Content) -> some View {
        side(content).toolbar {
            ToolbarItem(placement: .primaryAction) {
                Button { toggle() } label: { Label("技术细节", systemImage: "info.circle") }.labelStyle(.titleAndIcon)
                    .help(isShown ? "收起技术细节" : "格式、分界、簇，和完整的报告")
                    .accessibilityAddTraits(isShown ? .isSelected : [])
            }
        }
    }

    @ViewBuilder private func side(_ content: Content) -> some View {
        if #available(macOS 14.0, *), !OldLook.on {
            content.inspector(isPresented: $isShown) { DiskDetails(state: state).inspectorColumnWidth(min: 220, ideal: Self.width, max: 320) }
        } else {
            HStack(spacing: 0) {
                content
                if isShown {
                    Rectangle().fill(DG.sep).frame(width: 1).ignoresSafeArea()
                    DiskDetails(state: state).frame(width: Self.width).background(DG.side.ignoresSafeArea())
                }
            }
        }
    }

    /// The window makes room for them, if the screen has some: the page stays as wide as it is.  Without them it is as wide as before.
    private func toggle() {
        let opens = !isShown
        if let w = NSApp.keyWindow, let s = w.screen, !w.styleMask.contains(.fullScreen) {
            var f = w.frame
            f.size.width = opens ? f.width + Self.width : max(f.width - Self.grown, w.minSize.width)
            if opens, f.maxX > s.visibleFrame.maxX { f.origin.x = max(s.visibleFrame.minX, s.visibleFrame.maxX - f.width) }
            let fits = !opens || f.maxX <= s.visibleFrame.maxX + 1
            Self.grown = opens && fits ? Self.width : 0
            if fits, f != w.frame { w.setFrame(f, display: true, animate: !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion) }
        }
        isShown = opens
    }
    /// How much of the window's width is there for them alone.
    private static var grown: CGFloat = 0
}

struct DiskDetails: View {
    @ObservedObject var state: VolumeState
    @State private var showsAll = false

    var body: some View {
        let v = state.volume, r = state.report
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                Text("技术细节").font(.system(size: 13, weight: .semibold)).foregroundStyle(DG.ink).padding(.bottom, 10).accessibilityAddTraits(.isHeader)
                Grid(alignment: .topLeading, horizontalSpacing: 12, verticalSpacing: 7) {
                    ForEach(facts, id: \.name) { f in
                        GridRow {
                            Text(f.name).foregroundStyle(DG.ink2).accessibilityHidden(true)
                            Text(f.value).foregroundStyle(DG.ink).monospacedDigit().textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
                                .frame(maxWidth: .infinity, alignment: .trailing).multilineTextAlignment(.trailing)
                                .accessibilityElement(children: .ignore).accessibilityLabel(f.name).accessibilityValue(f.value).accessibilityAddTraits(.isStaticText)
                        }
                    }
                }
                .font(.system(size: 12))
                .padding(.bottom, 18)
                VStack(spacing: 8) {
                    if let r {
                        Button("完整的报告…") { showsAll = true }.buttonStyle(Wide())
                        if let u = state.reportURL { Button("导出报告…") { r.export(u) }.buttonStyle(Wide()) }
                    }
                    if v.fsType == "exfat" {
                        Button(r == nil ? "体检" : "再体检一次") { state.startCheck() }.buttonStyle(Wide()).disabled(!state.isHere || state.check.isActive)
                    }
                }
            }
            .padding(18)
        }
        .sheet(isPresented: $showsAll) { if let r = state.report { ReportSheet(report: r, url: state.reportURL) { showsAll = false } } }
        .onAppear { if DevHarness.active, DevHarness.env["EXFATDOCTOR_EXPAND"] != nil { showsAll = true } }
    }

    private var facts: [(name: String, value: String)] {
        let v = state.volume, isBig = v.fsType == "exfat" && v.totalBytes > sixteenTiB
        var f: [(String, String)] = [("格式", v.formatName), ("容量", humanBytes(v.totalBytes)), ("剩", humanBytes(v.freeBytes))]
        if isBig { f.append(("分界", "16 TiB（17.59 TB）")) }
        if let r = state.report {
            if isBig {
                f.append(("之后的空间", "\(humanBytes(r.volumeBytes - sixteenTiB))，空着 \(humanBytes(r.freeAboveLineBytes))"))
                f.append(("之后的文件夹", "\(r.highDirectories.count) 个"))
            }
            f.append(("簇", "\(r.clusterSize / 1024) KiB"))
            if r.highDirectories.contains(where: { $0.macListing == .unreadable }) { f.append(("访达的报错", "−50")) }
            f.append(("体检", r.createdAt))
        } else if isBig { f.append(("之后的空间", humanBytes(v.totalBytes - sixteenTiB))) }
        f.append(("设备", (v.device as NSString).lastPathComponent))
        if state.isHere { f.append(("位置", v.mountPoint)) }
        return f
    }

    /// As wide as the column.
    private struct Wide: PrimitiveButtonStyle {
        func makeBody(configuration: Configuration) -> some View {
            Button(role: configuration.role, action: configuration.trigger) { configuration.label.font(.system(size: 13)).frame(maxWidth: .infinity) }
                .buttonStyle(.bordered).controlSize(.large)
        }
    }
}

extension CheckReport {
    /// The report in words, wherever the person wants it.
    func export(_ json: URL) {
        let md = json.deletingPathExtension().appendingPathExtension("md")
        let p = NSSavePanel()
        p.nameFieldStringValue = "\(safeFileName(volumeLabel))_体检报告.md"
        p.message = "文字报告，用“文本编辑”就能打开，也可以发给别人看"
        if p.runModal() == .OK, let dst = p.url {
            // an old one of that name (the user confirmed replacing it in the panel) goes only once the new one is complete
            do { try Data(contentsOf: md).write(to: dst, options: .atomic) } catch { NSAlert(error: error).runModal() }
        }
    }
}

/// Everything that a check has found.
struct ReportSheet: View {
    let report: CheckReport
    let url: URL?
    let close: () -> Void

    var body: some View {
        VStack(spacing: 0) {
            VStack(alignment: .leading, spacing: 4) {
                Text("完整的报告").font(.system(size: 17, weight: .bold)).foregroundStyle(DG.ink).accessibilityAddTraits(.isHeader)
                Text("\(report.volumeLabel) · \(report.createdAt) · \(report.verdict.title)").font(.system(size: 12)).foregroundStyle(DG.ink2).textSelection(.enabled)
            }
            .frame(maxWidth: .infinity, alignment: .leading).padding(EdgeInsets(top: 20, leading: 24, bottom: 14, trailing: 24))
            ScrollView { ReportDetails(r: report).padding(EdgeInsets(top: 0, leading: 24, bottom: 18, trailing: 24)) }
            RowLine()
            HStack(spacing: 12) {
                if let u = url {
                    Button("在访达中显示") { revealInFinder(u.deletingPathExtension().appendingPathExtension("md").path) }.buttonStyle(.quiet)
                    Button("导出…") { report.export(u) }.buttonStyle(.quiet)
                }
                Spacer()
                Button("好", action: close).buttonStyle(.ink).keyboardShortcut(.defaultAction)
            }
            .padding(EdgeInsets(top: 14, leading: 24, bottom: 18, trailing: 24))
        }
        .frame(width: 640, height: 560)
        .background(DG.win)
        .onExitCommand(perform: close)
    }
}

// MARK: - the manual

struct GuideView: View {
    var body: some View {
        if let u = Bundle.main.url(forResource: "SOP", withExtension: "html") { WebView(url: u) } else {
            Text("找不到使用说明（SOP.html）").foregroundStyle(DG.ink2).frame(maxWidth: .infinity, maxHeight: .infinity).background(DG.win)
        }
    }
}

struct WebView: NSViewRepresentable {
    let url: URL

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeNSView(context: Context) -> WKWebView {
        let w = WKWebView()
        w.navigationDelegate = context.coordinator
        w.underPageBackgroundColor = NSColor(DG.win)
        w.loadFileURL(url, allowingReadAccessTo: url.deletingLastPathComponent())
        return w
    }

    func updateNSView(_ v: WKWebView, context: Context) {}

    final class Coordinator: NSObject, WKNavigationDelegate {
        // links to web pages open in the normal browser
        func webView(_ webView: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            if let u = a.request.url, let s = u.scheme, s == "http" || s == "https" {
                NSWorkspace.shared.open(u)
                decisionHandler(.cancel)
            } else { decisionHandler(.allow) }
        }
    }
}
