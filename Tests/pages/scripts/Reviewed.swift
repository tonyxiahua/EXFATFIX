import SwiftUI
import AppKit
import ExFATCore

/// What went wrong on these pages before, and should not again.
@MainActor func reviewed() -> Bool {
    func threeRefused() -> String { (0 ..< 3).map { "refuse 22 \(mountPoint("DROP"))/Win\($0)" }.joined(separator: "\n") }
    switch what {

    case "partmap", "partmap_ctl":
        // a bad spot of 256 KiB in the disk's map of used space; three clips that nothing points to lie in the part it is about
        let refuse = "refuse 22 \(mountPoint("ORPHAN"))/Day3"
        faults(refuse, what == "partmap" ? "raw 5 \(offsets("orphan")[0]) 262144" : "")
        plug("ORPHAN", "orphan")
        let s = state("ORPHAN")
        check(s)
        same("the report is incomplete", !s.report!.incomplete.isEmpty, what == "partmap")
        copy(s)
        if s.readOut == .needed { readOut(s) }
        page("after everything", s)
        notSafe(s, what == "partmap" ? "体检没做完整" : "找不到属于哪个文件")
        if what == "partmap" {
            expect("nothing to look at once more before that", !Seen.asksToLook(s))
            faults(refuse)
            follow(s)
            page("readable now, the page followed", s)
        }
        notSafe(s, "找不到属于哪个文件")
        expect("with a word of advice", !Seen.advice(s).isEmpty)
        expect("the person has looked", Seen.setAside(s))
        if Seen.asksToLook(s) { Seen.look(s) }
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        if what == "partmap_ctl" {
            // that is settled for the disk as it is now: not when another such space turns up
            become("ORPHAN", "base", more: 10 * Int64(cluster))
            looksAgain()
            expect("not safe when the disk is another one", !Seen.green(s))
        }

    case "newfile":
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s)
        safe(s)
        become("BASE", "later", more: 9 * Int64(cluster))
        looksAgain()
        page("a clip was stored on the disk after that", s)
        expect("not called safe to format any more", !Seen.green(s))
        expect("the thing to do is to look again", Seen.asksToLook(s))
        Seen.look(s)
        page("looked again", s)
        notSafe(s, "盘上又变过")
        same("back to step", s.currentStep, 2)
        same("the page leads on by", follow(s), ["再拷一次（拷过的跳过）", "再看一眼"])
        same("only the new one was copied", s.copyJob!.copy.filesCopied, 1)
        expect("safe now", Seen.green(s))
        allThere("later")

    case "whilecopy":
        // an export is stored in the disk's top folder while the copies are being checked (with 18 TB that takes about a day)
        plug("BASE", "base")
        let s = state("BASE")
        check(s)
        faults("slow target/BASE/ 1200")
        start(s)
        waitFor("the check of the copies") { s.copyJob!.state != .verifying }
        expect("warned not to write to it", Seen.warns(s))
        become("BASE", "later", more: 9 * Int64(cluster))
        looksAgain()
        waitFor("the end") { s.copyJob!.isActive }
        faults()
        page("finished", s)
        expect("not called safe to format", !Seen.green(s))
        Seen.look(s)
        notSafe(s, "盘上又变过")
        follow(s)
        expect("safe now", Seen.green(s))
        allThere("later")

    case "recheck":
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s)
        become("BASE", "later", more: 9 * Int64(cluster))
        looksAgain()
        check(s)
        page("checked again in step 1", s)
        notSafe(s, "盘上又变过")
        follow(s)
        expect("safe now", Seen.green(s))
        allThere("later")

    case "checked_after":
        // a check that the person makes in step 1 after the copy counts as the last look
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s); check(s)
        page("checked again in step 1", s)
        safeAlready(s)

    case "secondcheck":
        // the first check cannot read the spot where the Mac keeps a folder's entries, and the Mac shows that folder as empty
        let off = offsets("maconly")
        faults("raw 5 \(off[0]) 262144")
        plug("MACONLY", "maconly")
        let s = state("MACONLY")
        check(s); copy(s)
        page("checked with a bad spot, copied", s)
        expect("the read-out is not called needless: nobody knows yet", s.route[2] == .todo, "\(s.route[2])")
        faults()
        check(s)
        page("checked again: complete now", s)
        expect("the new report names what the Mac may not show", !s.report!.doubtful.isEmpty)
        expect("not called safe to format", !Seen.green(s))
        same("leads on to the read-out", s.currentStep, 3)
        follow(s)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("maconly")

    case "verifyunplug":
        // the copying is done, its copies are being checked: the source is taken away.  One copy is wrong.
        plug("BASE", "base")
        let s = state("BASE")
        check(s)
        AppModel.shared.selection = Seen.item(s)
        faults("flip target/BASE/b.mov", "slow target/BASE/ 800")
        start(s)
        waitFor("the check of the copies") { s.copyJob!.state != .verifying }
        unplug("BASE")
        expect("the page stays while it works", AppModel.shared.volumes.contains { $0.name == "BASE" })
        let job = s.copyJob!
        waitFor("the end") { job.isActive }
        wait(1)
        same("wrong copies", job.verify.problems, 1)
        expect("the page with the result is still there", AppModel.shared.volumes.contains { $0.name == "BASE" })
        page("ended while it was not plugged in", s)
        same("the list says", s.status, "没接上")
        Seen.pictureOfList("in_the_list.png")
        expect("its list can be opened", Seen.copyButtons(s).contains("看问题清单"), "\(Seen.copyButtons(s))")
        expect("nothing to start without the disk", !Seen.copyButtons(s).contains("再试没拷好的"), "\(Seen.copyButtons(s))")
        faults()
        plug("BASE", "base")
        let t = state("BASE")
        expect("it is the same page", t === s)
        expect("still open in the window", AppModel.shared.selection == Seen.item(t))
        page("plugged in again", t)
        if t.copyJob != nil {
            press("再试没拷好的", t)
            page("copied again", t)
            safe(t)
            allThere("base")
        }

    case "replug":
        if phase != "second" {
            plug("BASE", "base")
            let s = state("BASE")
            check(s); copy(s)
            safe(s)
            // the Mac slept, or the plug was loose: gone for a moment
            unplug("BASE")
            plug("BASE", "base")
            let t = state("BASE")
            page("the same disk a moment later", t)
            expect("still copied and checked", t.copyJob?.state == .finished(0))
            expect("nobody knows what was done with it elsewhere", !Seen.green(t))
            safe(t)
        } else {
            plug("BASE", "base")
            let s = state("BASE")
            page("after a new start of the app", s)
            expect("still copied and checked", s.copyJob?.state == .finished(0))
            same("the step to do is the last one", s.currentStep, 4)
            safe(s)
            page("looked again", s)
            press("再拷一次（拷过的跳过）", s)
            same("nothing was copied again", s.copyJob?.copy.filesCopied ?? 99, 0)
            safe(s)
        }

    case "moved", "emptied":
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s)
        safe(s)
        _ = folder(R + "/elsewhere")
        precondition(rename(R + "/target/BASE", R + "/elsewhere/BASE done") == 0)
        looksAgain()
        page("the copy is not where it was", s)
        expect("not called safe while the copy is not there", !Seen.green(s))
        notSafe(s, "拷贝不在")
        let w = Seen.sheet(s)
        expect("the sheet says that all of it will be copied again", w.gone && w.says.contains("全部重"), w.says)
        same("and counts nothing as done", w.place.doneBytes, 0)
        Seen.pictureOfSheet(s, R + "/target", "sheet_gone.png")
        if what == "moved" {
            precondition(rename(R + "/elsewhere/BASE done", R + "/target/BASE") == 0)
            looksAgain()
            page("put back", s)
            same("nothing open", Seen.points(s), [])
            expect("the copy is there again", s.copyJob!.state == .finished(0))
        } else {
            copy(s)
            page("copied again", s)
            same("all of it", s.copyJob!.copy.filesCopied, 4)
            safe(s)
            allThere("base")
        }

    case "donebytes":
        plug("BASE", "base", used: 4_300_000)
        let s = state("BASE")
        check(s)
        faults("slow Volumes/BASE/Day1/c.mov 4000")
        start(s)
        stopCopy(s, with: ["a.mov", "b.mov"])
        page("stopped", s)
        expect("the sheet counts what is there", Seen.sheet(s).place.doneBytes >= 3_800_000, "\(Seen.sheet(s).place.doneBytes)")
        faults("slow Volumes/BASE/ 1500", "slow target/BASE/ 1500")
        s.copyAgain(s.copyJob!); wait(0.15)
        s.copyJob!.stop(); waitFor("stop") { s.copyJob!.isActive }
        page("gone on and stopped at once", s)
        expect("still", Seen.sheet(s).place.doneBytes >= 3_800_000, "\(Seen.sheet(s).place.doneBytes)")

    case "wrongtarget":
        // the wrong folder was chosen: stopped, and another one is chosen
        plug("BASE", "base")
        let s = state("BASE")
        check(s)
        faults("slow Volumes/BASE/ 1500")
        start(s, R + "/wrong folder")
        wait(1)
        expect("not while it works", !Seen.canChooseFolder(s))
        s.copyJob!.stop(); waitFor("stop") { s.copyJob!.isActive }
        faults()
        page("stopped because of the wrong folder", s)
        expect("the page offers to choose a folder again", Seen.canChooseFolder(s))
        copy(s, R + "/right folder")
        page("copied to the right one", s)
        safe(s)
        allThere("base", [R + "/right folder"])
        expect("another folder can be chosen after that too", Seen.canChooseFolder(s))

    case "targetfull":
        plug("BASE", "base", used: 4_300_000)
        plugTarget(free: 2_000_000)
        let s = state("BASE"), to = mountPoint("T")
        check(s)
        expect("the sheet says that there is too little room", Seen.sheet(s, to).warnings.contains { $0.contains("放不下") } || Seen.sheet(s, to).errors.contains { $0.contains("放不下") },
               "\(Seen.sheet(s, to))")
        faults("full Volumes/T/BASE/b.mov")
        copy(s, to)
        page("the target is full", s)
        expect("says so, and what can be done", Seen.copyHead(s).contains("写满") && Seen.copyHead(s).contains("腾出地方"), Seen.copyHead(s))
        expect("another folder can be chosen", Seen.canChooseFolder(s))
        press("接着拷", s)
        expect("still full", Seen.copyHead(s).contains("写满"), Seen.copyHead(s))
        faults()
        press("接着拷", s)
        page("there is room again", s)
        safe(s)
        allThere("base", [to])

    case "targetgone", "targetgone_checking":
        // the target disk is pulled out while files are copied, or while the copies are checked
        let copying = what == "targetgone"
        plug("BASE", "base")
        plugTarget()
        let s = state("BASE"), to = mountPoint("T")
        check(s)
        faults(copying ? "slow Volumes/BASE/ 2500" : "slow Volumes/T/BASE/ 1500")
        start(s, to)
        if copying { wait(1.5) } else { waitFor("the check of the copies") { s.copyJob!.state != .verifying }; wait(0.3) }
        faults("gone Volumes/T/", "gone disks/CCCC/")
        unplug("T")
        waitFor("the end") { s.copyJob!.isActive }
        faults()
        page("target pulled out", s)
        expect("not called safe", !Seen.green(s))
        expect("says which disk is to be plugged in", Seen.points(s).contains { $0.contains("没接上") } || Seen.copyHead(s).contains("断开"), "\(Seen.points(s)) \(Seen.copyHead(s))")
        expect("no button that cannot work", Seen.mainButton(s) == nil, Seen.mainButton(s) ?? "")
        plugTarget()
        page("plugged in again", s)
        press("接着拷", s)
        page("gone on", s)
        safe(s)
        allThere("base", [to])

    case "noperm":
        faults("nolist 1 \(mountPoint("BASE"))")
        plug("BASE", "base")
        let s = state("BASE")
        check(s)
        copy(s)
        page("macOS does not let the program look into the disk", s)
        expect("not called safe", !Seen.green(s))
        expect("says where to allow it", Seen.advice(s).contains("隐私与安全性"), Seen.advice(s))
        if Seen.hasLook { expect("the way there is the main button", Seen.mainButton(s) == "打开系统设置", "\(Seen.copyButtons(s))") }
        // the person allows it there, and comes back to the app
        faults()
        looksAgain()
        expect("going on is the main button", Seen.mainButton(s) == "接着拷", "\(Seen.copyButtons(s))")
        press("接着拷", s)
        page("allowed now", s)
        safe(s)

    case "killed":
        plug("BASE", "base")
        let s = state("BASE")
        check(s)
        faults("slow Volumes/BASE/b.mov 900")
        start(s)
        waitFor("a part") { s.copyJob!.copy.filesCopied < 1 }
        killTools()
        waitFor("the end") { s.copyJob!.isActive }
        page("the copier was killed", s)
        expect("not called finished", { if case .failed = s.copyJob!.state { return true }; return false }())
        expect("not safe", !Seen.green(s))
        faults("slow target/BASE/ 900")
        s.copyAgain(s.copyJob!)
        waitFor("the check of the copies") { s.copyJob!.state != .verifying }
        wait(0.6)
        killTools()
        waitFor("the end") { s.copyJob!.isActive }
        page("killed while checking the copies", s)
        expect("not called finished", { if case .failed = s.copyJob!.state { return true }; return false }())
        expect("not safe", !Seen.green(s))
        faults()
        press("接着拷", s)
        page("gone on", s)
        safe(s)
        allThere("base")

    case "quit":
        // the app is gone from one moment to the next in the middle of a copy
        plug("BASE", "base")
        let s = state("BASE")
        if phase == "start" {
            check(s)
            faults("slow Volumes/BASE/b.mov 900")
            start(s)
            waitFor("a part") { s.copyJob!.copy.filesCopied < 1 }
            crash()
        }
        page("opened again", s)
        expect("the copy is on the page", s.copyJob != nil)
        expect("as one that is not finished", Seen.copyHead(s).contains("没拷完"), Seen.copyHead(s))
        expect("nobody knows how much there is: it does not say 0", !Seen.amount(s).contains { $0.isNumber }, Seen.amount(s))
        notSafe(s, "没拷完")
        wait(6)                                                            // the tool of before has noticed that nobody listens any more
        if s.copyJob != nil { press("接着拷", s) } else { copy(s) }
        page("gone on", s)
        safe(s)
        allThere("base")

    case "entrybad":
        plug("CARD", "entrybad")
        let s = state("CARD")
        check(s)
        copy(s)
        readOut(s)
        page("after the read-out", s)
        allThere("entrybad")
        expect("step 4 does not say that it was not read out", !Seen.points(s).contains { $0.contains("没读出") }, "\(Seen.points(s))")
        same("there is a way on from step 3", s.next(after: 3), 4)
        notSafe(s, "打开看看")
        expect("not called safe without a word", !Seen.asksToLook(s))
        expect("the person has looked", Seen.setAside(s))
        page("settled", s)
        safe(s)

    case "small":
        // a disk of 8 TB with damage goes through the four steps
        plug("SMALL", "small", size: 30_000_000 * cluster)
        let s = state("SMALL")
        check(s)
        page("checked", s)
        expect("the report says damaged", s.report!.verdict.level == .damaged)
        expect("with the steps", s.atRisk && s.next(after: 1) == 2)
        copy(s)
        if s.readOut == .needed { readOut(s) }
        page("copied", s)
        notSafe(s, "找不到属于哪个文件")
        expect("the person has looked", Seen.setAside(s))
        safe(s)
        expect("green, but not without a word about the two files on the same space", Seen.lostBefore(s).contains("2 个文件在盘上可能就坏了一段"), Seen.lostBefore(s))

    case "twodisks":
        // two disks with the factory name LaBox, both plugged in: macOS mounts the second as "LaBox 1"
        plug("LaBox", "labox_A", uuid: uuidA)
        plug("LaBox 1", "labox_C", uuid: uuidB)
        let b = state("LaBox 1")
        check(b)
        faults("slow C0002.MP4 4000")
        start(b)
        stopCopy(b, with: ["CLIPS/C0001.MP4"], in: R + "/target/LaBox 1")
        faults()
        page("disk B stopped", b)
        let first = b.copyJob!.destination
        unplug("LaBox"); unplug("LaBox 1")
        // the next day only B is plugged in: it is mounted as "LaBox"
        plug("LaBox", "labox_C", uuid: uuidB)
        let b2 = state("LaBox")
        page("the next day", b2)
        expect("its copy is on its page", b2.copyJob?.destination == first)
        expect("its check is found", b2.report != nil)
        let p = Seen.sheet(b2).place
        expect("the sheet goes on with its copy", p.goesOn && p.files == first, "\(p)")
        Seen.pictureOfSheet(b2, R + "/target", "sheet_goes_on.png")
        if b2.copyJob != nil { press("接着拷", b2) } else { copy(b2) }
        page("copied", b2)
        same("in the target", names(R + "/target"), ["LaBox 1", "LaBox 1_拷贝记录"])
        safe(b2)
        allThere("labox_C")

    case "twojobs":
        // two disks at once
        plug("LaBox", "labox_A", uuid: uuidA)
        plug("LaBox 1", "labox_C", uuid: uuidB)
        let a = state("LaBox"), b = state("LaBox 1")
        a.check.start(volume: a.volume); b.check.start(volume: b.volume)
        waitFor("both checks") { a.check.isActive || b.check.isActive }
        start(a); start(b)
        waitFor("both copies") { a.copyJob!.isActive || b.copyJob!.isActive }
        _ = Seen.setAside(a); _ = Seen.setAside(b)                // (the person can tell them apart)
        Seen.startLook(a); Seen.startLook(b)
        waitFor("both looks") { a.check.isActive || b.check.isActive }
        page("A", a); page("B", b)
        Seen.pictureOfList("in_the_list.png")
        expect("both are safe", Seen.green(a) && Seen.green(b))
        allThere("labox_A"); allThere("labox_C")

    case "readfirst":
        // the read-out was made before the copy.  (Up to 1.3 it had to be made once more then: it did not say which folders it had read as a whole.)
        faults(threeRefused())
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); readOut(s)
        page("read out before the copy", s)
        expect("not safe without a copy", !Seen.green(s))
        copy(s)
        page("then copied", s)
        expect("the copy lacks three folders", s.copyJob!.copy.dirsFailed == 3)
        expect("which were read out before", s.readOut == .done)
        safe(s); allThere("drop")

    case "stopread":
        faults(threeRefused())
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); copy(s)
        faults(threeRefused(), "slow target/DROP_Mac 700")
        s.startExtract(to: folder(R + "/target"))
        waitFor("the check of what was read out") { s.extractJob!.state != .verifying }
        s.extractJob!.stop(); waitFor("stop") { s.extractJob!.isActive }
        page("read-out stopped while it was checked", s)
        expect("not safe", !Seen.green(s))
        s.extractAgain(s.extractJob!)
        waitFor("the check of what was read out") { s.extractJob!.state != .verifying }
        killTools()
        waitFor("the end") { s.extractJob!.isActive }
        page("the program that checks was killed", s)
        expect("not safe", !Seen.green(s))
        faults(threeRefused())
        press("再读一次（跳过已读出的）", s)
        page("read again", s)
        safe(s); allThere("drop")

    case "readfull":
        // no room left in the middle of the read-out
        faults(threeRefused())
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); copy(s)
        faults(threeRefused(), "full target/DROP_Mac看不到的文件/Win1")
        readOut(s)
        page("the target is full", s)
        expect("says so, and what can be done", Seen.readHead(s).contains("写满") && Seen.readHead(s).contains("腾出地方"), Seen.readHead(s))
        expect("not safe", !Seen.green(s))
        faults(threeRefused())
        press("接着读", s)
        page("there is room again", s)
        safe(s); allThere("drop")

    case "oldlists":
        // the target has a finished and checked copy that version 1.2.1 made of this disk
        plug("BASE", "base", used: 4_300_000)
        copiedBefore(R + "/target")
        let s = state("BASE")
        check(s)
        let w = Seen.sheet(s)
        expect("goes on with the old copy", w.place.goesOn && w.place.files == R + "/target/BASE", "\(w.place)")
        expect("and knows how much is there", w.place.doneBytes > 4_000_000, "\(w.place.doneBytes)")
        copy(s)
        page("gone on with the lists of 1.2.1", s)
        same("copied again", s.copyJob!.copy.filesCopied, 0)
        same("in the target", names(R + "/target"), ["BASE", "BASE_拷贝记录"])
        safe(s); allThere("base")

    case "oldspace":
        // a finished copy of version 1.2.1 on a target that has hardly more room than that (as with 18 TB on a 24 TB disk)
        plug("BASE", "base", used: 4_300_000)
        plugTarget(free: 1_000_000)
        let to = mountPoint("T")
        copiedBefore(to)
        let s = state("BASE")
        check(s)
        let w = Seen.sheet(s, to)
        same("no false alarm about the room", w.warnings + w.errors, [])
        copy(s, to)
        same("copied again", s.copyJob!.copy.filesCopied, 0)
        safe(s)

    case "oldother":
        // the target has a finished copy that version 1.2.1 made of ANOTHER disk with the same name, whose clips are numbered the same way
        plug("LaBox", "labox_A", uuid: uuidA)
        copiedBefore(R + "/target", "LaBox")
        unplug("LaBox")
        plug("LaBox", "labox_C", uuid: uuidB, used: 4_300_000)
        let s = state("LaBox")
        let w = Seen.sheet(s)
        expect("does not go on with it", !w.place.goesOn && w.place.files == R + "/target/LaBox 2", "\(w.place)")
        copy(s)
        page("another disk of that name, copied to the same target", s)
        same("in the target", names(R + "/target"), ["LaBox", "LaBox 2", "LaBox 2_拷贝记录", "LaBox_拷贝记录"])
        allThere("labox_A")
        allThere("labox_C")

    case "ownfolder":
        // the person picks the folder of the copy itself, or its record folder, not the one above them
        plug("BASE", "base", used: 4_300_000)
        let s = state("BASE")
        if phase == "first" { check(s); copy(s); safe(s); return true }
        for f in ["BASE", "BASE/Day1", "BASE_拷贝记录"] {
            let p = Seen.sheet(s, R + "/target/" + f).place
            expect("goes on when “\(f)” was chosen", p.goesOn && p.files == R + "/target/BASE", "\(p)")
        }
        copy(s, R + "/target/BASE")
        page("the folder of the copy chosen as the target", s)
        same("copied again", s.copyJob!.copy.filesCopied, 0)
        expect("no copy in the copy", !fm.fileExists(atPath: R + "/target/BASE/BASE"), "\(names(R + "/target/BASE"))")

    case "kinds":
        // what the list of a job says for every kind of line that the tools write
        for k in ["FAILED_STAT", "FAILED_OPEN", "FAILED_READ", "FAILED_CHANGED", "FAILED_WRITE", "FAILED_LINK", "FAILED_XATTR", "DIR_UNREADABLE", "DIR_PARTLY", "DIR_UNWRITABLE", "DIR_LOOP",
                  "DAMAGED", "SHORT", "SHRUNK", "HALF_COPIED", "OVERWRITTEN_IN_COPY", "NOT_SHOWN", "EMPTY_SOURCE", "ENTRY_DAMAGED", "NOT_FOUND", "COPY_NOT_FINISHED", "COPY_OTHER_DISK",
                  "GONE_UNCOPIED", "GONE_BOTH", "changed_in_copy", "dates", "flags", "xattr", "empty_now", "empty_folder_now", "hit_on_disk", "kept_aside", "name_changed", "name_collision", "not_regular_file",
                  "partly_overwritten", "same_disk", "trash_unread", "trash_partly", "exfat_over_16tib",
                  "disk_incomplete", "unclaimed", "place_free", "length_doubtful", "skipped_overwritten", "same_folder", "entry_damaged", "gone_both", "marks_differ", "skip_unmatched", "half_left",
                  "verify_MISMATCH", "verify_SIZE_DIFF", "verify_MISSING", "verify_READ_ERROR"] {
            let t = problemTitle(k)
            expect("a title for " + k, t != k && !t.isEmpty && !t.contains("_"), "“\(t)”")
        }

    case "notes":
        // a file was read out completely, but its place is marked as free: the person has to look at it
        faults("refuse 22 \(mountPoint("NOTES"))/Win")
        plug("NOTES", "notes")
        let s = state("NOTES")
        check(s); copy(s); readOut(s)
        page("after the read-out", s)
        expect("the page has a button for this list", Seen.readButtons(s).contains { $0.hasPrefix("看") }, "\(Seen.readButtons(s))")
        notSafe(s, "打开看看")
        expect("the person has looked", Seen.setAside(s))
        safe(s)

    case "renamed":
        plug("BASE", "base", used: 4_300_000)
        let s = state("BASE")
        check(s)
        faults("slow Volumes/BASE/Day1/c.mov 4000")
        start(s)
        stopCopy(s, with: ["a.mov", "b.mov"])
        faults()
        AppModel.shared.selection = Seen.item(s)
        // the person gives the disk another name in Finder, and goes on the next day
        renameDisk("BASE", "BASE old")
        let t = state("BASE old")
        page("the disk has another name", t)
        expect("the same page, under the new name", t === s && t.volume.name == "BASE old")
        expect("still open in the window", AppModel.shared.selection == Seen.item(t))
        expect("its report is still there", t.report != nil)
        let p = Seen.sheet(t).place
        expect("the sheet goes on with its copy", p.goesOn && p.files == R + "/target/BASE", "\(p)")
        if t.copyJob != nil { press("接着拷", t) } else { copy(t) }
        page("gone on", t)
        same("in the target", names(R + "/target"), ["BASE", "BASE_拷贝记录"])
        safe(t)
        allThere("base")

    case "space2":
        // two disks, one after the other sent to the same target, which has room for one of them only
        plug("BASE", "base", uuid: uuidA, used: 12_000_000); plug("RAID", "raid", uuid: uuidB, used: 12_000_000)
        plugTarget(free: 20_000_000)
        let a = state("BASE"), b = state("RAID"), to = mountPoint("T")
        check(a); check(b)
        same("the first one has room", Seen.sheet(a, to).warnings + Seen.sheet(a, to).errors, [])
        faults("slow Volumes/BASE/ 3000")
        start(a, to)
        wait(0.5)
        let c = Seen.sheet(b, to)
        expect("the second sheet says that there is not room for both", (c.warnings + c.errors).contains { $0.contains("放不下") }, "\(c)")
        Seen.pictureOfSheet(b, to, "sheet_no_room.png")
        a.copyJob!.stop(); waitFor("stop") { a.copyJob!.isActive }
        faults()

    case "targetaway":
        // the target disk is pulled out, and the person presses the button before it is there again
        plug("BASE", "base")
        plugTarget()
        let s = state("BASE"), to = mountPoint("T")
        check(s)
        faults("slow Volumes/BASE/ 2500")
        start(s, to)
        wait(1.5)
        faults("gone Volumes/T/", "gone disks/CCCC/")
        unplug("T")
        waitFor("the end") { s.copyJob!.isActive }
        faults()
        page("target pulled out", s)
        s.copyAgain(s.copyJob!); waitFor("the tool") { s.copyJob!.isActive }
        page("gone on while the target is away", s)
        expect("not called safe", !Seen.green(s))
        expect("nothing was written anywhere else", !fm.fileExists(atPath: to))
        plugTarget()
        press("接着拷", s)
        page("plugged in again and gone on", s)
        safe(s)
        allThere("base", [to])

    case "killcheck":
        // the check is ended from outside in the middle of it
        plug("BASE", "base")
        let s = state("BASE")
        faults("rawslow 50")
        s.check.start(volume: s.volume)
        waitFor("a part of it", 30) { s.check.phase == "" }
        expect("it is running", s.check.isActive && !tools().isEmpty)
        killTools()
        waitFor("the end") { s.check.isActive }
        page("the check was killed", s)
        expect("no report", s.report == nil)
        faults()
        check(s)
        expect("a report now", s.report != nil)

    case "comesback":
        // the cable was loose for a moment in the middle of the copy; macOS mounts the disk as "BASE 1", as it does when /Volumes/BASE is still there
        plug("BASE", "base", used: 4_300_000)
        let s = state("BASE")
        check(s)
        AppModel.shared.selection = Seen.item(s)
        faults("slow Volumes/BASE 600", "flip target/BASE/b.mov")
        start(s)
        waitFor("a part") { s.copyJob!.copy.filesCopied < 1 }
        unplug("BASE")
        waitFor("the copier to notice", 30) { !s.copyJob!.copy.waiting }
        faults("flip target/BASE/b.mov")
        plug("BASE 1", "base", used: 4_300_000)
        let t = state("BASE 1")
        page("under another name, a moment later", t)
        if Seen.hasLook { expect("does not call it gone", !Seen.hint(s).contains("断开了"), Seen.hint(s)) }
        expect("one row for one disk", AppModel.shared.volumes.filter { $0.uuid == uuidA }.count == 1, "\(AppModel.shared.volumes.map { $0.name })")
        expect("the same page", t === s)
        waitFor("the end, also of what goes on by itself", 120) { if case .finished = s.copyJob!.state { return false }; return true }
        page("ended", s)
        same("wrong copies", s.badCopies, 1)
        notSafe(s, "核对不对")
        expect("still open in the window", AppModel.shared.selection == Seen.item(s))
        same("in the target", names(R + "/target"), ["BASE", "BASE_拷贝记录"])
        faults()
        press("再试没拷好的", s)
        safe(s)
        allThere("base")

    case "dumb":
        // the disk is plugged in, but for a while nothing can be read from it
        plug("BASE", "base")
        let s = state("BASE")
        check(s)
        faults("slow Volumes/BASE/ 700")
        start(s)
        waitFor("a part") { !fm.fileExists(atPath: R + "/target/BASE/a.mov") }
        faults("gone Volumes/BASE/")
        waitFor("a word about it", 60) { s.copyJob!.isActive && !Seen.hint(s).contains("读不出来") }
        page("nothing can be read from the disk", s)
        expect("says what to do", s.copyJob!.isActive && Seen.hint(s).contains("拔下来，重新接一次"), Seen.hint(s))
        faults()
        waitFor("the copy goes on") { s.copyJob!.isActive }
        page("it can be read again", s)
        same("nothing to say any more", Seen.hint(s), "")
        safe(s); allThere("base")

    case "threads":
        // several volumes that come at once make several looks at the list of disks at once
        for k in 0 ..< 8 { plug("D\(k)", "raid", uuid: "0000000\(k)-1111-4111-8111-AAAAAAAAAAAA", quiet: true) }
        var odd = 0
        let lock = NSLock()
        DispatchQueue.concurrentPerform(iterations: 400) { _ in
            let v = mountedVolumes().filter { $0.mountPoint.hasPrefix(R) }
            if v.count != 8 || Set(v.map { $0.name }).count != 8 { lock.lock(); odd += 1; lock.unlock() }
        }
        same("lists that are not right", odd, 0)

    default: return false
    }
    return true
}

/// A finished and checked copy that version 1.2.1 made of the disk as it is now.
@MainActor func copiedBefore(_ to: String, _ name: String = "BASE") {
    _ = folder(to)
    let r = sh(ProcessInfo.processInfo.environment["EXFAT_OLD_121"] ?? "/nonexistent/exfat-doctor-1.2.1",
               ["copy", mountPoint(name), to + "/" + name, "--log", to + "/" + name + "_拷贝记录", "--verify"])
    precondition(r.0 == 0, r.1)
}
