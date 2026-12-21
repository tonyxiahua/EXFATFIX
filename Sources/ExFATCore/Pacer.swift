import Foundation
import IOKit

/// Paces reads from the source disk.  macOS' user-space exFAT driver can make Finder hang when a program reads
/// from it without pause, so while someone is using the Mac the copy reads ON seconds and then rests OFF seconds.
///
/// Mode = first word of the control file (re-read every 15 s), default auto:
///   auto   paced while the Mac is in use, full speed after IDLE seconds without keyboard or mouse input
///   duty   always paced
///   full   never paced
///   pause  no reading at all until the file says otherwise
public final class Pacer {
    public enum Mode: String { case auto, duty, full, pause }

    public let on: Double
    public let off: Double
    public let idleFull: Double
    public let controlFile: String?
    public var defaultMode: Mode
    public private(set) var mode: Mode = .auto
    public private(set) var paced = true
    public private(set) var describe = ""
    public var log: ((String) -> Void)?
    public var shouldStop: () -> Bool = { false }

    private var windowStart = Date()
    private var nextCheck = Date.distantPast
    private let lock = NSLock()

    public init(on: Double = 5, off: Double = 2, idleFull: Double = 300, controlFile: String? = nil, defaultMode: Mode = .auto) {
        self.on = on
        self.off = off
        self.idleFull = idleFull
        self.controlFile = controlFile
        self.defaultMode = defaultMode
    }

    public static func userIdleSeconds() -> Double {
        let service = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("IOHIDSystem"))
        guard service != 0 else { return 0 }
        defer { IOObjectRelease(service) }
        guard let v = IORegistryEntryCreateCFProperty(service, "HIDIdleTime" as CFString, kCFAllocatorDefault, 0)?.takeRetainedValue() else { return 0 }
        if let n = v as? NSNumber { return n.doubleValue / 1e9 }
        if let d = v as? Data, d.count >= 8 { return Double(d.withUnsafeBytes { $0.loadUnaligned(as: UInt64.self) }) / 1e9 }
        return 0
    }

    public func check() {
        var m = defaultMode
        if let f = controlFile, let s = try? String(contentsOfFile: f, encoding: .utf8),
           let w = s.split(whereSeparator: { $0 == " " || $0 == "\n" || $0 == "\t" }).first,
           let mm = Mode(rawValue: w.lowercased()) {
            m = mm
        }
        var p: Bool
        var idle = 0.0
        switch m {
        case .auto:
            idle = Self.userIdleSeconds()
            p = !(idleFull > 0 && idle >= idleFull)
        case .duty: p = true
        case .full: p = false
        case .pause: p = false
        }
        let d = m == .pause ? "pause" : "\(m.rawValue): " + (p ? "paced \(Int(on))s/\(Int(off))s" : "full speed")
        if d != describe {
            log?("speed -> \(d)" + (m == .auto && !p ? " (no keyboard/mouse input for \(Int(idle)) s)" : ""))
        }
        mode = m
        paced = p
        describe = d
    }

    /// Call before every read from the source.
    public func tick() {
        lock.lock()
        let now = Date()
        if now >= nextCheck {
            nextCheck = now.addingTimeInterval(15)
            check()
        }
        lock.unlock()
        while mode == .pause && !shouldStop() {
            Thread.sleep(forTimeInterval: 2)
            lock.lock(); check(); windowStart = Date(); lock.unlock()
        }
        lock.lock()
        defer { lock.unlock() }
        if paced && mode != .pause {
            if Date().timeIntervalSince(windowStart) >= on {
                lock.unlock()
                Thread.sleep(forTimeInterval: off)
                lock.lock()
                windowStart = Date()
            }
        } else {
            windowStart = now
        }
    }
}
