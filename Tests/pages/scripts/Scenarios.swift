import SwiftUI
import AppKit
import ExFATCore

/// A disk's way through the steps, and what can be wrong with it.
@MainActor func scenario() {
    switch what {
    case "healthy":
        plug("BASE", "base")
        let s = state("BASE")
        expect("no report yet", s.report == nil)
        same("opens on step", s.shown, 1)
        expect("warned not to write to it", Seen.warns(s))
        page("before the check", s)
        check(s)
        page("checked", s)
        same("check", s.check.state, .finished)
        same("the report is about this disk", s.report?.volumeUUID, uuidA)
        same("next after the check", s.next(after: 1), 2)
        notSafe(s, "还没拷贝")
        Seen.pictureOfSheet(s, folder(R + "/target").path, "sheet_first.png")
        copy(s)
        page("copied", s)
        same("copy", s.copyJob!.state, .finished(0))
        same("nothing in its list", list(s.copyJob!.logDir, "copy"), [])
        same("steps", s.route, [.done, .done, .skipped, .current])
        same("next after the copy", s.next(after: 2), 4)
        expect("still warned not to write to it", Seen.warns(s))
        safe(s)
        expect("still warned, as long as it is not formatted", Seen.warns(s))
        page("looked again", s)
        allThere("base")
        let p = Seen.sheet(s).place
        expect("the same folder again: goes on with it", p.goesOn && p.files == R + "/target/BASE", "\(p)")
        expect("and knows how much is there", p.doneBytes > 4_000_000, "\(p.doneBytes)")
        expect("a finished copy can be run again", Seen.copyButtons(s).contains("再拷一次（拷过的跳过）"), "\(Seen.copyButtons(s))")

    case "grown", "maconly", "threesome":
        // folders the Mac refuses with EINVAL, as on the first rescue's disk
        let n = what.uppercased(), m = mountPoint(n)
        faults("refuse 22 \(m)/Wedding", "refuse 22 \(m)/Untitled", "refuse 22 \(m)/FromWindows")
        plug(n, what)
        let s = state(n)
        check(s)
        copy(s)
        page("\(what) after the copy", s)
        same("copy", s.copyJob!.state, .finished(1))
        expect("it lacks something", s.lacking > 0)
        expect("the title says so", Seen.copyHead(s).contains("没拷到"), Seen.copyHead(s))
        same("next after the copy", s.next(after: 2), 3)
        notSafe(s, "没拷到")
        expect("no last look while something is open", !Seen.asksToLook(s))
        readOut(s)
        page("\(what) after the read-out", s)
        expect("the read-out is complete", s.extractJob!.allGood)
        same("steps", s.route, [.done, .done, .done, .current])
        same("next after the read-out", s.next(after: 3), 4)
        safe(s)
        allThere(what)

    case "swap":
        // the app stays open; disk A is done and ejected; disk B, same name, is plugged in; then A again
        plug("LaBox", "labox_A", uuid: uuidA)
        let sa = state("LaBox")
        AppModel.shared.selection = Seen.item(sa)
        check(sa)
        copy(sa)
        page("disk A finished", sa)
        safe(sa)
        unplug("LaBox")
        expect("A is still in the list", AppModel.shared.volumes.contains { $0.uuid == uuidA })
        same("the list says", sa.status, "没接上")
        page("disk A not plugged in", sa)
        expect("what came of its copy is on its page", Seen.find("LaBox")?.copyJob?.state == .finished(0))
        expect("not called safe while nobody can look at it", !Seen.green(sa))
        plug("LaBox", "labox_B", uuid: uuidB, used: 209_715_200)
        let sb = state("LaBox")
        page("disk B just plugged in", sb)
        expect("B has a page of its own", sa !== sb && Seen.isHere(sb) && sb.volume.uuid == uuidB)
        expect("nothing of A on it", sb.report == nil && sb.copyJob == nil && sb.extractJob == nil)
        same("B starts at", sb.currentStep, 1)
        expect("the page that was open does not turn into B's", AppModel.shared.selection != Seen.item(sb))
        unplug("LaBox")
        plug("LaBox", "labox_A", uuid: uuidA)
        let again = state("LaBox")
        page("disk A is back", again)
        expect("its copy is on its page again", again.volume.uuid == uuidA && again.copyJob?.state == .finished(0))
        safe(again)

    case "sametarget":
        for (k, u) in [("A", uuidA), ("B", uuidB)] {
            if k == "B" { faults("refuse 22 \(mountPoint("LaBox"))/FromWindows") }
            plug("LaBox", "labox_\(k)", uuid: u)
            let s = state("LaBox")
            check(s)
            let p = Seen.sheet(s).place
            same("disk \(k) goes to", (p.files as NSString).lastPathComponent, k == "A" ? "LaBox" : "LaBox 2")
            expect("not said to go on with a copy", !p.goesOn)
            copy(s)
            if s.readOut == .needed { readOut(s) }
            page("disk \(k) copied", s)
            safe(s)
            unplug("LaBox")
        }
        allThere("labox_A")
        allThere("labox_B")
        // and A again: its own folder, not B's
        plug("LaBox", "labox_A", uuid: uuidA)
        let p = Seen.sheet(state("LaBox")).place
        expect("A again goes on in its own folder", p.goesOn && p.files.hasSuffix("/LaBox"), "\(p)")

    case "relaunch":
        // phases: check_A, B (another disk of that name), A (the same disk, nothing written), A_used (written to since)
        if phase == "B" {
            plug("LaBox", "labox_B", uuid: uuidB)
            let s = state("LaBox")
            page("disk B after a new start", s)
            expect("A's report is not taken for B's", s.report == nil && s.outdated == nil)
            unplug("LaBox")
        } else {
            plug("LaBox", "labox_A", uuid: uuidA, used: phase == "A_used" ? 104_857_600 + cluster : 104_857_600)
            let s = state("LaBox")
            switch phase {
            case "check_A": check(s); expect("checked", s.report != nil)
            case "A":
                page("disk A after a new start", s)
                expect("its report is there", s.report != nil && s.outdated == nil)
                same("goes on with step", s.currentStep, 2)
            default:
                page("disk A was written to", s)
                expect("the old report does not count", s.report == nil && s.outdated != nil)
                same("starts again with step", s.currentStep, 1)
            }
            unplug("LaBox")
        }

    case "prefix":
        plug("RAID", "raid", uuid: uuidA)
        plug("RAID_2", "raid_2", uuid: uuidB)
        if phase == "check" {
            check(state("RAID_2"))
            expect("RAID_2 is checked", state("RAID_2").report != nil)
        } else {
            expect("RAID_2 has its report", state("RAID_2").report?.volumeUUID == uuidB)
            expect("RAID has none", state("RAID").report == nil)
        }

    case "dropfolders":
        // during the check the clusters of three folders cannot be read
        let off = offsets("drop")
        let refuse = (0 ..< 3).map { "refuse 22 \(mountPoint("DROP"))/Win\($0)" }.joined(separator: "\n")
        faults(refuse, off.map { "raw 5 \($0) 262144" }.joined(separator: "\n"))
        plug("DROP", "drop")
        let s = state("DROP")
        check(s)
        same("folders not read", s.report?.unreadFolders, 3)
        expect("a tile says so", s.report!.findings.main.contains { $0.title.contains("没读到") })
        expect("the verdict is not 'fine'", s.report!.verdict.level != .safe && s.report!.verdict.level != .atRisk, "\(s.report!.verdict)")
        copy(s)
        page("after check and copy", s)
        notSafe(s, "体检没做完整")
        // the read-out now finds them, but the check still has to be made again
        faults(refuse)
        Seen.pictureOfReadSheet(s, R + "/target", "sheet_read.png")
        readOut(s)
        page("after the read-out", s)
        notSafe(s, "体检没做完整")
        check(s)
        page("checked again", s)
        // nobody knows whether the disk is still as it was when it was read: once more, what is there is left out
        if Seen.hasLook { expect("not green yet", !Seen.green(s)) }
        same("the page leads on by", follow(s), ["再读一次（跳过已读出的）", "再看一眼"])
        expect("nothing was read twice", s.extractJob!.stats.alreadyThere == s.extractJob!.stats.filesTotal, "\(s.extractJob!.stats.alreadyThere) of \(s.extractJob!.stats.filesTotal)")
        expect("safe now", Seen.green(s))
        allThere("drop")

    case "droplater":
        // the disk goes away in the middle of the check
        faults("dead 6 30")
        plug("DROP", "drop")
        let s = state("DROP")
        check(s)
        page("after the check", s)
        expect("no report that says all is well", s.report == nil || s.report!.unreadFolders > 0, "\(String(describing: s.report?.verdict))")
        expect("not called safe", !Seen.green(s))

    case "orphan":
        // three clips that nothing points to: the person looks, and says so
        faults("refuse 22 \(mountPoint("ORPHAN"))/Day3")
        plug("ORPHAN", "orphan")
        let s = state("ORPHAN")
        check(s)
        expect("space that nothing points to", (s.report?.unclaimedBytes ?? 0) >= 5_000_000, "\(s.report?.unclaimedBytes ?? 0)")
        expect("a tile says so", s.report!.findings.main.contains { $0.title.contains("找不到属于哪个文件") })
        copy(s)
        if s.readOut == .needed { readOut(s) }
        page("orphan after everything", s)
        notSafe(s, "找不到属于哪个文件")
        expect("no last look while something is open", !Seen.asksToLook(s))
        expect("the person can settle that", Seen.setAside(s))
        page("settled by the person", s)
        safe(s)
        page("looked again", s)

    case "readout_one", "readout_folders", "readout_gone":
        let off = offsets("drop")
        let refuse = (0 ..< 3).map { "refuse 22 \(mountPoint("DROP"))/Win\($0)" }.joined(separator: "\n")
        faults(refuse)
        plug("DROP", "drop")
        let s = state("DROP")
        check(s)
        same("the Mac cannot see", s.hiddenFiles, 12)
        copy(s)
        faults(refuse, what == "readout_gone" ? "dead 6 30" : (what == "readout_one" ? [off[1]] : off).map { "raw 5 \($0) 262144" }.joined(separator: "\n"))
        readOut(s)
        page("read-out with trouble", s)
        expect("not called complete", !s.extractJob!.allGood && s.readOut == .needed)
        same("no way on from step 3", s.next(after: 3), nil)
        notSafe(s, what == "readout_one" ? "Mac 看不到的 12 个，还没全读出来" : "看不到的文件没读出")
        if what != "readout_gone" {
            same("folders not read", s.extractJob!.stats.foldersUnread, what == "readout_one" ? 1 : 3)
            expect("the title says it", Seen.readHead(s).contains("文件夹读不到"), Seen.readHead(s))
        }
        faults(refuse)
        readAgain(s)
        page("read again", s)
        expect("complete now", s.extractJob!.allGood)
        safe(s)
        allThere("drop")
        same("nothing left in the list", list(s.extractJob!.logDir, "extract"), [])

    case "problems":
        // the copy of clip.mov reads back different; the Mac refuses the folder made by Windows
        let refuse = "refuse 22 \(mountPoint("PROBLEMS"))/Win"
        faults(refuse, "flip target/PROBLEMS/clip.mov")
        plug("PROBLEMS", "problems")
        let s = state("PROBLEMS")
        check(s)
        copy(s)
        page("after the copy", s)
        same("copy", s.copyJob!.state, .finished(1))
        same("wrong copies", s.badCopies, 1)
        expect("named in the list", list(s.copyJob!.logDir, "copy").contains("verify_MISMATCH×1"), "\(list(s.copyJob!.logDir, "copy"))")
        Seen.pictureOfList(s, "list_problems.png")
        notSafe(s, "核对不对")
        readOut(s)
        page("after the read-out", s)
        expect("the read-out is complete", s.extractJob!.allGood)
        same("but back to step 2", s.next(after: 3), 2)
        notSafe(s, "核对不对")
        faults(refuse)
        press("再试没拷好的", s)
        page("copied again", s)
        same("no wrong copies left", s.badCopies, 0)
        expect("not in the list any more", !list(s.copyJob!.logDir, "copy").contains { $0.hasPrefix("verify") }, "\(list(s.copyJob!.logDir, "copy"))")
        same("what was read out still counts: it was made for all that this copy lacks", s.readOut, .done)
        safe(s)
        allThere("problems")

    case "nocheck":
        // never checked: copied right away
        faults("refuse 22 \(mountPoint("PROBLEMS"))/Win")
        plug("PROBLEMS", "problems")
        let s = state("PROBLEMS")
        copy(s)
        page("copied without a check", s)
        same("on from there to the check", s.next(after: 2), 1)
        notSafe(s, "还没体检")
        check(s)
        page("then checked", s)
        same("the read-out is needed", s.readOut, .needed)
        notSafe(s, "没读出")
        readOut(s)
        page("then read out", s)
        safe(s)
        allThere("problems")

    case "nocheck_plain":
        // copied before the check, and there is nothing that would have to be read out: the copy is run once more for the check
        plug("BASE", "base")
        let s = state("BASE")
        copy(s)
        check(s)
        page("then checked", s)
        expect("not called safe: the disk may have changed in between", !Seen.green(s))
        same("the page leads on by", follow(s), ["再拷一次（拷过的跳过）", "再看一眼"])
        same("copied again", s.copyJob!.copy.filesCopied, 0)
        expect("safe now", Seen.green(s))
        allThere("base")

    case "day2":
        // day 1: 4 KiB of a_bad.mov cannot be read; stopped in the middle.  day 2, a new start of the app: no error any more
        plug("DAYTWO", "day2")
        let s = state("DAYTWO")
        if phase == "day1" {
            check(s)
            faults("bad Volumes/DAYTWO/a_bad.mov 409600 4096", "slow Volumes/DAYTWO/z_slow 400")
            start(s)
            waitFor("some files") { s.copyJob!.copy.filesCopied < 5 }
            s.copyJob!.stop()
            waitFor("stop") { s.copyJob!.isActive }
            page("day 1 stopped", s)
            same("copy", s.copyJob!.state, .stopped)
            same("no way on", s.next(after: 2), nil)
            notSafe(s, "还没拷完")
        } else {
            page("day 2 begins", s)
            expect("what was done on day 1 is on the page", s.copyJob?.state == .stopped)
            let p = Seen.sheet(s).place
            expect("goes on with day 1", p.goesOn, "\(p)")
            if s.copyJob != nil { press("接着拷", s) } else { copy(s) }
            page("day 2 finished", s)
            same("copy", s.copyJob!.state, .finished(0))
            expect("did not copy again what was done", s.copyJob!.copy.filesSkipped >= 3, "\(s.copyJob!.copy.filesSkipped)")
            same("nothing of day 1 in the list", list(s.copyJob!.logDir, "copy"), [])
            safe(s)
            allThere("day2")
        }

    case "badspot":
        // a spot that stays unreadable
        faults("bad Volumes/DAYTWO/a_bad.mov 409600 4096")
        plug("DAYTWO", "day2")
        let s = state("DAYTWO")
        check(s)
        copy(s)
        page("a bad spot", s)
        same("copy", s.copyJob!.state, .finished(1))
        same("damaged", s.damaged, 1)
        expect("the title says it", Seen.copyHead(s).contains("读不全"), Seen.copyHead(s))
        same("no way on", s.next(after: 2), nil)
        notSafe(s, "没读全")
        same("only that file is not there", missing("day2"), ["a_bad.mov"])
        faults()
        press("再试没拷好的", s)
        page("readable again", s)
        safe(s)
        allThere("day2")

    case "partly":
        plug("PARTLY", "partly")
        let s = state("PARTLY")
        check(s)
        same("partly overwritten", s.report!.partlyOverwritten, ["Card/big.mov"])
        same("left out", s.report!.skipForCopy, [])
        copy(s)
        page("after the copy", s)
        same("copy", s.copyJob!.state, .finished(0))
        same("a note about it", list(s.copyJob!.logDir, "copy"), ["partly_overwritten×1 (note)"])
        safe(s)
        expect("green, but not without a word about the file", Seen.lostBefore(s).contains("1 个文件在盘上就坏了一段"), Seen.lostBefore(s))
        allThere("partly")

    case "hit":
        // the Mac wrote a folder into the middle of a film: the copy has it like that, and the page says so to the end
        plug("HIT", "hit")
        let s = state("HIT")
        check(s)
        page("checked", s)
        expect("the report names the film", s.report!.wrapFindings.contains { $0.verdict == .fileOverwritten && $0.ownerPath == "wedding.mov" })
        copy(s)
        page("after the copy", s)
        same("copy", s.copyJob!.state, .finished(0))
        safe(s)
        page("looked again", s)
        expect("green, but not without a word about the film", Seen.lostBefore(s).contains("1 个文件在盘上就坏了一段"), Seen.lostBefore(s))
        allThere("hit")

    case "trash", "trash_off", "trash_refused":
        let refuse = "refuse 1 \(mountPoint("TRASH"))/.Trashes"
        if what == "trash_refused" { faults(refuse) }
        plug("TRASH", "trash")
        let s = state("TRASH")
        check(s)
        same("files in the Trash", s.report!.trashFiles, 1)
        copy(s, trash: what != "trash_off")
        page("after the copy", s)
        same("copy", s.copyJob!.state, .finished(0))
        switch what {
        case "trash":
            safe(s)
            allThere("trash")
            expect("in a folder that Finder shows", fm.fileExists(atPath: R + "/target/TRASH/原盘废纸篓里的文件/501/deleted_by_mistake.mov"))
        case "trash_off":
            safe(s)
            same("only the Trash is not there", missing("trash"), [".Trashes/501/deleted_by_mistake.mov"])
        default:
            same("lacking", s.lacking, 1)
            same("on to the read-out", s.next(after: 2), 3)
            notSafe(s, "没拷到")
            readOut(s)
            page("after the read-out", s)
            safe(s)
            allThere("trash")
        }

    case "unplug":
        // the disk is pulled out while the large file is being read, another one of that name is plugged in, then the right one
        faults("slow Volumes/PULL/big.mov 300")
        plug("PULL", "pull")
        let s = state("PULL")
        check(s)
        start(s)
        waitFor("a part of the large file") { s.copyJob!.copy.bytesCopied < 20_000_000 }
        unplug("PULL")
        waitFor("the copier to notice", 20) { !s.copyJob!.copy.waiting }
        page("unplugged", s)
        expect("its page stays", AppModel.shared.volumes.contains { $0.uuid == uuidA } && state("PULL") === s)
        same("the list of disks says", s.status, "断开了：等它接回来")
        expect("still copying", s.copyJob!.state == .copying && s.copyJob!.eta == nil)
        // another disk of that name: an empty one
        plug("PULL", "raid", uuid: uuidB)
        waitFor("the copier to see it", 20) { !Seen.hint(s).contains("另一块") }
        page("another disk in its place", s)
        expect("says that it is another one", Seen.hint(s).contains("另一块"), Seen.hint(s))
        expect("still waiting", s.copyJob!.copy.waiting)
        same("both are in the list", AppModel.shared.volumes.filter { $0.name == "PULL" }.count, 2)
        unplug("PULL")
        plug("PULL", "pull")
        waitFor("the rest") { s.copyJob!.isActive }
        page("plugged in again", s)
        same("copy", s.copyJob!.state, .finished(0))
        same("outages", s.copyJob!.copy.outages, 1)
        safe(s)
        allThere("pull")

    case "smallok":
        // a disk below 16 TiB that is in order: no steps, "fine" only said as far as it is known
        plug("SMALLOK", "smallok", size: 2_000_000_000_000)
        let s = state("SMALLOK")
        expect("not at risk before the check", !s.atRisk && AppModel.shared.others.contains { $0.name == "SMALLOK" })
        check(s)
        page("small and in order", s)
        same("verdict", s.report?.verdict.level, .safe)
        expect("not at risk after it", !s.atRisk && AppModel.shared.others.contains { $0.name == "SMALLOK" })

    case "smallbad":
        // a disk below 16 TiB with a damaged entry: worked through like a big one
        plug("SMALLBAD", "smallbad", size: 2_000_000_000_000)
        let s = state("SMALLBAD")
        expect("not at risk before the check", !s.atRisk)
        check(s)
        page("small, with damage", s)
        same("verdict", s.report?.verdict.level, .damaged)
        expect("one file the Mac does not show", s.hiddenFiles == 1, "\(s.hiddenFiles)")
        expect("now among the disks at risk", s.atRisk && AppModel.shared.atRisk.contains { $0.name == "SMALLBAD" } && !AppModel.shared.others.contains { $0.name == "SMALLBAD" })
        expect("the tiles name the damaged entry", s.report!.findings.main.contains { $0.title.contains("记录坏了") } || s.report!.findings.rest > 0)
        same("next after the check", s.next(after: 1), 2)
        notSafe(s, "Mac 看不到的文件没读出")
        // nothing is to be copied onto it
        let other = DestinationCheck(folder: URL(fileURLWithPath: mountPoint("SMALLBAD")), source: MountedVolume(mountPoint: "/Volumes/nothing", device: "/dev/disk999s1",
            rawDevice: "/dev/rdisk999s1", fsType: "exfat", name: "nothing", totalBytes: 1 << 40, freeBytes: 0, readOnly: true, risk: .exfatSmall), needBytes: 1)
        expect("not offered as a place for copies", other.errors.contains { $0.contains("损坏") }, "\(other.errors)")
        copy(s)
        page("small, copied", s)
        same("next after the copy", s.next(after: 2), 3)
        readOut(s)
        page("small, read out", s)
        // the entry was damaged: nobody but the person can say whether the file is what it should be
        expect("one in the list to look at", list(s.extractJob!.logDir, "extract").map { $0.lowercased() }.contains { $0.hasPrefix("entry_damaged×1") }, "\(list(s.extractJob!.logDir, "extract"))")
        same("there is a way on", s.next(after: 3), 4)
        notSafe(s, "打开看看")
        expect("not said to be missing", !Seen.points(s).contains { $0.contains("没读出") || $0.contains("没拷到") }, "\(Seen.points(s))")
        allThere("smallbad")
        expect("the person has looked", Seen.setAside(s))
        safe(s)

    case "smallbad_again":
        // checked, then written to: the old report does not count, but the disk is not called fine either
        if phase == "check" {
            plug("SMALLBAD", "smallbad", size: 2_000_000_000_000)
            check(state("SMALLBAD"))
            expect("checked", state("SMALLBAD").report != nil)
        } else {
            plug("SMALLBAD", "smallbad", used: 104_857_600 + cluster, size: 2_000_000_000_000)
            let s = state("SMALLBAD")
            page("small, written to since", s)
            expect("the old report does not count", s.report == nil && s.outdated != nil)
            expect("still at risk", s.atRisk)
            same("starts again with step", s.currentStep, 1)
        }

    case "cut":
        plug("CUT", "cut")
        let s = state("CUT")
        check(s)
        copy(s)
        page("a disk that is not all there", s)
        same("copy", s.copyJob!.state, .finished(0))
        expect("the report says so", s.report!.incomplete.count == 1 && s.report!.verdict.title.contains("没做完整"), s.report!.verdict.title)
        notSafe(s, "体检没做完整")
        expect("the check is the thing to do", s.currentStep == 1 || !Seen.hasLook, "step \(s.currentStep)")

    case "samedisk":
        // names and statfs only: a made-up first partition of the disk that the target is on
        plug("BASE", "base")
        let here = ExFATCore.volume(containing: OUT)!
        let sibling = here.device.replacingOccurrences(of: "s2", with: "s1")
        let a = MountedVolume(mountPoint: mountPoint("BASE"), device: sibling, rawDevice: sibling.replacingOccurrences(of: "/dev/", with: "/dev/r"), fsType: "exfat",
                              name: "BASE", totalBytes: 18_000_000_000_000, freeBytes: 15_000_000_000_000, readOnly: false, risk: .exfatLarge)
        let c = DestinationCheck(folder: URL(fileURLWithPath: OUT), source: a, needBytes: 1000)
        expect("refused: the same physical disk", c.errors.contains { $0.contains("同一块硬盘") }, "\(c.errors) \(c.warnings)")
        let v = state("BASE").volume
        let d = DestinationCheck(folder: URL(fileURLWithPath: OUT), source: v, needBytes: 1000)
        same("another disk is fine", d.errors, [])
        let e = DestinationCheck(folder: URL(fileURLWithPath: mountPoint("BASE") + "/Day1"), source: v, needBytes: 1000)
        expect("refused: on the disk itself", e.errors.contains { $0.contains("就在") }, "\(e.errors)")

    default:
        if !reviewed() && !lastLook() && !second() && !mine() && !third() && !fourth() {
            print("unknown scenario \(what)")
            failed += 1
        }
    }
}
