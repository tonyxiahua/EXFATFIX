import Foundation
import Darwin

/// Thread-safe stop flag (set from a signal handler queue or the UI).
public final class StopFlag {
    private var v = false
    private let lock = NSLock()
    public init() {}
    public var isSet: Bool { lock.lock(); defer { lock.unlock() }; return v }
    public func set() { lock.lock(); v = true; lock.unlock() }
}

public struct CopyStats: Codable {
    public var filesCopied = 0
    public var filesSkipped = 0            // finished on an earlier run
    public var filesFailed = 0
    public var filesDamaged = 0            // copied, but parts could not be read (zeros in the copy)
    public var dirs = 0
    public var dirsFailed = 0
    public var symlinks = 0
    public var special = 0                 // sockets, pipes: nothing in them to copy
    public var bytesCopied: UInt64 = 0
    public var bytesSkipped: UInt64 = 0
    public var bytesBad: UInt64 = 0
    public var collisions = 0
    public var keptAside = 0               // what was in the destination before and got another name
    public var changedInCopy = 0           // the person worked on the copy since it was checked: left as it is
    public var skippedOverwritten = 0      // left out: the check says other files' data is there now
    public var skippedSystem = 0           // left out: macOS' own folders (search index and the like)
    public var skippedOther = 0            // left out because the person said so (--skip)
    public var trashUnread = false         // what is in the disk's Trash could not be copied: macOS did not let it
    public var trashCopied: Int?           // macOS showed only this person's part of the Trash: so many files of it are in the copy
    public var notShown = 0                // the check found them on the disk, but the Mac did not show them
    public var xattrItems = 0
    public var xattrSet = 0
    public var xattrFailed = 0             // items that lack attributes (tags and the like) in the copy
    public var outages = 0
    public var waiting = false             // for the source disk to come back
    public var pass = 0
    public var problems = 0                // at the end: items that are not, or not completely, in the copy
    public var notes = 0                   // at the end: things worth knowing; nothing is missing because of them
    public init() {}
}

/// What a check of the disk found that a copy through the Mac has to know, with paths relative to the source.
public struct CheckFindings: Codable {
    public struct Hidden: Codable {
        public var path: String, size: Int64, modified: Int64
        public init(path: String, size: Int64, modified: Int64) { self.path = path; self.size = size; self.modified = modified }
    }
    /// When the check was made, in words for people.
    public var when = ""
    /// Overwritten by other files: a copy would hold their data.  These are left out.
    public var overwritten: [String] = []
    /// Parts of these are overwritten; they are copied, with a note.
    public var partlyOverwritten: [String] = []
    /// Files into which the Mac has written folder entries, and what to say about each; they are copied, with a note.
    public var hit: [String: String] = [:]
    /// Files in places where the Mac may refuse to show them: what is not seen there is reported.
    public var expected: [String] = []
    /// Files that the Mac cannot show, and how many more there are than the report lists.  They are reported.
    public var hidden: [Hidden] = []
    public var hiddenMore = 0
    public init() {}
}

public struct CopyOptions {
    public var source: String
    public var destination: String
    public var logDir: String
    public var tag = "copy"
    /// Top-level names never copied (system folders of the source volume).
    public var skipRootNames: Set<String> = Copier.systemFolders
    /// Paths relative to the source (at any depth) that the person wants left out.
    public var skipPaths: [String] = []
    /// What a check of this disk found.  nil: no check; but if an earlier copy with the same lists was told of one, that counts.
    public var found: CheckFindings?
    /// What could not be copied before and is not on the source any more was deleted by the person: not looked for any longer.
    public var forgetGone = false
    /// What is in the disk's Trash is copied to a folder of this name; nil leaves it out.
    public var trashName: String? = "原盘废纸篓里的文件"
    public var copyXattrs = true
    public var expectedBytes: UInt64 = 0
    /// Result list of the verifier ("<tag>_verify.verified.tsv" if nil): what it found wrong is copied again.
    public var verified: String?
    public init(source: String, destination: String, logDir: String) {
        self.source = source; self.destination = destination; self.logDir = logDir
    }
}

/// How a copy ended, for the next program that needs to know (the read-out); written next to its lists.
public struct CopyOutcome: Codable {
    public var finished = false            // went through the whole source
    public var code: Int32 = -1
    public var problems = 0
    public var when = ""
    public var lines: UInt32?              // of the list of what was copied: fewer are there if some got lost
    public var todo: [String]?             // only the read-out writes this: paths that were asked for and are not finished ("": all)

    static func path(_ logDir: String, _ tag: String) -> String { (logDir as NSString).appendingPathComponent(tag + ".result.json") }

    /// Finished, and its list, of so many lines now, has not lost any since?
    public func isWhole(lines now: UInt32) -> Bool { finished && now >= lines ?? 0 }

    public static func load(logDir: String, tag: String) -> CopyOutcome? {
        (try? Data(contentsOf: URL(fileURLWithPath: path(logDir, tag)))).flatMap { try? JSONDecoder().decode(CopyOutcome.self, from: $0) }
    }

    /// What cannot be written ends the run.  Then the file is emptied, which needs no room: it would still say how the
    /// last one ended.
    func save(logDir: String, tag: String, owner: Owner? = nil) throws {
        let p = Self.path(logDir, tag)
        do { try replaceFile(p, Bytes(try JSONEncoder().encode(self)), owner: owner) } catch {
            truncate(p, 0)
            throw Trouble.fatal("写不了拷贝记录 \(p)：\(error)")
        }
    }
}

/// Copies a disk or a folder to another disk, with a checksum of everything that was read (port of rescue_copy.py).
///   * The source is only ever opened for reading; nothing is written to it.
///   * Every file is hashed (SHA-256) from the bytes read off the source, so the copy can be checked later without it.
///   * If the source disk disappears, the copier waits until that same disk is back.  While it is away nothing is
///     zero-filled, skipped or written down as failed; then it goes on with the piece it was reading.
///   * What cannot be read is tried again in smaller pieces; spots that stay unreadable become zeros in the copy, and
///     the file is listed as DAMAGED.  Folders and files that cannot be read at all are listed too.
///   * Stop and start again at any time: finished files are not read again, a half-copied large file is continued.
///     Every 8 MiB piece of it is compared with the SHA-256 taken when it was read off the source.
///   * Having gone through the source once, it goes through it a second time: what failed is tried again, and a file
///     that was missed or has changed in the meantime is copied.
///   * Nothing that is in the destination already is overwritten; it gets another name.  A copy that was checked and that
///     the person has changed since stays as it is.
///
/// <tag>.manifest.tsv   one line per copied file or failed item; the last line of a path counts
/// <tag>.problems.tsv   what is wrong at the end of the run (kinds in capitals), and things to know (small letters)
/// <tag>.errors.tsv     everything that went wrong, also what went well later
/// <tag>.source.json    which disk this copy is of; a copy of another disk needs another log folder
/// <tag>.place.json     where the copy is; in another place the lists count only for what has the same content there
/// <tag>.result.json    how the last run ended
public final class Copier {
    public static let chunk = 8 << 20
    static let small = 256 << 10
    static let tiny = 4096
    static let threadMin = 4 * chunk          // smaller files are copied inline, and from the start again after a stop
    static let partialSuffix = ".exfatdoctor_partial", pythonSuffix = ".rescue_partial"
    static let maxPasses = 6
    /// errors that a vanishing disk gives
    static let diskErrors: Set<Int32> = [EIO, ENXIO, ENODEV, ENOTCONN, ESTALE, ETIMEDOUT, EBADF]
    /// errors of a moment, which say nothing about the disk
    static let passingErrors: Set<Int32> = [EINTR, EAGAIN, EBUSY, ENOMEM, EMFILE, ENFILE]
    /// attributes that only macOS itself may set
    static let systemXattrs: Set<Bytes> = [Bytes(text: "com.apple.provenance"), Bytes(text: "com.apple.macl"), Bytes(text: "com.apple.rootless")]
    static let resourceFork = Bytes(text: "com.apple.ResourceFork")
    /// Finder's own notes about a folder: it writes them anew whenever somebody looks at the copy.
    static let finderNotes = Bytes(text: ".DS_Store")
    /// The last columns came later; lines of older versions lack them.  status YOURS: the person's own version lies there.
    /// lacking: what could not be brought along, see `CopyItem.Lack`.  mtime_ns: the part of mtime below a second.  fork: the
    /// SHA-256 of the resource fork.  stamp: see `stamp`.  marks: tags and comment that this copier has given, see `FinderMarks.text`.
    /// made: of a line that was only written again, the one of when the copy was made (what a check says is about that copy).
    static let manifestHeader = "status\tsize\tmtime\tbirthtime\tsrc_ino\tsha256\trelpath\tdst_relpath\tdst_mtime\tbad_bytes\tlacking\tmtime_ns\tfork\tstamp\tmarks\tmade\n"
    static let errorsHeader = "time\tkind\terrno\tdetail\trelpath\n"

    public struct Timing {
        public var settle = 3.0               // a disk that was just pulled out looks mounted for up to 1.5 s more (measured)
        public var backFor = 2.0              // the disk must be there for this long before the copy goes on
        public var poll = 0.5
        public var retry = 0.3                // an unreadable 256 KiB are tried 3 times, after 1, 2 and 3 times this long
        public var hang = 10.0                // a read that takes longer than this is not waited for any more once the person stops
        public var folder = 10.0              // the disk is back, but without the folder: after this long it is gone for good
        public init() {}
    }

    public let opt: CopyOptions
    public let pacer: Pacer?
    public let stop: StopFlag
    public var timing = Timing()
    public var onProgress: ((CopyStats, String) -> Void)?
    public var onLog: ((String) -> Void)?

    let io: SourceIO
    let src: Bytes
    private let srcID: VolumeID
    private let srcNode: String
    private let copiesOfSource: Set<String>   // where a disk with the number of the source was mounted as well when this began
    /// The source disk is mounted there now: this run had to end, and the next one has to begin there.
    public private(set) var movedTo: String?
    private var dest: Destination!
    private let logFile: AppendFile, errors: AppendFile, manifest: AppendFile
    private let index = CopyIndex()
    private var wrong: [PathKey: UInt32]      // what the last check found wrong: path in the copy -> line of the manifest
    private let verifiedPath: String
    private var verifiedGood: [PathKey: (line: UInt32, sha: UInt64)]?
    private var otherPlace: UInt32 = 0        // lines up to this one are about a copy in another place
    private var unknownLines: UInt32 = 0      // up to this one nobody wrote down which disk they are about (version 1.2.1)
    /// A file that the check found, and that the Mac has not shown yet.  size -1: whatever shows up under its name is taken for it.
    private struct Awaited { let rel: Bytes; var size: Int64 = -1, mtime: Int64 = 0, other = false }
    private var expected: [PathKey: Awaited] = [:]
    private let found: CheckFindings?
    private let skipKeys: Set<PathKey>, overwrittenKeys: Set<PathKey>, partlyKeys: Set<PathKey>
    private var skipMet = Set<PathKey>()                                  // of `skipKeys` those that there was something for
    private var hit: [PathKey: String] = [:]
    /// exFAT/FAT keep extended attributes in "._NAME" files, so only items with one can have any; other file systems
    /// keep them natively and every item is looked at.
    private let xattrNative: Bool
    /// These show every file as runnable: permissions of their own they have not.
    private let allRunnable: Bool
    /// Dates here are exact: a version that was saved within the same second can be told from the one before.
    private let exactDates: Bool
    /// Every change of a file, whatever it is, leaves a date here that cannot be put back.
    private let tellsChanges: Bool
    /// The number of a file means something here, and stays when the file gets another name.  (A network share gives new ones.)
    private let hasNumbers: Bool
    private var detail: [Bytes: (status: String, why: String)] = [:]      // what is wrong now
    private var notes: [Note: String] = [:]
    private var withoutXattrs = Set<PathKey>()                            // items that lack attributes
    private var undressed = Set<PathKey>()                                // folders that lack attributes, dates or marks
    private var metFolders = Set<PathKey>()                               // those that this run has come to
    private var judged: [PathKey: (of: [Int64], same: Bool)] = [:]        // files whose content was compared with the list
    private var begun = Set<String>()                                     // records of half-copied files that this run has come to
    private var growing = Set<PathKey>()                                  // the unfinished files that belong to them
    private var halves: [Bytes: Bytes?] = [:]                             // others found in the copy -> the path whose they were, if it is there
    private var folders = Set<Ident>()                                    // folders that this pass has come to
    private var others: Set<Ident>?                                       // at the end: the files that are there, or in the copy
    private var lost: [Bytes] = []                                        // where another disk was mounted in the source, and is not any more
    private var trashHidden = false                                       // not all of what is in the Trash could be seen
    private var above: [Level] = []                                       // the folder in hand, and the ones that it is in
    private var twins = Set<Bytes>()                                      // what has the same name as something else in its folder
    private var touched: [PathKey: String] = [:]                          // changed in some way while being read; the SHA-256 of then
    private var handling: PathKey?            // whose copy is being put in its place
    private var newFolder: PathKey?           // the folder that is being made in the copy
    private var shift: Int64?                 // all dates of the disk have moved by this many seconds
    private var pass: UInt8 = 0
    private var madeTop = false               // the folder of the copy is this copier's own work
    private var halt = StopFlag()             // the reading thread has to end
    private var readable: [(path: Bytes, at: UInt64, n: Int)] = []        // places of the source that were read without error
    private var silent = 0                    // how often, one after the other, none of them could be read any more
    private var troubleAt = -1e9, seenAt = -1e9
    private var lastProgress = 0.0, lastProgressFile = 0.0
    private let t0 = monotonic()

    private let lock = NSLock(), progressLock = NSLock()
    private var _stats = CopyStats(), _current = Bytes()
    public var stats: CopyStats { lock.lock(); defer { lock.unlock() }; return _stats }
    public var current: String { lock.lock(); defer { lock.unlock() }; return _current.text }

    private struct Note: Hashable { let kind: String; let rel: Bytes }

    /// Tells a file or a folder by its number, whatever it is called.  (exFAT gives the number of a deleted file to another one.)
    struct Ident: Hashable { let number: UInt64, size: Int64, date: Int64 }

    /// A folder of the source: what is in it, and whether another disk was mounted there (or above it) then.
    private struct Level { let path: Bytes; let list: Int; let inner: Bool? }

    private func file(_ ext: String) -> String { (opt.logDir as NSString).appendingPathComponent(opt.tag + ext) }

    // MARK: start

    public init(options given: CopyOptions, pacer: Pacer?, stop: StopFlag, io: SourceIO = SourceIO()) throws {
        var options = given
        options.source = resolvedPath(given.source)               // a link to the disk is always there, the disk is not
        options.destination = resolvedPath(given.destination)
        options.logDir = resolvedPath(given.logDir)
        opt = options
        self.pacer = pacer
        self.stop = stop
        self.io = io
        try Self.checkPlaces(options)
        src = Bytes(text: options.source)
        do {
            var v = try io.volume(of: src)
            for _ in 0 ..< 3 where v.id.uuid == nil {             // not every disk has one, but it must not be missed
                Thread.sleep(forTimeInterval: 0.1)
                v = try io.volume(of: src)
            }
            (srcID, srcNode) = v
        } catch { throw Trouble.fatal("读不到要拷的盘 \(options.source)：\(error)") }
        copiesOfSource = srcID.uuid.map(mountPoints(ofDisk:)) ?? []
        xattrNative = !["exfat", "msdos"].contains(srcID.fsType)
        allRunnable = ["exfat", "msdos", "ntfs", "smbfs"].contains(srcID.fsType)
        exactDates = srcID.fsType == "apfs"
        tellsChanges = ["apfs", "hfs"].contains(srcID.fsType)
        hasNumbers = ["apfs", "hfs", "exfat", "msdos"].contains(srcID.fsType)
        func key(_ p: String) -> PathKey { samePathKey(Bytes(text: p.trimmingCharacters(in: CharacterSet(charactersIn: "/")))) }
        skipKeys = Set(options.skipPaths.map { key(Self.inside($0, [options.source, given.source])) })

        func file(_ ext: String) -> String { (options.logDir as NSString).appendingPathComponent(options.tag + ext) }
        let hasLog = Sys.exists(Bytes(text: file(".log")))
        do {
            try FileManager.default.createDirectory(atPath: options.logDir, withIntermediateDirectories: true)
            logFile = try AppendFile(file(".log"))
            errors = try AppendFile(file(".errors.tsv"), header: Self.errorsHeader)
            manifest = try AppendFile(file(".manifest.tsv"), header: Self.manifestHeader)
        } catch {
            throw Trouble.fatal("写不了拷贝记录 \(options.logDir)：\(errorWords(error))")
        }
        verifiedPath = options.verified ?? file("_verify.verified.tsv")
        wrong = [:]
        guard manifest.claim() else { throw Trouble.fatal("这份拷贝正在进行：另一个程序在用同一个记录文件夹（在拷贝，或者在校验）") }
        wrong = try Self.readVerified(verifiedPath, good: false, missing: false)      // (what was missing is looked for anyway)

        let doubtful = hasLog ? Self.resumedByOldVersion(file(".log")) : nil
        let again = try index.load(file(".manifest.tsv"), doubtful: doubtful)
        if index.lines > 0, !Sys.exists(Bytes(text: file(".source.json"))), ListSample.fits(manifest: file(".manifest.tsv"), source: options.source) == false {
            throw Trouble.fatal("这个记录文件夹里的清单和这块盘对不上（多半是另一块盘的拷贝留下的）：请换一个目标文件夹")
        }
        unknownLines = try Self.checkSourceRecord(file(".source.json"), source: options.source, id: srcID, lines: index.lines)
        found = try Self.remembered(options.found, file(".check.json"))
        overwrittenKeys = Set(found?.overwritten.map(key) ?? [])
        partlyKeys = Set(found?.partlyOverwritten.map(key) ?? [])
        for (p, what) in found?.hit ?? [:] { hit[key(p)] = what }
        for p in found?.expected ?? [] { expected[key(p)] = Awaited(rel: Bytes(text: p)) }
        for h in found?.hidden ?? [] { expected[key(h.path)] = Awaited(rel: Bytes(text: h.path), size: h.size, mtime: h.modified) }
        pacer?.log = { [weak self] m in self?.log(m) }
        pacer?.shouldStop = { [weak self] in self.map { $0.stop.isSet || $0.halt.isSet } ?? true }
        if again > 0 {
            log(hasLog ? "\(again) large files were copied in two parts by version 1.2.1 or older, which could leave zeros in them: copied again"
                : "copy.log of version 1.2.1 or older is missing: which large files it copied in two parts (that could leave zeros in them) is not known - all \(again) are copied again")
        }
    }

    /// A path that was typed or dragged, as seen from the source.
    private static func inside(_ path: String, _ tops: [String]) -> String {
        var p = path
        if let t = tops.first(where: { p.hasPrefix($0 == "/" ? "/" : $0 + "/") }) { p = String(p.dropFirst(t.count)) }
        return p.split(separator: "/").filter { $0 != "." }.joined(separator: "/")
    }

    /// Refuses places that cannot be right, before anything is made there.
    static func checkPlaces(_ o: CopyOptions) throws {
        for (what, p) in [("要拷的盘", o.source), ("目标", o.destination), ("拷贝记录", o.logDir)] {
            if let v = missingDisk(of: p) { throw Trouble.fatal("\(what)在“\(v)”里，可是那里没有接着硬盘") }
        }
        var isDir: ObjCBool = false
        guard FileManager.default.fileExists(atPath: o.source, isDirectory: &isDir), isDir.boolValue else {
            throw Trouble.fatal("找不到要拷的文件夹 \(o.source)")
        }
        if holds(o.source, o.destination) { throw Trouble.fatal("目标文件夹就在要拷的盘上：必须拷到另一块硬盘") }
        if holds(o.destination, o.source) { throw Trouble.fatal("要拷的文件夹就在目标文件夹里面：请换一个目标文件夹") }
        if holds(o.source, o.logDir) { throw Trouble.fatal("拷贝记录的文件夹就在要拷的盘上：必须放到另一块硬盘") }
        try refuseLargeExFAT("目标文件夹", o.destination)
        try refuseLargeExFAT("拷贝记录的文件夹", o.logDir)
    }

    /// Which disk the lists in a log folder belong to.
    struct SourceRecord: Codable, Equatable {
        var uuid: String?
        var format: String
        var bytes: UInt64
        var share: String?
        var folder: String
        var volume: String
        /// That many lines were there already when this was written: from a version that did not write down the disk.
        var unknownLines: UInt32?

        init(source: String, id: VolumeID) {
            uuid = id.uuid; format = id.fsType; bytes = id.size; share = id.share
            let p = pathOnVolume(source, id)
            folder = p.isEmpty ? "." : p
            volume = (id.mount as NSString).lastPathComponent
        }

        private var disk: VolumeID { VolumeID(mount: "", fsType: format, uuid: uuid, size: bytes, share: share) }
        func isSameDisk(as o: SourceRecord) -> Bool { disk.isSameDisk(as: o.disk) }
        /// (The Python tool wrote a folder on the startup disk as seen from /System/Volumes/Data.)
        private var place: Substring {
            var f = folder[...]
            while f.hasPrefix("../") { f = f.dropFirst(3) }
            return f
        }
        func isSameFolder(as o: SourceRecord) -> Bool { place == o.place }
        func isSame(as o: SourceRecord) -> Bool { isSameFolder(as: o) && isSameDisk(as: o) }
    }

    /// One log folder belongs to one source: the files of two disks with the same name must not be mixed.  Returns how
    /// many of the `lines` that are there may be about another disk.
    @discardableResult
    static func checkSourceRecord(_ path: String, source: String, id: VolumeID, owner: Owner? = nil, lines: UInt32 = 0) throws -> UInt32 {
        var now = SourceRecord(source: source, id: id)
        if let d = try? Data(contentsOf: URL(fileURLWithPath: path)), let old = try? JSONDecoder().decode(SourceRecord.self, from: d) {
            let same = old.isSameDisk(as: now)
            if !same || !old.isSameFolder(as: now) {
                let other = same ? "另一个文件夹（\(old.folder == "." ? "整块盘" : old.folder)）" : "另一块盘（\(old.volume)）"
                throw Trouble.fatal("这个记录文件夹是\(other)的拷贝留下的：请换一个目标文件夹")
            }
            return old.unknownLines ?? 0
        }
        now.unknownLines = lines > 0 ? lines : nil
        let enc = JSONEncoder()
        enc.outputFormatting = [.sortedKeys]
        do { try replaceFile(path, Bytes(try enc.encode(now)), owner: owner) } catch { throw Trouble.fatal("写不了拷贝记录 \(path)：\(error)") }
        return lines
    }

    /// What the check found stays with the lists: a later copy that is not told of a check must not forget what is wrong.
    private static func remembered(_ new: CheckFindings?, _ path: String) throws -> CheckFindings? {
        if let f = new {
            let enc = JSONEncoder()
            enc.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
            do { try replaceFile(path, Bytes(try enc.encode(f))) } catch { throw Trouble.fatal("写不了拷贝记录 \(path)：\(error)") }
            return f
        }
        guard Sys.exists(Bytes(text: path)) else { return nil }
        guard let d = try? Data(contentsOf: URL(fileURLWithPath: path)), let f = try? JSONDecoder().decode(CheckFindings.self, from: d) else {
            throw Trouble.fatal("读不了上次的体检结果 \(path)：请重新体检，用新的体检报告再拷")
        }
        return f
    }

    /// Where the copy is.
    private struct Place: Codable { var disk: String; var folder: String; var node: UInt64; var after: UInt32; var made: Bool? }

    /// If the copy is in another place than at the last run, what the lists say about the old one is not taken on trust.
    private func checkPlace() throws {
        let path = file(".place.json")
        do {
            var now = Place(disk: dest.id.name, folder: pathOnVolume(dest.root.text, dest.id), node: UInt64(try Sys.stat(dest.root).st_ino),
                            after: 0, made: dest.isNew ? true : nil)
            if let d = try? Data(contentsOf: URL(fileURLWithPath: path)), let old = try? JSONDecoder().decode(Place.self, from: d) {
                // (the number stays the same when the folder only got another name)
                let same = old.disk == now.disk && (old.folder == now.folder || old.node == now.node)
                now.after = same ? old.after : index.lines
                if same && !dest.isNew { now.made = old.made }
                if now.after > old.after { log("the copy is in another place now: what is there already is compared with the list first") }
            }
            otherPlace = now.after
            madeTop = now.made == true
            let enc = JSONEncoder()
            enc.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
            try replaceFile(path, Bytes(try enc.encode(now)))
        } catch { throw Trouble.fatal("写不了拷贝记录 \(path)：\(error)") }
    }

    /// Large files that version 1.2.1 or older went on with after a stop.
    private static func resumedByOldVersion(_ path: String) -> Set<PathKey> {
        var out = Set<PathKey>()
        guard let d = try? Data(contentsOf: URL(fileURLWithPath: path), options: .alwaysMapped) else { return out }
        let word = Bytes(text: "resuming "), mid = Bytes(text: " at "), of = Bytes(text: " of ")
        d.withUnsafeBytes { b in
            var a = 0
            while a < b.count {
                let e = memchr(b.baseAddress! + a, 0x0A, b.count - a).map { UnsafeRawPointer($0) - b.baseAddress! } ?? b.count
                // "YYYY-MM-DD HH:MM:SS resuming PATH at N of M"
                if e - a > 20 + word.count, b[(a + 20) ..< (a + 20 + word.count)].elementsEqual(word) {
                    let l = Bytes(b[(a + 20 + word.count) ..< e])
                    if let i = l.lastRange(of: of), let j = Bytes(l[..<i.lowerBound]).lastRange(of: mid),
                       !l[i.upperBound...].isEmpty, l[i.upperBound...].allSatisfy({ (0x30 ... 0x39).contains($0) }),
                       l[j.upperBound ..< i.lowerBound].allSatisfy({ (0x30 ... 0x39).contains($0) }) {
                        out.insert(PathKey(Bytes(l[..<j.lowerBound])))
                    }
                }
                a = e + 1
            }
        }
        return out
    }

    /// What the last check found right, or had been right at an earlier one: path in the copy -> line of the manifest and
    /// the beginning of the SHA-256 there.
    private static func readGood(_ path: String) throws -> [PathKey: (line: UInt32, sha: UInt64)] {
        var out: [PathKey: (line: UInt32, sha: UInt64)] = [:]
        try readList(path) { l in
            guard l.count >= 5, l.whole, l.text(0) != "SIZE_DIFF" else { return }      // (that can be the person's work: the source can tell)
            let good = Verifier.right.contains(l.text(0)), sha = shaKey(l.bytes(2))
            out[PathKey(l.path(3))] = good ? l.int(4).flatMap { n in sha.map { (UInt32(clamping: n), $0) } } : nil
        }
        return out
    }

    /// Paths in the copy whose last check found something wrong (or, `good`, nothing wrong), with the line of the
    /// manifest that was checked (0 if an older version did not write it down).
    static func readVerified(_ path: String, good: Bool, missing: Bool = true) throws -> [PathKey: UInt32] {
        var out: [PathKey: UInt32] = [:]
        try readList(path) { l in
            guard l.count >= 4, l.whole else { return }
            let k = PathKey(l.path(3)), s = l.text(0)
            out[k] = s != "GONE" && Verifier.right.contains(s) == good && (missing || s != "MISSING") ? UInt32(clamping: l.int(4) ?? 0) : nil
        }
        return out
    }

    // MARK: what is written down

    public func log(_ m: String) {
        _ = try? logFile.write(Bytes(text: "\(nowText()) \(m)\n"))
        onLog?(m)
    }

    private func err(_ kind: String, _ code: Int32?, _ rel: Bytes, _ why: String = "") throws {
        var b = Bytes(text: "\(nowText())\t\(kind)\t\(code.map(errnoName) ?? "-")\t")
        b += tsvEscape(Bytes(text: why)) + [0x09] + tsvEscape(rel) + [0x0A]
        do { try errors.write(b) } catch { throw Trouble.fatal("写不了拷贝记录 \(errors.path)：\(error)") }
    }

    /// Adds a line to the list of what was copied; returns its place there.
    private func row(_ status: String, size: Int64, mtime: Int64, btime: Int64, ino: UInt64, sha: String, _ rel: Bytes, _ dstRel: Bytes,
                     dstMtime: Double? = nil, bad: Int64 = 0, lack: CopyItem.Lack = [], nsec: Int32 = -1, fork: String? = nil,
                     stamp: Int64 = -1, marks: String? = nil) throws -> (line: UInt32, offset: UInt64) {      // (a line of 1.2.1 has 8 cells)
        var b = Bytes(text: "\(status)\t\(size)\t\(mtime)\t\(btime)\t\(ino)\t\(sha)\t")
        b += tsvEscape(rel) + [0x09] + tsvEscape(dstRel)
        b += Bytes(text: "\t\(dstMtime.map(Self.dateCell) ?? "-")\t\(bad)\t\(lack.text)\t\(nsec)\t\(fork ?? "-")\t\(stamp)\t\(marks ?? "-")\t-\n")
        return try appendRow(b)
    }

    private static func dateCell(_ t: Double) -> String { String(format: "%.3f", t) }
    private static func day(_ t: Double) -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd"
        return f.string(from: Date(timeIntervalSince1970: t))
    }

    private func appendRow(_ b: Bytes) throws -> (line: UInt32, offset: UInt64) {
        do {
            let at = try manifest.write(b)
            index.lines += 1
            return (index.lines, at)
        } catch { throw Trouble.fatal("写不了拷贝清单 \(manifest.path)：\(error)") }
    }

    /// The cells of an item's line, as they are written there.
    private func cells(_ it: CopyItem) throws -> [Bytes] {
        if let c = try? listCells(manifest.fd, at: it.offset), c.count >= 8 { return c }
        throw Trouble.fatal("拷贝清单被别的程序改过了：\(manifest.path)")
    }

    /// The SHA-256 of an item's content; nil if its line has none.
    private func sha(of it: CopyItem) throws -> String? {
        let s = try cells(it)[5]
        return s.count == 64 ? s.text : nil
    }

    /// What the list says about the tags and the comment of an item's copy.
    private func marks(of it: CopyItem) throws -> String {
        let c = try cells(it)
        return c.count > 14 ? c[14].text : FinderMarks.unknown
    }

    /// Writes an item's line again, with what is known about it by now: the last line of a path counts.
    private func rewrite(_ it: CopyItem, as rel: Bytes? = nil, to dstRel: Bytes? = nil, fork: String? = nil, marks: String? = nil) throws -> CopyItem {
        let was = try cells(it)
        var c = Array(was[..<8])
        if it.btime != 0 { c[3] = Bytes(text: "\(it.btime)") }
        if it.ino != 0 { c[4] = Bytes(text: "\(it.ino)") }
        if let r = rel { c[6] = tsvEscape(r) }
        if let d = dstRel { c[7] = tsvEscape(d) }
        c += [it.dstMtime == 0 ? "-" : Self.dateCell(it.dstMtime), "\(it.bad)", it.lack.text, "\(it.nsec)",
              fork ?? (was.count > 12 ? was[12].text : "-"), "\(it.stamp)", marks ?? (was.count > 14 ? was[14].text : FinderMarks.unknown),
              "\(it.copyLine)"].map { Bytes(text: $0) }
        let at = try appendRow(Bytes(c.joined(separator: [0x09])) + [0x0A])
        var n = it
        n.made = it.copyLine
        n.line = at.line
        n.offset = at.offset
        return n
    }

    private func count(_ f: (inout CopyStats) -> Void) { lock.lock(); f(&_stats); lock.unlock() }
    private func setCurrent(_ rel: Bytes) { lock.lock(); _current = rel; lock.unlock() }

    private func progress(force: Bool = false) {
        guard force || monotonic() - lastProgress >= 1 else { return }
        if force { progressLock.lock() } else if !progressLock.try() { return }
        defer { progressLock.unlock() }
        let now = monotonic()
        lastProgress = now
        autoreleasepool {
            let s = stats, cur = current
            onProgress?(s, cur)
            guard force || now - lastProgressFile >= 5 else { return }
            lastProgressFile = now
            let el = now - t0
            var d: [String: Any] = (try? JSONSerialization.jsonObject(with: JSONEncoder().encode(s))) as? [String: Any] ?? [:]
            d["elapsed_s"] = Int(el)
            d["current"] = cur
            d["updated"] = nowText()
            d["avg_MBps"] = el > 0 ? Double(s.bytesCopied) / 1e6 / el : 0
            d["speed"] = pacer?.describe ?? "full"
            if let data = try? JSONSerialization.data(withJSONObject: d) { try? replaceFile(file(".progress.json"), Bytes(data)) }
        }
    }

    // MARK: the state of every item

    /// Takes back what the counters say about an item, before it is tried (again).
    private func forget(_ rel: Bytes) {
        let key = PathKey(rel)
        guard var it = index[key], it.kind != .none else { return }
        count { s in
            func less(_ v: inout Int) { v = max(v - 1, 0) }
            func less(_ v: inout UInt64, _ n: Int64) { v -= min(v, UInt64(max(n, 0))) }
            switch it.kind {
            case .new: less(&s.filesCopied); less(&s.bytesCopied, it.size)
            case .kept: less(&s.filesSkipped); less(&s.bytesSkipped, it.size)
            case .damaged: less(&s.filesDamaged); less(&s.bytesCopied, it.size); less(&s.bytesBad, it.bad)
            case .failed: less(&s.filesFailed)
            case .link: less(&s.symlinks)
            case .dirBad: less(&s.dirsFailed)
            case .none: break
            }
        }
        it.kind = .none
        index.set(key, it)
    }

    private func mark(_ rel: Bytes, _ dstRel: Bytes, _ kind: CopyItem.Kind, _ item: CopyItem) {
        forget(rel)
        var it = item
        it.kind = kind
        it.seen = pass
        index.put(rel, dstRel, it)
        if places != nil, it.status.isInCopy { places![placeKey(dstRel)] = PathKey(rel) }
        if byNumber != nil, it.ino != 0, it.status == .ok { byNumber![it.ino] = PathKey(rel) }
        count { s in
            func more(_ v: inout UInt64, _ n: Int64) { v = plus(v, UInt64(max(n, 0))) }
            switch kind {
            case .new: s.filesCopied += 1; more(&s.bytesCopied, it.size)
            case .kept: s.filesSkipped += 1; more(&s.bytesSkipped, it.size)
            case .damaged: s.filesDamaged += 1; more(&s.bytesCopied, it.size); more(&s.bytesBad, it.bad)
            case .failed: s.filesFailed += 1
            case .link: s.symlinks += 1
            case .dirBad: s.dirsFailed += 1
            case .none: break
            }
        }
        if ![.failed, .damaged, .dirBad].contains(kind) { detail[rel] = nil }
    }

    /// An item that could not be copied (this time).
    private func fail(_ rel: Bytes, _ dstRel: Bytes, _ status: String, _ kind: String, _ code: Int32?, _ why: String = "",
                      _ st: stat? = nil, folder: Bool = false) throws {
        try err(kind, code, rel, why)
        let size = folder ? -1 : st?.bytes ?? -1
        let at = try row(status, size: size, mtime: st?.modified ?? 0, btime: st?.created ?? 0, ino: UInt64(st?.st_ino ?? 0), sha: "-", rel, dstRel)
        var it = CopyItem(status: CopyItem.Status(status), size: size, mtime: st?.modified ?? 0, btime: st?.created ?? 0, at: at)
        it.ino = UInt64(st?.st_ino ?? 0)
        mark(rel, dstRel, folder ? .dirBad : .failed, it)
        detail[rel] = (status, [code.map(errorText) ?? "", why].filter { !$0.isEmpty }.joined(separator: "；"))
    }

    /// Something that the source does not show any more.  If it could not be copied before, that stays a problem: nobody
    /// knows whether it was deleted or whether the damage has become worse.  Only a file that was being written to is
    /// taken for one that has been deleted since, and what the person says they have deleted.  And what only got another name has
    /// come up under that one.
    private func gone(_ rel: Bytes, _ dstRel: Bytes) throws {
        let key = PathKey(rel)
        guard let it = index[key], it.status.isBad, !it.status.isWritten else { return }
        let word = try cells(it)[0].text
        if word == Self.overwrittenInCopy { return try wrongInCopy(rel) }      // for as long as that lies there
        guard opt.forgetGone || isLeftOut(rel) || hasNewName(it) || word == "FAILED_CHANGED" else {
            return detail[rel] = ("GONE_UNCOPIED", "上次没拷成，这次原盘上看不到它了")
        }
        if let o = index.copy(key), try look(dest.root.child(dstRel), dstRel, o)?.whose == .ours {
            // a version from before lies there: a check has to know of it again
            forget(rel)
            detail[rel] = nil
            return index.put(rel, dstRel, try rewrite(o))
        }
        try settle(key, rel, dstRel)
    }

    /// Nobody has to look for it any more, neither the next run nor a check.
    private func settle(_ key: PathKey, _ rel: Bytes, _ dstRel: Bytes) throws {
        forget(rel)
        _ = try row("GONE", size: -1, mtime: 0, btime: 0, ino: 0, sha: "-", rel, dstRel)
        detail[rel] = nil
        index.remove(key)
    }

    /// At the end of a run: has it come to this file or folder under another name?
    private func hasNewName(_ it: CopyItem) -> Bool {
        guard hasNumbers, it.ino != 0, let all = others else { return false }
        return it.status == .dirBad ? isAmong(folders, Ident(number: it.ino, size: -1, date: it.btime))
            : it.size > 0 && isAmong(all, Ident(number: it.ino, size: it.size, date: it.mtime))
    }

    private static let overwrittenInCopy = "OVERWRITTEN_IN_COPY"

    /// The check says that this holds other files' data now; it is left out.  A copy of it that was made before does too.
    private func wrongInCopy(_ rel: Bytes) throws {
        let key = PathKey(rel), dstRel = index.dstRel(key, rel), word = Self.overwrittenInCopy
        guard let it = index[key], index.copy(key) != nil || it.status == .failed else { return }
        let known = try cells(it)[0].text == word
        guard index.copy(key) != nil, try dest.look(dest.root.child(dstRel))?.kind == S_IFREG else {
            if known { try settle(key, rel, dstRel) }             // the person has deleted it
            return
        }
        let why = "体检说它的内容已被别的文件覆盖；拷贝里有体检以前拷的一份，里面多半是别的文件的内容"
        if known { mark(rel, dstRel, .failed, it); detail[rel] = (word, why) } else { try fail(rel, dstRel, word, "overwritten_in_copy", nil, why) }
    }

    private func note(_ kind: String, _ rel: Bytes, _ why: String, code: Int32? = nil) throws {
        let n = Note(kind: kind, rel: rel), old = notes[n]
        if old == why { return }
        if old == nil || kind == "kept_aside" { try err(kind, code, rel, why) }
        notes[n] = kind == "kept_aside" && old != nil ? old! + "；" + why : why
    }

    /// What could not be brought along with something that is in the copy otherwise, and why.
    private struct Lacking {
        var kinds: CopyItem.Lack = []
        var attributes = "", dates = "", marks = ""
        var fork: String?                  // the SHA-256 of the resource fork, if there is one
        var given: String?                 // for the list: tags and comment, if anybody has looked
        var differ = false                 // the person has given others to the copy
    }

    /// Puts that on the list, or takes it off again.  It is said at every run for as long as it is so.
    private func tell(_ rel: Bytes, _ l: Lacking, _ st: stat) {
        func set(_ kind: String, _ why: String?) { notes[Note(kind: kind, rel: rel)] = why }
        let lost = l.kinds.contains(.unread), alone = detail[rel].map { $0.status == "FAILED_XATTR" } ?? true
        if alone { detail[rel] = lost ? ("FAILED_XATTR", l.attributes) : nil }
        set("xattr", l.kinds.contains(.refused) || (lost && !alone) ? l.attributes : nil)
        let far = [("修改", st.st_mtimespec), ("创建", st.st_birthtimespec)].filter { !dest.canStore(date: $0.1.seconds) }
            .map { "它的\($0.0)日期 \(Self.day($0.1.seconds)) 在目标盘的格式里存不下，存成了最接近的日期" }
        set("dates", l.kinds.contains(.dates) ? l.dates : far.isEmpty ? nil : far.joined(separator: "；"))
        set("flags", l.kinds.contains(.marks) ? l.marks : nil)
        set("marks_differ", l.differ ? "拷贝里的标签或注释和原盘上的不一样：留着拷贝里的" : nil)
        let key = PathKey(rel)
        if l.kinds.isDisjoint(with: [.unread, .refused]) ? withoutXattrs.remove(key) != nil : withoutXattrs.insert(key).inserted {
            count { $0.xattrFailed = withoutXattrs.count }
        }
    }

    // MARK: what lies where in the copy

    /// For every place in the copy the path on the source whose copy lies there.  Made when it is first asked for.
    private var places: [PathKey: PathKey]?

    private func placeKey(_ dstRel: Bytes) -> PathKey { PathKey(Bytes(text: dest.nameKey(dstRel))) }

    /// Goes through the lines that say where something is now (`all`: or that say anything else that counts).
    private func eachPlace(all: Bool = false, _ f: (PathKey, Bytes, Bytes) throws -> Void) throws {
        let end = index.lines
        try readList(manifest.path) { l in
            guard l.count >= 8, l.whole, l.number <= end else { return }
            let rel = l.path(6), k = PathKey(rel)
            if (all ? index[k] : index.copy(k))?.line == UInt32(clamping: l.number) { try f(k, rel, l.path(7)) }
        }
    }

    /// The path under which a file of this number was copied in this run.  Made when it is first asked for.
    private var byNumber: [UInt64: PathKey]?

    /// The file that this is the copy of has another name now, and the same content lies in the copy under that one.  (It was written just now,
    /// and nobody has checked it yet: that is done here.)
    private func isElsewhere(_ it: CopyItem) throws -> Bool {
        guard hasNumbers, it.ino != 0 else { return false }
        if byNumber == nil { byNumber = index.copiedNumbers() }
        guard let k = byNumber![it.ino], k != handling, let i = index[k], i.status == .ok, i.seen != 0, i.size == it.size, i.line != it.line else { return false }
        guard let d = try sha(of: i), try sha(of: it) == d else { return false }
        return try dest.hasContent(dest.root.child(tsvUnescape(cells(i)[7])), d)
    }

    /// All of this file is in the copy, under the name that it has on the source now.
    private func isWhole(_ id: Ident) -> Bool {
        guard hasNumbers, id.number != 0, id.size > 0 else { return false }
        if byNumber == nil { byNumber = index.copiedNumbers() }
        guard let k = byNumber![id.number], let i = index[k], i.status == .ok, i.seen != 0 else { return false }
        return isAmong([Ident(number: i.ino, size: i.size, date: i.mtime)], id)
    }

    /// With the date that it has in the list, or with the one that it has now because the time zone of the Mac is another one.
    private func isAmong(_ all: Set<Ident>, _ i: Ident) -> Bool {
        if all.contains(i) { return true }
        guard let z = shift, case let (d, over) = i.date.addingReportingOverflow(z), !over else { return false }
        return all.contains(Ident(number: i.number, size: i.size, date: d))
    }

    private func owner(of dstRel: Bytes) throws -> PathKey? {
        if places == nil {
            var m: [PathKey: PathKey] = [:]
            try eachPlace { m[placeKey($2)] = $0 }
            places = m
        }
        return places![placeKey(dstRel)]
    }

    /// Something in the copy got another name.  If this copier has put it there for another path than the one in hand, it
    /// is still the copy of that one: the list says now where it is.
    private func follow(_ was: Bytes, _ now: Bytes) throws {
        guard try dest.look(dest.root.child(now))?.kind == S_IFDIR else {
            if let k = try owner(of: was), k != handling { try k == newFolder ? setApart(k, now) : move(k, to: now) }
            return
        }
        let top = Array((dest.nameKey(was) + "/").utf8), depth = was.split(separator: 0x2F).count
        var below: [(PathKey, Bytes)] = []
        try eachPlace { k, _, d in
            if dest.nameKey(d).utf8.starts(with: top) {
                below.append((k, now.child(Bytes(d.split(separator: 0x2F).dropFirst(depth).joined(separator: [0x2F])))))
            }
        }
        for (k, d) in below { try move(k, to: d) }
    }

    /// The source has a folder with the path of this file now, and the list has lines about folders too.  So the copy goes by its new name
    /// there from now on: as that of a file that the source does not have any more.
    private func setApart(_ k: PathKey, _ d: Bytes) throws {
        guard let it = index.copy(k) else { return }
        let c = try cells(it), rel = tsvUnescape(c[6]), new = rel.folder.child(d.lastName), last = index[k]
        guard index[PathKey(new)] == nil else { return try move(k, to: d) }
        let moved = try rewrite(it, as: new, to: d)
        _ = try row("TAKEN", size: -1, mtime: 0, btime: 0, ino: 0, sha: "-", rel, tsvUnescape(c[7]))
        index.take(k)
        if let l = last, l.line != it.line { index.put(rel, tsvUnescape(try cells(l)[7]), try rewrite(l)) }       // what was said since, about the folder say
        index.put(new, d, moved)
        places?[placeKey(d)] = PathKey(new)
    }

    private func move(_ k: PathKey, to d: Bytes) throws {
        guard let it = index.copy(k) else { return }
        let rel = tsvUnescape(try cells(it)[6]), moved = try rewrite(it, to: d)
        if index[k]?.line == it.line { index.put(rel, d, moved) } else {
            index.setCopy(k, moved)
            if let failed = index[k], failed.status != .dirBad { index.put(rel, d, try rewrite(failed, to: d)) }       // that stays the last word about it
        }
        places?[placeKey(d)] = k
    }

    /// The copy of the path in hand takes a place where the same content lies: it is not the copy of another path any more.
    private func takeOver(_ dstRel: Bytes) throws {
        guard let k = try owner(of: dstRel), k != handling, let it = index.copy(k) else { return }
        let rel = tsvUnescape(try cells(it)[6])
        forget(rel)
        _ = try row("TAKEN", size: -1, mtime: 0, btime: 0, ino: 0, sha: "-", rel, dstRel)
        index.take(k)
    }

    // MARK: the source disk

    private func nap(_ seconds: Double) throws {
        let end = monotonic() + seconds
        while true {
            if stop.isSet || halt.isSet { throw Trouble.stopped }
            progress()
            let left = end - monotonic()
            if left <= 0 { return }
            Thread.sleep(forTimeInterval: min(left, 0.25))
        }
    }

    /// Is the disk that the copy began with mounted in its place?
    private func sourceHere() -> Bool {
        guard let (v, node) = try? io.volume(of: src) else { return false }
        return v.mount == srcID.mount && v.isSameDisk(as: srcID) && (!node.hasPrefix("/dev/") || io.nodeExists(node))
    }

    private func needSource() throws { if !sourceHere() { throw Trouble.gone } }

    /// This place could be read: later it can tell whether the disk still answers.
    private func remember(_ path: Bytes, _ at: UInt64, _ n: Int) {
        guard n > 0 else { return }
        let new = (path: path, at: at & ~0x3FFF, n: min(n, 0x4000))
        if let l = readable.last, l.path == path, at >= l.at, at - l.at < 64 << 20 { readable[readable.count - 1] = new } else {
            readable.append(new)
            if readable.count > 8 { readable.removeFirst() }
        }
    }

    /// Does the disk itself still answer, and not only the memory of macOS?  nil: there is no place to try that.
    private func answers() -> Bool? {
        var none = true
        for p in readable.reversed() {
            switch io.answers(p.path, at: p.at, p.n) {
            case true?: return true
            case false?: none = false
            case nil: break
            }
        }
        return none ? nil : false
    }

    /// After an error, before it is taken for a bad spot or a bad folder: is the disk still there?  One that was just pulled
    /// out looks mounted for a moment more.  `certain`: wait for as long as that can last, whatever the disk answers.
    /// Throws `.gone` if it is not there; false: it is mounted, but nothing at all can be read - to be tried again.
    private func settled(certain: Bool = false) throws -> Bool {
        let t = monotonic()
        try needSource()
        var alive = answers()
        if certain || alive != true || t - troubleAt > 15 {
            while case let left = timing.settle - (monotonic() - t), left > 0 {
                try nap(min(left, 0.25))
                try needSource()
            }
            if alive == false { alive = answers() }
        }
        troubleAt = monotonic()
        if alive != false { silent = 0; return true }
        silent += 1
        log("the source disk looks mounted, but nothing can be read from it (\(silent))")
        if silent >= 20 { throw Trouble.fatal("源盘还接着，可是什么都读不出来了：请把它拔下来重新接上，再接着拷") }
        return false
    }

    /// Before every piece of work on the source: stop, pause and pacing, and once a second whether the disk is there.
    private func gate() throws {
        if stop.isSet || halt.isSet { throw Trouble.stopped }
        pacer?.tick()
        if stop.isSet || halt.isSet { throw Trouble.stopped }
        if monotonic() - seenAt > 1 {
            if !sourceHere() { try waitForSource("at \(current)") }
            seenAt = monotonic()
        }
    }

    private func waitForSource(_ why: String) throws {
        count { $0.outages += 1; $0.waiting = true }
        defer { count { $0.waiting = false } }
        log("SOURCE DISK GONE (\(why)) - waiting for \(srcID.mount) to come back; the copy then goes on by itself")
        progress(force: true)
        let t = monotonic()
        var said = t, since: Double?, without: Double?, other = false, there: (mount: String, since: Double)?
        while true {
            try nap(timing.poll)
            let now = monotonic()
            if sourceHere(), (try? io.list(src)) != nil {       // it must really answer
                since = since ?? now
                without = nil
                if now - since! >= timing.backFor { break }
            } else {
                since = nil
                without = diskWithoutFolder() ? without ?? now : nil
                if let w = without, now - w >= timing.folder { throw Trouble.fatal("硬盘接着，可是要拷的文件夹不在了：\(opt.source)") }
                if !other, anotherInPlace() {
                    other = true
                    log("another disk is at \(srcID.mount); still waiting for the one this copy began with")
                }
                if let m = elsewhere() {
                    if there?.mount != m {
                        there = (m, now)
                        log("the source disk is mounted as \(m) now")
                    }
                    if now - there!.since >= timing.folder {
                        movedTo = m
                        throw Trouble.fatal("要拷的盘换了名字或位置，现在是“\(m)”：接着拷就行，拷好的不用重来")
                    }
                } else { there = nil }
            }
            progress()
            if now - said >= 600 { said = now; log("still waiting for the source disk (\(Int(now - t)) s)") }
        }
        seenAt = monotonic()
        silent = 0
        log("the source disk is back after \(Int(monotonic() - t)) s - going on")
    }

    /// The disk is in its place, but the folder that was to be copied is not on it any more: moved, or got another name.
    private func diskWithoutFolder() -> Bool {
        guard opt.source != srcID.mount, let (v, _) = try? io.volume(of: Bytes(text: srcID.mount)), v.mount == srcID.mount,
              v.isSameDisk(as: srcID) else { return false }
        do { _ = try io.lstat(src); return false } catch { return [ENOENT, ENOTDIR].contains((error as? SysError)?.code) }
    }

    private func anotherInPlace() -> Bool {
        guard let (v, _) = try? io.volume(of: src) else { return false }
        return v.mount == srcID.mount && !v.isSameDisk(as: srcID)
    }

    /// Where the disk is mounted, if not in its place any more: it was given another name, or macOS has given it one when it came back.
    private func elsewhere() -> String? {
        guard let u = srcID.uuid, let m = mountPoints(ofDisk: u).subtracting(copiesOfSource).subtracting([srcID.mount]).min(),
              (try? io.list(Bytes(text: m))) != nil else { return nil }
        return m
    }

    /// `f` reads something of the source.  If it fails because the disk is gone: wait for the disk, then again.  Another
    /// error of the disk has to happen three times.
    private func onSource<T>(_ why: @autoclosure () -> String, _ f: () throws -> T) throws -> T {
        var failed = 0
        while true {
            try gate()
            do {
                return try f()
            } catch let e as SysError {
                do {
                    if Self.passingErrors.contains(e.code) { failed += 1 } else if Self.diskErrors.contains(e.code) {
                        if try settled() { failed += 1 }
                    } else {
                        try needSource()
                        throw e
                    }
                } catch Trouble.gone {
                    try waitForSource(why())
                    failed = 0
                }
                if failed > 2 { throw e }
                try nap(timing.retry * Double(failed))
            }
        }
    }

    // MARK: reading

    struct Bad { var offset: UInt64; var length: Int; var code: String }

    /// An open file of the source that can be opened again after the disk was away.
    private final class SourceFile {
        let io: SourceIO, path: Bytes, rel: Bytes, st: stat, big: Bool
        private(set) var fd: Int32 = -1
        /// Changed in some way while it was being read, though size and date are the same (only if the disk tells that).
        private(set) var touched = false

        init(_ io: SourceIO, _ path: Bytes, _ rel: Bytes, _ st: stat, big: Bool) throws {
            self.io = io; self.path = path; self.rel = rel; self.st = st; self.big = big
            try reopen()
        }

        deinit { close() }

        func reopen() throws {
            let n = try io.open(path)
            do { try same(try io.fstat(n)) } catch { Darwin.close(n); throw error }
            if big { _ = fcntl(n, F_NOCACHE, 1) }
            close()
            fd = n
        }

        /// Having read all of it: is it still the same file as before?
        func same(tellsChanges: Bool) throws {
            let s = try io.fstat(fd)
            try same(s)
            guard tellsChanges else { return }
            let (a, b) = (s.st_ctimespec, st.st_ctimespec)
            touched = a.tv_sec != b.tv_sec || a.tv_nsec != b.tv_nsec
            if let p = try? io.lstat(path), p.st_ino != st.st_ino { throw Trouble.changed("它的位置上现在是另一个文件") }
        }

        private func same(_ s: stat) throws {
            if s.st_size != st.st_size || abs(s.st_mtimespec.seconds - st.st_mtimespec.seconds) > 0.02 {
                throw Trouble.changed("大小 \(st.st_size) → \(s.st_size)，修改时间 \(dateText(st.st_mtimespec.seconds)) → \(dateText(s.st_mtimespec.seconds))")
            }
        }

        func read(_ at: UInt64, _ n: Int) throws -> Bytes {
            try Bytes(unsafeUninitializedCapacity: n) { b, count in
                count = n == 0 ? 0 : try io.pread(fd, b.baseAddress!, n, at)
            }
        }

        func close() { if fd >= 0 { Darwin.close(fd); fd = -1 } }
        /// A read hangs in it: it must not be closed under it.
        func abandon() { fd = -1 }
    }

    /// `f` reads from an open file, until it does not say nil.  While the disk is away this waits, and opens the file again.
    private func reading<T>(_ s: SourceFile, _ at: UInt64, _ f: () throws -> T?) throws -> T {
        while true {
            try gate()
            do {
                if let r = try f() { return r }
            } catch Trouble.gone {
                try waitForSource("while reading \(s.rel.text) at \(at)")
                try onSource("while opening \(s.rel.text) again") { try s.reopen() }
            }
        }
    }

    /// Reads `length` bytes (fewer only at the end of the file) and says which of them are zeros because they could not
    /// be read.  What cannot be read because the disk is away never becomes zeros.
    private func readBlock(_ f: SourceFile, _ offset: UInt64, _ length: Int) throws -> (Bytes, [Bad]) {
        try reading(f, offset) { try readOnce(f, offset, length) }
    }

    /// nil: nothing at all could be read from the disk for a moment.
    private func readOnce(_ f: SourceFile, _ offset: UInt64, _ length: Int) throws -> (Bytes, [Bad])? {
        func good(_ d: Bytes) -> (Bytes, [Bad]) { remember(f.path, offset, d.count); return (d, []) }
        do { return good(try f.read(offset, length)) } catch is SysError {}
        if try !settled() { return nil }
        do {
            try f.reopen()                                        // a descriptor from before a short absence fails for ever
            return good(try f.read(offset, length))
        } catch is SysError { try needSource() }

        var out = Bytes(), bad: [Bad] = [], consecutive = 0, pos = offset
        out.reserveCapacity(length)
        let end = offset + UInt64(length)
        func zeros(_ at: UInt64, _ n: Int, _ code: String) {
            out += Bytes(repeating: 0, count: n)
            if let l = bad.last, l.offset + UInt64(l.length) == at, l.code == code { bad[bad.count - 1].length += n }
            else { bad.append(Bad(offset: at, length: n, code: code)) }
        }
        while pos < end {
            let n = Int(min(UInt64(Self.small), end - pos)), hopeless = consecutive >= 20     // 5 MiB in a row: one try each from here on
            var piece: Bytes?, code = "", atEnd = false
            for attempt in 0 ..< (hopeless ? 1 : 3) {
                do { piece = try f.read(pos, n); break } catch let e as SysError {
                    code = e.name
                    try nap(hopeless ? 0 : timing.retry * Double(attempt + 1))
                    try needSource()
                }
            }
            if let p = piece {
                consecutive = 0
                atEnd = p.count < n
                out += p
            } else if hopeless { zeros(pos, n, code) } else {
                consecutive += 1
                var q = pos                                       // finer: save what can be read inside these 256 KiB
                while q < pos + UInt64(n) {
                    let m = Int(min(UInt64(Self.tiny), pos + UInt64(n) - q))
                    try nap(0)                                    // a failing disk may need seconds for each of these
                    do {
                        let t = try f.read(q, m)
                        out += t
                        if t.count < m { atEnd = true; break }
                    } catch let e as SysError { zeros(q, m, e.name) }
                    q += UInt64(m)
                }
                try needSource()
            }
            if atEnd { break }
            pos += UInt64(n)
        }
        if !bad.isEmpty, try !settled(certain: true) { return nil }      // zeros only if the disk was there all the time
        try needSource()
        return (out, bad)
    }

    /// Can anything be read at one of these places?
    private func probe(_ f: SourceFile, _ places: [UInt64]) throws -> Bool {
        try reading(f, places.first ?? 0) {
            for at in places {
                try nap(0)
                if let d = try? f.read(at, Self.small) { remember(f.path, at, d.count); return true }
            }
            return try settled(certain: true) ? false : nil
        }
    }

    // MARK: whose is what lies there

    private enum Whose {
        case ours                                                 // as this copier left it
        case theirs                                               // it was right once; the person has worked on it since
        case unknown                                              // was there before, or is what a crash has left
        case unreadable                                           // nobody can tell: the disk with the copy does not give all of it
    }

    /// Was this copy found right by a check after it was made?
    private func wasRight(_ dstRel: Bytes, _ it: CopyItem) throws -> Bool {
        if verifiedGood == nil { verifiedGood = try Self.readGood(verifiedPath) }
        guard it.line > otherPlace, let g = verifiedGood![PathKey(dstRel)], g.line == it.copyLine else { return false }
        return try shaKey(cells(it)[5]) == g.sha
    }

    /// Whoever works on a file gives it another date.  An accident - the disk of the copy loses something, its tables get mixed up -
    /// does not.
    private func hasNewDate(_ s: stat, _ it: CopyItem) -> Bool { !dest.sameDate(s.st_mtimespec.seconds, it.dstMtime) }

    /// Is the content of a file in the copy the one in the list?  nil: it cannot be read.  (An answer is remembered: with a large
    /// file that takes its time.)
    private func isAsWritten(_ p: Bytes, _ s: stat, _ it: CopyItem) throws -> Bool? {
        let of = [Int64(bitPattern: UInt64(s.st_ino)), s.bytes, Int64(s.st_mtimespec.tv_sec), Int64(s.st_mtimespec.tv_nsec),
                  Int64(s.st_ctimespec.tv_sec), Int64(s.st_ctimespec.tv_nsec), Int64(it.copyLine)]
        let k = PathKey(p)
        if let j = judged[k], j.of == of { return j.same }
        let c = try sha(of: it).map { try dest.compare(p, $0) } ?? .other
        if c == .unreadable { return nil }
        judged[k] = (of, c == .same)
        return c == .same
    }

    /// Has a file in the copy the resource fork that the list says?  (A font, say, can have all that it is in there.)
    private func hasFork(_ p: Bytes, _ it: CopyItem) throws -> Bool {
        let c = try cells(it)
        guard c.count > 12, c[12].count == 64 else { return true }
        return (try? Sys.xattrIfAny(p, Self.resourceFork)).map { Bytes(text: sha256Hex($0)) } == c[12]
    }

    /// What is at `dp`, and whose it is.  `it`: what the list says about the copy there.
    private func look(_ dp: Bytes, _ dstRel: Bytes, _ it: CopyItem?) throws -> (whose: Whose, what: stat)? {
        guard let s = try dest.look(dp) else { return nil }
        guard let i = it else { return (.unknown, s) }
        if i.status == .symlink {
            guard s.kind == S_IFLNK else { return (.unknown, s) }
            guard let target = try? Sys.readlink(dp) else { return (.unreadable, s) }
            let same = try sha256Hex(target) == sha(of: i)
            return (try same ? .ours : wasRight(dstRel, i) ? .theirs : .unknown, s)
        }
        guard s.kind == S_IFREG, i.status.isWritten else { return (.unknown, s) }
        let fits = i.sizeInCopy == nil || s.bytes == i.sizeInCopy
        // Size and date are enough for a whole copy, because only what was read without any error is one.  (Before it makes room for
        // another one it is read: see `finish`.)
        if fits && i.status == .ok && i.line > otherPlace && !hasNewDate(s, i) { return (.ours, s) }
        let worked = try s.st_size > 0 && s.bytes >= i.sizeInCopy ?? 0 && hasNewDate(s, i) && wasRight(dstRel, i)
        guard fits || worked else { return (.unknown, s) }
        switch try isAsWritten(dp, s, i) {
        case true?: return (.ours, s)
        case false?: return (worked ? .theirs : .unknown, s)
        case nil: return (.unreadable, s)
        }
    }

    private static func isFinders(_ p: Bytes, _ s: stat) -> Bool { p.lastName == finderNotes && s.kind == S_IFREG && s.st_size > 0 }

    /// The person's own version stays.  The list says so, and from now on a check leaves it alone.
    private func keepTheirs(_ rel: Bytes, _ dstRel: Bytes, _ st: stat, _ s: stat, _ why: String = Copier.yours) throws {
        let date = s.st_mtimespec.seconds, nsec = Int32(st.st_mtimespec.tv_nsec)
        let at = try row("YOURS", size: st.bytes, mtime: st.modified, btime: st.created, ino: UInt64(st.st_ino), sha: "-", rel, dstRel, dstMtime: date, nsec: nsec)
        var it = CopyItem(status: .yours, size: st.bytes, mtime: st.modified, btime: st.created, dstMtime: date, at: at)
        it.nsec = nsec
        it.ino = UInt64(st.st_ino)
        mark(rel, dstRel, .kept, it)
        try sayTheirs(rel, why)
    }

    private static let yours = "这一份是你改过或换过的：保持你的样子"

    private func sayTheirs(_ rel: Bytes, _ why: String = Copier.yours) throws {
        if rel.lastName == Self.finderNotes { return }            // that was Finder
        count { $0.changedInCopy += 1 }
        try note("changed_in_copy", rel, why)
    }

    /// The person has worked on a copy that was not whole.  Is there still nothing where something was missing?  (A program that writes
    /// a rating or a number into a film does not make it whole.)
    private func isOpen(_ dp: Bytes, _ s: stat, _ got: Got, _ size: Int64, _ less: Int64) throws -> Bool {
        if less > 0 || Int64(got.bytes) < size, s.bytes < size + less { return true }
        return try dest.hasZeros(dp, s.bytes, got.ranges, moved: s.bytes - size)
    }

    /// The copy of an earlier run stays: make its line the last one of the path again.
    private func keepOlder(_ rel: Bytes, _ dstRel: Bytes, _ old: CopyItem) throws {
        let whole = old.status == .ok
        mark(rel, dstRel, whole ? .kept : .damaged, index[PathKey(rel)]?.line == old.line ? old : try rewrite(old))
        if !whole { detail[rel] = (old.status.text, Self.lacks(old)) }
    }

    /// What is wrong with a copy that is not whole.
    private static func lacks(_ it: CopyItem) -> String {
        if it.status == .shrunk {
            return "以前没能完整拷下来，那时它有 \(humanBytes(plus(UInt64(max(it.size, 0)), UInt64(max(it.bad, 0)))))；现在原盘上只剩 \(humanBytes(UInt64(max(it.size, 0))))"
        }
        return "\(it.bad < 0 ? "一部分" : "\(it.bad)") / \(it.size) 字节读不出，" + (it.status == .short ? "拷贝比原来短" : "已用零补上")
    }

    // MARK: one file

    private struct Got {
        var digest = "", bytes: UInt64 = 0, bad: [Bad] = [], head = Bytes()
        var ranges: [Range<UInt64>] { bad.map { $0.offset ..< $0.offset + UInt64($0.length) } }
        var badBytes: Int64 { bad.reduce(0) { $0 + Int64($1.length) } }
    }

    /// How far both dates of a file have moved, if exFAT dates without a time zone can have done that by themselves,
    /// because the time zone of the Mac is another one now.
    private func step(_ it: CopyItem, _ st: stat) -> Int64? {
        let (d, a) = st.modified.subtractingReportingOverflow(it.mtime), (c, b) = st.created.subtractingReportingOverflow(it.btime)
        guard !xattrNative, !a, !b, d != 0, d % 900 == 0, (-93_600 ... 93_600).contains(d), (d - 1 ... d + 1).contains(c) else { return nil }
        return d
    }

    /// The date of this line, or the one that it has now because the time zone of the Mac is another one (its creation date shows
    /// that): the later of the two.  What may be older is not taken for newer.
    private func dateNow(_ it: CopyItem, _ st: stat) -> Int64 {
        let (d, a) = st.created.subtractingReportingOverflow(it.btime)
        guard let z = shift, z > 0, !a, (z - 2 ... z + 2).contains(d), case let (t, b) = it.mtime.addingReportingOverflow(z), !b else { return it.mtime }
        return t
    }

    /// Is this still the version that was copied?  (A step of the dates counts once a file has proved it by its content.)
    private func isSameVersion(_ it: CopyItem, _ st: stat) -> Bool {
        guard it.size == st.bytes, !hadOtherName(it, st) else { return false }
        if it.mtime == st.modified { return (!exactDates || it.nsec < 0 || Int(it.nsec) == st.st_mtimespec.tv_nsec) && !isAnother(it, st) }
        return shift != nil && step(it, st) == shift
    }

    /// Another file has the name now: one that was put in its place, or that was numbered anew.  Or a program has saved it anew.
    /// (An empty file has no number of its own on exFAT.)
    private func hasOtherNumber(_ it: CopyItem, _ st: stat) -> Bool {
        hasNumbers && st.st_size > 0 && it.size > 0 && it.ino != 0 && st.st_ino != 0 && it.ino != UInt64(st.st_ino)
    }

    /// This is the file that had another name before: pictures of a sequence that were numbered anew have the same size, and
    /// often the same dates too.  (It stays the same for a disk while it is renamed, also on exFAT.)
    private func hadOtherName(_ it: CopyItem, _ st: stat) -> Bool { hasOtherNumber(it, st) && index.numbers.contains(UInt64(st.st_ino)) }

    /// Size and date are the same, but it was made at another time: another file has taken its place.  (One of two exFAT dates
    /// can have a time zone and the other one not: then that one moves with the Mac's.)
    private func isAnother(_ it: CopyItem, _ st: stat) -> Bool {
        let (d, over) = st.created.subtractingReportingOverflow(it.btime)
        if over { return true }
        if xattrNative || !(-93_600 ... 93_600).contains(d) { return !(-2 ... 2).contains(d) }
        let r = (d % 900 + 900) % 900
        return (3 ... 897).contains(r)
    }

    /// The creation date has moved by a step of the time zone, and the modification date has not.  Mostly that one just has a time zone
    /// and the other one has none; but a file that was saved again as much later as the clock has gone back since looks like that too.
    private func movedAlone(_ it: CopyItem, _ st: stat) -> Bool {
        !xattrNative && st.st_size > 0 && it.mtime == st.modified && abs(Double(st.created) - Double(it.btime)) > 2
    }

    private static let justNow: Int64 = -2

    /// Has anything been done to an item between two stamps?
    private static func differs(_ now: Int64, _ then: Int64) -> Bool { now != -1 && (now != then || now == justNow) }

    /// Changes with everything that is done to an item, also to its attributes and marks; -1 if this disk does not tell.  (exFAT has
    /// them in a file of their own.)
    private func stamp(_ sp: Bytes, _ st: stat, hasAppleDouble: Bool) -> Int64 {
        func exact(_ t: timespec) -> Int64 { (Int64(t.tv_sec) &* 1_000_000_000 &+ Int64(t.tv_nsec)) & Int64.max }
        if tellsChanges {
            // (HFS+ knows whole seconds only: after a change there can be another one in the same second)
            return srcID.fsType == "hfs" && st.st_ctimespec.tv_sec >= time(nil) - 1 ? Self.justNow : exact(st.st_ctimespec)
        }
        guard !xattrNative, wantsXattrs(hasAppleDouble), let d = try? io.lstat(sp.folder.child(Bytes(text: "._") + sp.lastName)) else { return -1 }
        return (exact(d.st_mtimespec) &* 31 &+ d.bytes) & Int64.max
    }

    /// Is this still the file that was copied, worked on since?  Or another one that has got its name - a camera that begins to
    /// count anew, after its clips were deleted: then the copy may be all that there is of the first.  The creation date tells, and
    /// with pictures that were made one right after the other, the number.
    private func isSameFile(_ it: CopyItem, _ st: stat) -> Bool {
        if hadOtherName(it, st) || (hasOtherNumber(it, st) && Double(st.modified) - Double(dateNow(it, st)) < 60) { return false }
        let (d, over) = st.created.subtractingReportingOverflow(it.btime)
        return !over && (abs(Double(d)) <= 2 || (shift.map { abs(Double(d) - Double($0)) <= 2 } ?? false))
    }

    /// The source has less of a file now than when it could not be copied completely, and that is not a newer version: a
    /// repair of the disk may have cut it short.  What is missing in the copy because of that; 0 if it is not so.
    private func lessThanBefore(_ it: CopyItem?, _ st: stat) throws -> Int64 {
        guard let i = it, i.status.isBad, i.status != .dirBad, i.size >= 0, isSameFile(i, st) else { return 0 }
        if i.status == .failed, try cells(i)[0].text == "FAILED_CHANGED" { return 0 }      // somebody was at work on it
        let known = i.status == .shrunk ? i.bad : 0
        if i.status == .shrunk && isSameVersion(i, st) { return known }
        return st.bytes < i.size && st.modified <= dateNow(i, st) ? i.size - st.bytes + known : 0
    }

    /// Size and dates are those of the copy, but something was done to the file: does it still hold the same?  It is read to find that
    /// out.  Another film is another one from its beginning, so a look at the copy now and then ends that early.
    private func holdsTheSame(_ sp: Bytes, _ dp: Bytes, _ rel: Bytes, _ st: stat, _ it: CopyItem) throws -> Bool {
        guard let want = try sha(of: it) else { return false }
        let size = UInt64(st.st_size), big = size >= UInt64(Self.threadMin)
        setCurrent(rel)
        if big { log("\(rel.text): somebody has put it there anew, or worked on it - reading it to see whether it still is what was copied") }
        do {
            let f = try onSource("while opening \(rel.text)") { try SourceFile(io, sp, rel, st, big: big) }
            defer { f.close() }
            var h = SHA256Stream(), at: UInt64 = 0, k = 0
            while at < size {
                let n = Int(min(UInt64(Self.chunk), size - at)), (d, bad) = try readBlock(f, at, n)
                guard bad.isEmpty, d.count == n else { return false }
                if k & (k - 1) == 0, let there = dest.peek(dp, n, at), there != d { return false }
                d.withUnsafeBytes { h.update($0) }
                at += UInt64(n)
                k += 1
                progress()
            }
            do { try f.same(tellsChanges: tellsChanges) } catch is SysError { try onSource("while checking \(rel.text)") { try f.reopen() } }
            return !f.touched && h.hexDigest() == want
        } catch is SysError { return false } catch Trouble.changed { return false }
    }

    /// Something was done to this file since it was copied, and size and dates do not tell what.  For a small one it is quicker to read
    /// it than to look for reasons; a large one is read if it is not just its attributes, marks or permissions.
    private func mayHaveChanged(_ sp: Bytes, _ rel: Bytes, _ st: stat, _ dp: Bytes, _ s: stat, _ it: CopyItem, _ now: Int64, hasAppleDouble: Bool) throws -> Bool {
        guard tellsChanges, st.st_size > 0, it.stamp != -1, Self.differs(now, it.stamp) else { return false }
        if UInt64(st.st_size) < UInt64(Self.threadMin) { return true }
        if (st.st_flags ^ s.st_flags) & UInt32(UF_HIDDEN | UF_IMMUTABLE) != 0 || (st.st_mode & 0o777 | 0o600) != s.st_mode & 0o777 { return false }
        guard wantsXattrs(hasAppleDouble) else { return true }
        do {
            var marks: [Bytes: Bytes] = [:]
            for n in try onSource("while reading the attributes of \(rel.text)", { try io.xattrNames(sp) }) where !Self.systemXattrs.contains(n) {
                let v = try onSource("while reading the attributes of \(rel.text)") { try io.xattr(sp, n) }
                if FinderMarks.names.contains(n) { marks[n] = v } else if try Sys.xattrIfAny(dp, n) != v { return false }
            }
            let then = try self.marks(of: it)
            return then.contains("*") || FinderMarks { marks[$0] }.text() == then
        } catch is SysError { return true }
    }

    /// Is there nothing left to do for this file?
    private func isDone(_ sp: Bytes, _ dp: Bytes, _ rel: Bytes, _ dstRel: Bytes, _ st: stat, hasAppleDouble: Bool) throws -> Bool {
        let key = PathKey(rel)
        guard var it = index[key], index.dstRel(key, rel) == dstRel, isSameVersion(it, st) else { return false }
        let first = it.kind == .none
        if it.status == .emptyNow || it.status == .yours {
            guard it.line > otherPlace, let s = try dest.look(dp), s.kind == S_IFREG, s.st_size > 0 else { return false }
            if first {
                mark(rel, dstRel, .kept, it)
                try it.status == .yours ? sayTheirs(rel) : noteEmpty(rel, s)
            }
            return true
        }
        guard it.status.isWritten else { return false }
        if let s = try dest.look(dp), Self.isFinders(dp, s) {     // whatever Finder has made of it
            if first { if it.status == .ok { mark(rel, dstRel, .kept, it) } else { try keepTheirs(rel, dstRel, st, s) } }
            return true
        }
        if foundWrong(dstRel, it) {
            // the check may have been about another folder, or the disk was away for a moment: look again before the source is read
            guard it.status == .ok || it.status == .shrunk, let s = try dest.look(dp), s.kind == S_IFREG, it.sizeInCopy == nil || s.bytes == it.sizeInCopy,
                  try isAsWritten(dp, s, it) == true, try hasFork(dp, it) else { return false }
            wrong[PathKey(dstRel)] = nil
        }
        guard let (whose, s) = try look(dp, dstRel, it) else { return false }
        if whose == .theirs, it.status == .ok {                   // (of one that is not whole, the source is asked again)
            try keepTheirs(rel, dstRel, st, s)
            return true
        }
        guard whose == .ours, it.status == .ok || it.status == .shrunk else { return false }
        let now = stamp(sp, st, hasAppleDouble: hasAppleDouble), renewed = hasOtherNumber(it, st) || movedAlone(it, st)
        if try renewed || mayHaveChanged(sp, rel, st, dp, s, it, now, hasAppleDouble: hasAppleDouble) {
            guard try holdsTheSame(sp, dp, rel, st, it) else { return false }
            (it.ino, it.btime) = (UInt64(st.st_ino), st.created)
        }
        if first { mark(rel, dstRel, it.status == .ok ? .kept : .damaged, it); it = index[key]! }
        if it.status == .shrunk { detail[rel] = (it.status.text, Self.lacks(it)) }
        if !it.lack.isEmpty || Self.differs(now, it.stamp) {      // attributes may have been given to it since
            return try redress(sp, dp, rel, dstRel, st, s, it, hasAppleDouble: hasAppleDouble, now, anew: renewed)
        }
        if renewed || it.line <= otherPlace || !dest.sameDate(s.st_mtimespec.seconds, it.dstMtime) {       // its content was compared just now
            it.dstMtime = s.st_mtimespec.seconds
            index.put(rel, dstRel, try rewrite(it))
        }
        if first, !dest.canStore(date: st.st_mtimespec.seconds) || !dest.canStore(date: st.st_birthtimespec.seconds) { tell(rel, Lacking(), st) }
        return true
    }

    /// Did the last check find something wrong in the copy that this line of the list is about?
    private func foundWrong(_ dstRel: Bytes, _ it: CopyItem) -> Bool {
        guard !wrong.isEmpty, it.line > otherPlace, let l = wrong[PathKey(dstRel)] else { return false }
        return l == 0 || l == it.copyLine
    }

    /// True if something changed in the destination folder, even if it was only for a moment: its date has to be set again.
    private func copyFile(_ sp: Bytes, _ dp: Bytes, _ rel: Bytes, _ dstRel: Bytes, _ st: stat, hasAppleDouble: Bool) throws -> Bool {
        guard st.st_size >= 0 else {
            try fail(rel, dstRel, "FAILED_STAT", "size", nil, "原盘上记的大小不可能是真的（\(st.st_size)）")
            return false
        }
        if try isDone(sp, dp, rel, dstRel, st, hasAppleDouble: hasAppleDouble) { return false }
        let size = UInt64(st.st_size), big = size >= UInt64(Self.threadMin), key = PathKey(rel), tmp = dest.partialPath(dp)
        if dest.fs == "msdos" && size > 0xFFFF_FFFF {             // nobody has to wait until 4 GB of it are written
            try fail(rel, dstRel, "FAILED_WRITE", "write", EFBIG, "目标盘是 FAT32 格式，放不下 4 GB 以上的文件", st)
            return false
        }
        if let i = index[key], i.status.isBad, i.status.isWritten, isSameVersion(i, st), !hasOtherNumber(i, st), let room = dest.room(),
           try size > room + UInt64(max(dest.look(tmp)?.st_size ?? 0, 0)), let there = try look(dp, dstRel, i)?.whose, there == .ours || there == .theirs {
            // another try needs as much room as the file; without it the rest can still be copied
            try keepOlder(rel, dstRel, i)
            detail[rel]?.why += "；目标盘剩的空间不够再试一次"
            return false
        }
        let less = try lessThanBefore(index[key], st)
        forget(rel)
        setCurrent(rel)
        let base = stats.bytesCopied
        handling = key
        defer { handling = nil }
        if less > 0, let s = try dest.look(tmp), s.kind == S_IFREG, s.st_size > st.st_size {
            // what was read of it when there was more of it is not given away
            try dest.moveAside(tmp, as: dp, label: "以前没拷完的", why: "以前没拷完的")
        }
        var keep = big, opened = false
        var file: SourceFile?
        let name = "\(sha256Hex(dstRel).prefix(24)).tsv"
        begun.insert(name)
        if big { growing.insert(PathKey(tmp)) }
        let record = !big ? nil : PieceRecord(
            path: self.file(".partial/" + name),
            head: ["v": 1, "path": tsvEscape(rel).text, "copy": tsvEscape(dstRel).text, "size": size, "mtime": st.modified, "btime": st.created,
                   "mtime_ns": st.st_mtimespec.tv_nsec, "ino": hasNumbers ? UInt64(st.st_ino) : 0, "volume": srcID.uuid ?? "", "piece": Self.chunk],
            pieces: Int((size + UInt64(Self.chunk) - 1) / UInt64(Self.chunk)))
        defer {
            file?.close()
            record?.close(finished: !keep)
            if !keep { try? Sys.unlink(tmp) }                     // this copier's own temporary file, when it is of no further use
        }
        do {
            let f = try onSource("while opening \(rel.text)") { try SourceFile(io, sp, rel, st, big: big) }
            file = f
            opened = true
            let got = try big ? copyBig(f, tmp, rel, size, record!) : copySmall(f, tmp, size)
            do { try f.same(tellsChanges: tellsChanges) } catch is SysError {     // was it written to while it was being read?
                try onSource("while checking \(rel.text)") { try f.reopen() }
            }
            if f.touched, touched.updateValue(got.digest, forKey: key) != got.digest {
                // most likely it only got a tag; what it holds is sure once it was read twice and was the same
                throw Trouble.changed("有程序动过它，再读一遍")
            }
            count { $0.bytesCopied = base }
            if size > 0 && got.badBytes + (Int64(size) - Int64(got.bytes)) >= Int64(size) { throw SysError("nothing of it can be read", EIO) }
            if !got.bad.isEmpty && big && pass < 2 {
                // the good pieces are kept; the unreadable ones are tried again when everything else is done
                try fail(rel, dstRel, "FAILED_READ", "bad_pieces", nil, "\(got.badBytes) / \(size) 字节暂时读不出，最后再试一次", st)
                return true
            }
            try finish(sp, tmp, dp, rel, dstRel, st, got, hasAppleDouble, less)
            keep = false
        } catch let t as Trouble {
            count { $0.bytesCopied = base }
            switch t {
            case .changed(let why):
                keep = false
                try fail(rel, dstRel, "FAILED_CHANGED", "changed", nil, why, st)
            case .unwritable(let what, let code):
                if code == EFBIG { keep = false }                 // this disk cannot have files of that size: half of it is of no use
                try fail(rel, dstRel, "FAILED_WRITE", "write", code, what, st)
            default: throw t
            }
        } catch let e as SysError {
            count { $0.bytesCopied = base }
            if try !opened && vanished(sp, e) { try gone(rel, dstRel) } else {
                try fail(rel, dstRel, opened ? "FAILED_READ" : "FAILED_OPEN", opened ? "read" : "open", e.code, "", st)
            }
        }
        return opened
    }

    private func copySmall(_ f: SourceFile, _ tmp: Bytes, _ size: UInt64) throws -> Got {
        var h = SHA256Stream(), g = Got()
        var fd = try dest.open(tmp, O_WRONLY | O_TRUNC)
        defer { if fd >= 0 { Darwin.close(fd) } }
        while g.bytes < size {
            let want = Int(min(UInt64(Self.chunk), size - g.bytes))
            let (data, bad) = try readBlock(f, g.bytes, want)
            if g.head.isEmpty { g.head = Bytes(data.prefix(4)) }
            data.withUnsafeBytes { h.update($0) }
            try dest.write(fd, data, at: g.bytes, tmp)
            g.bad += bad
            g.bytes += UInt64(data.count)
            count { $0.bytesCopied = plus($0.bytesCopied, UInt64(data.count)) }
            if data.count < want { break }
        }
        let e = Darwin.close(fd) == 0 ? 0 : errno                 // some disks say only now that they could not store it
        fd = -1
        if e != 0 && e != EINTR { throw dest.trouble("正在写 \(tmp.text)", SysError("close", e)) }
        g.digest = h.hexDigest()
        return g
    }

    private struct Piece { var number: Int; var data: Bytes; var bad: [Bad]; var digest: String? }

    /// A piece could be read in part before: what cannot be read any more now is taken from there.
    private static func merge(_ d: inout Bytes, _ bad: [Bad], at: UInt64, old: Bytes, _ oldBad: [Range<Int>]) -> [Bad] {
        var left: [Bad] = []
        for b in bad {
            let from = Int(b.offset - at)
            for i in stride(from: from, to: from + b.length, by: tiny) {
                let n = min(tiny, from + b.length - i)
                if !oldBad.contains(where: { $0.overlaps(i ..< i + n) }) { d.replaceSubrange(i ..< i + n, with: old[i ..< i + n]) }
                else if let l = left.last, l.offset + UInt64(l.length) == at + UInt64(i), l.code == b.code { left[left.count - 1].length += n }
                else { left.append(Bad(offset: at + UInt64(i), length: n, code: b.code)) }
            }
        }
        return left
    }

    /// Copies a large file piece by piece.  Pieces of an earlier, interrupted copy are used if they still are what was
    /// read off the source then.
    private func copyBig(_ f: SourceFile, _ tmp: Bytes, _ rel: Bytes, _ size: UInt64, _ rec: PieceRecord) throws -> Got {
        let piece = UInt64(Self.chunk), n = Int((size + piece - 1) / piece)
        if !rec.isEmpty, try dest.look(tmp)?.kind != S_IFREG { rec.clear() }
        do { try rec.begin() } catch { throw Trouble.fatal("写不了拷贝记录 \(rec.path)：\(error)") }
        let fd = try dest.open(tmp, O_RDWR)
        _ = fcntl(fd, F_NOCACHE, 1)
        let q = PieceQueue<Piece>(capacity: 4)
        let halt = StopFlag()
        self.halt = halt
        let done = DispatchSemaphore(value: 0)
        func want(_ i: Int) -> Int { Int(min(piece, size - UInt64(i) * piece)) }

        let reader = Thread { [self] in
            defer { done.signal() }
            do {
                if let last = rec.have.keys.max() {
                    // is the source file still the one the pieces came from?  compare the last of them
                    let (d, bad) = try readBlock(f, UInt64(last) * piece, want(last))
                    if bad.isEmpty && sha256Hex(d) != rec.have[last] {
                        log("\(rel.text): the half-copied file does not belong to this file - starting it again")
                        try rec.reset()
                    } else {
                        log("resuming \(rel.text): \(rec.have.count) of \(n) pieces are there")
                    }
                }
                // Where much in a row is unreadable (64 MB), the pieces that follow get one try each until one can be read; if
                // none of the rest can, it is given up.
                enum Way { case each, skipping, givenUp }
                var way = Way.each, dead = 0, some = false
                for i in 0 ..< n {
                    let at = UInt64(i) * piece, w = want(i)
                    if let sha = rec.have[i] {
                        if let d = try? Sys.pread(fd, w, at), d.count == w, sha256Hex(d) == sha {
                            if !q.put(Piece(number: i, data: d, bad: [], digest: nil)) { return }
                            (way, dead, some) = (.each, 0, true)
                            continue
                        }
                        log("\(rel.text): piece \(i) of the half-copied file is not as it was read - reading it again")
                    }
                    var d: Bytes, bad: [Bad]
                    if way == .skipping, try probe(f, [at, at + UInt64(w / 2) & ~0xFFF]) { (way, dead) = (.each, 0) }
                    if way == .each { (d, bad) = try readBlock(f, at, w) } else {
                        (d, bad) = (Bytes(repeating: 0, count: w), [Bad(offset: at, length: w, code: "SKIPPED_AFTER_REPEATED_ERRORS")])
                    }
                    if !bad.isEmpty, let p = rec.part[i], d.count == w, let old = try? Sys.pread(fd, w, at), old.count == w, sha256Hex(old) == p.sha {
                        bad = Self.merge(&d, bad, at: at, old: old, p.bad)
                    }
                    if !q.put(Piece(number: i, data: d, bad: bad, digest: sha256Hex(d))) { return }
                    if bad.isEmpty || bad.reduce(0, { $0 + $1.length }) < d.count { (dead, some) = (0, true) } else { dead += 1 }
                    if d.count < w { break }
                    if dead == 8 && way == .each && i + 1 < n {
                        let left = n - i - 1
                        if try probe(f, (0 ..< min(16, left)).map { UInt64(i + 1 + $0 * left / min(16, left)) * piece }) { way = .skipping } else {
                            if !some { break }                    // nothing of it can be read: not a copy
                            way = .givenUp
                        }
                        log("\(rel.text): 64 MB in a row cannot be read; " + (way == .skipping ? "going on with what can be read behind them" : "giving up on the rest"))
                    }
                }
                q.finish(some || n == 0 ? nil : SysError("nothing of it can be read", EIO))
            } catch { q.finish(error) }
        }
        reader.stackSize = 1 << 20
        reader.start()

        func pump() throws -> Got {
            var h = SHA256Stream(), g = Got(), last = monotonic()
            while true {
                switch q.get(timeout: 1) {
                case .waiting:
                    progress()
                    if stop.isSet && monotonic() - last > timing.hang { throw Trouble.stopped }      // a read that hangs cannot be interrupted
                case .end(let e?): throw e
                case .end(nil):
                    do {
                        if try Sys.fstat(fd).st_size != off_t(g.bytes), ftruncate(fd, off_t(g.bytes)) != 0 { throw SysError("ftruncate", errno) }
                        if fsync(fd) != 0 { throw SysError("fsync", errno) }
                    } catch let e as SysError { throw dest.trouble("正在写 \(tmp.text)", e) }
                    g.digest = h.hexDigest()
                    return g
                case .item(let p):
                    if p.number == 0 { g.head = Bytes(p.data.prefix(4)) }
                    p.data.withUnsafeBytes { h.update($0) }
                    if let sha = p.digest {                       // read off the source just now, not a kept piece
                        let at = UInt64(p.number) * piece
                        try dest.write(fd, p.data, at: at, tmp)
                        do { try rec.put(p.number, sha, p.bad.map { Int($0.offset - at) ..< Int($0.offset - at) + $0.length }) } catch {
                            throw Trouble.fatal("写不了拷贝记录 \(rec.path)：\(error)")
                        }
                    }
                    g.bad += p.bad
                    g.bytes += UInt64(p.data.count)
                    count { $0.bytesCopied = plus($0.bytesCopied, UInt64(p.data.count)) }
                    progress()
                    last = monotonic()
                }
            }
        }
        let result = Result { try pump() }
        halt.set()                                                // the reader must be gone before the files are closed
        q.drain()
        if done.wait(timeout: .now() + (stop.isSet ? 5 : 120)) == .timedOut {
            f.abandon()
            if stop.isSet { throw Trouble.stopped }
            _ = try result.get()                                  // what went wrong first is the reason: the disk with the copy is full, say
            throw Trouble.fatal("源盘 2 分钟没有反应（正在读 \(rel.text)）")
        }
        self.halt = StopFlag()
        Darwin.close(fd)
        return try result.get()
    }

    /// The temporary file is written: give it attributes and dates and put it in its place.  What is there already is
    /// replaced only by something at least as good; anything else that is there gets another name.
    private func finish(_ sp: Bytes, _ tmp: Bytes, _ dp: Bytes, _ rel: Bytes, _ dstRel: Bytes, _ st: stat, _ read: Got, _ hasAppleDouble: Bool,
                        _ less: Int64) throws {
        let size = st.bytes, mt = st.modified, bt = st.created, nsec = Int32(st.st_mtimespec.tv_nsec), key = PathKey(rel)
        let before = index[key], old = index.dstRel(key, rel) == dstRel ? index.copy(key) : nil
        var got = read
        var missing: Int64 { got.badBytes + (size - Int64(got.bytes)) }
        for b in got.bad { try err("bad_range", nil, rel, "offset=\(b.offset) length=\(b.length) errno=\(b.code) (zero-filled)") }
        if Int64(got.bytes) != size { try err("short_read", nil, rel, "expected \(size) got \(got.bytes)") }

        if size == 0, let s = try dest.look(dp), s.kind == S_IFREG, s.st_size > 0 {
            // emptied on the source since it was copied, or restored in the copy: an empty file does not replace that
            try noteEmpty(rel, s)
            if let o = old, o.status.isWritten, try look(dp, dstRel, o)?.whose == .ours { try keepOlder(rel, dstRel, o) } else {
                let date = s.st_mtimespec.seconds
                let at = try row("EMPTY_NOW", size: 0, mtime: mt, btime: bt, ino: UInt64(st.st_ino), sha: "-", rel, dstRel, dstMtime: date, nsec: nsec)
                var it = CopyItem(status: .emptyNow, size: 0, mtime: mt, btime: bt, dstMtime: date, at: at)
                it.nsec = nsec
                mark(rel, dstRel, .kept, it)
            }
            return
        }

        var l = try dress(sp, tmp, rel, st, hasAppleDouble: hasAppleDouble, mode: modeFor(st, got.head, dp.lastName))
        if let t = try dest.look(tmp), t.st_size != off_t(got.bytes) {
            throw Trouble.unwritable("目标盘没有存下全部内容（\(t.st_size) / \(got.bytes) 字节）", EIO)
        }
        let marks = FinderMarks(of: tmp)
        var lock: UInt32 = 0
        while true {
            var replace = false
            lock = 0
            if let (whose, s) = try look(dp, dstRel, old) {
                let sameSize = s.kind == S_IFREG && s.bytes == size && Int64(got.bytes) == size
                /// False if the old copy cannot be read: then nobody knows what else is in it.
                func takeRest() throws -> Bool {
                    let (left, all) = try dest.fill(tmp, from: dp, got.bad)
                    if left.reduce(0, { $0 + Int64($1.length) }) < got.badBytes {
                        got.bad = left
                        got.digest = try dest.perform("读不了 \(tmp.text)") { try dest.digest(of: tmp) }
                        try setDates(tmp, rel, st, &l)
                    }
                    return all
                }
                func unreadable() throws { try dest.moveAside(dp, label: "读不出的", why: "在拷贝盘上有一部分读不出来的") }
                if whose == .unreadable { try unreadable() } else if whose == .ours, let o = old {
                    let alike = isSameVersion(o, st), same = alike && !hasOtherNumber(o, st)
                    let locked = s.st_flags & ~st.st_flags & UInt32(UF_IMMUTABLE)      // whoever did that wants to keep it
                    // Nothing but size and date has told so far that this is the old copy: the person can have put another film there
                    // that has both.
                    let asWritten = s.kind == S_IFLNK ? true : try isAsWritten(dp, s, o), wrongThere = foundWrong(dstRel, o) || asWritten == false
                    if asWritten == nil { try unreadable() }
                    else if o.status == .ok, alike, !wrongThere, missing > 0, sameSize, try dest.agree(dp, tmp, UInt64(size), except: got.ranges) == .same {
                        // it cannot be read to its end any more, and all that can be read is what was copied when it could
                        // (only a tag or a mark may have been given to it since: that comes along)
                        var it = o
                        (it.ino, it.btime) = (UInt64(st.st_ino), st.created)
                        mark(rel, dstRel, .kept, it)
                        try redress(sp, dp, rel, dstRel, st, s, index[key]!, hasAppleDouble: hasAppleDouble,
                                    stamp(sp, st, hasAppleDouble: hasAppleDouble), anew: true)
                        return
                    }
                    else if o.status != .ok, same, sameSize, !got.bad.isEmpty, try !takeRest() { try unreadable() }
                    else {
                        // It makes room for a newer version of the same file that is whole, and a damaged one for what is not worse.
                        // Anything else could be what a repair of the disk has left; lines of unknown origin may be about another disk.
                        let was = dateNow(o, st), larger = size >= o.size, better = missing == 0 && isSameFile(o, st)
                        replace = o.line > unknownLines && locked == 0
                            && (o.status == .ok ? better && !same && larger && mt >= was : same || (better && (mt > was || (larger && mt == was))))
                        // Its size and date are right, its content is not: it was damaged there - or it is a better one that the
                        // person has put in its place, perhaps the one that was read out of the disk.  Nobody but them can tell.
                        let other = try wrongThere && !dest.isPoorer(dp, than: tmp)
                        if other { replace = false } else if !replace, missing == 0 {
                            if try sha(of: o) == got.digest { (replace, lock) = (true, locked) }
                            else if locked == 0 { replace = try o.status.isBad ? dest.isPoorer(dp, than: tmp) : !wrongThere && isElsewhere(o) }
                        }
                        if replace { /* it gets its place below */ }
                        else if other { try dest.moveAside(dp, label: "内容不一样的", why: "内容和拷贝时不一样的") }
                        else if o.status.isBad { try dest.moveAside(dp, label: "旧的不完整版本", why: "之前拷的、不完整的") }
                        else if alike { try dest.moveAside(dp, label: "内容不一样的", why: "以前拷的（大小和日期一样，内容不一样）") }
                        else { try dest.moveAside(dp, label: "旧的完整版本", why: "之前拷好的") }
                    }
                } else if Self.isFinders(dp, s) { return try keepTheirs(rel, dstRel, st, s) } else {
                    // Is it the same?  Or, where some of this could not be read: does it have all that could, and perhaps the rest?
                    var c = Destination.Compared.other
                    if sameSize { c = missing == 0 ? try dest.compare(dp, got.digest) : try dest.agree(dp, tmp, UInt64(size), except: got.ranges) }
                    if c == .same {
                        do { if let f = try Sys.xattrIfAny(dp, Self.resourceFork), try Sys.xattrIfAny(tmp, Self.resourceFork) != f { c = .other } }
                        catch is SysError { c = .unreadable }
                    }
                    if c == .unreadable { try unreadable() } else if c == .same && missing == 0 {
                        // it stays as it is, and gets what it lacks
                        try takeOver(dstRel)
                        l = try dress(sp, dp, rel, st, hasAppleDouble: hasAppleDouble, over: FinderMarks.unknown)
                        lock = s.st_flags
                        break
                    } else if c == .same {
                        if try !takeRest() { try unreadable() } else if got.bad.isEmpty {
                            return try keepTheirs(rel, dstRel, st, s, "原盘上它有一部分读不出；这里的这一份是完整的，留着它")
                        } else {
                            try takeOver(dstRel)
                            replace = true
                        }
                    } else if s.kind == S_IFREG, s.st_size > 0, let o = old, isSameVersion(o, st), try wasRight(dstRel, o) {
                        switch s.bytes > Int64(got.bytes) ? .other : try dest.agree(dp, tmp, UInt64(s.bytes), except: got.ranges) {
                        case .unreadable: try unreadable()
                        case .same:                               // a checked copy that is now just the beginning of what it was
                            try dest.moveAside(dp, label: "旧的不完整版本", why: "拷好以后变短了的")
                        case .other:
                            let worked = hasNewDate(s, o)
                            if o.status == .ok, worked { return try keepTheirs(rel, dstRel, st, s) }
                            if o.status != .ok, missing + less > 0 {
                                // It was not whole, and a program has been at work on it, or the person has put another one there.
                                if try !isOpen(dp, s, got, size, less) { return try keepTheirs(rel, dstRel, st, s) }
                                if worked && (less > 0 || missing >= o.bad) {
                                    try keepOlder(rel, dstRel, o)
                                    detail[rel]?.why += "；拷贝里的这一份后来改过，可是缺的那一段还是缺的：先留着它"
                                    return
                                }
                            }
                            if o.status != .ok, worked { try dest.moveAside(dp, label: "改过的不完整版本", why: "之前没拷完整、后来改过的") }
                            else { try dest.moveAside(dp, label: "内容不一样的", why: "内容和拷贝时不一样的") }
                        }
                    } else { try dest.moveAside(dp) }
                }
            }
            if replace {                                          // what the person has given to the old one goes with the name
                let there = FinderMarks(of: dp), kept = there.kept(against: marks, known: try old.map { try self.marks(of: $0) } ?? FinderMarks.unknown)
                if there.unread != nil || marks.unread != nil {      // perhaps the person has given some to it, or taken some away: it stays, under another name
                    try dest.moveAside(dp)
                    continue
                }
                if kept.any {
                    do { try dest.touch(tmp) { try there.put(kept, on: tmp) } } catch is SysError {
                        try dest.moveAside(dp)
                        continue
                    }
                    (l.given, l.differ) = (marks.text(kept), kept.differ)
                }
            }
            if try dest.put(tmp, dp, replacing: replace) { break }
        }
        try setMarks(dp, st, rel, also: lock, &l)
        let date = try dest.perform("看不了 \(dp.text)") { try Sys.lstat(dp) }.st_mtimespec.seconds
        if abs(date - dest.storable(st.st_mtimespec).seconds) > 2.5, !l.kinds.contains(.dates) {
            l.kinds.insert(.dates)
            l.dates = "日期没能带过来"
        }
        let status: CopyItem.Status = !got.bad.isEmpty ? .damaged : missing > 0 ? .short : less > 0 ? .shrunk : .ok
        let lost = status == .shrunk ? less : missing, mark = stamp(sp, st, hasAppleDouble: hasAppleDouble)
        let at = try row(status.text, size: size, mtime: mt, btime: bt, ino: UInt64(st.st_ino), sha: got.digest, rel, dstRel, dstMtime: date,
                         bad: lost, lack: l.kinds, nsec: nsec, fork: l.fork, stamp: mark, marks: l.given)
        if let b = before, b.status == .ok, b.size == size, let d = step(b, st), d != shift, missing == 0, try sha(of: b) == got.digest {
            log("all dates of this disk are \(d) s later than at the last run (time zone): not taken for changes")
            shift = d
        }
        var it = CopyItem(status: status, size: size, mtime: mt, btime: bt, dstMtime: date, bad: lost, at: at)
        it.lack = l.kinds
        it.nsec = nsec
        it.stamp = mark
        it.ino = UInt64(st.st_ino)
        self.mark(rel, dstRel, status == .ok ? .new : .damaged, it)
        wrong[PathKey(dstRel)] = nil
        if status != .ok { detail[rel] = (status.text, Self.lacks(it)) }
        tell(rel, l, st)
    }

    private func noteEmpty(_ rel: Bytes, _ s: stat) throws {
        try note("empty_now", rel, "原盘上现在是空文件；拷贝里留着的是 \(humanBytes(UInt64(s.st_size))) 的那一份")
    }

    /// Permissions for the copy.  exFAT has none (the Mac shows every file as runnable): programs and scripts only.
    private func modeFor(_ st: stat, _ head: Bytes, _ name: Bytes) -> mode_t {
        guard allRunnable else { return st.st_mode & 0o777 | 0o600 }      // (whose it is must be able to go on with it)
        let machO: [Bytes] = [[0xCF, 0xFA, 0xED, 0xFE], [0xCE, 0xFA, 0xED, 0xFE], [0xCA, 0xFE, 0xBA, 0xBE], [0xFE, 0xED, 0xFA, 0xCF],
                              [0xFE, 0xED, 0xFA, 0xCE], [0xCA, 0xFE, 0xBA, 0xBF]]
        let n = name.text.lowercased()
        return head.starts(with: [0x23, 0x21]) || machO.contains(head) || n.hasSuffix(".command") || n.hasSuffix(".tool") ? 0o755 : 0o644
    }

    // MARK: attributes, dates, marks

    /// Everything that comes along with a file, a link or a folder before it is in its place.  `known`: it is there already, and this is
    /// what the list says about its tags and its comment.
    private func dress(_ sp: Bytes, _ p: Bytes, _ rel: Bytes, _ st: stat, hasAppleDouble: Bool, mode: mode_t? = nil, over known: String? = nil) throws -> Lacking {
        var l = Lacking()
        if wantsXattrs(hasAppleDouble) { try copyXattrs(sp, p, rel, over: known, &l) }
        if let m = mode, m != 0o644 || known != nil, !["exfat", "msdos", "ntfs", "smbfs"].contains(dest.fs) {
            do { try dest.touch(p) { try Sys.chmod(p, m) } } catch let e as SysError { try lacksMarks("权限", rel, e, &l) }
        }
        try setDates(p, rel, st, &l)
        return l
    }

    /// The content is right; what could not be brought along with it before is tried again.  False if the copy cannot be read.
    @discardableResult
    private func redress(_ sp: Bytes, _ dp: Bytes, _ rel: Bytes, _ dstRel: Bytes, _ st: stat, _ s: stat, _ item: CopyItem, hasAppleDouble: Bool,
                         _ now: Int64, anew: Bool) throws -> Bool {
        var mode: mode_t?
        if item.lack.contains(.marks) || tellsChanges, s.kind == S_IFREG {
            guard let head = try dest.start(of: dp, 4) else { return false }
            mode = modeFor(st, head, dp.lastName)
        }
        let marks = try self.marks(of: item)
        var l = try dress(sp, dp, rel, st, hasAppleDouble: hasAppleDouble, mode: mode, over: marks), it = item
        try setMarks(dp, st, rel, also: s.st_flags, &l)
        let date = try dest.perform("看不了 \(dp.text)") { try Sys.lstat(dp) }.st_mtimespec.seconds
        if anew || l.kinds != it.lack || it.line <= otherPlace || !dest.sameDate(date, it.dstMtime) || it.stamp != now || l.fork != nil
            || l.given ?? marks != marks {
            it.lack = l.kinds
            it.dstMtime = date
            it.stamp = now
            index.put(rel, dstRel, try rewrite(it, fork: l.fork, marks: l.given))
        }
        tell(rel, l, st)
        return true
    }

    private func wantsXattrs(_ hasAppleDouble: Bool) -> Bool {
        guard opt.copyXattrs else { return false }
        if ["exfat", "msdos"].contains(dest.fs) { return !hasAppleDouble && xattrNative }      // there the "._" file, copied too, holds them
        return hasAppleDouble || xattrNative
    }

    /// Attributes that cannot be read, and a resource fork that cannot be stored, are lost: a problem.  Others that the
    /// destination does not take are only worth a note.  `known`: see `dress`.
    private func copyXattrs(_ from: Bytes, _ to: Bytes, _ rel: Bytes, over known: String?, _ l: inout Lacking) throws {
        var said: [String] = [], set = 0, kinds = CopyItem.Lack(), deleted = false
        func bad(_ kind: String, _ name: String, _ e: SysError, lost: Bool) throws {
            try err(kind, e.code, rel, name)
            kinds.insert(lost ? .unread : .refused)
            said.append([name, errorText(e.code)].filter { !$0.isEmpty }.joined(separator: "："))
        }
        func read(_ n: Bytes) throws -> Bytes? {
            do { return try onSource("while reading the attributes of \(rel.text)") { try io.xattr(from, n) } } catch let e as SysError {
                if try vanished(from, e) { deleted = true } else if e.code != ENOATTR { try bad("xattr_get", n.text, e, lost: true) }      // (or it has been removed since)
                return nil
            }
        }
        do {
            let names = try onSource("while reading the attributes of \(rel.text)", { try io.xattrNames(from) }).filter { !Self.systemXattrs.contains($0) }
            var values: [Bytes: Bytes] = [:]
            for n in names where FinderMarks.names.contains(n) { values[n] = try read(n) }
            let new = FinderMarks { values[$0] }, there = known == nil ? FinderMarks() : FinderMarks(of: to)
            let kept = known.map { there.kept(against: new, known: $0) } ?? FinderMarks.Kept(), whose = known == FinderMarks.unknown
            if let e = there.unread { try bad("xattr_get", "拷贝里原来的标签和注释读不出", e, lost: false) }      // so nobody touches them this time
            for n in names where !(kept.tags && n == FinderMarks.tagsName) && !(kept.comment && n == FinderMarks.commentName) {
                let own = FinderMarks.names.contains(n)
                if own && there.unread != nil { continue }
                var have: Bytes?
                if known != nil && n != Self.resourceFork {
                    do { have = try Sys.xattrIfAny(to, n) } catch let e as SysError { if whose { try bad("xattr_get", n.text, e, lost: false); continue } }
                }
                if whose && !own && have != nil { continue }      // nobody knows who gave it that: only what is missing comes along
                guard var v = own ? values[n] : try read(n) else { continue }
                if n == FinderMarks.infoName { v = (kept.tags ? there : new).coloured(whose ? have ?? v : v) }
                do {
                    try dest.touch(to) { try Sys.setXattr(to, n, v) }
                    set += 1
                    if n == Self.resourceFork { l.fork = sha256Hex(v) }
                } catch let e as SysError { try bad("xattr_set", n.text, e, lost: n == Self.resourceFork) }
            }
            // what this copier has given and the source does not have any more
            let away = FinderMarks.Kept(tags: there.hasTags && !new.hasTags && !kept.tags, comment: there.comment != nil && new.comment == nil && !kept.comment)
            if away.any, kinds.isEmpty, !deleted { try? dest.touch(to) { try FinderMarks().put(away, on: to) } }
            // (what could not be given: nobody took it away.  And if the disk did not say what there is, the list stays as it was.)
            l.given = there.unread != nil ? nil : (kinds.isEmpty && !deleted ? new : FinderMarks(of: to)).text(kept)
            l.differ = kept.differ
        } catch let e as SysError {
            // (a "._" file cannot have any on a disk where they lie in such files: macOS says "not permitted" then)
            let none = e.code == EPERM && from.lastName.starts(with: Bytes(text: "._"))
            if try !none && !vanished(from, e) { try bad("xattr_list", "", e, lost: true) }
        }
        l.kinds.formUnion(kinds)
        l.attributes = said.joined(separator: "；")
        count { $0.xattrItems += 1; $0.xattrSet += set }
    }

    private func setDates(_ p: Bytes, _ rel: Bytes, _ st: stat, _ l: inout Lacking) throws {
        do {
            try dest.touch(p) { try Sys.setTimes(p, created: dest.storable(st.st_birthtimespec), modified: dest.storable(st.st_mtimespec)) }
            l.kinds.remove(.dates)
        } catch let e as SysError {
            try err("dates", e.code, rel)
            l.kinds.insert(.dates)
            l.dates = "日期没能带过来：\(errorText(e.code))"
        }
    }

    private func lacksMarks(_ what: String, _ rel: Bytes, _ e: SysError, _ l: inout Lacking) throws {
        try err("flags", e.code, rel, what)
        l.kinds.insert(.marks)
        l.marks += (l.marks.isEmpty ? "" : "；") + "\(what)没能带过来：\(errorText(e.code))"
    }

    /// Locked and hidden, as on the source (a lock that was there before, `also`, stays too); last of all, because a locked
    /// file cannot be changed any more.
    private func setMarks(_ p: Bytes, _ st: stat, _ rel: Bytes, also: UInt32 = 0, _ l: inout Lacking) throws {
        let want = st.st_flags & UInt32(UF_HIDDEN | UF_IMMUTABLE) | also & UInt32(UF_IMMUTABLE)
        guard want != 0 else { return }
        do {
            try dest.touch(p) {
                let now = try Sys.lstat(p).st_flags
                if now & want != want { try Sys.lchflags(p, now | want) }
            }
        } catch let e as SysError {
            if e.code != ENOTSUP && e.code != EINVAL && e.code != EOPNOTSUPP { try lacksMarks("“锁定/隐藏”", rel, e, &l) }
        }
    }

    // MARK: links

    private func copyLink(_ sp: Bytes, _ dp: Bytes, _ rel: Bytes, _ dstRel: Bytes, _ st: stat, hasAppleDouble: Bool) throws -> Bool {
        let key = PathKey(rel), before = index.dstRel(key, rel) == dstRel ? index[key] : nil
        let target: Bytes
        do { target = try onSource("while reading the link \(rel.text)") { try io.readlink(sp) } } catch let e as SysError {
            forget(rel)
            if try vanished(sp, e) { try gone(rel, dstRel) } else { try fail(rel, dstRel, "FAILED_LINK", "readlink", e.code, "", st) }
            return false
        }
        handling = key
        defer { handling = nil }
        func isThere() throws -> Bool { try dest.look(dp)?.kind == S_IFLNK && (try dest.perform("看不了 \(dp.text)") { try Sys.readlink(dp) }) == target }
        if let i = before, i.status == .symlink, try isThere() {
            if i.kind == .none { mark(rel, dstRel, .link, i) }
            let now = stamp(sp, st, hasAppleDouble: hasAppleDouble)
            if !i.lack.isEmpty || Self.differs(now, i.stamp), let s = try dest.look(dp) {
                try redress(sp, dp, rel, dstRel, st, s, index[key]!, hasAppleDouble: hasAppleDouble, now, anew: false)
            }
            return false
        }
        if let i = before, isSameVersion(i, st) {
            if i.status == .yours, i.line > otherPlace, try dest.look(dp) != nil {
                if i.kind == .none { mark(rel, dstRel, .kept, i); try sayTheirs(rel) }
                return false
            }
            if i.status == .symlink, let (whose, s) = try look(dp, dstRel, i), whose == .theirs {
                try keepTheirs(rel, dstRel, st, s)
                return false
            }
        }
        let tmp = dest.partialPath(dp)
        var l = Lacking()
        do {
            if try dest.look(tmp) != nil { try dest.perform("换不掉 \(tmp.text)", locked: [tmp, tmp.folder]) { try Sys.unlink(tmp) } }
            try dest.perform("建不了替身 \(dp.text)", locked: [dp.folder]) { try Sys.symlink(target, tmp) }
            l = try dress(sp, tmp, rel, st, hasAppleDouble: hasAppleDouble)
            while true {
                // only a link that is exactly the one this copier made, or the same as the new one, makes room for it
                let found = try look(dp, dstRel, index.copy(key))
                let same = try isThere(), replace = same || (found?.whose == .ours && found?.what.kind == S_IFLNK)
                if same { try takeOver(dstRel) } else if found?.whose == .unreadable { try dest.moveAside(dp, label: "读不出的", why: "在拷贝盘上读不出来的") }
                else if found != nil && !replace { try dest.moveAside(dp) }
                if try dest.put(tmp, dp, replacing: replace) { break }
            }
        } catch Trouble.unwritable(let what, let code) {
            try? Sys.unlink(tmp)                                  // this copier's own temporary link
            forget(rel)
            try fail(rel, dstRel, "FAILED_LINK", "symlink", code, what, st)
            return true
        }
        try setMarks(dp, st, rel, &l)
        let date = try dest.perform("看不了 \(dp.text)") { try Sys.lstat(dp) }.st_mtimespec.seconds, now = stamp(sp, st, hasAppleDouble: hasAppleDouble)
        let at = try row("SYMLINK", size: Int64(target.count), mtime: st.modified, btime: st.created, ino: UInt64(st.st_ino), sha: sha256Hex(target),
                         rel, dstRel, dstMtime: date, lack: l.kinds, nsec: Int32(st.st_mtimespec.tv_nsec), stamp: now, marks: l.given)
        var it = CopyItem(status: .symlink, size: Int64(target.count), mtime: st.modified, btime: st.created, dstMtime: date, at: at)
        it.lack = l.kinds
        it.stamp = now
        it.nsec = Int32(st.st_mtimespec.tv_nsec)
        mark(rel, dstRel, .link, it)
        tell(rel, l, st)
        return true
    }

    // MARK: folders

    private struct Entry { let name: Bytes; let type: UInt8; let wanted: Bytes; var stored: Bytes?; let hasAppleDouble: Bool }

    private func scan(_ dir: Bytes) throws -> [(name: Bytes, type: UInt8)] {
        let out = try io.list(dir)
        // what was listed may be an empty folder that stood in the place of the disk for a moment
        if !sourceHere() { throw SysError("the source disk went away", ENXIO) }
        return out
    }

    /// Has this been deleted since its folder was listed?  (What macOS lists but cannot find is still there.  And of another disk
    /// that was mounted in the source nothing is left but an empty folder when it is pulled out.)
    private func vanished(_ sp: Bytes, _ e: SysError) throws -> Bool {
        guard e.code == ENOENT, sp.count > src.count else { return false }
        let name = sp.lastName, up = sp.folder
        do {
            if try onSource("while listing \(up.text)", { try scan(up) }).contains(where: { $0.name == name }) { return false }
        } catch let e as SysError { return try vanished(up, e) }      // the folder that it was in has gone too
        guard let then = above.last(where: { $0.path == up })?.inner else { return true }
        return isInner(up) == then
    }

    /// Is this on another disk than the top folder?  (Its number says nothing: the disk gets a new one when it comes back.)
    private func isInner(_ p: Bytes) -> Bool? {
        guard let a = try? io.lstat(p), let b = try? io.lstat(src) else { return nil }
        return a.st_dev != b.st_dev
    }

    /// Does this folder lead back to one that it is in itself?  On a damaged disk that can be, and there would be no end to it.
    /// Then it lists what is listed up there, and the folder between the two is one and the same here and there.
    private func leadsBack(_ dir: Bytes, _ list: Int) -> Bool {
        for up in above where up.list == list {
            let between = Bytes(dir.dropFirst(up.path.count).drop { $0 == 0x2F }.prefix { $0 != 0x2F })
            guard let a = try? io.lstat(up.path.child(between)), let b = try? io.lstat(dir.child(between)) else { continue }
            if a.kind == S_IFDIR, b.kind == S_IFDIR, a.st_ino != 0, a.st_dev == b.st_dev, a.st_ino == b.st_ino,
               a.modified == b.modified, a.created == b.created { return true }
        }
        return false
    }

    /// A damaged folder can have one name twice, and whoever asks for it by name gets the first one only.  `found` is sorted.
    private func dropTwins(_ found: inout [(name: Bytes, type: UInt8)], _ sdir: Bytes, _ rel: Bytes) throws {
        func say(_ p: Bytes) throws {
            let why = "文件夹里有两个这样的名字，Mac 只给得出其中一个，另一个没有拷到" + (srcID.fsType == "exfat" ? "：拷完点“读出来”，直接从盘上取" : "")
            if twins.insert(p).inserted { try err("twin", nil, p, why) }
            detail[p] = ("NOT_SHOWN", why)
        }
        for i in stride(from: found.count - 1, to: 0, by: -1) where found[i].name == found[i - 1].name {
            found.remove(at: i)
            try say(rel.child(found[i - 1].name) + Bytes(text: "（同名的另一个）"))
        }
        var first: [String: Bytes] = [:], gone = Set<Bytes>()
        for e in found {
            let k = Destination.folded(e.name)
            guard let other = first[k] else { first[k] = e.name; continue }
            guard let a = try? io.lstat(sdir.child(other)), let b = try? io.lstat(sdir.child(e.name)), a.st_dev == b.st_dev, a.st_ino == b.st_ino, a.st_ino != 0,
                  a.kind == b.kind, a.kind == S_IFDIR || a.st_nlink < 2, a.st_size == b.st_size, a.modified == b.modified, a.created == b.created else { continue }
            gone.insert(e.name)
            try say(rel.child(e.name))
        }
        if !gone.isEmpty { found.removeAll { gone.contains($0.name) } }
    }

    /// True if something directly in the folder changed.
    private func copyFolder(_ sdir: Bytes, _ ddir: Bytes, _ rel: Bytes, _ dstRel: Bytes, _ st: stat? = nil, depth: Int) throws -> Bool {
        count { $0.dirs += 1 }
        if let s = st, hasNumbers { folders.insert(Ident(number: UInt64(s.st_ino), size: -1, date: s.created)) }
        setCurrent(rel + [0x2F])
        var found: [(name: Bytes, type: UInt8)] = [], isWhole = true, failed = false
        let outages = stats.outages
        do {
            found = try onSource("while listing \(rel.isEmpty ? "/" : rel.text)") {
                do { return try scan(sdir) } catch let e as SysError {
                    failed = true
                    if e.listed.count > found.count, sourceHere() { found = e.listed }      // the names that came before it broke off
                    throw e
                }
            }
        } catch let e as SysError {
            if depth == 0 && found.isEmpty { throw Trouble.fatal("读不了要拷的盘 \(opt.source)：\(errorText(e.code))" + (e.code == EPERM ? "。" + howToAllow : "")) }
            forget(rel)
            if try vanished(sdir, e) { try gone(rel, dstRel); return false }
            isWhole = false
            try fail(rel, dstRel, found.isEmpty ? "DIR_UNREADABLE" : "DIR_PARTLY", "listdir", e.code,
                     found.isEmpty ? "" : "只列出了 \(found.count) 个就读不下去了：这些照样拷，后面的没看到", st, folder: true)
            if found.isEmpty { return false }
        }
        if found.isEmpty && isWhole && depth > 0 {
            if (failed && stats.outages == outages) || (pass > 1 && detail[rel]?.status == "DIR_UNREADABLE") {
                forget(rel)
                try fail(rel, dstRel, "DIR_UNREADABLE", "listdir", nil, "先是读不出来，后来又说里面是空的：不一定真是空的", st, folder: true)
                return false
            }
            if index[PathKey(rel)]?.status == .dirBad { try note("empty_folder_now", rel, "上次读不出来，这次说里面是空的") }
        }
        found.sort { $0.name.lexicographicallyPrecedes($1.name) }
        if zip(found, found.dropFirst()).contains(where: { $0.name == $1.name }), let again = try? scan(sdir) {
            found = again.sorted { $0.name.lexicographicallyPrecedes($1.name) }      // (it can also have changed while it was listed)
        }
        var list = Hasher()
        for e in found { list.combine(e.name) }
        let level = Level(path: sdir, list: list.finalize(), inner: isInner(sdir))
        if !found.isEmpty, leadsBack(sdir, level.list) {
            forget(rel)
            try fail(rel, dstRel, "DIR_LOOP", "loop", nil, "这个文件夹坏了：打开它看到的是它上面的那个文件夹，它自己原来的内容 Mac 看不到", st, folder: true)
            return false
        }
        above.append(level)
        defer { above.removeLast() }
        let key = PathKey(rel)
        if isWhole, let it = index[key], it.status == .dirBad {
            forget(rel)
            _ = try row("DIR_OK", size: -1, mtime: 0, btime: 0, ino: 0, sha: "-", rel, dstRel)
            detail[rel] = nil
            index.remove(key)
        }
        newFolder = key
        let isNew: Bool
        do { defer { newFolder = nil }; isNew = try dest.makeFolder(ddir) }
        var touched = isNew
        try dropTwins(&found, sdir, rel)
        let names = Set(found.map { $0.name })
        // (exFAT does not tell "._Clip.mov" from "._clip.mov")
        let doubles = xattrNative ? [] : Set(found.filter { $0.name.starts(with: [0x2E, 0x5F]) }.map { Destination.folded($0.name) })
        func hasDouble(_ n: Bytes) -> Bool {
            let d = Bytes(text: "._") + n
            return names.contains(d) || (!doubles.isEmpty && doubles.contains(Destination.folded(d)))
        }
        var entries: [Entry] = []
        for e in found {
            let r = rel.child(e.name)
            var wanted = e.name
            if depth == 0, e.name == Self.trash {
                guard let t = opt.trashName else { try leaveOut(r, "skipped_trash") { $0.skippedSystem += 1 }; continue }
                wanted = Bytes(text: t)
            } else if depth == 0, opt.skipRootNames.contains(e.name.text) { try leaveOut(r, "skipped_system") { $0.skippedSystem += 1 }; continue }
            if !overwrittenKeys.isEmpty || !skipKeys.isEmpty || !partlyKeys.isEmpty || !expected.isEmpty || !hit.isEmpty {
                let k = samePathKey(r)
                if overwrittenKeys.contains(k) {
                    expected[k]?.other = true                      // (a good file of this name is not this one)
                    try leaveOut(r, "skipped_overwritten") { $0.skippedOverwritten += 1 }
                    try wrongInCopy(r)
                    continue
                }
                if let a = expected[k], a.size < 0 { expected[k] = nil }
                if skipKeys.contains(k) {
                    skipMet.insert(k)
                    try leaveOut(r, "skipped_other") { $0.skippedOther += 1 }
                    continue
                }
                if partlyKeys.contains(k) { try note("partly_overwritten", r, "体检发现它有一部分已被别的文件覆盖：拷了，但里面可能有一段是别的文件的内容") }
                if let what = hit[k] { try note("hit_on_disk", r, what) }
            }
            entries.append(Entry(name: e.name, type: e.type, wanted: wanted, stored: nil, hasAppleDouble: hasDouble(e.name)))
        }
        var used = try giveNames(&entries, rel, dstRel, ddir)
        if entries.isEmpty, depth > 0, index[key]?.status != .emptyDir || index.dstRel(key, rel) != dstRel {
            // nothing in it would tell a check that it belongs to the copy
            let at = try row("DIR_EMPTY", size: 0, mtime: 0, btime: 0, ino: 0, sha: "-", rel, dstRel)
            index.put(rel, dstRel, CopyItem(status: .emptyDir, size: 0, mtime: 0, btime: 0, at: at))
        }
        if var it = index[key], it.status == .emptyDir {
            it.seen = pass
            index.set(key, it)
        }
        if pass == 1 && !isNew { findHalves(ddir, dstRel, entries.map { ($0.stored!, rel.child($0.name)) }) }

        var folders: [Entry] = []
        for x in entries where x.type != UInt8(DT_DIR) {
            try autoreleasepool {
                let sp = sdir.child(x.name), r = rel.child(x.name)
                var n = try apart(x, r, ddir, &used), dr = dstRel.child(n), dp = ddir.child(n)
                let st: stat
                do { st = try onSource("while looking at \(r.text)") { try io.lstat(sp) } } catch let e as SysError {
                    forget(r)
                    if try vanished(sp, e) { try gone(r, dr) } else { try fail(r, dr, "FAILED_STAT", "lstat", e.code) }
                    return
                }
                cameUp(r, st)
                if Destination.isAside(n), n != x.wanted, st.kind == S_IFREG, !used.contains(dest.nameKey(x.wanted)), dest.fitting(ddir, x.name, x.wanted) == x.wanted,
                   !(index[PathKey(r)].map { isSameVersion($0, st) } ?? false) {
                    // the copy of an older version had to make room once: that is no name for the new one
                    n = x.wanted
                    (dr, dp) = (dstRel.child(n), ddir.child(n))
                    used.insert(dest.nameKey(n))
                    notes[Note(kind: "name_changed", rel: r)] = nil
                }
                do {
                    switch st.kind {
                    case S_IFREG: if try copyFile(sp, dp, r, dr, st, hasAppleDouble: x.hasAppleDouble) { touched = true }
                    case S_IFLNK: if try copyLink(sp, dp, r, dr, st, hasAppleDouble: x.hasAppleDouble) { touched = true }
                    case S_IFDIR: folders.append(x)
                    default:                                       // a socket, a pipe: nothing in it that could be copied
                        count { $0.special += 1 }
                        try note("not_regular_file", r, "不是普通文件（" + String(st.st_mode, radix: 8) + "），里面没有可拷的内容")
                    }
                } catch Trouble.unwritable(let what, let code) {   // the others can still be copied
                    forget(r)
                    try fail(r, dr, "FAILED_WRITE", "write", code, what, st)
                }
                progress()
            }
        }
        for x in entries.filter({ $0.type == UInt8(DT_DIR) }) + folders {
            let sp = sdir.child(x.name), r = rel.child(x.name), n = try apart(x, r, ddir, &used), dr = dstRel.child(n), dd = ddir.child(n)
            index.nameFolder(r, n)
            do {
                if depth == 0, x.name == Self.trash { try copyTrash(sp, dd, r, dr) } else if try copySubfolder(sp, dd, r, dr, x.hasAppleDouble, depth) { touched = true }
            } catch Trouble.unwritable(let what, let code) {
                forget(r)
                try fail(r, dr, "DIR_UNWRITABLE", "mkdir", code, what, nil, folder: true)
            }
        }
        return touched
    }

    /// What every entry of a folder is called in the copy.  What was copied before keeps its name, whatever has come along
    /// since; then first come, first served.  Returns the keys of all these names.
    private func giveNames(_ entries: inout [Entry], _ rel: Bytes, _ dstRel: Bytes, _ ddir: Bytes) throws -> Set<String> {
        let real = Set(entries.map { dest.nameKey($0.name) })
        var used = Set<String>()
        for i in entries.indices {
            if let n = index.nameInCopy(rel.child(entries[i].name), type: entries[i].type, in: dstRel), used.insert(dest.nameKey(n)).inserted { entries[i].stored = n }
        }
        for i in entries.indices {
            let e = entries[i], r = rel.child(e.name)
            var stored = e.stored ?? e.wanted
            if e.stored == nil {
                // the destination cannot tell two names apart - or another name than its own, which is somebody else's, is wanted
                func taken(_ n: Bytes) -> Bool { used.contains(dest.nameKey(n)) || (n != e.name && real.contains(dest.nameKey(n))) }
                var k = 2
                while taken(stored) { stored = Destination.withRoom(e.wanted, " (exfat-dup-\(k))"); k += 1 }
                used.insert(dest.nameKey(stored))
            }
            let fits = dest.fitting(ddir, e.name, stored)
            if fits != stored { used.insert(dest.nameKey(fits)) }
            if fits != e.wanted && fits != e.name {
                if fits == stored, stored.text.contains(" (exfat-dup-") {
                    count { $0.collisions += 1 }
                    try note("name_collision", r, "和另一个重名，存成了 \(fits.text)")
                } else { try note("name_changed", r, (fits == stored && Destination.isAside(fits) ? "原来的名字被占着，存成了 " : "目标盘存不了这个名字，存成了 ") + fits.text) }
            }
            entries[i].stored = fits
        }
        return used
    }

    /// The name of an entry in the copy.  The disk can take two names for one that are different for this copier (it has its own
    /// table of letters): what it finds under this name is then another entry's, and this one gets another name.
    private func apart(_ x: Entry, _ r: Bytes, _ ddir: Bytes, _ used: inout Set<String>) throws -> Bytes {
        let name = x.stored!, p = ddir.child(name)
        guard name.contains(where: { $0 >= 0x80 }), try dest.look(p) != nil, let there = Sys.realName(p) else { return name }
        let k = dest.nameKey(there)
        if k == dest.nameKey(name) || !used.contains(k) { return name }
        var n = 2, new = name
        repeat {
            new = Destination.withRoom(x.wanted, " (exfat-dup-\(n))")
            n += 1
        } while try used.contains(dest.nameKey(new)) || dest.look(ddir.child(new)) != nil
        used.insert(dest.nameKey(new))
        count { $0.collisions += 1 }
        try note("name_collision", r, "和另一个重名，存成了 \(new.text)")
        return new
    }

    /// A folder with its dates and attributes.  True if it had to be made.
    private func copySubfolder(_ sp: Bytes, _ dd: Bytes, _ r: Bytes, _ dr: Bytes, _ hasAppleDouble: Bool, _ depth: Int) throws -> Bool {
        let st: stat
        do { st = try onSource("while looking at \(r.text)") { try io.lstat(sp) } } catch let e as SysError {
            forget(r)
            if try vanished(sp, e) { try gone(r, dr) } else { try fail(r, dr, "DIR_UNREADABLE", "dir_lstat", e.code, "", nil, folder: true) }
            return false
        }
        let key = PathKey(r)
        if metFolders.insert(key).inserted { undressed.insert(key) }      // (the last run may have been cut off before it got them)
        let before = try dest.look(dd), wasThere = before?.kind == S_IFDIR
        if !wasThere { undressed.insert(key) }
        let inside = try copyFolder(sp, dd, r, dr, st, depth: depth + 1)
        let made = try !wasThere && dest.look(dd)?.kind == S_IFDIR
        guard made || (wasThere && (inside || undressed.contains(key))) else { return false }
        var l = try dress(sp, dd, r, st, hasAppleDouble: hasAppleDouble, over: wasThere ? FinderMarks.unknown : nil)
        try setMarks(dd, st, r, also: wasThere ? before!.st_flags : 0, &l)
        if l.kinds.isEmpty { undressed.remove(key) } else { undressed.insert(key) }
        tell(r, l, st)
        return made
    }

    private func leaveOut(_ rel: Bytes, _ kind: String, _ f: (inout CopyStats) -> Void) throws {
        count(f)
        if pass == 1 { try err(kind, nil, rel) }
    }

    /// The Mac shows a file under the name of one that the check says it cannot show: this is either that one, or another one.
    private func cameUp(_ rel: Bytes, _ st: stat) {
        guard !expected.isEmpty else { return }
        let k = samePathKey(rel)
        guard let a = expected[k], a.size >= 0 else { return }
        if st.bytes == a.size && abs(Double(st.modified) - Double(a.mtime)) <= 2 { expected[k] = nil } else { expected[k]!.other = true }
    }

    /// What the check found on the disk, and the Mac has not shown.
    private func lookForHidden() {
        let how = "拷完点“读出来”，直接从盘上取"
            + (opt.found == nil && found != nil ? "（按 \(found!.when) 的体检；要是它已经删掉了，重新体检一次再拷）" : "")
        let noTrash = stats.trashUnread
        var n = twins.count
        for a in expected.values where !isLeftOut(a.rel, byCheck: false) && !(noTrash && a.rel.starts(with: Self.trash + [0x2F])) {
            let it = a.other ? nil : index.copy(PathKey(a.rel))
            if let i = it, a.size >= 0, i.status.isInCopy, i.size == a.size, abs(Double(i.mtime) - Double(a.mtime)) <= 2 { continue }     // copied before
            let p = a.other ? a.rel + Bytes(text: "（同名的另一个）") : a.rel
            if detail[p] != nil { continue }                       // it has shown up, but it could not be read
            detail[p] = ("NOT_SHOWN", (a.other ? "盘上有两个文件叫这个名字，体检找到的这一个 Mac 没给出来："
                                        : it != nil ? "体检在盘上找到了它，Mac 这次没显示，拷贝里是以前拷的一份：" : "体检在盘上找到了它，Mac 却没显示：") + how)
            n += 1
        }
        let more = max(0, min(found?.hiddenMore ?? 0, 1_000_000_000)), top = Bytes(text: ".")
        if more > 0 && detail[top] == nil { detail[top] = ("NOT_SHOWN", "体检报告里列不下的还有 \(more) 个 Mac 看不到的文件：" + how) }
        count { $0.notShown = n + more }
    }

    static let trash = Bytes(text: ".Trashes")
    /// macOS' and Windows' own folders at the top of a disk: search index, logs of changes and the like
    static let systemFolders: Set<String> = [".Spotlight-V100", ".fseventsd", ".TemporaryItems", "System Volume Information",
                                             ".DocumentRevisions-V100", ".exfatdoctor"]

    /// What is in the disk's Trash, under a name that Finder shows.  Not every Mac lets a program look into it: then the
    /// part that belongs to this person, or just a note.  An empty Trash makes no folder.
    private func copyTrash(_ sp: Bytes, _ dd: Bytes, _ r: Bytes, _ dr: Bytes) throws {
        enum Seen { case names([Bytes]), notAllowed, broken }
        func see(_ p: Bytes) throws -> Seen {
            do { return .names(try onSource("while listing \(r.text)") { try scan(p) }.map { $0.name }) } catch let e as SysError {
                return [EPERM, EACCES, ENOENT].contains(e.code) ? .notAllowed : .broken
            }
        }
        /// Is there anything in it, or anything that cannot be seen?
        func holdsFiles(_ p: Bytes, _ names: [Bytes]) throws -> Bool {
            let trivial = Bytes(text: ".DS_Store")
            for n in names where n != trivial {
                guard (try? io.lstat(p.child(n)))?.kind == S_IFDIR, case .names(let inside) = try see(p.child(n)) else { return true }
                if inside.contains(where: { $0 != trivial }) { return true }
            }
            return false
        }
        switch try see(sp) {
        case .names(let all):
            if try holdsFiles(sp, all) { _ = try copyFolder(sp, dd, r, dr, depth: 1) }
        case .broken:
            _ = try copyFolder(sp, dd, r, dr, depth: 1)           // that puts it on the list
        case .notAllowed:
            trashHidden = true
            let me = Bytes(text: String(getuid()))
            switch try see(sp.child(me)) {
            case .notAllowed:
                count { $0.trashUnread = true }
                try note("trash_unread", r, "系统没让看这块盘的废纸篓，里面的东西没有拷")
            case .broken, .names:
                var some = true
                if case .names(let own) = try see(sp.child(me)) { some = try holdsFiles(sp.child(me), own) }
                if some {
                    _ = try dest.makeFolder(dd)
                    _ = try copyFolder(sp.child(me), dd.child(me), r.child(me), dr.child(me), depth: 2)
                }
                try note("trash_partly", r, "只看得到你自己扔进废纸篓的：别的用户扔的系统没让看，没有拷")
            }
        }
    }

    // MARK: run

    /// Returns 0 everything is copied, 1 finished but some items could not be copied (or only in part), 2 stopped by an
    /// error, 3 stopped by the person.
    public func run() -> Int32 {
        var rc: Int32 = 0
        func failed(_ error: Error) {
            let m: String
            if case Trouble.unwritable? = error as? Trouble { m = "写目标盘出错，\(error)" } else { m = "\(error)" }
            log("FATAL: \(m)")
            rc = 2
        }
        let speed = pacer.map { "\($0.defaultMode.rawValue) \(Int($0.on))/\(Int($0.off)) idle \(Int($0.idleFull))" } ?? "full"
        log("START exfat-doctor \(ExFATDoctorVersion) src=\(opt.source) dst=\(opt.destination) skip_root=\(opt.skipRootNames.sorted()) skip_path=\(opt.skipPaths)"
            + " check=\(found == nil ? "none" : opt.found == nil ? "the earlier one" : "yes") overwritten=\(overwrittenKeys.count) expected=\(expected.count) xattrs=\(opt.copyXattrs) speed=\(speed)"
            + " source=\(srcID.fsType) \(srcID.uuid ?? "-") known=\(index.count) found_wrong=\(wrong.count)")
        defer { dest?.release() }
        do {
            try CopyOutcome().save(logDir: opt.logDir, tag: opt.tag)      // "not finished", until it is
            try prepare()
            let inside = mountPoints(below: src)
            var before = Set<Bytes>()
            while true {
                pass += 1
                folders = []
                count { $0.pass = Int(pass); $0.dirs = 0; $0.special = 0; $0.collisions = 0; $0.skippedSystem = 0; $0.skippedOverwritten = 0; $0.skippedOther = 0 }
                let away = stats.outages
                if pass == 2 {
                    let s = stats
                    log("going through the source once more: \(s.filesFailed + s.filesDamaged + s.dirsFailed) items to try again, and whether anything was missed or has changed")
                }
                _ = try copyFolder(src, dest.root, [], [], depth: 0)
                // one more time if the disk was away in between, or something failed that was all right the time before
                let failed = Set(detail.keys)
                if Int(pass) >= Self.maxPasses || (pass >= 2 && stats.outages == away && failed.isSubset(of: before)) { break }
                before = failed
            }
            let s = stats
            if s.filesCopied + s.filesSkipped + s.filesFailed + s.filesDamaged + s.symlinks + s.special == 0 && s.dirs < 2 {
                detail[Bytes(text: ".")] = ("EMPTY_SOURCE", "这块盘上没有可拷的东西")
            }
            let still = mountPoints(below: src)
            lost = inside.keys.filter { still[$0] == nil }.map { Bytes($0.dropFirst(src.count).drop { $0 == 0x2F }) }
            try lookForGone()
            try lookForHalves()
            lookForHidden()
            if trashHidden && !stats.trashUnread {
                var n = 0
                try eachPlace { key, rel, _ in
                    if let i = index[key], i.seen != 0, i.status != .emptyDir, rel.lastName != Self.finderNotes, rel.starts(with: Self.trash + [0x2F]) { n += 1 }
                }
                count { $0.trashCopied = n }
            }
            for p in lost { detail[p] = ("DIR_UNREADABLE", "这里接着的另一块盘中途断开了：接好以后再拷一次") }
            for p in opt.skipPaths where !skipMet.contains(samePathKey(Bytes(text: Self.inside(p, [opt.source])))) {
                try note("skip_unmatched", Bytes(text: p), "要求不拷它，可是盘上没有这个路径：看看是不是写错了")
            }
            try dressTop()
            try dest.flush()
        } catch Trouble.stopped {
            rc = 3
        } catch { failed(error) }
        do {
            let n = try writeProblems()
            count { $0.problems = n; $0.notes = notes.count }
            if rc == 0 && n > 0 { rc = 1 }
            if fsync(manifest.fd) != 0 && ![ENOTSUP, EINVAL].contains(errno) { throw Trouble.fatal("写不了拷贝清单 \(manifest.path)：\(errorText(errno))") }
            try CopyOutcome(finished: rc < 2, code: rc, problems: n, when: nowText(), lines: index.lines).save(logDir: opt.logDir, tag: opt.tag)
        } catch { if rc == 2 { log("\(error)") } else { failed(error) } }      // (what went wrong first is the reason)
        progress(force: true)
        let json = (try? JSONEncoder().encode(stats)).map { String(decoding: $0, as: UTF8.self) } ?? ""
        log((rc == 3 ? "STOPPED " : rc == 2 ? "FAILED " : "FINISHED ") + json + " elapsed_s=\(Int(monotonic() - t0))")
        return rc
    }

    private func prepare() throws {
        dest = try Destination(opt.destination)
        let top = dest.root, log = opt.logDir, tag = Bytes(text: opt.tag + ".")
        dest.onWork = { [unowned self] in
            if stop.isSet { throw Trouble.stopped }
            progress()
        }
        dest.mustStay = { $0.lastName.starts(with: tag) && $0.folder == Bytes(text: log) || holds($0.text, log) }
        dest.onRenamed = { [unowned self] p, why, new in
            count { $0.keptAside += 1 }
            let was = p.starts(with: top) ? Bytes(p.dropFirst(top.count).drop { $0 == 0x2F }) : p
            try note("kept_aside", was, "\(why)那一份改名为 \(new)")
            try follow(was, was.folder.child(Bytes(text: new)))
        }
        if log.hasPrefix(opt.destination + "/"),
           let there = try? io.list(src.child(Bytes(text: String(log.dropFirst(opt.destination.utf8.count + 1))))), there.contains(where: { $0.name.starts(with: tag) }) {
            // the source is a copy with such lists itself, and these would go to the same place
            throw Trouble.fatal("拷贝记录占着 \(log) 的位置：请换一个记录文件夹")
        }
        try checkPlace()
        if onSamePhysicalDisk(srcNode, dest.node) {
            self.log("WARNING: the copy goes to the same physical disk as the source: if that disk fails or is erased, both are gone")
            try note("same_disk", Bytes(text: "."), "拷贝和原盘在同一块硬盘上：这块硬盘坏了或被抹掉，两份都没了")
        }
        if srcID.fsType == "exfat" && srcID.size > sixteenTiB && found == nil {
            try note("exfat_over_16tib", Bytes(text: "."), "大于 16 TiB 的 exFAT 盘：Mac 不一定看得到全部内容，要先体检")
        }
    }

    /// A folder that is copied has tags, a comment and dates of its own.  The folder of the copy gets them, if this copier has made
    /// it; locked or hidden it would only be in the way.  (With a whole disk there is nothing of that kind.)
    private func dressTop() throws {
        guard madeTop, srcID.mount != opt.source, var st = try? io.lstat(src) else { return }
        st.st_flags = 0
        let top = Bytes(text: "."), double = !xattrNative && (try? io.lstat(src.folder.child(Bytes(text: "._") + src.lastName))) != nil
        tell(top, try dress(src, dest.root, top, st, hasAppleDouble: double, over: FinderMarks.unknown), st)
    }

    /// How many of the files that this run copied or found in the copy `isListed` does not know (by their path on the source).
    func notListed(_ isListed: (PathKey) -> Bool) -> Int { index.countInCopy { !isListed($0) } }

    /// Closes the lists (another copy with the same log folder can begin).
    public func close() { manifest.close(); errors.close(); logFile.close() }

    /// What the list knows and this run did not come to.
    private func lookForGone() throws {
        others = index.idents(pass)
        for (key, rel) in index.names {
            guard let it = index[key], it.seen != pass, it.status.isBad, !it.status.isWritten, !isHidden(rel) else { continue }
            if trashHidden && rel == Self.trash { try settle(key, rel, index.dstRel(key, rel)); continue }      // a note says that already
            if trashHidden && rel.starts(with: Self.trash + [0x2F]) { continue }
            try gone(rel, index.dstRel(key, rel))
        }
        guard index.hasUnseen else { return }
        // Something that was copied before and that is not on the source any more stays in the copy.  But if the person has deleted it
        // there as well, or moved it, no check can find it, and no further run either.
        var away: [(key: PathKey, rel: Bytes, dst: Bytes, missing: Bool)] = [], elsewhere = Set<Bytes>()
        /// (a folder that has the place of a file now is not its copy)
        func isAway(_ dst: Bytes, _ it: CopyItem) throws -> Bool {
            try dest.look(dest.root.child(dst)).map { ($0.kind == S_IFDIR) != (it.status == .emptyDir) } ?? true
        }
        try eachPlace(all: true) { key, rel, dst in
            guard let it = index[key], it.seen == 0, it.kind == .none, it.status.isInCopy || it.status == .yours || it.status == .emptyNow,
                  !isHidden(rel), !(trashHidden && rel.starts(with: Self.trash + [0x2F])) else { return }
            let up = dst.folder
            if elsewhere.insert(up).inserted { findHalves(dest.root.child(up), up, []) }
            if try isAway(dst, it) { away.append((key, rel, dst, true)) }
            else if it.status.isBad, let why = isLeftOut(rel) ? "这次不拷它" : isWhole(Ident(number: it.ino, size: it.size, date: it.mtime))
                        ? "原盘上它改了名，按新名字拷全了" : opt.forgetGone ? "原盘上没有它了" : nil {
                try note("half_left", rel, why + "；拷贝里有以前拷的一份，不完整：用不着的话可以删掉")
                away.append((key, rel, dst, false))
            } else if let k = try owner(of: dst), k != key {      // the copy of another path lies there
                away.append((key, rel, dst, false))
            }
        }
        var there: [Bytes: Bool] = [:], tops: [Bytes: Int] = [:]
        func isThere(_ folder: Bytes) throws -> Bool {
            if let t = there[folder] { return t }
            let t = try dest.look(dest.root.child(folder)) != nil
            there[folder] = t
            return t
        }
        let held = try away.contains { $0.missing } ? contents(except: Set(away.map { $0.key })) : []
        for (key, rel, dst, missing) in away {
            guard let it = index[key] else { continue }
            if missing {                                          // really?  Its disk can have been away for a moment, or have gone
                if try !isAway(dst, it) { continue }
                if !dest.here() { throw dest.trouble("看不了 \(dst.text)", SysError("lstat", ENOENT)) }
            }
            let content = try shaKey(cells(it)[5])
            try settle(key, rel, dst)
            if !missing || it.status == .emptyDir || it.status == .symlink || (it.status == .ok && it.size == 0) || isLeftOut(rel) || hasNewName(it)
                || content.map(held.contains) ?? false || rel.lastName == Self.finderNotes || rel.lastName.starts(with: [0x2E, 0x5F]) { continue }
            var (r, d) = (rel, dst)
            while !r.folder.isEmpty, !d.folder.isEmpty, try !isThere(d.folder) { (r, d) = (r.folder, d.folder) }
            tops[r, default: 0] += r == rel ? 0 : 1
        }
        // Whoever has deleted it on the source because it was in the copy has to hear of that; once is enough.
        for (r, n) in tops where detail[r] == nil {
            let what = "以前拷过，现在原盘上和拷贝里都没有它了" + (n > 0 ? "（里面的 \(n) 个文件）" : "")
            try err("gone_both", nil, r, what)
            detail[r] = ("GONE_BOTH", what + "。是你删的就不用管：只说这一次")
        }
    }

    /// What the files that lie in the copy hold: the beginning of every SHA-256.
    private func contents(except: Set<PathKey>) throws -> Set<UInt64> {
        var all = Set<UInt64>()
        let end = index.lines
        try readList(manifest.path) { l in
            guard l.count >= 8, l.whole, l.number <= end, let sha = shaKey(l.bytes(5)) else { return }
            let k = PathKey(l.path(6))
            if let i = index.copy(k), i.status.isWritten, i.line == UInt32(clamping: l.number), !except.contains(k) { all.insert(sha) }
        }
        return all
    }

    /// Unfinished files in a folder of the copy that an earlier run has left, an older version, or the Python tool.  `entries`: what
    /// this folder has, by its name there.
    private func findHalves(_ ddir: Bytes, _ dstRel: Bytes, _ entries: [(name: Bytes, rel: Bytes)]) {
        guard let names = try? Sys.list(ddir).map({ $0.name }) else { return }
        let left = names.filter { n in [Self.partialSuffix, Self.pythonSuffix].contains { n.count > $0.utf8.count && n.text.hasSuffix($0) } }
        if left.isEmpty { return }
        var whose: [String: Bytes] = [:]
        for e in entries {
            whose[dest.nameKey(dest.partialPath(ddir.child(e.name)).lastName)] = e.rel
            whose[dest.nameKey(e.name + Bytes(text: Self.pythonSuffix))] = e.rel
        }
        let own = Set(entries.map { dest.nameKey($0.name) })      // (the source can be a copy with such files itself)
        for n in left where !own.contains(dest.nameKey(n)) {
            let p = dstRel.child(n)
            if halves[p] == nil { halves[p] = .some(whose[dest.nameKey(n)]) }
        }
    }

    /// Large files that were copied by half when the last run ended, and that did not come up this time: nobody has all of them.  Other
    /// unfinished files are of no use any more.
    private func lookForHalves() throws {
        func size(_ p: Bytes) throws -> Int64 { try dest.look(p).map { $0.kind == S_IFREG ? $0.bytes : 0 } ?? 0 }
        /// (The dates of the folders in the copy are set already: what is done in one of them now is not to show there.)
        func quietly(_ p: Bytes, _ f: () throws -> Void) rethrows {
            let up = p.folder, was = try? Sys.lstat(up)
            defer { if let w = was { try? Sys.setTimes(up, created: w.st_birthtimespec, modified: w.st_mtimespec) } }
            try f()
        }
        func drop(_ tmp: Bytes) { quietly(tmp) { try? Sys.unlink(tmp) } }
        func part(_ tmp: Bytes, _ n: Int64) -> String { "拷到的那一部分（\(humanBytes(UInt64(n)))）是拷贝里的 \(tmp.lastName.text)" }
        func say(_ rel: Bytes, _ tmp: Bytes, _ n: Int64) throws {
            let what = part(tmp, n)
            if isLeftOut(rel) { try note("half_left", rel, "上次拷到一半，这次不拷它；" + what + "，用不着的话可以删掉") }
            else if opt.forgetGone || n < Int64(Self.threadMin) { try note("half_left", rel, "上次没拷完，这次原盘上没有它了；" + what + "，用不着的话可以删掉") }
            else { detail[rel] = ("HALF_COPIED", "上次拷到一半就停了，这次原盘上看不到它了：" + what) }
        }
        for (name, _) in (try? Sys.list(Bytes(text: file(".partial")))) ?? [] where name.text.hasSuffix(".tsv") {
            let path = file(".partial/" + name.text)
            guard let h = PieceRecord.whose(path) else { continue }
            let rel = tsvUnescape(Bytes(text: h.rel)), isGone = detail[rel]?.status == "GONE_UNCOPIED"
            if begun.contains(name.text) && !isGone { continue }
            let tmp = dest.partialPath(dest.root.child(tsvUnescape(Bytes(text: h.dst)))), n = try size(tmp)
            growing.insert(PathKey(tmp))
            if isGone && n > 0 { detail[rel]!.why += "。" + part(tmp, n) }
            if detail[rel] != nil || isHidden(rel) { continue }
            if n == 0 || (index[PathKey(rel)]?.seen ?? 0) != 0 || isWhole(h.id) {
                // all of it is in the copy by now, perhaps under another name: this copier's own half of it is of no use any more
                if try dest.look(tmp)?.kind == S_IFREG { drop(tmp) }
                try? Sys.unlink(Bytes(text: path))
            } else if hasNumbers, h.id.number != 0, let all = others, isAmong(all, h.id) {
                try note("half_left", rel, "原盘上它改了名，按新名字没有拷全；以前" + part(tmp, n))
            } else if opt.forgetGone && !isLeftOut(rel) && n >= Int64(Self.threadMin) {
                let place = tsvUnescape(Bytes(text: h.dst)), was = handling
                handling = try owner(of: place)                       // (what lies under its name stays what it is)
                defer { handling = was }
                try quietly(tmp) { try dest.moveAside(tmp, as: dest.root.child(place), label: "以前没拷完的", why: "以前没拷完的") }
                try? Sys.unlink(Bytes(text: path))
            } else { try say(rel, tmp, n) }
        }
        for (p, rel) in halves.sorted(by: { $0.key.lexicographicallyPrecedes($1.key) }) {
            let tmp = dest.root.child(p), n = try size(tmp), own = p.text.hasSuffix(Self.partialSuffix)
            if growing.contains(PathKey(tmp)) || (n == 0 && !own) { continue }
            guard let r = rel else {
                let r = Bytes(p.dropLast(own ? Self.partialSuffix.utf8.count : Self.pythonSuffix.utf8.count))
                if n == 0 { drop(tmp) } else if detail[r] == nil && !isHidden(r) { try say(r, tmp, n) }
                continue
            }
            if own {
                if let i = index[PathKey(r)] { if !i.status.isBad { drop(tmp) } }
                else if n == 0 { drop(tmp) } else if detail[r] == nil && !isHidden(r) { try say(r, tmp, n) }      // (a folder has its name now)
            }
            else { try note("half_left", r, "rescue_copy.py 没拷完时留下的 \(tmp.lastName.text)（\(humanBytes(UInt64(n)))）：已经用不着了，可以删掉") }
        }
    }

    /// Is it in a folder that could not be read?  (Then that is what is said.)
    private func isHidden(_ rel: Bytes) -> Bool {
        if lost.contains(where: { rel == $0 || rel.starts(with: $0 + [0x2F]) }) { return true }
        var up = rel.folder
        while !up.isEmpty {
            if index[PathKey(up)]?.status == .dirBad { return true }
            up = up.folder
        }
        return index[PathKey(up)]?.status == .dirBad
    }

    /// Was it, or a folder that it is in, left out on purpose?
    private func isLeftOut(_ rel: Bytes, byCheck: Bool = true) -> Bool {
        var p = rel
        while !p.isEmpty {
            let k = samePathKey(p), up = p.folder
            if skipKeys.contains(k) { skipMet.insert(k); return true }
            if byCheck && overwrittenKeys.contains(k) { return true }
            if up.isEmpty { return p == Self.trash ? opt.trashName == nil : opt.skipRootNames.contains(p.text) }
            p = up
        }
        return false
    }

    /// <tag>.problems.tsv: what is wrong now.  Returns the number of items that are not completely copied.
    private func writeProblems() throws -> Int {
        var rows = detail.map { (kind: $0.value.status, why: $0.value.why, rel: $0.key) }
        for (key, rel) in index.names {                            // known from an earlier run, not reached in this one
            guard let it = index[key], it.status.isBad, it.kind == .none, detail[rel] == nil, !isLeftOut(rel) else { continue }
            let why = it.status.isWritten && others != nil && !isHidden(rel) ? "原盘上没有它了，拷贝里以前拷的那一份不完整：用不着的话把它删掉，再拷一次就不再提" : "上一次拷贝时留下的"
            rows.append((try cells(it)[0].text, why, rel))
        }
        for (i, r) in rows.enumerated() where r.kind == "GONE_UNCOPIED" || r.kind.hasPrefix("FAILED_") && r.kind != "FAILED_XATTR" {
            let key = PathKey(r.rel), to = index.dstRel(key, r.rel)
            guard let dest, let o = index.copy(key), (try? look(dest.root.child(to), to, o))??.whose == .ours else { continue }
            rows[i].why += (r.why.isEmpty ? "" : "；") + (o.status == .ok ? "拷贝里还留着更早拷好的一份" : "拷贝里还留着更早拷的一份，不完整")
        }
        rows.sort { $0.rel.lexicographicallyPrecedes($1.rel) }
        var b = Bytes(text: "kind\tdetail\trelpath\n")
        let more = notes.map { (kind: $0.key.kind, why: $0.value, rel: $0.key.rel) }
            .sorted { $0.kind != $1.kind ? $0.kind < $1.kind : $0.rel.lexicographicallyPrecedes($1.rel) }
        for r in rows + more { b += Bytes(text: r.kind + "\t") + tsvEscape(Bytes(text: r.why)) + [0x09] + (r.rel.isEmpty ? [0x2E] : tsvEscape(r.rel)) + [0x0A] }
        let path = file(".problems.tsv")
        do { try replaceFile(path, b) } catch { throw Trouble.fatal("写不了问题清单 \(path)：\(error)") }
        return rows.count
    }
}

// MARK: - what is known about every item

struct CopyItem {
    enum Status: UInt8 {
        case none, ok, damaged, short, shrunk, symlink, emptyDir, dirOK, gone, dirBad, failed, emptyNow, yours

        init(_ s: String) {
            switch s {
            case "OK": self = .ok
            case "DAMAGED": self = .damaged
            case "SHORT": self = .short
            case "SHRUNK": self = .shrunk
            case "SYMLINK": self = .symlink
            case "DIR_EMPTY": self = .emptyDir
            case "DIR_OK": self = .dirOK
            case "GONE", "SPECIAL", "TAKEN": self = .gone
            case "EMPTY_NOW": self = .emptyNow
            case "YOURS", "REPLACED": self = .yours
            default: self = s.hasPrefix("DIR_") ? .dirBad : .failed
            }
        }

        var text: String {
            switch self {
            case .none, .gone: return "GONE"
            case .ok: return "OK"
            case .damaged: return "DAMAGED"
            case .short: return "SHORT"
            case .shrunk: return "SHRUNK"
            case .symlink: return "SYMLINK"
            case .emptyDir: return "DIR_EMPTY"
            case .dirOK: return "DIR_OK"
            case .dirBad: return "DIR_UNREADABLE"
            case .failed: return "FAILED"
            case .emptyNow: return "EMPTY_NOW"
            case .yours: return "YOURS"
            }
        }
        var isWritten: Bool { self == .ok || self == .damaged || self == .short || self == .shrunk }
        /// Something that a copier has made lies in the copy.
        var isInCopy: Bool { isWritten || self == .symlink || self == .emptyDir }
        var isBad: Bool { self == .damaged || self == .short || self == .shrunk || self == .dirBad || self == .failed }
    }

    /// What could not be brought along with something that is right otherwise.
    struct Lack: OptionSet {
        let rawValue: UInt8
        static let unread = Lack(rawValue: 1)          // A  attributes that are lost: they could not be read
        static let refused = Lack(rawValue: 2)         // a  attributes that the destination did not take
        static let dates = Lack(rawValue: 4)           // d
        static let marks = Lack(rawValue: 8)           // m  locked, hidden, permissions
        private static let letters: [(Character, Lack)] = [("A", .unread), ("a", .refused), ("d", .dates), ("m", .marks)]
        var text: String { isEmpty ? "-" : String(Self.letters.filter { contains($0.1) }.map { $0.0 }) }
        init(rawValue: UInt8) { self.rawValue = rawValue }
        init(_ s: String) { self = Lack(Self.letters.filter { s.contains($0.0) }.map { $0.1 }) }
    }

    /// What became of it in this run.
    enum Kind: UInt8 { case none, new, kept, failed, damaged, link, dirBad }

    var status: Status
    var kind = Kind.none
    var seen: UInt8 = 0                    // the last pass that came to it
    var lack: Lack = []
    var nsec: Int32 = -1                   // the part of mtime below a second; -1: not known
    var stamp: Int64 = -1                  // see `Copier.stamp`; -1: not known, -2: it had been changed just before
    var ino: UInt64 = 0                    // the number of the file on the source; 0: not known
    var made: UInt32 = 0                   // the line of when this copy was made; 0: it is the last one
    var line: UInt32 = 0                   // its last line in the manifest, and where that begins
    var offset: UInt64 = 0
    var size: Int64 = 0
    var mtime: Int64 = 0
    var btime: Int64 = 0
    var dstMtime: Double = 0
    var bad: Int64 = 0                     // bytes of the original that are not in the copy; -1: not known

    init(status: Status, size: Int64, mtime: Int64, btime: Int64, dstMtime: Double = 0, bad: Int64 = 0, at: (line: UInt32, offset: UInt64)) {
        self.status = status; self.size = size; self.mtime = mtime; self.btime = btime
        self.dstMtime = dstMtime; self.bad = bad; line = at.line; offset = at.offset
    }

    /// What a check says is about the copy that was made with this line.
    var copyLine: UInt32 { made != 0 ? made : line }

    /// How large the copy is (the source can have been cut short while it was read); nil if that is not known.
    var sizeInCopy: Int64? { status != .short ? size : bad < 0 ? nil : size - bad }

    /// Two sets of size, modification and creation date: the same version of a file?  exFAT dates that were written
    /// without a time zone move when the Mac's time zone changes - both dates by the same step.
    static func isSameVersion(_ a: (size: Int64, mtime: Int64, btime: Int64), _ b: (size: Int64, mtime: Int64, btime: Int64)) -> Bool {
        let (d, over) = b.mtime.subtractingReportingOverflow(a.mtime), (c, over2) = b.btime.subtractingReportingOverflow(a.btime)
        guard a.size == b.size else { return false }
        return a.mtime == b.mtime || (!over && !over2 && d % 900 == 0 && (-93_600 ... 93_600).contains(d) && (d - 1 ... d + 1).contains(c))
    }
}

/// The last manifest line of every path (a copy can have millions of files: the paths themselves are kept only for what
/// is wrong, or stored under another name).
final class CopyIndex {
    private var items: [PathKey: CopyItem] = [:]
    private var otherName: [PathKey: Bytes] = [:]
    private(set) var names: [PathKey: Bytes] = [:]                 // of what is wrong now
    private var wrote: [PathKey: CopyItem] = [:]                   // the line of its copy, when a later try failed
    private var folders: [PathKey: Bytes] = [:]                    // the names of folders in the copy; empty: the same as on the source
    private var lastFolder: (rel: Bytes, dst: Bytes) = ([], [])
    var lines: UInt32 = 0
    var count: Int { items.count }
    /// The numbers that the files had on the source when this was first asked.
    private(set) lazy var numbers: Set<UInt64> = {
        var s = Set<UInt64>()
        for d in [items, wrote] { for i in d.values where i.ino != 0 && i.status.isWritten { s.insert(i.ino) } }
        return s
    }()

    subscript(_ k: PathKey) -> CopyItem? { items[k] }

    /// What the list says about the copy that lies there - also when the last try to copy it again has failed.
    func copy(_ k: PathKey) -> CopyItem? { items[k].flatMap { $0.status.isInCopy ? $0 : nil } ?? wrote[k] }

    func set(_ k: PathKey, _ it: CopyItem) { items[k] = it }
    func setCopy(_ k: PathKey, _ it: CopyItem) { wrote[k] = it }

    func put(_ rel: Bytes, _ dstRel: Bytes, _ it: CopyItem) {
        let k = PathKey(rel)
        if it.status.isInCopy || it.status == .yours { wrote[k] = nil } else if let old = items[k], old.status.isInCopy { wrote[k] = old }
        items[k] = it
        otherName[k] = dstRel == rel ? nil : dstRel
        names[k] = it.status.isBad ? rel : nil
        if it.status == .dirBad || it.status == .emptyDir { nameFolder(rel, dstRel.lastName) }
        nameFolders(rel.folder, dstRel.folder)
    }

    func remove(_ k: PathKey) { items[k] = nil; names[k] = nil }

    /// Its copy belongs to another path now.
    func take(_ k: PathKey) { remove(k); wrote[k] = nil; otherName[k] = nil }

    /// Is there anything that this run has not come to?
    var hasUnseen: Bool { items.values.contains { $0.seen == 0 && $0.status != .gone && $0.status != .dirOK } }

    /// The files that the last pass has come to, and what is in the copy as it was on the source before.  (What could not be copied in an
    /// earlier pass, and is not listed any more, is not "there under another name".)
    func idents(_ pass: UInt8) -> Set<Copier.Ident> {
        var s = Set<Copier.Ident>()
        for i in items.values where i.ino != 0 && i.size > 0 && (i.seen == pass || (i.seen != 0 && !i.status.isBad)) { s.insert(Copier.Ident(number: i.ino, size: i.size, date: i.mtime)) }
        return s
    }

    /// The files that are in the copy as they are on the source, by their number there.
    func copiedNumbers() -> [UInt64: PathKey] {
        var m: [UInt64: PathKey] = [:]
        for (k, i) in items where i.seen != 0 && i.ino != 0 && i.status == .ok { m[i.ino] = k }
        return m
    }

    func countInCopy(_ which: (PathKey) -> Bool) -> Int {
        items.reduce(0) { n, x in
            [.new, .kept, .damaged, .link].contains(x.value.kind) && x.value.status.isInCopy && which(x.key) ? n + 1 : n
        }
    }

    func dstRel(_ k: PathKey, _ rel: Bytes) -> Bytes { otherName[k] ?? rel }

    func nameFolder(_ rel: Bytes, _ stored: Bytes) { folders[PathKey(rel)] = stored == rel.lastName ? [] : stored }

    /// A line about something in a folder says what that folder and the ones above it are called in the copy.
    private func nameFolders(_ rel: Bytes, _ dst: Bytes) {
        if rel == lastFolder.rel && dst == lastFolder.dst { return }
        lastFolder = (rel, dst)
        var (r, d) = (rel, dst)
        while !r.isEmpty && !d.isEmpty {
            nameFolder(r, d.lastName)
            (r, d) = (r.folder, d.folder)
        }
    }

    /// The name that an entry of a folder got before, if its copy is in this folder of the copy.
    func nameInCopy(_ rel: Bytes, type: UInt8, in dstFolder: Bytes) -> Bytes? {
        let k = PathKey(rel)
        if type != UInt8(DT_DIR), let it = items[k], it.status != .dirBad, it.status != .emptyDir {
            let d = dstRel(k, rel)
            return d.folder == dstFolder ? d.lastName : nil
        }
        guard type == UInt8(DT_DIR) || type == UInt8(DT_UNKNOWN), let n = folders[k] else { return nil }
        return n.isEmpty ? rel.lastName : n
    }

    /// Reads the list of earlier runs; returns how many files of `doubtful` have to be copied again (see
    /// `resumedByOldVersion`; a line of this version, with more columns, clears the doubt).  nil: every large one is.
    func load(_ path: String, doubtful: Set<PathKey>?) throws -> Int {
        var again = Set<PathKey>()
        try readList(path) { l in
            guard l.whole else { return }                          // cut off by a crash
            lines = UInt32(clamping: l.number)
            guard l.isItem, let size = l.size(1), let mtime = l.int(2), let btime = l.int(3) else { return }
            let rel = l.path(6), k = PathKey(rel), word = l.text(0)
            if word == "TAKEN" { return take(k) }
            var st = CopyItem.Status(word)
            if l.count == 8 && st.isWritten && doubtful?.contains(k) ?? (size >= Int64(Copier.threadMin)) { st = .damaged; again.insert(k) } else { again.remove(k) }
            let date = l.count > 8 ? Double(l.text(8)).flatMap { $0.isFinite ? $0 : nil } : nil
            var it = CopyItem(status: st, size: size, mtime: mtime, btime: btime, dstMtime: date ?? Double(mtime),
                              bad: l.size(9) ?? -1, at: (UInt32(clamping: l.number), l.offset))
            if l.count > 10 { it.lack = CopyItem.Lack(l.text(10)) }
            if let n = l.int(11), (0 ..< 1_000_000_000).contains(n) { it.nsec = Int32(n) }
            it.stamp = l.int(13) ?? -1
            it.made = l.int(15).flatMap { (1 ... Int64(UInt32.max)).contains($0) ? UInt32($0) : nil } ?? 0
            it.ino = UInt64(l.text(4)) ?? 0
            put(rel, l.path(7), it)
        }
        return again.count
    }
}

/// What has been copied of one large file: a line "piece number, SHA-256 of the piece" for every 8 MiB piece, added after
/// the piece was written.  If it could not be read completely, the line says too where the zeros are: "OFFSET+LENGTH,...".
final class PieceRecord {
    let path: String
    private(set) var have: [Int: String] = [:]
    private(set) var part: [Int: (sha: String, bad: [Range<Int>])] = [:]
    var isEmpty: Bool { have.isEmpty && part.isEmpty }
    private let head: String
    private var file: AppendFile?

    init(path: String, head: [String: Any], pieces: Int) {
        self.path = path
        self.head = (try? JSONSerialization.data(withJSONObject: head, options: .sortedKeys)).map { String(decoding: $0, as: UTF8.self) } ?? ""
        guard let d = try? Data(contentsOf: URL(fileURLWithPath: path)) else { return }
        let lines = d.split(separator: 0x0A, omittingEmptySubsequences: false)
        guard let first = lines.first, String(decoding: first, as: UTF8.self) == self.head, !self.head.isEmpty else { return }
        for l in lines.dropFirst().dropLast() {                    // the part after the last line end: cut off by a crash
            let p = l.split(separator: 0x09, omittingEmptySubsequences: false).map { String(decoding: $0, as: UTF8.self) }
            guard p.count >= 2, let i = Int(p[0]), (0 ..< pieces).contains(i) else { continue }
            have[i] = nil
            part[i] = nil
            guard p[1].count == 64, p[1].allSatisfy({ $0.isHexDigit }) else { continue }
            if p.count == 2 { have[i] = p[1]; continue }
            let bad = p[2].split(separator: ",").map { $0.split(separator: "+").compactMap { Int($0) } }
            if !bad.isEmpty, bad.allSatisfy({ $0.count == 2 && $0[0] >= 0 && (1 ... Copier.chunk).contains($0[1]) && $0[0] <= Copier.chunk - $0[1] }) {
                part[i] = (p[1], bad.map { $0[0] ..< $0[0] + $0[1] })
            }
        }
    }

    /// Which file a record is about: its path on the source, the one in the copy, and what else tells it.
    static func whose(_ path: String) -> (rel: String, dst: String, id: Copier.Ident)? {
        guard let d = try? Data(contentsOf: URL(fileURLWithPath: path)), let first = d.split(separator: 0x0A, maxSplits: 1).first,
              let j = (try? JSONSerialization.jsonObject(with: first)) as? [String: Any], let r = j["path"] as? String, let c = j["copy"] as? String,
              !r.isEmpty, !c.isEmpty else { return nil }
        func number(_ k: String) -> NSNumber { j[k] as? NSNumber ?? 0 }
        return (r, c, Copier.Ident(number: number("ino").uint64Value, size: number("size").int64Value, date: number("mtime").int64Value))
    }

    func clear() { have = [:]; part = [:] }

    /// Start writing: go on with the old record, or with a new one if there was nothing usable in it.
    func begin() throws {
        try FileManager.default.createDirectory(atPath: (path as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
        if isEmpty { try replaceFile(path, Bytes(text: head + "\n")) }
        file = try AppendFile(path)
    }

    func reset() throws {
        clear()
        file?.close()
        try begin()
    }

    func put(_ i: Int, _ sha: String, _ bad: [Range<Int>]) throws {
        try file?.write(Bytes(text: "\(i)\t\(sha)" + (bad.isEmpty ? "" : "\t" + bad.map { "\($0.lowerBound)+\($0.count)" }.joined(separator: ",")) + "\n"))
    }

    func close(finished: Bool) {
        file?.close()
        file = nil
        if finished { try? Sys.unlink(Bytes(text: path)) }         // this copier's own note about its own temporary file
    }
}

/// Bounded hand-over between the reading thread and the writer.
final class PieceQueue<T> {
    enum Next { case item(T); case end(Error?); case waiting }
    private var items: [T] = []
    private var ended = false, error: Error?
    private var drained = false
    private let cond = NSCondition()
    private let capacity: Int

    init(capacity: Int) { self.capacity = capacity }

    /// False when nobody wants any more.
    func put(_ x: T) -> Bool {
        cond.lock()
        defer { cond.unlock() }
        while items.count >= capacity && !drained { cond.wait() }
        if drained { return false }
        items.append(x)
        cond.broadcast()
        return true
    }

    func finish(_ e: Error?) {
        cond.lock()
        ended = true
        error = e
        cond.broadcast()
        cond.unlock()
    }

    /// The next one; `.waiting` when none came for `timeout` seconds.
    func get(timeout: Double) -> Next {
        cond.lock()
        defer { cond.unlock() }
        if items.isEmpty && !ended { _ = cond.wait(until: Date().addingTimeInterval(timeout)) }
        if !items.isEmpty {
            let x = items.removeFirst()
            cond.broadcast()
            return .item(x)
        }
        return ended ? .end(error) : .waiting
    }

    /// Lets a waiting reader finish: from now on put() takes nothing.
    func drain() {
        cond.lock()
        drained = true
        items.removeAll()
        cond.broadcast()
        cond.unlock()
    }
}

extension Array where Element == UInt8 {
    /// The last place where `x` stands.
    func lastRange(of x: Bytes) -> Range<Int>? {
        guard count >= x.count, !x.isEmpty else { return nil }
        var i = count - x.count
        while i >= 0 {
            if self[i] == x[0] && self[i ..< i + x.count].elementsEqual(x) { return i ..< i + x.count }
            i -= 1
        }
        return nil
    }
}
