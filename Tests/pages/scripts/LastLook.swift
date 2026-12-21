import SwiftUI
import AppKit
import ExFATCore

/// The last look before formatting, and what the app keeps of a disk.
@MainActor func lastLook() -> Bool {
    func threeRefused() -> String { (0 ..< 3).map { "refuse 22 \(mountPoint("DROP"))/Win\($0)" }.joined(separator: "\n") }
    switch what {

    case "samespace":
        // a clip is replaced by another one of the same size after the copy: what is free on the disk is the same
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s)
        become("BASE", "swapped")
        looksAgain()
        page("copied, then a clip was replaced", s)
        expect("not called safe before somebody has looked", !Seen.green(s))
        if Seen.hasLook { Seen.look(s) } else { check(s) }
        page("looked again", s)
        notSafe(s, "盘上又变过")
        follow(s)
        expect("safe now", Seen.green(s))
        allThere("swapped")

    case "freechanged":
        // all is green, and then something is written to the disk: the page notices by itself
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s); safe(s)
        used("BASE", more: Int64(cluster))
        wait(Seen.hasLook ? 7 : 1)
        page("a little more is in use", s)
        expect("not green any more, without anybody doing anything", !Seen.green(s))
        expect("the thing to do is to look again", Seen.asksToLook(s))
        expect("and it says why", Seen.lookNote(s).contains("变了"), Seen.lookNote(s))
        Seen.look(s)
        expect("the same files as before: green", Seen.green(s), "\(Seen.points(s))")

    case "changing":
        // a program writes to the disk during the last look
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s)
        faults("rawslow 150")
        Seen.startLook(s)
        waitFor("a part of it", 30) { s.check.isActive && s.check.phase == "" }
        used("BASE", more: Int64(cluster))
        waitFor("the look") { s.check.isActive }
        faults()
        page("looked while something was written", s)
        expect("not green", !Seen.green(s))
        expect("says so", Seen.lookNote(s).contains("在往盘里写"), Seen.lookNote(s))
        expect("can look again", Seen.asksToLook(s))
        Seen.look(s)
        expect("green now", Seen.green(s), "\(Seen.points(s))")

    case "lookstop":
        // the person stops the last look; then the disk does not answer in the middle of it; then all goes well
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s)
        faults("rawslow 150")
        Seen.startLook(s)
        waitFor("a part of it", 30) { s.check.isActive && s.check.phase == "" }
        page("looking", s)
        expect("its progress is shown right there", s.shown == 4 && s.check.isActive, "step \(s.shown)")
        s.check.stop(); waitFor("stop") { s.check.isActive }
        faults()
        page("stopped", s)
        expect("not green", !Seen.green(s))
        expect("can look again", Seen.asksToLook(s))
        faults("dead 6 3")
        Seen.look(s)
        faults()
        page("the disk did not answer", s)
        expect("not green then either", !Seen.green(s))
        follow(s)
        expect("green now", Seen.green(s), "\(Seen.points(s))")

    case "silent", "silent_target":
        // all is green; then the disk, or the one with the copy, does not answer any more, though it is still plugged in; and then it does again
        plug("BASE", "base"); plugTarget()
        let s = state("BASE"), name = what == "silent" ? "BASE" : "T"
        check(s); copy(s, mountPoint("T")); safe(s)
        faults("hang 45000 \(mountPoint(name))")
        wait(Seen.hasLook ? 35 : 1)
        page("the disk does not answer", s)
        expect("not green any more", !Seen.green(s))
        expect("says which disk it is", Seen.lookNote(s).contains("“\(name)”没有回应"), Seen.lookNote(s))
        expect("no look as long as it does not", !Seen.asksToLook(s))
        faults()
        if Seen.hasLook { waitFor("the answer", 60) { !Seen.isGreenNow(s) } }
        page("it answers again", s)
        expect("green again by itself: nothing has changed", Seen.green(s), Seen.lookNote(s))

    case "filled":
        // a clip has a spot that the Mac cannot read, and one folder is refused: the read-out has the folder, and the whole clip
        faults("refuse 22 \(mountPoint("PROBLEMS"))/Win", "bad Volumes/PROBLEMS/clip.mov 4096 4096")
        plug("PROBLEMS", "problems")
        let s = state("PROBLEMS")
        check(s); copy(s)
        page("after the copy", s)
        same("damaged", s.damaged, 1)
        notSafe(s, "没读全")
        same("the page leads on by", follow(s), ["读出", "再看一眼"])
        page("read out", s)
        expect("says where the whole clip is", Seen.copyHead(s).contains("用那边的"), Seen.copyHead(s))
        expect("safe", Seen.green(s), "\(Seen.points(s))")
        allThere("problems")

    case "readout_bad":
        // one of the files that were read out is not what was read off the disk
        faults(threeRefused(), "flip target/DROP_Mac看不到的文件/Win1/w0.mov")
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); copy(s); readOut(s)
        page("one of them is wrong", s)
        expect("the title says it", Seen.readHead(s).contains("核对发现 1 个文件不对"), Seen.readHead(s))
        notSafe(s, "核对不对")
        faults(threeRefused())
        same("the page leads on by", follow(s), ["再读一次（跳过已读出的）", "再看一眼"])
        page("read again", s)
        expect("safe", Seen.green(s), "\(Seen.points(s))")
        allThere("drop")

    case "lookquit":
        // the app is gone in the middle of the last look
        plug("BASE", "base")
        let s = state("BASE")
        if phase == "start" {
            check(s); copy(s)
            faults("rawslow 150")
            Seen.startLook(s)
            waitFor("a part of it", 30) { s.check.isActive && s.check.phase == "" }
            crash()
        }
        page("opened again", s)
        expect("not green", !Seen.green(s))
        expect("the copy is there", s.copyJob?.state == .finished(0))
        safe(s)

    case "verifystop", "verifyquit":
        // a copy stopped in its verification, or cut off there
        plug("BASE", "base")
        let s = state("BASE")
        if phase != "later" {
            check(s)
            faults("slow target/BASE/ 700")
            start(s)
            waitFor("the check of the copies") { s.copyJob!.state != .verifying }
            waitFor("one of them") { s.copyJob!.verify.ok < 1 }
            if what == "verifyquit" { crash() }
            s.copyJob!.stop(); waitFor("stop") { s.copyJob!.isActive }
            faults()
            page("stopped", s)
            expect("not finished", s.copyJob!.state == .stopped)
        } else { wait(6); page("opened again", s) }
        notSafe(s, "没拷完")
        expect("no last look yet", !Seen.asksToLook(s))
        press("接着拷", s)
        page("gone on", s)
        same("copied again", s.copyJob!.copy.filesCopied, 0)
        safe(s)
        allThere("base")

    case "closed":
        // the person quits the app while one disk is copied and another one is read out
        if phase == "first" {
            faults(threeRefused())
            plug("DROP", "drop", uuid: uuidB)
            plug("BASE", "base")
            let d = state("DROP"), b = state("BASE")
            check(d); copy(d); check(b)
            faults(threeRefused(), "rawslow 100")
            d.step = 3
            d.startExtract(to: folder(R + "/target"))
            waitFor("a part of the read-out") { d.extractJob!.stats.files < 1 }
            faults(threeRefused(), "rawslow 2000", "slow Volumes/BASE/Day1/c.mov 3000")
            start(b)
            waitFor("a part of the copy") { b.copyJob!.copy.filesCopied < 1 }
            expect("both are at it", b.copyJob!.isActive && d.extractJob!.isActive)
            AppModel.shared.stopAll()
            return true
        }
        expect("nothing goes on unseen", readers() == 0)
        faults(threeRefused())
        plug("DROP", "drop", uuid: uuidB)
        plug("BASE", "base")
        let d = state("DROP"), b = state("BASE")
        page("the copy on another day", b)
        page("the read-out on another day", d)
        expect("the copy was stopped, it did not break off", Seen.copyHead(b).contains("停在这里了"), Seen.copyHead(b))
        same("the list of disks tells both", [b.status, d.status], ["没拷完", "没读完"])
        expect("the read-out too", Seen.readHead(d).contains("停在这里了"), Seen.readHead(d))
        expect("says how much there is", !Seen.amount(b).isEmpty && !Seen.amount(d, readOut: true).isEmpty, "\(Seen.amount(b)) \(Seen.amount(d, readOut: true))")
        if let j = b.copyJob {
            func time() -> String { CopyStory(job: j, state: b).resultBadges.last?.text ?? "" }
            let t = time()
            wait(2)
            same("the time that it took", time(), t)
        }
        press("接着拷", b); press("接着读", d)
        page("the copy gone on", b)
        page("the read-out gone on", d)
        expect("neither began anew", (b.copyJob?.copy.filesSkipped ?? 0) > 0 && (d.extractJob?.stats.alreadyThere ?? 0) > 0)
        safe(b); safe(d)
        allThere("base"); allThere("drop")

    case "readquit":
        // the app is gone in the middle of the read-out: the program that reads, started as administrator, does not end with it
        let locked = Seen.canAskForPassword("yes") ? "locked" : ""
        if phase == "start" {
            faults(locked, threeRefused())
            plug("DROP", "drop")
            let s = state("DROP")
            check(s); copy(s)
            faults(locked, threeRefused(), "rawslow 100")
            s.step = 3
            s.startExtract(to: folder(R + "/target"))
            waitFor("a part of it", 120) { s.extractJob!.stats.files < 2 }
            faults(locked, threeRefused(), "rawslow 5000")
            expect("the rest is still to be read", s.extractJob!.stats.files < 12, "\(s.extractJob!.stats)")
            crash()
        }
        wait(3)
        same("it has ended by itself", readers(), 0)
        plug("DROP", "drop")
        let s = state("DROP")
        page("opened again", s)
        expect("the read-out is there, as one that is not finished", Seen.readHead(s).contains("没读完"), Seen.readHead(s))
        notSafe(s, "没读出")
        wait(4)                                                            // the person has read that
        faults(locked, threeRefused())
        press("接着读", s)
        page("gone on", s)
        expect("what was there is not read again", (s.extractJob?.stats.alreadyThere ?? 0) >= 2, "\(s.extractJob.map { "\($0.stats)" } ?? "none")")
        safe(s)
        allThere("drop")

    case "resume":
        // everything is done; the next day the app shows the same again, and asks for one look at the disk
        faults(threeRefused())
        plug("DROP", "drop")
        let s = state("DROP")
        let notes = R + "/first_day.txt"
        func all() -> String { [Seen.copyHead(s), Seen.readHead(s), "\(s.copyJob.map { CopyStory(job: $0, state: s).resultBadges.map { $0.text } } ?? [])",
                                "\(s.extractJob.map { ReadOutStory(job: $0, state: s).badges.map { $0.text } } ?? [])", "\(s.route)", "\(s.lacking)"].joined(separator: "\n") }
        if phase == "first" {
            check(s); copy(s, trash: false); readOut(s); safe(s)
            try! all().write(toFile: notes, atomically: true, encoding: .utf8)
            page("the first day", s)
            return true
        }
        page("the next day", s)
        same("the page says the same", all(), (try? String(contentsOfFile: notes, encoding: .utf8)) ?? "")
        let today = nowText().prefix(11)
        expect("and when that was", Seen.days(s).count == 2 && Seen.days(s).allSatisfy { $0.hasPrefix(today) }, "\(Seen.days(s))")
        expect("nobody knows what was done with the disk since", !Seen.green(s))
        same("the choice about the Trash", s.copyJob?.trash, false)
        expect("the report is there", s.report != nil)
        expect("the lists can be opened", Seen.copyButtons(s).contains { $0.hasPrefix("看") }, "\(Seen.copyButtons(s))")
        same("the page leads on by", follow(s), ["再看一眼"])
        expect("safe", Seen.green(s))

    case "changed_since":
        // everything is done; the next day a clip was replaced on another computer
        plug("BASE", phase == "first" ? "base" : "swapped")
        let s = state("BASE")
        if phase == "first" { check(s); copy(s); safe(s); become("BASE", "swapped"); return true }
        page("the next day", s)
        expect("not green", !Seen.green(s))
        Seen.look(s)
        notSafe(s, "盘上又变过")
        follow(s)
        expect("safe now", Seen.green(s))
        allThere("swapped")

    case "awaystart":
        // the disk with the copy is not plugged in when the app starts
        if phase == "first" {
            plug("BASE", "base"); plugTarget()
            let s = state("BASE")
            check(s); copy(s, mountPoint("T")); safe(s)
            unplug("T")
            page("the disk with the copy is taken away", s)
            expect("not green without it", !Seen.green(s))
            notSafe(s, "没接上")
            return true
        }
        plug("BASE", "base")
        let s = state("BASE")
        page("only the disk itself", s)
        expect("the copy is on the page", s.copyJob?.state == .finished(0))
        notSafe(s, "没接上")
        expect("not said to be lost", !Seen.points(s).contains { $0.contains("不在") }, "\(Seen.points(s))")
        plugTarget()
        page("the other one too", s)
        safe(s)

    case "targetrenamed":
        // the disk with the copies comes back under another name
        plug("BASE", "base", used: 4_300_000)
        plugTarget()
        let s = state("BASE")
        check(s)
        faults("slow Volumes/BASE/Day1/c.mov 4000")
        start(s, mountPoint("T"))
        stopCopy(s, with: ["a.mov", "b.mov"], in: mountPoint("T") + "/BASE")
        faults()
        unplug("T")
        plugTarget("T 1")
        page("the target has another name", s)
        expect("the copy is where it is now", s.copyJob!.destination == mountPoint("T 1") + "/BASE", s.copyJob!.destination)
        press("接着拷", s)
        page("gone on", s)
        expect("what was there was not copied again", s.copyJob!.copy.filesSkipped >= 2, "\(s.copyJob!.copy)")
        safe(s)
        allThere("base", [mountPoint("T 1")])

    case "nokey":
        // a report of an older version, without a key
        if phase == "first" { plug("BASE", "base"); check(state("BASE")); return true }
        let dir = AppPaths.reports.path
        for f in names(dir) where f.hasSuffix(".json") {
            let u = URL(fileURLWithPath: dir + "/" + f)
            var o = try! JSONSerialization.jsonObject(with: Data(contentsOf: u)) as! [String: Any]
            expect("it had one", o.removeValue(forKey: "contentKey") != nil)
            try! JSONSerialization.data(withJSONObject: o).write(to: u)
        }
        plug("BASE", "base")
        let s = state("BASE")
        page("with the report of an older version", s)
        follow(s)
        page("the page followed", s)
        expect("safe in the end", Seen.green(s), "\(Seen.points(s))")
        allThere("base")

    case "reportgone":
        // the person has tidied up the reports
        plug("BASE", "base")
        let s = state("BASE")
        check(s)
        _ = folder(R + "/tidied")
        for f in names(AppPaths.reports.path) { precondition(rename(AppPaths.reports.path + "/" + f, R + "/tidied/" + f) == 0) }
        copy(s)
        page("copied without the file of the report", s)
        same("copy", s.copyJob!.state, .finished(0))
        safe(s)

    case "password":
        // reading the disk directly needs the password: not typed at first
        guard Seen.canAskForPassword("no") else { print("   (not for this version)"); return true }
        faults("locked")
        plug("BASE", "base")
        let s = state("BASE")
        expect("the page says that it will ask", Seen.needsPassword(s))
        check(s)
        page("the password was not typed", s)
        expect("says so", { if case .failed(let m) = s.check.state { return m.contains("没有输入密码") }; return false }(), "\(s.check.state)")
        expect("no report", s.report == nil)
        _ = Seen.canAskForPassword("yes")
        check(s)
        expect("a report now", s.report != nil, "\(s.check.state)")
        copy(s)
        _ = Seen.canAskForPassword("no")
        Seen.look(s)
        page("not typed for the last look", s)
        expect("not green", !Seen.green(s))
        expect("says so in its place", Seen.lookNote(s).contains("没有输入密码"), Seen.lookNote(s))
        expect("can look again", Seen.asksToLook(s))
        _ = Seen.canAskForPassword("yes")
        Seen.look(s)
        page("typed", s)
        expect("green", Seen.green(s), "\(Seen.points(s)) \(s.check.state)")

    case "renamecopy":
        // the person gives the disk another name in Finder in the middle of the copy
        plug("PULL", "pull")
        let s = state("PULL")
        check(s)
        AppModel.shared.selection = Seen.item(s)
        faults("slow /big.mov 250")
        start(s)
        waitFor("a part of the large file") { s.copyJob!.copy.bytesCopied < 8_000_000 }
        let first = s.copyJob!
        renameDisk("PULL", "PULL film")
        page("renamed", s)
        same("the page has the new name", s.volume.name, "PULL film")
        waitFor("the copier to end", 60) { first.isActive }
        faults()
        waitFor("what goes on by itself", 120) { if case .finished? = Seen.find("PULL film")?.copyJob?.state { return false }; return true }
        page("gone on by itself", s)
        same("the copy", s.copyJob!.state, .finished(0))
        same("in the target", names(R + "/target"), ["PULL", "PULL_拷贝记录"])
        safe(s)
        allThere("pull")

    case "deleted":
        // a file could not be read; the person deletes it from the disk, and says so
        faults("refuse 5 \(mountPoint("DAYTWO"))/a_bad.mov")
        plug("DAYTWO", "day2")
        let s = state("DAYTWO")
        check(s); copy(s)
        page("one could not be read", s)
        same("lacking", s.lacking, 1)
        faults()
        become("DAYTWO", "day2less", more: -4 * Int64(cluster))
        looksAgain()
        s.copyAgain(s.copyJob!); waitFor("copy") { s.copyJob!.isActive }
        page("it is not on the disk any more", s)
        expect("in the list", list(s.copyJob!.logDir, "copy").contains("GONE_UNCOPIED×1"), "\(list(s.copyJob!.logDir, "copy"))")
        notSafe(s, "现在盘上没有了")
        expect("not sent to the read-out, which cannot get it either", s.next(after: 2) == nil, "\(String(describing: s.next(after: 2)))")
        same("the thing to do is to look at the list", Seen.mainButton(s), "看问题清单")
        Seen.pictureOfList(s, "list_deleted.png")
        expect("the person says: I deleted it", Seen.forgetGone(s))
        page("copied again", s)
        same("not in the list any more", list(s.copyJob!.logDir, "copy"), [])
        follow(s)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("day2less")

    case "settled":
        // what the person has looked at stays settled for the disk as it is, over a new start; not when the disk has changed
        faults("refuse 22 \(mountPoint("ORPHAN"))/Day3")
        plug("ORPHAN", "orphan")
        let s = state("ORPHAN")
        if phase == "first" {
            check(s); copy(s)
            if s.readOut == .needed { readOut(s) }
            expect("the person has looked", Seen.setAside(s))
            safe(s)
            return true
        }
        page("the next day", s)
        same("still settled", Seen.points(s), [])
        safe(s)

    case "nouuid":
        // a disk without a number to know it by
        plug("BASE", "base", uuid: "")
        let s = state("BASE")
        check(s); copy(s); safe(s)
        unplug("BASE")
        expect("its page stays", Seen.find("BASE")?.copyJob?.state == .finished(0))
        plug("BASE", "base", uuid: "")
        let t = state("BASE")
        expect("and is there again with it", t === s && t.copyJob?.state == .finished(0))
        safe(t)
        same("nothing is kept of it in the app's folder", names(AppPaths.support.appendingPathComponent("硬盘记录").path), [])

    case "nouuid_renamed":
        // the same, and the person gives it another name in the middle of the copy: the copier cannot know that it is the same disk
        plug("PULL", "pull", uuid: "")
        let s = state("PULL")
        check(s)
        faults("slow /big.mov 250")
        start(s)
        waitFor("a part of the large file") { s.copyJob!.copy.bytesCopied < 8_000_000 }
        renameDisk("PULL", "PULL film")
        waitFor("a word about it", 30) { s.copyJob!.isActive && !Seen.hint(s).contains("换了名字") }
        page("renamed", s)
        expect("says what to do", Seen.hint(s).contains("先点“停下”"), Seen.hint(s))
        s.copyJob!.stop(); waitFor("stop") { s.copyJob!.isActive }
        faults()
        press("接着拷", s)
        page("gone on", s)
        same("the copy", s.copyJob!.state, .finished(0))
        same("in the target", names(R + "/target"), ["PULL", "PULL_拷贝记录"])
        safe(s); allThere("pull")

    case "twins":
        // two disks with one number: one was made from the other, block by block
        plug("BASE", "base")
        let a = state("BASE")
        check(a); copy(a); safe(a)
        plug("BASE 1", "later")
        let b = state("BASE 1")
        page("the second one", b)
        expect("each has a page of its own", a !== b && a.volume.name == "BASE" && b.volume.name == "BASE 1", "\(a.volume.name) \(b.volume.name)")
        expect("the copy of one is not taken for the other's", b.copyJob == nil)
        expect("the first one is as it was", a.copyJob?.state == .finished(0) && Seen.isHere(a))

    case "elsewhere":
        // copied to one place, then to another one: the page is about the last one
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s, R + "/one"); safe(s)
        expect("another folder can be chosen", Seen.canChooseFolder(s))
        copy(s, R + "/two")
        same("the page is about", s.copyJob!.destination, R + "/two/BASE")
        safe(s)
        allThere("base", [R + "/two"])
        same("the first one is untouched", missing("base", [R + "/one"]), [])

    default: return false
    }
    return true
}
