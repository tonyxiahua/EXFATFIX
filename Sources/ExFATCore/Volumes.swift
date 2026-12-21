import Foundation
import Darwin

public enum VolumeRisk: String, Codable {
    case exfatLarge     // exFAT and bigger than 16 TiB: affected
    case exfatSmall     // exFAT, but entirely below 16 TiB
    case notExFAT
}

public struct MountedVolume: Codable, Identifiable, Hashable {
    /// Two disks can have the same name and come to the same place one after the other: the disk's own number counts too.
    public var id: String { mountPoint + "|" + (uuid ?? "\(totalBytes)") }
    public var mountPoint: String
    public var uuid: String?
    public var device: String          // /dev/disk10s2
    public var rawDevice: String       // /dev/rdisk10s2
    public var fsType: String          // exfat, apfs, hfs, msdos ...
    public var name: String
    public var totalBytes: UInt64
    public var freeBytes: UInt64
    public var readOnly: Bool
    public var risk: VolumeRisk

    public init(mountPoint: String, device: String, rawDevice: String, fsType: String, name: String,
                totalBytes: UInt64, freeBytes: UInt64, readOnly: Bool, risk: VolumeRisk, uuid: String? = nil) {
        self.uuid = uuid
        self.mountPoint = mountPoint; self.device = device; self.rawDevice = rawDevice; self.fsType = fsType
        self.name = name; self.totalBytes = totalBytes; self.freeBytes = freeBytes; self.readOnly = readOnly; self.risk = risk
    }

    public var formatName: String {
        switch fsType {
        case "exfat": return "exFAT"
        case "apfs": return "APFS"
        case "hfs": return "Mac OS 扩展（HFS+）"
        case "msdos": return "FAT32 / MS-DOS"
        case "ntfs": return "NTFS"
        default: return fsType
        }
    }
}

public let sixteenTiB: UInt64 = 1 << 44

/// What is free on the disk mounted there.
public func freeSpace(_ mount: String) -> UInt64? {
    var s = statfs()
    return statfs(mount, &s) == 0 ? UInt64(s.f_bavail) * UInt64(s.f_bsize) : nil
}

/// Mounted volumes under /Volumes (external disks, images), plus the system disk.
public func mountedVolumes() -> [MountedVolume] {
    var out: [MountedVolume] = []
    for m in mounts() {
        var s = m
        let mnt = withUnsafePointer(to: &s.f_mntonname) { $0.withMemoryRebound(to: CChar.self, capacity: Int(MAXPATHLEN)) { String(cString: $0) } }
        let from = withUnsafePointer(to: &s.f_mntfromname) { $0.withMemoryRebound(to: CChar.self, capacity: Int(MAXPATHLEN)) { String(cString: $0) } }
        let type = withUnsafePointer(to: &s.f_fstypename) { $0.withMemoryRebound(to: CChar.self, capacity: Int(MFSTYPENAMELEN)) { String(cString: $0) } }
        guard mnt.hasPrefix("/Volumes/"), from.hasPrefix("/dev/disk") else { continue }
        let total = UInt64(s.f_blocks) * UInt64(s.f_bsize)
        let free = UInt64(s.f_bavail) * UInt64(s.f_bsize)
        let raw = "/dev/r" + from.dropFirst("/dev/".count)
        var risk = VolumeRisk.notExFAT
        if type == "exfat" {
            // statfs counts only the data area, so allow 1 GiB of slack; the check reads the real size
            risk = total + (1 << 30) >= sixteenTiB ? .exfatLarge : .exfatSmall
        }
        out.append(MountedVolume(mountPoint: mnt, device: from, rawDevice: String(raw), fsType: type,
                                 name: (mnt as NSString).lastPathComponent, totalBytes: total, freeBytes: free,
                                 readOnly: s.f_flags & UInt32(MNT_RDONLY) != 0, risk: risk, uuid: volumeUUID(mount: mnt)))
    }
    return out.sorted { $0.name.localizedStandardCompare($1.name) == .orderedAscending }
}

/// The mounted volume that contains `path`.
public func volume(containing path: String) -> MountedVolume? {
    var s = statfs()
    guard statfs(path, &s) == 0 else { return nil }
    let mnt = withUnsafePointer(to: &s.f_mntonname) { $0.withMemoryRebound(to: CChar.self, capacity: Int(MAXPATHLEN)) { String(cString: $0) } }
    if let v = mountedVolumes().first(where: { $0.mountPoint == mnt }) { return v }
    let from = withUnsafePointer(to: &s.f_mntfromname) { $0.withMemoryRebound(to: CChar.self, capacity: Int(MAXPATHLEN)) { String(cString: $0) } }
    let type = withUnsafePointer(to: &s.f_fstypename) { $0.withMemoryRebound(to: CChar.self, capacity: Int(MFSTYPENAMELEN)) { String(cString: $0) } }
    let total = UInt64(s.f_blocks) * UInt64(s.f_bsize)
    return MountedVolume(mountPoint: mnt, device: from, rawDevice: from.hasPrefix("/dev/") ? "/dev/r" + from.dropFirst(5) : from,
                         fsType: type, name: (mnt as NSString).lastPathComponent, totalBytes: total,
                         freeBytes: UInt64(s.f_bavail) * UInt64(s.f_bsize), readOnly: s.f_flags & UInt32(MNT_RDONLY) != 0,
                         risk: type == "exfat" ? (total + (1 << 30) >= sixteenTiB ? .exfatLarge : .exfatSmall) : .notExFAT,
                         uuid: volumeUUID(mount: mnt))
}

/// The raw device node for a mount point or device path the user typed.
public func resolveDevice(_ arg: String) -> (device: String, mountPoint: String?)? {
    if arg.hasPrefix("/dev/") {
        let mp = mountedVolumes().first { $0.device == arg || $0.rawDevice == arg }?.mountPoint
        if arg.hasPrefix("/dev/disk") { return ("/dev/r" + arg.dropFirst(5), mp) }
        return (arg, mp)
    }
    var isDir: ObjCBool = false
    guard FileManager.default.fileExists(atPath: arg, isDirectory: &isDir) else { return nil }
    if !isDir.boolValue { return (arg, nil) }                                   // a disk image file
    if let v = volume(containing: arg), v.device.hasPrefix("/dev/") { return (v.rawDevice, v.mountPoint) }
    return nil
}
