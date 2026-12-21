import SwiftUI
import Combine
import AppKit
import ExFATCore

/// What is on the page of the main window.
enum SidebarItem: Hashable {
    case volume(String)             // VolumeState.id
    case videoRepair
    case mediaCheck
}

final class AppModel: ObservableObject {
    static let shared = AppModel()

    /// The disks that are plugged in, and the ones that are not any more but have work on their page.
    @Published private(set) var disks: [VolumeState] = []
    @Published var selection: SidebarItem?
    /// Opens one of the other windows: "selftest", "toolbox", "guide".
    var openWindow: (String) -> Void = { _ in }
    private var states: [String: VolumeState] = [:]
    /// the page 「修视频」; kept here so a repair goes on while other pages are shown
    let video = VideoRepairState()
    /// the page 「检查文件」
    let media = MediaCheckState()
    /// the "自检" page
    let selfTest = SelfTestState()
    /// the "专家工具箱" page
    let toolbox = ToolboxState()

    var volumes: [MountedVolume] { disks.map { $0.volume } }
    /// exFAT disks over 16 TiB, and smaller ones on which a check found damage, that are plugged in: nothing is to be written to them.
    var atRisk: [MountedVolume] { disks.filter { $0.atRisk && $0.isHere }.map { $0.volume } }
    var others: [MountedVolume] { disks.filter { !$0.atRisk }.map { $0.volume } }

    private var refreshes = 0
    private var ticks = 0

    private init() {
        take(Seen(mountedVolumes()), asOf: uptime())
        choose()
        let nc = NSWorkspace.shared.notificationCenter
        for n in [NSWorkspace.didMountNotification, NSWorkspace.didUnmountNotification, NSWorkspace.didRenameVolumeNotification] {
            nc.addObserver(forName: n, object: nil, queue: .main) { [weak self] note in
                // (it may be back before the list of disks is read again, and have been somewhere else in between)
                if n == NSWorkspace.didUnmountNotification, let u = note.userInfo?[NSWorkspace.volumeURLUserInfoKey] as? URL {
                    for s in self?.states.values.filter({ $0.volume.mountPoint == u.path }) ?? [] { s.left() }
                }
                self?.refresh()
            }
        }
        NotificationCenter.default.addObserver(forName: NSApplication.didBecomeActiveNotification, object: nil, queue: .main) { [weak self] _ in self?.refresh() }
        let t = Timer(timeInterval: 5, repeats: true) { [weak self] _ in self?.tick() }
        RunLoop.main.add(t, forMode: .common)
    }

    /// As long as nothing is chosen: the disk that needs it, or the first one that was plugged in, or any.
    private func choose() {
        guard selection == nil else { return }
        let d = disks.first { $0.atRisk } ?? disks.first { $0.volume.fsType == "exfat" } ?? disks.first { $0.volume.mountPoint != "/" } ?? disks.first
        selection = d.map { .volume($0.id) }
    }

    /// "Safe to format" must not stay on a page when something has been written to the disk since; and what runs is written down now
    /// and then, should the app be gone from one moment to the next.
    private func tick() {
        ticks += 1
        for s in states.values {
            s.weighLook()
            s.countAgain()
            if s.allSaved && s.lookedAt != nil { s.lookAround(quick: true) }
            if s.isBusy && ticks % 12 == 0 { s.keep() }
        }
    }

    /// The disks that are there, and what only they can say: not asked on the main thread.
    private struct Seen {
        let volumes: [MountedVolume]
        /// By the place of the disk, for the exFAT ones: how much is free on it, and what else is on the same hard disk.
        var free: [String: UInt64] = [:]
        var beside: [String: [MountedVolume]] = [:]
        var names: [String: String] = [:]
        /// Can be unplugged: not on the disk that the Mac runs from.
        var outside: Set<String> = []

        init(_ v: [MountedVolume]) {
            var v = v
            DevHarness.adjust(&v)
            volumes = v
            let others = v.filter { $0.device.hasPrefix("/dev/disk") }, start = ExFATCore.volume(containing: "/")
            for d in v {
                names[d.mountPoint] = nameOnDisk(d.mountPoint)
                if d.device.hasPrefix("/dev/disk"), start.map({ !areOnOneDisk($0, d) }) ?? true { outside.insert(d.mountPoint) }
                guard d.fsType == "exfat" else { continue }
                free[d.mountPoint] = freeSpace(d.mountPoint)
                beside[d.mountPoint] = others.filter { $0.mountPoint != d.mountPoint && areOnOneDisk($0, d) }
            }
        }
    }

    /// Looks again which disks are there, and where the copies are.  Not on the main thread: a disk that hangs must not freeze the windows.
    func refresh() {
        refreshes += 1
        let n = refreshes
        DispatchQueue.global(qos: .userInitiated).async {
            let t = uptime(), seen = Seen(mountedVolumes())
            DispatchQueue.main.async { if n == self.refreshes { self.take(seen, asOf: t) } }
        }
    }

    func take(_ mounted: [MountedVolume]) { take(Seen(mounted), asOf: uptime()) }

    private func take(_ seen: Seen, asOf: TimeInterval) {
        let now = seen.volumes
        var there = Set<String>()
        for v in now {
            let k = key(of: v, among: now), f = seen.free[v.mountPoint]
            there.insert(k)
            if k != v.id, states[v.id] != nil, selection == .volume(v.id) { selection = .volume(k) }
            if let s = states[k] { s.arrived(v, free: f, asOf: asOf) } else { states[k] = VolumeState(id: k, volume: v, free: f) }
        }
        for (k, s) in states where !there.contains(k) { s.left() }
        // (a disk that was only checked can go: its report is found again when it is back)
        states = states.filter { $1.isHere || $1.isBusy || $1.hasWork }
        func rank(_ s: VolumeState) -> Int { s.volume.risk == .exfatLarge ? 0 : s.volume.risk == .exfatSmall ? 1 : 2 }
        disks = states.values.sorted { a, b in
            let (ra, rb) = (rank(a), rank(b))
            if ra != rb { return ra < rb }
            let o = a.volume.name.localizedStandardCompare(b.volume.name)
            return o == .orderedSame ? a.id < b.id : o == .orderedAscending
        }
        // what else would be erased with a disk, or taken for it
        func name(_ s: VolumeState) -> String { seen.names[s.volume.mountPoint] ?? s.volume.name }
        for s in states.values where s.volume.fsType == "exfat" {
            let beside = s.isHere ? seen.beside[s.volume.mountPoint] ?? [] : []
            let others = !s.isHere ? [] : disks.filter { d in d !== s && d.isHere && !beside.contains { $0.mountPoint == d.volume.mountPoint } }
            s.meets(beside: beside, alike: others.filter { name($0) == name(s) }.map { $0.volume }, called: name(s),
                    others: others.map { $0.volume }.filter { seen.outside.contains($0.mountPoint) },
                    double: s.volume.uuid.flatMap { u in others.first { $0.volume.uuid == u }?.volume.name })
        }
        for s in states.values { if s.hasWork { s.lookAround() } else { s.searchStrays(on: now.map { $0.mountPoint }) } }
        choose()
    }

    /// A disk is known by its number.  Should two have the same (one was made from the other, block by block), the one that was there
    /// first goes on under it, and the other is known by its place, for as long as both are there or it has work on its page.
    private func key(of v: MountedVolume, among all: [MountedVolume]) -> String {
        if let u = v.uuid {
            let isAlone = all.filter { $0.uuid == u }.count == 1
            if let s = states[v.id], !isAlone || s.hasWork || s.isBusy { return v.id }
            return isAlone || states[u]?.volume.mountPoint == v.mountPoint ? u : v.id
        }
        // no number: the disk that was in its place, or one that has not been away since it had another name - it is the same device then
        let old = states.values.first { $0.volume.id == v.id } ?? states.values.first { s in
            s.volume.uuid == nil && s.isHere && s.volume.device == v.device && s.volume.totalBytes == v.totalBytes && !all.contains { $0.id == s.volume.id }
        }
        return old?.id ?? (states[v.id] == nil ? v.id : v.id + "|" + UUID().uuidString)
    }

    func runningJobNames() -> [String] {
        var out: [String] = []
        for s in disks {
            if s.check.isActive { out.append("体检“\(s.volume.name)”") }
            if s.copyJob?.isActive == true { out.append("拷贝“\(s.volume.name)”") }
            if s.extractJob?.isActive == true { out.append("读出“\(s.volume.name)”的隐藏文件") }
        }
        return out + video.runningJobNames() + media.runningJobNames() + selfTest.runningJobNames()
    }

    var diskJobsRunning: Bool {
        runningJobNames().count > video.runningJobNames().count + media.runningJobNames().count + selfTest.runningJobNames().count
    }

    /// What the copies and read-outs that are running still have to write, by the place of the disk that they write to.
    var stillToWrite: [String: UInt64] {
        var out: [String: UInt64] = [:]
        func add(_ t: Target, _ all: UInt64, _ done: UInt64) { out[t.mount, default: 0] += all - min(all, done) }
        for s in disks {
            if let j = s.copyJob, j.isActive, j.part == 0 { add(j.target, j.expectedBytes, j.doneBytes) }
            if let j = s.extractJob, j.isActive, j.part == 0 { add(j.target, j.stats.bytesTotal, j.stats.bytes) }
        }
        return out
    }

    func stopAll() {
        for s in states.values {
            if s.check.isActive { s.check.stop() }
            s.copyJob?.stop()
            s.extractJob?.stop()
            if s.isBusy { s.keep() }
        }
        KeptDisk.allWritten()
        video.quitNow()
        media.quitNow()
        selfTest.quitNow()
        Thread.sleep(forTimeInterval: 1.5)      // let the tools write down where they stopped
    }
}

/// Everything the app knows about one disk.
final class VolumeState: ObservableObject {
    /// Stays the same, whatever the disk is called and wherever it is mounted (see `AppModel.key`).
    let id: String
    @Published private(set) var volume: MountedVolume
    /// It is plugged in.
    @Published private(set) var isHere = true
    @Published private(set) var report: CheckReport? { didSet { above = nil; aboveDoubtful = nil } }
    @Published private(set) var reportURL: URL?
    private var above: Set<String>?, aboveDoubtful: [String: Int]?
    /// Why the last saved check says nothing any more, if so.
    @Published private(set) var outdated: String?
    /// That check had found damage.
    private var wasDamaged = false
    /// The file with the report of the last check, whether that still says something or not.
    private var lastReport: String?
    /// The copy on the page: the one that was begun last.
    @Published private(set) var copyJob: CopyJob?
    /// Finished copies in other places, the newest first: they are as good as before when another one is begun.
    @Published private(set) var earlier: [CopyJob] = []
    @Published private(set) var extractJob: ExtractJob?
    /// The read-out that the running one took the place of: should that come to nothing - nobody types the password, say - this one is as good as before.
    private var extractBefore: ExtractJob?
    /// Why that came to nothing, unless it was the person who did not want it.
    @Published private(set) var readTrouble: String?
    /// The copy that begins by itself once the files that the Mac cannot see have been read out.
    struct NextCopy { let place: JobPlace, mode: SpeedMode, trash: Bool }
    @Published private(set) var nextCopy: NextCopy?
    /// What the finished copies still lack when what was read out is counted in.
    private(set) var rests: [KeptDisk.Rest] = []
    @Published private(set) var isWeighing = false
    /// The step on screen (1–4) once the person went to one or started something in it; nil: the step to do now.
    @Published var step: Int? = DevHarness.step
    /// Step 4's answer: where the disk will be used afterwards (nil until the person picks one).
    @Published var formatFor: FormatTarget? = DevHarness.formatChoice
    let check = CheckJob()
    /// The check that runs, or ran last, was made in step 4: as the last look before formatting.
    @Published private(set) var isLastLook = false
    /// When the check of the report on the page began, (see `uptime`); nil if it was made before the disk was plugged in this time, or
    /// before the app was opened.  What was done with the disk elsewhere, nobody knows.
    @Published private(set) var lookedAt: TimeInterval?
    /// And when that check was over, and the look complete with the copies gone through too.
    private var checkEnded: TimeInterval = 0, lookEnded: TimeInterval?
    /// What is free on the disk now; nil: not looked since that check.
    @Published private(set) var freeNow: UInt64?
    enum Touch { case justBefore, inCheck, after }
    /// Something was written to the disk since that check began, or so shortly before that the check may not have seen it.
    @Published private(set) var touched: Touch?
    /// When something was last written to the disk, as far as macOS has told.
    private var wrote: TimeInterval?
    /// The check reads the disk itself: what was written a moment before can still be in the Mac's memory only.
    static var settles: TimeInterval = 60
    /// That check was made so long ago that it does not count any more.
    @Published private(set) var isStale = false
    static var looksLast: TimeInterval = 3600
    /// As long as the disk can be formatted, its copies are gone through this often (less often if that takes long): nobody tells when something
    /// is taken out of them.
    static var countsEvery: TimeInterval = 60
    private var watch: DiskWatch?
    /// Every file of the copies is being looked for; and why that did not come to its end.
    @Published private(set) var counting: CountJob?
    @Published private(set) var countTrouble: LookNote?
    /// What the person has looked at and settled, by the state of the disk that it was about (`CheckReport.contentKey`).
    @Published private var settled: [String: Set<String>] = [:]
    /// macOS does not let this app look into the disk (known once a copy has ended because of that).
    @Published private(set) var isClosed = false
    /// The disk that does not answer: this one, or the one with the copy.
    @Published private(set) var silent: String?
    /// What else is on the same hard disk; the other disks that have the same name; that name; and all other disks that can be unplugged.
    @Published private(set) var beside: [MountedVolume] = []
    @Published private(set) var alike: [MountedVolume] = []
    private(set) var nameOnDisk = ""
    @Published private(set) var others: [MountedVolume] = []
    /// A disk with the very same number is there too (one was made from the other, block by block), and something was written down under that
    /// number: which of them it is about, nobody can say as long as both are there.
    @Published private(set) var double: String?
    /// What was written down about this disk could not be read, and is in this file now; and copies of it that were found since.
    @Published private(set) var aside: String?
    @Published private(set) var strays: [JobPlace] = []
    private var isSearching = false
    /// Another disk came while a search was under way: the next one is on these.
    private var searchNext: [String]?
    private var pluggedIn = uptime()
    private var asked: (since: TimeInterval, disk: String)?, askAgain = false
    private var subs: [String: AnyCancellable] = [:]

    init(id: String, volume: MountedVolume, free: UInt64?) {
        self.id = id
        self.volume = volume
        check.onStart = { [weak self] in self?.checkStarts() }
        check.onReport = { [weak self] r, url in self?.checked(r, url) }
        // re-publish the jobs' changes so views showing this disk update
        follow(check, "check")
        guard volume.fsType == "exfat" else { return }
        if isKept, let k = KeptDisk.load(id) {
            copyJob = k.copy.map(CopyJob.init)
            earlier = k.earlier.map(CopyJob.init)
            extractJob = k.readOut.map(ExtractJob.init)
            rests = k.rests
            nextCopy = k.next.map { NextCopy(place: JobPlace(files: $0.files, log: $0.log), mode: SpeedMode(rawValue: $0.mode) ?? .auto, trash: $0.trash) }
            settled = k.settled
            aside = k.aside
            lastReport = k.report
            if let j = copyJob { follow(j, "copy") }
            if let j = extractJob { follow(j, "readOut") }
        }
        // (of two disks with one number nobody can say which one a saved report is about)
        if isKept || volume.uuid == nil { loadLatestReport(free) }
    }

    /// What came of the work is written down under the disk's number: only if it has one, and no other disk the same.
    private var isKept: Bool { volume.uuid == id }

    /// Something was copied or read out, or is just now.
    var hasWork: Bool { copyJob != nil || extractJob != nil }

    /// The disk is worked through in the four steps: for its size, or because a check found damage on it.
    var atRisk: Bool {
        volume.risk == .exfatLarge || volume.risk == .exfatSmall && (hasWork || (report.map { $0.verdict.level == .damaged } ?? wasDamaged))
    }

    /// What the disk is shown as.
    var risk: VolumeRisk { atRisk ? .exfatLarge : volume.risk }

    var isBusy: Bool { check.isActive || copyJob?.isActive == true || extractJob?.isActive == true }

    private func follow<J: ObservableObject>(_ job: J, _ name: String) where J.ObjectWillChangePublisher == ObservableObjectPublisher {
        subs[name] = job.objectWillChange.sink { [weak self] _ in
            guard let self = self else { return }
            let busy = self.isBusy
            self.objectWillChange.send()
            // a disk that was only still listed because of its work may go now
            DispatchQueue.main.async { if busy && !self.isBusy { AppModel.shared.refresh() } }
        }
    }

    // MARK: coming and going

    /// The disk is there (still, or again, maybe under another name).  `asOf`: when that was seen.
    func arrived(_ v: MountedVolume, free: UInt64?, asOf: TimeInterval) {
        // (its name is on the disk too)
        if v.mountPoint != volume.mountPoint && isHere && lookedAt != nil { touched = .after }
        if v != volume { volume = v }
        if !isHere {
            isHere = true
            pluggedIn = uptime()
            weighReport(free)
        }
        // the copy could not go on in the old place of the disk
        if let j = copyJob, j.state == .moved, j.ended < asOf { copyAgain(j) }
    }

    /// It has not been away since then, as far as the app knows.
    func wasHere(since t: TimeInterval) -> Bool { t > pluggedIn }

    func left() {
        if isHere { isHere = false }
        if lookedAt != nil { lookedAt = nil }
        watch = nil
        wrote = nil
    }

    func meets(beside b: [MountedVolume], alike a: [MountedVolume], called name: String, others o: [MountedVolume], double d: String?) {
        if b != beside { beside = b }
        if a != alike { alike = a }
        if o != others { others = o }
        nameOnDisk = name
        let known = !isKept && !hasWork && volume.uuid.map(KeptDisk.isThere) == true ? d : nil
        if known != double { double = known }
    }

    /// Hears of what is written to the disk from now on.
    private func listen() {
        guard isHere, watch?.mount != volume.mountPoint else { return }
        watch = DiskWatch(volume.mountPoint) { [weak self] in
            guard let self else { return }
            self.wrote = uptime()
            if self.touched == nil { self.touched = self.check.isActive ? .inCheck : .after }
        }
    }

    /// The copies of this disk that are on the disks that are there, as long as nobody knows of any.
    func searchStrays(on mounts: [String]) {
        guard aside != nil, isHere, !hasWork else { return }
        if isSearching { searchNext = mounts; return }
        isSearching = true
        let v = volume
        DispatchQueue.global(qos: .utility).async {
            let p = JobPlace.copies(of: v, on: mounts.filter { $0 != v.mountPoint })
            DispatchQueue.main.async {
                self.isSearching = false
                if p != self.strays { self.strays = p }
                if let m = self.searchNext { self.searchNext = nil; self.searchStrays(on: m) }
            }
        }
    }

    // MARK: the report

    func startCheck(asLastLook: Bool = false) {
        guard isHere, !check.isActive else { return }
        isLastLook = asLastLook
        step = asLastLook ? 4 : 1                    // the result shows there
        check.start(volume: volume, asLastLook: asLastLook)
        if asLastLook { startCount(check.began) }    // (it reads another disk: both at once take no longer)
    }

    private func checkStarts() {
        touched = wrote.map { check.began - $0 < Self.settles } == true ? .justBefore : nil
        listen()
    }

    private func checked(_ r: CheckReport, _ url: URL) {
        report = r
        reportURL = url
        lastReport = url.lastPathComponent
        outdated = nil
        wasDamaged = false
        lookedAt = isHere && check.began > pluggedIn ? check.began : nil
        checkEnded = uptime()
        lookEnded = nil
        freeNow = nil
        isStale = false
        keep()
        lookAround()
        if !isLastLook { Bell.ring("体检完了", "“\(volume.name)”：\(r.verdict.title)") }
        // the disk may belong to the other list now
        DispatchQueue.main.async { AppModel.shared.objectWillChange.send() }
    }

    /// A look does not count for ever, and much shorter when macOS does not say what is written to the disk.  (To go through a big disk and a big
    /// copy can take longer than that: so it only begins to age when all of it is done.)
    func weighLook() {
        guard lookedAt != nil, !isStale, counting?.isQuiet != false else { return }
        if uptime() - (lookEnded ?? checkEnded) > (watch?.isBlind == false ? Self.looksLast : Self.looksLast / 6) { isStale = true }
    }

    /// The newest saved report about this very disk, whatever it was called then.  (Which one that is was written down when it was made.)
    private func loadLatestReport(_ free: UInt64?) {
        func read(_ f: String) -> CheckReport? {
            (try? Data(contentsOf: AppPaths.reports.appendingPathComponent(f), options: .mappedIfSafe)).flatMap { try? JSONDecoder().decode(CheckReport.self, from: $0) }
        }
        func lost(_ why: String) { outdated = "上次体检的报告\(why)：要重新体检" }
        if let f = lastReport {
            guard let r = read(f), r.volumeUUID == volume.uuid else {
                return lost(FileManager.default.fileExists(atPath: AppPaths.reports.appendingPathComponent(f).path) ? "读不出来了" : "不在了")
            }
            report = r
            reportURL = AppPaths.reports.appendingPathComponent(f)
            return weighReport(free)
        }
        // "NAME_20261211_093000.json": that is the time where the Mac was then; the file knows it for the whole world
        func time(_ f: String) -> Substring? {
            let t = f.dropLast(5).suffix(15)
            let isTime = t.count == 15 && t.enumerated().allSatisfy { $0.offset == 8 ? $0.element == "_" : ("0" ... "9").contains($0.element) }
            return f.hasSuffix(".json") && isTime ? t : nil
        }
        func date(_ f: String) -> Date {
            (try? FileManager.default.attributesOfItem(atPath: AppPaths.reports.appendingPathComponent(f).path))?[.modificationDate] as? Date ?? .distantPast
        }
        let files = ((try? FileManager.default.contentsOfDirectory(atPath: AppPaths.reports.path)) ?? [])
            .compactMap { f in time(f).map { (name: f, time: $0, date: date(f)) } }.sorted { ($0.date, $0.time) > ($1.date, $1.time) }
        for f in files {
            let u = AppPaths.reports.appendingPathComponent(f.name), hasName = f.name == "\(safeFileName(volume.name))_\(f.time).json"
            guard let d = try? Data(contentsOf: u, options: .mappedIfSafe) else { continue }
            if !hasName { if let n = volume.uuid { if d.range(of: Data(n.utf8)) == nil { continue } } else { continue } }
            guard let r = try? JSONDecoder().decode(CheckReport.self, from: d) else {
                // (an older one would tell of the disk as it was then)
                if hasName { return lost("读不出来了") }
                continue
            }
            guard r.volumeUUID == volume.uuid else { continue }
            if volume.uuid == nil {
                // no number to tell the disk by: the size has to do (what macOS says is a little less than the partition)
                let a = Double(r.volumeBytes), b = Double(volume.totalBytes)
                guard b > 0 && abs(a - b) / b < 0.02 else { continue }
            }
            report = r
            reportURL = u
            lastReport = f.name
            break
        }
        weighReport(free)
    }

    /// A saved report says nothing any more if something was written to the disk since.  Once a copy has begun it stays nevertheless:
    /// macOS writes a little whenever a disk is plugged in, the copy can go on without another check, and there is a last one anyway.
    private func weighReport(_ free: UInt64?) {
        guard let r = report, let why = r.contentKey == nil ? "是旧版本做的" : r.freeBytes != free && !hasWork ? "之后，盘上有变化" : nil else { return }
        outdated = "上次体检（\(r.createdAt.prefix(16))）\(why)：要重新体检"
        wasDamaged = r.verdict.level == .damaged
        report = nil
        reportURL = nil
    }

    // MARK: the copy and the read-out

    /// The folders that the files which the Mac cannot see are in, and the folders above them.  But not those with others in them that it would show: when it
    /// does not open one of these, more is lacking than the files that it cannot see.
    var foldersWithHidden: Set<String> {
        if let a = above { return a }
        var a = Set<String>()
        for h in report?.hidden ?? [] {
            var p = h.path[...]
            while let i = p.lastIndex(of: "/"), i > p.startIndex, a.insert(String(p[..<i])).inserted { p = p[..<i] }
        }
        a.subtract(report?.partlyHidden ?? [])
        above = a
        return a
    }
    /// And those with files in them, or further down, that it may not show: how many.
    var doubtfulIn: [String: Int] {
        if let a = aboveDoubtful { return a }
        var a: [String: Int] = [:]
        for path in report?.doubtful ?? [] {
            var p = path[...]
            while let i = p.lastIndex(of: "/"), i > p.startIndex { p = p[..<i]; a[String(p), default: 0] += 1 }
        }
        aboveDoubtful = a
        return a
    }

    /// What the Mac cannot see is still to be read out, and the check has told what that is.  (What is on a disk that is away does not count: whoever
    /// saves everything anew then may have lost that disk.)
    var readsFirst: Bool {
        guard hiddenFiles > 0, extractJob?.isActive != true else { return false }
        func isThere(_ w: Whereabouts?) -> Bool { if case .away? = w { return false }; return w?.isLost != true }
        return !(readOutCovers && isThere(extractJob?.found)) && !(copyEnded && isThere(basis?.found))
    }

    /// All that can be saved goes to this folder.  It takes two tools: what the Mac does not see is read from the disk itself, which takes a password;
    /// everything else is copied by way of macOS.  The first part is short, and somebody is there to type the password: so it comes first.
    func save(to folder: URL, at place: JobPlace, mode: SpeedMode, trash: Bool) {
        guard readsFirst else { return startCopy(at: place, mode: mode, trash: trash) }
        nextCopy = NextCopy(place: place, mode: mode, trash: trash)
        startExtract(to: folder)
    }

    /// The first part did not come to its end.  Once more.
    func readAgainFirst() { if let e = extractJob { extractAgain(e) } }
    /// Or: never mind, the rest first.  What is lacking then can be read out afterwards.
    func copyNow() {
        guard let n = nextCopy else { return }
        nextCopy = nil
        // (both parts go to one folder; its disk may have come back under another name)
        func folder(_ p: JobPlace) -> String { (p.files as NSString).deletingLastPathComponent }
        let now = extractJob.map { folder(Self.whereNow($0.place, $0.target).0) } ?? folder(n.place)
        takeBack()
        startCopy(at: now == folder(n.place) ? n.place : CopyJob.place(in: URL(fileURLWithPath: now), source: volume), mode: n.mode, trash: n.trash)
    }

    /// Goes on with the copy, whatever came of the first part; only a person who said no, or stop, is asked.
    private func firstPartEnded(_ e: ExtractJob) {
        guard nextCopy != nil, isHere, e.state != .stopped, !e.wasRefused else { return }
        copyNow()
    }

    func startCopy(to folder: URL, mode: SpeedMode, trash: Bool = true) {
        startCopy(at: CopyJob.place(in: folder, source: volume), mode: mode, trash: trash)
    }

    func startCopy(at place: JobPlace, mode: SpeedMode, trash: Bool) {
        let f = findings(of: nil)
        begin(CopyJob(source: volume, place: place, report: f.report, key: f.key, mode: mode, trash: trash))
    }

    /// Goes on with a copy that was stopped, tries again what it could not do, or brings it up to date: what is there already is left out.
    /// `forgetGone`: the person says that what is not on the disk any more was deleted on purpose.
    func copyAgain(_ job: CopyJob, forgetGone: Bool = false) {
        if forgetGone { settled[Self.always, default: []].formUnion(goneIDs(lacks(job))) }
        let f = findings(of: job)
        begin(CopyJob(source: volume, place: job.place, target: job.target, report: f.report, key: f.key,
                      mode: job.mode == .pause ? .auto : job.mode, trash: job.trash, forgetGone: forgetGone))
    }

    /// The report that a copy is given: the one on the page, or else the one that it had before.
    private func findings(of job: CopyJob?) -> (report: URL?, key: String?) {
        let files = FileManager.default
        if let r = report, let u = reportURL {
            if !files.fileExists(atPath: u.path) { try? JSONEncoder().encode(r).write(to: u) }             // (somebody has tidied up)
            if files.fileExists(atPath: u.path) { return (u, r.key) }
        }
        // (a copy that is not given a report keeps to what it was told before: that is with its lists)
        guard let j = job else { return (nil, nil) }
        return (j.report.flatMap { files.fileExists(atPath: $0.path) ? $0 : nil }, j.key)
    }

    private func begin(_ job: CopyJob) {
        isLastLook = false
        nextCopy = nil
        takeBack()
        readTrouble = nil
        stopCounting()
        if let old = copyJob, old.isFinished { earlier.insert(old, at: 0) }
        earlier = Array(earlier.filter { $0.place.files != job.place.files || $0.target.uuid != job.target.uuid }.prefix(3))
        aside = nil
        strays = []
        follow(job, "copy")
        job.atEnd = { [weak self, weak job] in
            guard let self, let job, let e = self.extractJob, e.state == .finished else { return { {} } }
            return self.weigh([job] + self.earlier, e)
        }
        job.onEnd = { [weak self, weak job] in
            self?.jobEnded()
            if let job { self?.tellEnd(of: job) }
        }
        job.onWait = { [weak self, weak job] in if let job { self?.tellWait(of: job) } }
        copyJob = job
        if job.isActive { keep() } else { jobEnded() }
    }

    func startExtract(to folder: URL) { startExtract(at: ExtractJob.place(in: folder, source: volume, hidden: report?.hidden ?? [])) }
    func startExtract(at place: JobPlace) { readOut(at: place, nil) }
    func extractAgain(_ job: ExtractJob) {
        let (p, t) = Self.whereNow(job.place, job.target)
        readOut(at: p, t)
    }

    /// The same place, if its disk has come back under another name.  (Where files are already, it is looked for anyway: see `Whereabouts.find`.)
    private static func whereNow(_ p: JobPlace, _ t: Target) -> (JobPlace, Target) {
        guard let u = t.uuid else { return (p, t) }
        let all = AppModel.shared.disks.filter { $0.isHere && $0.volume.uuid == u }
        guard all.count == 1, let m = all.first?.volume.mountPoint, m != t.mount, p.files.hasPrefix(t.mount + "/") else { return (p, t) }
        func moved(_ s: String) -> String { s.hasPrefix(t.mount + "/") ? m + s.dropFirst(t.mount.count) : s }
        return (JobPlace(files: moved(p.files), log: moved(p.log)), Target(uuid: u, mount: m))
    }

    /// The disk that something goes to is not plugged in, as far as that can be said without a look at it.
    func isAway(_ t: Target) -> Bool { t.uuid.map { u in !AppModel.shared.disks.contains { $0.isHere && $0.volume.uuid == u } } ?? false }

    private func readOut(at place: JobPlace, _ target: Target?) {
        // (without the list of the copy nobody knows what that lacks)
        guard nextCopy != nil || readOutNeeds == nil else { return lookAround() }
        let job = ExtractJob(source: volume, place: place, target: target, after: nextCopy != nil ? nil : basis.flatMap { $0.isFinished && !$0.isLost ? $0 : nil },
                             report: report == nil ? nil : reportURL, key: report?.key)
        // (as the first part of the two, one that had come to its end was not enough - unless only its disk is away: there is nothing to go back to)
        extractBefore = extractJob.flatMap { ($0.state == .finished ? nextCopy == nil || readOutCovers : $0.stats.files > 0) ? $0 : nil } ?? (nextCopy != nil ? extractBefore : nil)
        readTrouble = nil
        isLastLook = false
        stopCounting()
        follow(job, "readOut")
        job.atEnd = { [weak self, weak job] in
            guard let self, let job else { return { {} } }
            return self.weigh(self.copies.filter { $0.isFinished }, job)
        }
        job.onBegin = { [weak self] in self?.keep() }
        job.onEnd = { [weak self, weak job] in if let job { self?.readOutEnded(job) } }
        extractJob = job
        if job.isActive { keep() } else { readOutEnded(job) }
    }

    /// Nothing has come of the last read-out: then the one before it counts again.
    private func takeBack() {
        if let b = extractBefore, let e = extractJob, e.state != .finished, e.stats.files == 0 {
            follow(b, "readOut")
            extractJob = b
        }
        extractBefore = nil
    }

    private func readOutEnded(_ job: ExtractJob) {
        guard extractJob === job else { return jobEnded() }
        if job.stats.files == 0, extractBefore != nil, case .failed(let m) = job.state, !job.wasRefused { readTrouble = m }
        // (of a complete one whose disk is away there is nothing to say as long as the page asks how to go on with the new one)
        if nextCopy == nil || extractBefore?.state != .finished { takeBack() }
        jobEnded()
        if nextCopy == nil { tellEnd(of: job) }
        firstPartEnded(job)
    }

    /// All copies that the app knows of, the one on the page first.
    var copies: [CopyJob] { (copyJob.map { [$0] } ?? []) + earlier }

    /// Goes through the lists of these copies once more, with the one of the read-out beside them.
    private func weigh(_ all: [CopyJob], _ e: ExtractJob) -> () -> () -> Void {
        let todo = all.map { (id: $0.id, log: $0.place.log, notShown: $0.copy.notShown, isBefore: e.after == $0.id, asked: $0.key != nil && $0.key == e.key ? e.asked : nil) }
        let log = e.place.log, id = e.id
        return { [weak self] in
            let new = todo.map { KeptDisk.Rest(copy: $0.id, readOut: id, lacks: CopyGaps(log: $0.log, notShown: $0.notShown, readOut: log, after: $0.isBefore, asked: $0.asked)) }
                .filter { $0.lacks.unreadable == nil }
            return { [weak self] in
                guard let self else { return }
                // (the disk of an older one may not be plugged in: what is known of it stays)
                self.rests = new + self.rests.filter { o in o.readOut == id && !new.contains { $0.copy == o.copy } && todo.contains { $0.id == o.copy } }
            }
        }
    }

    /// A disk with one of the lists was away when the last job ended: now both are there.
    private func weighIfNeeded() {
        func isThere(_ w: Whereabouts?) -> Bool { w?.canCount == true }
        guard !isBusy, !isWeighing, let e = extractJob, e.state == .finished, e.stats.files == 0 || isThere(e.found),
              copies.contains(where: { $0.isFinished && isThere($0.found) && !isWeighed($0) }) else { return }
        isWeighing = true
        let work = weigh(copies.filter { $0.isFinished }, e)
        DispatchQueue.global(qos: .utility).async {
            let take = work()
            DispatchQueue.main.async {
                self.isWeighing = false
                guard self.extractJob === e, !self.isBusy else { return }
                take()
                self.keep()
            }
        }
    }

    private func jobEnded() {
        // what was settled about things that are gone holds as long as a copy still names them
        if let j = copyJob, j.isFinished { settled[Self.always] = settled[Self.always]?.intersection(copies.flatMap { goneIDs(lacks($0)) }) }
        keep()
        // (a disk that had gone may be back, in another place)
        AppModel.shared.refresh()
    }

    /// Writes down what is on the page, for another day.
    func keep() {
        guard isKept, hasWork || lastReport != nil || aside != nil else { return }
        let next = nextCopy.map { KeptDisk.Next(files: $0.place.files, log: $0.place.log, mode: $0.mode.rawValue, trash: $0.trash) }
        // (as long as nobody has typed the password, there is nothing new)
        let readOut = extractJob?.state == .waitingForPassword ? extractBefore ?? extractJob : extractJob
        KeptDisk(name: volume.name, copy: copyJob?.kept, earlier: earlier.map { $0.kept }, readOut: readOut?.kept, rests: rests, next: next,
                 report: lastReport, settled: settled, aside: aside).save(id)
    }

    // MARK: looking around

    /// Looks how much is free on the disk, and whether the copies are where they were.  Not on the main thread: a disk that sleeps, or
    /// hangs, must not freeze the windows.  `quick`: only for their folders.
    func lookAround(quick: Bool = false) {
        guard !DevHarness.poses else { return }
        listen()
        if let a = asked {
            if awake() - a.since > 20 {                          // what it said before does not count for ever
                if freeNow != nil { freeNow = nil }
                if silent != a.disk { silent = a.disk }
            }
            askAgain = askAgain || !quick
            return
        }
        asked = (awake(), volume.name)
        let v = volume, isHere = isHere, since = lookedAt, wasRefused = copyJob?.wasRefused == true
        var todo: [(id: UUID, tag: String, place: JobPlace, target: Target, sample: JobSample?, mark: ListMark?, needsList: Bool)] = []
        for j in copies where !j.isActive && (j === copyJob || j === basis) { todo.append((j.id, "copy", j.place, j.target, j.sample, j.mark, j.hasFiles)) }
        if let e = extractJob, !e.isActive, e.stats.files > 0 { todo.append((e.id, "extract", e.place, e.target, e.sample, e.mark, true)) }
        DispatchQueue.global(qos: .utility).async {
            let free = isHere ? freeSpace(v.mountPoint) : nil, closed = wasRefused && isHere && isRefused(v.mountPoint)
            let disks = mountedVolumes()
            var seen: [UUID: Whereabouts.Seen] = [:]
            for t in todo {
                DispatchQueue.main.async { self.asked?.disk = t.target.name }
                seen[t.id] = Whereabouts.find(t.place, t.target, t.sample, tag: t.tag, mark: t.mark, needsList: t.needsList, of: v, isHere: isHere, among: disks, quick: quick)
            }
            DispatchQueue.main.async {
                self.asked = nil
                let dumb = isHere && free == nil ? self.volume.name : nil
                if self.silent != dumb { self.silent = dumb }
                if self.isClosed != closed { self.isClosed = closed }
                if self.lookedAt == since, self.freeNow != free { self.freeNow = free }
                var full = self.askAgain, moved = false
                let basis = self.basis
                /// What it comes to; nil: nothing new.
                func news(_ old: Whereabouts?, _ s: Whereabouts.Seen) -> Whereabouts? {
                    if old == s.found { return nil }
                    guard quick else { return s.found }
                    // (that something is in its place does not say that it is what it should be)
                    let wasThere: Bool
                    switch old { case .there?, .partly?, .others?, .redone?: wasThere = true; default: wasThere = false }
                    if s.found == .there { full = full || !wasThere; return nil }
                    full = true
                    return s.found
                }
                for j in self.copies where !j.isActive {
                    guard let s = seen[j.id] else { continue }
                    if s.place != j.place || s.target != j.target { j.relocate(s.place, s.target); moved = true }
                    if !quick { j.sample = s.sample }
                    if let f = news(j.found, s) { j.found = f; j.counted = j.counted?.since(f) }
                }
                if let e = self.extractJob, !e.isActive, let s = seen[e.id] {
                    if s.place != e.place || s.target != e.target { e.relocate(s.place, s.target); moved = true }
                    if !quick { e.sample = s.sample }
                    if let f = news(e.found, s) { e.found = f; e.counted = e.counted?.since(f) }
                }
                if moved { self.keep() }
                self.askAgain = false
                // (the steps may rest on another copy now, which nobody has looked for yet)
                if full || self.basis !== basis { return self.lookAround() }
                if !quick { self.weighIfNeeded() }
                self.countIfNeeded(again: !quick)
            }
        }
    }

    // MARK: every file of the copies

    /// The copies that the disk is to be formatted for have been gone through since the last look began.
    var isCounted: Bool {
        guard let t = lookedAt, let j = basis else { return false }
        return j.counted?.look == t && (countedToo.map { $0.counted?.look == t } ?? true)
    }
    /// The read-out, if what it has is not in the copy.
    private var countedToo: ExtractJob? { extractJob.flatMap { readOut == .done && $0.stats.files > 0 ? $0 : nil } }

    /// That is a part of the last look; it is also done when some files are not in their place, to say which, and once more as long as the person
    /// has not settled that.
    private func countIfNeeded(again: Bool = false) {
        guard counting == nil, !isBusy, countTrouble == nil, let j = basis, j.isFinished else { return }
        let some: [(found: Whereabouts?, counted: Tally?)] = [(j.found, j.counted)] + (countedToo.map { [($0.found, $0.counted)] } ?? [])
        let isShort = some.contains { if case .partly? = $0.found { return $0.counted == nil }; return false }
        let isOpen = again && !(missingPoints(j.counted, "copy") + missingPoints(countedToo?.counted, "read")).isEmpty
            && some.allSatisfy { $0.counted.map { uptime() - $0.at > 10 } ?? true }
        if isShort || isOpen || (allSaved && isCheckedLast && report?.key != nil && !isCounted) { startCount(isCheckedLast ? lookedAt : nil) }
    }

    func countAgain() {
        guard isSafe, counting == nil, let t = basis?.counted, uptime() - t.at > max(Self.countsEvery, 20 * t.took) else { return }
        startCount(lookedAt, isQuiet: true)
    }

    private func startCount(_ look: TimeInterval?, isQuiet: Bool = false) {
        stopCounting()
        guard let j = basis, j.isFinished, j.found == nil || j.found?.canCount == true else { return }
        let e = countedToo.flatMap { $0.found == nil || $0.found?.canCount == true ? $0 : nil }
        let c = CountJob(j, e, lost: report?.skipForCopy ?? [], look: look, isQuiet: isQuiet) { [weak self] in self?.counted($0) }
        if !isQuiet { follow(c, "count") }
        counting = c
    }

    private func stopCounting() {
        counting?.stop()
        if counting != nil { counting = nil }
        if countTrouble != nil { countTrouble = nil }
    }

    /// The person does not want to wait for the last look any longer.
    func stopLook() {
        if check.isActive { check.stop() }
        guard counting != nil else { return }
        stopCounting()
        countTrouble = .stopped
    }

    private func counted(_ c: CountJob) {
        guard c === counting else { return }
        counting = nil
        if let f = c.failure {
            // (the disk may just have been unplugged: then that is what is said; if not, it is done once more where the person can see it)
            if c.isQuiet { basis?.counted = nil } else if c.look != nil { countTrouble = .failed(f) }
            return lookAround()
        }
        let now = uptime()
        if lookEnded == nil, c.look != nil, c.look == lookedAt { lookEnded = now }
        var isNews = false
        func take(_ list: ListCheck, _ old: Tally?) -> Tally {
            let t = Tally(list: list, look: c.look, at: now, took: now - c.began)
            isNews = isNews || t.old?.list != old?.old?.list
            return t
        }
        if let j = copies.first(where: { $0.id == c.copyID }) { j.counted = take(c.copy, j.counted) }
        if let e = extractJob, e.id == c.readOutID { e.counted = take(c.readOut, e.counted) }
        if isNews { keep() }
        objectWillChange.send()
        countIfNeeded()
    }

    // MARK: what the person has settled

    /// What holds whatever the disk is like.
    private static let always = "*"
    /// By name: the copier can have another word for the same file the next time.
    private func goneIDs(_ n: Names) -> [String] { n.first.map { "gone:" + $0 } + (n.count > n.first.count ? ["gone " + n.mark] : []) }
    private func goneIDs(_ g: CopyGaps) -> [String] { goneIDs(g.gone) + goneIDs(g.halves) }

    func isSettled(_ p: String) -> Bool { settled[report?.contentKey ?? ""]?.contains(p) ?? false }
    /// The person has said that these were deleted on purpose.
    func isDeleted(_ n: Names) -> Bool { n.isEmpty || settled[Self.always]?.isSuperset(of: goneIDs(n)) ?? false }

    // MARK: pictures

    /// Puts on the page what has not happened (see DevHarness.swift).  `last`: how far the last look at the copies is, 0…1.
    func pose(_ r: CheckReport?, copy: CopyJob? = nil, readOut: ExtractJob? = nil, next: NextCopy? = nil, last: Double? = nil, isClosed closed: Bool = false) {
        isClosed = closed
        report = r
        outdated = nil
        if let c = copy { follow(c, "copy"); copyJob = c }
        if let e = readOut { follow(e, "readOut"); extractJob = e }
        if let c = copy, let e = readOut { rests = [KeptDisk.Rest(copy: c.id, readOut: e.id, lacks: CopyGaps())] }
        nextCopy = next
        guard let q = last, let j = copy else { return }
        let t = uptime()
        lookedAt = t
        checkEnded = t
        freeNow = r?.freeBytes
        if q < 1 { counting = CountJob(posing: Int(Double(j.copy.filesCopied) * q), of: j.copy.filesCopied, look: t) } else {
            j.counted = Tally(list: ListCheck(), look: t, at: t, took: 1)
            readOut?.counted = j.counted
        }
    }

    func settle(_ p: OpenPoint) {
        settled[report?.contentKey ?? "", default: []].insert(p.id)
        keep()
        countIfNeeded()
    }
}

/// What came of going through the list of a copy, or of a read-out.
struct Tally {
    let list: ListCheck
    /// The check that it goes with (see `CheckJob.began`).
    let look: TimeInterval?
    let at: TimeInterval
    let took: TimeInterval

    /// What is left of it when the files cannot be counted any more: that some were missing, or not as they had been written, holds until somebody
    /// has counted them again.  Nothing else does.
    var old: Tally? { list.missing.isEmpty && list.changed.isEmpty ? nil : Tally(list: list, look: nil, at: 0, took: took) }

    /// And when they have turned out to be somewhere else, or their disk has gone, or come back.
    func since(_ now: Whereabouts) -> Tally? {
        // (some are not there now: which ones is found out at once)
        if case .partly = now { return nil }
        return now.isLost ? nil : old
    }
}

/// Hears from macOS when something is written to a disk, apart from what macOS writes there for itself.
final class DiskWatch {
    /// What the events, the work on the stream and the main thread share.
    private final class Ear {
        let tell: () -> Void
        private var top = "", stream: FSEventStreamRef?                      // (only on the queue of the work; `top` is set before anything is heard)
        private let lock = NSLock()
        private var listens = false, isOver = false
        init(_ tell: @escaping () -> Void) { self.tell = tell }
        var isOpen: Bool { lock.lock(); defer { lock.unlock() }; return listens && !isOver }
        private func open() { lock.lock(); listens = true; lock.unlock() }
        func close() { lock.lock(); isOver = true; lock.unlock() }

        func start(_ mount: String) {
            top = resolvedPath(mount)
            var context = FSEventStreamContext(version: 0, info: Unmanaged.passUnretained(self).toOpaque(),
                                               retain: { p in p.map { UnsafeRawPointer(Unmanaged<Ear>.fromOpaque($0).retain().toOpaque()) } },
                                               release: { p in p.map { Unmanaged<Ear>.fromOpaque($0).release() } }, copyDescription: nil)
            let want = kFSEventStreamCreateFlagFileEvents | kFSEventStreamCreateFlagUseCFTypes | kFSEventStreamCreateFlagNoDefer
            guard let s = FSEventStreamCreate(nil, { _, info, n, paths, flags, _ in
                guard let info, let all = Unmanaged<CFArray>.fromOpaque(paths).takeUnretainedValue() as? [String] else { return }
                let ear = Unmanaged<Ear>.fromOpaque(info).takeUnretainedValue()
                for i in 0 ..< min(n, all.count) { ear.hear(all[i], Int(flags[i])) }
            }, &context, [top] as CFArray, FSEventStreamEventId(kFSEventStreamEventIdSinceNow), 0.3, FSEventStreamCreateFlags(want)) else { return }
            stream = s
            FSEventStreamSetDispatchQueue(s, DispatchQueue(label: "exfatdoctor.events", qos: .utility))
            guard FSEventStreamStart(s) else { return }
            // (news of what was done a moment before can still be on its way)
            usleep(300_000)
            FSEventStreamFlushSync(s)
            open()
        }

        func stop() {
            guard let s = stream else { return }
            stream = nil
            FSEventStreamStop(s)
            FSEventStreamInvalidate(s)
            FSEventStreamRelease(s)
        }

        private func hear(_ path: String, _ flags: Int) {
            guard isOpen, isNews(path, flags) else { return }
            DispatchQueue.main.async { if self.isOpen { self.tell() } }
        }

        private func isNews(_ path: String, _ flags: Int) -> Bool {
            func has(_ f: Int...) -> Bool { f.contains { flags & $0 != 0 } }
            // (more has happened than could be told)
            if has(kFSEventStreamEventFlagMustScanSubDirs, kFSEventStreamEventFlagUserDropped, kFSEventStreamEventFlagKernelDropped) { return true }
            if has(kFSEventStreamEventFlagMount, kFSEventStreamEventFlagUnmount, kFSEventStreamEventFlagRootChanged) { return false }
            let names = path.dropFirst(path.hasPrefix(top) ? top.count : 0).split(separator: "/")
            guard var first = names.first, let last = names.last else { return false }                    // the disk itself
            if last == ".DS_Store" || last == "._.DS_Store" { return false }
            // (what macOS keeps about a folder can be in a file beside it)
            if names.count == 1, first.hasPrefix("._") { first = first.dropFirst(2) }
            if JobPlace.systemFolders.contains(String(first)) { return false }
            guard has(kFSEventStreamEventFlagItemIsDir) else { return !(names.count == 1 && first == ".Trashes") }
            // of a folder only that it has come or gone, or has another name: how Finder shows it does not matter
            return first != ".Trashes" && has(kFSEventStreamEventFlagItemCreated, kFSEventStreamEventFlagItemRemoved, kFSEventStreamEventFlagItemRenamed)
        }
    }

    let mount: String
    private let ear: Ear
    private static let work = DispatchQueue(label: "exfatdoctor.watch", qos: .utility)

    /// macOS does not say what happens on this disk, or not yet.
    var isBlind: Bool { !ear.isOpen }

    /// `tell` is called on the main thread.  What had happened before is left out.
    init(_ mount: String, _ tell: @escaping () -> Void) {
        self.mount = mount
        ear = Ear(tell)
        Self.work.async { [ear] in ear.start(mount) }
    }

    deinit {
        let ear = ear
        ear.close()
        Self.work.async { ear.stop() }
    }
}
