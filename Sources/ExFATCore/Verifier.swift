import Foundation
import Darwin

public struct VerifyStats: Codable {
    public var ok = 0                      // right, the ones from an earlier run included
    public var damaged = 0                 // the copy is all that could be read; parts of the original are missing in it
    public var changed = 0                 // was right, and somebody has worked on it since: nothing is wrong
    public var mismatch = 0
    public var sizeDiff = 0                // smaller than it was made, or another size with the same date
    public var missing = 0
    public var readError = 0
    public var notCopied = 0               // the list of the copy says that they could not be copied
    public var notChecked = 0              // copied, but not in the list: nothing to compare them with
    public var bytes: UInt64 = 0
    public var filesTotal = 0              // to be read in this run
    public var bytesTotal: UInt64 = 0
    public var alreadyVerified = 0         // read and found right before; only looked at this time (is it there, size, date)
    public var fromMemory = 0              // macOS did not let go of what it had in memory: perhaps not read from the disk
    public var problems = 0                // copies that are not what was read off the source
    public init() {}
    /// How far it is: files that are done with, of how many.
    public var filesDone: Int { ok + damaged + changed + problems - notChecked }
    public var filesInAll: Int { max(filesTotal + alreadyVerified, filesDone) }
}

/// Reads every copied file back from the destination and compares it with the SHA-256 the copier took while reading
/// the source (port of verify_copy.py).  Reads the destination only.  What macOS still has of a file in memory is thrown
/// away first: the disk is checked, not the memory.
///
/// A check that was stopped goes on where it was.  After one that went through to its end, a new one begins from the start:
/// who asks again wants to know what has happened since.  Right after a copy (`copier`) only the files that were not found
/// right before are read.  A result counts for the very copy it is about: the line of the manifest, the SHA-256 there, and
/// the file itself as it was then (see `state`).  Results about a copy in another place are kept aside and everything is
/// checked anew.
///
/// <tag>.verified.tsv   one line per result; the last line of a path counts.  CHANGED: was right and has been worked on
///                      since (with the SHA-256 it had when it was right); GONE: does not belong to the copy any more
/// <tag>.state.json     where in that list the present round began, and whether it went through
/// <tag>.place.json     where the copy is
public final class Verifier {
    static let header = "status\tsize\tsha256_found\tdst_relpath\tmanifest_line\tfile_state\n"
    /// Results that do not say that something is wrong with the copy.
    static let right: Set<String> = ["OK", "DAMAGED", "CHANGED", "REPLACED"]

    public let manifestPath: String
    public let destination: String
    public let outPath: String
    public let stop: StopFlag
    public private(set) var stats = VerifyStats()
    public private(set) var current = ""
    /// How many lines the list of what was copied has.
    public private(set) var lines: UInt32 = 0
    private var known = 0                  // the lines that are about something copied, or left as it was
    public var onProgress: ((VerifyStats, String) -> Void)?
    public var onLog: ((String) -> Void)?
    /// The copier that has just run: everything it says is in the copy has to be among what is checked.
    public var copier: Copier?
    /// For runs as administrator: whose files the results are.
    public var owner: Owner?
    private let placePath: String, statePath: String
    private let fresh: Bool
    private var fs = ""
    private var lastProgress = 0.0
    private var readable: Bytes?           // a file that could be read: it can tell whether the disk still answers
    private var waited = -100.0            // when it was last waited to see whether the disk is going
    private var failure: Int32 = 0         // the code of the last read error
    private var stuck = false              // the last file may have been read from memory

    private struct Row {
        var status: CopyItem.Status
        var size: Int64
        var bad: Int64
        var date: Double                   // of the copy when it was made; 0: not known
        var sha: UInt64                    // the beginning of it
        var made: UInt32                   // the line of when the copy was made: that one is written into the results
        var line: UInt32
        var offset: UInt64
        /// nil: not known
        var sizeInCopy: Int64? { status != .short ? size : bad < 0 ? nil : size - bad }
    }

    private struct State: Codable { var from: UInt64; var finished: Bool }

    /// A result of before: OK, DAMAGED or CHANGED, and the file's state then.
    private struct Done { var status: StaticString; var state: UInt64?; var memory = false }

    /// `fresh`: begin from the start, also if the last check was stopped.
    public init(manifest: String, destination: String, outDir: String, tag: String, stop: StopFlag, fresh: Bool = false) throws {
        manifestPath = manifest
        self.destination = resolvedPath(destination)
        func file(_ ext: String) -> String { (outDir as NSString).appendingPathComponent(tag + ext) }
        outPath = file(".verified.tsv")
        placePath = file(".place.json")
        statePath = file(".state.json")
        self.stop = stop
        self.fresh = fresh
        do { _ = try Sys.lstat(Bytes(text: manifest)) } catch let e as SysError {
            throw Trouble.fatal([ENOENT, ENOTDIR].contains(e.code) ? "找不到拷贝清单 \(manifest)" : "读不了拷贝清单 \(manifest)：\(errorText(e.code))")
        }
        try refuseLargeExFAT("校验记录的文件夹", outDir)
        do { try FileManager.default.createDirectory(atPath: outDir, withIntermediateDirectories: true) } catch {
            throw Trouble.fatal("写不了校验记录 \(outDir)：\(errorWords(error))")
        }
    }

    private func keepResults(_ label: String) throws {
        let p = Bytes(text: outPath)
        guard try Sys.look(p) != nil else { return }
        var to = Bytes(text: outPath + "." + label), k = 2
        while try Sys.look(to) != nil { to = Bytes(text: "\(outPath).\(label)_\(k)"); k += 1 }
        try Sys.renameNew(p, to)
    }

    /// Returns 0 when everything in the list is there and right, 1 when not, 2 when the check could not go on
    /// (`Trouble.fatal` is thrown then), 3 when stopped.
    public func run() throws -> Int32 {
        let top = Bytes(text: destination)
        guard let root = try? Sys.stat(top), root.kind == S_IFDIR else { throw Trouble.fatal("找不到拷贝的文件夹 \(destination)") }
        guard let disk = try? volumeID(of: top).id else { throw Trouble.fatal("找不到拷贝的文件夹 \(destination)") }
        fs = disk.fsType
        func here() -> Bool {
            guard let s = try? Sys.stat(top), let d = try? volumeID(of: top).id else { return false }
            return s.st_dev == root.st_dev && s.st_ino == root.st_ino && d.mount == disk.mount && d.isSameDisk(as: disk)
        }
        let manifest: Int32
        do { manifest = try Sys.open(Bytes(text: manifestPath), O_RDONLY) } catch let e as SysError {
            throw Trouble.fatal(e.code == ENOENT ? "找不到拷贝清单 \(manifestPath)" : "读不了拷贝清单 \(manifestPath)：\(errorText(e.code))")
        }
        defer { close(manifest) }
        // a copy that goes on would add to the list while it is being checked (this run's own copier is done)
        if copier == nil, flock(manifest, LOCK_SH | LOCK_NB) != 0, errno == EWOULDBLOCK { throw Trouble.fatal("拷贝还在进行：等它完了再校验") }
        let (rows, listed) = try loadManifest()
        try checkPlace(disk)
        let out: AppendFile
        do { out = try AppendFile(outPath, header: Self.header, owner: owner) } catch { throw Trouble.fatal("写不了校验记录 \(outPath)：\(error)") }
        defer { out.close() }
        guard out.claim() else { throw Trouble.fatal("这份拷贝正在被另一个程序校验") }

        func save(_ s: State) throws {
            do { try replaceFile(statePath, Bytes(try JSONEncoder().encode(s)), owner: owner) } catch { throw Trouble.fatal("写不了校验记录 \(statePath)：\(error)") }
        }
        var state = (try? Data(contentsOf: URL(fileURLWithPath: statePath))).flatMap { try? JSONDecoder().decode(State.self, from: $0) }
            ?? State(from: 0, finished: true)
        if fresh || state.finished || state.from > out.size { state = State(from: out.size, finished: false) }
        try save(state)
        let (done, before, strays) = try loadResults(rows, from: copier != nil && !fresh ? 0 : state.from)
        func result(_ s: String, _ size: Int64, _ sha: String, _ dst: Bytes, _ line: UInt32, _ state: UInt64? = nil, memory: Bool = false) throws {
            let t = state.map { (memory ? "m" : "") + String($0, radix: 16) } ?? "-"
            do { try out.write(Bytes(text: "\(s)\t\(size)\t\(sha)\t") + dst + Bytes(text: "\t\(line)\t\(t)\n")) } catch {
                throw Trouble.fatal("写不了校验记录 \(outPath)：\(error)")
            }
        }
        for p in strays { try result("GONE", -1, "-", tsvEscape(p), 0) }

        let todo = rows.sorted { $0.value.line < $1.value.line }
        func toRead(_ r: Row) {
            if r.status != .emptyDir { stats.filesTotal += 1 }    // (they are not counted as right ones either)
            stats.bytesTotal = plus(stats.bytesTotal, UInt64(max(r.size, 0)))
        }
        for (k, r) in todo where done[k] == nil { toRead(r) }
        stats.notChecked = copier?.notListed { listed.contains($0) } ?? 0
        count()
        for (k, r) in todo {
            if stop.isSet { break }
            let goOn = try autoreleasepool { () -> Bool in
                let line = try manifestLine(manifest, r)
                let rel = tsvUnescape(line.dst), path = top.child(rel)
                if let d = done[k] {
                    let status = "\(d.status)"
                    if status == "CHANGED" ? Sys.exists(path) : looksTheSame(path, r, d.state) {
                        add(status, r)
                        stats.alreadyVerified += 1
                        if d.memory { stats.fromMemory += 1 }
                        progress()
                        return true
                    }
                    toRead(r)
                }
                current = rel.text
                var state: UInt64?, tries = 1
                let read = stats.bytes
                var now = check(path, r, line.sha, line.fork, before[k], &state)
                while now?.0 == "READ_ERROR", try stays(here, path), !stop.isSet, tries < 3, Self.mayPass(failure) {
                    Thread.sleep(forTimeInterval: 0.3 * Double(tries))
                    tries += 1
                    stats.bytes = read
                    now = check(path, r, line.sha, line.fork, before[k], &state)
                }
                guard let (status, found) = now, !stop.isSet || status != "READ_ERROR" else { return false }
                if status == "MISSING" || status == "READ_ERROR", !here() { throw Trouble.fatal("放拷贝的硬盘断开了：接回来以后再校验一次") }
                if status == "OK", r.status.isWritten, r.size > 0 { readable = path }
                add(status, r)
                if stuck && status == "OK" { stats.fromMemory += 1 }
                try result(status, r.size, found, line.dst, r.made, state, memory: stuck && status == "OK")
                if status != "OK" { onLog?("\(status) \(rel.text)") }
                progress()
                return true
            }
            if !goOn { break }
        }
        progress(force: true)
        if stop.isSet { return 3 }
        state.finished = true
        try save(state)
        // (the copier has said already that there was nothing to copy; and all that is there can be the person's own)
        if rows.isEmpty && stats.notCopied == 0 && known == 0 && copier == nil { throw Trouble.fatal("拷贝清单是空的：没有可校验的东西") }
        return stats.problems + stats.damaged + stats.notCopied == 0 ? 0 : 1
    }

    /// An error that can be gone the next time.
    private static func mayPass(_ code: Int32) -> Bool { Copier.diskErrors.contains(code) || Copier.passingErrors.contains(code) }

    /// Something cannot be read: is the disk still there?  One that was just pulled out looks mounted for a moment more - then
    /// everything on it would be called unreadable.
    private func stays(_ here: () -> Bool, _ path: Bytes) throws -> Bool {
        let io = SourceIO(), t = monotonic()
        while here() {
            if !Copier.diskErrors.contains(failure) || stop.isSet { return true }
            let answer = readable.flatMap { $0 == path ? nil : io.answers($0, at: 0, 0x4000) }, now = monotonic()
            if answer == true { return true }
            if answer == false && now - t > 10 {
                throw Trouble.fatal("放拷贝的硬盘还接着，可是什么都读不出来：把它拔下来重新接上，再校验一次")
            }
            if answer == nil && (now - t > 3 || now - waited < 30) {
                if now - t > 3 { waited = now }
                return true
            }
            Thread.sleep(forTimeInterval: 0.25)
        }
        return false
    }

    private func add(_ status: String, _ r: Row) {
        switch status {
        case "OK": if r.status != .emptyDir { stats.ok += 1 }
        case "DAMAGED": stats.damaged += 1
        case "CHANGED": stats.changed += 1
        case "MISMATCH": stats.mismatch += 1
        case "SIZE_DIFF": stats.sizeDiff += 1
        case "MISSING": stats.missing += 1
        default: stats.readError += 1
        }
        count()
    }

    private func count() { stats.problems = stats.mismatch + stats.sizeDiff + stats.missing + stats.readError + stats.notChecked }

    private func progress(force: Bool = false) {
        let t = monotonic()
        if force || t - lastProgress >= 1 { lastProgress = t; onProgress?(stats, current) }
    }

    /// What the manifest says now is in the copy, by the path there, and the paths on the source that this is about.  The
    /// last line of a path counts.
    private func loadManifest() throws -> ([PathKey: Row], Set<PathKey>) {
        var last: [PathKey: (row: Row, place: PathKey)] = [:]
        // two files that were read out can have the same path: there the first cluster (in the fifth column) tells them apart
        let name = manifestPath as NSString, tag = name.lastPathComponent.replacingOccurrences(of: ".manifest.tsv", with: "")
        let isReadOut = CopyOutcome.load(logDir: name.deletingLastPathComponent, tag: tag)?.todo != nil
        try readList(manifestPath) { l in
            guard l.whole else { return }                          // cut off by a crash
            lines = UInt32(clamping: l.number)
            guard l.isItem, let size = l.size(1) else { return }
            known += 1
            let k = PathKey(l.path(6) + (isReadOut ? [0x09] + l.bytes(4) : [])), st = CopyItem.Status(l.text(0))
            guard st.isInCopy || st.isBad || st == .yours else { last[k] = nil; return }
            let date = l.count > 8 ? Double(l.text(8)).flatMap { $0.isFinite ? $0 : nil } : nil, line = UInt32(clamping: l.number)
            let made = l.int(15).flatMap { (1 ... Int64(UInt32.max)).contains($0) ? UInt32($0) : nil }
            last[k] = (Row(status: st, size: size, bad: l.size(9) ?? -1, date: date ?? 0, sha: shaKey(l.bytes(5)) ?? 0,
                           made: made ?? line, line: line, offset: l.offset), PathKey(l.path(7)))
        }
        var rows: [PathKey: Row] = [:], listed = Set<PathKey>()
        for x in last.values {
            if !x.row.status.isInCopy && x.row.status != .yours { stats.notCopied += 1; continue }
            if let o = rows[x.place], o.line > x.row.line { continue }       // two that claim one place: the later one has it
            rows[x.place] = x.row
        }
        for (k, x) in last where rows[x.place]?.line == x.row.line { listed.insert(k) }
        return (rows, listed)
    }

    private func manifestLine(_ fd: Int32, _ r: Row) throws -> (dst: Bytes, sha: String, fork: String) {
        if let c = try? listCells(fd, at: r.offset), c.count >= 8 { return (c[7], c[5].text, c.count > 12 ? c[12].text : "-") }
        throw Trouble.fatal("读不到拷贝清单，或者它被改过了：\(manifestPath)")
    }

    /// The folder with the copy: on which disk, and which folder there.
    private func checkPlace(_ v: VolumeID) throws {
        let now = ["disk": v.name, "folder": pathOnVolume(destination, v)]
        let old = (try? Data(contentsOf: URL(fileURLWithPath: placePath))).flatMap { try? JSONDecoder().decode([String: String].self, from: $0) }
        guard old != now else { return }
        do {
            if old != nil {
                try keepResults("other_place")
                onLog?("the results so far are about a copy in another place - everything is checked again")
            }
            let enc = JSONEncoder()
            enc.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
            try replaceFile(placePath, Bytes(try enc.encode(now)), owner: owner)
        } catch { throw Trouble.fatal("写不了校验记录 \(placePath)：\(error)") }
    }

    /// What was found before about a copy that is still the same one.
    enum Before { case right, worked }                             // worked: the person has changed it since it was right

    /// What was found right (from `from` on in the list of results) about the copies that are still the same ones; what was
    /// found about them at any time; and the paths of wrong ones that do not belong to the copy any more.  (Lines of version
    /// 1.2.1 and older do not say which copy they are about, and small files were not read from the disk then.)
    private func loadResults(_ rows: [PathKey: Row], from: UInt64) throws -> ([PathKey: Done], [PathKey: Before], [Bytes]) {
        var done: [PathKey: Done] = [:], before: [PathKey: Before] = [:], wrong: [PathKey: Bytes] = [:], renamed: [Int64: PathKey] = [:]
        for (k, r) in rows where r.made != r.line { renamed[Int64(r.made)] = k }
        try readList(outPath) { l in
            guard l.count >= 4, l.whole else { return }
            let k = PathKey(l.path(3)), s = l.text(0), right = Self.right.contains(s)
            done[k] = nil
            wrong[k] = right || s == "GONE" || rows[k] != nil ? nil : l.path(3)
            guard s != "REPLACED", let made = l.int(4) else { return }
            // (perhaps the copier gave it another name later on: its folder was in the way, say)
            let isIts = rows[k].map { Int64($0.made) == made } ?? false
            guard let n = isIts ? k : renamed[made], let r = rows[n] else { return }
            // (a smaller one can be the person's work; one that was found wrong in any other way has to be right again first)
            guard right, shaKey(l.bytes(2)) ?? 0 == r.sha else { if s != "SIZE_DIFF" { before[n] = nil }; return }
            before[n] = s == "CHANGED" ? .worked : .right
            if isIts && l.offset >= from {
                let t = l.count > 5 ? l.text(5) : "-", memory = t.hasPrefix("m")
                done[k] = Done(status: s == "OK" ? "OK" : s == "DAMAGED" ? "DAMAGED" : "CHANGED", state: UInt64(memory ? String(t.dropFirst()) : t, radix: 16), memory: memory)
            }
        }
        // what may have been read from memory only is read again - unless it is like that with this disk: then it would be for nothing
        let held = done.filter { $0.value.memory }.map { $0.key }
        if held.count <= max(20, done.count / 10) { for k in held { done[k] = nil } }
        return (done, before, wrong.values.sorted { $0.lexicographicallyPrecedes($1) })
    }

    private func isOldDate(_ st: stat, _ r: Row) -> Bool { r.date == 0 || Destination.sameDate(st.st_mtimespec.seconds, r.date, fs) }

    /// Stands for a file as it is at this moment: which one it is, and when it was last changed in any way.  That cannot be
    /// put back as a modification date can.  (exFAT has no such date; there this is not more than size and date.)  nil: it was
    /// changed just now, and where only whole seconds are written down, that may go on within the same one.
    private func state(_ st: stat) -> UInt64? {
        let c = st.st_ctimespec
        if fs != "apfs", (-2.0 ..< 2.0).contains(Date().timeIntervalSince1970 - c.seconds) { return nil }
        var x = UInt64(st.st_ino)
        for v in [UInt64(bitPattern: Int64(c.tv_sec)), UInt64(bitPattern: Int64(c.tv_nsec)), UInt64(bitPattern: st.bytes)] {
            x = (x ^ v) &* 0x9E37_79B9_7F4A_7C15                  // (spreads every bit over the upper half; that comes down again)
            x ^= x >> 32
        }
        return x
    }

    /// Is a file that was found right before still the same, and as it was then?  (Links and folders are simply checked again.)
    private func looksTheSame(_ path: Bytes, _ r: Row, _ then: UInt64?) -> Bool {
        guard r.status.isWritten, let t = then, let st = try? Sys.lstat(path), st.kind == S_IFREG, state(st) == t else { return false }
        return (r.sizeInCopy == nil || st.bytes == r.sizeInCopy) && isOldDate(st, r)
    }

    /// What is there, and its hash; nil when stopped.  `state`: of the file that was read, before it was.
    private func check(_ path: Bytes, _ r: Row, _ sha: String, _ fork: String, _ before: Before?, _ state: inout UInt64?) -> (String, String)? {
        stuck = false
        let finders = path.lastName == Copier.finderNotes          // Finder writes it anew whenever somebody looks at the copy
        do {
            let st = try Sys.lstat(path)
            let changed = finders || (before != nil && !isOldDate(st, r))
            // whoever has worked on one that was not whole has not made it whole by that: the next copy looks into it
            let worked = r.status == .ok || r.status == .symlink ? "CHANGED" : "DAMAGED"
            if r.status == .emptyDir { return (st.kind == S_IFDIR ? "OK" : "MISSING", "-") }
            if r.status == .yours { return ("CHANGED", "-") }      // the person's own version: it only has to be there
            if r.status == .symlink {
                guard st.kind == S_IFLNK else { return ("MISMATCH", "-") }
                let found = sha256Hex(try Sys.readlink(path))
                return ["-", "", found].contains(sha) ? ("OK", found) : changed ? ("CHANGED", sha) : ("MISMATCH", found)
            }
            guard st.kind == S_IFREG else { return ("MISMATCH", "-") }
            // (a film that was cut off can have a new date too: whether a smaller one is the person's work, only the source can tell)
            if let n = r.sizeInCopy, st.bytes != n { return finders ? ("CHANGED", sha) : changed && (st.bytes > n || before == .worked) ? (worked, sha) : ("SIZE_DIFF", "-") }
            let fd = try Sys.open(path, O_RDONLY | O_NOFOLLOW)
            defer { close(fd) }
            state = self.state(try Sys.fstat(fd))
            stuck = !Sys.forgetCached(fd, size: UInt64(st.st_size))
            _ = fcntl(fd, F_NOCACHE, 1)
            var h = SHA256Stream(), at: UInt64 = 0
            while true {
                let b = try Sys.pread(fd, Copier.chunk, at)
                b.withUnsafeBytes { h.update($0) }
                at += UInt64(b.count)
                stats.bytes += UInt64(b.count)
                if stop.isSet { return nil }
                progress()
                if b.count < Copier.chunk { break }
            }
            let found = h.hexDigest()
            if found == sha, fork.count == 64 {                    // a font, say, can have all that it is in there
                let f: Bytes?
                do { f = try Sys.xattr(path, Copier.resourceFork) } catch let e as SysError where e.code == ENOATTR { f = nil }
                if f.map(sha256Hex) != fork { return ("MISMATCH", "-") }
            }
            return found == sha ? (r.status == .ok ? "OK" : "DAMAGED", found) : finders ? ("CHANGED", sha) : changed ? (worked, sha) : ("MISMATCH", found)
        } catch let e as SysError {
            guard e.code == ENOENT || e.code == ENOTDIR else { failure = e.code; return ("READ_ERROR", e.name) }
            return finders ? ("CHANGED", sha) : ("MISSING", "-")
        } catch { failure = 0; return ("READ_ERROR", "-") }
    }
}
