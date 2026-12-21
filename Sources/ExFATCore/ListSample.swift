import Foundation
import Darwin

/// Version 1.2.1 did not write down which disk a list of copied files is about.  The files themselves tell.
public enum ListSample {
    /// Are the files of this list on the disk (or in the folder) at `source`?  Looks for some of them, spread over the whole
    /// list; a third is enough, for since then files may have been deleted or moved.  An empty list fits everywhere.
    /// nil: that cannot be found out.
    public static func fits(manifest: String, source: String, most: Int = 60) -> Bool? {
        var n = 0, step = 1, some: [(rel: Bytes, size: Int64, date: Int64)] = []
        func thin() {
            some = stride(from: 0, to: some.count, by: 2).map { some[$0] }
            step *= 2
        }
        do {
            let there = try readList(manifest) { l in
                guard l.count >= 8, l.whole else { return }
                defer { n += 1 }
                guard n % step == 0, l.text(0) == "OK", let size = l.size(1), size > 0, let date = l.int(2) else { return }
                some.append((l.path(6), size, date))
                if some.count >= 2 * most { thin() }
            }
            if !there { return nil }
        } catch { return nil }
        if some.isEmpty { return true }
        var same = 0, looked = 0
        for f in some {
            do {
                let s = try Sys.lstat(Bytes(text: source).child(f.rel))
                looked += 1
                // (dates on exFAT can have moved by whole quarters of an hour, with the time zone of the Mac)
                let (d, over) = s.modified.subtractingReportingOverflow(f.date)
                if s.kind == S_IFREG, s.bytes == f.size, !over, d % 900 == 0, (-93_600 ... 93_600).contains(d) { same += 1 }
            } catch {
                if let e = error as? SysError, [ENOENT, ENOTDIR].contains(e.code) { looked += 1 }
            }
        }
        return looked == 0 ? nil : 3 * same >= looked
    }
}
