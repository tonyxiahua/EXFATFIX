import SwiftUI
import ExFATCore

/// Everything that a check has found: what is on the disk in a few numbers, then each list as a line that unfolds.  The exported report
/// says the same in words.
struct ReportDetails: View {
    let r: CheckReport

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Facts(contents)
            RowList(lists)
        }
    }

    private var contents: [Fact] {
        var b = [Fact(icon: "internaldrive", text: humanBytes(r.volumeBytes)), Fact(icon: "folder", text: "\(counted(r.totals.folders)) 个文件夹"),
                 Fact(icon: "doc", text: "\(counted(r.totals.files)) 个文件，\(humanBytes(r.totals.bytes))")]
        if r.lineCluster != nil { b.append(Fact(icon: "arrow.right.to.line", text: "16 TiB 之后 \(humanBytes(r.bytesBeyondLine))")) }
        return b + [Fact(icon: "square.grid.2x2", text: "簇 \(r.clusterSize / 1024) KiB"), Fact(icon: "clock", text: "用了 \(durationText(r.elapsedSeconds))"), Fact(icon: "desktopcomputer", text: "macOS \(r.macOSVersion)")]
    }

    private static func name(_ p: String) -> String { p.isEmpty ? "盘的最上层" : p }

    private var lists: [PageRow] {
        var out: [PageRow] = []
        func add(_ id: String, _ icon: String, _ tone: Tone, _ title: String, _ n: String, _ items: [Item], more: String = "") {
            out.append(PageRow(id: id, icon: icon, tone: tone, title: title, detail: n, inside: { AnyView(ItemList(items: items, more: more)) }))
        }
        let rest = "……其余的在导出的报告里"
        if !r.highDirectories.isEmpty {
            let closed = r.highDirectories.filter { $0.macListing == .unreadable }.count
            add("high", "folder", closed > 0 ? .warning : .neutral, "在 16 TiB 之后的文件夹", "\(counted(r.highDirectories.count)) 个" + (closed > 0 ? "，\(closed) 个打不开" : ""),
                r.highDirectories.prefix(500).map { h in Item(Self.name(h.path), folderFacts(h)) }, more: r.highDirectories.count > 500 ? rest : "")
        }
        if !r.incomplete.isEmpty { add("incomplete", "circle.dashed", .warning, "没看到的部分", "\(r.incomplete.count) 处", r.incomplete.map { Item($0) }) }
        let unread = r.walkProblems.filter(\.isUnread)
        if !unread.isEmpty {
            add("unread", "questionmark.folder", .warning, "没读到的文件夹", "\(r.unreadFolders) 个", unread.prefix(300).map { Item(Self.name($0.path), [.init("没读到，或没读全：\($0.detail)", .warning)]) }, more: unread.count > 300 ? rest : "")
        }
        let hit = r.wrapFindings.filter { $0.verdict == .fileOverwritten }
        if !hit.isEmpty {
            add("hit", "bolt", .warning, "被压坏的文件", "\(r.hitFiles.count) 个", hit.map { f in
                var i = Item(f.ownerPath ?? "?", [.init("\(f.damageLength.map { "\($0) 字节" } ?? "一小段")换成了文件夹“\(f.dirPath)”的内容", .warning)])
                if let o = f.damageOffset, let size = f.ownerSize, size > 0 {
                    i.place = min(Double(o) / Double(size), 1)
                    i.facts.append(.init("第 \(counted(Int(o))) 字节起"))
                }
                return i
            }, more: "是视频的话，坏的这一小段如果在画面里，播到那里会花一下或卡一下。")
        }
        if !r.macOnly.isEmpty {
            let lost = r.macOnly.contains { $0.status == .overwritten }
            add("macOnly", "laptopcomputer", lost ? .danger : .warning, "只有 Mac 看得到的", "\(counted(r.macOnly.count)) 个",
                r.macOnly.prefix(300).map { m in Item(m.path + (m.isDirectory ? "/" : ""), (m.isDirectory || m.status == .empty ? [] : [.init(humanBytes(m.size))]) + [macOnlyFact(m)]) }, more: r.macOnly.count > 300 ? rest : "")
        }
        if !r.hidden.isEmpty {
            add("hidden", "eye.slash", .warning, "Mac 看不到的文件", "\(counted(r.totals.hiddenFiles)) 个",
                r.hidden.prefix(300).map { Item($0.path + ($0.isDirectory ? "/" : ""), $0.isDirectory ? [] : [.init(humanBytes($0.size))]) }, more: r.hidden.count > 300 || r.hiddenListTruncated ? rest : "")
        }
        let bad = r.walkProblems.filter { $0.kind == "ENTRYBAD" }
        if !bad.isEmpty {
            add("entries", "doc.badge.gearshape", .warning, "记录坏了的文件和文件夹", "\(max(r.damagedEntries, bad.count)) 个", bad.prefix(300).map { Item(Self.name($0.path), [.init($0.detail)]) },
                more: bad.count > 300 || r.damagedEntries > bad.count ? rest : "")
        }
        let c = r.consistency
        if c.chainProblemCount > 0 { add("chain", "exclamationmark.triangle", .warning, "位置记录不对的文件", "\(c.chainProblemCount) 个", c.chainProblems.map { Item($0) }, more: c.chainProblemCount > c.chainProblems.count ? "……" : "") }
        if !c.crosslinks.isEmpty {
            add("cross", "link", .warning, "占着同一块地方的文件", "\(c.crosslinks.count) 对",
                c.crosslinks.map { Item(Self.name($0.a), [.init("和“\(Self.name($0.b))”"), .init(humanBytes($0.clusters * UInt64(r.clusterSize)))]) })
        }
        // room that some program keeps behind a file, and bad spots marked by whoever formatted the disk, are in order
        let odd = c.orphanClusters - min(c.orphanClusters, c.tailClusters + c.badClusters)
        let off = (odd > 0 ? 1 : 0) + (c.unallocatedReferences > 0 ? 1 : 0) + (c.crosslinkedClusters > 0 ? 1 : 0) + (c.chainProblemCount > 0 ? 1 : 0)
        out.append(PageRow(id: "structure", icon: "square.stack.3d.up", tone: off == 0 && r.isWhole ? .success : .warning, title: "结构检查", detail: off > 0 ? "\(off) 处对不上" : r.isWhole ? "对得上" : "没看全，说不准",
                           inside: { AnyView(structure(odd)) }))
        return out
    }

    private func structure(_ odd: UInt64) -> some View {
        let c = r.consistency
        return Grid(alignment: .leading, horizontalSpacing: 12, verticalSpacing: 6) {
            row("占用表里标成已占用", "\(c.allocatedClusters) 簇", ok: nil)
            row("文件实际用到", "\(c.referencedClusters) 簇", ok: nil)
            row("占用了却没有文件用", "\(c.orphanClusters) 簇（\(humanBytes(c.orphanClusters * UInt64(r.clusterSize)))）", ok: odd == 0)
            if c.tailClusters > 0 { row("　其中软件给文件预留的", humanBytes(c.tailClusters * UInt64(r.clusterSize)), ok: nil) }
            if c.badClusters > 0 { row("　其中格式化时标的坏点", humanBytes(c.badClusters * UInt64(r.clusterSize)), ok: nil) }
            if c.orphanClusters > 0 { row("　其中连 Mac 也看不到文件的", humanBytes(r.unclaimedBytes), ok: r.unclaimedBytes == 0) }
            row("被使用却标成空闲", "\(c.unallocatedReferences) 簇", ok: c.unallocatedReferences == 0)
            row("被两个文件同时占用", "\(c.crosslinkedClusters) 簇", ok: c.crosslinkedClusters == 0)
            if c.chainProblemCount > 0 { row("文件的位置记录不对", "\(c.chainProblemCount) 个", ok: false) }
        }
        .font(.system(size: 12))
    }

    private func row(_ k: String, _ v: String, ok: Bool?) -> some View {
        GridRow {
            Image(systemName: ok == false ? "exclamationmark.triangle" : ok == true ? "checkmark" : "circle.fill")
                .font(.system(size: ok == nil ? 4 : 10, weight: .bold)).foregroundStyle(ok == false ? DG.orangeInk : ok == true ? DG.greenInk : DG.ink3).frame(width: 14)
                .accessibilityLabel(ok == false ? "不对" : ok == true ? "对" : "")
            Text(k).foregroundStyle(DG.ink2)
            Text(v).foregroundStyle(DG.ink).monospacedDigit().textSelection(.enabled)
        }
    }

    private func folderFacts(_ h: HighDirectory) -> [Item.Said] {
        var b: [Item.Said] = []
        if h.view == .trueOnly { b.append(.init("Mac 看不到这个文件夹", .warning)) } else {
            switch h.macListing {
            case .unreadable: b.append(.init("Mac 上打不开（−50）", .warning))
            case .empty: b.append(.init("Mac 上显示为空"))
            case .entries: b.append(.init("Mac 上显示 \(h.macEntries) 项"))
            }
        }
        b.append(.init(h.trueEntries == 0 ? "盘上是空的" : "盘上有 \(h.trueEntries) 项"))
        if h.view == .macOnly { b.append(.init("只在 Mac 上有", .warning)) }
        return b
    }

    private func macOnlyFact(_ m: MacOnlyItem) -> Item.Said {
        let by = m.overwrittenBy.joined(separator: "、")
        switch m.status {
        case .overwritten where by.isEmpty: return .init("位置记录不对：读不出", .danger)
        case .partlyOverwritten where by.isEmpty: return .init("位置记录不完整：只读得出一部分", .warning)
        case .overwritten: return .init("已经被别的文件盖掉（\(by)）：救不回", .danger)
        case .partlyOverwritten: return .init("有一段现在是别的文件的（\(by)）：其余的能拷出来", .warning)
        case _ where m.sameAs != nil: return .init("和“\(m.sameAs!)”是同一个：没有丢")
        case .intact: return .init("内容还在：尽快拷出来", .warning)
        case .unprotected: return .init("内容可能还在，但地方已经标成空闲：尽快拷出来", .warning)
        case .empty: return .init("空文件")
        case .folder: return .init("文件夹")
        }
    }
}

/// One thing of a list: its path, and what there is to say about it.
private struct Item {
    struct Said {
        let text: String
        let tone: Tone
        init(_ t: String, _ tone: Tone = .neutral) { text = t; self.tone = tone }
    }
    let path: String
    var facts: [Said]
    /// Where in the file something is wrong, 0…1.
    var place: Double?
    init(_ p: String, _ f: [Said] = []) { path = p; facts = f }
}

private struct ItemList: View {
    let items: [Item]
    let more: String

    var body: some View {
        LazyVStack(alignment: .leading, spacing: 7) {
            ForEach(items.indices, id: \.self) { i in
                VStack(alignment: .leading, spacing: 2) {
                    Text(items[i].path).font(.system(size: 12)).foregroundStyle(DG.ink).fixedSize(horizontal: false, vertical: true)
                    if !items[i].facts.isEmpty {
                        items[i].facts.enumerated().reduce(Text("")) { t, f in t + Text(f.offset > 0 ? " · " : "").foregroundColor(DG.ink2) + Text(f.element.text).foregroundColor(f.element.tone == .neutral ? DG.ink2 : f.element.tone.text) }
                            .font(.system(size: 11)).monospacedDigit().fixedSize(horizontal: false, vertical: true)
                    }
                    if let p = items[i].place { Spot(place: p) }
                }
                .textSelection(.enabled)
            }
            if !more.isEmpty { Text(more).font(.system(size: 12)).foregroundStyle(DG.ink2) }
        }
    }
}

/// A file as a thin bar, with a mark where the Mac wrote a folder into it.
private struct Spot: View {
    let place: Double

    var body: some View {
        let w: CGFloat = 220
        ZStack(alignment: .leading) {
            Capsule().fill(Piece.plain).frame(width: w, height: 6)
            RoundedRectangle(cornerRadius: 1).fill(DG.orange).frame(width: 3, height: 12).offset(x: min(max(w * place - 1.5, 0), w - 3))
        }
        .frame(height: 12)
        .accessibilityHidden(true)
    }
}
