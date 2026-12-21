import SwiftUI
import AppKit
import ExFATCore

// exFAT 硬盘医生 - finds exFAT disks larger than 16 TiB that macOS' exFAT driver mishandles, checks them
// read-only, copies the data off with checksums, and reads out the files the Mac cannot see.
// The app never writes to the disk it is checking.

@main
struct ExFATDoctorApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var delegate
    @StateObject private var model = AppModel.shared

    var body: some Scene {
        Window("exFAT 硬盘医生", id: "main") {
            ContentView().environmentObject(model).frame(minWidth: 860, minHeight: 520).modifier(DevHarness.Front())
        }
        .defaultSize(width: 980, height: 650)
        .commands { Menus(model: model) }
        // what is not needed every day has its own window
        Window("自检", id: "selftest") { SelfTestView(state: model.selfTest).frame(minWidth: 620, minHeight: 480).modifier(DevHarness.Front()) }.defaultSize(width: 720, height: 560).commandsRemoved()
        Window("专家工具箱", id: "toolbox") { ToolboxView(state: model.toolbox).frame(minWidth: 820, minHeight: 520).modifier(DevHarness.Front()) }.defaultSize(width: 1040, height: 680).commandsRemoved()
        Window("使用说明", id: "guide") { GuideView().frame(minWidth: 560, minHeight: 420) }.defaultSize(width: 860, height: 720).commandsRemoved()
    }
}

private struct Menus: Commands {
    @ObservedObject var model: AppModel
    @Environment(\.openWindow) private var openWindow

    var body: some Commands {
        CommandGroup(replacing: .newItem) {}
        CommandGroup(after: .toolbar) { Button("刷新硬盘列表") { model.refresh() }.keyboardShortcut("r") }
        CommandMenu("工具") {
            Button("修视频") { go(.videoRepair) }
            Button("检查文件") { go(.mediaCheck) }
            Divider()
            Button("自检") { openWindow(id: "selftest") }
            Button("专家工具箱…") { openWindow(id: "toolbox") }
        }
        SidebarCommands()
        CommandGroup(replacing: .help) {
            Button("使用说明") { openWindow(id: "guide") }.keyboardShortcut("?")
            if let u = VideoTools.openSourceFolder { Button("开源组件的许可证") { NSWorkspace.shared.open(u) } }
        }
    }

    private func go(_ i: SidebarItem) {
        model.selection = i
        openWindow(id: "main")
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ n: Notification) {
        NSWindow.allowsAutomaticWindowTabbing = false
        Bell.look()
        if DevHarness.active { DevHarness.run() } else {
            NSApp.setActivationPolicy(.regular)
            NSApp.activate(ignoringOtherApps: true)
        }
    }

    /// A copy goes on when the window is closed; a click on the icon in the Dock brings it back.
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { !DevHarness.active && AppModel.shared.runningJobNames().isEmpty }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        let busy = AppModel.shared.runningJobNames()
        guard !busy.isEmpty else { return .terminateNow }
        if DevHarness.active { AppModel.shared.stopAll(); return .terminateNow }
        let a = NSAlert()
        a.messageText = "还在" + busy.joined(separator: "、")
        var info = "退出会停下来。"
        if AppModel.shared.diskJobsRunning { info += "拷好的都留着，下次打开接着做。" }
        if AppModel.shared.video.repairJob?.isActive == true { info += "正在修的视频会停下，没写完的放进废纸篓，原视频不受影响。" }
        a.informativeText = info
        a.addButton(withTitle: "继续做")
        a.addButton(withTitle: "停下并退出")
        if a.runModal() == .alertFirstButtonReturn { return .terminateCancel }
        AppModel.shared.stopAll()
        return .terminateNow
    }
}
