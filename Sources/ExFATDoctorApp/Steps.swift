import Foundation
import ExFATCore

extension CheckReport {
    /// All of the disk was looked at.
    var isWhole: Bool { unreadFolders == 0 && incomplete.isEmpty }
    /// Tells this state of the disk from every other one; nil if that cannot be said of what was found.
    var key: String? { isWhole && !changedMeanwhile ? contentKey : nil }
    /// Files that the Mac wrote a folder into: a piece of them is something else now.
    var hitFiles: Set<String> { Set(wrapFindings.filter { $0.verdict == .fileOverwritten }.map { $0.ownerPath ?? "" }) }
    /// These, and files that only the Mac has and that have lost a piece of their space to others.
    var brokenFiles: Set<String> { hitFiles.union(macOnly.filter { !$0.isDirectory && $0.status == .partlyOverwritten }.map { $0.path }) }
    /// Files that share a piece of their space: in one of them it is something else now, and nobody can say in which.
    var mixedFiles: Set<String> { Set(partlyOverwritten).subtracting(brokenFiles) }
}

/// Something that speaks against formatting the disk.
struct OpenPoint: Identifiable, Equatable {
    let id: String
    let icon: String
    let text: String
    /// The step that settles it.
    var step: Int?
    /// Only the person can settle it: what to look at first.
    var advice: String?
}

/// Something that the person has to know before the disk is erased, though nothing can be done about it any more.
struct Lost: Equatable {
    let text: String
    /// What the list of them calls it (see `problemTitle`).
    let kind: String
    let names: Names
}

extension Names {
    /// “Day1/c.mov”, or “Day050/C0000.MP4 等”; nothing if only their number is known.
    var brief: String { first.first.map { $0 + (count > 1 ? " 等" : "") } ?? "" }
    /// The same after a colon.
    var tail: String { first.isEmpty ? "" : "：" + brief }

    init<S: Sequence>(_ s: S) where S.Element == String { self.init(); s.forEach { add($0) } }
}

// MARK: - one copy

/// What the lists say of a finished copy, alone and together with what was read out.
extension VolumeState {
    /// What the copy by itself does not have as it was on the disk.  Nothing is said about a copy that is not finished.
    func lacks(_ j: CopyJob) -> CopyGaps {
        guard j.isFinished else { return CopyGaps() }
        return j.lacks.flatMap { $0.unreadable == nil ? $0 : nil } ?? CopyGaps(j.copy, gone: 0)
    }

    /// What was made when a check had found this is of the disk as the last check has found it, as far as anybody can tell.  (One that something was written
    /// during says nothing for sure - but if it has found something else, the disk is not the same any more.)
    private func isOfNow(_ key: String?) -> Bool {
        guard let r = report else { return true }
        if let k = r.key { return key == k }
        return !r.changedMeanwhile || !r.isWhole || key == nil || r.contentKey == nil || key == r.contentKey
    }

    /// The read-out is a complete one, and of the disk as the last check found it.
    private var isReadOutGood: Bool { extractJob.map { $0.isComplete && isOfNow($0.key) } ?? false }

    /// The read-out has looked for all that the copy lacks: it was made with the list of this very copy at hand, or with the one of another copy of the
    /// same disk that lacked all of it too.
    func isFollowed(_ j: CopyJob) -> Bool {
        guard j.isFinished, let e = extractJob, e.stats.afterCopy else { return false }
        return e.after == j.id || j.key != nil && j.key == e.key && (e.asked.map { lacks(j).isPart(of: $0) } ?? false)
    }

    /// The lists of both have been compared.  (Both have to be there for that.)
    func isWeighed(_ j: CopyJob) -> Bool { extractJob.map { e in rests.contains { $0.copy == j.id && $0.readOut == e.id } } ?? false }

    /// The disk was known in the same state when the read-out was begun as when the copy was: after the same check, or one that had found the same.
    private func isAlike(_ e: ExtractJob, _ j: CopyJob) -> Bool {
        guard let k = e.key else { return j.key == nil && e.report != nil && e.report == j.report }
        // (the copy can have been made after a check that was disturbed, but had found nothing else)
        return k == report?.key ?? j.key || j.key == nil && j.report != nil && j.report?.path == reportURL?.path && k == report?.contentKey
    }

    /// What it lacks when all that was read out is counted in, however good that is.  (A read-out that was made before has to be of the same state of the
    /// disk as the copy.)
    private func rest(_ j: CopyJob) -> CopyGaps? {
        guard let e = extractJob, e.state == .finished, isOfNow(e.key), isFollowed(j) || isAlike(e, j) else { return nil }
        return rests.first { $0.copy == j.id && $0.readOut == e.id }?.lacks
    }

    /// What of it is not in the read-out either.
    func stillLacks(_ j: CopyJob) -> CopyGaps { (isReadOutGood ? rest(j) : nil) ?? lacks(j) }

    /// All that the Mac could not read for this copy, or did not show, was read from the disk itself: what is left to say about the copy then.  (Whether that
    /// is all right is said where the read-out is told of.)
    func readInstead(_ j: CopyJob) -> CopyGaps? {
        guard unread(j) > 0, fits(j) != .no, let g = rest(j), g.items + trashLeft(j, g) == 0 else { return nil }
        return g
    }

    /// Files in the disk's Trash that were to be copied, but macOS did not let the copier look into it, or only into the person's own part.
    private func trashLeft(_ j: CopyJob, _ g: CopyGaps) -> Int {
        guard j.trash, g.trashHidden, let r = report else { return 0 }
        return max(r.trashFiles - r.skipForCopy.filter { $0.hasPrefix(".Trashes/") }.count - g.trashFiles, 0)
    }

    func trashLeft(_ j: CopyJob) -> Int { trashLeft(j, lacks(j)) }
    /// And when what was read out is counted in.
    func trashStill(_ j: CopyJob) -> Int { trashLeft(j, stillLacks(j)) }

    /// The number of things that the Mac could not read, or did not show: the disk may give them when it is read directly.
    func unread(_ j: CopyJob) -> Int { let g = lacks(j); return g.items + trashLeft(j, g) }
    /// And of those that are not in the read-out either.
    func stillUnread(_ j: CopyJob) -> Int { let g = stillLacks(j); return g.items + trashLeft(j, g) }

    enum Fit { case yes, no, unknown }

    /// Is the copy one of the disk as the last check found it?  (Unknown: it was copied before there was a check that saw everything.)
    func fits(_ j: CopyJob) -> Fit {
        guard j.isFinished, let r = report else { return .yes }
        if isOfNow(j.key) {
            // (copied before there was any check; and this one, made after that, was disturbed)
            return j.key == nil && r.changedMeanwhile && r.isWhole && lookedAt.map { j.ended < $0 } == true ? .unknown : .yes
        }
        return j.key != nil ? .no : isFollowed(j) && isReadOutGood ? .yes : .unknown
    }

    /// The disk was copied before such a check, which has found things now that the Mac may not have shown.
    private func isUnchecked(_ j: CopyJob) -> Bool { fits(j) == .unknown && !report!.doubtful.isEmpty }

    enum ReadOut { case notNeeded, needed, done }

    private func readOut(_ j: CopyJob?) -> ReadOut {
        let c = j.flatMap { $0.isFinished ? $0 : nil }
        // (the copy can also rest on one that was made already)
        let rests = c.map { isFollowed($0) && isReadOutGood && (!lacks($0).partly.isEmpty || report?.key != nil && $0.key == nil) } ?? false
        guard hiddenFiles > 0 || rests || c.map({ unread($0) > 0 || isUnchecked($0) }) ?? false else { return .notNeeded }
        return extractJob?.isComplete == true && covers(c) ? .done : .needed
    }

    /// The finished read-out was about everything there is to read out: what is not all right in it is in its list.
    private func covers(_ c: CopyJob?) -> Bool {
        guard let e = extractJob, e.state == .finished, e.stats.hidden >= hiddenFiles, isOfNow(e.key) else { return false }
        // (a file with a hole in it in the copy: the disk may give all of it when it is read directly.  The first part of the two cannot have known of it)
        guard let c, unread(c) > 0 || isUnchecked(c) || !lacks(c).partly.isEmpty else { return true }
        return isWeighed(c) && (isFollowed(c) || !isUnchecked(c) && rest(c).map { $0.items + trashLeft(c, $0) == 0 && $0.partly.isEmpty } == true)
    }

    /// What is not on the disk any more, and not as it should be in the copy, and the person has not said that it was deleted on purpose.
    func askedFor(_ j: CopyJob) -> (gone: Names, halves: Names) {
        let g = lacks(j)
        return (isDeleted(g.gone) ? Names() : g.gone, isDeleted(g.halves) ? Names() : g.halves)
    }
    func asks(_ j: CopyJob) -> Int { let a = askedFor(j); return a.gone.count + a.halves.count }

    /// Copies that are not what was read off the disk, or that nobody checked.  (What cannot be copied once more counts as not copied.)
    private func badCopies(_ j: CopyJob) -> Int { max(j.verify.problems - lacks(j).notAgain, 0) }

    /// Files are not where the list says, or not as it says.
    func missingPoints(_ c: Tally?, _ what: String) -> [OpenPoint] {
        guard let l = c?.list else { return [] }
        let isCopy = what == "copy", n = isCopy ? 2 : 3, verb = isCopy ? "拷" : "读"
        var p: [OpenPoint] = []
        if !l.missing.isEmpty {
            p.append(OpenPoint(id: what + "Missing:" + l.missing.mark, icon: "questionmark.folder.fill",
                               text: "\(isCopy ? "拷贝里" : "读出来的")少了 \(l.missing.count) 个文件\(l.missing.tail)", step: n, advice: "是你自己挪走的，点“看过了”；不是，就再\(verb)一次"))
        }
        if !l.changed.isEmpty {
            p.append(OpenPoint(id: what + "Changed:" + l.changed.mark, icon: "pencil.line",
                               text: "\(isCopy ? "拷贝里" : "读出来的")有 \(l.changed.count) 个文件和\(isCopy ? "拷" : "读出")的时候不一样了\(l.changed.tail)", step: n,
                               advice: "是你自己改的，点“看过了”；不是，先把它挪走，再\(verb)一次"))
        }
        return p.filter { !isSettled($0.id) }
    }
    /// Some are not there, and which ones is being found out.
    func isShort(_ found: Whereabouts?, _ c: Tally?) -> Bool { if case .partly? = found { return c == nil }; return false }

    /// The copy is complete, if need be together with what was read out, all of it is right and in its place, and it is of the disk as it is now.
    /// (A copy that is not what was read looks fine from outside: it is made again, though the read-out has that file too.)
    private func isDone(_ j: CopyJob) -> Bool {
        guard j.isFinished, !j.isLost, j.lacks?.unreadable == nil, badCopies(j) == 0, asks(j) == 0, fits(j) == .yes else { return false }
        if isShort(j.found, j.counted) || !missingPoints(j.counted, "copy").isEmpty { return false }
        if !lacks(j).partly.isEmpty && !(readOut(j) == .done && stillLacks(j).partly.isEmpty) { return false }
        return unread(j) == 0 || readOut(j) == .done
    }
}

// MARK: - where the four steps stand

/// Worked out from the check, the copies and the read-out; nothing here is a guess in the disk's favour.
extension VolumeState {
    /// The copy that the steps rest on: the one on the page, or one in another place as long as that has more to show.
    var basis: CopyJob? {
        let all = copies
        if all.count < 2 { return copyJob }
        func isAway(_ j: CopyJob) -> Bool { if case .away? = j.found { return true }; return false }
        let done = all.filter(isDone)
        if let j = done.first(where: { !isAway($0) }) { return j }
        // (the complete one is on a disk that is away, for good perhaps: then the last one counts, if that is there)
        if let c = copyJob, c.isFinished, !c.isLost, !isAway(c) { return c }
        return done.first ?? (copyJob?.isFinished == true ? copyJob : all.first { $0.isFinished && !$0.isLost && fits($0) != .no } ?? copyJob)
    }

    /// A complete copy on a disk that is not there just now, when the steps rest on another one.
    var wholeAway: CopyJob? { copies.count < 2 || copyDone ? nil : copies.first { $0 !== basis && isDone($0) } }

    /// The copy that the page is about: the one that was begun last.  But if that did not get to its end, or has gaps that an earlier one has not, and
    /// something was read out after it, then the one that this goes with.
    var onPage: CopyJob? {
        guard let c = copyJob, let b = basis, b !== c, b.isFinished, let e = extractJob?.endedAt, let d = c.endedAt, e > d else { return copyJob }
        return b
    }

    /// It went through the whole disk, and what it copied was checked.
    var copyEnded: Bool { basis?.isFinished == true }

    /// Files that the Mac cannot see.
    var hiddenFiles: Int { report?.totals.hiddenFiles ?? 0 }

    /// What the copy lacks: things that the Mac could not read, or did not show.
    var lacking: Int { basis.map(unread) ?? 0 }

    /// Of folders that the Mac did not open, so many are lacking only for files that it cannot see: the check has found those, and they are counted.
    func alsoCounted(_ g: CopyGaps) -> Int { hiddenFiles > 0 ? g.folders.first.filter(foldersWithHidden.contains).count : 0 }

    /// What is lacking for a folder that the Mac did not open is that one thing, as far as the copy knows.  With what the check has found: none, if it is
    /// counted already; and if there was no check yet when the copy was made, all the files in it that the Mac may not show.
    private func inClosed(_ g: CopyGaps, _ j: CopyJob) -> Int {
        j.report != nil ? -alsoCounted(g) : g.folders.first.reduce(0) { n, f in n - 1 + (doubtfulIn[f] ?? (hiddenFiles > 0 && foldersWithHidden.contains(f) ? 0 : 1)) }
    }

    /// What it lacks besides the files that the Mac cannot see: if it knew of those from the check, they are among what it lacks too.
    var lackingElse: Int {
        guard copyEnded, let j = basis else { return lacking }
        return max(lacking - (j.copy.notShown >= hiddenFiles ? hiddenFiles : 0) + inClosed(lacks(j), j), 0)
    }

    /// Files of which parts could not be read, not even in small pieces.
    var damaged: Int { basis.map { lacks($0).partly.count } ?? 0 }

    var badCopies: Int { copyEnded ? badCopies(basis!) : 0 }

    var copyFits: Fit { basis.map(fits) ?? .yes }
    var copiedUnchecked: Bool { basis.map(isUnchecked) ?? false }

    /// What the running copy waits for.  (That the disk is there under another name, the app can know before the copier does.)
    var copyWaits: CopyJob.Wait? {
        guard let j = copyJob, j.isActive, let w = j.wait else { return nil }
        return w != .answer && isHere && volume.mountPoint != j.source.mountPoint ? .otherName : w
    }

    /// Step 3: for what the Mac cannot see, and for what the copy lacks.
    var readOut: ReadOut { readOut(basis) }
    var readOutCovers: Bool { covers(basis.flatMap { $0.isFinished ? $0 : nil }) }

    /// Folders that the Mac did not open when the disk was checked, and all the files in them were read out before the copy was begun: how many.
    var closedAndRead: Int {
        guard hiddenFiles > 0, covers(nil), extractJob?.isComplete == true, let r = report else { return 0 }
        return r.highDirectories.filter { $0.macListing == .unreadable && foldersWithHidden.contains($0.path) }.count
    }

    /// The disk that has to be plugged in before anything can be read out: the list of what the copy has is on it.
    var readOutNeeds: String? { if copyEnded, case .away(let n)? = basis!.found { return n }; return nil }

    var copyDone: Bool { basis.map(isDone) ?? false }

    /// What is still open about the copy is for the read-out to settle.
    private var readOutComesNext: Bool {
        guard let j = basis, j.isFinished, !j.isLost else { return false }
        return readOut == .needed && badCopies + asks(j) == 0 && copyFits != .no && !isShort(j.found, j.counted) && missingPoints(j.counted, "copy").isEmpty
    }

    /// The read-out is needed, and its files are not there any more, or not all of them.
    var readOutGone: Bool {
        guard readOut == .done, let e = extractJob else { return false }
        return e.isLost || isShort(e.found, e.counted) || !missingPoints(e.counted, "read").isEmpty
    }

    /// How far it is to bring everything off the disk, whatever else is done with it just now (a check, say): there is still something to copy, or
    /// something to read out, or neither.
    enum Saving { case copy, read, nothing }
    var saving: Saving { !copyDone && !readOutComesNext ? .copy : readOut == .needed || readOutGone ? .read : .nothing }

    /// How many things are only on the disk, as far as anybody knows: neither in the copy nor among what was read out.  Files that the Mac cannot see,
    /// and others.
    var hiddenLeft: Int { max(hiddenFiles - (isReadOutGood ? extractJob!.stats.hidden : 0), 0) }
    var othersLeft: Int { hiddenLeft > 0 ? lackingElse : basis.map { max(stillUnread($0) + inClosed(stillLacks($0), $0), 0) } ?? 0 }
    var onlyThere: Int { hiddenLeft + othersLeft }

    /// A finished copy has all that the disk holds now, just as it is there.
    var isAllCopied: Bool { basis.map { $0.isFinished && $0.verify.problems == 0 && fits($0) == .yes && lacks($0) == CopyGaps() } ?? false }

    /// Nothing that is known of would be lost with the disk, as far as the last check, the copy and the read-out can tell.
    var allSaved: Bool { report?.isWhole == true && copyDone && readOut != .needed && openPoints.isEmpty }

    // MARK: the last look

    /// The check on the page began after all the work had ended.
    var isCheckedLast: Bool { lookedAt.map { max(basis?.ended ?? 0, extractJob?.ended ?? 0) < $0 } ?? false }

    /// The disk can be formatted: everything is saved, the last check was made after that, every file of the copies was there then, and nothing
    /// was written to the disk since.
    var isSafe: Bool {
        guard allSaved, isCheckedLast, isCounted, touched == nil, !isStale, isHere, !isBusy, report?.key != nil, let f = report?.freeBytes else { return false }
        return f == freeNow
    }

    /// The last look is being made, or what came of it is just being compared.
    var isLooking: Bool {
        if check.isActive { return isLastLook }
        guard allSaved, isCheckedLast, isHere, touched == nil, !isStale, silent == nil, countTrouble == nil, let r = report, r.key != nil else { return false }
        return freeNow == nil || freeNow == r.freeBytes && !isCounted
    }

    enum LookNote: Equatable { case failed(String), stopped, fresh, disturbed(byMac: Bool), changed, old, silent(String) }

    /// Why the last look has to be made again.
    var lookNote: LookNote? {
        if isLastLook, case .failed(let m) = check.state { return .failed(m) }
        if isLastLook, check.state == .stopped { return .stopped }
        if let n = silent { return .silent(n) }
        guard isCheckedLast, let r = report else { return nil }
        switch touched {
        case .justBefore?: return .fresh
        case .inCheck?: return .disturbed(byMac: false)
        case .after?: return .changed
        case nil: break
        }
        if r.changedMeanwhile { return .disturbed(byMac: true) }
        if freeNow != nil && freeNow != r.freeBytes { return .changed }
        return isStale ? .old : countTrouble
    }

    // MARK: what is open

    /// What speaks against formatting the disk; empty: only the last look is left.
    var openPoints: [OpenPoint] {
        var p: [OpenPoint] = []
        func add(_ id: String, _ icon: String, _ text: String, step: Int? = nil, advice: String? = nil) {
            if advice == nil || !isSettled(id) { p.append(OpenPoint(id: id, icon: icon, text: text, step: step, advice: advice)) }
        }
        if let r = report {
            if r.unreadFolders > 0 { add("unread", "questionmark.folder.fill", "体检没做完整：\(r.unreadFolders) 个文件夹没读到", step: 1) }
            if !r.incomplete.isEmpty { add("incomplete", "circle.dashed", "体检没做完整：盘的一部分没看到", step: 1) }
        } else {
            add("unchecked", "stethoscope", outdated ?? "还没体检：不知道有没有 Mac 看不到的文件", step: 1)
        }
        if let j = basis, j.isFinished { p += copyPoints(j) } else {
            add("uncopied", "doc.on.doc", copyJob != nil ? "还没拷完" : aside != nil ? "以前的拷贝记录读不出来了：接着拷一次，对一遍" : forgotten ?? "还没拷贝", step: 2)
        }
        if let c = copyJob, c.isActive, basis !== c { add("copying", "doc.on.doc", "正在拷另一份：等它做完", step: 2) }
        p += readOutPoints
        if let r = report, r.unclaimedBytes > 0 {
            add("unclaimed:\(r.unclaimedBytes)", "questionmark.square.dashed", "\(sized(r.unclaimedBytes)) 的内容找不到属于哪个文件",
                advice: "看看拷贝里少不少东西：少了，先别格式化，找做数据恢复的人；不少，点“看过了”")
        }
        // what would be erased with it, or instead of it
        if !beside.isEmpty {
            add("beside:" + beside.map { $0.id }.sorted().joined(separator: ","), "externaldrive.fill.badge.plus",
                "同一块硬盘上还有" + beside.map { "“\($0.name)”" }.joined(separator: "、") + "：也会被清空",
                advice: "里面的东西不要了，或者另外拷好了，点“看过了”")
        }
        for d in alike {
            if d.uuid != nil && d.uuid == basis?.target.uuid {
                add("alike:" + d.id, "externaldrive.badge.questionmark", "放拷贝的盘也叫“\(nameOnDisk)”：格式化时别选错", advice: "分得清哪一块是哪一块，点“看过了”")
            } else {
                add("alike:" + d.id, "externaldrive.badge.questionmark", "先拔下另一块也叫“\(nameOnDisk)”的盘：不然分不清格式化的是哪一块", advice: "分得清，就点“看过了”")
            }
        }
        return p
    }

    /// What the copy, and what was read out, leave to the person: to look at something, and say that it is all right.
    var toSettle: [OpenPoint] { ((basis.map { $0.isFinished ? copyPoints($0) : [] } ?? []) + readOutPoints).filter { $0.advice != nil } }

    private func copyPoints(_ j: CopyJob) -> [OpenPoint] {
        var p: [OpenPoint] = []
        func add(_ id: String, _ icon: String, _ text: String, step: Int? = nil, advice: String? = nil) {
            if advice == nil || !isSettled(id) { p.append(OpenPoint(id: id, icon: icon, text: text, step: step, advice: advice)) }
        }
        let own = lacks(j), g = stillLacks(j), a = askedFor(j), isRead = readOut == .done
        switch j.found {
        case .gone?: add("copyGone", "questionmark.folder.fill", "拷贝不在原来的地方了", step: 2)
        case .away(let n)?: add("copyAway", "externaldrive.badge.xmark", "放拷贝的盘“\(n)”没接上：接上它")
        case .erased(let n)?: add("copyErased", "externaldrive.badge.questionmark", "现在接着的“\(n)”是另一块盘，或者被抹掉过：拷贝不在上面", step: 2)
        case .others?: add("copyOthers", "externaldrive.badge.questionmark", "原来放拷贝的地方，现在是另一块盘的拷贝", step: 2)
        case .noList?: add("copyNoList", "list.bullet.rectangle", "拷贝记录不见了：放回原处，或者再拷一次（会全部重拷）", step: 2)
        case .redone?: add("copyRedone", "arrow.triangle.2.circlepath", "这里的拷贝后来又动过：再拷一次，对一遍", step: 2)
        case .there?, .partly?, nil: break
        }
        if isShort(j.found, j.counted) { add("copyShort", "questionmark.folder.fill", "拷贝里少了文件：正在看是哪些…", step: 2) }
        p += missingPoints(j.counted, "copy")
        if j.lacks?.unreadable != nil { add("copyUnread", "list.bullet.rectangle", "拷贝的问题清单读不出来：再拷一次，对一遍", step: 2) }
        if badCopies > 0 { add("badCopies", "xmark.octagon.fill", "\(badCopies) 个拷贝核对不对", step: 2) }
        if !(isRead ? g.partly : own.partly).isEmpty { add("damaged", "exclamationmark.triangle.fill", "\(own.partly.count) 个文件没读全", step: 2) }
        if !a.gone.isEmpty { add("goneUncopied", "questionmark.square.dashed", "\(a.gone.count) 个以前没拷到，现在盘上没有了\(a.gone.tail)", step: 2) }
        if !a.halves.isEmpty { add("goneHalf", "questionmark.square.dashed", "\(a.halves.count) 个以前没拷全，现在盘上没有了\(a.halves.tail)", step: 2) }
        if !own.both.isEmpty {
            add("goneBoth:" + own.both.mark, "questionmark.square.dashed", "\(own.both.count) 个以前拷过的，现在盘上和拷贝里都没有了\(own.both.tail)", step: 2,
                advice: "是你删的，点“看过了”；不是，先别格式化，找找别的备份")
        }
        let wrong = wrongInCopy
        if !wrong.isEmpty {
            add("wrong:" + wrong.mark, "doc.badge.gearshape", "拷贝里有 \(wrong.count) 个文件，内容多半是别的文件的\(wrong.tail)", step: 2,
                advice: "盘上已经没有它们原来的内容了：打开看看拷贝里的对不对，再点“看过了”")
        }
        if !own.marks.isEmpty {
            add("marks:" + own.marks.mark, "tag", "\(own.marks.count) 个文件拷到了，但标签、注释没读出来\(own.marks.tail)", step: 2, advice: "没关系的话，点“看过了”")
        }
        if fits(j) == .no { add("changed", "arrow.triangle.2.circlepath", "拷贝之后，盘上又变过", step: 2) }
        if fits(j) == .unknown && readOut != .needed { add("unknown", "clock.arrow.circlepath", "体检比拷贝晚：不知道中间盘上变没变过", step: 2) }
        // nothing else can be tried for what the disk has not given directly either
        guard isRead else { return p }
        let help = "先别格式化，找做数据恢复的人"
        if !g.folders.isEmpty {
            let name = g.folders.first.first.map { $0 == "." ? "整块盘" : "“\($0)”" } ?? ""
            add("lostFolders:" + g.folders.mark, "questionmark.folder.fill",
                (g.folders.count == 1 ? name : "\(name) 等 \(g.folders.count) 个文件夹") + "打不开，直接读盘也没找到里面的东西",
                advice: "里面本来就是空的，点“看过了”；有东西，\(help)")
        }
        if g.lacking.count + g.more > 0 {
            add("lostFiles:\(g.more)." + g.lacking.mark, "doc.badge.ellipsis", "\(g.lacking.count + g.more) 个没拷到，直接读盘也没找到\(g.lacking.tail)", advice: "不要了，点“看过了”；要，\(help)")
        }
        let t = trashLeft(j, g)
        if t > 0 { add("lostTrash:\(t)", "trash", "废纸篓里的 \(t) 个文件没拷到，直接读盘也没找到", advice: "不要了，点“看过了”；要，\(help)") }
        return p
    }

    /// What is open about what has to be read from the disk itself.
    var readOutPoints: [OpenPoint] {
        var p: [OpenPoint] = []
        func add(_ id: String, _ icon: String, _ text: String, step: Int? = 3, advice: String? = nil) {
            if advice == nil || !isSettled(id) { p.append(OpenPoint(id: id, icon: icon, text: text, step: step, advice: advice)) }
        }
        // (its own list says what it did not bring)
        func problems(_ e: ExtractJob) {
            let x = e.stats
            if x.foldersUnread > 0 { add("foldersUnread", "questionmark.folder.fill", "\(x.foldersUnread) 个文件夹直接读也读不到") }
            if x.failed > 0 { add("failed", "eye.slash.fill", "\(x.failed) 个文件直接读也没读出来") }
            if e.verify.problems > 0 { add("badReadOut", "xmark.octagon.fill", "\(e.verify.problems) 个读出来的核对不对") }
            if x.damaged > 0 { add("readDamaged", "exclamationmark.triangle.fill", "\(x.damaged) 个读出来了，但不完整") }
            if p.isEmpty { add("readUnchecked", "checkmark.seal", e.verifyCode == nil ? "读出来的还没核对完" : "读出时有问题：看问题清单") }
        }
        if let e = extractJob, e.isActive { add("reading", "eye.slash.fill", "正在读出：等它做完") } else if let e = extractJob, readOut == .needed, readOutCovers {
            problems(e)
        } else if readOut == .needed {
            if let e = extractJob, e.isComplete {
                if isReadOutGood { p += placePoints(e) }
                p += readAgain.map { [$0] } ?? []
                if isWeighing { add("weighing", "list.bullet.rectangle", "正在对两边的清单…") }
            } else {
                if let e = extractJob, hiddenFiles > 0, isOfNow(e.key), e.stats.files > 0 {
                    if e.state == .finished && e.stats.hidden >= hiddenFiles { problems(e) } else { add("hidden", "eye.slash.fill", "Mac 看不到的 \(hiddenFiles) 个，还没全读出来") }
                } else if hiddenFiles > 0 { add("hidden", "eye.slash.fill", "\(hiddenFiles) 个 Mac 看不到的文件没读出") }
                if lackingElse > 0 { add("lacking", "doc.badge.ellipsis", (lackingElse < lacking ? "另外 " : "") + "\(lackingElse) 项没拷到") }
                if copiedUnchecked { add("copiedUnchecked", "stethoscope", "拷贝在体检之前做的：可能有漏的") }
            }
        } else if let e = extractJob, readOut == .done {
            p += placePoints(e)
            if isShort(e.found, e.counted) { add("readShort", "questionmark.folder.fill", "读出的文件里少了：正在看是哪些…") }
            p += missingPoints(e.counted, "read")
            if e.toLookAt > 0 { add("look:\(e.toLookAt)", "eye", "读出来了，其中 \(e.toLookAt) 个要你打开看看", advice: "打开清单里的文件：能正常看，就点“看过了”") }
        }
        return p
    }

    /// What was read out is not where it was.
    private func placePoints(_ e: ExtractJob) -> [OpenPoint] {
        switch e.stats.files > 0 ? e.found : nil {
        case .gone?: return [OpenPoint(id: "readGone", icon: "questionmark.folder.fill", text: "读出的文件不在原来的地方了", step: 3)]
        case .away(let n)?: return [OpenPoint(id: "readAway", icon: "externaldrive.badge.xmark", text: "放读出文件的盘“\(n)”没接上：接上它")]
        case .erased(let n)?:
            return [OpenPoint(id: "readErased", icon: "externaldrive.badge.questionmark", text: "现在接着的“\(n)”是另一块盘，或者被抹掉过：读出的文件不在上面", step: 3)]
        case .others?: return [OpenPoint(id: "readOthers", icon: "externaldrive.badge.questionmark", text: "原来放读出文件的地方，现在是另一块盘的", step: 3)]
        case .noList?: return [OpenPoint(id: "readNoList", icon: "list.bullet.rectangle", text: "读出文件的记录不见了：放回原处，或者再读一次", step: 3)]
        case .redone?: return [OpenPoint(id: "readRedone", icon: "arrow.triangle.2.circlepath", text: "这里读出的文件后来又动过：再读一次，对一遍", step: 3)]
        case .there?, .partly?, nil: return []
        }
    }

    /// Why all of it has to be read once more, though it is complete and checked.
    var readAgain: OpenPoint? {
        guard readOut == .needed, let e = extractJob, e.isComplete else { return nil }
        if !isReadOutGood { return OpenPoint(id: "readBefore", icon: "clock.arrow.circlepath", text: "读出来的是盘以前的样子：要再读一次", step: 3) }
        // (the disk is the same: the copy was made later, or its list was not there.  With one of the two disks away, nobody can say yet)
        if readOutNeeds != nil || isWeighing || !placePoints(e).isEmpty { return nil }
        return OpenPoint(id: "readEarly", icon: "arrow.triangle.2.circlepath", text: "拷贝里缺的，还没直接从盘上找过：再读一次（读过的跳过）", step: 3)
    }

    /// Files in the copy whose places on the disk had been given to others before they were copied, as far as a check can tell.
    var wrongInCopy: Names {
        guard let j = basis, j.isFinished else { return Names() }
        return j.counted.map { $0.list.lost } ?? lacks(j).wrong
    }

    /// Something is open that another try may not settle: the disk does not give it.
    var mayNeedHelp: Bool { openPoints.contains { ["unread", "incomplete", "damaged", "foldersUnread", "failed", "readDamaged"].contains($0.id) } }

    /// Why the page does not know of an earlier copy, should there be one.
    var forgotten: String? { double.map { "以前拷过？先拔下和它编号一样的“\($0)”：这里才认得出" } }

    // MARK: what was lost

    /// What the copy does not have as it was on the disk, and cannot have any more, or does not have with the person's knowledge.  It is nothing to
    /// wait for, but the copy looks complete.
    var lost: [Lost] {
        guard let r = report else { return [] }
        let j = basis.flatMap { $0.isFinished ? $0 : nil }, own = j.map(lacks) ?? CopyGaps(), g = j.map(stillLacks) ?? CopyGaps(), wrong = wrongInCopy
        func add(_ n: Names, _ kind: String, _ text: (Int) -> String) { if !n.isEmpty { out.append(Lost(text: text(n.count), kind: kind, names: n)) } }
        var out: [Lost] = []
        add(Names(r.brokenFiles.sorted()), "lost_part") { "\($0) 个文件在盘上就坏了一段：拷贝里也一样" }
        add(Names(r.mixedFiles.sorted()), "lost_maybe") { "\($0) 个文件在盘上可能就坏了一段：拷贝里也一样" }
        let there = Set(wrong.first)
        add(Names(r.skipForCopy.filter { !there.contains($0) }), "lost_all") { "\($0) 个文件在盘上就没了内容：没法拷" }
        add(wrong, "lost_other") { "\($0) 个文件在盘上就没了内容：拷贝里的那份多半是别的文件的" }
        if readOut == .done && g.partly.isEmpty { add(own.partly, "lost_hole") { "\($0) 个在拷贝里不完整：完整的在读出来的文件夹里" } }
        // (what is open is said above; here is only what the person has settled)
        var unread = g.folders
        g.lacking.first.forEach { unread.add($0) }
        if readOut == .done { add(unread, "lost_unread") { _ in "\(g.items) 项没拷到，直接读盘也没找到" } }
        var mine = own.theirs
        if let c = j?.counted?.list {
            let known = Set(mine.first)
            c.changed.first.filter { !known.contains($0) }.forEach { mine.add($0) }
            add(c.missing, "lost_missing") { "\($0) 个在拷贝里没有了：你看过了" }
        }
        add(mine, "lost_theirs") { "\($0) 个在拷贝里改过：盘上原来的那份没有拷贝" }
        if readOut == .done, let c = extractJob?.counted?.list {
            add(c.missing, "lost_readMissing") { "\($0) 个读出来的没有了：你看过了" }
            add(c.changed, "lost_readTheirs") { "\($0) 个读出来的改过：盘上原来的那份没有拷贝" }
        }
        return out
    }
    var lostBefore: [String] { lost.map { $0.text } }

    // MARK: the way through the steps

    /// The step to do now (1–4): the running one, or else the first with something to do.  A check that could not see all of the disk
    /// does not hold up the copy; it is made again after that.
    var currentStep: Int {
        if check.isActive { return isLastLook ? 4 : 1 }
        if copyJob?.isActive == true { return 2 }
        if extractJob?.isActive == true { return 3 }
        guard let r = report else { return 1 }
        switch saving {
        case .copy: return 2
        case .read: return 3
        case .nothing: return r.isWhole ? 4 : 1
        }
    }

    /// Where one of the four steps stands.
    enum RouteMark { case todo, current, done, skipped }

    /// Which steps are done, and which is the one to do now.
    var route: [RouteMark] {
        let now = currentStep - 1
        var m: [RouteMark] = [report == nil ? .todo : .done, copyDone ? .done : .todo,
                                  readOut == .done ? .done : readOut == .notNeeded && report?.isWhole == true ? .skipped : .todo, .todo]
        m[now] = .current
        return m
    }

    /// The step on screen: the one the person went to or started something in, else the step to do now.
    var shown: Int { min(max(step ?? currentStep, 1), 4) }

    /// Which step to offer when step n has come to its end (if – else); nil: there is something left to do in step n.
    func next(after n: Int) -> Int? {
        let last = report.map { $0.isWhole ? 4 : 1 } ?? 1
        switch n {
        case 1: return report != nil && currentStep > 1 ? currentStep : nil
        case 2:
            guard copyEnded, copyJob?.isActive != true, !basis!.isLost else { return nil }
            if report == nil { return 1 }
            if copyDone { return readOut == .needed || readOutGone ? 3 : last }
            return readOutComesNext ? 3 : nil
        default:
            if currentStep == 2 { return 2 }
            return readOut == .needed || readOutGone ? nil : copyDone ? last : report == nil ? 1 : 2
        }
    }
}
