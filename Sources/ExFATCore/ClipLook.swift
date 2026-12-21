import Foundation

/// What a recording without an index still tells: how to repair it, and whether another recording is needed as the reference.
public struct ClipLook: Equatable {
    /// DJI, or an iPhone's ProRes
    public var head: ClipHead?
    /// an iPhone left a spare index inside: no reference is needed
    public var spareIndex = false
    /// IndexRebuild is the way for this recording; others are for untrunc
    public var rebuilds: Bool { spareIndex || head != nil }

    public init(head: ClipHead? = nil, spareIndex: Bool = false) { self.head = head; self.spareIndex = spareIndex }

    /// Reads the first seconds of the recording at most.
    public static func of(_ path: String, stop: StopFlag = StopFlag()) throws -> ClipLook {
        let f = try MediaFile(path: resolvedPath(path))
        // (nil: the very start is lost, but a spare index may be there all the same)
        let place = try DataPlace(f)
        let own = try OwnIndex.find(f, place, all: false, tick: { _ in if stop.isSet { throw RebuildError(.stopped, "已停止。") } })
        return ClipLook(head: try place.flatMap { try ClipHead.of(f, $0) }, spareIndex: own != nil)
    }

    /// A recording in the same folder that can be the reference: the closest one by name with the same camera and settings.
    /// Looks at `most` files; nil: none of them will do.
    public static func reference(for broken: String, _ head: ClipHead, most: Int = 120, stop: StopFlag = StopFlag()) -> String? {
        let folder = (broken as NSString).deletingLastPathComponent, name = (broken as NSString).lastPathComponent
        let ext = (name as NSString).pathExtension.lowercased()
        guard let all = try? FileManager.default.contentsOfDirectory(atPath: folder) else { return nil }
        let names = all.filter { !$0.hasPrefix(".") && ($0 as NSString).pathExtension.lowercased() == ext }
            .sorted { $0.localizedStandardCompare($1) == .orderedAscending }
        guard let i = names.firstIndex(of: name) else { return nil }
        let near = names.indices.filter { $0 != i }.sorted { (abs($0 - i), $0) < (abs($1 - i), $1) }.prefix(most)
        var silent: (path: String, looked: Int)?
        var second: String?
        for (n, k) in near.enumerated() {
            if stop.isSet { return nil }
            // (drones record no sound: not all of their clips have to be looked at for one that has)
            if let s = silent, n > s.looked + 12 { return s.path }
            let path = (folder as NSString).appendingPathComponent(names[k])
            guard let (fit, seconds, sound) = teaches(path, head) else { continue }
            // a very short one shows too little of how the sound comes in, one without sound (time-lapse, slow motion) nothing
            if fit == .same, seconds >= 3 {
                if sound { return path }
                silent = silent ?? (path, n)
            }
            second = second ?? path
        }
        return silent?.path ?? second
    }

    /// How well a recording serves as the reference, how long it is, and whether it has sound; nil: it does not.
    private static func teaches(_ path: String, _ head: ClipHead) -> (ClipHead.Fit, Double, Bool)? {
        guard let f = try? MediaFile(path: resolvedPath(path)), f.size > 1 << 20, let place = try? DataPlace(f), place.whole,
              let other = try? ClipHead.of(f, place), head.fit(other).works, let p = try? RecordingProfile(f) else { return nil }
        let v = p.index.tracks[p.video]
        return (head.fit(other), v.seconds(v.samples.span), p.sound != nil)
    }
}
