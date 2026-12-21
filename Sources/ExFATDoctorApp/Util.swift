import SwiftUI
import AppKit
import UniformTypeIdentifiers
import ExFATCore

enum AppPaths {
    static var support: URL {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        return make(base.appendingPathComponent("exFAT硬盘医生", isDirectory: true))
    }
    static var reports: URL { make(support.appendingPathComponent("体检报告", isDirectory: true)) }
    static var work: URL { make(support.appendingPathComponent("运行记录", isDirectory: true)) }
    static var kept: URL { make(support.appendingPathComponent("硬盘记录", isDirectory: true)) }

    /// The command-line tool that does the work; it sits next to the app's own executable.
    static var cli: String {
        if let u = Bundle.main.url(forAuxiliaryExecutable: "exfat-doctor") { return u.path }
        return Bundle.main.executableURL!.deletingLastPathComponent().appendingPathComponent("exfat-doctor").path
    }

    private static func make(_ u: URL) -> URL {
        try? FileManager.default.createDirectory(at: u, withIntermediateDirectories: true)
        return u
    }
}

func stamp() -> String {
    let f = DateFormatter()
    f.locale = Locale(identifier: "en_US_POSIX")
    f.dateFormat = "yyyyMMdd_HHmmss"
    return f.string(from: Date())
}

func safeFileName(_ s: String) -> String {
    let t = s.replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: ":", with: "_")
    return t.isEmpty ? "未命名" : t
}

func durationText(_ seconds: Double) -> String {
    let s = Int(max(0, seconds))
    if s < 60 { return "\(s) 秒" }
    if s < 3600 { return "\(s / 60) 分钟" }
    if s < 86400 { return "\(s / 3600) 小时 \((s % 3600) / 60) 分" }
    return "\(s / 86400) 天 \((s % 86400) / 3600) 小时"
}

func shellQuote(_ s: String) -> String { "'" + s.replacingOccurrences(of: "'", with: "'\\''") + "'" }

func appleScriptQuote(_ s: String) -> String {
    s.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: "\"", with: "\\\"")
}

/// Another copy of this app is open, and may be at work on the same disks.
var isOpenTwice: Bool { Bundle.main.bundleIdentifier.map { NSRunningApplication.runningApplications(withBundleIdentifier: $0).count > 1 } ?? false }

/// The name that is written on the disk mounted there.  Of two with the same name macOS shows the second one as “NAME 1” - everywhere, but not in
/// its “磁盘工具”.
func nameOnDisk(_ mount: String) -> String? {
    var want = attrlist()
    want.bitmapcount = u_short(ATTR_BIT_MAP_COUNT)
    want.volattr = attrgroup_t(ATTR_VOL_INFO) | attrgroup_t(ATTR_VOL_NAME)
    var b = [UInt8](repeating: 0, count: 1024)
    guard getattrlist(mount, &want, &b, b.count, 0) == 0 else { return nil }
    // how long it all is, then where the name begins (seen from there) and how long it is, with a zero at its end
    let (at, n) = b.withUnsafeBytes { (Int($0.load(fromByteOffset: 4, as: Int32.self)) + 4, Int($0.load(fromByteOffset: 8, as: UInt32.self))) }
    guard n > 1, at >= 12, at + n <= b.count else { return nil }
    return String(decoding: b[at ..< at + n].prefix { $0 != 0 }, as: UTF8.self)
}

/// Parts of one hard disk: erasing all of it takes the other one too.
func areOnOneDisk(_ a: MountedVolume, _ b: MountedVolume) -> Bool {
    func whole(_ node: String) -> Substring { node.prefix(5 + 4) + node.dropFirst(5 + 4).prefix { $0.isNumber } }      // "/dev/disk4s1"
    return whole(a.device) == whole(b.device) || onSamePhysicalDisk(a.device, b.device)
}

/// macOS does not let this app look into the folder.
func isRefused(_ folder: String) -> Bool {
    guard let d = opendir(folder) else { return errno == EPERM }
    closedir(d)
    return false
}

func revealInFinder(_ path: String) {
    NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)])
}

func chooseFolder(message: String, prompt: String = "选择") -> URL? {
    let p = NSOpenPanel()
    p.canChooseDirectories = true
    p.canChooseFiles = false
    p.canCreateDirectories = true
    p.allowsMultipleSelection = false
    p.message = message
    p.prompt = prompt
    p.directoryURL = URL(fileURLWithPath: "/Volumes")
    return p.runModal() == .OK ? p.url : nil
}

/// One video file (MP4, MOV and the like; other files are greyed out).
func chooseMovie(message: String, prompt: String = "选择") -> URL? {
    let p = NSOpenPanel()
    p.canChooseDirectories = false
    p.canChooseFiles = true
    p.allowsMultipleSelection = false
    p.allowedContentTypes = [.movie]
    p.message = message
    p.prompt = prompt
    p.directoryURL = URL(fileURLWithPath: "/Volumes")
    return p.runModal() == .OK ? p.url : nil
}

extension Level {
    var tone: Tone {
        switch self {
        case .safe: return .success
        case .atRisk: return .warning
        case .minor: return .caution
        case .damaged: return .danger
        }
    }
    var color: Color { tone.icon }
    var icon: String {
        switch self {
        case .safe: return "checkmark.seal.fill"
        case .atRisk: return "exclamationmark.triangle.fill"
        case .minor: return "exclamationmark.circle.fill"
        case .damaged: return "xmark.octagon.fill"
        }
    }
}

extension VolumeRisk {
    var tone: Tone {
        switch self {
        case .exfatLarge: return .danger
        case .exfatSmall: return .success
        case .notExFAT: return .neutral
        }
    }
    var color: Color { self == .notExFAT ? DG.ink2 : tone.icon }
    var icon: String {
        switch self {
        case .exfatLarge: return "externaldrive.badge.exclamationmark"
        case .exfatSmall: return "externaldrive.badge.checkmark"
        case .notExFAT: return "externaldrive"
        }
    }
}

extension MountedVolume {
    var usedBytes: UInt64 { totalBytes > freeBytes ? totalBytes - freeBytes : 0 }
    var summaryLine: String {
        "\(formatName) · \(sized(totalBytes)) · 剩余 \(sized(freeBytes))"
    }
}

/// What a folder chosen as a copy destination is like, and whether it can be used.
struct DestinationCheck {
    var volume: MountedVolume?
    /// What is free on it, less what is on its way there already.
    var free: UInt64 = 0
    var errors: [String] = []
    var warnings: [String] = []
    /// How much does not fit on it.
    var short: UInt64 = 0
    /// The first of the errors in a few words, beside the name of the disk.
    var why = ""

    private mutating func no(_ short: String, _ sentence: String) {
        errors.append(sentence)
        if why.isEmpty { why = short }
    }

    /// `needBytes`: what is still to be copied there.  `risky`: the disks that nothing must be written to; `stillToWrite`: what other
    /// copies still have to write, by the place of their disk.
    init(folder: URL, source: MountedVolume, needBytes: UInt64, risky: [String] = AppModel.shared.atRisk.map { $0.mountPoint },
         stillToWrite: [String: UInt64] = AppModel.shared.stillToWrite) {
        let path = folder.standardizedFileURL.path
        let madeUp = DevHarness.madeUp.first { $0.mountPoint == path }
        volume = madeUp ?? ExFATCore.volume(containing: path)
        if holds(source.mountPoint, path) || volume?.mountPoint == source.mountPoint {
            no("就是这块盘", "这个文件夹就在“\(source.name)”上：要拷到另一块硬盘上")
            return
        }
        if madeUp == nil, !FileManager.default.isWritableFile(atPath: path) { no("不能写入", "这个文件夹不能写入：没有权限，或者是只读的盘") }
        guard let v = volume else { return }
        let left = freeSpace(v.mountPoint) ?? v.freeBytes, promised = stillToWrite[v.mountPoint] ?? 0
        free = left - min(left, promised)
        if onSamePhysicalDisk(v.device, source.device) {
            no("和它在同一块硬盘上", "“\(v.name)”和“\(source.name)”在同一块硬盘上：它一坏，两份都没了")
        } else if v.risk == .exfatLarge {
            no("有同样的毛病", "“\(v.name)”也是大于 16 TiB 的 exFAT：有同样的毛病，不能放拷贝")
        } else if risky.contains(v.mountPoint) {
            no("体检查出了损坏", "“\(v.name)”上体检查出了损坏，不能放拷贝")
        } else if v.fsType == "msdos" { warnings.append("“\(v.name)”是 FAT32：放不了大于 4 GB 的文件，大视频会拷不过去") } else if v.fsType == "exfat" {
            warnings.append("“\(v.name)”是 exFAT。能用；只接 Mac 的话，APFS 更可靠")
        }
        if free < needBytes { short = needBytes - free }
        if !v.device.hasPrefix("/dev/disk") {
            warnings.append("在网络上：会慢一些，断网会停下来，可以接着拷")
        }
    }
}
