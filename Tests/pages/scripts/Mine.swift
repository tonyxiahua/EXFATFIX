import SwiftUI
import AppKit
import ExFATCore

/// What came in after the pages were built: files gone on both sides, a wrong copy made before the check, a read-out that ends with the app.
@MainActor func mine() -> Bool {
    switch what {
    case "goneboth":
        // the person deletes a folder on the disk - and has deleted it in the copy, too
        plug("BASE", "later")
        let s = state("BASE")
        check(s); copy(s)
        same("copy", s.copyJob!.state, .finished(0))
        become("BASE", "base", more: -9 * Int64(cluster))
        try! fm.createDirectory(atPath: R + "/aside", withIntermediateDirectories: true)
        precondition(rename(R + "/target/BASE/Day2", R + "/aside/Day2") == 0)
        looksAgain()
        check(s)
        page("deleted on both sides", s)
        press("再拷一次（拷过的跳过）", s)
        page("copied again", s)
        expect("in the list", list(s.copyJob!.logDir, "copy").contains("GONE_BOTH×1"), "\(list(s.copyJob!.logDir, "copy"))")
        same("nothing is lacking", s.lacking, 0)
        expect("the title says what is the matter", Seen.copyHead(s).contains("两边都没有了"), Seen.copyHead(s))
        same("not sent to the read-out", s.readOut, .notNeeded)
        notSafe(s, "盘上和拷贝里都没有了")
        expect("says what to do", Seen.advice(s).contains("是你删的，点“看过了”"), Seen.advice(s))
        same("the page with the copy says so too", Seen.savePage(s).title, "拷完了，还有一件事要你看")
        expect("with the names", Seen.text(s).contains("盘上和拷贝里都没有了") && Seen.offers(s, "看过了"), Seen.text(s))
        same("no tick yet", s.mark(.save), .partly)
        Seen.pictureOfList(s, "list_goneboth.png")
        KeptDisk.allWritten()
        let k = KeptDisk.load(s.id)
        same("it is written down for another day", k?.copy?.lacks?.both.count, 1)
        expect("the person has looked", Seen.setAside(s))
        same("now all is there", Seen.savePage(s).title, "都拷好了，逐个核对过")
        same("and the tick", s.mark(.save), .done)
        safe(s)
        page("looked again", s)
        allThere("base")

    case "wrongcopy":
        // copied before there was a check; the check finds that a file's place was given to another one: what was copied of it is wrong
        plug("OVER", "over")
        let s = state("OVER")
        copy(s)
        same("copy", s.copyJob!.state, .finished(0))
        check(s)
        same("left out from now on", s.report!.skipForCopy, ["Card/small.mov"])
        page("checked after the copy", s)
        let steps = follow(s)
        page("followed the page", s)
        expect("the page comes to an end", steps.count < 8, "\(steps)")
        print("   advice:", Seen.advice(s))
        if !Seen.green(s) { expect("only the person can go on: the page says how", !Seen.advice(s).isEmpty, "\(Seen.points(s))") }
        expect("the page says that the copy of the lost file is wrong", s.lostBefore.contains { $0.contains("没了内容：拷贝里的那份多半是别的文件的") }, "\(s.lostBefore)")
        allThere("over")

    case "wrongcopy_again":
        // the same; the person presses on with the copy instead
        plug("OVER", "over")
        let s = state("OVER")
        copy(s); check(s)
        again(s)
        page("copied again after the check", s)
        expect("the wrong copy is in the list", list(s.copyJob!.logDir, "copy").contains("OVERWRITTEN_IN_COPY×1"), "\(list(s.copyJob!.logDir, "copy"))")
        same("nothing is lacking that anybody could get", s.lacking, 0)
        expect("the title says what is the matter", Seen.copyHead(s).contains("内容多半是别的文件的"), Seen.copyHead(s))
        let steps = follow(s)
        page("followed the page", s)
        expect("the page comes to an end", steps.count < 8, "\(steps)")
        expect("not green without a word from the person", !Seen.green(s), "\(Seen.points(s))")
        expect("the page says what to do with the wrong copy", Seen.advice(s).contains("打开看看拷贝里的对不对，再点“看过了”"), Seen.advice(s))
        expect("the person has looked", Seen.setAside(s))
        expect("the check was made before the last copy: one more look is wanted", Seen.asksToLook(s), "\(Seen.points(s))")
        follow(s)
        expect("green", Seen.green(s), "\(Seen.points(s))")
        expect("but the page says that the copy of the lost file is wrong", s.lostBefore.contains { $0.contains("没了内容：拷贝里的那份多半是别的文件的") }, "\(s.lostBefore)")
        expect("nobody says that it was read out", !Seen.copyHead(s).contains("都直接从盘上读出来了"), Seen.copyHead(s))
        // the person deletes the wrong copy
        try! fm.createDirectory(atPath: R + "/aside", withIntermediateDirectories: true)
        precondition(rename(R + "/target/OVER/Card/small.mov", R + "/aside/small.mov") == 0)
        again(s)
        page("the wrong copy is gone", s)
        follow(s)
        expect("safe now", Seen.green(s), "\(Seen.points(s))")
        expect("and the lost file is named as lost", s.lostBefore.contains { $0.contains("没了内容：没法拷") }, "\(s.lostBefore)")
        allThere("over")

    case "shorter":
        // the person has cut a film in the copy shorter: the check of the copies tells it, and the next copy leaves it as it is
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s)
        wait(1.2)
        let film = R + "/target/BASE/b.mov"
        truncate(film, 1 << 20)
        s.copyAgain(s.copyJob!); waitFor("copy") { s.copyJob!.isActive }
        page("a film in the copy is shorter now", s)
        follow(s)
        page("followed the page", s)
        expect("comes to an end", Seen.green(s), "\(Seen.points(s))")
        same("all of the film is there again", (try? fm.attributesOfItem(atPath: film))?[.size] as? Int, 3 << 20)
        same("and the person's version beside it", (try? fm.attributesOfItem(atPath: R + "/target/BASE/b (旧的不完整版本 1).mov"))?[.size] as? Int, 1 << 20)
        allThere("base")

    default: return false
    }
    return true
}
