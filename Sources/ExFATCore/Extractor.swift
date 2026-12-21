import Foundation
import Darwin

public struct ExtractStats: Codable {
    public var folders = 0
    public var files = 0                 // read out completely, the ones from an earlier run included
    public var bytes: UInt64 = 0         // of what was read out; what is missing in it is not counted
    public var damaged = 0               // read out, but a part is missing (zeros there, or the end) or may be another file's
    public var failed = 0                // not read out at all, or not found
    public var foldersUnread = 0         // folders that could not be read: what is in them is not known
    public var filesTotal = 0
    public var bytesTotal: UInt64 = 0
    public var alreadyThere = 0          // of `files`: finished in an earlier run, not read again
    public var hidden = 0                // of `filesTotal`: the ones that the Mac cannot see
    public var afterCopy = false         // what the finished copy has was left out, and all that it lacks was read
    public var skippedOverwritten = 0    // left out: files and folders of which the check says that others have their place now
    public var problems = 0              // at the end: in the list, also those of earlier runs that are still open
    public var notes = 0                 // at the end: things to know in the list; skippedOverwritten is in it
    public init() {}
}

/// Copies files straight from the disk, without macOS' exFAT driver: the ones the Mac cannot see, and the ones that it
/// should show but did not (a folder that reaches beyond 16 TiB can look fine and still be refused).  Reads the device
/// only (O_RDONLY); writes the copies under `destination`, where nothing that is there already is overwritten.
///
/// With the list of a finished copy, everything that is on the disk and not in that copy is read; without one, the files
/// the Mac cannot see and all in and below folders that reach beyond the line - or, before a copy is made (`hiddenOnly`), only
/// the files the Mac cannot see: the rest is the copy's.  Run it again after a stop: what is there already is not read again,
/// and what could not be read (completely) is tried once more.
///
/// <tag>.manifest.tsv   one line per file, for `verify` too; the last line of a file counts
/// <tag>.problems.tsv   what is not, or not completely, read out (kinds in capitals), and things to know (small letters)
/// <tag>.folders.tsv    folders of which all that is on the disk is in the list here: if the Mac cannot open one of these, the
///                      copy lacks nothing more than that
/// <tag>.source.json    which disk this is about; another disk needs another log folder
/// <tag>.result.json    how the last run ended, and what was asked for and is not finished
/// <tag>.place.json     where the copies are
/// <tag>.begun          the temporary file that is being written, up to the first zero byte
public final class Extractor {
    public struct Options {
        public var device: String
        public var destination: String
        public var logDir: String
        public var tag = "extract"
        /// For runs as administrator: whose files the copies are.
        public var owner: Owner?
        /// Read only these (and what is below them), whoever sees them; "/" is the whole disk.
        public var onlyPaths: [String] = []
        /// Manifest of the copy made through the Mac.
        public var copied: String?
        /// Also what is in the disk's Trash and lacking in the copy.
        public var trash = false
        /// Without `copied`: only what the Mac cannot see.  The copy that is made after this has the rest.
        public var hiddenOnly = false
        /// Where the disk is mounted, if it is; and its UUID, should it not be possible to ask macOS for it here.
        public var mountPoint: String?
        public var uuid: String?

        public init(device: String, destination: String, logDir: String) {
            self.device = device; self.destination = destination; self.logDir = logDir
        }
    }

    static let piece = 32 << 20
    /// Not the copier's: its half-copied files stay as they are.
    static let partialSuffix = ".exfatdoctor_readout"
    /// As the copier's, but with the file's first cluster: two files can have the same path.  bad_bytes: not there (a SHORT
    /// file is that much shorter), zeros instead, or maybe another file's; unread_bytes: those that another try may bring.
    static let manifestHeader = "status\tsize\tmtime\tbirthtime\tfirst_cluster\tsha256\trelpath\tdst_relpath\tdst_mtime\tbad_bytes\tunread_bytes\n"

    public let opt: Options
    public let stop: StopFlag
    public private(set) var stats = ExtractStats()
    public var onProgress: ((ExtractStats, String) -> Void)?
    public var onLog: ((String) -> Void)?

    /// A file on the disk.  Two can have the same path: one for the Mac and one for everybody else, or both in a damaged folder.
    private struct Place: Hashable {
        let path: PathKey, first: UInt64, size: Int64                       // a folder: 0 and -1

        init(_ p: Bytes, first: UInt64 = 0, size: Int64 = -1) { path = PathKey(p); self.first = first; self.size = size }
        init(_ p: Bytes, _ it: Item) { self.init(p, first: UInt64(it.first), size: Int64(clamping: it.size)) }
    }

    /// The last line about a file in the list.
    private struct Row {
        var kind: String, mtime: Int64, sha: String, dst: Bytes, dstMtime: Double, line: UInt32, bad: Int64, unread: Int64, path: Bytes
        var status: CopyItem.Status { CopyItem.Status(kind) }
    }

    private struct Problem {
        var kind: String, why: String, path: Bytes
        var isNote: Bool { kind.first?.isLowercase ?? false }
    }

    /// Something on the disk that is to be read.
    private struct Pick { var path: Bytes, item: Int }

    private var rows: [Place: Row] = [:]
    private var open = Set<Place>()                        // of these: not (completely) read, and not tried yet by this run
    private var inCopy = Set<Place>()                      // of these: the finished copy has it now
    private var doubted: [Place: (sha: String, bad: Int64)] = [:]          // read out when (a part of) the place was not the file's own
    private var oddEntries = Set<Bytes>()                  // paths whose entry was damaged at the last run
    private var leftOut = Set<Bytes>()                     // paths whose place others had at the last run
    private var taken: [PathKey: Place] = [:]              // places in the destination (`spot`)
    private var wrong: [PathKey: UInt32] = [:]             // found wrong by the last check -> the line it was about
    private var older: [Problem] = []                      // the list of problems of the last run
    private var problems: [Problem] = []
    private var todo: [String] = []                        // asked for and not finished; "" stands for a run without paths
    private var wanted: [Wanted] = []
    private var lines: UInt32 = 0
    private var manifest: AppendFile!
    private var logFile: AppendFile?
    private var renamed: AppendFile?                      // the list of problems, for what gets another name
    private var begun: Int32 = -1                         // <tag>.begun
    private var dest: Destination!
    private var vol: ExFATVolume!
    private var here: DiskRecord!
    private var current = ""
    private var lastProgress = 0.0

    public init(options: Options, stop: StopFlag) {
        var o = options
        o.destination = resolvedPath(options.destination)
        o.logDir = resolvedPath(options.logDir)
        o.copied = options.copied.map(resolvedPath)
        opt = o
        self.stop = stop
    }

    private func log(_ m: String) {
        _ = try? logFile?.write(Bytes(text: "\(nowText()) \(m)\n"))
        onLog?(m)
    }

    private func file(_ ext: String) -> String { (opt.logDir as NSString).appendingPathComponent(opt.tag + ext) }

    /// Is this a run for a few paths only?
    private var isPart: Bool { !opt.onlyPaths.isEmpty }
    /// Or is all of the disk looked at?
    private var isWhole: Bool { !isPart || wanted.contains { $0.ways.contains([]) } }

    /// Returns 0 all of it is read out, 1 not all or not completely, 3 stopped.  Throws when it cannot go on.
    public func run() throws -> Int32 {
        for (what, p) in [("目标", opt.destination), ("记录", opt.logDir)] { try Self.checkPlace(what, p, reading: opt.device) }
        if let c = opt.copied {
            do {
                let fd = try Sys.open(Bytes(text: c), O_RDONLY)
                defer { close(fd) }
                if try Sys.fstat(fd).kind != S_IFREG { throw Trouble.fatal("拷贝清单要的是一个文件：\(c) 不是") }
            } catch let e as SysError {
                throw Trouble.fatal(e.code == ENOENT ? "找不到拷贝清单 \(c)" : "读不了拷贝清单 \(c)：\(errorText(e.code))")
            }
        }
        do {
            if try Sys.look(Bytes(text: opt.logDir)) == nil {
                try FileManager.default.createDirectory(atPath: opt.logDir, withIntermediateDirectories: true)
                if let o = opt.owner { lchown(opt.logDir, o.uid, o.gid) }
            }
            logFile = try AppendFile(file(".log"), owner: opt.owner)
            manifest = try AppendFile(file(".manifest.tsv"), header: Self.manifestHeader, owner: opt.owner)
            begun = try Sys.open(Bytes(text: file(".begun")), O_RDWR | O_CREAT)
            if let o = opt.owner { fchown(begun, o.uid, o.gid) }
        } catch { throw Trouble.fatal("写不了记录 \(opt.logDir)：\(errorWords(error))") }
        guard manifest.claim() else { close(begun); throw Trouble.fatal("另一个读出程序正在用同一个记录文件夹") }
        defer { dest?.release(); manifest.close(); logFile?.close(); renamed?.close(); close(begun) }
        do {
            let dev = try RawDevice(path: opt.device)
            dev.shouldStop = { [unowned self] in self.progress(); return self.stop.isSet }
            vol = try ExFATVolume(device: dev)
            try checkDisk()
            // "not finished", until it is; and a run for a few paths does not finish what another one has left undone
            if let last = CopyOutcome.load(logDir: opt.logDir, tag: opt.tag) { todo = last.todo ?? (last.finished ? [] : [""]) }
            else if manifest.size > UInt64(Self.manifestHeader.utf8.count) { todo = [""] }
            for p in isPart ? opt.onlyPaths : [""] where !todo.contains(p) { todo.append(p) }
            try save(-1)
            let rc = try readOut()
            log((rc == 3 ? "STOPPED " : "FINISHED ") + ((try? JSONEncoder().encode(stats)).map { Bytes($0).text } ?? ""))
            if rc != 3 { try save(rc) }
            return rc
        } catch Trouble.stopped {
            log("STOPPED")
            return 3
        } catch {
            log("FATAL: \(error)")
            throw error
        }
    }

    private func save(_ code: Int32) throws {
        if code >= 0 {
            let all = isWhole
            todo.removeAll { p in all || (!p.isEmpty && want(p).ways.contains { w in wanted.contains { $0.holds(w) } }) }
        }
        if code >= 0 && !todo.isEmpty {
            log("not finished yet, from an earlier run: \(todo.map { $0.isEmpty ? "all that the Mac cannot see or the copy lacks" : $0 })")
        }
        try CopyOutcome(finished: todo.isEmpty, code: code, problems: stats.problems, when: nowText(), lines: lines, todo: todo)
            .save(logDir: opt.logDir, tag: opt.tag, owner: opt.owner)
    }

    private func readOut() throws -> Int32 {
        dest = try Destination(opt.destination, owner: opt.owner, suffix: Self.partialSuffix)
        let top = dest.root, lists = Bytes(text: opt.logDir), tag = Bytes(text: opt.tag)
        dest.mustStay = { ($0.folder == lists && $0.lastName.starts(with: tag)) || holds($0.text, lists.text) }
        dest.onWork = { [unowned self] in self.progress(); if self.stop.isSet { throw Trouble.stopped } }
        dest.onRenamed = { [unowned self] p, why, new in
            self.problem("kept_aside", "\(why)那一份改名为 \(new)", Bytes(p.dropFirst(min(top.count + 1, p.count))))
            // written down at once: should this run not get to its end, no later one would find that out
            do {
                if self.renamed == nil { self.renamed = try AppendFile(self.file(".problems.tsv"), header: Self.problemsHeader, owner: self.opt.owner) }
                try self.renamed?.write(self.line(self.problems.last!))
            } catch { throw Trouble.fatal("写不了问题清单：\(error)") }
        }
        if opt.device.hasPrefix("/dev/") && onSamePhysicalDisk(opt.device, dest.node) {
            problem("same_disk", "读出来的和原盘在同一块硬盘上：这块硬盘坏了或被抹掉，两份都没了", [])
        }

        // what a run that was ended from outside has left: no other file with such a name is this program's
        if let p = try? Sys.pread(begun, Int(PATH_MAX) * 4, 0).prefix(while: { $0 != 0 }), Bytes(p).lastName.text.contains(Self.partialSuffix) {
            if (try? Sys.unlink(Bytes(p))) != nil { log("removed what the last run had begun: \(Bytes(p).text)") }
        }
        log("START exfat-doctor \(ExFATDoctorVersion) device=\(opt.device) dst=\(opt.destination) copied=\(opt.copied ?? "-")"
            + " trash=\(opt.trash) paths=\(opt.onlyPaths) hiddenOnly=\(opt.hiddenOnly)")
        onLog?("reading the FAT")
        try vol.loadFAT()
        try vol.loadMetadata()
        wanted = (isPart ? opt.onlyPaths : todo.filter { !$0.isEmpty }).map(want)
        try loadLists()
        let copy = isPart ? nil : try opt.copied.flatMap { try readCopy($0) }
        stats.afterCopy = copy != nil
        // (the files and folders that this concerns are listed one by one)
        for m in vol.incomplete { problem("disk_incomplete", m, []) }

        onLog?("reading folders")
        let w = Walker(volume: vol)
        w.progress = { [unowned self] d, n in self.current = "读文件夹：\(d) 个文件夹，\(n) 个项目"; self.progress() }
        try w.run()
        let an = Analyzer(volume: vol, items: w.items)
        try an.run(highDirs: w.highDirs, deleted: w.deletedHighDirs)
        // (an entry that is damaged still speaks for itself: a good file can have the same path)
        if !oddEntries.isEmpty { for it in w.items where it.entryDamaged { oddEntries.remove(Bytes(text: it.path)) } }

        let losses = findLosses(w, an)
        let (files, folders) = choose(w, an, copy, losses)
        stats.filesTotal = files.count
        stats.bytesTotal = files.reduce(0) { plus($0, w.items[$1.item].size) }
        stats.hidden = files.lazy.filter { w.items[$0.item].view == .trueOnly }.count
        log("\(stats.filesTotal) files, \(stats.bytesTotal) bytes to read from the disk")
        current = ""
        onProgress?(stats, "")
        var holes = w.problems.filter { $0.isUnread || $0.kind == "LOOP" }
        if !isPart { holes.removeAll { isOutside($0.path) } }
        if vol.bitmapCluster == 0 || vol.upcaseCluster == 0 {                // every disk has these two in its top folder
            holes.append(WalkProblem(kind: "DIRBAD", path: "", cluster: vol.boot.rootCluster, detail: "最上层的文件夹里没有系统自己的记录，它被别的内容盖掉了"))
        }
        let lost = an.consistency.unclaimedClusters * UInt64(vol.clusterSize)
        if lost > 0 && (isWhole || !folders.isEmpty) { problem("unclaimed", "盘上还有 \(humanBytes(lost)) 标成了“已占用”，却没有文件指向它：可能有文件没有列出来", []) }
        try sayUnread(holes, w.items, an, copy?.folder)

        if !isPart { try write(whole: []) }                        // (what an earlier run said of the disk, until this one has come to its end)
        let dirs = try makeFolders(files, folders, w.items)
        for f in files {
            if stop.isSet { return 3 }
            try autoreleasepool {
                let it = w.items[f.item], id = Place(f.path, it), before = stats.bytes
                open.remove(id)
                current = it.path
                do {
                    let dir = dirs[f.path.folder] ?? Folder()
                    if let t = dir.trouble { throw Failure(kind: "FAILED_WRITE", why: t) }
                    try readFile(it, id, f.path, dir.dst, losses[f.item])
                } catch {
                    stats.bytes = before
                    switch error {
                    case let e as Failure: try failed(id, f.path, e.kind, e.why)
                    case Trouble.unwritable(let what, let code): try failed(id, f.path, "FAILED_WRITE", "\(what)：\(errorText(code))")
                    default: throw error
                    }
                }
                progress(force: true)
            }
        }
        for d in dirs.values.sorted(by: { $0.dst.count > $1.dst.count }) {
            if let i = d.item, d.trouble == nil { setDates(top.child(d.dst), w.items[i]) }
        }
        try sayOlder(holes)
        try dest.flush()
        if fsync(manifest.fd) != 0 && ![ENOTSUP, EINVAL].contains(errno) { throw Trouble.fatal("写不了清单 \(manifest.path)：\(errorText(errno))") }
        try writeProblems()
        if !isPart { try write(whole: wholeFolders(w, files)) }
        onProgress?(stats, "")
        return stats.problems == 0 ? 0 : 1
    }

    // MARK: which disk

    /// As the copier writes it down, and with the number that the disk carries itself, mounted or not.
    private struct DiskRecord: Codable, Equatable {
        var uuid: String?, format: String, bytes: UInt64, folder = ".", volume: String, serial: UInt32?

        static func load(_ path: String) -> DiskRecord? {
            (try? Data(contentsOf: URL(fileURLWithPath: path))).flatMap { try? JSONDecoder().decode(DiskRecord.self, from: $0) }
        }

        /// nil: that cannot be told.
        func isSame(as o: DiskRecord) -> Bool? {
            if let a = uuid, let b = o.uuid { return a.uppercased() == b.uppercased() }
            // (what macOS gives as the size can be a little less than the whole partition)
            if format != o.format || abs(Double(bytes) - Double(o.bytes)) > 0.02 * Double(bytes) { return false }
            if let a = serial, let b = o.serial { return a == b }
            return nil
        }

        /// Can a disk with this label have been mounted as `volume`?  (macOS adds a number if the name is in use.)
        func isNamed(_ label: String) -> Bool {
            let v = pathKey(volume), l = pathKey(label.replacingOccurrences(of: "/", with: ":"))
            return l.isEmpty || v == l || (v.hasPrefix(l + " ") && v.dropFirst(l.count + 1).allSatisfy { $0.isNumber })
        }
    }

    /// The files of two disks with the same names must not be mixed.
    private func checkDisk() throws {
        let id = opt.mountPoint.flatMap { try? volumeID(of: Bytes(text: $0)).id }, path = file(".source.json")
        let name = ((id?.mount ?? opt.device) as NSString).lastPathComponent
        here = DiskRecord(uuid: id?.uuid ?? opt.uuid, format: id?.fsType ?? "exfat", bytes: id?.size ?? vol.capacity, volume: name,
                          serial: vol.boot.serial == 0 ? nil : vol.boot.serial)
        var record = here!
        if let old = DiskRecord.load(path) {
            let same = here.isSame(as: old)
            if same == false { throw Trouble.fatal("这个记录文件夹是另一块盘（\(old.volume)）留下的：请换一个目标文件夹") }
            if id == nil { record = old }                          // what macOS said when the disk was mounted: the app looks for that
            record.uuid = here.uuid ?? old.uuid
            record.serial = here.serial ?? old.serial
            if same == nil { log("it cannot be told for certain whether the lists here are about this very disk") } else { here = record }
            if record == old { return }
        } else if manifest.size > UInt64(Self.manifestHeader.utf8.count) { log("it is not written down which disk the lists here are about") }
        let enc = JSONEncoder()
        enc.outputFormatting = [.sortedKeys]
        do { try replaceFile(path, Bytes(try enc.encode(record)), owner: opt.owner) } catch { throw Trouble.fatal("写不了记录 \(path)：\(error)") }
    }

    /// Nothing may be written to the disk that is read, nor to any exFAT disk beyond 16 TiB: even a new folder can destroy files
    /// there.  So this is asked before anything is made - of the last folder on the way that is there already.
    static func checkPlace(_ what: String, _ path: String, reading device: String) throws {
        if let v = missingDisk(of: path) { throw Trouble.fatal("\(what)在“\(v)”里，可是那里没有接着硬盘") }
        var p = Bytes(text: path), place = try? volumeID(of: p)
        while place == nil && p.count > 1 { p = p.folder; place = try? volumeID(of: p) }
        guard let (id, node) = place else { throw Trouble.fatal("看不出\(what)文件夹在哪块盘上：\(path)") }
        if node == device.replacingOccurrences(of: "/dev/rdisk", with: "/dev/disk") {
            throw Trouble.fatal("\(what)文件夹就在要读的盘上：必须放到另一块硬盘")
        }
        if id.fsType == "exfat" && id.size > sixteenTiB {
            throw Trouble.fatal("\(what)文件夹在一块大于 16 TiB 的 exFAT 盘上：Mac 往这种盘里写东西会写坏它，请换一块盘")
        }
    }

    /// Where the copies are.  `after`: so many lines of the list are about another place.
    private struct Home: Codable { var disk: String, folder: String, node: UInt64, after: UInt32 }

    private func loadLists() throws {
        let path = file(".place.json"), node = UInt64(try dest.perform("看不了 \(dest.root.text)") { try Sys.stat(dest.root) }.st_ino)
        var home = Home(disk: dest.id.name, folder: pathOnVolume(dest.root.text, dest.id), node: node, after: 0)
        if let d = try? Data(contentsOf: URL(fileURLWithPath: path)) {
            // (a folder that only got another name is the same)
            if let old = try? JSONDecoder().decode(Home.self, from: d), old.disk == home.disk, old.folder == home.folder || old.node == home.node {
                home.after = old.after
            } else {
                home.after = .max
                log("the copies go to another place now: what is there already is read again and compared")
            }
        }
        wrong = try Copier.readVerified(file("_verify.verified.tsv"), good: false, missing: false)      // (what is missing is seen anyway)
        try readList(manifest.path) { l in
            self.lines = UInt32(clamping: l.number)
            guard l.whole, l.count >= 8, let size = l.size(1), let mtime = l.int(2) else { return }
            autoreleasepool {
                let path = l.path(6), dst = l.path(7), kind = l.text(0), st = CopyItem.Status(kind)
                // lines of earlier versions do not say which file they are about, nor whether it has its place for itself;
                // and names that this program does not give ("..") could lead out of the destination
                let names = dst.split(separator: 0x2F, omittingEmptySubsequences: false).lazy.map { Bytes($0) }
                if st.isWritten && (l.count < 11 || names.contains { Self.shown($0) != $0 }) { return }
                let id = Place(path, first: UInt64(clamping: l.int(4) ?? 0), size: size), date = Double(l.text(8)) ?? .nan
                if st == .damaged, l.size(10) == 0, let bad = l.size(9), bad > 0 { self.doubted[id] = (l.text(5), min(bad, size)) }
                else if st == .ok && !self.doubted.isEmpty { self.doubted[id] = nil }
                if st == .ok && self.lines <= home.after {
                    self.rows[id] = nil
                    self.open.remove(id)
                    return
                }
                // (a good file is known by its size and date: no need to keep millions of SHA-256 in memory)
                let isRight = st == .ok && (self.wrong.isEmpty || self.wrong[PathKey(dst)] == nil)
                self.rows[id] = Row(kind: kind, mtime: mtime, sha: isRight || !st.isWritten ? "" : l.text(5), dst: dst == path ? path : dst,
                                    dstMtime: date.isFinite ? date : Double(mtime), line: UInt32(clamping: l.number),
                                    bad: max(l.size(9) ?? 0, 0), unread: l.size(10) ?? -1, path: path)
                if st.isWritten { self.taken[self.spot(dst)] = id }
                if st.isBad { self.open.insert(id) } else { self.open.remove(id) }
            }
        }
        // an incomplete file can have come along with the folder: it is known by its content
        for (id, r) in rows where r.status.isWritten && r.line <= home.after {
            if (try? isThere(r, id.size) && dest.hasContent(dest.root.child(r.dst), r.sha)) ?? false { continue }
            rows[id] = nil
            open.remove(id)
        }
        home.after = min(home.after, lines)
        do { try replaceFile(path, Bytes(try JSONEncoder().encode(home)), owner: opt.owner) } catch { throw Trouble.fatal("写不了记录 \(path)：\(error)") }
        try readList(file(".problems.tsv")) { l in
            guard l.whole, l.count >= 3 else { return }
            let p = l.path(2)
            self.older.append(Problem(kind: l.text(0), why: l.path(1).text, path: p == [0x2E] ? [] : p))
            switch l.text(0) {
            case "ENTRY_DAMAGED": self.oddEntries.insert(p)
            case "skipped_overwritten": self.leftOut.insert(p)
            default: break
            }
        }
    }

    // MARK: paths that were asked for

    /// In the ways that it can be meant: as it stands, or beginning with the place where the disk is mounted.
    private struct Wanted {
        let name: Bytes                    // for people
        let ways: [Bytes]                  // `folded`; "" is the whole disk
        var found: Bool

        /// Is this (folded) path the one that was asked for, or below it?
        func holds(_ p: Bytes) -> Bool {
            ways.contains { $0.isEmpty || (p.starts(with: $0) && (p.count == $0.count || p[$0.count] == 0x2F)) }
        }
    }

    private func want(_ given: String) -> Wanted {
        func parts(_ s: String) -> [Bytes] {
            Bytes(text: s).split(separator: 0x2F).reduce(into: []) { a, c in
                if c == [0x2E, 0x2E] { _ = a.popLast() } else if c != [0x2E] { a.append(Bytes(c)) }
            }
        }
        let p = parts(given)
        var ways = [p]
        for top in [opt.mountPoint ?? "", vol.volumeLabel.isEmpty ? "" : "/Volumes/" + vol.volumeLabel] {
            let t = parts(top)
            if t.isEmpty || p.count < t.count || zip(p, t).contains(where: { Self.folded($0) != Self.folded($1) }) { continue }
            ways.append(Array(p.dropFirst(t.count)))
        }
        let all = ways.map { Bytes($0.joined(separator: [0x2F])) }
        return Wanted(name: all.last!, ways: all.map(Self.folded), found: all.contains([]))
    }

    /// A path as exFAT compares names: it does not tell small letters from capitals.  Nor does it matter in which of two ways an
    /// accent is written, or which stand-ins macOS has stored.
    private static func folded(_ p: Bytes) -> Bytes {
        guard p.contains(where: { $0 >= 0x80 }) else { return p.map { (0x61 ... 0x7A).contains($0) ? $0 - 32 : $0 } }
        return autoreleasepool {
            var u = String.UnicodeScalarView()
            for c in pathKey(p.text).unicodeScalars {
                let up = c.properties.uppercaseMapping.unicodeScalars
                u.append(up.count == 1 ? up.first! : c)
            }
            return Bytes(text: String(u))
        }
    }

    private func wants(_ path: Bytes) -> Bool {
        let p = Self.folded(path)
        return wanted.contains { $0.holds(p) }
    }

    // MARK: what to read

    private final class Copied {
        enum Answer { case yes(UInt64), no, outside }                                          // yes: and the `shaKey` of what it has
        struct Entry { var isThere: Bool, isLink: Bool, isGap: Bool, size: Int64, mtime: Int64, sha: UInt64, item: Int32 = -1 }
        var items: [PathKey: Entry] = [:]
        /// The folder that was copied, if it was not the whole disk, and how many names its path has.
        var folder: Wanted?, depth = 0
        /// Two files of one name and one line in the list: nobody can say which of them the copy has.
        var twice = Set<Int32>()

        private var zone = ZoneSteps()

        /// The line for this path; nil if it is not in the folder that was copied.
        private func key(_ path: Bytes) -> PathKey? {
            guard folder != nil else { return samePathKey(path) }
            guard folder!.holds(Extractor.folded(path)) else { return nil }
            let p = path.split(separator: 0x2F, maxSplits: depth, omittingEmptySubsequences: false)
            return p.count <= depth ? nil : samePathKey(Bytes(p[depth]))
        }

        /// Was the Mac in another time zone when the copy was made?
        func findSteps(_ all: [Item]) {
            for it in all where !it.isDirectory && ZoneSteps.canMove(it) {
                autoreleasepool {
                    if let k = key(Bytes(text: it.path)), let e = items[k], e.isThere, e.size == Int64(clamping: it.size) { zone.add(e.mtime, it) }
                }
            }
        }

        /// Is this version of a file in the copy?  (Of the folders, only the ones that could not be copied are lacking.)
        func has(_ it: Item, _ path: Bytes, _ i: Int) -> Answer {
            guard let k = key(path) else { return .outside }
            let e = items[k]
            if it.isDirectory { return e?.isGap == true ? .no : .outside }
            guard let e = e else { return .no }
            if !e.isLink && !(e.isThere && e.size == Int64(clamping: it.size) && zone.isSame(e.mtime, it)) { return .no }
            if e.item < 0 { items[k]!.item = Int32(i); return .yes(e.sha) }
            twice.insert(e.item)
            return .no
        }
    }

    /// What the copy has.  Nil if it has not been through the whole disk yet: then nobody can say what is lacking in it.
    private func readCopy(_ path: String) throws -> Copied? {
        let dir = (path as NSString).deletingLastPathComponent, name = (path as NSString).lastPathComponent
        let tag = name.hasSuffix(".manifest.tsv") ? String(name.dropLast(".manifest.tsv".count)) : name
        let copy = Copied()
        if let s = DiskRecord.load((dir as NSString).appendingPathComponent(tag + ".source.json")) {
            switch here.isSame(as: s) {
            case true?: break
            case false?: throw Trouble.fatal("这份拷贝清单是另一块盘（\(s.volume)）的")
            case nil where s.isNamed(vol.volumeLabel):
                log("the disk of the copy list has the same size and name; whether it is this very one cannot be told")
            case nil: problem("COPY_OTHER_DISK", "拷贝清单是给“\(s.volume)”做的，这块盘叫“\(vol.volumeLabel)”：如果不是同一块盘，缺的就没有都读出来", [])
            }
            if s.folder != "." {
                let f = Bytes(text: s.folder)
                copy.folder = Wanted(name: f, ways: [Self.folded(f)], found: false)
                copy.depth = f.split(separator: 0x2F, omittingEmptySubsequences: false).count
            }
        } else { log("the copy list does not say which disk it is about") }
        guard CopyOutcome.load(logDir: dir, tag: tag)?.finished == true else {
            log("the copy is not finished: reading what the Mac cannot see, and everything in folders beyond 16 TiB")
            problem("COPY_NOT_FINISHED", "给的是一份没拷完的清单：只读了 Mac 看不到的，和 16 TiB 之后的文件夹里的。等拷完了再读一次", [])
            return nil
        }
        let wrong = try Copier.readVerified((dir as NSString).appendingPathComponent(tag + "_verify.verified.tsv"), good: false)
        let found = try readList(path) { l in
            guard l.whole, l.count >= 8, let size = l.size(1) else { return }
            autoreleasepool {
                let kind = l.text(0), line = UInt32(clamping: l.number)
                let isWrong = !wrong.isEmpty && wrong[PathKey(l.path(7))].map { $0 == 0 || $0 == line } ?? false
                // not there: what has parts missing in the copy, or is not what was read (the disk may give all of it this time)
                copy.items[samePathKey(l.path(6))] = Copied.Entry(
                    isThere: ["OK", "EMPTY_NOW", "YOURS"].contains(kind) && !isWrong, isLink: kind == "SYMLINK",
                    isGap: CopyItem.Status(kind) == .dirBad, size: size, mtime: l.int(2) ?? 0,
                    sha: doubted.isEmpty ? 0 : shaKey(l.bytes(5)) ?? 0)
            }
        }
        if !found { throw Trouble.fatal("找不到拷贝清单 \(path)") }
        return copy
    }

    /// The same date, in a list (whole seconds) and on the disk (0: it has none)?
    private static func isSameDate(_ a: Int64, _ b: Double) -> Bool { b == 0 || abs(Double(a) - b) <= 2 }

    /// By how much the dates of a list are off because the Mac was in another time zone when it was written.  (Many cameras do not say
    /// in which zone their dates are: they are read in that of the Mac.)
    private struct ZoneSteps {
        private var seen: [Double: Int] = [:]

        static func canMove(_ it: Item) -> Bool { it.dateBits & 0x80 == 0 && it.modified != 0 }

        /// Whole quarters of an hour, up to a day and a bit; nil if these two dates cannot be one.
        private static func step(_ listed: Int64, _ it: Item) -> Double? {
            let d = Double(listed) - it.modified, s = (d / 900).rounded() * 900
            return canMove(it) && s != 0 && abs(s) <= 93_600 && abs(d - s) <= 2 ? s : nil
        }

        mutating func add(_ listed: Int64, _ it: Item) { if let s = Self.step(listed, it) { seen[s, default: 0] += 1 } }

        /// At least three files have to show the very same step: nobody works on three files like that.
        func isSame(_ listed: Int64, _ it: Item) -> Bool {
            Extractor.isSameDate(listed, it.modified) || (Self.step(listed, it).map { seen[$0, default: 0] > 2 } ?? false)
        }
    }
    private var zone = ZoneSteps()                                    // of what earlier runs have read

    /// What macOS and Windows keep for themselves, and the Trash: nobody misses that in a copy.
    private func isOutside(_ path: String) -> Bool {
        let top = String(path.prefix { $0 != "/" })
        return top == Copier.trash.text ? !opt.trash : Copier.systemFolders.contains(top)
    }

    private func choose(_ w: Walker, _ an: Analyzer, _ copy: Copied?, _ losses: [Int: Loss]) -> (files: [Pick], folders: [Pick]) {
        var files: [Pick] = [], folders: [Pick] = [], onDisk = Set<Place>()                     // onDisk: of those in the list
        copy?.findSteps(w.items)
        func isNeeded(_ i: Int, _ path: Bytes) -> Bool {
            let it = w.items[i]
            if !wanted.isEmpty {
                let p = Self.folded(path)
                var isAsked = false
                for k in wanted.indices where wanted[k].holds(p) { wanted[k].found = true; isAsked = true }
                if isAsked { return true }
            }
            if isPart { return false }
            if it.view == .trueOnly { return true }                         // the Mac cannot see it: always
            var answer = Copied.Answer.outside
            if !isOutside(it.path) { answer = copy?.has(it, path, i) ?? (it.inHighDir && !opt.hiddenOnly ? .no : .outside) }
            switch answer {
            case .yes(let sha):
                if open.isEmpty { return false }
                // the very content that was read here from a place that others had too is no better there
                let id = Place(path, it)
                if doubted[id].map({ shaKey(Bytes(text: $0.sha)) != sha }) ?? true { inCopy.insert(id) }
                return false
            case .outside:                          // unless an earlier run was asked for it and did not get all of it
                return !open.isEmpty && !it.isDirectory && open.contains(Place(path, it))
            case .no:
                if an.macStatus[i] != .overwritten { return true }          // else what is there now belongs to other files
                if !it.isDirectory { leaveOut(path, losses[i]?.why(vol.clusterSize) ?? "它的位置给了别的文件") }
                return false
            }
        }
        for i in w.items.indices {
            autoreleasepool {
                let it = w.items[i], path = Bytes(text: it.path)
                if !rows.isEmpty && !it.isDirectory {
                    let id = Place(path, it)
                    if let r = rows[id] { onDisk.insert(id); if r.status.isWritten { zone.add(r.mtime, it) } }
                }
                if !isNeeded(i, path) { return }
                if it.isDirectory { folders.append(Pick(path: path, item: i)) } else { files.append(Pick(path: path, item: i)) }
            }
        }
        for i in copy?.twice ?? [] { files.append(Pick(path: Bytes(text: w.items[Int(i)].path), item: Int(i))) }
        // the copy of a file that is not on the disk any more does not keep the name for itself
        taken = taken.filter { onDisk.contains($0.value) }
        return (Self.sorted(files, w.items), Self.sorted(folders, w.items))
    }

    /// The folders that have something in them, all of which was chosen.  (What was chosen and could not be read is in the list of problems.)
    private func wholeFolders(_ w: Walker, _ files: [Pick]) -> [Bytes] {
        let chosen = Set(files.map { $0.item })
        var rest = Set<Bytes>(), some = Set<Bytes>()
        func mark(_ from: Bytes, _ s: inout Set<Bytes>) {
            var p = from
            while !p.isEmpty && s.insert(p).inserted { p = p.folder }
        }
        for (i, it) in w.items.enumerated() where !it.isDirectory {
            let dir = Bytes(text: it.path).folder
            if chosen.contains(i) { mark(dir, &some) } else { mark(dir, &rest) }
        }
        // of these nobody knows what is in them, or it is listed under another name
        for p in w.problems where p.isUnread || p.kind == "LOOP" { mark(Bytes(text: p.path), &rest) }
        return some.subtracting(rest).sorted { $0.lexicographicallyPrecedes($1) }
    }

    /// By path; of two with the same path, the one that everybody sees first and the one that only the Mac sees last.
    private static func sorted(_ a: [Pick], _ items: [Item]) -> [Pick] {
        func order(_ t: Pick) -> Int { items[t.item].view == .both ? 0 : items[t.item].view == .trueOnly ? 1 : 2 }
        return a.sorted { a, b in
            if a.path != b.path { return a.path.lexicographicallyPrecedes(b.path) }
            return order(a) != order(b) ? order(a) < order(b) : items[a.item].first < items[b.item].first
        }
    }

    // MARK: files that do not have their place for themselves

    /// What of a file may not be its own any more.
    private struct Loss {
        var clusters: UInt64 = 0           // others have them too
        var from: UInt64 = .max            // the first of them
        var upTo: UInt64 = 0               // (counted up to here)
        var others: [String] = []
        var entries: UInt64 = 0            // bytes that the Mac has written over
        var folders: [String] = []         // with what is in these folders

        func why(_ clusterSize: Int) -> String {
            func names(_ a: [String]) -> String { a.prefix(3).map { "“\($0)”" }.joined(separator: "、") + (a.count > 3 ? " 等" : "") }
            let shared = humanBytes(clusters * UInt64(clusterSize))
            return [clusters > 0 ? "它的位置有 \(shared) 也是\(names(others))的：那里可能是别人的内容" : nil,
                    entries > 0 ? "Mac 把文件夹\(names(folders))的内容写进了它里面（约 \(humanBytes(entries))）" : nil]
                .compactMap { $0 }.joined(separator: "；")
        }
    }

    /// Its entry in the folder is damaged, or says something impossible.
    private func isDoubtful(_ it: Item) -> Bool { it.entryDamaged || it.size >= vol.capacity }

    private func findLosses(_ w: Walker, _ an: Analyzer) -> [Int: Loss] {
        let items = w.items, hits = an.wrapFindings.filter { $0.verdict == .fileOverwritten && $0.wrappedCluster != nil }
        guard an.consistency.crosslinkedClusters > 0 || !hits.isEmpty || items.contains(where: { $0.view == .macOnly }) else { return [:] }
        struct Seg { var start: UInt64, end: UInt64, owner: Int }                              // owner -1: the system; -2 and below: `hits`
        var segs: [Seg] = []
        func add(_ runs: [ExFATVolume.Run], _ owner: Int) {
            for r in runs { segs.append(Seg(start: UInt64(r.start), end: UInt64(r.start) + UInt64(r.count), owner: owner)) }
        }
        for (i, it) in items.enumerated() {
            // behind the "valid data length" there is nothing of the file in its clusters
            if it.isDirectory { add(vol.runs(of: it).runs, i) }
            else if it.valid > 0 { add(vol.runs(first: it.first, length: min(it.valid, it.size), noFatChain: it.noFatChain).runs, i) }
        }
        add(vol.rootRuns + vol.bitmapRuns + vol.upcaseRuns, -1)
        for (k, h) in hits.enumerated() { add([ExFATVolume.Run(start: h.wrappedCluster!, count: 1)], -2 - k) }
        segs.sort { $0.start < $1.start }

        let parents = Set(items.map { $0.parent })
        /// What only the Mac sees, and what has a damaged entry, is the first to have lost its place.
        func isSure(_ o: Int) -> Bool { o < 0 || (items[o].view != .macOnly && !isDoubtful(items[o])) }
        /// One file that is listed twice: in two folders that the Mac takes for one, or before and after the Mac changed its size.
        func isSame(_ a: Item, _ b: Item) -> Bool {
            if b.isDirectory || a.first != b.first { return false }
            return a.path == b.path || (a.size == b.size && Bytes(text: a.path).lastName == Bytes(text: b.path).lastName)
        }
        /// Has a file with a good entry lost nothing of [a, b) to this one?  It has if a folder can still be read there; and a damaged
        /// length may reach into other files, but nothing begins inside of one.
        func isHarmless(_ o: Int, _ a: UInt64, _ b: UInt64) -> Bool {
            if isSure(o) { return false }
            let it = items[o]
            if it.isDirectory { return vol.isHigh(UInt32(a)) || !parents.contains(it.first) }
            return it.view == .macOnly || !(a ..< b).contains(UInt64(it.first))
        }
        var out: [Int: Loss] = [:]
        func lose(_ f: Int, to o: Int, _ a: UInt64, _ b: UInt64) {
            guard f >= 0, !items[f].isDirectory, o < 0 || !isSame(items[f], items[o]), !isSure(f) || !isHarmless(o, a, b) else { return }
            var l = out[f] ?? Loss()
            if o < -1 {
                let h = hits[-2 - o]
                if h.ownerPath == items[f].path, let at = h.damageOffset, at >= items[f].valid { return }
                l.entries += UInt64(max(h.damageLength ?? vol.clusterSize, 0))
                if !l.folders.contains(h.dirPath) { l.folders.append(h.dirPath) }
            } else {
                if b > l.upTo { l.clusters += b - max(a, l.upTo); l.upTo = b }
                l.from = min(l.from, a)
                let name = o < 0 ? "系统" : items[o].path
                if l.others.count < 4, !l.others.contains(name) { l.others.append(name) }
            }
            out[f] = l
        }
        var now: [Seg] = []                                // the pieces that reach to where we are
        for s in segs {
            now.removeAll { $0.end <= s.start }
            for o in now where o.owner != s.owner {
                lose(s.owner, to: o.owner, s.start, min(o.end, s.end))
                lose(o.owner, to: s.owner, s.start, min(o.end, s.end))
            }
            if now.count > 64 { now.removeFirst() }        // (a heap of rubbish entries: enough of them are compared)
            now.append(s)
        }
        return out
    }

    // MARK: folders

    private struct Folder { var dst = Bytes(), item: Int?, trouble: String? }

    /// Makes the folders that were asked for and the ones the files need; returns them by their path on the disk.
    private func makeFolders(_ files: [Pick], _ folders: [Pick], _ items: [Item]) throws -> [Bytes: Folder] {
        var need = Set<Bytes>()
        func add(_ p: Bytes) {
            var p = p
            while !p.isEmpty && need.insert(p).inserted { p = p.folder }
        }
        for f in folders { add(f.path) }
        for f in files { add(f.path.folder) }
        var item: [Bytes: Int] = [:]
        let all = items.indices.filter { items[$0].isDirectory }.map { Pick(path: Bytes(text: items[$0].path), item: $0) }
        for f in Self.sorted(all.filter { need.contains($0.path) }, items) where item[f.path] == nil { item[f.path] = f.item }
        var out: [Bytes: Folder] = [[]: Folder()]
        for p in need.sorted(by: { $0.lexicographicallyPrecedes($1) }) {
            try autoreleasepool {
                if stop.isSet { throw Trouble.stopped }
                let up = out[p.folder] ?? Folder()
                var f = Folder(item: item[p], trouble: up.trouble)
                if f.trouble == nil {
                    do {
                        f.dst = try place(Place(p), up.dst, p.lastName)
                        if try dest.makeFolder(dest.root.child(f.dst)) { stats.folders += 1 }
                        sayName(f.dst, p)
                    } catch Trouble.unwritable(let what, let code) {
                        f.trouble = "\(what)：\(errorText(code))"
                        try failed(Place(p), p, "DIR_UNWRITABLE", f.trouble!)
                    }
                }
                out[p] = f
            }
        }
        for f in folders where items[f.item].entryDamaged { sayEntry(f.path) }
        return out
    }

    /// The name that the Mac shows: what exFAT does not allow in names is stored as private characters there.  In a damaged
    /// folder a name can be anything: none may lead out of its folder.
    private static func shown(_ name: Bytes) -> Bytes {
        var n = name
        if name.contains(where: { $0 >= 0x80 || $0 == 0 || $0 == 0x2F }) {
            var u = String.UnicodeScalarView()
            for c in name.text.unicodeScalars {
                let r = realCharacter(c)
                u.append(r.value == 0 || r == "/" ? "_" : r)
            }
            n = Bytes(text: String(u))
        }
        return n.isEmpty || n == [0x2E] || n == [0x2E, 0x2E] ? [0x5F] : n
    }

    /// Names that the destination takes for the same are the same here.
    private func spot(_ at: Bytes) -> PathKey { PathKey(Bytes(text: dest.nameKey(at))) }

    /// A place in the destination that no other file has; `free`: and where nothing is.
    private func place(_ id: Place, _ dir: Bytes, _ name: Bytes, free: Bool = false) throws -> Bytes {
        let ddir = dest.root.child(dir), real = Self.shown(name)
        var k = 1, at = dir.child(dest.fitting(ddir, name, real))
        while true {
            let t = taken[spot(at)]
            if t == nil || t == id, try !free || dest.look(dest.root.child(at)) == nil { break }
            k += 1
            at = dir.child(dest.fitting(ddir, name, Destination.withRoom(real, " (exfat-dup-\(k))")))
        }
        taken[spot(at)] = id
        return at
    }

    // MARK: one file

    /// Why a file is not read out.
    private struct Failure: Error { let kind: String, why: String }

    private static func time(_ t: Double) -> timespec {
        let s = t.rounded(.down)
        return timespec(tv_sec: Int(s), tv_nsec: Int((t - s) * 1e9))
    }

    private func setDates(_ p: Bytes, _ it: Item) {
        try? Sys.setTimes(p, created: dest.storable(Self.time(it.created)), modified: dest.storable(Self.time(it.modified)))
    }

    private func readFile(_ it: Item, _ id: Place, _ path: Bytes, _ dir: Bytes, _ loss: Loss?) throws {
        let size = id.size, cs = UInt64(vol.clusterSize), base = stats.bytes
        var (runs, trouble) = vol.runs(of: it)
        var reach = min(it.size, runs.reduce(0) { $0 + UInt64($1.count) } * cs)                // so much of it has a place
        var lost = min(reach, loss.map { $0.clusters * cs + $0.entries } ?? 0)                // and so much of that may not be its own
        if isDoubtful(it), it.noFatChain, let r = runs.first {
            // the length may be what is damaged: then it ends where the next file begins, or where nothing is in use
            var n = UInt64(r.count)
            if vol.bitmapGaps.isEmpty && vol.isAllocated(r.start) {
                n = 1
                while n < UInt64(r.count) && vol.isAllocated(r.start + UInt32(n)) { n += 1 }
            }
            if let l = loss { n = min(n, l.from - min(UInt64(r.start), l.from)) }
            if n < UInt64(r.count) {
                reach = n * cs
                lost = min(reach, loss?.entries ?? 0)
                trouble = "记的长度不对，后面的位置是空的，或者是别的文件的"
            }
        }
        var doubt: Int64 = 0                          // so much of its place others had at an earlier run, and what they wrote can be there still
        func why(_ done: UInt64, _ unread: Int64) -> String {
            [it.entryDamaged ? Self.entryText : nil, trouble.map { "它在盘上的位置不完整：\($0)" },
             loss.flatMap { lost > 0 || reach == 0 ? $0.why(vol.clusterSize) : nil },
             doubt > 0 ? "以前看的时候，它的位置有 \(humanBytes(UInt64(doubt))) 被别的内容占着：现在读到的可能还是那些，不是它自己的" : nil,
             done < it.size ? "后面 \(it.size - done) / \(size) 字节没有读到" : nil,
             unread > 0 ? "\(unread) / \(size) 字节读不出，已用零补上" : nil].compactMap { $0 }.joined(separator: "；")
        }
        if vol.bitmapGaps.isEmpty, runs.contains(where: { r in
            let a = UInt64(r.start) - 2, b = a + UInt64(r.count)
            return countBits(vol.bitmap, a, b) < b - a
        }) {
            problem("place_free", "它的位置在盘上标着“空闲”：内容多半还在，也可能已经换成别的了，打开看看", path)
        }
        if trouble == nil && !it.noFatChain {                       // a little room behind the end is normal; the check says this too
            var c = runs.last.map { vol.fat[Int($0.start + ($0.count - 1))] } ?? it.first, n: UInt64 = 0
            while n < 1 << 24, vol.isValid(c), vol.isAllocated(c), !vol.isMoving(c) { n += 1; c = vol.fat[Int(c)] }
            if n > 4 { problem("length_doubtful", "它后面还连着 \(humanBytes(n * cs))：长度可能记错了，这里是按记录的长度读的", path) }
        }

        // what an earlier run has made of it
        let old = rows[id].flatMap { $0.status.isWritten && taken[spot($0.dst)] == id ? $0 : nil }
        let isSame = old.map { zone.isSame($0.mtime, it) } ?? false, certain = size - Int64(reach) + Int64(lost)
        // (an entry that has been put right since does not say what had been wrong in it)
        let isOdd = it.entryDamaged || (isSame && oddEntries.contains(path))
        func sayRest(_ dst: Bytes, _ date: Double, _ own: Double? = nil) {                      // own: as it was read then
            if abs(date - dest.storable(Self.time(own ?? it.modified)).seconds) > 2.5 { problem("dates", "日期没能带过来", path) }
            sayName(dst, path)
        }
        func there(_ r: Row) {
            stats.files += 1
            stats.alreadyThere += 1
            stats.bytes = plus(base, it.size)
            if isOdd { sayEntry(path) }
            sayRest(r.dst, r.dstMtime, it.modified == 0 ? nil : Double(r.mtime))
        }
        /// It stays, incomplete as it is: its numbers count.
        func keep(_ r: Row, _ more: String = "") {
            if lost == 0 && r.status == .damaged && r.unread == 0 { doubt = r.bad }
            stats.bytes = base + UInt64(max(size - r.bad - (r.status == .short ? max(r.unread, 0) : 0), 0))
            stats.damaged += 1
            problem(r.kind, why(r.status == .short ? UInt64(max(size - r.bad, 0)) : it.size, max(r.unread, 0)) + more, path)
            sayRest(r.dst, r.dstMtime, it.modified == 0 ? nil : Double(r.mtime))
        }
        // the check can have been mistaken (the copies were away for a moment): another look at them, before this disk is read
        if let r = old, isWrong(r), try isThere(r, size) && dest.hasContent(dest.root.child(r.dst), r.sha) { wrong[PathKey(r.dst)] = nil }
        if let r = old, isSame, !isWrong(r), try isThere(r, size) {
            if r.status == .ok && lost == 0 { return there(r) }
            if r.status != .ok && (reach == 0 || (r.unread == 0 && r.bad <= certain)) { return keep(r) }        // no more of it can be had
            // another try needs as much room as the file; without it the rest can still be read
            if r.status != .ok, let room = dest.room(), room < reach { return keep(r, "；目标盘剩的空间不够再试一次") }
        } else if path.lastName == Copier.finderNotes, old.map({ $0.status == .ok }) ?? true,
                  let s = try dest.look(dest.root.child(dir.child(path.lastName))), s.kind == S_IFREG, s.st_size > 0 {
            stats.files += 1                                           // Finder writes it anew whenever somebody looks at the folder
            stats.alreadyThere += 1
            stats.bytes = plus(base, it.size)
            return
        }
        if it.size > 0 && reach == 0 { throw Failure(kind: "FAILED_READ", why: why(0, 0)) }

        var rel = try old.flatMap { $0.dst.folder == dir ? $0.dst : nil } ?? place(id, dir, path.lastName)
        var tmp = dest.partialPath(dest.root.child(rel))
        while try taken[spot(dir.child(tmp.lastName))] != nil || dest.look(tmp) != nil { tmp.append(0x5F) }     // that is not its own
        var isPlaced = false
        try? Sys.pwrite(begun, tmp + [0], 0)
        defer { if isPlaced || (try? Sys.unlink(tmp)) != nil { try? Sys.pwrite(begun, [0], 0) } }
        var fd = try dest.open(tmp, O_RDWR | O_TRUNC)
        defer { if fd >= 0 { close(fd) } }

        var h = SHA256Stream(), done: UInt64 = 0, gaps: [(at: UInt64, place: UInt64, count: Int)] = []
        for r in runs {
            var c = UInt64(r.start)
            let end = c + UInt64(r.count)
            while c < end && done < reach {
                if stop.isSet { throw Trouble.stopped }
                let n = min(end - c, max(UInt64(Self.piece) / cs, 1)), want = Int(min(n * cs, reach - done))
                // beyond the "valid data length" exFAT defines the content as zeros
                let real = it.valid > done ? Int(min(it.valid - done, UInt64(want))) : 0
                var data = Bytes()
                if real > 0 {
                    let at = vol.offset(of: UInt32(c)), (d, bad) = try vol.device.readOrZeros(at: at, count: real)
                    for g in bad { gaps.append((done + (g.offset - at), g.offset, g.length)) }
                    data = d
                }
                if data.count < want { data += Bytes(repeating: 0, count: want - data.count) }
                data.withUnsafeBytes { h.update($0) }
                for at in stride(from: 0, to: want, by: 4 << 20) {          // nothing can interrupt a long write to a slow disk
                    if stop.isSet { throw Trouble.stopped }
                    try dest.write(fd, Bytes(data[at ..< min(at + 4 << 20, want)]), at: done + UInt64(at), tmp)
                }
                done += UInt64(want)
                stats.bytes = base + done
                progress()
                c += n
            }
        }

        var digest = h.hexDigest(), unread = gaps.reduce(Int64(0)) { $0 + Int64($1.count) }, known: Bool?
        /// Is what lies there what this program wrote there?  A person may have put a better file in the place of an incomplete one.
        func isOurs(_ r: Row) throws -> Bool {
            if known == nil { known = try isThere(r, size) && (r.status == .ok || dest.hasContent(dest.root.child(r.dst), r.sha)) }
            return known!
        }
        if unread > 0, let r = old, isSame, r.status != .ok, try isOurs(r) {
            let left = try fill(fd, tmp, gaps, from: dest.root.child(r.dst))
            if left < unread {
                unread = left
                do { digest = try dest.digest(of: tmp) } catch let e as SysError { throw dest.trouble("读不回 \(tmp.text)", e) }
            }
        }
        // Who had a part of its place then can be gone from the disk now (a person deletes the broken folder): nothing shows it any more.
        if lost == 0 && unread == 0 {
            if let d = doubted[id], d.sha == digest { doubt = d.bad }
            else if it.view == .macOnly && leftOut.contains(path) { doubt = size }
        }
        let status: CopyItem.Status = done < it.size ? .short : unread > 0 || lost > 0 || doubt > 0 || trouble != nil ? .damaged : .ok
        let missing = max(min(certain, size - unread) + unread, doubt)
        if let s = try? Sys.fstat(fd), s.bytes != Int64(done) { throw Trouble.unwritable("目标盘没有存下全部内容（\(s.bytes) / \(done) 字节）", EIO) }
        let e = Darwin.close(fd) == 0 ? 0 : errno                     // some disks say only now that they could not store it
        fd = -1
        if e != 0 && e != EINTR { throw dest.trouble("正在写 \(tmp.text)", SysError("close", e)) }
        setDates(tmp, it)

        // only what this program wrote itself for this very file makes room for it
        while true {
            let dp = dest.root.child(rel)
            var replace = false
            if let s = try dest.look(dp) {
                func hasThis() throws -> Bool { try s.kind == S_IFREG && s.bytes == Int64(done) && dest.hasContent(dp, digest) }
                if let r = old, r.dst == rel, try isOurs(r) {
                    if isWrong(r), try hasThis() { break }              // it is right now
                    let isGood = r.status == .ok && !isWrong(r), isLocked = s.st_flags & UInt32(UF_IMMUTABLE) != 0
                    if isSame && status != .ok {
                        // others may have written into it on the disk since: that does not spoil the copy from before
                        if isGood, try !hasThis() { return there(r) }
                        if r.status != .ok && (s.bytes > Int64(done) || (r.sha == digest && r.bad >= certain)) { return keep(r) }
                    }
                    // Its size and date are right, its content is not: it was damaged there, or it is a better one that a person has put
                    // in its place.  And whoever has locked a file wants to keep it.
                    let other = try isWrong(r) && !dest.isPoorer(dp, than: tmp)
                    replace = try !other && !isLocked && (isSame && (status == .ok || r.status != .ok) || hasThis())
                    if other {
                        let isUnreadable = try dest.compare(dp, r.sha) == .unreadable
                        try dest.moveAside(dp, label: isUnreadable ? "读不出的" : "内容不一样的",
                                           why: isUnreadable ? "在目标盘上有一部分读不出来的" : "内容和读出时不一样的")
                    }
                    else if !replace { try dest.moveAside(dp, label: isGood ? "旧的完整版本" : "旧的不完整版本", why: "以前读出来的") }
                } else if try hasThis() {
                    break
                } else if status != .ok || (old?.dst == rel && old?.status != .ok) || dest.mustStay(dp) {
                    log("\(rel.text): another file lies there now - it stays as it is")
                    rel = try place(id, dir, path.lastName, free: true)
                    continue
                } else { try dest.moveAside(dp) }
            }
            isPlaced = try dest.put(tmp, dp, replacing: replace)
            if isPlaced { break }
        }
        let date = try dest.perform("看不了 \(rel.text)") { try Sys.lstat(dest.root.child(rel)) }.st_mtimespec.seconds
        try write(status.text, id, path, rel, mtime: Int64(it.modified.rounded(.down)), btime: Int64(it.created.rounded(.down)), sha: digest,
                  dstMtime: date, bad: status == .short ? size - Int64(done) : missing, unread: unread)
        stats.bytes = base + UInt64(size - missing)
        if status == .ok {
            stats.files += 1
            if isOdd { sayEntry(path) }
        } else {
            stats.damaged += 1
            problem(status.text, why(done, unread), path)
        }
        sayRest(rel, date)
    }

    /// What could be read at an earlier try, and not at this one, comes from the copy of then (which has zeros for what could not be
    /// read).  Returns how much is missing still.
    private func fill(_ fd: Int32, _ tmp: Bytes, _ gaps: [(at: UInt64, place: UInt64, count: Int)], from old: Bytes) throws -> Int64 {
        let from = try dest.perform("读不了 \(old.text)") { try Sys.open(old, O_RDONLY | O_NOFOLLOW) }
        defer { close(from) }
        var left: Int64 = 0
        for g in gaps {
            var i = 0
            while i < g.count {                                       // sector by sector of the disk
                let n = min(4096 - Int((g.place + UInt64(i)) % 4096), g.count - i), at = g.at + UInt64(i)
                i += n
                guard let b = try? Sys.pread(from, n, at), b.count == n, b.contains(where: { $0 != 0 }) else { left += Int64(n); continue }
                try dest.write(fd, b, at: at, tmp)
            }
        }
        return left
    }

    /// Does what this program wrote there still look as it did?
    private func isThere(_ r: Row, _ size: Int64) throws -> Bool {
        guard let s = try dest.look(dest.root.child(r.dst)), s.kind == S_IFREG else { return false }
        return s.bytes == (r.status == .short ? size - r.bad : size) && dest.sameDate(s.st_mtimespec.seconds, r.dstMtime)
    }

    private func isWrong(_ r: Row) -> Bool { wrong[PathKey(r.dst)].map { $0 == 0 || $0 == r.line } ?? false }

    // MARK: what is written down

    private func problem(_ kind: String, _ why: String, _ path: Bytes) {
        problems.append(Problem(kind: kind, why: why, path: path))
        log("\(kind) \(path.isEmpty ? "." : path.text): \(why)")
    }

    private static let entryText = "它在文件夹里的记录坏了（目录项损坏）"

    /// All that the entry says was read - but it has changed somewhere, and nobody can say where.
    private func sayEntry(_ path: Bytes) { problem("ENTRY_DAMAGED", Self.entryText + "：读出来了，可是名字、日期、大小或内容可能有一点不对，打开看看", path) }

    /// The copy has another name than the Mac would show.
    private func sayName(_ dst: Bytes, _ path: Bytes) {
        let name = dst.lastName
        if samePathKey(name) == samePathKey(path.lastName) { return }
        if name.text.contains(" (exfat-dup-") { problem("name_collision", "和另一个重名，存成了 \(name.text)", path) }
        else { problem("name_changed", "这个名字存不了，存成了 \(name.text)", path) }
    }

    private func leaveOut(_ path: Bytes, _ why: String) {
        stats.skippedOverwritten += 1
        problem("skipped_overwritten", "没有读：" + why, path)
    }

    /// Folders that could not be read: what is in them is missing, and nobody can say what it is.  Folders that are listed twice.  And
    /// paths that were asked for (or copied) and are not on the disk - or nobody can say whether they are.
    private func sayUnread(_ holes: [WalkProblem], _ items: [Item], _ an: Analyzer, _ copied: Wanted?) throws {
        var unread: [Bytes: (path: Bytes, why: String)] = [:], said = Set<Bytes>()                // unread: by the folded path
        func say(_ path: Bytes, _ why: String) throws {
            if said.insert(path).inserted { try failed(Place(path), path, "DIR_UNREADABLE", why) }
        }
        var lost: [UInt32: String] = [:]                           // folders that only the Mac has, with a file in their place now
        for (i, it) in items.enumerated() where it.isDirectory && it.view == .macOnly {
            let path = Bytes(text: it.path), why = "它的位置给了别的文件，原来里面有什么不知道了"
            if an.macStatus[i] == .overwritten { lost[it.first] = it.path } else if !leftOut.contains(path) { continue }
            unread[Self.folded(path)] = (path, why)
            if !isPart { if !isOutside(it.path) { leaveOut(path, why) } } else if wants(path) { try say(path, why) }
        }
        let folders = holes.contains { $0.kind == "LOOP" } ? Dictionary(grouping: items.filter { $0.isDirectory }) { $0.first } : [:]
        for p in holes where lost[p.cluster] != p.path {
            let path = Bytes(text: p.path)
            unread[Self.folded(path)] = (path, p.detail)
            if isPart && !wants(path) { continue }
            // The Mac can have an entry that is long out of date.  But of two real folders in one place one has lost what was in it.
            if p.kind == "LOOP", let same = folders[p.cluster], same.contains(where: { $0.path == p.path && $0.view == .macOnly }),
               !isPart || same.contains(where: { $0.path != p.path && wants(Bytes(text: $0.path)) }) {
                problem("same_folder", p.detail, path)
                continue
            }
            try say(path, "文件夹没读到，或没读全：\(p.detail)")
        }
        let missing = wanted.filter { !$0.found } + [copied].compactMap { $0 }
        if missing.isEmpty { return }
        let known = Set(items.lazy.filter { $0.isDirectory }.map { Self.folded(Bytes(text: $0.path)) })
        for m in missing {
            // the last folder on the way to it that is there: was it read?
            let last = m.ways.map { way -> Bytes in
                var p = way
                while !p.isEmpty && !known.contains(p) { p = p.folder }
                return p
            }
            if let f = last.lazy.compactMap({ unread[$0] }).first {
                try say(f.path, "要读的“\(m.name.text)”该在这个文件夹里，可是它没读到，或没读全：\(f.why)")
            } else if !zip(last, m.ways).contains(where: { $0 == $1 }) {
                stats.failed += 1
                problem("NOT_FOUND", "盘上没有这个路径：请看看写得对不对", m.name)
            }
        }
    }

    /// What earlier runs found wrong and this one did not look at stays in the list - unless the file is gone from the disk, or the
    /// finished copy has it now: then what was read out must not pass for all of it, and gets another name.
    private func sayOlder(_ holes: [WalkProblem]) throws {
        let said = Set(problems.lazy.filter { $0.path.isEmpty }.map { $0.kind })
        problems += older.filter { p in
            p.kind == "kept_aside" || (isPart && p.kind != "NOT_FOUND" && !wants(p.path) && !(p.path.isEmpty && said.contains(p.kind)))
        }
        let unread = Set(holes.lazy.filter { $0.isUnread }.map { Bytes(text: $0.path) })
        func isHidden(_ p: Bytes) -> Bool {
            var p = p
            while !p.isEmpty && p != [0x2F] { p = p.folder; if unread.contains(p) { return true } }
            return false
        }
        func key(_ kind: String, _ path: Bytes) -> Bytes { Bytes(text: kind + "\t") + path }
        let why = open.isEmpty ? [:] : Dictionary(older.map { (key($0.kind, $0.path), $0.why) }) { a, _ in a }
        for id in open {
            guard let r = rows[id], !isPart || wants(r.path) else { continue }
            if !inCopy.contains(id), r.status.isWritten || (id.size >= 0 && isHidden(r.path)) {
                problem(r.kind, why[key(r.kind, r.path)] ?? "以前读的时候就不完整", r.path)
                continue
            }
            let dp = dest.root.child(r.dst)
            do {
                if r.status.isWritten, try isThere(r, id.size) && dest.hasContent(dp, r.sha) {
                    try dest.moveAside(dp, label: "旧的不完整版本", why: "拷贝里有完整的了，以前读出来的")
                }
            } catch Trouble.unwritable(let what, let code) {
                problem(r.kind, "以前读出来的这一份不完整（拷贝里有完整的），可是\(what)：\(errorText(code))", r.path)
                continue
            }
            try write("GONE", id, r.path, r.dst)
        }
    }

    private func failed(_ id: Place, _ path: Bytes, _ kind: String, _ why: String) throws {
        if kind == "DIR_UNREADABLE" { stats.foldersUnread += 1 } else { stats.failed += 1 }
        problem(kind, why, path)
        open.remove(id)
        // a copy from an earlier run that is still there, or cannot be looked at now, keeps its line
        if let r = rows[id] {
            if r.kind == kind { return }
            do { if try r.status.isWritten && isThere(r, id.size) { return } } catch Trouble.unwritable { return }
        }
        try write(kind, id, path, path)
    }

    private func write(_ kind: String, _ id: Place, _ path: Bytes, _ dst: Bytes, mtime: Int64 = 0, btime: Int64 = 0, sha: String = "-",
                       dstMtime: Double? = nil, bad: Int64 = 0, unread: Int64 = 0) throws {
        let date = dstMtime.map { String(format: "%.3f", $0) } ?? "-"
        let b = Bytes(text: "\(kind)\t\(id.size)\t\(mtime)\t\(btime)\t\(id.first)\t\(sha)\t") + tsvEscape(path) + [0x09] + tsvEscape(dst)
            + Bytes(text: "\t\(date)\t\(bad)\t\(unread)\n")
        do { try manifest.write(b) } catch { throw Trouble.fatal("写不了清单 \(manifest.path)：\(error)") }
        lines += 1
    }

    private static let problemsHeader = "kind\tdetail\trelpath\n"
    private static let foldersHeader = "relpath\n"

    private func line(_ p: Problem) -> Bytes {
        Bytes(text: p.kind + "\t") + tsvEscape(Bytes(text: p.why)) + [0x09] + (p.path.isEmpty ? [0x2E] : tsvEscape(p.path)) + [0x0A]
    }

    private func writeProblems() throws {
        var b = Bytes(text: Self.problemsHeader)
        for p in problems { b += line(p) }
        do { try replaceFile(file(".problems.tsv"), b, owner: opt.owner) } catch { throw Trouble.fatal("写不了问题清单：\(error)") }
        stats.notes = problems.lazy.filter { $0.isNote }.count
        stats.problems = problems.count - stats.notes
    }

    private func write(whole folders: [Bytes]) throws {
        var b = Bytes(text: Self.foldersHeader)
        for f in folders { b += tsvEscape(f) + [0x0A] }
        do { try replaceFile(file(".folders.tsv"), b, owner: opt.owner) } catch { throw Trouble.fatal("写不了文件夹清单：\(error)") }
    }

    private func progress(force: Bool = false) {
        let t = monotonic()
        guard t - lastProgress >= (force ? 0.2 : 1) else { return }
        lastProgress = t
        autoreleasepool { onProgress?(stats, current) }
    }
}
