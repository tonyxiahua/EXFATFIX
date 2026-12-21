import Foundation
import ExFATCore

/// What the app keeps of a disk that was copied, by the disk's own number: its page shows that again on another day, whatever the
/// disk is called then.  It tells how the work ended and where it is, nothing more: whether the disk may be formatted is found out
/// by looking at it again.
struct KeptDisk: Codable {
    enum How: String, Codable { case running, finished, stopped, failed }

    struct Copy: Codable {
        var id: UUID
        var source: MountedVolume
        var files: String, log: String
        var target: Target
        var report: String?
        var key: String?
        var trash: Bool
        var mode: String
        var expected: UInt64
        var began: Date
        /// As long as it runs: when this was written down.
        var ended: Date?
        var how: How
        var code: Int32?
        var message: String?
        var copy: Numbers<CopyStats>
        var verify: Numbers<VerifyStats>
        /// Of a finished copy: what it lacks, and what tells its list from every other one.
        var lacks: CopyGaps?
        var mark: ListMark?
        /// Some of its files were missing, or not as they had been written, when they were counted last.
        var amiss: ListCheck?
    }

    struct ReadOut: Codable {
        var id: UUID
        var source: MountedVolume
        var files: String, log: String
        var target: Target
        var key: String?
        var report: String?
        var after: UUID?
        var asked: CopyGaps?
        /// As in a copy.
        var ended: Date?
        var how: How
        var code: Int32?
        var verifyCode: Int32?
        var message: String?
        var stats: Numbers<ExtractStats>
        var verify: Numbers<VerifyStats>
        var toLookAt: Int
        var otherProblems: Int
        var mark: ListMark?
        /// The file that tells the tool to stop.
        var stop: String?
        var amiss: ListCheck?
    }

    /// What a copy still lacks when what was read out is counted in.
    struct Rest: Codable {
        var copy: UUID
        var readOut: UUID
        var lacks: CopyGaps
    }

    var name: String
    var copy: Copy?
    /// Finished copies in other places, the newest first.
    var earlier: [Copy] = []
    var readOut: ReadOut?
    var rests: [Rest] = []
    /// The copy that was to begin once the files that the Mac cannot see had been read out.
    struct Next: Codable { var files: String, log: String, mode: String, trash: Bool }
    var next: Next?
    /// The file with the report of the last check.
    var report: String?
    /// What the person has looked at and settled, by the state of the disk that it was about.
    var settled: [String: Set<String>] = [:]
    /// What was written down before could not be read: it is in this file now.
    var aside: String?

    private static func url(_ uuid: String) -> URL { AppPaths.kept.appendingPathComponent(safeFileName(uuid) + ".json") }
    private static let queue = DispatchQueue(label: "exfatdoctor.kept", qos: .utility)

    static func isThere(_ uuid: String) -> Bool { FileManager.default.fileExists(atPath: url(uuid).path) }

    /// nil: nothing was written down about this disk.  What cannot be read any more is put aside, and that is said.
    static func load(_ uuid: String) -> KeptDisk? {
        let u = url(uuid)
        guard FileManager.default.fileExists(atPath: u.path) else { return nil }
        if let k = (try? Data(contentsOf: u)).flatMap({ try? JSONDecoder().decode(KeptDisk.self, from: $0) }) { return k }
        let name = safeFileName(uuid) + "_读不出_" + stamp() + ".json"
        let k = KeptDisk(name: "", aside: name)
        if (try? FileManager.default.moveItem(at: u, to: AppPaths.kept.appendingPathComponent(name))) != nil { k.save(uuid) }
        return k
    }

    /// Waits until everything that was to be saved is on the disk.
    static func allWritten() { queue.sync {} }

    func save(_ uuid: String) {
        Self.queue.async {
            let e = JSONEncoder()
            e.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
            if let d = try? e.encode(self) { try? d.write(to: Self.url(uuid), options: .atomic) }
        }
    }
}

protocol Counted: Codable { init() }
extension CopyStats: Counted {}
extension VerifyStats: Counted {}
extension ExtractStats: Counted {}

/// The numbers of a job.  A version of the app that counts other things can read them too: what is missing in them is 0.
struct Numbers<T: Counted>: Codable {
    var value: T

    init(_ v: T) { value = v }

    init(from d: Decoder) throws {
        let text = try d.singleValueContainer().decode(String.self)
        let kept = try JSONSerialization.jsonObject(with: Data(text.utf8)) as? [String: Any] ?? [:]
        let all = try JSONSerialization.jsonObject(with: JSONEncoder().encode(T())) as? [String: Any] ?? [:]
        value = try JSONDecoder().decode(T.self, from: JSONSerialization.data(withJSONObject: all.merging(kept) { $1 }))
    }

    func encode(to e: Encoder) throws {
        var c = e.singleValueContainer()
        try c.encode(String(decoding: JSONEncoder().encode(value), as: UTF8.self))
    }
}

/// The disk that a job writes to.  It can come back under another name; and as long as it is not plugged in, nobody can say that
/// the copies on it are gone.
struct Target: Codable, Equatable {
    /// Only of disks that are in the list of disks: others (a server, the startup disk) are known by where they are.
    var uuid: String?
    var mount: String
    var name: String { (mount as NSString).lastPathComponent }

    init(uuid: String?, mount: String) { self.uuid = uuid; self.mount = mount }

    /// The disk that holds `path`, or the folder that it is to be made in.
    init(of path: String) {
        var p = path as NSString
        while p.length > 1 && !FileManager.default.fileExists(atPath: p as String) { p = p.deletingLastPathComponent as NSString }
        let v = ExFATCore.volume(containing: p as String)
        mount = v?.mountPoint ?? "/"
        uuid = v.flatMap { v in v.mountPoint.hasPrefix("/Volumes/") && v.device.hasPrefix("/dev/disk") ? v.uuid : nil }
    }
}

/// Where the files of a job are now.
enum Whereabouts: Equatable {
    case there
    /// So many of the ones that were looked for are not where they were.
    case partly(Int)
    case gone
    /// The disk of this name is not plugged in.
    case away(String)
    /// A disk of this name is in its place, but it is not the one that they are on: another one, or it was erased since.
    case erased(String)
    /// What is in their place belongs to another disk, which was called this ("": nobody knows).
    case others(String)
    /// They are there, but their list is not: nobody can say whether they are all there.
    case noList
    /// What is in their place belongs to this disk too, but it is not what this job has left.
    case redone

    /// Nobody can count on them as they are now.
    var isLost: Bool {
        switch self {
        case .there, .partly, .away: return false
        case .gone, .erased, .others, .noList, .redone: return true
        }
    }

    /// Their list can be gone through.
    var canCount: Bool { switch self { case .there, .partly: return true; default: return false } }

    struct Seen {
        var place: JobPlace
        var target: Target
        var found: Whereabouts
        var sample: JobSample?
    }

    /// Looks for them, also on a disk that has got another name, and beside their place.  (Not on the main thread: a disk that sleeps
    /// takes its time.)  `tag`: what its lists begin with; `mark`: of its list, if it had come to its end; `needsList`: it has got as far as to have one;
    /// `disk`: what they are copies of, plugged in or not.  `quick`: only whether anything is there.
    static func find(_ place: JobPlace, _ target: Target, _ sample: JobSample?, tag: String, mark: ListMark?, needsList: Bool,
                     of disk: MountedVolume, isHere: Bool, among disks: [MountedVolume], quick: Bool) -> Seen {
        var s = Seen(place: place, target: target, found: .there, sample: sample)
        func seen(_ w: Whereabouts) -> Seen { s.found = w; return s }
        if let u = target.uuid {
            let same = disks.filter { $0.uuid == u }
            guard let d = same.first(where: { $0.mountPoint == target.mount }) ?? same.first else {
                return seen(disks.contains { $0.mountPoint == target.mount } ? .erased(target.name) : .away(target.name))
            }
            if d.mountPoint != target.mount {
                func there(_ old: String) -> String { old.hasPrefix(target.mount + "/") ? d.mountPoint + old.dropFirst(target.mount.count) : old }
                s.place = JobPlace(files: there(place.files), log: there(place.log))
                s.target.mount = d.mountPoint
            }
        } else if let m = missingDisk(of: place.files) { return seen(.away((m as NSString).lastPathComponent)) }
        func list(_ p: JobPlace) -> String { (p.log as NSString).appendingPathComponent(tag + ".manifest.tsv") }
        let files = FileManager.default, hasFiles = files.fileExists(atPath: s.place.files)
        if quick { return seen(!hasFiles ? .gone : needsList && !files.fileExists(atPath: list(s.place)) ? .noList : .there) }
        if needsList {
            let lists = s.place.lists(tag, of: disk, isHere: isHere, mark: mark)
            if lists != .its || !hasFiles {
                if let p = s.place.beside(tag, of: disk, isHere: isHere, mark: mark) { s.place = p } else {
                    if case .others(let n) = lists { return seen(.others(n)) }
                    return seen(!hasFiles ? .gone : lists == .none ? .noList : .redone)
                }
            }
        } else if !hasFiles { return seen(.gone) }
        if s.sample == nil { s.sample = JobSample(manifest: list(s.place)) }
        guard let some = s.sample, some.count > 0 else { return s }
        let n = some.there(in: s.place.files)
        return seen(n == some.count ? .there : n == 0 ? .gone : .partly(some.count - n))
    }
}
