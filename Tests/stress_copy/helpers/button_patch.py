# Puts every row of buttons of the app into ButtonRow (Design.swift): main button last on the trailing side, all
# buttons of a row the same height, 12 apart, rows trailing-aligned; fold toggles on the leading side.
# Usage: python3 -I button_patch.py SOURCES_DIR   - writes nothing unless every replacement matches as expected.
import sys, pathlib

D = pathlib.Path(sys.argv[1])
P = []   # (file, old, new, count)

def r(f, old, new, n=1):
    P.append((f, old, new, n))

# ---------------- Design.swift
r("Design.swift", r'''        HStack(spacing: 12) {
            leading.layoutPriority(0.5)
            Spacer(minLength: 0)
            TrailingFlow(spacing: 12) { buttons }''', r'''        HStack(spacing: 0) {
            leading.layoutPriority(0.5)
            Spacer(minLength: 12)
            TrailingFlow(spacing: 12) { buttons }''')
r("Design.swift", r'''    @Binding var open: Bool
    @State private var hover = false

    var body: some View {
        Button {
            withAnimation(open ? Motion.shut : Motion.open) { open.toggle() }
        } label: {
            HStack(spacing: 5) {
                Text(title).font(DGFont.chip)
                Image(systemName: "chevron.down").font(.system(size: 9.5, weight: .bold))
                    .rotationEffect(.degrees(open ? 180 : 0))
            }
''', r'''    @Binding var open: Bool
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var hover = false

    var body: some View {
        Button {
            withAnimation(reduceMotion ? Motion.color : (open ? Motion.shut : Motion.open)) { open.toggle() }
        } label: {
            HStack(spacing: 5) {
                Text(title).font(DGFont.chip)
                Image(systemName: "chevron.down").font(.system(size: 9.5, weight: .bold))
                    .rotationEffect(.degrees(open ? 180 : 0))
            }
            .fixedSize(horizontal: true, vertical: false)    // next to a row of buttons it keeps its words on one line
''')

# ---------------- Views.swift (the disk pages)
r("Views.swift", r'''                CheckRunning(phase: job.phase, fraction: job.fraction, detail: job.detail, startedAt: job.startedAt)
                Button("停止体检") { job.stop() }.buttonStyle(.quiet)
''', r'''                CheckRunning(phase: job.phase, fraction: job.fraction, detail: job.detail, startedAt: job.startedAt)
                ButtonRow { Button("停止体检") { job.stop() }.buttonStyle(.quiet) }
''')
r("Views.swift", r'''                    Button("开始体检", action: startCheck).buttonStyle(.ink)
''', r'''                    ButtonRow(main: true) { Button("开始体检", action: startCheck).buttonStyle(.ink) }
''')
r("Views.swift", r'''                Button("选择目标文件夹并开始…") {
                    state.step = 2
                    showCopySetup = true
                }
                .buttonStyle(.ink)
''', r'''                ButtonRow(main: true) {
                    Button("选择目标文件夹并开始…") {
                        state.step = 2
                        showCopySetup = true
                    }
                    .buttonStyle(.ink)
                }
''')
r("Views.swift", r'''                    Button("选择目标文件夹并开始…") {
                        state.step = 3
                        showExtractSetup = true
                    }
                    .buttonStyle(.ink)
''', r'''                    ButtonRow(main: true) {
                        Button("选择目标文件夹并开始…") {
                            state.step = 3
                            showExtractSetup = true
                        }
                        .buttonStyle(.ink)
                    }
''')
r("Views.swift", r'''                HintChip(icon: "stethoscope", text: "体检后才知道要不要做")
                Button("去体检") { state.step = 1 }.buttonStyle(.quiet)
''', r'''                ButtonRow(leading: { HintChip(icon: "stethoscope", text: "体检后才知道要不要做") }) {
                    Button("去体检") { state.step = 1 }.buttonStyle(.quiet)
                }
''')
r("Views.swift", r'''                Button("打开“磁盘工具”") {
                    NSWorkspace.shared.open(URL(fileURLWithPath: "/System/Applications/Utilities/Disk Utility.app"))
                }
                .buttonStyle(.quiet)
''', r'''                ButtonRow {
                    Button("打开“磁盘工具”") {
                        NSWorkspace.shared.open(URL(fileURLWithPath: "/System/Applications/Utilities/Disk Utility.app"))
                    }
                    .buttonStyle(.quiet)
                }
''')

# ---------------- JobViews.swift (copy and read-out: setup sheets, progress, results)
r("JobViews.swift", r'''            HStack(spacing: 12) {
                Button("选择目标文件夹…") { pick() }.buttonStyle(.quiet)
                if let f = folder {
                    Text(f.path).font(DGFont.mono).foregroundStyle(DG.secondary).lineLimit(2).truncationMode(.middle).textSelection(.enabled)
                }
            }
''', r'''            // the folder chosen on the leading side, its button at the trailing end
            ButtonRow(leading: {
                if let f = folder {
                    Text(f.path).font(DGFont.mono).foregroundStyle(DG.secondary).lineLimit(2).truncationMode(.middle).textSelection(.enabled)
                }
            }) {
                Button("选择目标文件夹…") { pick() }.buttonStyle(.quiet)
            }
''', 2)
r("JobViews.swift", r'''            HStack(spacing: 8) {
                Spacer()
                Button("取消") { isPresented = false }.keyboardShortcut(.cancelAction)
                    .buttonStyle(QuietButtonStyle(large: true))
''', r'''            ButtonRow(main: true) {
                Button("取消") { isPresented = false }.keyboardShortcut(.cancelAction)
                    .buttonStyle(.quiet)
''', 2)
r("JobViews.swift", r'''                Button("停止") { job.stop() }.disabled(job.state == .stopping).buttonStyle(.quiet)
''', r'''                ButtonRow { Button("停止") { job.stop() }.disabled(job.state == .stopping).buttonStyle(.quiet) }
''', 2)
r("JobViews.swift", r'''                Button("停止") { job.stop() }.buttonStyle(.quiet)
''', r'''                ButtonRow { Button("停止") { job.stop() }.buttonStyle(.quiet) }
''', 2)
r("JobViews.swift", r'''            HStack(spacing: 8) {
                if !job.isActive && job.state != .finished(0) {
                    Button("接着拷") { state.startCopy(to: URL(fileURLWithPath: job.destination).deletingLastPathComponent(), mode: job.mode == .pause ? .auto : job.mode) }
                }
                // the record folder ("…_拷贝记录") sits next to the copy, so Finder shows both
                Button("在访达中显示拷贝") { revealInFinder(job.destination) }
                if !job.isActive && problemCount > 0 { Button("查看问题清单") { problems = job.problems() } }
            }
''', r'''            // the button most likely wanted last: carry on after a stop, else the list of problems
            ButtonRow {
                // the record folder ("…_拷贝记录") sits next to the copy, so Finder shows both
                Button("在访达中显示拷贝") { revealInFinder(job.destination) }
                if !job.isActive && problemCount > 0 { Button("查看问题清单") { problems = job.problems() } }
                if !job.isActive && job.state != .finished(0) {
                    Button("接着拷") { state.startCopy(to: URL(fileURLWithPath: job.destination).deletingLastPathComponent(), mode: job.mode == .pause ? .auto : job.mode) }
                }
            }
''')
r("JobViews.swift", r'''            HStack { Spacer(); Button("关闭", action: close).keyboardShortcut(.defaultAction).buttonStyle(.ink) }
''', r'''            ButtonRow(main: true) { Button("关闭", action: close).keyboardShortcut(.defaultAction).buttonStyle(.ink) }
''')
r("JobViews.swift", r'''            HStack(spacing: 8) {
                if !job.isActive && !(job.state == .finished && job.stats.failed == 0 && (job.verifyCode ?? 1) == 0) {
                    Button("再读一次（跳过已读出的）") { state.startExtract(to: URL(fileURLWithPath: job.destination).deletingLastPathComponent()) }
                }
                // the record folder sits next to what was read out, so Finder shows both
                Button("在访达中显示") { revealInFinder(job.destination) }
            }
''', r'''            // the button most likely wanted last: read again what is still missing
            ButtonRow {
                // the record folder sits next to what was read out, so Finder shows both
                Button("在访达中显示") { revealInFinder(job.destination) }
                if !job.isActive && !(job.state == .finished && job.stats.failed == 0 && (job.verifyCode ?? 1) == 0) {
                    Button("再读一次（跳过已读出的）") { state.startExtract(to: URL(fileURLWithPath: job.destination).deletingLastPathComponent()) }
                }
            }
''')

# ---------------- ReportViews.swift (the check report)
r("ReportViews.swift", r'''            HStack(spacing: 8) {
                Button {
                    withAnimation(reduceMotion ? Motion.color : (showAll ? Motion.shut : Motion.open)) { showAll.toggle() }
                } label: {
                    HStack(spacing: 6) {
                        Text("完整报告")
                        Image(systemName: "chevron.down").font(.system(size: 9.5, weight: .bold))
                            .rotationEffect(.degrees(showAll ? 180 : 0))
                    }
                }
                .accessibilityValue(showAll ? "已展开" : "已折叠")
                if let u = url {
                    Button("导出报告…") { export(u) }
                }
                if let recheck {
                    Button("重新体检", action: recheck)
                }
                if found.more > 0 && !showAll {
                    Text("另有 \(found.more) 项在完整报告里").font(DGFont.small).foregroundStyle(DG.muted)
                        .transition(.opacity)
                }
            }
            .buttonStyle(.quiet)
''', r'''            // the fold toggle on the leading side (Apple HIG disclosure button), the buttons at the trailing end
            ButtonRow {
                HStack(spacing: 12) {
                    MoreToggle(title: "完整报告", open: $showAll)
                    if found.more > 0 && !showAll {
                        Text("另有 \(found.more) 项在完整报告里").font(DGFont.small).foregroundStyle(DG.muted)
                            .transition(.opacity)
                    }
                }
            } buttons: {
                if let recheck {
                    Button("重新体检", action: recheck)
                }
                if let u = url {
                    Button("导出报告…") { export(u) }
                }
            }
            .buttonStyle(.quiet)
''')
r("ReportViews.swift", r'''                Button("在访达中显示报告") { revealInFinder(u.deletingPathExtension().appendingPathExtension("md").path) }
                    .buttonStyle(.quiet)
                    .padding(.top, 4)
''', r'''                ButtonRow {
                    Button("在访达中显示报告") { revealInFinder(u.deletingPathExtension().appendingPathExtension("md").path) }
                        .buttonStyle(.quiet)
                }
                .padding(.top, 4)
''')

# ---------------- VideoRepairView.swift
r("VideoRepairView.swift", r'''            if let b = state.broken {
                Button("播放时花屏或卡住？检查它") {
                    state.step = 0
                    state.startCheck(b)
                }
                .buttonStyle(.quiet)
            }
''', r'''            if let b = state.broken {
                ButtonRow {
                    Button("播放时花屏或卡住？检查它") {
                        state.step = 0
                        state.startCheck(b)
                    }
                    .buttonStyle(.quiet)
                }
            }
''')
r("VideoRepairView.swift", r'''                HStack(spacing: 10) {
                    Button(state.destination == nil ? "选择存放的文件夹…" : "换一个文件夹…") { state.chooseDestination() }
                        .buttonStyle(.quiet)
                    if let d = state.destination {
                        FileChip(name: d.lastPathComponent, icon: "folder").help(d.path)
                    }
                }
''', r'''                // the folder chosen on the leading side, its button at the trailing end
                ButtonRow(leading: {
                    if let d = state.destination {
                        FileChip(name: d.lastPathComponent, icon: "folder").help(d.path)
                    }
                }) {
                    Button(state.destination == nil ? "选择存放的文件夹…" : "换一个文件夹…") { state.chooseDestination() }
                        .buttonStyle(.quiet)
                }
''')
r("VideoRepairView.swift", r'''                Button("开始修复") {
                    state.step = 3
                    state.startRepair()
                }
                .buttonStyle(.ink)
                .disabled(!state.canStart)
''', r'''                ButtonRow(main: true) {
                    Button("开始修复") {
                        state.step = 3
                        state.startRepair()
                    }
                    .buttonStyle(.ink)
                    .disabled(!state.canStart)
                }
''')
r("VideoRepairView.swift", r'''                Button("选择视频并检查…") { state.chooseAndCheck() }.buttonStyle(.ink)
''', r'''                ButtonRow(main: true) { Button("选择视频并检查…") { state.chooseAndCheck() }.buttonStyle(.ink) }
''')
r("VideoRepairView.swift", r'''        HStack(spacing: 12) {
            Text("修复和检查用的是开源程序 untrunc（GPL-2.0）和 FFmpeg（LGPL-2.1）。")
                .font(DGFont.small).foregroundStyle(DG.muted)
            if let f = VideoTools.openSourceFolder, FileManager.default.fileExists(atPath: f.path) {
                Button("许可和源代码") { NSWorkspace.shared.open(f) }.buttonStyle(.quiet)
            }
        }
''', r'''        ButtonRow(leading: {
            Text("修复和检查用的是开源程序 untrunc（GPL-2.0）和 FFmpeg（LGPL-2.1）。")
                .font(DGFont.small).foregroundStyle(DG.muted)
        }) {
            if let f = VideoTools.openSourceFolder, FileManager.default.fileExists(atPath: f.path) {
                Button("许可和源代码") { NSWorkspace.shared.open(f) }.buttonStyle(.quiet)
            }
        }
''')
r("VideoRepairView.swift", r'''/// A button that picks a file, and the file's path.  The button is the card's main one (ink) until a file is chosen.
''', r'''/// The file chosen on the leading side, and at the trailing end the button that picks it – the card's main one (ink)
/// until a file is chosen.
''')
r("VideoRepairView.swift", r'''        HStack(spacing: 12) {
            Group {
                if primary {
                    Button(button, action: action).buttonStyle(.ink)
                } else {
                    Button(button, action: action).buttonStyle(.quiet)
                }
            }
            .disabled(disabled)
            if let u = url {
                FileChip(name: u.lastPathComponent).help(u.path)
            }
        }
''', r'''        ButtonRow(main: primary, leading: {
            if let u = url {
                FileChip(name: u.lastPathComponent).help(u.path)
            }
        }) {
            Group {
                if primary {
                    Button(button, action: action).buttonStyle(.ink)
                } else {
                    Button(button, action: action).buttonStyle(.quiet)
                }
            }
            .disabled(disabled)
        }
''')
r("VideoRepairView.swift", r'''                Button("停止") { job.stop() }.buttonStyle(.quiet)
''', r'''                ButtonRow { Button("停止") { job.stop() }.buttonStyle(.quiet) }
''')
r("VideoRepairView.swift", r'''                Button("停止") { job.stop() }.disabled(job.state == .stopping).buttonStyle(.quiet)
''', r'''                ButtonRow { Button("停止") { job.stop() }.disabled(job.state == .stopping).buttonStyle(.quiet) }
''')
r("VideoRepairView.swift", r'''            if !job.isActive {
                HStack(spacing: 8) {
                    if job.outputExists {
                        Button("用默认程序打开") { NSWorkspace.shared.open(job.output) }
                        Button("在访达中显示") { revealInFinder(job.output.path) }
                    }
                    Button("再修一个") {
                        state.clearRepair()
                        state.step = 1
                    }
                    if job.outcome?.kind != .good {
                        Button("换个参照视频再试") {
                            state.retryWithOtherReference()
                            state.step = 2
                        }
                    }
                }
                .buttonStyle(.quiet)
                MoreToggle(title: "技术细节", open: $details)
                if details { LogBox(lines: job.log + (job.done?.messages ?? [])).transition(.opacity) }
            }
''', r'''            if !job.isActive {
                // the fold toggle on the leading side; the button most likely wanted last: open the repaired video, or,
                // when it did not come out right, try another reference video
                ButtonRow {
                    MoreToggle(title: "技术细节", open: $details)
                } buttons: {
                    Button("再修一个") {
                        state.clearRepair()
                        state.step = 1
                    }
                    if job.outputExists {
                        Button("在访达中显示") { revealInFinder(job.output.path) }
                        Button("用默认程序打开") { NSWorkspace.shared.open(job.output) }
                    }
                    if job.outcome?.kind != .good {
                        Button("换个参照视频再试") {
                            state.retryWithOtherReference()
                            state.step = 2
                        }
                    }
                }
                .buttonStyle(.quiet)
                if details { LogBox(lines: job.log + (job.done?.messages ?? [])).transition(.opacity) }
            }
''')
r("VideoRepairView.swift", r'''            if !job.isActive {
                HStack(spacing: 8) {
                    Button("检查另一个视频…") { state.chooseAndCheck() }
                    if job.verdict?.kind == .noIndex && state.repairJob?.isActive != true {
                        Button("修这个视频") {
                            state.setBroken(job.file)
                            state.step = 1
                        }
                    }
                    Button("在访达中显示") { revealInFinder(job.file.path) }
                }
                .buttonStyle(.quiet)
                if !(job.done?.messages.isEmpty ?? true) {
                    MoreToggle(title: "技术细节", open: $details)
                    if details { LogBox(lines: job.done?.messages ?? []).transition(.opacity) }
                }
''', r'''            if !job.isActive {
                let hasLog = !(job.done?.messages.isEmpty ?? true)
                // the fold toggle on the leading side; the button most likely wanted last: repair a video whose index
                // is lost, else check another one
                ButtonRow {
                    if hasLog { MoreToggle(title: "技术细节", open: $details) }
                } buttons: {
                    Button("在访达中显示") { revealInFinder(job.file.path) }
                    Button("检查另一个视频…") { state.chooseAndCheck() }
                    if job.verdict?.kind == .noIndex && state.repairJob?.isActive != true {
                        Button("修这个视频") {
                            state.setBroken(job.file)
                            state.step = 1
                        }
                    }
                }
                .buttonStyle(.quiet)
                if hasLog && details { LogBox(lines: job.done?.messages ?? []).transition(.opacity) }
''')

# ---------------- MediaCheckPage.swift
r("MediaCheckPage.swift", r'''            Group {
                if state.folders.isEmpty {
                    Button("添加文件夹…") { state.addFolder() }.buttonStyle(.ink)
                } else {
                    Button("再添加一个…") { state.addFolder() }.buttonStyle(.quiet)
                }
            }
            .disabled(state.job?.isActive == true)
''', r'''            ButtonRow(main: state.folders.isEmpty) {
                Group {
                    if state.folders.isEmpty {
                        Button("添加文件夹…") { state.addFolder() }.buttonStyle(.ink)
                    } else {
                        Button("再添加一个…") { state.addFolder() }.buttonStyle(.quiet)
                    }
                }
                .disabled(state.job?.isActive == true)
            }
''')
r("MediaCheckPage.swift", r'''                Button(state.report == nil ? "开始检查" : "重新检查") { state.start() }
                    .buttonStyle(.ink)
                    .disabled(state.folders.isEmpty)
''', r'''                ButtonRow(main: true) {
                    Button(state.report == nil ? "开始检查" : "重新检查") { state.start() }
                        .buttonStyle(.ink)
                        .disabled(state.folders.isEmpty)
                }
''')
r("MediaCheckPage.swift", r'''                    HStack(spacing: 10) {
                        HintChip(icon: "film", text: "被截断的视频可以试着修")
                        Button("去“修截断的视频”") { model.selection = .videoRepair }.buttonStyle(.quiet)
                    }
''', r'''                    ButtonRow(leading: { HintChip(icon: "film", text: "被截断的视频可以试着修") }) {
                        Button("去“修截断的视频”") { model.selection = .videoRepair }.buttonStyle(.quiet)
                    }
''')
r("MediaCheckPage.swift", r'''                HStack(spacing: 10) {
                    Button("打开表格") { NSWorkspace.shared.open(files.csv) }.buttonStyle(.quiet)
                    Button("在访达中显示报告") { revealInFinder(files.md.path) }.buttonStyle(.quiet)
                }
''', r'''                // the button most likely wanted last: the table of every file
                ButtonRow {
                    Button("在访达中显示报告") { revealInFinder(files.md.path) }.buttonStyle(.quiet)
                    Button("打开表格") { NSWorkspace.shared.open(files.csv) }.buttonStyle(.quiet)
                }
''')
for f in ("MediaCheckPage.swift", "SelfTestPage.swift"):
    r(f, r'''            Button("停止") { job.stop() }.buttonStyle(.quiet).disabled(job.state != .running)
''', r'''            ButtonRow { Button("停止") { job.stop() }.buttonStyle(.quiet).disabled(job.state != .running) }
''')

# ---------------- SelfTestPage.swift
r("SelfTestPage.swift", r'''                HStack(spacing: 10) {
                    Button(shown.isEmpty ? "开始自检" : "再自检一次") { state.start() }.buttonStyle(.ink)
                    if let w = state.job?.work ?? state.last.map({ URL(fileURLWithPath: $0.work) }), FileManager.default.fileExists(atPath: w.path) {
                        Button("在访达中显示测试用的文件") { revealInFinder(w.path) }.buttonStyle(.quiet)
                    }
                }
''', r'''                ButtonRow(main: true) {
                    if let w = state.job?.work ?? state.last.map({ URL(fileURLWithPath: $0.work) }), FileManager.default.fileExists(atPath: w.path) {
                        Button("在访达中显示测试用的文件") { revealInFinder(w.path) }.buttonStyle(.quiet)
                    }
                    Button(shown.isEmpty ? "开始自检" : "再自检一次") { state.start() }.buttonStyle(.ink)
                }
''')

# ---------------- ToolboxPage.swift
r("ToolboxPage.swift", r'''            HStack(alignment: .top, spacing: 12) {
                Text(ToolboxState.setup)
                    .font(DGFont.mono).foregroundStyle(DG.ink).textSelection(.enabled)
                    .padding(12)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(RoundedRectangle(cornerRadius: 12, style: .continuous).fill(DG.surface))
                Button(state.copied == "setup" ? "已拷贝" : "拷贝这三行") { state.copy(ToolboxState.setup, mark: "setup") }
                    .buttonStyle(.quiet)
            }
''', r'''            Text(ToolboxState.setup)
                .font(DGFont.mono).foregroundStyle(DG.ink).textSelection(.enabled)
                .padding(12)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(RoundedRectangle(cornerRadius: 12, style: .continuous).fill(DG.surface))
            // its button right under it, at the trailing end, as in each tool's row
            ButtonRow {
                Button(state.copied == "setup" ? "已拷贝" : "拷贝这三行") { state.copy(ToolboxState.setup, mark: "setup") }
                    .buttonStyle(.quiet)
            }
''')
r("ToolboxPage.swift", r'''                ForEach(Array(ix.groups.enumerated()), id: \.element.id) { i, g in
                    HStack(spacing: 6) {
                        if i > 0 && g.id != "test" {
                            Image(systemName: "chevron.right").font(.system(size: 9, weight: .bold)).foregroundStyle(DG.faint)
                        }
                        GroupTile(icon: g.icon, name: g.short, count: ix.tools.filter { $0.group == g.id }.count,
                                  selected: state.group == g.id) {
                            state.group = state.group == g.id ? nil : g.id
                        }
                    }
                }
''', r'''                ForEach(Array(ix.groups.enumerated()), id: \.element.id) { i, g in
                    // the arrow to the next group goes with this one, so a wrapped line never starts with an arrow
                    HStack(spacing: 6) {
                        GroupTile(icon: g.icon, name: g.short, count: ix.tools.filter { $0.group == g.id }.count,
                                  selected: state.group == g.id) {
                            state.group = state.group == g.id ? nil : g.id
                        }
                        if i + 1 < ix.groups.count && ix.groups[i + 1].id != "test" {
                            Image(systemName: "chevron.right").font(.system(size: 9, weight: .bold)).foregroundStyle(DG.faint)
                        }
                    }
                }
''')
r("ToolboxPage.swift", r'''    var footer: some View {
        HStack(spacing: 10) {
''', r'''    var footer: some View {
        ButtonRow {
''')
r("ToolboxPage.swift", r'''            HStack(spacing: 7) {
                Image(systemName: icon).font(.system(size: 12, weight: .semibold))
                    .foregroundStyle(selected ? Color.white.opacity(0.8) : DG.secondary)
                Text(name).font(DGFont.chip).foregroundStyle(selected ? Color.white : DG.chipText)
                Text("\(count)").font(DGFont.caption).monospacedDigit()
                    .foregroundStyle(selected ? Color.white.opacity(0.6) : DG.muted)
            }
            .padding(.horizontal, 12)
            .frame(height: 32)
            .background(Capsule(style: .continuous).fill(selected ? DG.ink : (hover ? DG.pressed : DG.surface)))
            .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        .onHover { hover = $0 }
        .animation(Motion.color, value: selected)
''', r'''            // a filter chip (spec §2.1): 28 high, 12 at the sides, 6 between icon and words; the words turn ink under
            // the pointer; picked: ink with white words and the E1 shadow
            HStack(spacing: 6) {
                Image(systemName: icon).font(.system(size: 12, weight: .semibold))
                    .foregroundStyle(selected ? Color.white.opacity(0.8) : DG.secondary)
                Text(name).font(DGFont.chip).foregroundStyle(selected ? Color.white : (hover ? DG.ink : DG.chipText))
                Text("\(count)").font(DGFont.caption).monospacedDigit()
                    .foregroundStyle(selected ? Color.white.opacity(0.6) : DG.muted)
            }
            .padding(.horizontal, 12)
            .frame(height: 28)
            .background(Capsule(style: .continuous).fill(selected ? DG.ink : DG.surface))
            .shadow(color: .black.opacity(selected ? 0.05 : 0), radius: 1, x: 0, y: 1)
            .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        .onHover { hover = $0 }
        .animation(Motion.color, value: selected)
        .animation(Motion.color, value: hover)
''')
r("ToolboxPage.swift", r'''private struct ToolRow: View {
    @ObservedObject var state: ToolboxState
    let tool: ToolboxIndex.Tool
    let ix: ToolboxIndex
''', r'''private struct ToolRow: View {
    @ObservedObject var state: ToolboxState
    let tool: ToolboxIndex.Tool
    let ix: ToolboxIndex
    @State private var showDoc = false
''')
r("ToolboxPage.swift", r'''            HStack(spacing: 8) {
                if state.exists(tool) {
                    Button(state.copied == tool.file ? "已拷贝" : "拷贝运行命令") { state.copy(state.command(tool), mark: tool.file) }
                        .buttonStyle(.quiet)
                    Button("在访达中显示") { if let p = state.path(tool) { revealInFinder(p) } }.buttonStyle(.quiet)
                } else {
                    Badge("这个版本里没有这个文件", icon: "questionmark", tone: .caution)
                }
            }
            if !tool.doc.isEmpty {
                DisclosureGroup("原文说明（英文）") {
                    Text(tool.doc).font(.system(size: 11, design: .monospaced)).foregroundStyle(DG.secondary)
                        .textSelection(.enabled)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(.top, 6)
                }
                .font(DGFont.chip)
                .foregroundStyle(DG.chipText)
            }
''', r'''            // the fold toggle on the leading side (Apple HIG disclosure button); the buttons at the trailing end, the
            // one most likely wanted last
            ButtonRow {
                HStack(spacing: 12) {
                    if !tool.doc.isEmpty { MoreToggle(title: "原文说明（英文）", open: $showDoc) }
                    if !state.exists(tool) { Badge("这个版本里没有这个文件", icon: "questionmark", tone: .caution) }
                }
            } buttons: {
                if state.exists(tool) {
                    Button("在访达中显示") { if let p = state.path(tool) { revealInFinder(p) } }.buttonStyle(.quiet)
                    Button(state.copied == tool.file ? "已拷贝" : "拷贝运行命令") { state.copy(state.command(tool), mark: tool.file) }
                        .buttonStyle(.quiet)
                }
            }
            if showDoc && !tool.doc.isEmpty {
                Text(tool.doc).font(.system(size: 11, design: .monospaced)).foregroundStyle(DG.secondary)
                    .textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .transition(.opacity)
            }
''')

# ---------------- DevHarness.swift (the style boards)
r("DevHarness.swift", r'''            HStack(spacing: 8) {
                Button("开始体检") {}.buttonStyle(.ink)
                Button("开始拷贝") {}.buttonStyle(.ink).disabled(true)
                Button("停止") {}.buttonStyle(.quiet)
                Button("在访达中显示拷贝") {}.buttonStyle(.quiet)
            }
''', r'''            // rows of buttons as the pages have them: the main one last, every button of a row the same height
            ButtonRow(main: true) {
                Button("取消") {}.buttonStyle(.quiet)
                Button("开始拷贝") {}.buttonStyle(.ink)
            }
            ButtonRow(main: true) {
                Button("在访达中显示测试用的文件") {}.buttonStyle(.quiet)
                Button("开始体检") {}.buttonStyle(.ink).disabled(true)
            }
            ButtonRow {
                Button("在访达中显示拷贝") {}.buttonStyle(.quiet)
                Button("停止") {}.buttonStyle(.quiet)
            }
''')
r("DevHarness.swift", r'''                SpeedControl(mode: $mode, speedText: "182 MB/s")
                Button("停止") {}.buttonStyle(.quiet)
''', r'''                SpeedControl(mode: $mode, speedText: "182 MB/s")
                ButtonRow { Button("停止") {}.buttonStyle(.quiet) }
''')
r("DevHarness.swift", r'''                RepairRunning(phase: .finding, fraction: 0.42, paced: true, startedAt: Date().addingTimeInterval(-95))
                Button("停止") {}.buttonStyle(.quiet)
''', r'''                RepairRunning(phase: .finding, fraction: 0.42, paced: true, startedAt: Date().addingTimeInterval(-95))
                ButtonRow { Button("停止") {}.buttonStyle(.quiet) }
''')
r("DevHarness.swift", r'''                HStack(spacing: 8) {
                    Button("在访达中显示") {}
                    Button("用默认程序打开") {}
                    Button("再修一个") {}
                    Button("换个参照视频再试") {}
                    Button("技术细节") {}
                }
                .buttonStyle(.quiet)
''', r'''                ButtonRow {
                    MoreToggle(title: "技术细节", open: .constant(false))
                } buttons: {
                    Button("再修一个") {}
                    Button("在访达中显示") {}
                    Button("用默认程序打开") {}
                    Button("换个参照视频再试") {}
                }
                .buttonStyle(.quiet)
''')

# ---------------- apply: check everything first, then write
texts = {}
bad = []
for f, old, new, n in P:
    t = texts.setdefault(f, (D / f).read_text(encoding="utf-8"))
    c = t.count(old)
    if c != n:
        bad.append(f"{f}: expected {n}, found {c}: {old.strip().splitlines()[0][:70]}")
        continue
    texts[f] = t.replace(old, new)
if bad:
    print("NOTHING WRITTEN")
    print("\n".join(bad))
    sys.exit(1)
for f, t in texts.items():
    (D / f).write_text(t, encoding="utf-8")
print(f"{len(P)} replacements in {len(texts)} files: " + ", ".join(sorted(texts)))
