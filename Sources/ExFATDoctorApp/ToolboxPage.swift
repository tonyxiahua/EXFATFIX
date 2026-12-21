import SwiftUI
import AppKit

// The window 「专家工具箱」: the scripts written during the rescue, cleaned of everything that belonged to that one
// rescue, with a Chinese index (Toolbox/tools.json, made with the toolbox).  The window shows them by what they are
// for and how safe each one is, and copies the command that runs one in Terminal; it never runs them itself.

struct ToolboxIndex: Decodable {
    struct Group: Decodable, Identifiable {
        let id: String
        let short: String
        let title: String
        let icon: String
        let note: String
    }
    struct Tool: Decodable, Identifiable {
        let file: String
        let group: String
        let title: String
        let what: String
        let safety: String
        let needs: [String]
        let usage: [String]
        let doc: String
        var id: String { file }
    }
    let safety: [String: String]
    let needs: [String: String]
    let groups: [Group]
    let tools: [Tool]
}

final class ToolboxState: ObservableObject {
    @Published var index: ToolboxIndex?
    @Published var problem: String?
    /// the group shown, or nil for all of them
    @Published var group: String?
    @Published var query = ""
    @Published var open: Set<String> = []
    @Published var copied: String?
    /// Contents/Resources/Toolbox in the app; EXFATDOCTOR_TOOLBOX while developing
    let root: URL?

    init() {
        if let e = ProcessInfo.processInfo.environment["EXFATDOCTOR_TOOLBOX"] {
            root = URL(fileURLWithPath: e, isDirectory: true)
        } else {
            root = Bundle.main.resourceURL?.appendingPathComponent("Toolbox", isDirectory: true)
        }
        load()
    }

    func load() {
        guard let r = root, FileManager.default.fileExists(atPath: r.appendingPathComponent("tools.json").path) else {
            problem = "这个版本里没有带工具箱。"
            return
        }
        do {
            index = try JSONDecoder().decode(ToolboxIndex.self, from: Data(contentsOf: r.appendingPathComponent("tools.json")))
        } catch {
            problem = "工具箱的目录读不出来：\(error.localizedDescription)"
        }
    }

    func path(_ t: ToolboxIndex.Tool) -> String? {
        root?.appendingPathComponent("scripts", isDirectory: true).appendingPathComponent(t.file).path
    }

    func exists(_ t: ToolboxIndex.Tool) -> Bool { path(t).map { FileManager.default.fileExists(atPath: $0) } ?? false }

    /// the toolbox's settings (Toolbox/scripts/rescue_paths.py)
    static let settings = ["EXFAT_SOURCE", "EXFAT_DEVICE", "RESCUE_DEST", "RESCUE_WORK", "RESCUE_RECOVERED", "RESCUE_EXTRA"]

    /// what to paste into Terminal (the arguments are the user's to add).  sudo drops exported variables, so a tool
    /// that reads the raw device gets the settings handed over by env (an unset one arrives empty, which counts as unset).
    func command(_ t: ToolboxIndex.Tool) -> String {
        let p = shellQuote(path(t) ?? t.file)
        let sudo = t.needs.contains("raw")
            ? "sudo /usr/bin/env " + Self.settings.map { "\($0)=\"$\($0)\"" }.joined(separator: " ") + " "
            : ""
        if t.file.hasSuffix(".py") { return "cd / && \(sudo)/usr/bin/python3 -I -B \(p) " }
        if t.file.hasSuffix(".sh") { return "cd / && \(sudo)/bin/zsh \(p) " }
        return "cc -O2 -o aacsplit \(p) $(pkg-config --cflags --libs libavcodec libavutil)"
    }

    static let setup = """
    export EXFAT_SOURCE=/Volumes/坏盘名
    export EXFAT_DEVICE=/dev/rdisk?s?
    export RESCUE_DEST=/Volumes/好盘名
    """

    func copy(_ text: String, mark: String) {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(text, forType: .string)
        copied = mark
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.6) { [weak self] in
            if self?.copied == mark { self?.copied = nil }
        }
    }

    func tools(in g: ToolboxIndex.Group) -> [ToolboxIndex.Tool] {
        let q = query.trimmingCharacters(in: .whitespaces).lowercased()
        return (index?.tools ?? []).filter { t in
            t.group == g.id && (q.isEmpty || [t.file, t.title, t.what].contains { $0.lowercased().contains(q) })
        }
    }

    func toggle(_ t: ToolboxIndex.Tool) {
        if open.contains(t.file) { open.remove(t.file) } else { open.insert(t.file) }
    }
}

extension ToolboxIndex.Tool {
    var safetyIcon: String {
        switch safety {
        case "read": return "eye"
        case "new": return "doc.badge.plus"
        case "moves": return "arrow.left.arrow.right"
        case "report": return "doc.text"
        case "test": return "testtube.2"
        default: return "puzzlepiece.extension"
        }
    }

    var safetyTone: Tone {
        switch safety {
        case "read": return .success
        case "moves": return .caution
        default: return .neutral
        }
    }
}

// MARK: - the page

struct ToolboxView: View {
    @ObservedObject var state: ToolboxState
    private static let all = "all"

    var body: some View {
        if let ix = state.index {
            NavigationSplitView {
                List(selection: Binding<String?>(get: { state.group ?? Self.all }, set: { state.group = $0 == Self.all ? nil : $0; Unfocused.afterClick() })) {
                    line("全部", "square.grid.2x2", ix.tools.count).tag(Self.all)
                    Section("照这个顺序用") {
                        ForEach(ix.groups) { g in line(g.short, g.icon, ix.tools.filter { $0.group == g.id }.count).tag(g.id) }
                    }
                }
                .listStyle(.sidebar)
                .background(Unfocused())
                .navigationSplitViewColumnWidth(min: 180, ideal: 200, max: 260)
            } detail: {
                page(ix)
                    .searchable(text: $state.query, prompt: "找工具：名字或用途")
                    .toolbar {
                        ToolbarItem(placement: .primaryAction) {
                            Button { if let r = state.root { NSWorkspace.shared.open(r.appendingPathComponent("工具索引.md")) } } label: { Label("中文目录", systemImage: "list.bullet.rectangle") }
                                .labelStyle(.titleAndIcon).help("每个工具做什么、怎么用，都在一个文件里")
                        }
                    }
            }
            .navigationTitle("专家工具箱").navigationSubtitle("救援时写的 \(ix.tools.count) 个脚本，给会用终端的人")
        } else {
            Page(key: "none", title: "打不开工具箱", text: state.problem ?? "") { EmptyView() } under: { EmptyView() } foot: { EmptyView() }
        }
    }

    private func line(_ name: String, _ icon: String, _ n: Int) -> some View {
        SideLine { SideLabel(title: name, icon: icon) }.badge(n).accessibilityLabel("\(name)，\(n) 个工具")
    }

    private func page(_ ix: ToolboxIndex) -> some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                if state.group == nil && state.query.isEmpty { setup }
                ForEach(ix.groups.filter { state.group == nil || state.group == $0.id }) { g in
                    let list = state.tools(in: g)
                    if !list.isEmpty {
                        VStack(alignment: .leading, spacing: 10) {
                            VStack(alignment: .leading, spacing: 3) {
                                Text(g.title).font(.system(size: 17, weight: .bold)).foregroundStyle(DG.ink).accessibilityAddTraits(.isHeader)
                                Text(g.note).font(.system(size: 12)).foregroundStyle(DG.ink2).fixedSize(horizontal: false, vertical: true)
                            }
                            ListBox { ForEach(Array(list.enumerated()), id: \.element.id) { i, t in ToolRow(state: state, tool: t, ix: ix, isFirst: i == 0) } }
                        }
                    }
                }
                if ix.groups.filter({ state.group == nil || state.group == $0.id }).allSatisfy({ state.tools(in: $0).isEmpty }) {
                    Text("没有找到“\(state.query)”。" + (state.group == nil ? "" : "在“全部”里再找找。")).font(.system(size: 13)).foregroundStyle(DG.ink2)
                }
                if let r = state.root { Button("在访达中打开工具箱") { revealInFinder(r.appendingPathComponent("工具索引.md").path) }.buttonStyle(.small) }
            }
            .padding(EdgeInsets(top: 22, leading: 28, bottom: 26, trailing: 28))
            .frame(maxWidth: 900, alignment: .leading)
            .frame(maxWidth: .infinity)
        }
        .background(DG.win.ignoresSafeArea())
    }

    /// Which disk is which, in three lines to paste, before anything else.
    private var setup: some View {
        VStack(alignment: .leading, spacing: 10) {
            VStack(alignment: .leading, spacing: 3) {
                Text("先说清：哪块是坏盘，拷到哪").font(.system(size: 17, weight: .bold)).foregroundStyle(DG.ink).accessibilityAddTraits(.isHeader)
                Text("在终端里改成自己的盘名，贴一次。").font(.system(size: 12)).foregroundStyle(DG.ink2)
            }
            HStack(alignment: .top, spacing: 12) {
                CodeBox(ToolboxState.setup)
                Button(state.copied == "setup" ? "已拷贝" : "拷贝这三行") { state.copy(ToolboxState.setup, mark: "setup") }.buttonStyle(.small)
            }
            Facts([Fact(icon: "lock", text: "坏盘只读，从不往上写"), Fact(icon: "arrow.uturn.backward", text: "会动文件的先预演，加 --apply 才动"),
                   Fact(icon: "key", text: "直接读盘的要开机密码"), Fact(icon: "externaldrive.badge.xmark", text: "也不往大于 16 TiB 的 exFAT 盘写")])
        }
    }
}

/// Lines for the Terminal.
private struct CodeBox: View {
    let text: String
    init(_ t: String) { text = t }

    var body: some View {
        Text(text).font(.system(size: 12, design: .monospaced)).foregroundStyle(DG.ink).textSelection(.enabled)
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: 10, style: .continuous).fill(DG.wash))
    }
}

/// One tool: what it does, and how safe it is; a click shows how to run it.
private struct ToolRow: View {
    @ObservedObject var state: ToolboxState
    let tool: ToolboxIndex.Tool
    let ix: ToolboxIndex
    let isFirst: Bool
    @State private var showsDoc = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    private var isOpen: Bool { state.open.contains(tool.file) }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            if !isFirst { RowLine() }
            Button { withAnimation(reduceMotion ? nil : .easeOut(duration: 0.16)) { state.toggle(tool) } } label: { line }
                .buttonStyle(.plain)
                .modifier(HoverWash())
                .accessibilityValue(isOpen ? "已展开" : "已折叠")
            if isOpen { details.padding(EdgeInsets(top: 2, leading: 45, bottom: 14, trailing: 14)).transition(.opacity) }
        }
    }

    private var line: some View {
        HStack(alignment: .top, spacing: 11) {
            Image(systemName: tool.safetyIcon).font(.system(size: 15, weight: .medium)).foregroundStyle(tool.safetyTone.icon).frame(width: 20).padding(.top, 1).accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 4) {
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    Text(tool.title).font(.system(size: 13, weight: .semibold)).foregroundStyle(DG.ink)
                    Text(tool.file).font(.system(size: 11, design: .monospaced)).foregroundStyle(DG.ink2).lineLimit(1)
                }
                Text(tool.what).font(.system(size: 12)).foregroundStyle(DG.ink2).fixedSize(horizontal: false, vertical: true)
                FlowLayout(spacing: 12) {
                    mark(tool.safetyIcon, ix.safety[tool.safety] ?? tool.safety, tool.safetyTone)
                    ForEach(tool.needs, id: \.self) { n in mark(Self.icon(n), ix.needs[n] ?? n, n == "raw" ? .caution : .neutral) }
                }
            }
            Spacer(minLength: 8)
            Image(systemName: "chevron.right").font(.system(size: 11, weight: .semibold)).foregroundStyle(DG.ink2).rotationEffect(.degrees(isOpen ? 90 : 0)).padding(.top, 4).accessibilityHidden(true)
        }
        .padding(.horizontal, 14).padding(.vertical, 10)
        .contentShape(Rectangle())
    }

    private static func icon(_ need: String) -> String {
        switch need {
        case "raw": return "key"
        case "ffmpeg", "untrunc": return "film"
        case "exiftool": return "photo"
        default: return "hammer"
        }
    }

    private func mark(_ icon: String, _ text: String, _ tone: Tone) -> some View {
        HStack(spacing: 4) {
            Image(systemName: icon).font(.system(size: 10, weight: .semibold)).accessibilityHidden(true)
            Text(text).font(.system(size: 11, weight: .medium))
        }
        .foregroundStyle(tone == .neutral ? DG.ink2 : tone.text)
        .fixedSize()
    }

    private var details: some View {
        VStack(alignment: .leading, spacing: 10) {
            if !tool.usage.isEmpty { CodeBox(tool.usage.joined(separator: "\n")) }
            HStack(spacing: 12) {
                if !tool.doc.isEmpty { Button(showsDoc ? "收起英文说明" : "英文说明") { withAnimation(reduceMotion ? nil : .easeOut(duration: 0.16)) { showsDoc.toggle() } }.buttonStyle(.small) }
                Spacer(minLength: 0)
                if state.exists(tool) {
                    Button("在访达中显示") { if let p = state.path(tool) { revealInFinder(p) } }.buttonStyle(.small)
                    Button(state.copied == tool.file ? "已拷贝" : "拷贝运行命令") { state.copy(state.command(tool), mark: tool.file) }.buttonStyle(.small)
                } else { mark("questionmark.circle", "这个版本里没有这个文件", .caution) }
            }
            if showsDoc {
                Text(tool.doc).font(.system(size: 11, design: .monospaced)).foregroundStyle(DG.ink2).textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading).transition(.opacity)
            }
        }
    }
}
