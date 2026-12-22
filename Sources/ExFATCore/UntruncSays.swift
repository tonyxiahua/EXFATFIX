import Foundation

/// What untrunc, the program that repairs a video without its index, has to say - as far as it matters for telling a person
/// how much was saved.  (VideoTools/untrunc-exfatdoctor.patch makes it say so when it cannot read or write, and where the video is blank.)
public enum UntruncSays {
    /// "Error: unable to find correct codec -> premature end (~88.41%)": up to there it could make sense of the video, then
    /// it gave up.  0...1
    public static func gaveUpAt(_ line: String) -> Double? {
        guard line.contains("premature end"), let a = line.range(of: "(~", options: .backwards) else { return nil }
        let rest = line[a.upperBound...]
        guard let b = rest.range(of: "%"), let p = Double(rest[..<b.lowerBound]), p.isFinite, p >= 0 else { return nil }
        return min(p / 100, 1)
    }

    /// A file that could not be read to its end, or not be written.
    public struct Failure: Equatable {
        public let path: String
        public let writing: Bool
        /// the system's error number; 0: none (the file has become shorter meanwhile)
        public let code: Int32
        public init(path: String, writing: Bool, code: Int32) { self.path = path; self.writing = writing; self.code = code }
        public var why: String { code == 0 ? "文件比刚才短了" : errorText(code) }
        public var diskFull: Bool { code == ENOSPC || code == EDQUOT }
    }

    /// "Error: could not read 'PATH' at 76636377: Input/output error", "Error: could not write 'PATH': No space left on device",
    /// "Could not open file 'PATH': No such file or directory"; "Could not parse AV file (-5): PATH" is the reference
    public static func failure(_ line: String) -> Failure? {
        if let a = line.range(of: "Could not parse AV file (-"), let b = line.range(of: "): ", range: a.upperBound ..< line.endIndex),
           let code = Int32(line[a.upperBound ..< b.lowerBound]), (1 ... 106).contains(code) {
            return Failure(path: String(line[b.upperBound...]), writing: false, code: code)
        }
        for (head, tail, writing) in [("Error: could not read '", "' at ", false), ("Error: could not write '", "': ", true),
                                      ("Could not open file '", "': ", false), ("Could not create file '", "': ", true)] {
            guard let a = line.range(of: head) else { continue }
            let rest = line[a.upperBound...]
            guard let b = rest.range(of: tail, options: .backwards), let c = rest.range(of: ": ", options: .backwards) else { continue }
            let words = String(rest[c.upperBound...]).trimmingCharacters(in: .whitespaces)
            let code = (1 ... Int32(106)).first { String(cString: strerror($0)) == words }
            return Failure(path: String(rest[..<b.lowerBound]), writing: writing, code: code ?? (words.contains("shorter") ? 0 : EIO))
        }
        return nil
    }

    /// "Info: blank: 1182432 bytes at 2466724", with " (up to the end)" if nothing else comes
    public static func blank(_ line: String) -> (bytes: Int64, at: Int64, toTheEnd: Bool)? {
        guard let a = line.range(of: "blank: "), let b = line.range(of: " bytes at ", range: a.upperBound ..< line.endIndex),
              let n = Int64(line[a.upperBound ..< b.lowerBound]), n > 0 else { return nil }
        return (n, Int64(line[b.upperBound...].prefix { $0.isNumber }) ?? 0, line.hasSuffix("(up to the end)"))
    }

    /// What it said in one run.
    public struct Run {
        public private(set) var gaveUpAt: Double?
        public private(set) var failure: Failure?
        /// long blank stretches: with something behind them, and the one that goes on to the end of the file
        public private(set) var blankInside: Int64 = 0
        public private(set) var blankAtEnd: Int64 = 0
        /// the bytes of the file that the first kind takes
        public private(set) var blanks: [Range<Int64>] = []

        public init() {}
        public init(_ output: String) { output.split(whereSeparator: \.isNewline).forEach { hear(String($0)) } }

        public mutating func hear(_ line: String) {
            if let p = UntruncSays.gaveUpAt(line) { gaveUpAt = p }
            if let f = UntruncSays.failure(line) { failure = f }
            if let b = UntruncSays.blank(line) {
                let sum = (b.toTheEnd ? blankAtEnd : blankInside).addingReportingOverflow(b.bytes)
                if !sum.overflow { if b.toTheEnd { blankAtEnd = sum.partialValue } else { blankInside = sum.partialValue } }
                let end = b.at.addingReportingOverflow(b.bytes)
                if !b.toTheEnd, !end.overflow { blanks.append(b.at ..< end.partialValue) }
            }
        }

        /// How many seconds of the video are not in the repaired one: those that are blank, and those behind the place where it
        /// gave up.  An estimate: as if every second took the same room.
        public func lost(saved seconds: Double, of size: Int64) -> (blank: Double, unknown: Double) {
            let part = gaveUpAt ?? 1
            let known = Double(size) * part - Double(blankInside) - (gaveUpAt == nil ? Double(blankAtEnd) : 0)
            guard seconds > 0, known > 0 else { return (0, 0) }
            return (Double(blankInside) * seconds / known, Double(size) * (1 - part) * seconds / known)
        }
    }

    /// Is there nothing in the file behind this part (0...1) of it?  A camera takes room for a recording before it fills it:
    /// then there is one and the same byte again and again.  Looks at all of it, or at many places when it is long.
    /// nil: it could not be read.
    public static func isBlank(_ path: String, from part: Double) -> Bool? {
        let fd = open(path, O_RDONLY)
        guard fd >= 0 else { return nil }
        defer { close(fd) }
        var st = stat()
        guard fstat(fd, &st) == 0, st.st_size > 0 else { return nil }
        let size = Int64(st.st_size)
        // the program tells the place with four digits, and half a picture may lie there; but the last bytes are always looked at
        // (less than that megabyte behind the place is not "nothing": at a low bit rate it is seconds)
        let from = min(Int64(Double(size) * min(max(part, 0), 1)) + size / 5000 + (1 << 20), max(0, size - 4096))
        guard from < size else { return true }
        var pieces: [(Int64, Int64)] = []
        if size - from <= 64 << 20 {
            pieces = [(from, size)]
        } else {
            pieces = [(from, from + (32 << 20)), (size - (1 << 20), size)]
            let step = (size - from) / 65
            for i in 1 ... 64 { pieces.append((from + Int64(i) * step, min(size, from + Int64(i) * step + (256 << 10)))) }
        }
        var buf = [UInt8](repeating: 0, count: 1 << 20)
        var first: UInt8?
        for (a, b) in pieces {
            var at = a
            while at < b {
                let n = pread(fd, &buf, Int(min(Int64(buf.count), b - at)), off_t(at))
                if n < 0 && errno == EINTR { continue }
                guard n > 0 else { return nil }
                let v = first ?? buf[0]
                first = v
                if buf[0 ..< n].contains(where: { $0 != v }) { return false }
                at += Int64(n)
            }
        }
        return true
    }
}
