import Foundation
import Darwin

/// Where a job puts its files and its lists inside the folder that a person chose: "NAME" and "NAME_拷贝记录", or
/// "NAME 2" and so on when a folder of that name belongs to another disk.
public struct JobPlace: Equatable {
    public var files: String
    public var log: String
    /// The lists of an earlier run for the same disk are there: this run goes on with them.
    public var goesOn = false
    /// Something is at `files` already (nothing of it is overwritten).
    public var filesThere = false
    /// What the earlier runs have copied and what is still there, as far as that is known.
    public var doneBytes: UInt64 = 0
    /// The lists are there, but none of the files that they name: all of it will be done again.
    public var filesGone = false
    /// The note about the disk that these lists belong to cannot be read: the files in them have told.
    public var isGuess = false
    /// The lists do not say where on the disk the files were (those of a read-out by version 1.2.1): all of them are read once more and compared.
    public var isReread = false

    /// What the two jobs of the app add to the name, and what their lists begin with.
    private static let kinds = [(files: "", log: "_拷贝记录", tag: "copy"), (files: "_Mac看不到的文件", log: "_Mac看不到的文件_记录", tag: "extract")]

    /// What macOS and this app write to a disk for themselves.
    public static var systemFolders: Set<String> { Copier.systemFolders }

    /// A place that is known from before.
    public init(files: String, log: String) {
        self.files = files
        self.log = log
        goesOn = true
        filesThere = Sys.exists(Bytes(text: files))
    }

    /// `files` and `log` are added to the name; `source` is where the disk is mounted.  The lists say which disk they are
    /// about: an earlier run is found whatever the disk was called then.  `hidden`: what a check has found on the disk that the Mac does
    /// not show - the files of an old read-out cannot be looked for through the Mac.
    public init(in folder: String, name: String, files: String = "", log: String, tag: String, source: String, hidden: [HiddenItem] = []) {
        let top = Self.outside(folder) as NSString
        let now = Disk(record: (try? volumeID(of: Bytes(text: source)).id).map { Copier.SourceRecord(source: source, id: $0) }, mount: source, hidden: hidden)
        func place(_ name: String) -> JobPlace { JobPlace(files: top.appendingPathComponent(name + files), log: top.appendingPathComponent(name + log)) }

        func key(_ name: String) -> String { name.lowercased() }           // most disks do not tell "BASE" from "Base"
        var ours: [(place: JobPlace, isToday: Bool)] = [], taken = Set<String>()
        for entry in ((try? Sys.list(Bytes(text: top as String))) ?? []).map({ $0.name.text }) where entry.hasSuffix(log) {
            let n = String(entry.dropLast(log.count))
            var p = place(n)
            switch Self.owner(p.log, tag, now, isToday: key(n) == key(name)) {
            case .free: continue
            case .ours(let isGuess): p.isGuess = isGuess; p.lookAtFiles(tag); ours.append((p, key(n) == key(name)))
            case .others, .unknown: break
            }
            taken.insert(key(n))
        }
        // (two of them: the disk was copied twice into this folder, once under each of its names)
        if let best = ours.max(by: { a, b in
            (a.place.filesThere ? 1 : 0, a.place.doneBytes, a.isToday ? 1 : 0) < (b.place.filesThere ? 1 : 0, b.place.doneBytes, b.isToday ? 1 : 0)
        }) { self = best.place; return }
        var p = place(name), k = 1
        while taken.contains(key(k == 1 ? name : "\(name) \(k)")) || (k > 1 && p.filesThere) { k += 1; p = place("\(name) \(k)") }
        p.goesOn = false
        self = p
    }

    /// The folder to look in: `folder`, or the one above the copy if that itself, its lists, or a folder in it was chosen.
    /// A copy in a copy would be taken for a part of it.
    private static func outside(_ folder: String) -> String {
        var out = folder, p = folder as NSString
        while p.length > 1 {
            let up = p.deletingLastPathComponent as NSString, name = p.lastPathComponent
            for k in kinds {
                let logs = name.hasSuffix(k.log) ? [name] : name.hasSuffix(k.files) ? [String(name.dropLast(k.files.count)) + k.log] : []
                if logs.contains(where: { hasLists(up.appendingPathComponent($0), k.tag) }) { out = up as String }
            }
            p = up
        }
        return out
    }

    private static func file(_ log: String, _ name: String) -> String { (log as NSString).appendingPathComponent(name) }
    private static func hasLists(_ log: String, _ tag: String) -> Bool {
        [".source.json", ".manifest.tsv"].contains { Sys.exists(Bytes(text: file(log, tag + $0))) }
    }

    // MARK: whose lists

    /// A disk, as lists are compared with it.
    private struct Disk {
        let record: Copier.SourceRecord?
        /// nil: it is not plugged in, its files cannot be looked for
        let mount: String?
        var hidden: [HiddenItem] = []

        init(record: Copier.SourceRecord?, mount: String?, hidden: [HiddenItem]) { self.record = record; self.mount = mount; self.hidden = hidden }
        init(_ v: MountedVolume, isHere: Bool) {
            record = Copier.SourceRecord(source: v.mountPoint, id: VolumeID(mount: v.mountPoint, fsType: v.fsType, uuid: v.uuid, size: v.totalBytes, share: nil))
            mount = isHere ? v.mountPoint : nil
        }

        /// Are the files of this list on the disk?  A third of them is enough: see `ListSample`.  nil: that cannot be found out.
        func has(_ list: String) -> Bool? {
            guard !hidden.isEmpty else { return mount.flatMap { ListSample.fits(manifest: list, source: $0) } }
            var known: [PathKey: (size: UInt64, date: Double)] = [:], looked = 0, same = 0
            for h in hidden where !h.isDirectory { known[samePathKey(Bytes(text: h.path))] = (h.size, h.modified) }
            guard (try? readList(list, { l in
                guard l.count >= 8, l.whole, l.text(0) == "OK", let size = l.size(1), size > 0, let date = l.int(2) else { return }
                looked += 1
                // (dates on exFAT can have moved by whole quarters of an hour, with the time zone of the Mac)
                if let h = known[samePathKey(l.path(6))], h.size == UInt64(size), isOldDate(Double(date), h.date) { same += 1 }
            })) == true else { return nil }
            if looked > 0 && 3 * same >= looked { return true }
            return mount.flatMap { ListSample.fits(manifest: list, source: $0) }
        }
    }

    private enum Owner: Equatable { case ours(isGuess: Bool), others(String), unknown, free }

    /// Whose lists are these?  Version 1.2.1 did not write down the disk, and the note about it can be damaged: then the files in the list
    /// are looked for on this one.
    private static func owner(_ log: String, _ tag: String, _ now: Disk, isToday: Bool) -> Owner {
        guard hasLists(log, tag) else { return .free }
        let record = file(log, tag + ".source.json"), list = file(log, tag + ".manifest.tsv")
        let noted = Sys.exists(Bytes(text: record))
        if noted, let r = (try? Data(contentsOf: URL(fileURLWithPath: record))).flatMap({ try? JSONDecoder().decode(Copier.SourceRecord.self, from: $0) }) {
            return now.record.map { r.isSame(as: $0) } == true ? .ours(isGuess: false) : .others(r.volume)
        }
        var isEmpty = true
        guard (try? readList(list, { _ in isEmpty = false })) != nil else { return .unknown }
        if isEmpty { return isToday ? .ours(isGuess: noted) : .unknown }
        switch now.has(list) {
        case true?: return .ours(isGuess: noted)
        case false?: return .others("")
        case nil: return .unknown
        }
    }

    public enum Lists: Equatable {
        /// The ones of the job that was here.
        case its
        /// Of the same disk, but begun anew since then.
        case newer
        /// Of another disk, which was called this ("": nobody knows).
        case others(String)
        case none
    }

    /// Whose lists lie here now?  `mark`: what is known of the ones of the job, if it had come to its end.
    public func lists(_ tag: String, of disk: MountedVolume, isHere: Bool, mark: ListMark?) -> Lists {
        let list = Self.file(log, tag + ".manifest.tsv")
        if mark?.fits(list) == true { return .its }
        guard Sys.exists(Bytes(text: list)) else { return .none }
        switch Self.owner(log, tag, Disk(disk, isHere: isHere), isToday: true) {
        case .free: return .none
        case .others(let name): return .others(name)
        case .ours: return mark == nil ? .its : .newer
        case .unknown: return mark == nil ? .its : .others("")
        }
    }

    /// The same files and lists under another name in the same folder: a person can have renamed both, to tell two disks of one name apart.
    public func beside(_ tag: String, of disk: MountedVolume, isHere: Bool, mark: ListMark?) -> JobPlace? {
        guard let k = Self.kinds.first(where: { $0.tag == tag }) else { return nil }
        let top = (log as NSString).deletingLastPathComponent as NSString
        for name in ((try? Sys.list(Bytes(text: top as String))) ?? []).map({ $0.name.text }) where name.hasSuffix(k.log) {
            let p = JobPlace(files: top.appendingPathComponent(String(name.dropLast(k.log.count)) + k.files), log: top.appendingPathComponent(name))
            if p.log != log, p.filesThere, p.lists(tag, of: disk, isHere: isHere, mark: mark) == .its { return p }
        }
        return nil
    }

    /// Copies of this disk that lie at the top of one of these volumes, or in a folder there, the fullest first.
    public static func copies(of disk: MountedVolume, on mounts: [String]) -> [JobPlace] {
        let k = kinds[0], now = Disk(disk, isHere: true)
        var out: [JobPlace] = []
        for m in mounts {
            let top = Bytes(text: m), all = (try? Sys.list(top)) ?? []
            let folders = [top] + all.filter { $0.type == UInt8(DT_DIR) && $0.name.first != 0x2E }.map { top.child($0.name) }
            for f in folders {
                for name in (f == top ? all : (try? Sys.list(f)) ?? []).map({ $0.name.text }) where name.hasSuffix(k.log) {
                    var p = JobPlace(files: f.child(Bytes(text: String(name.dropLast(k.log.count)))).text, log: f.child(Bytes(text: name)).text)
                    guard p.filesThere, owner(p.log, k.tag, now, isToday: false) == .ours(isGuess: false) else { continue }
                    p.lookAtFiles(k.tag)
                    if !p.filesGone { out.append(p) }
                }
            }
        }
        return out.sorted { $0.doneBytes > $1.doneBytes }
    }

    /// How much of what the lists name is there.
    private mutating func lookAtFiles(_ tag: String) {
        // (the notes of the last run alone do not tell: it may have been stopped before it had gone through everything again)
        var done: UInt64 = 0, sizes: [PathKey: UInt64] = [:], nowhere = Set<PathKey>()
        if let d = try? Data(contentsOf: URL(fileURLWithPath: Self.file(log, tag + ".progress.json"))),
           let o = (try? JSONSerialization.jsonObject(with: d)) as? [String: Any] {
            done = ["bytesCopied", "bytesSkipped"].reduce(0) { plus($0, (o[$1] as? NSNumber)?.uint64Value ?? 0) }
        }
        let list = Self.file(log, tag + ".manifest.tsv")
        _ = try? readList(list) { l in
            guard l.count >= 8, l.whole, let size = l.size(1) else { return }
            let k = PathKey(l.path(6)), isThere = CopyItem.Status(l.text(0)).isWritten
            sizes[k] = isThere ? UInt64(max(size, 0)) : nil
            if isThere && tag == "extract" && l.text(4) == "0" { nowhere.insert(k) } else { nowhere.remove(k) }
        }
        isReread = 2 * nowhere.count > sizes.count
        done = max(done, sizes.values.reduce(0, plus))
        let sample = JobSample(manifest: list), there = UInt64(sample.there(in: files)), all = UInt64(sample.count)
        filesGone = !filesThere || (all > 0 && there == 0)
        doneBytes = filesGone ? 0 : all > 0 ? done / all * there + done % all * there / all : done
        if sizes.isEmpty && done == 0 { filesGone = false }
    }
}

/// Two dates of one file; a disk without time zones in its dates shows them moved by whole quarters of an hour when the Mac's zone is another one.
private func isOldDate(_ have: Double, _ want: Double) -> Bool {
    let d = have - want
    return abs(d) < 2.5 || abs(d) < 93_602.5 && abs(d.remainder(dividingBy: 900)) < 2.5
}

/// Tells the list of a job that has come to its end from every other one.  A list only grows: what it was then stays its beginning.
public struct ListMark: Codable, Equatable {
    public let bytes: UInt64
    /// Of a long list only the first and the last part of that.
    public let hash: String

    public init?(_ list: String) {
        guard let n = (try? Sys.lstat(Bytes(text: list)))?.bytes, n >= 0, let h = Self.hash(list, UInt64(n)) else { return nil }
        bytes = UInt64(n)
        hash = h
    }

    public func fits(_ list: String) -> Bool { Self.hash(list, bytes) == hash }

    private static func hash(_ list: String, _ n: UInt64) -> String? {
        guard let fd = try? Sys.open(Bytes(text: list), O_RDONLY) else { return nil }
        defer { close(fd) }
        let part = min(n, 1 << 20)
        guard let a = try? Sys.pread(fd, Int(part), 0), a.count == part, let b = try? Sys.pread(fd, Int(part), n - part), b.count == part else { return nil }
        return sha256Hex(a + b)
    }
}

/// Some of the files that a job has written, spread over the whole list: with them it is soon seen whether they are still there.
public struct JobSample {
    private var paths: [Bytes] = []
    public var count: Int { paths.count }

    public init(manifest: String, most: Int = 60) {
        var last: [PathKey: Int] = [:]                                      // what the list said about a file before does not count any more
        _ = try? readList(manifest) { l in if l.count >= 8, l.whole { last[PathKey(l.path(6))] = l.number } }
        var n = 0, step = 1
        _ = try? readList(manifest) { l in
            guard l.count >= 8, l.whole, l.text(0) == "OK", last[PathKey(l.path(6))] == l.number else { return }
            defer { n += 1 }
            guard n % step == 0 else { return }
            paths.append(l.path(7))
            if paths.count >= 2 * most { paths = stride(from: 0, to: paths.count, by: 2).map { paths[$0] }; step *= 2 }
        }
    }

    /// How many of them are in the folder `files`.
    public func there(in files: String) -> Int {
        let top = Bytes(text: files)
        return paths.reduce(0) { $0 + (Sys.exists(top.child($1)) ? 1 : 0) }
    }
}

/// Files by their paths: how many, the first ones by name, and a mark that is another one for every other set of them.
public struct Names: Codable, Equatable {
    public private(set) var count = 0
    public private(set) var first: [String] = []
    private var sum: UInt64 = 0
    public static let most = 200

    public init() {}
    /// (Only their number is known.)
    public init(count: Int) { self.count = max(count, 0) }

    public var isEmpty: Bool { count == 0 }
    public var mark: String { "\(count)." + String(sum, radix: 36) }

    public mutating func add(_ path: String) { add(Bytes(text: path)) }
    mutating func add(_ path: Bytes) {
        count += 1
        sum = sum &+ PathKey(path).a
        if first.count < Self.most { first.append(path.text) }
    }

    /// Each of these is among those.  (Of more than can be named here that is known only if they are the same ones.)
    func isPart(of all: Names) -> Bool {
        if isEmpty { return true }
        guard !first.isEmpty, count <= all.count else { return false }
        return mark == all.mark || first.count == count && all.first.count == all.count && Set(first).isSubset(of: all.first)
    }
}

/// Goes through the list of a job: is everything that it names still in its place, as large and as old as it was written there?
public struct ListCheck: Equatable, Codable {
    public private(set) var files = 0
    public private(set) var missing = Names()
    /// There, but not as it was: another size, or another date.
    public private(set) var changed = Names()
    /// Copied, although their places on the disk have been given to other files.
    public private(set) var lost = Names()
    /// The copier's word for one of these that was copied before a check had found it.
    private static let foreign = "OVERWRITTEN_IN_COPY"

    public init() {}

    /// `top`: the folder with the files.  What the person has changed in the copy since it was made, and what the job has left as it was because
    /// of that, only has to be there.  `lost`: what a check has found to have no content of its own on the disk any more.  `progress`: how many
    /// of how many.
    public init(log: String, tag: String, files top: String, lost: [String] = [], stop: StopFlag, progress: (Int, Int) -> Void) throws {
        func file(_ ext: String) -> String { (log as NSString).appendingPathComponent(tag + ext) }
        let root = Bytes(text: top), list = file(".manifest.tsv"), given = Set(lost.map { samePathKey(Bytes(text: $0)) })
        guard let disk = try? volumeID(of: root).id else { throw Trouble.fatal("找不到文件夹 \(top)") }
        // what the copier could not copy again is not in the copy: that is known, and not new
        let known = tag != "copy" ? [] : Set(JobProblems(logDir: log, tag: tag, cap: .max).groups.filter { [JobProblems.lostSince, JobProblems.spoiled].contains($0.kind) }
            .flatMap { $0.rows.map { PathKey(Bytes(text: $0.path)) } })
        // the last line of a path counts; and of two that claim one place in the copy, the later one
        var last: [PathKey: (line: Int, place: PathKey?)] = [:], own = Set<PathKey>()
        guard try readList(list, { l in
            guard l.count >= 8, l.whole else { return }
            // (two files that were read out can have the same path: their place on the disk tells them apart)
            let k = PathKey(tag == "copy" ? l.path(6) : l.path(6) + [0x09] + l.bytes(4)), s = CopyItem.Status(l.text(0))
            last[k] = (l.number, s.isInCopy || s == .yours || s == .emptyNow || l.text(0) == Self.foreign ? PathKey(l.path(7)) : nil)
        }) else { throw Trouble.fatal("找不到清单 \(list)") }
        try readList(file("_verify.verified.tsv")) { l in
            guard l.count >= 4, l.whole else { return }
            let k = PathKey(l.path(3))
            if l.text(0) == "CHANGED" { own.insert(k) } else { own.remove(k) }
        }
        var lines: [PathKey: Int] = [:]
        for x in last.values { if let p = x.place { lines[p] = max(lines[p] ?? 0, x.line) } }
        last = [:]
        let all = lines.count
        var told = 0.0
        try readList(list) { l in
            guard l.count >= 8, l.whole else { return }
            let dst = l.path(7), k = PathKey(dst)
            guard lines[k] == l.number else { return }
            if stop.isSet { throw Trouble.stopped }
            files += 1
            if monotonic() - told > 0.2 { told = monotonic(); progress(files, all) }
            if dst.lastName == Copier.finderNotes { return }           // (Finder makes it anew, or not)
            let s = CopyItem.Status(l.text(0)), st: stat?
            do { st = try Sys.look(root.child(dst)) } catch { return changed.add(dst) }
            // (nobody misses that one)
            let isForeign = l.text(0) == Self.foreign
            if !known.isEmpty && known.contains(PathKey(dst)) { return }
            guard let st else { return isForeign ? () : missing.add(dst) }
            if isForeign || !given.isEmpty && s.isWritten && given.contains(samePathKey(l.path(6))) { self.lost.add(l.path(6)) }
            guard s.isWritten, !own.contains(k) else { return }
            let bad = l.size(9) ?? -1, size = s != .short ? l.size(1) : bad < 0 ? nil : (l.size(1) ?? 0) - bad
            let date = l.count > 8 ? Double(l.text(8)).flatMap { $0.isFinite ? $0 : nil } ?? l.int(2).map(Double.init) : l.int(2).map(Double.init), have = st.st_mtimespec.seconds
            let sameDate = date.map { Destination.sameDate(have, $0, disk.fsType) || ["exfat", "msdos"].contains(disk.fsType) && isOldDate(have, $0) } ?? true
            if st.kind != S_IFREG || size.map({ $0 >= 0 && $0 != st.bytes }) ?? false || !sameDate { changed.add(dst) }
        }
        // (a disk that went away in the middle has lost nothing)
        guard let now = try? volumeID(of: root).id, now.mount == disk.mount, now.isSameDisk(as: disk) else { throw Trouble.fatal("找不到文件夹 \(top)") }
        progress(all, all)
    }
}

/// What a job wrote down as wrong, or as worth knowing, by kind.
public struct JobProblems {
    public struct Row: Hashable {
        public let path: String
        public let detail: String
        public init(path: String, detail: String) { self.path = path; self.detail = detail }
    }
    public struct Group {
        public let kind: String
        public var count = 0
        public var rows: [Row] = []
        /// Good to know, but nothing is missing in the copy because of it.
        public var isNote: Bool { !["verify_", "now_", "lost_"].contains { kind.hasPrefix($0) } && (kind.first?.isLowercase ?? false) }
    }
    public private(set) var groups: [Group] = []
    /// Why the lists could not be read, if so.
    public private(set) var unreadable: String?

    public init() {}

    /// Not in the copier's own words: a part of it is in the copy, and it is not on the disk any more.
    public static let gonePartly = "GONE_PARTLY"
    /// Nor this: it has another name on the disk now, and was copied under that.
    public static let renamed = "renamed_since"
    /// Nor these: the last check did not find it in the copy, or not as it was copied, and the Mac does not open its folder on the disk any more.  It
    /// cannot be copied again, but it can still be read directly.
    public static let lostSince = "LOST_SINCE", spoiled = "SPOILED"
    /// Not on the disk any more, and not, or not completely, in the copy: only the person knows what became of it.
    public static let goneKinds = ["GONE_UNCOPIED", "HALF_COPIED", gonePartly, gone]
    /// These in one group: the person is asked about them once.
    public static let gone = "GONE"

    /// The last list of problems of the job, and which copies the last check found wrong ("verify_MISMATCH" and the
    /// like); of each kind at most `cap` with their paths, but all of them counted.
    public init(logDir: String, tag: String, cap: Int = 500) {
        func file(_ ext: String) -> String { (logDir as NSString).appendingPathComponent(tag + ext) }
        var rows: [(kind: String, why: String, rel: Bytes)] = []
        do {
            let there = try readList(file(".problems.tsv")) { l in
                if l.count >= 3 { rows.append((l.text(0), tsvUnescape(l.bytes(1)).text, l.path(2))) }
            }
            if !there { unreadable = "这份清单不见了：记录文件夹被挪走，或者删掉了" }
            let closed = Set(tag == "copy" ? rows.filter { Self.isClosed($0.kind) }.map { PathKey($0.rel) } : [])
            func isClosed(_ rel: Bytes) -> Bool {
                if closed.isEmpty { return false }
                var up = rel.folder
                while !up.isEmpty { if closed.contains(PathKey(up)) { return true }; up = up.folder }
                return closed.contains(PathKey(Bytes(text: ".")))
            }
            if tag == "copy" { Self.sortOut(&rows, logDir, isClosed) }
            for r in rows { add(r.kind, Row(path: r.rel.text, detail: r.why), cap) }
            // the last line of a path counts: it may have been copied and checked again since
            var found: [PathKey: (status: String, path: Bytes)] = [:]
            try readList(file("_verify.verified.tsv")) { l in
                guard l.count >= 4, l.whole else { return }
                let p = l.path(3), s = l.text(0)
                found[PathKey(p)] = s == "GONE" || (s != "CHANGED" && Verifier.right.contains(s)) || p.lastName == Copier.finderNotes ? nil : (s, p)
            }
            let known = Set(groups.first { $0.kind == "changed_in_copy" }?.rows.map { $0.path } ?? [])
            for w in found.values.sorted(by: { $0.path.lexicographicallyPrecedes($1.path) }) {
                if w.status != "CHANGED" {
                    add(!isClosed(w.path) ? "verify_" + w.status : w.status == "MISSING" ? Self.lostSince : Self.spoiled, Row(path: w.path.text, detail: ""), cap)
                }
                else if !known.contains(w.path.text) { add("changed_in_copy", Row(path: w.path.text, detail: "核对之后改过"), cap) }
            }
        } catch { unreadable = "\(error)" }
    }

    /// Such a line is about a folder, or the whole disk: what is in it, the Mac did not show.
    static func isClosed(_ kind: String) -> Bool { kind.hasPrefix("DIR_") || kind == "EMPTY_SOURCE" }

    private mutating func add(_ kind: String, _ row: Row, _ cap: Int) {
        let i = groups.firstIndex { $0.kind == kind } ?? groups.count
        if i == groups.count { groups.append(Group(kind: kind)) }
        groups[i].count += 1
        if groups[i].rows.count < cap { groups[i].rows.append(row) }
    }

    /// Adds files that something else than the job has found, before the others.
    public mutating func put(_ kind: String, _ names: Names, _ detail: String = "") {
        guard !names.isEmpty else { return }
        groups.insert(Group(kind: kind, count: names.count, rows: names.first.map { Row(path: $0, detail: detail) }), at: 0)
    }

    /// Makes one group of all that is not on the disk any more, in the place of the first.  (Each row says what the copy has of it.)
    public mutating func joinGone() {
        let some = groups.filter { Self.goneKinds.contains($0.kind) }
        guard some.count > 1, let at = groups.firstIndex(where: { Self.goneKinds.contains($0.kind) }) else { return }
        groups.removeAll { Self.goneKinds.contains($0.kind) }
        groups.insert(Group(kind: Self.gone, count: some.reduce(0) { $0 + $1.count }, rows: some.flatMap { $0.rows }), at: at)
    }

    public var isEmpty: Bool { groups.isEmpty }

    // MARK: what is not on the disk any more

    /// The copier says the same of a file with a hole that is still on the disk, and of one that is not; it does not look for a half-copied one under
    /// another name; and where it had copied only the beginning of one, it has no more than a note about what is left of that.  That is told apart here.
    private static func sortOut(_ rows: inout [(kind: String, why: String, rel: Bytes)], _ logDir: String, _ isClosed: (Bytes) -> Bool) {
        for i in rows.indices where ["DAMAGED", "SHORT", "SHRUNK"].contains(rows[i].kind)
            && (rows[i].why.hasPrefix("上一次拷贝时留下的") || rows[i].why.hasPrefix("原盘上没有它了")) && !isClosed(rows[i].rel) {
            rows[i].kind = gonePartly
        }
        for i in rows.indices where rows[i].kind == "half_left" && rows[i].why.hasPrefix("上次没拷完，这次原盘上没有它了") { rows[i].kind = "HALF_COPIED" }
        let gone = rows.indices.filter { goneKinds.contains(rows[$0].kind) }
        guard !gone.isEmpty else { return }
        let moved = renamedSince(gone.map { (rows[$0].rel, rows[$0].kind == "HALF_COPIED") }, logDir)
        for i in gone { if let to = moved[PathKey(rows[i].rel)] { rows[i].kind = renamed; rows[i].why = "现在叫：\(to)" } }
    }

    /// For files that are not on the disk any more under these paths: where the copy has the very same file, whole, under another one.
    private static func renamedSince(_ gone: [(rel: Bytes, isHalf: Bool)], _ logDir: String) -> [PathKey: String] {
        struct Look { var size: Int64, date: Int64, part: Int64, number: UInt64, isHalf: Bool }
        let list = (logDir as NSString).appendingPathComponent("copy.manifest.tsv"), parts = (logDir as NSString).appendingPathComponent("copy.partial")
        var looks: [PathKey: Look] = [:]
        let asked = Set(gone.map { PathKey($0.rel) })
        _ = try? readList(list) { l in
            guard l.count >= 8, l.whole, let size = l.size(1), size > 0, let date = l.int(2) else { return }
            let k = PathKey(l.path(6))
            if asked.contains(k) { looks[k] = Look(size: size, date: date, part: l.int(11) ?? -1, number: UInt64(l.text(4)) ?? 0, isHalf: false) }
        }
        for name in ((try? Sys.list(Bytes(text: parts))) ?? []).map({ $0.name.text }) where name.hasSuffix(".tsv") {
            // its first line says which file it is about
            guard let d = try? Data(contentsOf: URL(fileURLWithPath: (parts as NSString).appendingPathComponent(name))), let first = d.split(separator: 0x0A, maxSplits: 1).first,
                  let j = (try? JSONSerialization.jsonObject(with: first)) as? [String: Any], let path = j["path"] as? String,
                  let size = (j["size"] as? NSNumber)?.int64Value, size > 0, let date = (j["mtime"] as? NSNumber)?.int64Value else { continue }
            let k = PathKey(tsvUnescape(Bytes(text: path)))
            if asked.contains(k) { looks[k] = Look(size: size, date: date, part: (j["mtime_ns"] as? NSNumber)?.int64Value ?? -1, number: (j["ino"] as? NSNumber)?.uint64Value ?? 0, isHalf: true) }
        }
        guard !looks.isEmpty else { return [:] }
        let bySize = Dictionary(grouping: looks.keys) { looks[$0]!.size }
        var found: [PathKey: (of: PathKey, path: String)] = [:]             // by the new path: what the list says of it later counts
        _ = try? readList(list) { l in
            guard l.count >= 8, l.whole, let size = l.size(1) else { return }
            let rel = l.path(6), k = PathKey(rel)
            found[k] = nil
            guard l.text(0) == "OK", !asked.contains(k), let date = l.int(2), let some = bySize[size] else { return }
            let part = l.int(11) ?? -1, number = UInt64(l.text(4)) ?? 0
            if let old = some.first(where: { o in
                let x = looks[o]!, sameNumber = x.number != 0 && number != 0 ? x.number == number : nil as Bool?
                return x.date == date && (x.part < 0 || part < 0 || x.part == part) && (sameNumber ?? x.isHalf)
            }) { found[k] = (old, rel.text) }
        }
        return Dictionary(found.values.map { ($0.of, $0.path) }) { a, _ in a }
    }
}

/// What a finished copy does not have as it was on the disk, sorted by what can be done about it.
public struct CopyGaps: Codable, Equatable {
    /// Not in the copy: the Mac could not read it, or did not show it.  The disk may still give it when it is read directly.
    public private(set) var lacking = Names()
    /// The same of folders: what is in them, nobody has seen.
    public private(set) var folders = Names()
    /// And of files that the report of the check had no room to name.
    public private(set) var more = 0
    /// In the copy with a hole in it, and still on the disk.
    public private(set) var partly = Names()
    /// Could not be copied before, and is not on the disk any more.
    public private(set) var gone = Names()
    /// The same, but the first part of it is in the copy, or all of it with a hole.
    public private(set) var halves = Names()
    /// Was copied once: now it is neither on the disk nor in the copy.
    public private(set) var both = Names()
    /// In the copy, but with the content of another file: the check found that its place on the disk was given away.
    public private(set) var wrong = Names()
    /// All there, but for tags, comments and the like, which could not be read.
    public private(set) var marks = Names()
    /// The copy has the person's own version.
    public private(set) var theirs = Names()
    /// How many of these the copy had before (see `JobProblems.lostSince`): the last check has counted them as wrong copies.
    public private(set) var notAgain = 0
    /// Of the disk's Trash the Mac showed only a part, or nothing; and how many files of it are there.
    public private(set) var trashHidden = false
    public private(set) var trashFiles = 0
    /// With a read-out beside it: how many files both have.  (A file that could not be copied is read out, and some other day the Mac gives it after all.)
    public private(set) var twice: Int?
    /// Why the lists could not be read.
    public private(set) var unreadable: String?

    public init() {}

    /// What is not in the copy at all.
    public var items: Int { lacking.count + folders.count + more }

    /// `notShown`: the number of those, as the copier has counted them.
    public init(log: String, notShown: Int) { self.init(JobProblems(logDir: log, tag: "copy", cap: .max), log, notShown, nil, false) }

    /// What is left of them when what was read out directly is counted in.  `after`: that was made with the list of this copy at hand, so it has looked
    /// for all that the copy lacks; or with the list of another copy of the same disk, which lacked what is `asked`.  (Of one that did not look for it,
    /// nobody knows whether it has everything that is in a folder - but for the folders that it says it has read as a whole: `extract.folders.tsv`.)
    public init(log: String, notShown: Int, readOut: String, after: Bool, asked: CopyGaps? = nil) {
        let list = JobProblems(logDir: log, tag: "copy", cap: .max)
        self.init(list, log, notShown, readOut, after || (asked.map { CopyGaps(list, log, notShown, nil, false).isPart(of: $0) } ?? false))
    }

    /// Whoever has looked on the disk for all that is missing there has looked for all that is missing here.
    public func isPart(of g: CopyGaps) -> Bool {
        unreadable == nil && g.unreadable == nil && more <= g.more && (!trashHidden || g.trashHidden)
            && lacking.isPart(of: g.lacking) && folders.isPart(of: g.folders) && partly.isPart(of: g.partly) && marks.isPart(of: g.marks)
    }

    private init(_ list: JobProblems, _ log: String, _ notShown: Int, _ readOut: String?, _ after: Bool) {
        unreadable = list.unreadable
        var got = Set<PathKey>(), opened = Set<PathKey>(), whole = Set<PathKey>(), named = 0
        if let r = readOut {
            if let b = Self.brought(list, log, r) { (got, opened) = (b.files, b.folders); twice = b.twice } else if unreadable == nil { unreadable = "找不到读出文件的清单" }
            _ = try? readList((r as NSString).appendingPathComponent("extract.folders.tsv")) { l in if l.whole { whole.insert(samePathKey(l.path(0))) } }
        }
        for g in list.groups {
            for r in g.rows {
                let k = Self.key(r.path)
                switch g.kind {
                case "NOT_SHOWN":
                    if r.path == "." { more = -1 } else { named += 1; if !got.contains(k) { lacking.add(r.path) } }
                case "DAMAGED", "SHORT", "SHRUNK": if !got.contains(k) { partly.add(r.path) }
                case JobProblems.lostSince: notAgain += 1; if !got.contains(k) { lacking.add(r.path) }
                case JobProblems.spoiled: notAgain += 1; if !got.contains(k) { partly.add(r.path) }
                case "GONE_UNCOPIED": gone.add(r.path)
                case "HALF_COPIED", JobProblems.gonePartly: halves.add(r.path)
                case "GONE_BOTH": both.add(r.path)
                case "OVERWRITTEN_IN_COPY": wrong.add(r.path)
                case "FAILED_XATTR": if !got.contains(Self.double(r.path)) { marks.add(r.path) }
                case "changed_in_copy": theirs.add(r.path)
                case "trash_unread", "trash_partly": trashHidden = true
                case _ where g.isNote || g.kind.hasPrefix("verify_"): break
                case _ where JobProblems.isClosed(g.kind): if !(after && opened.contains(k)) && !whole.contains(k) { folders.add(r.path) }
                default: if !got.contains(k) { lacking.add(r.path) }
                }
            }
        }
        more = more == 0 || readOut != nil ? 0 : max(notShown - named, 1)
        if trashHidden { trashFiles = Self.trashed(log, "copy") + (readOut.map { Self.trashed($0, "extract") } ?? 0) }
    }

    /// (The copier has a word for the second one of two files with one name.)
    private static func key(_ path: String) -> PathKey {
        let other = "（同名的另一个）"
        return samePathKey(Bytes(text: path.hasSuffix(other) ? String(path.dropLast(other.count)) : path))
    }

    /// The file beside this one that has its tags, comments and the like (on exFAT).
    private static func double(_ path: String) -> PathKey {
        let p = Bytes(text: path)
        return samePathKey(p.folder.child(Bytes(text: "._") + p.lastName))
    }

    /// Which of the files a read-out has, whole, or has found to be lost; in which of the folders anything at all was found by it, or by the copier; and
    /// how many files both have.  nil: its list is not there (its disk may not be plugged in).
    private static func brought(_ list: JobProblems, _ copy: String, _ readOut: String) -> (files: Set<PathKey>, folders: Set<PathKey>, twice: Int)? {
        var asked = Set<PathKey>(), closed = Set<PathKey>(), got = Set<PathKey>(), opened = Set<PathKey>(), all = Set<PathKey>(), both = Set<PathKey>()
        let top = key(".")
        for g in list.groups where !g.isNote {
            for r in g.rows {
                if JobProblems.isClosed(g.kind) { closed.insert(key(r.path)) }
                asked.insert(g.kind == "FAILED_XATTR" ? double(r.path) : key(r.path))
            }
        }
        func open(_ rel: Bytes) {
            guard opened.count < closed.count else { return }
            if closed.contains(top) { opened.insert(top) }
            var up = rel.folder
            while !up.isEmpty { let k = samePathKey(up); if closed.contains(k) { opened.insert(k) }; up = up.folder }
        }
        guard (try? readList((readOut as NSString).appendingPathComponent("extract.manifest.tsv"), { l in
            guard l.count >= 8, l.whole else { return }
            let rel = l.path(6), k = samePathKey(rel)
            if ["OK", "YOURS", "EMPTY_NOW"].contains(l.text(0)) { open(rel); all.insert(k); if asked.contains(k) { got.insert(k) } } else { got.remove(k); all.remove(k) }
        })) == true else { return nil }
        _ = try? readList((readOut as NSString).appendingPathComponent("extract.problems.tsv")) { l in
            guard l.count >= 3, l.text(0) == "skipped_overwritten" else { return }
            let rel = l.path(2)
            open(rel)
            got.insert(samePathKey(rel))
        }
        if opened.count < closed.count || !all.isEmpty {
            _ = try? readList((copy as NSString).appendingPathComponent("copy.manifest.tsv")) { l in
                guard l.count >= 8, l.whole else { return }
                let rel = l.path(6), s = CopyItem.Status(l.text(0))
                if s.isInCopy { open(rel) }
                guard !all.isEmpty else { return }
                let k = samePathKey(rel)
                if s.isWritten && all.contains(k) { both.insert(k) } else { both.remove(k) }
            }
        }
        return (got, opened, both.count)
    }

    /// How many files of the disk's Trash are in a job's list.  (Not what Finder writes there for itself.)
    private static func trashed(_ log: String, _ tag: String) -> Int {
        var have = Set<PathKey>()
        let top = Copier.trash + [0x2F]
        _ = try? readList((log as NSString).appendingPathComponent(tag + ".manifest.tsv")) { l in
            guard l.count >= 8, l.whole else { return }
            let rel = l.path(6)
            guard rel.starts(with: top), rel.lastName != Copier.finderNotes else { return }
            let k = samePathKey(rel), s = CopyItem.Status(l.text(0))
            if s.isWritten || s == .yours || s == .emptyNow { have.insert(k) } else { have.remove(k) }
        }
        return have.count
    }

    /// The numbers of a copy whose lists nobody has looked at in this way.
    public init(_ c: CopyStats, gone n: Int) {
        partly = Names(count: c.filesDamaged)
        gone = Names(count: n)
        lacking = Names(count: max(c.problems - c.filesDamaged - n, c.filesFailed + c.dirsFailed + c.notShown))
        trashHidden = c.trashUnread
    }
}
