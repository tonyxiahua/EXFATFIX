import SwiftUI
import AppKit
import ExFATCore

/// What a second reader found: copies that lack something nobody can read out, that are not what they were any more, or that are another
/// disk's; a disk that is worked on after the last look; what else goes with a disk that is erased; notes that were damaged or tidied away.
@MainActor func second() -> Bool {
    let T = mountPoint("T")
    func size(_ p: String) -> Int { ((try? fm.attributesOfItem(atPath: p))?[.size] as? Int) ?? -1 }
    func short(_ p: String?) -> String { (p ?? "-").replacingOccurrences(of: R, with: "…") }
    /// Out of the way, by somebody who tidies up.
    @discardableResult func aside(_ p: String) -> String {
        _ = folder(R + "/aside")
        let to = R + "/aside/\(UUID().uuidString)_" + (p as NSString).lastPathComponent
        withoutFaults { precondition(rename(p, to) == 0, "cannot move \(p)") }
        return to
    }
    func refused(_ disk: String = "DROP") -> String { (0 ..< 3).map { "refuse 22 \(mountPoint(disk))/Win\($0)" }.joined(separator: "\n") }
    /// What the page puts forward, step after step.
    func leads(_ s: VolumeState, _ by: [String], _ to: String = R + "/target") { same("the page leads on by", follow(s, to), by) }
    func settle(_ s: VolumeState, _ what: String) { expect("the person has looked: " + what, Seen.settle(s, what), "\(Seen.points(s))") }
    /// Nothing is open.  (The last look may still count.)
    func fine(_ s: VolumeState) {
        same("nothing open", Seen.points(s), [])
        if Seen.asksToLook(s) { Seen.look(s) }
        expect("safe to format", Seen.green(s), "\(Seen.points(s)) \(Seen.lookNote(s))")
    }
    func reports() -> [String] { names(AppPaths.reports.path).filter { $0.hasSuffix(".json") }.sorted() }
    /// The green page says this of files whose content is not the disk's, or not whole, and names this one.
    func says(_ s: VolumeState, _ text: String, _ file: String) {
        expect("the green page says: " + text, Seen.lostBefore(s).contains(text), "“\(Seen.lostBefore(s))”")
        expect("and names \(file)", Seen.lostNames(s).contains(file), "\(Seen.lostNames(s))")
    }

    switch what {

    // MARK: what nobody can read out

    case "k_half":
        // a large film is half copied when the person stops; the person throws it away on the disk, and copies the rest
        plug("PULL", phase == "first" ? "pull" : "pullless", used: phase == "first" ? 104_857_600 : 104_857_600 - 344 * cluster)
        let s = state("PULL")
        if phase != "first" {
            page("the next day", s)
            safe(s)
            return true
        }
        check(s)
        faults("slow /big.mov 250")
        start(s)
        waitFor("a part of the large file") { s.copyJob!.copy.bytesCopied < 24_000_000 }
        s.copyJob!.stop(); waitFor("stop") { s.copyJob!.isActive }
        faults()
        become("PULL", "pullless", more: -344 * Int64(cluster))
        looksAgain()
        press("接着拷", s)
        page("gone on without it", s)
        expect("step 2 says what became of it", Seen.copyHead(s).contains("现在盘上没有了"), Seen.copyHead(s))
        notSafe(s, "big.mov")
        leads(s, ["看问题清单"])
        expect("no read-out, with a password, for nothing", s.extractJob == nil, Seen.readHead(s))
        expect("nor does step 3 say that nothing was left out", !Seen.readHead(s).contains("漏拷"), Seen.readHead(s))
        expect("not green without a word about the half film", !Seen.green(s))
        Seen.pictureOfList(s, "list_half.png")
        expect("the person says: I deleted it", Seen.forgetGone(s))
        page("copied again without it", s)
        expect("step 2 does not ask any more", Seen.copyHead(s).hasPrefix("拷好了"), Seen.copyHead(s))
        follow(s)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("pullless")

    case "k_gone_two", "k_gone_once":
        // a clip could not be read, and a film is half copied; then both are deleted on the disk: the person is asked once, about both.
        // (once: the film could not be read either at first; the copier calls it something else after the person has answered)
        let isOnce = what == "k_gone_once", bad = "refuse 5 \(mountPoint("PULL"))/"
        plug("PULL", isOnce ? "pull" : "pullless")
        let s = state("PULL")
        check(s)
        faults(bad + "m1.mov", bad + "big.mov")
        copy(s)
        if !isOnce { become("PULL", "pull", more: 344 * Int64(cluster)); looksAgain() }
        faults(bad + "m1.mov", "slow /big.mov 250")
        s.copyAgain(s.copyJob!)
        waitFor("a part of the large file") { !(s.copyJob!.copy.bytesCopied > 2_000_000 && s.copyJob!.copy.bytesCopied < 60_000_000) }
        s.copyJob!.stop(); waitFor("stop") { s.copyJob!.isActive }
        faults()
        become("PULL", "pullfew", more: -347 * Int64(cluster))
        looksAgain()
        press("接着拷", s)
        page("gone on without them", s)
        notSafe(s, "big.mov")
        expect("step 2 says how many", Seen.copyHead(s).contains("有 2 个以前没拷到"), Seen.copyHead(s))
        same("one question, about both", Seen.askedAbout(s), [(isOnce ? "以前没拷到" : "以前没拷到或没拷全") + "，现在盘上没有了×2"])
        Seen.pictureOfList(s, "list_both.png")
        expect("the person says: I deleted them", Seen.forgetGone(s))
        page("copied again without them", s)
        expect("step 2 does not ask any more", Seen.copyHead(s).hasPrefix("拷好了"), Seen.copyHead(s))
        follow(s)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("pullfew")

    case "half_words":
        // a large film had only just been begun when the copier was stopped, and is gone from the disk now: the copier may write that down as a note
        // about what is left of it.  It has the same word for things that nobody misses
        let d = folder(R + "/list")
        func wrong(_ why: String) -> [String] {
            try! Data("kind\tdetail\trelpath\nhalf_left\t\(why)\tbig.mov\n".utf8).write(to: d.appendingPathComponent("copy.problems.tsv"))
            return JobProblems(logDir: d.path, tag: "copy").groups.filter { !$0.isNote }.flatMap { $0.rows.map { $0.path } }
        }
        let left = "拷到的那一部分（25.2 MB）是拷贝里的 big.mov.exfatdoctor_partial，用不着的话可以删掉"
        same("gone, with a part of it in the copy", wrong("上次没拷完，这次原盘上没有它了；" + left), ["big.mov"])
        same("left out on purpose", wrong("上次拷到一半，这次不拷它；" + left), [])
        same("copied under another name", wrong("原盘上它改了名，按新名字拷全了；拷贝里有以前拷的一份，不完整：用不着的话可以删掉"), [])
        same("left by another program", wrong("rescue_copy.py 没拷完时留下的 big.mov.partial（25.2 MB）：已经用不着了，可以删掉"), [])

    case "closed_since":
        // the check of the copy has found one file gone and one spoiled in a folder that the Mac does not open any more, and one spoiled elsewhere:
        // only the last one can be copied once more
        let d = folder(R + "/list")
        func put(_ name: String, _ lines: [String]) { try! Data((lines.joined(separator: "\n") + "\n").utf8).write(to: d.appendingPathComponent(name)) }
        put("copy.problems.tsv", ["kind\tdetail\trelpath", "DIR_UNREADABLE\t系统不给读（EINVAL）\tDay07"])
        put("copy_verify.verified.tsv", ["status\tbytes\tsha256\tdst_relpath\tmanifest_line\tnote", "MISSING\t5\t-\tDay07/a.mov\t2\t-", "MISMATCH\t5\t-\tDay07/b.mov\t3\t-",
                                            "MISMATCH\t5\t-\tDay08/c.mov\t4\t-"])
        func problems() -> [JobProblems.Group] { JobProblems(logDir: d.path, tag: "copy").groups.filter { !$0.isNote } }
        func wrong() -> [String] { problems().filter { $0.kind.hasPrefix("verify_") }.flatMap { $0.rows.map { $0.path } } }
        let all = problems()
        same("wrong in the copy", wrong(), ["Day08/c.mov"])
        same("all are in the list", Set(all.flatMap { $0.rows.map { $0.path } }), ["Day07", "Day07/a.mov", "Day07/b.mov", "Day08/c.mov"])
        expect("each with a title of its own", all.allSatisfy { problemTitle($0.kind) != $0.kind }, "\(all.map { problemTitle($0.kind) })")
        put("copy.problems.tsv", ["kind\tdetail\trelpath", "EMPTY_SOURCE\t这块盘上没有可拷的东西\t."])
        same("the Mac shows nothing at all of the disk: none can be copied once more", wrong(), [])

    case "k_half_renamed":
        // the same, but the film only has another name on the disk now: nothing is missing
        plug("PULL", "pull")
        let s = state("PULL")
        check(s)
        faults("slow /big.mov 250")
        start(s)
        waitFor("a part of the large file") { s.copyJob!.copy.bytesCopied < 24_000_000 }
        s.copyJob!.stop(); waitFor("stop") { s.copyJob!.isActive }
        faults()
        become("PULL", "pullnamed")
        looksAgain()
        press("接着拷", s)
        page("gone on, with another name", s)
        expect("no alarm: every file of the disk is in the copy", Seen.copyHead(s).hasPrefix("拷好了"), Seen.copyHead(s))
        follow(s)
        expect("no read-out, with a password, for nothing", s.extractJob == nil)
        expect("safe", Seen.green(s), "\(Seen.points(s))")
        allThere("pullnamed")

    case "k_damaged_deleted":
        // a clip has an unreadable spot: the copy has zeros there.  The person deletes it on the disk, and tries again
        faults("bad Volumes/DAYTWO/a_bad.mov 409600 4096")
        plug("DAYTWO", "day2")
        let s = state("DAYTWO")
        check(s); copy(s)
        same("damaged", s.damaged, 1)
        faults()
        become("DAYTWO", "day2less", more: -4 * Int64(cluster))
        looksAgain()
        press("再试没拷好的", s)
        page("deleted on the disk, tried again", s)
        notSafe(s, "a_bad.mov")
        leads(s, ["看问题清单"])
        expect("no read-out, with a password, for nothing", s.extractJob == nil, Seen.readHead(s))
        expect("not green without a word about the clip with zeros in it", !Seen.green(s))
        expect("the person says: I deleted it", Seen.forgetGone(s))
        page("copied again without it", s)
        follow(s)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("day2less")

    case "k_overwritten":
        // copied before any check: the copy has a file that holds another file's content.  Then checked, and the page is followed
        plug("OVERW", "overw")
        let s = state("OVERW")
        copy(s); check(s)
        page("copied, then checked", s)
        follow(s)
        page("followed the page", s)
        expect("does not say that the read-out has what is lacking", !Seen.copyHead(s).contains("都直接从盘上读出来了"), Seen.copyHead(s))
        notSafe(s, "Card/lost.mov")
        settle(s, "内容多半是别的文件的")
        page("the person has looked at it", s)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        says(s, "拷贝里的那份多半是别的文件的", "Card/lost.mov")
        Seen.pictureOfLost(s, "lost.png")

    case "k_overwritten2":
        // the same, and the copy is run once more with the report, as step 2 offers
        plug("OVERW", "overw")
        let s = state("OVERW")
        copy(s); check(s)
        press("再拷一次（拷过的跳过）", s)
        page("copied, checked, copied again", s)
        notSafe(s, "Card/lost.mov")
        follow(s)
        expect("does not say that the read-out has what is lacking", !Seen.copyHead(s).contains("都直接从盘上读出来了"), Seen.copyHead(s))
        expect("no read-out, with a password, for nothing", s.extractJob == nil, Seen.readHead(s))
        settle(s, "内容多半是别的文件的")
        leads(s, ["再看一眼"])
        page("the person has looked at it", s)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        says(s, "拷贝里的那份多半是别的文件的", "Card/lost.mov")

    case "k_orphan":
        // a folder that the Mac cannot open; what was in it has no entries any more: nothing can read it out
        faults("refuse 22 \(mountPoint("ORPHAN"))/Day3")
        plug("ORPHAN", "orphan")
        let s = state("ORPHAN")
        check(s); copy(s); readOut(s)
        page("read out", s)
        same("nothing was read out", s.extractJob!.stats.files, 0)
        expect("does not say that what is lacking was read out", !Seen.copyHead(s).contains("都直接从盘上读出来了"), Seen.copyHead(s))
        expect("but that it was not found", Seen.copyHead(s).contains("直接读盘也没找到"), Seen.copyHead(s))
        expect("nor that all is in the copy", !Seen.readHead(s).contains("都在拷贝里了"), Seen.readHead(s))
        notSafe(s, "Day3")
        settle(s, "找不到属于哪个文件")
        notSafe(s, "Day3")
        settle(s, "Day3")
        safe(s)
        page("the person has looked at both", s)
        says(s, "直接读盘也没找到", "Day3")

    // MARK: the copy is not what it was

    case "k_zero":
        // the copy was made and checked; then one file in it lost its content (the target disk lost its power, a program wrote over it)
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s)
        wait(1)
        truncate(R + "/target/BASE/b.mov", 0)
        looksAgain()
        Seen.look(s)
        page("looked, with an empty file in the copy", s)
        notSafe(s, "b.mov")
        expect("step 2 does not say that all is well", !Seen.copyHead(s).contains("校验全部一致"), Seen.copyHead(s))
        expect("its list names the file", Seen.copyList(s).groups.contains { $0.rows.contains { $0.path == "b.mov" } }, "\(Seen.copyList(s).groups)")
        leads(s, ["再拷一次（拷过的跳过）", "再看一眼"])
        page("copied again", s)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        same("b.mov in the copy", size(R + "/target/BASE/b.mov"), 3 << 20)
        allThere("base")

    case "k_folder":
        // 1000 clips in 100 folders, copied and checked; then one day's folder is dragged out of the copy
        plug("MANY", "many")
        let s = state("MANY")
        check(s); copy(s)
        same("copied", s.copyJob!.copy.filesCopied, 1000)
        let day = R + "/target/MANY/Day050"
        aside(day)
        looksAgain()
        Seen.look(s)
        page("one day is not in the copy any more", s)
        notSafe(s, "少了 10 个文件：Day050/")
        Seen.pictureOfList(s, "list_ten_gone.png")
        // the person wanted it like that …
        settle(s, "少了 10 个文件")
        expect("then it is safe", Seen.green(s), "\(Seen.points(s))")
        says(s, "10 个在拷贝里没有了：你看过了", "Day050/C0003.MP4")
        // … which says nothing about another one
        aside(R + "/target/MANY/Day007/C0001.MP4")
        looksAgain()
        Seen.look(s)
        notSafe(s, "少了 11 个文件")
        leads(s, ["再拷一次（拷过的跳过）", "再看一眼"])
        same("copied now", s.copyJob!.copy.filesCopied, 11)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("many")

    case "k_many_gone":
        // the same, every second file is gone
        plug("MANY", "many")
        let s = state("MANY")
        check(s); copy(s)
        var rows: [String] = []
        _ = try? readList(s.copyJob!.manifest) { l in if l.text(0) == "OK" { rows.append(l.path(7).text) } }
        for (i, f) in rows.enumerated() where i % 2 == 1 { aside(R + "/target/MANY/" + f) }
        looksAgain()
        Seen.look(s)
        page("every second file is not in the copy any more", s)
        notSafe(s, "少了 500 个文件")
        leads(s, ["再拷一次（拷过的跳过）", "再看一眼"])
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("many")

    case "k_partly":
        // one of the files that the app looks for at every turn is not in the copy any more
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s)
        aside(R + "/target/BASE/Day1/c.mov")
        looksAgain()
        page("one file is gone from the copy", s)
        notSafe(s, "Day1/c.mov")
        expect("step 2 does not say that all is well", !Seen.copyHead(s).contains("校验全部一致"), Seen.copyHead(s))
        expect("and does not lead back to step 4", s.next(after: 2) == nil, "\(s.next(after: 2) ?? 0)")
        leads(s, ["再拷一次（拷过的跳过）", "再看一眼"])
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("base")

    case "recount":
        // all is green; then a clip is taken out of the copy while the page stays open
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s); safe(s)
        guard Seen.counts(every: 2) else { expect("the page looks again by itself", false); return true }
        aside(R + "/target/BASE/Day1/d.txt")
        waitFor("the page to notice", 30) { Seen.isGreenNow(s) }
        page("the page has noticed by itself", s)
        notSafe(s, "Day1/d.txt")

    case "recount_fails":
        // all is green; then one of the lists of the copy cannot be read any more: nobody can say whether everything is still there
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s); safe(s)
        let l = s.copyJob!.logDir + "/copy_verify.verified.tsv"
        chmod(l, 0)
        guard Seen.counts(every: 2) else { expect("the page looks again by itself", false); return true }
        waitFor("the page to notice", 30) { Seen.isGreenNow(s) }
        wait(1)
        page("a list cannot be read", s)
        expect("not green", !Seen.green(s))
        expect("says what is wrong", Seen.lookNote(s).contains("copy_verify.verified.tsv"), Seen.lookNote(s))
        chmod(l, 0o644)
        Seen.look(s)
        expect("green again", Seen.green(s), "\(Seen.points(s)) \(Seen.lookNote(s))")

    case "k_theirs":
        // a program has written into a clip of the copy (as editing programs do with their notes): its own version of the clip is kept
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s)
        let f = R + "/target/BASE/b.mov"
        let h = FileHandle(forWritingAtPath: f)!
        h.write(Data(repeating: 0x58, count: 300_000)); h.seekToEndOfFile(); h.write(Data(repeating: 0x58, count: 4000)); h.closeFile()
        utimes(f, nil)
        looksAgain()
        Seen.look(s)
        page("a clip in the copy was changed, looked again", s)
        notSafe(s, "b.mov")
        leads(s, ["再拷一次（拷过的跳过）", "再看一眼"])
        page("copied once more", s)
        expect("safe, but not without a word", Seen.green(s), "\(Seen.points(s))")
        says(s, "盘上原来的那份没有拷贝", "b.mov")

    case "k_filled":
        // a clip has a spot that the Mac cannot read: the copy has zeros there, the read-out has the whole clip
        faults("refuse 22 \(mountPoint("PROBLEMS"))/Win", "bad Volumes/PROBLEMS/clip.mov 4096 4096")
        plug("PROBLEMS", "problems")
        let s = state("PROBLEMS")
        check(s); copy(s); readOut(s); safe(s)
        page("all done", s)
        says(s, "完整的在读出来的文件夹里", "clip.mov")
        allThere("problems")

    case "read_partly":
        // one of the files that were read out is not there any more
        faults(refused())
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); copy(s); readOut(s); safe(s)
        let top = s.extractJob!.destination
        let one = (fm.subpaths(atPath: top) ?? []).sorted().first { $0.hasSuffix(".mov") }!
        aside(top + "/" + one)
        looksAgain()
        page("one of them is gone", s)
        notSafe(s, "读出来的少了 1 个文件：" + one)
        same("back to step", s.currentStep, 3)
        expect("step 3 does not say that all is well", !Seen.readHead(s).contains("校验全部一致"), Seen.readHead(s))
        leads(s, ["再读一次（跳过已读出的）", "再看一眼"])
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("drop")

    // MARK: another disk's copy

    case "k_same_place", "k_same_place3":
        // two disks with the factory name.  The first is copied, checked, green.  Its copy is taken out of the way (to make room, or by
        // mistake), and the second disk is copied into the same folder.  (k_same_place: their clips have the same names; 3: nothing in common)
        let second = what == "k_same_place" ? "labox_A" : "base"
        if phase == "one" {
            plug("LaBox", "labox_C", uuid: uuidA); plugTarget()
            let s = state("LaBox")
            check(s); copy(s, T); safe(s)
            unplug("LaBox")
            aside(T + "/LaBox"); aside(T + "/LaBox_拷贝记录")
            plug("LaBox", second, uuid: uuidB)
            let o = state("LaBox")
            check(o); copy(o, T); safe(o)
            same("the second disk went to", short(o.copyJob!.place.files), short(T + "/LaBox"))
            unplug("LaBox")
        } else { plugTarget(quiet: true) }
        plug("LaBox", "labox_C", uuid: uuidA)
        let s = state("LaBox")
        if Seen.asksToLook(s) { Seen.look(s) }
        page("the first disk again", s)
        expect("not green: what lies there is the copy of another disk", !Seen.green(s))
        notSafe(s, "另一块盘的拷贝")
        same("the thing to do", Seen.mainButton(s), "选个文件夹…")
        if phase != "one" {
            leads(s, ["选个文件夹…", "再看一眼"], T)
            page("copied beside it", s)
            expect("safe now", Seen.green(s), "\(Seen.points(s))")
            allThere("labox_C", [T]); allThere(second, [T])
        }

    case "k_same_place2":
        // the same, but the person gave the first copy another name in Finder, to tell the two apart
        plug("LaBox", "labox_C", uuid: uuidA); plugTarget()
        let s = state("LaBox")
        check(s); copy(s, T); safe(s)
        unplug("LaBox")
        withoutFaults { precondition(rename(T + "/LaBox", T + "/LaBox wedding") == 0 && rename(T + "/LaBox_拷贝记录", T + "/LaBox wedding_拷贝记录") == 0) }
        plug("LaBox", "labox_A", uuid: uuidB)
        let o = state("LaBox")
        check(o); copy(o, T); safe(o)
        unplug("LaBox")
        plug("LaBox", "labox_C", uuid: uuidA)
        let b = state("LaBox")
        page("the first disk again", b)
        same("its copy is found under its new name", short(b.copyJob!.place.files), short(T + "/LaBox wedding"))
        safe(b)
        press("再拷一次（拷过的跳过）", b)
        same("and goes on there", b.copyJob!.copy.filesCopied, 0)
        safe(b)
        allThere("labox_C", [T]); allThere("labox_A", [T])

    case "k_read_place":
        // two disks with the factory name, both with files that the Mac cannot see; the read-out of the second one lies where that of the first one was
        if phase == "one" {
            plug("LaBox", "labox_B", uuid: uuidA); plugTarget()
            faults("refuse 22 \(mountPoint("LaBox"))/FromWindows")
            let s = state("LaBox")
            check(s); copy(s, T); readOut(s, T); safe(s)
            unplug("LaBox")
            aside(T + "/LaBox_Mac看不到的文件"); aside(T + "/LaBox_Mac看不到的文件_记录")
            faults(refused("LaBox"))
            plug("LaBox", "drop", uuid: uuidB)
            let o = state("LaBox")
            check(o); copy(o, T); readOut(o, T)
            same("the second disk's went to", short(o.extractJob!.place.files), short(T + "/LaBox_Mac看不到的文件"))
            unplug("LaBox")
            return true
        }
        faults("refuse 22 \(mountPoint("LaBox"))/FromWindows")
        plugTarget(quiet: true)
        plug("LaBox", "labox_B", uuid: uuidA)
        let s = state("LaBox")
        if Seen.asksToLook(s) { Seen.look(s) }
        page("the first disk again", s)
        expect("not green: what was read out of this disk is not there", !Seen.green(s))
        notSafe(s, "现在是另一块盘的")
        same("no numbers of this disk beside the other one's files", ReadOutStory(job: s.extractJob!, state: s).sentence, "")
        same("back to step", s.currentStep, 3)
        leads(s, ["选个文件夹…", "再看一眼"], T)
        page("read out beside it", s)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("labox_B", [T])

    // MARK: after the last look

    case "k_edit", "k_after_green":
        // green; the app stays open, and the person goes on with the notes of the day on the disk: they are longer now, in as much space.
        // (k_after_green: a clip is replaced by another one of the same size)
        let new = what == "k_edit" ? "edited" : "swapped"
        plug("BASE", "base"); plugTarget()
        let s = state("BASE")
        check(s); copy(s, T); safe(s)
        expect("still warned not to write to it", Seen.warns(s))
        expect("the green page lets the person look again", Seen.canLookAgain(s))
        wait(6)
        expect("and stays green as long as nothing happens", Seen.isGreenNow(s))
        become("BASE", new)
        waitFor("the page to notice", 20) { Seen.isGreenNow(s) }
        page("worked on after it was green", s)
        expect("not green any more: what was written since is in no copy", !Seen.green(s))
        expect("says why", Seen.lookNote(s).contains("变了"), Seen.lookNote(s))
        Seen.look(s)
        notSafe(s, "盘上又变过")
        leads(s, ["再拷一次（拷过的跳过）", "再看一眼"], T)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere(new, [T])

    case "macnotes":
        // what macOS writes to a disk for itself is no alarm; a file that a person puts there is
        guard !OUT.hasPrefix("/Volumes/Macintosh HD/") else { expect("not on the Mac's own disk (see all.sh)", false); return true }
        plug("BASE", "base")
        let s = state("BASE"), top = mountPoint("BASE")
        check(s); copy(s); safe(s)
        withoutFaults {
            for d in [".Spotlight-V100/Store-V2", ".fseventsd", ".Trashes/501", ".TemporaryItems"] { _ = folder(top + "/" + d) }
            for f in [".DS_Store", "._.DS_Store", "Day1/.DS_Store", ".Spotlight-V100/Store-V2/store.db", ".fseventsd/0000000001", "._.Trashes"] {
                try! Data(count: 4096).write(to: URL(fileURLWithPath: top + "/" + f))
            }
        }
        wait(7)
        expect("still green", Seen.green(s), Seen.lookNote(s))
        withoutFaults { try! Data(count: 10).write(to: URL(fileURLWithPath: top + "/Day1/note.txt")) }
        waitFor("the page to notice", 20) { Seen.isGreenNow(s) }
        expect("not green any more", !Seen.green(s))
        expect("says why", Seen.lookNote(s).contains("变了"), Seen.lookNote(s))

    case "oldlook":
        // the page stays open for hours
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s); safe(s)
        guard Seen.looksLast(4) else { expect("a look does not count for ever", false); return true }
        waitFor("the look is too old", 30) { Seen.isGreenNow(s) }
        page("looked long ago", s)
        expect("not green any more", !Seen.green(s))
        expect("says why", Seen.lookNote(s).contains("有一阵了"), Seen.lookNote(s))
        _ = Seen.looksLast(3600)
        Seen.look(s)
        expect("green again", Seen.green(s), "\(Seen.points(s))")
        // (tells something only on a Mac that has slept since it was started)
        var t = timeval(), n = MemoryLayout<timeval>.size, what = [CTL_KERN, KERN_BOOTTIME]
        sysctl(&what, 2, &t, &n, nil, 0)
        let on = Date().timeIntervalSince1970 - Double(t.tv_sec)
        expect("the hours that the Mac sleeps count too", abs(uptime() - on) < 600, "\(Int(uptime())) of \(Int(on)) s since the start")

    case "renamed_after":
        // all is green; then the disk gets another name in Finder
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s); safe(s)
        renameDisk("BASE", "BASE old")
        page("it has another name", s)
        expect("not green: the disk was written to", !Seen.green(s))
        Seen.look(s)
        expect("green again", Seen.green(s), "\(Seen.points(s))")
        let top = mountPoint("BASE old")
        withoutFaults { try! Data(count: 10).write(to: URL(fileURLWithPath: top + "/Day1/note.txt")) }
        waitFor("the page to notice", 20) { Seen.isGreenNow(s) }
        expect("what is written to it under its new name is noticed too", !Seen.green(s))

    case "k_unflushed":
        // all is copied; the person puts one more clip on the disk, and looks once more right away.  Finder shows the clip, and less is free;
        // but macOS keeps changes of folders in memory for a while before it writes them down, and the check reads the disk itself
        Seen.settles(after: 8)
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s)
        wait(9)
        mounting {
            mkdir(mountPoint("BASE") + "/Day2", 0o755)
            try! Data(contentsOf: URL(fileURLWithPath: OUT + "/shown/later/Day2/new.mov")).write(to: URL(fileURLWithPath: mountPoint("BASE") + "/Day2/new.mov"))
        }
        used("BASE", more: 9 * Int64(cluster))
        looksAgain()
        Seen.look(s)
        page("one more clip, and looked right away", s)
        expect("not green: a clip that Finder shows is in no copy", !Seen.green(s))
        expect("says what to do", Seen.lookNote(s).contains("过一分钟"), Seen.lookNote(s))
        become("BASE", "later")                                   // (written down now; as much is free as before)
        wait(9); looksAgain()
        expect("not green either when it is written down", !Seen.green(s))
        Seen.look(s)
        notSafe(s, "盘上又变过")
        follow(s)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("later")

    case "countstop":
        // the disk with the copy is slow: going through all of it takes a while, and the person does not want to wait
        plug("MANY", "many"); plugTarget()
        let s = state("MANY")
        check(s); copy(s, T)
        faults("lazy 60 \(T)/MANY")
        Seen.startLook(s)
        guard waitFor("the look at the copy", 30, { !Seen.isCounting(s) }) else { faults(); return true }
        wait(3)
        Seen.picture(s, "whole_page_counting.png")
        expect("not green meanwhile", !Seen.isGreenNow(s))
        Seen.stopLook(s)
        wait(1)
        page("stopped", s)
        expect("not green", !Seen.green(s))
        expect("says so", Seen.lookNote(s).contains("停下了"), Seen.lookNote(s))
        faults()
        Seen.look(s)
        expect("green now", Seen.green(s), "\(Seen.points(s))")

    case "slowlook":
        // the disk is so slow that looking through it takes longer than a look counts
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s)
        guard Seen.looksLast(8) else { expect("a look does not count for ever", false); return true }
        faults("rawslow 400")
        let began = uptime()
        Seen.look(s)
        expect("(it took long enough)", uptime() - began > 9, "\(Int(uptime() - began)) s")
        wait(6)
        expect("it still counts", Seen.isGreenNow(s), Seen.lookNote(s))
        waitFor("and is too old after a while", 30) { Seen.isGreenNow(s) }
        expect("says so", Seen.lookNote(s).contains("有一阵了"), Seen.lookNote(s))
        faults()
        _ = Seen.looksLast(3600)

    case "slowcount":
        // the disk with the copy is so slow that going through all of it takes longer than a look counts
        plug("MANY", "many"); plugTarget()
        let s = state("MANY")
        check(s); copy(s, T)
        guard Seen.looksLast(3) else { expect("a look does not count for ever", false); return true }
        faults("lazy 5 \(T)/MANY")
        Seen.startLook(s)
        waitFor("it is green in the end", 300) { !Seen.isGreenNow(s) }
        faults()
        waitFor("and too old after a while", 30) { Seen.isGreenNow(s) }
        expect("says so", Seen.lookNote(s).contains("有一阵了"), Seen.lookNote(s))
        _ = Seen.looksLast(3600)

    case "k_third":
        // all is done; a third disk, which has nothing to do with this one, does not answer
        plug("BASE", "base"); plugTarget(); plugTarget("U", uuid: uuidU)
        let s = state("BASE")
        check(s); copy(s, T); safe(s)
        faults("hang 45000 \(mountPoint("U"))")
        wait(35)
        page("a third disk does not answer", s)
        let n = Seen.lookNote(s)
        expect("does not say that a disk is silent which is not", !n.contains("“T”") && !n.contains("“BASE”"), n)
        faults()

    // MARK: what goes with the disk

    case "k_partition":
        // the same hard disk has a second part with footage, which is in no copy
        plug("BASE", "base")
        mounting { mkdir(mountPoint("WEDDINGS"), 0o755); try! Data(count: 5000).write(to: URL(fileURLWithPath: mountPoint("WEDDINGS") + "/wedding.mov")) }
        plugged.append(Plugged(name: "WEDDINGS", image: "-", uuid: uuidU, node: "/dev/disk97s2", used: 900_000_000_000, size: 2_000_000_000_000, fs: "hfs"))
        writeTable(); post(NSWorkspace.didMountNotification)
        let s = state("BASE")
        check(s); copy(s)
        page("all done, with another part on the same hard disk", s)
        notSafe(s, "WEDDINGS")
        settle(s, "WEDDINGS")
        safe(s)
        s.formatFor = .windows
        page("the person does not need it any more", s)
        expect("the way to format says it once more", Seen.guide(s).contains { $0.contains("会一起抹掉") && $0.contains("WEDDINGS") }, "\(Seen.guide(s))")

    case "k_two_of_one_name":
        // two disks with the factory name, both plugged in: macOS mounts the second as "LaBox 1"; the name on both of them is LaBox.
        // The second is copied and can be formatted; the first is in no copy
        plug("LaBox", "labox_A", uuid: uuidA); plug("LaBox 1", "labox_C", uuid: uuidB); plugTarget()
        let a = state("LaBox"), b = state("LaBox 1")
        check(a); check(b); copy(b, T)
        page("the second one is copied, the first is in no copy", b)
        notSafe(b, "另一块也叫“LaBox”的盘")
        unplug("LaBox")
        page("the first one is put away", b)
        safe(b)
        b.formatFor = .mac
        page("the way to format", b)
        let g = Seen.guide(b)
        expect("says which disk it is", g.contains { $0.contains("“LaBox”") && $0.contains("disk98s1") }, "\(g)")
        expect("and which one it is not", g.contains { $0.contains("别选成放拷贝的“T”") }, "\(g)")
        plug("LaBox", "labox_A", uuid: uuidA)
        expect("not green when it is there again", !Seen.green(b))
        settle(b, "另一块也叫“LaBox”的盘")
        expect("green for somebody who can tell them apart", Seen.green(b) || { Seen.look(b); return Seen.green(b) }(), "\(Seen.points(b))")
        expect("the other one is to be unplugged first", Seen.guide(b).contains { $0.contains("先拔掉另一块“LaBox”") }, "\(Seen.guide(b))")

    case "same_name_target":
        // the disk with the copy has the same name as the one that is to be erased
        plug("LaBox", "labox_C", uuid: uuidA); plugTarget("LaBox 1")
        let s = state("LaBox")
        check(s); copy(s, mountPoint("LaBox 1"))
        page("copied to a disk of the same name", s)
        notSafe(s, "放拷贝的盘也叫“LaBox”")
        settle(s, "放拷贝的盘也叫")
        safe(s)

    // MARK: the notes of earlier work

    case "k_norecord":
        // copied and checked; the person tidies up the folder with the records, which looks like rubbish
        plug("BASE", "base", used: 4_300_000)
        let s = state("BASE")
        check(s); copy(s); safe(s)
        let log = s.copyJob!.logDir, kept = aside(log)
        looksAgain()
        page("the folder with the records is gone", s)
        notSafe(s, "拷贝记录不见了")
        expect("no button promises to leave out what is copied", !Seen.copyButtons(s).contains { $0.contains("拷过的跳过") }, "\(Seen.copyButtons(s))")
        precondition(rename(kept, log) == 0)
        looksAgain()
        page("put back", s)
        fine(s)
        aside(log)
        looksAgain()
        leads(s, ["再拷一次（要全部重拷）", "再看一眼"])
        page("gone for good, copied again", s)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("base")

    case "k_norecord_read":
        // the copy lacks three folders; the folder with the records is tidied away before the read-out
        faults(refused())
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); copy(s)
        aside(s.copyJob!.logDir)
        looksAgain()
        page("the folder with the records is gone", s)
        notSafe(s, "拷贝记录不见了")
        leads(s, ["再拷一次（要全部重拷）", "读出", "再看一眼"])
        page("followed the page", s)
        expect("the page leads to the end", Seen.green(s), "\(Seen.points(s)) “\(Seen.readHead(s))”")
        allThere("drop")

    case "read_byhand":
        // the same, but the person goes to step 3 all the same; the folder is put back later
        faults(refused())
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); copy(s)
        let l = s.copyJob!.logDir, was = aside(l)
        looksAgain()
        readOut(s)
        page("read out without the list of the copy", s)
        same("what the Mac does not see is read out", s.extractJob!.stats.files, 12)
        expect("no technical words", !Seen.readHead(s).contains("找不到拷贝清单"), Seen.readHead(s))
        same("then on to step", s.next(after: 3), 2)
        precondition(rename(was, l) == 0)
        looksAgain()
        s.step = 3
        page("the records are put back", s)
        leads(s, ["再看一眼"])
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("drop")

    case "read_nothing":
        // the Mac cannot open one folder, so the copy lacks it; the folder with the records is tidied away; the person goes to step 3 all the same
        faults("refuse 5 \(mountPoint("BASE"))/Day1")
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s)
        aside(s.copyJob!.logDir)
        looksAgain()
        readOut(s)
        page("nothing is hidden from the Mac", s)
        same("nothing was read out", s.extractJob!.stats.files, 0)
        expect("does not say that all is in the copy", !Seen.readHead(s).contains("都在拷贝里"), Seen.readHead(s))
        notSafe(s, "拷贝记录不见了")

    case "k_list":
        // three folders were not copied; the folder with the records was tidied away; the list is opened
        faults(refused())
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); copy(s)
        expect("a list at first", !Seen.copyList(s).isEmpty)
        Seen.pictureOfList(s, "list_1_before.png")
        aside(s.copyJob!.logDir)
        looksAgain()
        Seen.pictureOfList(s, "list_2_records_gone.png")
        let l = Seen.copyList(s)
        expect("does not say that there was no problem", !l.isEmpty || l.unreadable != nil)

    case "k_read_away":
        // copied to T; T is put away; what the copy lacks is to be read out to another disk
        faults(refused())
        plug("DROP", "drop"); plugTarget()
        let s = state("DROP")
        check(s); copy(s, T)
        unplug("T"); plugTarget("U", uuid: uuidU)
        looksAgain()
        s.step = 3
        page("the disk with the copy is put away", s)
        notSafe(s, "放拷贝的盘“T”没接上")
        s.startExtract(to: folder(mountPoint("U")))
        wait(2)
        waitFor("the read-out") { s.extractJob?.isActive == true }
        expect("does not ask for a password for nothing", s.extractJob == nil, Seen.readHead(s))
        plugTarget()
        looksAgain()
        readOut(s, mountPoint("U"))
        page("T is back", s)
        safe(s)
        allThere("drop", [T, mountPoint("U")])

    case "read_unplugged":
        // copied to T; while what it lacks is read out to another disk, T is put away: nobody needs it just then
        let U = mountPoint("U")
        faults(refused())
        plug("DROP", "drop"); plugTarget(); plugTarget("U", uuid: uuidU)
        let s = state("DROP")
        check(s); copy(s, T)
        faults(refused(), "rawslow 150")
        s.step = 3
        s.startExtract(to: folder(U))
        guard waitFor("something is read out", 60, { (s.extractJob?.stats.files ?? 0) == 0 }) else { faults(refused()); return true }
        unplug("T")
        faults(refused())
        waitFor("the read-out") { s.extractJob!.isActive }
        page("read out, and the disk with the copy is away", s)
        notSafe(s, "放拷贝的盘“T”没接上")
        func isAlarm(_ t: String) -> Bool { t.contains("直接读盘也没找到") || t.contains("直接读盘，也没找到") }
        expect("does not say that something is lost, which nobody can know now", !(Seen.points(s) + [Seen.copyHead(s), Seen.readHead(s)]).contains(where: isAlarm),
               "\(Seen.points(s)) \(Seen.readHead(s))")
        plugTarget()
        looksAgain(); wait(1)
        page("T is back", s)
        expect("nor now", !(Seen.points(s) + [Seen.copyHead(s), Seen.readHead(s)]).contains(where: isAlarm), "\(Seen.points(s)) \(Seen.readHead(s))")
        leads(s, ["再看一眼"])
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("drop", [T, U])

    case "second_copy_alone":
        // copied to T, the rest read out to U, all green; U is put away, and the person makes a second copy on V
        let U = mountPoint("U"), V = mountPoint("V")
        faults(refused())
        plug("DROP", "drop"); plugTarget(); plugTarget("U", uuid: uuidU)
        let s = state("DROP")
        check(s); copy(s, T); readOut(s, U); safe(s)
        unplug("U"); plugTarget("V", uuid: "EEEEEEEE-5555-4555-8555-EEEEEEEEEEEE")
        looksAgain()
        copy(s, V)
        page("a second copy, the disk with the read-out is away", s)
        notSafe(s, "放读出文件的盘“U”没接上")
        same("what is open is only that", Seen.points(s).count, 1)
        expect("step 2 says nothing of this copy that nobody can know now", !Seen.copyHead(s).contains("直接读盘也没找到"), Seen.copyHead(s))
        plugTarget("U", uuid: uuidU)
        looksAgain(); wait(1)
        page("U is back", s)
        same("nothing open", Seen.points(s), [])
        expect("nor now: that read-out was not made for this copy", !Seen.copyHead(s).contains("直接读盘也没找到"), Seen.copyHead(s))
        follow(s)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("drop", [T, U])

    case "retry_read_away":
        // copied to T, the rest read out to U, all green; U is put away, and the person has what is missing on T tried once more
        let U = mountPoint("U")
        faults(refused())
        plug("DROP", "drop"); plugTarget(); plugTarget("U", uuid: uuidU)
        let s = state("DROP")
        check(s); copy(s, T); readOut(s, U); safe(s)
        unplug("U")
        looksAgain()
        again(s)
        page("tried once more, the disk with the read-out is away", s)
        notSafe(s, "放读出文件的盘“U”没接上")
        same("what is open is only that", Seen.points(s).count, 1)
        plugTarget("U", uuid: uuidU)
        looksAgain(); wait(1)
        page("U is back", s)
        leads(s, ["再看一眼"])
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("drop", [T, U])

    case "retry_lacks_more":
        // all green; then a day is taken out of the copy, and as it is tried once more the Mac cannot open that folder on the disk either: the
        // read-out that is there has not looked for it
        faults(refused())
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); copy(s); readOut(s); safe(s)
        aside(s.copyJob!.destination + "/Day07")
        faults(refused(), "refuse 22 \(mountPoint("DROP"))/Day07")
        again(s)
        page("one folder more cannot be opened", s)
        notSafe(s, "拷贝里缺的，还没直接从盘上找过")
        expect("the list names what is not there", Seen.copyList(s).groups.contains { $0.rows.contains { $0.path == "Day07/a.mov" } })
        let badges = CopyStory(job: s.copyJob!, state: s).resultBadges.map { $0.text }
        expect("that is not called a wrong copy", !badges.contains { $0.contains("核对不对") }, "\(badges)")
        leads(s, ["再读一次（跳过已读出的）", "再看一眼"])
        same("what had been read out before was there already", s.extractJob!.stats.alreadyThere, 12)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("drop")

    case "retry_spoiled":
        // one copy is found wrong; as it is to be made again, the Mac cannot open that folder on the disk any more
        faults(refused(), "flip target/DROP/Day07/a.mov")
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); copy(s)
        notSafe(s, "核对不对")
        faults(refused(), "refuse 22 \(mountPoint("DROP"))/Day07", "flip target/DROP/Day07/a.mov")
        press("再试没拷好的", s)
        page("it cannot be copied again", s)
        expect("the list names it", Seen.copyList(s).groups.contains { $0.rows.contains { $0.path == "Day07/a.mov" } })
        expect("not safe", !Seen.green(s))
        leads(s, ["读出", "再看一眼"])
        page("it was read out", s)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        says(s, "完整的在读出来的文件夹里", "Day07/a.mov")
        allThere("drop")

    case "k_target_erased":
        // copied to T; T is erased (it has another number now) and plugged in again under the same name
        plug("BASE", "base"); plugTarget()
        let s = state("BASE")
        check(s); copy(s, T); safe(s)
        unplug("T")
        plugTarget(uuid: uuidU)
        looksAgain()
        page("T was erased", s)
        expect("does not say that T is not plugged in", !Seen.points(s).contains { $0.contains("没接上") }, "\(Seen.points(s))")
        notSafe(s, "被抹掉过")
        same("the thing to do", Seen.mainButton(s), "选个文件夹…")
        // it was another disk: the one with the copy is there again
        unplug("T")
        plugTarget()
        looksAgain()
        page("the right one is there again", s)
        fine(s)
        unplug("T")
        plugTarget(uuid: uuidU)
        looksAgain()
        leads(s, ["选个文件夹…", "再看一眼"], T)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("base", [T])

    case "k_two":
        // copied and checked to one disk; then a second copy to another disk is begun, and stopped
        plug("BASE", "base"); plugTarget(); plugTarget("U", uuid: uuidU)
        let s = state("BASE")
        if phase == "first" {
            check(s); copy(s, T); safe(s)
            faults("slow Volumes/BASE/ 1500")
            start(s, mountPoint("U"))
            wait(2.5)
            expect("not green while it is copied", !Seen.isGreenNow(s))
            s.copyJob!.stop(); waitFor("stop") { s.copyJob!.isActive }
            faults()
            page("a second copy was begun and stopped", s)
        } else { page("the next day", s) }
        same("in the first one is missing", missing("base", [T]), [])
        expect("step 2 is about the second one", Seen.copyHead(s).contains("停在这里了"), Seen.copyHead(s))
        expect("but it knows of the complete copy on T", Seen.copyHead(s).contains("“T”上有一份完整的拷贝"), Seen.copyHead(s))
        fine(s)
        unplug("T")
        expect("not green without it", !Seen.green(s))
        plugTarget()
        fine(s)

    case "k_kept":
        // the app's own note of what was done with the disk is damaged
        let notes = AppPaths.support.appendingPathComponent("硬盘记录").path, note = notes + "/" + uuidA + ".json"
        if phase != "first" { truncate(note, off_t(size(note) / 2)) }
        plug("BASE", "base", used: 4_300_000); plugTarget()
        let s = state("BASE")
        if phase == "first" { check(s); copy(s, T); safe(s); wait(1); return true }
        page("with a damaged note", s)
        notSafe(s, "拷贝记录读不出来了")
        expect("what was there is put aside, not thrown away", names(notes).contains { $0.contains("读不出") }, "\(names(notes))")
        waitFor("the app finds the copy by itself", 15) { Seen.strays(s).isEmpty }
        if Seen.strays(s).isEmpty {
            // (it failed in two whole runs, and never alone: what is the matter then?)
            let t = Date(), p = JobPlace.copies(of: s.volume, on: [T])
            print("   DIRECTLY:", p.map { $0.files }, String(format: "%.2f s", Date().timeIntervalSince(t)), "here", s.isHere, "work", s.hasWork, "on T:", names(T), names(T + "/BASE_拷贝记录"))
            let q = DispatchSemaphore(value: 0), u = Date()
            DispatchQueue.global(qos: .utility).async { q.signal() }
            print("   THE QUEUE:", q.wait(timeout: .now() + 20) == .success ? String(format: "%.2f s", Date().timeIntervalSince(u)) : "does not answer in 20 s")
        }
        same("found", Seen.strays(s).map(short), [short(T + "/BASE")])
        // (a disk that comes while it is looking is looked at as well)
        s.searchStrays(on: []); s.searchStrays(on: [T]); wait(2)
        same("found, though it was looking when the disk came", Seen.strays(s).map(short), [short(T + "/BASE")])
        page("the copy is found", s)
        expect("the sheet goes on with it", Seen.sheet(s, T).place.goesOn)
        copy(s, T)
        same("nothing is copied again", s.copyJob!.copy.filesCopied, 0)
        if s.report == nil { check(s) }
        follow(s, T)
        expect("safe in the end", Seen.green(s), "\(Seen.points(s))")

    case "k_sourcejson":
        // copied; the record that says which disk the lists are about is empty (the target lost its power)
        plug("BASE", "base", used: 4_300_000)
        let s = state("BASE")
        check(s); copy(s)
        truncate(s.copyJob!.logDir + "/copy.source.json", 0)
        let w = Seen.sheet(s)
        expect("goes on with the copy that is there", w.place.goesOn && w.place.files == R + "/target/BASE", "\(w.place)")
        expect("and says that something is wrong with its record", w.says.contains("记录坏了一处"), w.says)
        Seen.pictureOfSheet(s, R + "/target", "sheet_source.png")
        again(s)
        same("copied again", s.copyJob!.copy.filesCopied, 0)
        safe(s)

    case "k_huge":
        // the target has lists with an impossible number in them
        plug("BASE", "base", used: 4_300_000)
        let s = state("BASE")
        check(s); copy(s)
        let f = s.copyJob!.logDir + "/copy.progress.json"
        var o = try! JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: f))) as! [String: Any]
        o["bytesCopied"] = NSNumber(value: UInt64.max)
        try! JSONSerialization.data(withJSONObject: o).write(to: URL(fileURLWithPath: f))
        fflush(stdout)
        let w = Seen.sheet(s)
        expect("the app is still there, and goes on with the copy", w.place.goesOn, "\(w.place)")

    case "k_report":
        // two checks were saved; the file of the newer one is damaged (the Mac lost its power)
        plug("BASE", phase == "first" ? "base" : "later", used: phase == "first" ? 104_857_600 : 104_857_600 + 9 * cluster)
        let s = state("BASE")
        if phase == "first" {
            check(s); copy(s)
            become("BASE", "later", more: 9 * Int64(cluster))
            looksAgain(); wait(1.2)
            check(s); again(s)
            truncate(AppPaths.reports.appendingPathComponent(reports().last!).path, 4096)
            wait(1)
            return true
        }
        page("the next day", s)
        expect("nothing has changed, and it does not say so", !Seen.points(s).contains { $0.contains("又变过") }, "\(Seen.points(s))")
        notSafe(s, "报告读不出来了")
        follow(s)
        expect("safe in the end", Seen.green(s), "\(Seen.points(s))")
        same("nothing was copied again", s.copyJob!.copy.filesCopied, 1)

    case "k_clock":
        // the Mac's clock was a year ahead when the disk was checked for the first time; then it was put right
        plug("BASE", phase == "first" ? "base" : "later", used: phase == "first" ? 104_857_600 : 104_857_600 + 9 * cluster)
        let s = state("BASE")
        if phase == "first" {
            check(s); copy(s)
            let old = AppPaths.reports.appendingPathComponent(reports().first!).path
            become("BASE", "later", more: 9 * Int64(cluster))
            looksAgain(); wait(1.2)
            check(s); again(s); safe(s)
            // (what the first check would have left with such a clock)
            let then = AppPaths.reports.path + "/BASE_2027" + (old as NSString).lastPathComponent.dropFirst("BASE_2026".count)
            precondition(rename(old, then) == 0)
            var d = try! String(contentsOfFile: then, encoding: .utf8)
            d = d.replacingOccurrences(of: "\"createdAt\" : \"2026-", with: "\"createdAt\" : \"2027-").replacingOccurrences(of: "\"createdAt\":\"2026-", with: "\"createdAt\":\"2027-")
            try! d.write(toFile: then, atomically: true, encoding: .utf8)
            print("   reports:", reports())
            wait(1)
            return true
        }
        page("the app is started anew", s)
        same("nothing has changed: nothing open", Seen.points(s), [])
        same("the step to do", s.currentStep, 4)
        safe(s)

    case "k_tz":
        // checked at home (Tokyo); then a flight to the west, where the clock is one hour behind; a clip was added in between
        // (the phases run with another time zone each, see run.sh)
        plug("BASE", phase == "tokyo" ? "base" : "later", used: phase == "tokyo" ? 104_857_600 : 104_857_600 + 9 * cluster)
        let s = state("BASE")
        print("   time zone:", TimeZone.current.identifier, "| reports:", reports())
        if phase == "tokyo" { check(s); copy(s); wait(1); return true }
        if phase == "shanghai" {
            Seen.look(s); follow(s)
            expect("safe", Seen.green(s), "\(Seen.points(s))")
            print("   reports:", reports())
            wait(1)
            return true
        }
        page("the next day", s)
        same("nothing has changed: nothing open", Seen.points(s), [])
        same("the step to do", s.currentStep, 4)

    case "k_zone":
        // the dates on the disk do not say in which time zone they were written (some devices write them like that); the Mac's time zone is another one later
        plug("BASE", "zoneless")
        let s = state("BASE")
        print("   time zone:", TimeZone.current.identifier)
        if phase == "tokyo" { check(s); copy(s); safe(s); wait(1); return true }
        Seen.look(s)
        page("looked in another time zone", s)
        same("nothing has changed on the disk: nothing open", Seen.points(s), [])
        expect("safe", Seen.green(s), "\(Seen.points(s))")

    case "k_twins":
        // a disk and the one that was made from it block by block are both plugged in when the app starts
        if phase == "first" { plug("BASE", "base"); let s = state("BASE"); check(s); copy(s); safe(s); wait(1); return true }
        plug("BASE", "base", quiet: true); plug("BASE 1", "later", quiet: true)
        let a = state("BASE"), b = state("BASE 1")
        page("the disk", a); page("its double", b)
        expect("says that there may have been a copy, and what to do", (Seen.points(a) + Seen.points(b)).allSatisfy { !$0.hasPrefix("还没拷贝") }, "\(Seen.points(a)) \(Seen.points(b))")
        AppModel.shared.selection = Seen.item(a)
        unplug("BASE 1")
        let c = state("BASE")
        page("the double is unplugged", c)
        expect("the copy of yesterday is on its page", c.copyJob?.state == .finished(0))
        expect("and that is the page in the window", AppModel.shared.selection == Seen.item(c))
        if c.copyJob != nil { safe(c) }

    // MARK: a read-out of before

    case "k_oldread":
        // the target has a complete read-out that version 1.2.1 made of this disk
        faults(refused())
        plug("DROP", "drop", used: 10_000_000)
        let t = folder(R + "/target").path
        let r = sh(ProcessInfo.processInfo.environment["EXFAT_OLD_121"] ?? "/nonexistent/exfat-doctor-1.2.1",
                   ["extract", "/dev/rdisk97s1", t + "/DROP_Mac看不到的文件", "--log", t + "/DROP_Mac看不到的文件_记录"])
        same("1.2.1 has read it out", r.0, 0)
        let s = state("DROP")
        check(s); copy(s)
        let p = Seen.readPlace(s, t)
        expect("goes on with the read-out that is there", p.goesOn && p.files == t + "/DROP_Mac看不到的文件", "\(p)")
        expect("says that they are read once more", Seen.readNote(s, t).contains("再读一遍"), Seen.readNote(s, t))
        Seen.pictureOfReadSheet(s, t, "sheet_old_read_out.png")
        readOut(s)
        page("read out", s)
        same("in the target", names(t), ["DROP", "DROP_Mac看不到的文件", "DROP_Mac看不到的文件_记录", "DROP_拷贝记录"])
        safe(s)
        allThere("drop")

    case "k_readbefore":
        // read out before the copy; nothing has changed on the disk
        faults(refused())
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); readOut(s)
        let n = s.extractJob!.stats.files
        copy(s)
        page("read out, then copied", s)
        expect("does not say that the disk was another one then", !(Seen.points(s) + [Seen.readHead(s)]).contains { $0.contains("以前的样子") || $0.contains("又") }, "\(Seen.points(s)) \(Seen.readHead(s))")
        // (up to 1.3: "读的时候没有这份拷贝的清单", and then "再读一次（跳过已读出的）")
        leads(s, ["再看一眼"])
        same("all of it was read out before", s.extractJob!.stats.files, n)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("drop")

    case "k_trash_other":
        // macOS lets nobody list .Trashes, only one's own part of it: what another user threw away is in no copy
        faults("nolist1 1 \(mountPoint("TRASHTWO"))/.Trashes")
        plug("TRASHTWO", "trash2")
        let s = state("TRASHTWO")
        check(s)
        same("files in the Trash, says the check", s.report!.trashFiles, 2)
        copy(s)
        page("copied", s)
        expect("says that a file of the Trash was not copied", Seen.copyHead(s).contains("废纸篓里的 1 个文件没拷到"), Seen.copyHead(s))
        leads(s, ["读出", "再看一眼"])
        page("read out directly", s)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        allThere("trash2")

    // MARK: to look at, or to measure (not in the whole run: see all.sh)

    case "pictures":
        // the pages as narrow as the window lets them be, with long names
        func shot(_ s: VolumeState, _ file: String) {
            print("   \(file): " + Seen.text(s))
        }
        let t = "Backup_2026_Weddings_Documentaries_03"
        plug("HIT", "hit"); plugTarget(t)
        let s = state("HIT")
        check(s); shot(s, "a1_checked")
        faults("slow /big.mov 400", "slow Volumes/HIT/ 300")
        start(s, mountPoint(t)); wait(1.5)
        shot(s, "a2_copying")
        faults(); waitFor("copy") { s.copyJob!.isActive }
        shot(s, "a3_copied")
        s.step = 4; shot(s, "a4_last_look")
        Seen.look(s); shot(s, "a5_green")
        s.formatFor = .windows; shot(s, "a6_green_windows"); s.formatFor = nil
        let one = names(mountPoint(t) + "/HIT").first { $0.hasSuffix(".mov") }!
        let was = aside(mountPoint(t) + "/HIT/" + one)
        looksAgain(); wait(2); s.step = 4; shot(s, "a7_one_is_gone"); s.step = 2; shot(s, "a8_one_is_gone_step_2")
        precondition(rename(was, mountPoint(t) + "/HIT/" + one) == 0)
        unplug(t); looksAgain(); s.step = 4; shot(s, "a9_target_away"); s.step = 2; shot(s, "b1_target_away_step_2")
        unplug("HIT")
        faults("refuse 22 \(mountPoint("ORPHAN"))/Day3")
        plug("ORPHAN", "orphan", uuid: uuidB); plugTarget(t)
        let o = state("ORPHAN")
        check(o); copy(o, mountPoint(t)); shot(o, "c1_copied")
        o.step = 3; shot(o, "c2_to_read_out"); readOut(o, mountPoint(t))
        o.step = 3; shot(o, "c3_read_out"); o.step = 4; shot(o, "c4_open_points"); o.step = 2; shot(o, "c5_step_2")
        unplug("ORPHAN"); o.step = 4; shot(o, "c6_not_plugged_in")

    case "biglist":
        // the lists of a copy of half a million files, and all of them to be looked for
        let d = folder(R + "/log").path, n = 500_000
        var b = Data("status\tsize\tsha256_found\tdst_relpath\tmanifest_line\tfile_state\n".utf8)
        var m = Data("status\tsize\tmtime\tbirthtime\tsrc_ino\tsha256\trelpath\tdst_relpath\tdst_mtime\tbad_bytes\tlacking\tmtime_ns\tfork\tstamp\n".utf8)
        let sum = String(repeating: "ab", count: 32)
        for i in 0 ..< n {
            let p = "Shoots/2026-05-\(i % 31)/Card \(i % 7)/C\(i).MP4"
            b.append(Data("OK\t123456789\t\(sum)\t\(p)\t\(i)\t1f2e3d4c5b6a7988\n".utf8))
            m.append(Data("OK\t123456789\t1780000000\t1780000000\t\(i)\t\(sum)\t\(p)\t\(p)\t1780000000\t0\t\t0\t\t\n".utf8))
        }
        try! b.write(to: URL(fileURLWithPath: d + "/copy_verify.verified.tsv"))
        try! m.write(to: URL(fileURLWithPath: d + "/copy.manifest.tsv"))
        try! Data("kind\tdetail\trelpath\n".utf8).write(to: URL(fileURLWithPath: d + "/copy.problems.tsv"))
        _ = folder(R + "/files")
        Seen.measure(d, R + "/files", n)

    default: return false
    }
    return true
}

func time(_ what: String, _ f: () -> Void) { let t = uptime(); f(); print("  ", what, String(format: "%.1f s", uptime() - t)) }
