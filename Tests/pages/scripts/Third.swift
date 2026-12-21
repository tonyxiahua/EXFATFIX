import SwiftUI
import AppKit
import ExFATCore

/// What a reader of the new pages found: where 「拷出来」 said more than is known, or left somebody without a way on.
@MainActor func third() -> Bool {
    let T = mountPoint("T")
    func refused(_ disk: String = "DROP") -> String { (0 ..< 3).map { "refuse 22 \(mountPoint(disk))/Win\($0)" }.joined(separator: "\n") }
    func title(_ s: VolumeState) -> String { Seen.savePage(s).title }
    func says(_ s: VolumeState, _ part: String) { _ = Seen.savePage(s); expect("the page says: " + part, Seen.text(s).contains(part), Seen.text(s)) }
    func saysNot(_ s: VolumeState, _ part: String) { _ = Seen.savePage(s); expect("the page does not say: " + part, !Seen.text(s).contains(part), Seen.text(s)) }
    func offers(_ s: VolumeState, _ names: String...) { _ = Seen.savePage(s); for n in names { expect("it offers “\(n)”", Seen.offers(s, n), Seen.text(s)) } }
    /// Everything, as the button “开始拷” does it.
    func save(_ s: VolumeState, _ to: String = R + "/target", waits: Bool = true) {
        s.step = 2
        let f = folder(to)
        s.save(to: f, at: CopyJob.place(in: f, source: s.volume), mode: .full, trash: true)
        if waits { waitFor("both parts") { s.isBusy } }
    }

    switch what {
    case "u_unchecked":
        // copied without a check, and the Mac could not read three folders
        faults(refused())
        plug("DROP", "drop")
        let s = state("DROP")
        copy(s)
        page("copied without a check", s)
        saysNot(s, "都拷好了"); says(s, "还没体检")
        offers(s, "开始体检", "再试没拷好的", "换个地方拷")
        expect("no tick", s.mark(.save) != .done, "\(s.mark(.save))")
        expect("the check is the thing to do", press("开始体检", s))
        page("then checked", s)
        says(s, "还差 12 个")
        _ = Seen.savePage(s)
        expect("and the rest can be read out from here", press("读出来", s))
        same("now all is there", title(s), "都拷好了，逐个核对过")
        safe(s); allThere("drop")

    case "u_recheck":
        // a copy that lacks something, and the check is being made once more meanwhile
        faults(refused())
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); copy(s)
        faults(refused(), "rawslow 60")
        s.startCheck()
        wait(0.5)
        expect("(the check is under way)", s.check.isActive)
        page("while it is checked again", s)
        saysNot(s, "都拷好了，逐个核对过"); says(s, "还差 12 个")
        expect("no tick", s.mark(.save) != .done, "\(s.mark(.save))")
        waitFor("check") { s.check.isActive }
        faults(refused())
        readOut(s)
        // (and now with nothing left to do)
        faults(refused(), "rawslow 60")
        s.startCheck()
        wait(0.5)
        page("all is there, and it is checked again", s)
        offers(s, "看体检进度")
        waitFor("check") { s.check.isActive }

    case "u_lookat":
        // what was read out leaves something to the person
        plug("CARD", "entrybad")
        let s = state("CARD")
        check(s); copy(s); readOut(s)
        page("read out, with something to look at", s)
        same("the title says it", title(s), "拷完了，还有一件事要你看")
        same("no tick yet", s.mark(.save), .partly)
        expect("and the list opens there", Seen.shown(s).rows.contains { r in r.title.contains("打开看看") && r.buttons.map { $0.title } == ["看清单", "看过了"] }, Seen.text(s))
        expect("there is something in that list", !Seen.readList(s).groups.isEmpty)
        expect("the person has looked", press("看过了", s))
        page("the person has looked", s)
        same("now all is there", title(s), "都拷好了，逐个核对过")
        same("and the tick", s.mark(.save), .done)
        safe(s); allThere("entrybad")

    case "u_elsewhere":
        // a copy that is as it should be: it can be run again, and be made once more somewhere else
        plug("BASE", "base"); plugTarget()
        let s = state("BASE")
        check(s); copy(s, T)
        page("copied", s)
        same("all is there", title(s), "都拷好了，逐个核对过")
        offers(s, "再拷一次（拷过的跳过）", "换个地方拷")
        // somewhere else: not the same place is put forward
        plugTarget("U", uuid: uuidU)
        let t = Targets(), all = AppModel.shared.disks.filter { $0.isHere }.map { $0.volume }
        func looked() { waitFor("the look at the disks", 60) { t.options.contains { $0.look.answer == nil } } }
        t.update(s, volumes: all); looked()
        same("the copy that is there is put forward", t.chosen?.id, T)
        t.leave(T)
        same("somewhere else: the other disk is", t.chosen?.id, mountPoint("U"))
        t.pick(t.options.first { $0.id == T }!)
        same("but the old one can be picked", t.chosen?.id, T)
        unplug("U"); looksAgain()
        // its disk is away: it cannot be run again, but be made somewhere else
        unplug("T"); looksAgain()
        page("the disk with the copy is away", s)
        says(s, "放拷贝的盘“T”没接上"); offers(s, "换个地方拷")
        plugTarget("U", uuid: uuidU)
        copy(s, mountPoint("U"))
        page("copied to another disk", s)
        safe(s); allThere("base", [mountPoint("U")])

    case "u_fat":
        // the disk with the copy cannot have big files
        faults(refused())
        plug("DROP", "drop"); plug("T", "-", uuid: uuidT, used: 0, size: 1_000_000_000_000, fs: "msdos")
        let s = state("DROP")
        check(s); copy(s, T)
        page("copied to a disk with FAT32", s)
        says(s, "“T”放不下 4 GB 以上的文件"); offers(s, "换个地方拷")

    case "u_checkfails":
        // the check is made once more, and does not come to its end
        plug("BASE", "base")
        let s = state("BASE")
        check(s)
        s.go(.check)
        let before = Seen.shown(s).title
        faults("dead 6 2")
        check(s)
        page("the second check failed", s)
        s.go(.check)
        print("   state:", s.check.state)
        expect("the page of the check says so", Seen.text(s).contains("体检没做成") || Seen.text(s).contains("没看完"), Seen.text(s))
        expect("and shows what was found before, with its day", Seen.shown(s).title == before && Seen.text(s).contains("下面是上一次看到的"), Seen.text(s))
        expect("it can be tried again", Seen.offers(s, "再试一次"), Seen.text(s))
        faults("rawslow 60")
        s.startCheck(); wait(0.6)
        s.check.stop(); waitFor("stop") { s.check.isActive }
        page("the third one was stopped", s)
        s.go(.check)
        expect("says so", Seen.text(s).contains("停下了：还没看完"), Seen.text(s))
        faults()
        expect("again", press("再试一次", s))
        s.go(.check)
        expect("nothing of that is left", !Seen.text(s).contains("停下了") && !Seen.text(s).contains("上一次看到的"), Seen.text(s))

    case "u_read_moved":
        // what was read out was moved away; put back; and its disk erased
        let U = mountPoint("U")
        faults(refused())
        plug("DROP", "drop"); plugTarget(); plugTarget("U", uuid: uuidU)
        let s = state("DROP")
        check(s); readOut(s, U); copy(s, T)
        page("read out first, then copied", s)
        same("all is there", title(s), "都拷好了，逐个核对过")
        let at = s.extractJob!.destination, aside = folder(U + "/elsewhere").path + "/x"
        withoutFaults { precondition(rename(at, aside) == 0) }
        looksAgain()
        page("what was read out is gone", s)
        says(s, "读出的文件不在原来的地方了"); says(s, "那 12 个文件，拷贝里没有")
        expect("no tick", s.mark(.save) != .done, "\(s.mark(.save))")
        offers(s, "再读一次", "换个地方拷")
        withoutFaults { precondition(rename(aside, at) == 0) }
        looksAgain()
        page("it was put back", s)
        same("all is there again", title(s), "都拷好了，逐个核对过")
        unplug("U")
        plug("U", "-", uuid: "EEEEEEEE-5555-4555-8555-EEEEEEEEEEEE", used: 0, size: 24_000_000_000_000, fs: "hfs")
        looksAgain()
        page("its disk was erased", s)
        says(s, "被抹掉过"); says(s, "那 12 个文件，拷贝里没有")
        offers(s, "换个地方拷")
        expect("it can be read once more", Seen.offers(s, "选个文件夹") || Seen.offers(s, "换个地方读") || Seen.offers(s, "再读一次"), Seen.text(s))
        s.startExtract(to: folder(mountPoint("U"))); waitFor("read-out") { s.extractJob!.isActive }
        page("read out once more", s)
        same("all is there", title(s), "都拷好了，逐个核对过")
        safe(s); allThere("drop", [T, mountPoint("U")])

    case "u_read_away":
        // what was read out is on another disk, and that is not plugged in
        let U = mountPoint("U")
        faults(refused())
        plug("DROP", "drop"); plugTarget(); plugTarget("U", uuid: uuidU)
        let s = state("DROP")
        check(s); copy(s, T); readOut(s, U)
        page("all is there, on two disks", s)
        says(s, "“T”和“U”")
        unplug("U"); looksAgain()
        page("one of them is away", s)
        says(s, "放读出文件的盘“U”没接上")
        // files have gone from what was read out
        plugTarget("U", uuid: uuidU); looksAgain()
        let top = s.extractJob!.destination, one = (fm.subpaths(atPath: top) ?? []).sorted().first { $0.hasSuffix(".mov") }!
        withoutFaults { precondition(rename(top + "/" + one, folder(U + "/aside").path + "/y") == 0) }
        looksAgain()
        page("one file of it is gone", s)
        says(s, "少了 1 个文件：" + one); offers(s, "看过了", "再读一次")
        expect("the person has looked", press("看过了", s))
        page("the person took it", s)
        expect("not asked any more", !Seen.offers(s, "看过了"), Seen.text(s))
        safe(s)

    case "u_refused":
        // no password for the first part: the rest is copied first
        guard Seen.canAskForPassword("yes") else { return true }
        faults("locked", refused())
        plug("DROP", "drop")
        let s = state("DROP")
        check(s)
        _ = Seen.canAskForPassword("no")
        save(s)
        page("no password was typed", s)
        says(s, "没输密码，还没开始"); says(s, "12 个")
        offers(s, "再输一次密码", "先拷其余的", "换个地方拷")
        expect("the rest first", press("先拷其余的", s))
        page("the rest is copied", s)
        same("the title says how many are still only on the disk", title(s), "Mac 看得到的都拷好了，还差 12 个")
        offers(s, "读出来", "再试没拷好的", "换个地方拷")
        _ = Seen.canAskForPassword("yes")
        expect("read out now", press("读出来", s))
        page("all is there", s)
        same("all is there", title(s), "都拷好了，逐个核对过")
        safe(s); allThere("drop")

    case "u_part1":
        // both parts, and the Mac does not give one more file: how many are still only on the disk?
        faults(refused(), "refuse 13 \(mountPoint("DROP"))/Day00/a.mov")
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); save(s)
        page("both parts are done, one file is lacking", s)
        same("the copy lacks, with the three folders", s.lacking, 16)
        same("but only one is nowhere else", s.onlyThere, 1)
        same("the title says one", title(s), "拷完了，还差 1 项")
        saysNot(s, "12 个")
        expect("read out, too", press("读出来", s))
        page("that one was read out, too", s)
        same("all is there", title(s), "都拷好了，逐个核对过")
        safe(s); allThere("drop")

    case "u_files":
        // the check of files: some were gone before it was their turn
        var n = MediaCheckStats()
        n.filesTotal = 100; n.filesDone = 97; n.byStatus = ["ok": 94, MediaStatus.unreadable.rawValue: 3]
        func report(_ n: MediaCheckStats, stopped: Bool = false, lost: Bool = false) -> MediaCheckReport {
            let stats = String(decoding: try! JSONEncoder().encode(n), as: UTF8.self)
            let text = "{\"version\":\"\",\"roots\":[\"/x\"],\"deep\":false,\"startedAt\":0,\"finishedAt\":0,\"stopped\":\(stopped),\"stats\":\(stats),\"findings\":[],\"lostDisk\":\(lost)}"
            return try! JSONDecoder().decode(MediaCheckReport.self, from: Data(text.utf8))
        }
        same("that it is not complete comes first", MediaCheckView.title(report(n)), "没查完：还有 3 个没看到")
        n.filesDone = 100
        same("then what is wrong", MediaCheckView.title(report(n)), "3 个文件有问题")
        n.byStatus = ["ok": 100]
        same("or that nothing is", MediaCheckView.title(report(n)), "没发现有问题的文件")
        expect("a stopped one is never fine", !MediaCheckView.title(report(n, stopped: true)).contains("没发现"))
        expect("nor one whose disk went away", !MediaCheckView.title(report(n, lost: true)).contains("没发现"))

    case "u_quit", "u_quit_renamed":
        // the app is gone in the middle of the first part; another day the rest is still to come
        plug("DROP", "drop"); plugTarget(phase == "first" || what == "u_quit" ? "T" : "T2")
        faults(refused(), phase == "first" ? "rawslow 150" : "")
        let s = state("DROP")
        if phase == "first" {
            check(s)
            save(s, T, waits: false)
            waitFor("the first files") { (s.extractJob?.stats.files ?? 0) < 2 && s.extractJob?.isActive == true }
            expect("(in the middle of it)", s.extractJob!.isActive && s.nextCopy != nil, "\(s.extractJob!.state)")
            KeptDisk.allWritten()
            killTools()
            crash()
        }
        looksAgain(); wait(1)
        page("another day", s)
        expect("the second part is not forgotten", s.nextCopy != nil)
        says(s, "停在这里了"); offers(s, "接着读", "先拷其余的", "换个地方拷")
        expect("goes on", press("接着读", s))
        waitFor("both parts") { s.isBusy }
        page("both parts are done", s)
        expect("the copy began by itself", s.copyJob?.isFinished == true, "\(String(describing: s.copyJob?.state))")
        same("all is there", title(s), "都拷好了，逐个核对过")
        safe(s); allThere("drop", [mountPoint(what == "u_quit" ? "T" : "T2")])
        expect("nothing is kept of it", KeptDisk.load(s.id)?.next == nil)

    case "u_between":
        // the disk comes off when the first part is just being checked: the second one waits for it
        faults(refused(), "slow target/DROP_Mac 300")
        plug("DROP", "drop")
        let s = state("DROP")
        check(s)
        save(s, waits: false)
        waitFor("the check of what was read out") { s.extractJob!.state != .verifying }
        unplug("DROP")
        waitFor("the first part") { s.extractJob!.isActive }
        faults(refused())
        page("the first part is done, the disk is away", s)
        expect("the second one is still to come", s.nextCopy != nil && s.copyJob == nil)
        says(s, "第 1 段做完了")
        plug("DROP", "drop"); looksAgain()
        page("the disk is back", s)
        expect("goes on", press("接着拷", s))
        page("both parts are done", s)
        same("all is there", title(s), "都拷好了，逐个核对过")
        safe(s); allThere("drop")

    case "u_stopped":
        // a good copy, and a second one to another disk is stopped
        faults("slow Volumes/BASE/ 300")
        plug("BASE", "base"); plugTarget(); plugTarget("U", uuid: uuidU)
        let s = state("BASE")
        check(s); faults(); copy(s, T)
        faults("slow Volumes/BASE/ 700")
        start(s, mountPoint("U"))
        waitFor("a file of it") { s.copyJob!.isActive && s.copyJob!.copy.filesCopied < 1 }
        s.copyJob!.stop(); waitFor("stop") { s.copyJob!.isActive }
        faults()
        page("the second copy was stopped", s)
        expect("the first one still counts", s.copyDone && s.basis !== s.copyJob)
        says(s, "停在这里了"); says(s, "“T”上有一份完整的拷贝"); offers(s, "接着拷", "换格式", "换个地方拷")
        expect("and it can go on", press("接着拷", s))
        page("the second copy is done, too", s)
        same("all is there", title(s), "都拷好了，逐个核对过")
        safe(s); allThere("base", [mountPoint("U")])

    case "u_partlyseen":
        // the check did not see all of the disk: what it saw is copied
        let off = offsets("drop")
        faults(refused(), off.map { "raw 5 \($0) 262144" }.joined(separator: "\n"))
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); copy(s)
        page("checked in part, and copied", s)
        saysNot(s, "都拷好了，逐个核对过")
        expect("no tick", s.mark(.save) != .done, "\(s.mark(.save))")
        faults(refused())
        _ = Seen.savePage(s)
        if press("读出来", s) {
            page("read out", s)
            expect("says that something may be lacking", title(s) != "都拷好了，逐个核对过", title(s))
            offers(s, "再体检一次")
            same("not a whole tick", s.mark(.save), .partly)
            expect("check again", press("再体检一次", s))
            page("checked again", s)
            follow(s)
            same("now all is there", title(s), "都拷好了，逐个核对过")
            expect("safe now", Seen.green(s), "\(Seen.points(s))")
            allThere("drop")
        }

    default: return false
    }
    return true
}
