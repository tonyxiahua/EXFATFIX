import SwiftUI
import AppKit
import ExFATCore

/// What a second reader found: two or three things at once - a second copy that was stopped, a disk that is away, a password that nobody typed.
@MainActor func fourth() -> Bool {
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
    case "x_two_gone":
        // A: copied to T, the rest read out to U, all green; a second copy is begun and stopped; then the files that were read out are not there any more
        let U = mountPoint("U")
        faults(refused())
        plug("DROP", "drop"); plugTarget(); plugTarget("U", uuid: uuidU)
        let s = state("DROP")
        check(s); copy(s, T); readOut(s, U)
        page("all is there, on two disks", s)
        faults(refused(), "slow Volumes/DROP/ 700")
        start(s, U + "/second")
        waitFor("a file of it") { s.copyJob!.isActive && s.copyJob!.copy.filesCopied < 1 }
        s.copyJob!.stop(); waitFor("stop") { s.copyJob!.isActive }
        faults(refused())
        page("the second copy was stopped", s)
        let at = s.extractJob!.destination, aside = folder(U + "/elsewhere").path + "/x"
        withoutFaults { precondition(rename(at, aside) == 0) }
        looksAgain()
        page("and what was read out is gone", s)
        _ = Seen.savePage(s)
        print("   saving", s.saving, "readOutGone", s.readOutGone, "mark", s.mark(.save), "main:", Seen.shown(s).buttons.filter { $0.main }.map { $0.title })
        expect("the page says that what was read out is gone", Seen.text(s).contains("读出的文件不在原来的地方了"), Seen.text(s))
        expect("the main button is not “换格式”", !Seen.shown(s).buttons.contains { $0.main && $0.title == "换格式" }, Seen.text(s))
        // where the button leads, and where that leads back to
        s.go(.format); print("   FORMAT: " + Seen.text(s))
        if let b = Seen.offers(Seen.shown(s)).first(where: { $0.title == "去看看" }) { b.run(); print("   去看看 -> " + Seen.text(s)) }

    case "x_two_refused":
        // D: the first copy lacks 12; a second one is stopped; the read-out is refused, or has errors
        guard Seen.canAskForPassword("yes") else { return true }
        let U = mountPoint("U")
        faults("locked", refused())
        plug("DROP", "drop"); plugTarget(); plugTarget("U", uuid: uuidU)
        let s = state("DROP")
        check(s); copy(s, T)
        page("copied to T, 12 are lacking", s)
        faults("locked", refused(), "slow Volumes/DROP/ 700")
        start(s, U)
        waitFor("a file of it") { s.copyJob!.isActive && s.copyJob!.copy.filesCopied < 1 }
        s.copyJob!.stop(); waitFor("stop") { s.copyJob!.isActive }
        faults("locked", refused())
        page("the second copy was stopped", s)
        _ = Seen.savePage(s); let before = Seen.text(s)
        _ = Seen.canAskForPassword("no")
        expect("read out", press("读出来", s))
        page("no password", s)
        _ = Seen.savePage(s)
        print("   read-out:", s.extractJob.map { "\($0.state)" } ?? "-")
        expect("the page says what came of it", Seen.text(s) != before, Seen.text(s))
        _ = Seen.canAskForPassword("yes")
        faults("locked", refused(), "raw 5 \(offsets("drop")[1]) 262144")
        expect("read out", press("读出来", s))
        page("one folder could not be read", s)
        _ = Seen.savePage(s)
        print("   read-out:", s.extractJob.map { "\($0.state) code \(String(describing: $0.code)) \($0.stats)" } ?? "-")
        expect("the page says that a folder could not be read", Seen.text(s).contains("读不到"), Seen.text(s))

    case "x_away_title":
        // B: both parts are done on T, one file is lacking; then T is not plugged in
        faults(refused(), "refuse 13 \(mountPoint("DROP"))/Day00/a.mov")
        plug("DROP", "drop"); plugTarget()
        let s = state("DROP")
        check(s); save(s, T)
        page("one is lacking", s)
        unplug("T"); looksAgain()
        page("T is away", s)
        _ = Seen.savePage(s)
        print("   saving", s.saving, "onlyThere", s.onlyThere, "key", Seen.shown(s).key)
        expect("does not say that all is well", !title(s).contains("全部一致"), Seen.text(s))
        expect("says that one is lacking", Seen.text(s).contains("1 项") || Seen.text(s).contains("1 个"), Seen.text(s))

    case "x_away_anew":
        // B2: the first part is on T; T goes away while the second part is copied; the copy is made anew, on U
        let U = mountPoint("U")
        faults(refused(), "slow Volumes/DROP/ 400")
        plug("DROP", "drop"); plugTarget()
        let s = state("DROP")
        check(s); save(s, T, waits: false)
        waitFor("the second part") { (s.copyJob?.copy.filesCopied ?? 0) < 1 }
        unplug("T")
        waitFor("the end of it") { s.isBusy }
        faults(refused())
        page("T went away in the second part", s)
        plugTarget("U", uuid: uuidU); looksAgain()
        page("U is there", s)
        s.step = 2
        print("   readsFirst", s.readsFirst)
        let f = folder(U)
        s.save(to: f, at: CopyJob.place(in: f, source: s.volume), mode: .full, trash: true)
        waitFor("both parts") { s.isBusy }
        page("copied anew, to U", s)
        _ = Seen.savePage(s)
        print("   missing on U:", missing("drop", [U]).count, "onlyThere", s.onlyThere)
        expect("does not say that all is well", !title(s).contains("全部一致"), Seen.text(s))

    case "x_grown", "x_threesome", "x_maconly":
        // C: a folder that the Mac does not open holds files that it would show, and one that it would not: copied without a check, then checked
        let image = String(what.dropFirst(2)), m = mountPoint(image.uppercased())
        faults("refuse 22 \(m)/Wedding", "refuse 22 \(m)/Untitled", "refuse 22 \(m)/FromWindows")
        plug(image.uppercased(), image)
        let s = state(image.uppercased())
        if phase == "checked" { check(s) }
        copy(s)
        if phase != "checked" { check(s) }
        page("copied" + (phase == "checked" ? " after the check" : ", checked after it"), s)
        let g = s.lacks(s.basis!)
        print("   missing:", missing(image).count, missing(image).prefix(60).joined(separator: " "))
        print("   hidden", s.hiddenFiles, "lacking", s.lacking, "else", s.lackingElse, "onlyThere", s.onlyThere, "also", s.alsoCounted(g), "folders", g.folders.first, "notShown", s.basis!.copy.notShown)
        readOut(s)
        page("read out", s)
        print("   missing after:", missing(image).count)

    case "x_twopart_folder":
        // C2: both parts; the first one gets only a part of what is in a folder (its visible files are the copy's), and the Mac does not open that folder
        let image = phase.isEmpty ? "grown" : phase, m = mountPoint(image.uppercased())
        faults("refuse 22 \(m)/Wedding", "refuse 22 \(m)/Untitled", "refuse 22 \(m)/FromWindows")
        plug(image.uppercased(), image)
        let s = state(image.uppercased())
        check(s); save(s)
        page("both parts", s)
        let g = s.lacks(s.basis!), h = s.stillLacks(s.basis!)
        print("   missing:", missing(image).count, missing(image).prefix(60).joined(separator: " "))
        print("   hidden", s.hiddenFiles, "lacking", s.lacking, "else", s.lackingElse, "onlyThere", s.onlyThere, "also", s.alsoCounted(h), "lacks", g.folders.first, "still", h.folders.first, "stillUnread", s.stillUnread(s.basis!))
        follow(s)
        page("followed", s)
        print("   missing after:", missing(image).count)

    case "x_between_part":
        // E: the first part could not read one folder, and the disk comes off while it is checked
        faults(refused(), "slow target/DROP_Mac 300", "raw 5 \(offsets("drop")[1]) 262144")
        plug("DROP", "drop")
        let s = state("DROP")
        faults(refused(), "slow target/DROP_Mac 300")
        check(s)
        faults(refused(), "slow target/DROP_Mac 300", "raw 5 \(offsets("drop")[1]) 262144")
        save(s, waits: false)
        waitFor("the check of what was read out") { s.extractJob!.state != .verifying }
        unplug("DROP")
        waitFor("the first part") { s.extractJob!.isActive }
        page("the first part has ended, not whole; the disk is away", s)
        print("   read-out:", "\(s.extractJob!.state) code \(String(describing: s.extractJob!.code)) \(s.extractJob!.stats)", "complete", s.extractJob!.isComplete)
        expect("does not say that the first part is done", !title(s).contains("第 1 段做完了"), Seen.text(s))

    case "x_between_gone":
        // E2: the first part is done, the disk off; what was read out is moved away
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
        let at = s.extractJob!.destination
        withoutFaults { precondition(rename(at, folder(R + "/aside").path + "/x") == 0) }
        plug("DROP", "drop"); looksAgain()
        page("what was read out is gone", s)
        print("   found", s.extractJob!.found.map { "\($0)" } ?? "-")
        expect("says so", Seen.savePage(s).title != "第 1 段做完了" || Seen.text(s).contains("不在"), Seen.text(s))
        expect("goes on", press("接着拷", s))
        page("then", s)

    case "x_fine":
        // F: a small disk that is all right is checked once more, and that fails
        plug("SMALLOK", "smallok", size: 2_000_000_000_000)
        let s = state("SMALLOK")
        check(s)
        page("checked", s)
        faults("dead 6 2")
        check(s)
        page("the second check failed", s)
        print("   state:", s.check.state)
        faults("rawslow 60")
        s.startCheck(); wait(0.6)
        s.check.stop(); waitFor("stop") { s.check.isActive }
        page("the third one was stopped", s)

    case "x_changed":
        // G: copied; then files are added; the check sees them, but something writes to the disk meanwhile
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s)
        page("copied", s)
        become("BASE", "later", more: 9 * Int64(cluster))
        looksAgain()
        faults("rawslow 60")
        s.startCheck()
        wait(0.5)
        used("BASE", more: Int64(cluster))
        waitFor("check") { s.check.isActive }
        faults()
        page("checked once more, the disk was written to meanwhile", s)
        print("   key", s.report?.key ?? "nil", "changedMeanwhile", s.report?.changedMeanwhile ?? false, "files", s.report?.totals.files ?? -1, "copy has", s.copyJob!.copy.filesCopied, "fits", s.fits(s.copyJob!))
        print("   missing:", missing("later"))
        _ = Seen.savePage(s)
        expect("does not say that all is there", !title(s).hasPrefix("都拷好了"), Seen.text(s))
        expect("no tick", s.mark(.save) != .done, "\(s.mark(.save))")

    case "x_orphan":
        // H: something on the disk belongs to no file that anybody can find
        faults("refuse 22 \(mountPoint("ORPHAN"))/Day3")
        plug("ORPHAN", "orphan")
        let s = state("ORPHAN")
        check(s); copy(s); readOut(s)
        page("read out", s)
        _ = Seen.settle(s, "Day3")
        page("the person has looked at the folder", s)
        _ = Seen.savePage(s)
        print("   mark", s.mark(.save), "words:", Seen.shown(s).words, "missing", missing("orphan").count)
        expect("does not say that all is there", !title(s).hasPrefix("都拷好了"), Seen.text(s))

    case "x_small":
        // H2: the same on a disk without any hidden folder: 3 MB that no file points to
        plug("SMALL", "small", size: 7_864_320_000_000)
        let s = state("SMALL")
        check(s); copy(s)
        page("copied", s)
        _ = Seen.savePage(s)
        print("   mark", s.mark(.save), "words:", Seen.shown(s).words, "missing", missing("small"))

    case "x_forget":
        // I: both parts are done, one file is lacking; the person wants it read out, and then says no to the password
        guard Seen.canAskForPassword("yes") else { return true }
        faults("locked", refused(), "refuse 13 \(mountPoint("DROP"))/Day00/a.mov")
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); save(s)
        page("one is lacking", s)
        let was = title(s)
        _ = Seen.canAskForPassword("no")
        expect("read out", press("读出来", s))
        page("no password", s)
        expect("as before: one is lacking", title(s) == was, "was “\(was)”, is “\(title(s))”: " + Seen.text(s))
        _ = Seen.canAskForPassword("yes")
        expect("read out", press("读出来", s))
        page("with the password", s)

    case "x_forget_U":
        // I with the read-out on another disk
        guard Seen.canAskForPassword("yes") else { return true }
        let U = mountPoint("U")
        faults("locked", refused())
        plug("DROP", "drop"); plugTarget(); plugTarget("U", uuid: uuidU)
        let s = state("DROP")
        check(s); readOut(s, U)
        faults("locked", refused(), "refuse 13 \(mountPoint("DROP"))/Day00/a.mov")
        copy(s, T)
        page("one is lacking", s)
        _ = Seen.savePage(s)
        let was = title(s)
        print("   SAYS:", Seen.text(s))
        _ = Seen.canAskForPassword("no")
        expect("read out", press("读出来", s))
        page("no password", s)
        expect("as before: one is lacking", title(s) == was, "was “\(was)”, is “\(title(s))”: " + Seen.text(s))
        _ = Seen.canAskForPassword("yes")
        expect("read out", press("读出来", s))
        page("with the password", s)
        print("   read-out is at", s.extractJob!.destination, "files", s.extractJob!.stats.files, "there already", s.extractJob!.stats.alreadyThere)
        expect("it has gone on where it was", s.extractJob!.destination.hasPrefix(U) && s.extractJob!.stats.alreadyThere == 12, "\(s.extractJob!.destination) \(s.extractJob!.stats)")

    case "x_into_U":
        // K1: the read-out is on U, the copy on T lacks one more: where does it go?
        let U = mountPoint("U")
        faults(refused())
        plug("DROP", "drop"); plugTarget(); plugTarget("U", uuid: uuidU)
        let s = state("DROP")
        check(s); readOut(s, U)
        faults(refused(), "refuse 13 \(mountPoint("DROP"))/Day00/a.mov")
        copy(s, T)
        page("one is lacking", s)
        let said = Seen.savePage(s).text
        expect("read out", press("读出来", s))
        print("   it said: \(said)  it went to: \(s.extractJob!.target.name)")
        expect("it goes where the page says", said.contains("“\(s.extractJob!.target.name)”"), said)
        page("read out", s)

    case "x_between_forget":
        // I2: the first part is stopped in the middle, then the password is refused
        guard Seen.canAskForPassword("yes") else { return true }
        faults("locked", refused())
        plug("DROP", "drop")
        let s = state("DROP")
        check(s)
        faults("locked", refused(), "rawslow 150")
        save(s, waits: false)
        waitFor("the first files") { (s.extractJob?.stats.files ?? 0) < 5 && s.extractJob?.isActive == true }
        s.extractJob!.stop(); waitFor("stop") { s.extractJob!.isActive }
        faults("locked", refused())
        page("stopped after some files", s)
        _ = Seen.canAskForPassword("no")
        expect("go on", press("接着读", s))
        page("no password", s)

    case "x_twice":
        // J: one file could not be copied, it is read out; later the Mac gives it after all
        faults(refused(), "refuse 13 \(mountPoint("DROP"))/Day00/a.mov")
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); save(s)
        expect("read out", press("读出来", s))
        page("all is there", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        faults(refused())
        again(s)
        page("copied once more: the Mac gives it now", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s), "files on the disk:", (try! JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: OUT + "/img/drop.files.json"))) as! [String: Any]).count)
        let all = (try! JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: OUT + "/img/drop.files.json"))) as! [String: Any]).count
        says(s, "\(all) 个文件都在")

    case "x_taken":
        // J2: files of the copy, and of what was read out, were moved away, and the person said so
        faults(refused())
        plug("DROP", "drop"); plugTarget()
        let s = state("DROP")
        check(s); save(s, T)
        let top = s.extractJob!.destination
        let some = (fm.subpaths(atPath: top) ?? []).filter { $0.hasSuffix(".mov") }.sorted()
        for (i, f) in some.enumerated() where i < 11 { withoutFaults { precondition(rename(top + "/" + f, folder(R + "/aside").path + "/y\(i)") == 0) } }
        looksAgain()
        page("11 of 12 are gone", s)
        expect("the person has looked", press("看过了", s))
        page("the person took them", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        print("   lost:", s.lost.map { $0.text })
        let all = (try! JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: OUT + "/img/drop.files.json"))) as! [String: Any]).count
        says(s, "\(all - 11) 个文件都在"); says(s, "11 个读出来的没有了"); saysNot(s, "一字不差")
        safe(s)
        s.formatFor = .mac
        s.go(.format); print("   GREEN PAGE:", Seen.text(s))
        expect("the green page tells of them", Seen.text(s).contains("11"), Seen.text(s))

    case "x_trash_badge":
        // K3: the system does not let the copier look into the Trash; it is read out instead
        faults("refuse 1 \(mountPoint("TRASH"))/.Trashes")
        plug("TRASH", "trash")
        let s = state("TRASH")
        check(s); copy(s)
        page("copied", s)
        follow(s)
        page("followed", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s), "missing", missing("trash"))
        saysNot(s, "废纸篓没拷")
        expect("all is there", missing("trash").isEmpty, "\(missing("trash"))")

    case "x_notice":
        // K4: what the notification says at the end of both parts
        faults(refused(), "refuse 13 \(mountPoint("DROP"))/Day00/a.mov")
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); save(s)
        _ = Seen.savePage(s)
        print("   page:", title(s), " head:", Seen.copyHead(s))
        same("the notification says what the page says", s.endTitle ?? "-", title(s))
        says(s, "还差 1 项")

    case "x_hole":
        // a film has a spot that the Mac cannot read, and there are files that it does not see: both parts, as the button does it; then what the page puts forward
        faults("refuse 22 \(mountPoint("PROBLEMS"))/Win", "bad Volumes/PROBLEMS/clip.mov 4096 4096")
        plug("PROBLEMS", "problems")
        let s = state("PROBLEMS")
        check(s); save(s)
        page("both parts", s)
        _ = Seen.savePage(s)
        print("   SAYS:", Seen.text(s))
        print("   saving", s.saving, "readOut", s.readOut, "copyDone", s.copyDone, "damaged", s.damaged, "offers a read-out:", Seen.offers(s, "读出来") || Seen.offers(s, "再读一次"))
        follow(s)
        page("followed the page", s)
        print("   missing:", missing("problems"))
        expect("the whole film is somewhere", missing("problems").isEmpty, "\(missing("problems"))")

    case "x_hole_first":
        // the same with the copy first: what does the page say before the read-out?
        faults("refuse 22 \(mountPoint("PROBLEMS"))/Win", "bad Volumes/PROBLEMS/clip.mov 4096 4096")
        plug("PROBLEMS", "problems")
        let s = state("PROBLEMS")
        check(s); copy(s)
        page("copied", s)
        _ = Seen.savePage(s)
        print("   SAYS:", Seen.text(s))
        expect("does not say that all that the Mac sees is copied", !title(s).contains("Mac 看得到的都拷好了"), title(s))
        follow(s)
        page("followed the page", s)
        print("   missing:", missing("problems"))

    case "x_low_folder":
        // C3: an ordinary folder with a clip that the Mac does not show (its entry is damaged), and the Mac cannot read that folder
        faults("refuse 5 \(mountPoint("CARD"))/Day1")
        plug("CARD", "entrybad")
        let s = state("CARD")
        check(s); save(s)
        page("both parts", s)
        let g = s.lacks(s.basis!), h = s.stillLacks(s.basis!)
        print("   missing:", missing("entrybad"))
        print("   hidden", s.hiddenFiles, "lacking", s.lacking, "else", s.lackingElse, "onlyThere", s.onlyThere, "also", s.alsoCounted(h), "lacks", g.folders.first, "still", h.folders.first, "stillUnread", s.stillUnread(s.basis!))
        _ = Seen.savePage(s)
        print("   SAYS:", Seen.text(s))
        says(s, "还差 1 项")
        follow(s)
        page("followed the page", s)
        print("   missing:", missing("entrybad"))
        expect("all is there", missing("entrybad").isEmpty, "\(missing("entrybad"))")

    case "x_low_folder_first":
        // the same, copied first (no password at hand), or without a check
        faults("refuse 5 \(mountPoint("CARD"))/Day1")
        plug("CARD", "entrybad")
        let s = state("CARD")
        if phase == "unchecked" { copy(s); check(s) } else { check(s); copy(s) }
        page("copied", s)
        print("   missing:", missing("entrybad"))
        _ = Seen.savePage(s)
        print("   SAYS:", Seen.text(s))
        print("   hidden", s.hiddenFiles, "lacking", s.lacking, "else", s.lackingElse, "onlyThere", s.onlyThere, "notShown", s.basis!.copy.notShown)
        says(s, "还差 2 项"); saysNot(s, "Mac 看得到的都拷好了")

    case "x_mixed":
        // C: a folder that has grown beyond the line: what Windows put into its second part, the Mac cannot see; and it does not open the folder at all
        faults("refuse 22 \(mountPoint("MIXED"))/Wedding")
        plug("MIXED", "mixed")
        let s = state("MIXED")
        if phase == "unchecked" { copy(s); check(s) } else if phase == "first" { check(s); copy(s) } else { check(s); save(s) }
        page("copied", s)
        let g = s.lacks(s.basis!), h = s.stillLacks(s.basis!)
        print("   missing:", missing("mixed").count)
        print("   hidden", s.hiddenFiles, "lacking", s.lacking, "else", s.lackingElse, "onlyThere", s.onlyThere, "also", s.alsoCounted(h), "lacks", g.folders.first, "still", h.folders.first, "stillUnread", s.stillUnread(s.basis!), "notShown", s.basis!.copy.notShown)
        _ = Seen.savePage(s)
        print("   SAYS:", Seen.text(s))
        says(s, phase.isEmpty ? "还差 200 项" : "还差 205 项")
        follow(s)
        page("followed the page", s)
        print("   missing:", missing("mixed").count)
        expect("all is there", missing("mixed").isEmpty, "\(missing("mixed").count)")

    case "x_again_stop":
        // a copy that has everything is gone over once more, and stopped
        plug("BASE", "base"); plugTarget()
        let s = state("BASE")
        check(s); copy(s, T)
        page("complete", s)
        faults("slow Volumes/T/BASE/ 1500")
        s.step = 2
        s.copyAgain(s.copyJob!); wait(1)
        s.copyJob!.stop(); waitFor("stop") { s.copyJob!.isActive }
        faults()
        page("run again, and stopped", s)
        print("   missing:", missing("base", [T]))
        expect("it was stopped", s.copyJob!.state == .stopped, "\(s.copyJob!.state)")
        expect("go on", press("接着拷", s)); waitFor("copy") { s.copyJob!.isActive }
        page("gone on", s)
        same("all is there", title(s), "都拷好了，逐个核对过")

    case "x_part1_off":
        // the disk comes off in the middle of the first part
        faults(refused(), "rawslow 150")
        plug("DROP", "drop")
        let s = state("DROP")
        check(s)
        save(s, waits: false)
        waitFor("the first files") { (s.extractJob?.stats.files ?? 0) < 4 && s.extractJob?.isActive == true }
        unplug("DROP")
        waitFor("the first part") { s.extractJob!.isActive }
        faults(refused())
        page("the disk is away", s)
        print("   read-out:", "\(s.extractJob!.state) code \(String(describing: s.extractJob!.code)) \(s.extractJob!.stats)")
        _ = Seen.savePage(s)
        print("   SAYS:", Seen.text(s))
        plug("DROP", "drop"); looksAgain()
        page("the disk is back", s)

    case "x_part1_target_off":
        // the disk that everything goes to comes off in the middle of the first part
        faults(refused(), "rawslow 150")
        plug("DROP", "drop"); plugTarget()
        let s = state("DROP")
        check(s)
        save(s, T, waits: false)
        waitFor("the first files") { (s.extractJob?.stats.files ?? 0) < 4 && s.extractJob?.isActive == true }
        unplug("T")
        waitFor("the end of it") { s.isBusy }
        faults(refused())
        page("T is away", s)
        print("   read-out:", "\(s.extractJob!.state) code \(String(describing: s.extractJob!.code)) \(s.extractJob!.stats)", "next", s.nextCopy != nil)
        _ = Seen.savePage(s)
        print("   SAYS:", Seen.text(s))
        plugTarget(); looksAgain()
        page("T is back", s)
        follow(s, T)
        page("followed the page", s)
        print("   missing:", missing("drop", [T]))

    case "x_key_nil":
        // L: macOS writes to the disk while it is checked (its index, say); then everything is saved in two parts
        faults(refused())
        plug("DROP", "drop")
        let s = state("DROP")
        faults(refused(), "rawslow 60")
        s.startCheck()
        wait(0.5)
        used("DROP", more: Int64(cluster))
        waitFor("check") { s.check.isActive }
        faults(refused())
        print("   key", s.report?.key ?? "nil", "changedMeanwhile", s.report?.changedMeanwhile ?? false, "whole", s.report?.isWhole ?? false, "hidden", s.hiddenFiles)
        page("checked, and the disk was written to meanwhile", s)
        save(s)
        page("both parts", s)
        print("   missing:", missing("drop"))
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        print("   hiddenLeft", s.hiddenLeft, "othersLeft", s.othersLeft, "stillUnread", s.stillUnread(s.basis!), "mark", s.mark(.save))
        expect("does not say that something is lacking", !title(s).contains("还差"), title(s))
        s.go(.format); print("   FORMAT PAGE:", Seen.text(s))
        follow(s)
        page("followed the page", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        same("all is there", title(s), "都拷好了，逐个核对过")

    case "x_dim":
        // L2: a spot in the map of what is in use cannot be read, ever
        faults(refused(), "raw 5 \(720896 * 512 + 4096) 4096")
        plug("DROP", "drop")
        let s = state("DROP")
        check(s)
        print("   key", s.report?.key ?? "nil", "whole", s.report?.isWhole ?? false, "hidden", s.hiddenFiles, "incomplete", s.report?.incomplete ?? [])
        page("checked", s)
        save(s)
        page("both parts", s)
        print("   missing:", missing("drop"))
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        print("   hiddenLeft", s.hiddenLeft, "othersLeft", s.othersLeft, "stillUnread", s.stillUnread(s.basis!), "mark", s.mark(.save))
        expect("does not say that something is lacking", !title(s).contains("还差"), title(s))
        same("what was seen is there", title(s), "看到的都拷好了"); says(s, "体检有一部分没看到")
        if press("再体检一次", s) { page("checked once more", s); _ = Seen.savePage(s); print("   SAYS:", Seen.text(s)) }
        s.go(.format); print("   FORMAT PAGE:", Seen.text(s))

    case "x_one_folder":
        // L3: one of the folders that the Mac does not see cannot be read at the check, and can be later
        let off = offsets("drop")
        faults(refused(), "raw 5 \(off[0]) 262144")
        plug("DROP", "drop")
        let s = state("DROP")
        check(s)
        print("   key", s.report?.key ?? "nil", "whole", s.report?.isWhole ?? false, "hidden", s.hiddenFiles, "unread folders", s.report?.unreadFolders ?? -1)
        page("checked", s)
        if phase != "stays" { faults(refused()) }
        save(s)
        page("both parts", s)
        print("   missing:", missing("drop"))
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        print("   hiddenLeft", s.hiddenLeft, "othersLeft", s.othersLeft, "stillUnread", s.stillUnread(s.basis!), "mark", s.mark(.save))
        follow(s)
        page("followed the page", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        s.go(.format); print("   FORMAT PAGE:", Seen.text(s))
        print("   missing:", missing("drop"))
        expect("all is there", missing("drop").isEmpty, "\(missing("drop"))")

    case "x_small_disturbed":
        // L4: the same on a small disk that is all right
        plug("SMALLOK", "smallok", size: 2_000_000_000_000)
        let s = state("SMALLOK")
        faults("rawslow 60")
        s.startCheck()
        wait(0.5)
        used("SMALLOK", more: Int64(cluster))
        waitFor("check") { s.check.isActive }
        print("   changedMeanwhile", s.report?.changedMeanwhile ?? false, "level", "\(String(describing: s.report?.verdict.level))")
        page("checked, and the disk was written to meanwhile", s)
        print("   SAYS:", Seen.text(s))
        faults("rawslow 400")
        s.startCheck(); wait(1)
        s.check.stop(); waitFor("stop") { s.check.isActive }
        print("   state:", s.check.state)
        page("the second one was stopped", s)
        print("   SAYS:", Seen.text(s))

    case "x_again_stop2":
        // M: a copy that has everything is gone over once more, and stopped right away
        plug("BASE", "base")
        let s = state("BASE")
        check(s); copy(s)
        page("complete", s)
        faults("slow Volumes/BASE/ 1500")
        s.step = 2; s.copyAgain(s.copyJob!)
        wait(1)
        s.copyJob!.stop(); waitFor("stop") { s.copyJob!.isActive }
        faults()
        page("run again, and stopped", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s), "missing:", missing("base"))
        s.go(.format); print("   FORMAT PAGE:", Seen.text(s))

    case "x_T_dead":
        // N: both parts are done on T, all is there; T breaks down for good, and everything is to be saved anew, to U
        let U = mountPoint("U")
        faults(refused())
        plug("DROP", "drop"); plugTarget()
        let s = state("DROP")
        check(s); save(s, T)
        page("all is there", s)
        unplug("T"); plugTarget("U", uuid: uuidU); looksAgain()
        page("T is away for good", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        print("   readsFirst", s.readsFirst, "readOutCovers", s.readOutCovers, "hidden", s.hiddenFiles)
        let f = folder(U)
        s.step = 2
        s.save(to: f, at: CopyJob.place(in: f, source: s.volume), mode: .full, trash: true)
        waitFor("the new copy") { s.isBusy }
        looksAgain()
        page("copied anew, to U", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        print("   missing on U:", missing("drop", [U]).count, "rests on:", s.basis?.target.name ?? "nothing")
        expect("all of it is on U", missing("drop", [U]).isEmpty, "\(missing("drop", [U]))")
        same("and the page says so", title(s), "都拷好了，逐个核对过")
        let d = Seen.shown(s), all = (d.buttons + d.more + d.rows.flatMap { $0.buttons }).map { $0.title + ($0.enabled ? "" : " –") }
        print("   offers:", all)
        expect("the disk can be formatted next", all.contains("换格式"), "\(all)")
        s.go(.format); print("   FORMAT PAGE:", Seen.text(s))
        print("   mark", s.mark(.save))
        if press("再试没拷好的", s) {
            looksAgain()
            page("tried once more", s)
            _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
            print("   missing on U:", missing("drop", [U]).count)
        }
        check(s)
        page("checked once more", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        print("   missing on U:", missing("drop", [U]).count)

    case "x_T_dead_one":
        // N2: nothing hidden; the copy on T had everything; T breaks down, and the new one, on U, lacks one that the Mac does not read now
        let U = mountPoint("U")
        plug("BASE", "base"); plugTarget()
        let s = state("BASE")
        check(s); copy(s, T)
        unplug("T"); plugTarget("U", uuid: uuidU); looksAgain()
        let one = (fm.subpaths(atPath: mountPoint("BASE")) ?? []).filter { $0.hasSuffix(".mov") }.sorted().first ?? ""
        faults("refuse 5 \(mountPoint("BASE"))/\(one)")
        copy(s, U); looksAgain()
        page("copied anew, to U", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        let d = Seen.shown(s), all = (d.buttons + d.more + d.rows.flatMap { $0.buttons }).map { $0.title + ($0.enabled ? "" : " –") }
        print("   the file:", one, "missing on U:", missing("base", [U]), "rests on:", s.basis?.target.name ?? "nothing", "offers:", all)
        s.go(.format); print("   FORMAT PAGE:", Seen.text(s))
        says(s, "“T”上有一份完整的拷贝"); offers(s, "读出来")
        faults()
        follow(s, U)
        page("followed", s)
        expect("all is on U", missing("base", [U]).isEmpty, "\(missing("base", [U]))")

    case "x_T_dead_old":
        // N3: as x_T_dead, but what was read out is on a third disk that is there: then U and that one have everything
        let U = mountPoint("U"), V = mountPoint("V")
        faults(refused())
        plug("DROP", "drop"); plugTarget(); plugTarget("V", uuid: "EEEEEEEE-5555-4555-8555-EEEEEEEEEEEE")
        let s = state("DROP")
        check(s); copy(s, T); readOut(s, V)
        page("all is there, on T and V", s)
        unplug("T"); plugTarget("U", uuid: uuidU); looksAgain()
        copy(s, U); looksAgain(); wait(1)
        page("T is dead, copied anew, to U", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        print("   missing on U and V:", missing("drop", [U, V]).count, "rests on:", s.basis?.target.name ?? "nothing")

    case "x_T_dead_first":
        // N4: the copy first, the rest read out after it, all on T; T breaks down
        let U = mountPoint("U")
        faults(refused())
        plug("DROP", "drop"); plugTarget()
        let s = state("DROP")
        check(s); copy(s, T); readOut(s, T)
        page("all is there", s)
        unplug("T"); plugTarget("U", uuid: uuidU); looksAgain()
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        let f = folder(U)
        s.step = 2
        s.save(to: f, at: CopyJob.place(in: f, source: s.volume), mode: .full, trash: true)
        waitFor("the new copy") { s.isBusy }
        looksAgain()
        page("copied anew, to U", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        print("   missing on U:", missing("drop", [U]).count, "rests on:", s.basis?.target.name ?? "nothing")
        expect("all of it is on U", missing("drop", [U]).isEmpty, "\(missing("drop", [U]))")
        same("and the page says so", title(s), "都拷好了，逐个核对过")

    case "x_T_dead_low":
        // N5: T breaks down before the rest was read out (the password was refused)
        let U = mountPoint("U")
        faults(refused())
        plug("DROP", "drop"); plugTarget()
        let s = state("DROP")
        check(s); copy(s, T)
        unplug("T"); plugTarget("U", uuid: uuidU); looksAgain()
        page("T is away, the rest was never read out", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        let f = folder(U)
        s.step = 2
        s.save(to: f, at: CopyJob.place(in: f, source: s.volume), mode: .full, trash: true)
        waitFor("the new copy") { s.isBusy }
        looksAgain()
        page("copied anew, to U", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        follow(s, U)
        page("followed", s)
        print("   missing on U:", missing("drop", [U]).count)
        expect("all is on U", missing("drop", [U]).isEmpty, "\(missing("drop", [U]))")

    case "x_hole_T":
        // a hole in the first copy, which was read out whole after it; then a second copy has the hole again
        let U = mountPoint("U"), m = mountPoint("PROBLEMS")
        faults("refuse 22 \(m)/Win", "bad Volumes/PROBLEMS/clip.mov 4096 4096")
        plug("PROBLEMS", "problems"); plugTarget(); plugTarget("U", uuid: uuidU)
        let s = state("PROBLEMS")
        check(s); copy(s, T); readOut(s, T)
        page("all is there", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        copy(s, U); looksAgain()
        page("a second copy, on U", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        print("   missing on U:", missing("problems", [U]), "rests on:", s.basis?.target.name ?? "nothing")
        says(s, "1 个在拷贝里不完整")
        expect("all is there", missing("problems", [U, T]).isEmpty, "\(missing("problems", [U, T]))")

    case "x_bad_copy":
        // O: both parts; one of the copies is not what was read
        faults(refused(), "flip target/DROP/Day00/a.mov")
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); save(s)
        page("one copy is wrong", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        print("   wrong:", s.badCopies, "missing", missing("drop"))
        same("the page says what is wrong", title(s), "拷完了，但核对发现 1 个文件不对"); saysNot(s, "没拷到 3 个文件夹"); saysNot(s, "Mac 没显示")
        faults(refused())
        follow(s)
        page("followed", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s), "missing", missing("drop"))
        same("then all is there", title(s), "都拷好了，逐个核对过")
        expect("all is there", missing("drop").isEmpty, "\(missing("drop"))")

    case "x_missing_after":
        // P: both parts are done; a file of the copy is taken out by accident
        faults(refused())
        plug("DROP", "drop"); plugTarget()
        let s = state("DROP")
        check(s); save(s, T)
        withoutFaults { precondition(rename(T + "/DROP/Day00/a.mov", folder(R + "/aside").path + "/a.mov") == 0) }
        looksAgain(); wait(1)
        page("a file of the copy is gone", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        says(s, "Day00/a.mov"); saysNot(s, "Mac 没显示"); says(s, "Mac 没拷到的，都直接从盘上读出来了")

    case "x_trash_hidden":
        // Q: the disk's Trash is not shown; both parts
        faults(refused(), "refuse 1 \(mountPoint("TRASH"))/.Trashes")
        plug("TRASH", "trash")
        let s = state("TRASH")
        check(s); save(s)
        page("both parts", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s), "hidden", s.hiddenFiles)
        says(s, "还差 1 项"); offers(s, "读出来")

    case "x_T_dies_later", "x_T_dies_back":
        // both parts are done on T, then a second copy is made, to U: that one lacks what the Mac cannot see.  Now T breaks down
        let U = mountPoint("U")
        faults(refused())
        plug("DROP", "drop"); plugTarget(); plugTarget("U", uuid: uuidU)
        let s = state("DROP")
        check(s); save(s, T)
        copy(s, U)
        page("two copies", s)
        same("all is there", title(s), "都拷好了，逐个核对过")
        unplug("T"); looksAgain(); wait(1)
        page("T is away", s)
        says(s, "放读出文件的盘“T”没接上")
        offers(s, "换个地方读…")
        expect("not green", !Seen.green(s), "\(Seen.points(s))")
        if phase == "back" {
            plugTarget(); looksAgain(); wait(1)
            page("T is back", s)
            same("all is there", title(s), "都拷好了，逐个核对过")
            break
        }
        s.startExtract(to: folder(U)); waitFor("read") { s.isBusy }
        looksAgain()
        page("read out to U", s)
        same("all is there now", title(s), "都拷好了，逐个核对过")
        expect("all of it is on U", missing("drop", [U]).isEmpty, "\(missing("drop", [U]))")

    case "x_known_gap_away":
        // files have gone from the copy, and the page says so; then its disk is unplugged (phase "again": and the app opened once more; "back": the disk
        // comes back with the files, and is looked at without anybody asking for it)
        let lackingHere = "拷贝里少了 5 个文件"
        if phase == "again" || phase == "back" {
            plug("DROP", "drop")
            if phase == "back" {
                withoutFaults {
                    for k in 0 ..< 5 { precondition(rename(R + "/aside/d\(k).mov", shelf(uuidT, "") + "/DROP/Day0\(k)/a.mov") == 0) }
                    precondition(rename(R + "/aside/w.mov", shelf(uuidT, "") + "/DROP_Mac看不到的文件/Win1/w0.mov") == 0)
                }
                plugTarget()
            }
            let s = state("DROP"); looksAgain(); wait(1)
            if phase == "back" { let end = Date().addingTimeInterval(10); while s.counting != nil && Date() < end { wait(0.05) } }
            page(phase == "back" ? "opened again, all is in its place" : "opened again, T is still away", s)
            if phase == "back" { same("all is there", title(s), "都拷好了，逐个核对过") } else {
                says(s, lackingHere); says(s, "放拷贝的盘“T”没接上")
                expect("no tick", s.mark(.save) != .done)
            }
            break
        }
        faults(refused())
        plug("DROP", "drop"); plugTarget()
        let s = state("DROP")
        check(s); save(s, T)
        withoutFaults {
            for k in 0 ..< 5 { precondition(rename(T + "/DROP/Day0\(k)/a.mov", folder(R + "/aside").path + "/d\(k).mov") == 0) }
            precondition(rename(T + "/DROP_Mac看不到的文件/Win1/w0.mov", R + "/aside/w.mov") == 0)
        }
        looksAgain(); wait(1)
        page("six files are gone", s)
        says(s, lackingHere)
        unplug("T"); looksAgain(); wait(1)
        page("and T is away", s)
        says(s, lackingHere); says(s, "放拷贝的盘“T”没接上")
        expect("no tick", s.mark(.save) != .done)
        expect("the main button is not “换格式”", !Seen.shown(s).buttons.contains { $0.main && $0.title == "换格式" }, Seen.text(s))
        plugTarget(); looksAgain(); wait(1)
        page("T is back, the files are not", s)
        says(s, lackingHere)
        unplug("T"); looksAgain(); wait(1)
        crash()

    case "x_dim_anew":
        // all is saved; the next check is disturbed by something that macOS writes; then everything is saved once more, to the same place
        faults(refused())
        plug("DROP", "drop"); plugTarget()
        let s = state("DROP")
        check(s); save(s, T)
        same("all is there", title(s), "都拷好了，逐个核对过")
        faults(refused(), "rawslow 40")
        s.startCheck()
        waitFor("the check is under way") { s.check.isActive && s.check.reach < 0.3 }
        used("DROP", more: Int64(cluster)); looksAgain()
        waitFor("check") { s.check.isActive }
        faults(refused())
        page("checked, and disturbed", s)
        print("   key", s.report?.key ?? "-", "content", s.report?.contentKey ?? "-", "changed", s.report?.changedMeanwhile ?? false)
        save(s, T)
        page("saved once more", s)
        saysNot(s, "还差 12 项")
        expect("all of it is there", missing("drop", [T]).isEmpty, "\(missing("drop", [T]))")

    case "x_closed_first":
        // copied before any check: the folder that the Mac does not open has 200 files in it that it should show, and 5 that it cannot
        faults("refuse 22 \(mountPoint("MIXED"))/Wedding")
        plug("MIXED", "mixed"); plugTarget()
        let s = state("MIXED")
        copy(s, T)
        page("copied without a check", s)
        check(s)
        page("now it has been checked", s)
        print("   missing:", missing("mixed", [T]).count)
        says(s, "拷完了，还差 205 项"); says(s, "5 个 Mac 看不到"); says(s, "另外 200 项没拷到")
        saysNot(s, "Mac 看得到的都拷好了")
        offers(s, "读出来")
        expect("read out", press("读出来", s))
        page("read out", s)
        same("all is there", title(s), "都拷好了，逐个核对过")
        expect("all of it is there", missing("mixed", [T]).isEmpty, "\(missing("mixed", [T]).count)")

    case "x_read_nowhere":
        // the copy is on U; what the Mac cannot see was to go to T, which was full, and T is gone for good now
        let U = mountPoint("U")
        faults(refused())
        plug("DROP", "drop"); plugTarget(); plugTarget("U", uuid: uuidU)
        let s = state("DROP")
        check(s); copy(s, U)
        faults(refused(), "full Volumes/T/")
        s.step = 3
        s.startExtract(to: folder(T)); waitFor("read") { s.isBusy }
        page("T was full", s)
        offers(s, "换个地方读…")
        faults(refused())
        unplug("T"); looksAgain(); wait(1)
        page("T is gone", s)
        saysNot(s, "接着读")
        offers(s, "读出来")
        expect("read out", press("读出来", s))
        page("read out to U", s)
        same("all is there", title(s), "都拷好了，逐个核对过")
        expect("all of it is on U", missing("drop", [U]).isEmpty, "\(missing("drop", [U]))")

    case "x_T_dead_refused", "x_T_refused_back":
        // all is on T, which is away; everything is to be saved anew, but nobody types the password
        guard Seen.canAskForPassword("yes") else { return true }
        let U = mountPoint("U")
        faults("locked", refused())
        plug("DROP", "drop"); plugTarget()
        let s = state("DROP")
        check(s); save(s, T)
        same("all is there", title(s), "都拷好了，逐个核对过")
        unplug("T"); plugTarget("U", uuid: uuidU); looksAgain()
        _ = Seen.canAskForPassword("no")
        s.step = 2
        s.save(to: folder(U), at: CopyJob.place(in: folder(U), source: s.volume), mode: .full, trash: true)
        waitFor("the first part") { s.isBusy }
        page("no password", s)
        same("it says why", title(s), "没输密码，还没开始")
        offers(s, "先拷其余的", "再输一次密码")
        if phase == "back" {
            // T was only in a drawer
            expect("the rest first", press("先拷其余的", s)); waitFor("copy") { s.isBusy }
            page("the rest is on U", s)
            expect("it went to U", s.copyJob!.target.name == "U", s.copyJob!.target.name)
            says(s, "“T”上有一份完整的拷贝")
            plugTarget(); looksAgain(); wait(1)
            page("T is back", s)
            same("all is there", title(s), "都拷好了，逐个核对过")
            expect("all is there", missing("drop", [U, T]).isEmpty, "\(missing("drop", [U, T]))")
        } else {
            _ = Seen.canAskForPassword("yes")
            expect("the password", press("再输一次密码", s)); waitFor("both parts") { s.isBusy }
            looksAgain()
            page("both parts", s)
            same("all is there", title(s), "都拷好了，逐个核对过")
            expect("all of it is on U", missing("drop", [U]).isEmpty, "\(missing("drop", [U]))")
        }

    case "x_bad_one", "x_bad_one_read", "x_bad_one_both":
        // both parts; one copy does not read back as it was written ("read": one of those read out, "both": one of each)
        let isRead = what == "x_bad_one_read"
        let a = "flip target/DROP/Day00/a.mov", b = "flip Mac看不到的文件/Win1/w0.mov"
        faults(refused(), isRead ? b : what == "x_bad_one_both" ? a + "\n" + b : a)
        plug("DROP", "drop")
        let s = state("DROP")
        check(s); save(s)
        page("one copy is wrong", s)
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        print("   wrong:", s.badCopies, "missing", missing("drop"))
        same("the page is about that one", title(s), isRead ? "读出来了，但核对发现 1 个文件不对" : "拷完了，但核对发现 1 个文件不对")
        saysNot(s, "没显示"); saysNot(s, "没拷到 ")
        if what == "x_bad_one_both" { says(s, "1 个读出来的核对不对"); saysNot(s, "都直接从盘上读出来了") }
        s.go(.format)
        let f = Seen.text(s); print("   FORMAT PAGE:", f)
        expect("not that nothing was read out", !f.contains("没读出"), f)
        expect("says what is wrong there", f.contains("1 个读出来的核对不对") == (isRead || what == "x_bad_one_both") && f.contains("1 个拷贝核对不对") != isRead, f)
        s.go(.save)
        for k in 1 ... 2 {
            guard let b = Seen.shown(s).buttons.last(where: { $0.main && $0.enabled }), b.title != "换格式" else { break }
            print("-- \(b.title)"); b.run(); waitFor(b.title) { s.isBusy }
            _ = Seen.savePage(s); print("   SAYS \(k):", Seen.text(s))
        }
        faults(refused())
        for k in 3 ... 5 {
            _ = Seen.savePage(s)
            guard let b = Seen.shown(s).buttons.last(where: { $0.main && $0.enabled }), b.title != "换格式" else { break }
            print("-- \(b.title)"); b.run(); waitFor(b.title) { s.isBusy }
            _ = Seen.savePage(s); print("   SAYS \(k):", Seen.text(s))
        }
        same("all is there", title(s), "都拷好了，逐个核对过")
        expect("byte for byte", missing("drop").isEmpty, "\(missing("drop"))")

    case "x_bad_hidden", "x_bad_hidden_first":
        // a spot for good inside a file that only the read-out gets ("first": copied first, as after a refused password)
        let off = offsets("drop")
        faults(refused(), "raw 5 \(off[0] + 262144 + 4096) 4096")
        plug("DROP", "drop")
        let s = state("DROP")
        check(s)
        if what == "x_bad_hidden_first" { copy(s); readOut(s) } else { save(s) }
        page("one that was read out has a hole", s)
        print("   missing", missing("drop"), "readOut", s.readOut, "saving", s.saving)
        same("the page is about that one", title(s), "读出来了，但有 1 个不完整")
        s.go(.format)
        let f = Seen.text(s); print("   FORMAT PAGE:", f)
        expect("says what is wrong there", f.contains("1 个读出来了，但不完整") && !f.contains("没读出"), f)
        s.go(.save)
        for k in 1 ... 4 {
            _ = Seen.savePage(s); print("   SAYS \(k):", Seen.text(s))
            guard let b = Seen.shown(s).buttons.last(where: { $0.main && $0.enabled }), b.title != "换格式" else { break }
            print("-- \(b.title)"); b.run(); waitFor(b.title) { s.isBusy }
        }
        same("and still is", title(s), "读出来了，但有 1 个不完整")
        s.go(.format); print("   FORMAT PAGE:", Seen.text(s))
        expect("not to be erased", Seen.text(s).hasPrefix("先别抹掉"), Seen.text(s))
        print("-- 看过了:", Seen.setAside(s))
        _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
        s.go(.format); print("   FORMAT PAGE:", Seen.text(s))
        if Seen.asksToLook(s) { Seen.look(s); print("   FORMAT PAGE after the look:", Seen.text(s)); s.step = 4; print("   lost:", s.lost.map { "\($0)" }.joined(separator: " ").prefix(300)) }

    case "x_hollow", "x_hollow_both", "x_closed_row", "x_closed_row_mixed":
        // folders that the Mac does not open.  x_hollow: they are empty on the disk; "both": and three with files in them that it does not see.
        // x_closed_row: only those with such files; "mixed": it would see most of what is in there.  What the page says of them while the copy runs
        let isBoth = what == "x_hollow_both", isRow = what == "x_closed_row", isMixed = what == "x_closed_row_mixed"
        let empty = isRow || isMixed ? 0 ..< 0 : (isBoth ? 0 : 1) ..< (isBoth ? 5 : 12), top = mountPoint("HOLLOW"), slow = "slow Volumes/HOLLOW/ 120"
        let closed = (isBoth || isRow ? (0 ..< 3).map { "refuse 22 \(top)/Cam\($0)" }.joined(separator: "\n") : isMixed ? "refuse 22 \(top)/Album" : "")
            + "\n" + empty.map { "refuse 22 \(top)/Empty" + String(format: "%02d", $0) }.joined(separator: "\n")
        let image = isBoth ? "hollow2" : isRow ? "hollow3" : isMixed ? "hollow4" : "hollow"
        faults(closed)
        plug("HOLLOW", image); plugTarget()
        let s = state("HOLLOW")
        check(s)
        page("checked", s); print("   CHECK SAYS:", Seen.text(s))
        faults(closed, slow)
        save(s, T, waits: false)
        var said: [String] = []
        waitFor("both parts") {
            if let j = s.copyJob, j.state == .copying, j.copy.dirsFailed > 0 {
                let t = Seen.shown(s).rows.map { "\($0.title) · \($0.detail) (\($0.tone))" }.joined(separator: " | ")
                if said.last != t { said.append(t) }
            }
            return s.isBusy
        }
        for t in said { print("   WHILE IT RUNS:", t) }
        let total = isMixed ? 1 : isRow ? 3 : isBoth ? 8 : 11
        expect("while it runs it tells of the folders", said.contains { $0.contains("\(total) 个文件夹打不开") }, "\(said)")
        let calm = said.filter { $0.contains("Mac 看不到的，前面已经读出来了 (neutral)") }, alarmed = said.filter { $0.contains("拷完再直接从盘上读 (warning)") }
        if isRow { expect("calmly: they were read before", !calm.isEmpty && alarmed.isEmpty, "\(said)") }
        else if isBoth { expect("not so calmly, for some were not", !alarmed.isEmpty, "\(said)") }
        else { expect("not so calmly: they are still to be read", calm.isEmpty && !alarmed.isEmpty, "\(said)") }
        faults(closed)
        var texts: [String] = []
        for k in 1 ... 4 {
            _ = Seen.savePage(s); texts.append(Seen.text(s)); print("   SAYS \(k):", Seen.text(s))
            guard let b = Seen.shown(s).buttons.last(where: { $0.main && $0.enabled }), b.title != "换格式" else { break }
            print("-- \(b.title)"); b.run(); waitFor(b.title) { s.isBusy }
        }
        let lost = missing(image, [T])
        expect("all of it is there", lost.isEmpty, "\(lost)")
        s.go(.format); let f = Seen.text(s); print("   FORMAT PAGE:", f)
        if isRow { same("nothing more to do after the two parts", texts.count, 1); expect("all is there", texts[0].hasPrefix("都拷好了"), texts[0]) }
        if isMixed { expect("and once more for what it did not open", texts.count == 2 && texts[1].hasPrefix("都拷好了"), "\(texts)") }
        if !empty.isEmpty {
            expect("the person is asked about the empty ones", texts.last!.contains("“Empty\(isBoth ? "00" : "01")” 等 \(empty.count) 个文件夹打不开，直接读盘也没找到里面的东西"), texts.last!)
            expect("and not told twice", !texts.last!.contains("项没拷到，直接读盘也没找到"), texts.last!)
            expect("until then it is not to be erased", f.hasPrefix("先别抹掉"), f)
            s.go(.save); print("-- 看过了:", Seen.setAside(s))
            _ = Seen.savePage(s); print("   SAYS:", Seen.text(s))
            expect("after that it stands there as a fact", Seen.text(s).contains("\(empty.count) 项没拷到，直接读盘也没找到"), Seen.text(s))
            s.go(.format); print("   FORMAT PAGE:", Seen.text(s))
            expect("then it is", !Seen.text(s).hasPrefix("先别抹掉"), Seen.text(s))
        }

    default:
        // (any number: what happens then is decided by it; see Walk.swift)
        if what.hasPrefix("x_walk_") { Walk().go(); return true }
        return false
    }
    return true
}
