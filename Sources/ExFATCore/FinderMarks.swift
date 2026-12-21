import Foundation
import Darwin

/// What a person gives to a file or a folder in Finder: tags with their colour, and a comment.  What they gave to something in the
/// copy is not to vanish when it is written anew.
struct FinderMarks {
    static let tagsName = Bytes(text: "com.apple.metadata:_kMDItemUserTags")
    static let commentName = Bytes(text: "com.apple.metadata:kMDItemFinderComment")
    static let infoName = Bytes(text: "com.apple.FinderInfo")
    static let names: Set<Bytes> = [tagsName, commentName, infoName]
    /// In the list, where nobody wrote down which marks this copier has given.
    static let unknown = "?"
    /// Three bits of the flags in the FinderInfo.
    private static let colourBits: UInt8 = 0x0E

    var tags, comment: Bytes?
    var colour: UInt8 = 0
    /// The disk does not give them this time: nobody knows whether there are any.
    var unread: SysError?

    /// Which of those in the copy are the person's and stay, and whether the source has others in their place.
    struct Kept { var tags = false, comment = false, differ = false; var any: Bool { tags || comment } }

    init() {}

    /// `value`: gives an attribute, or nil.
    init(_ value: (Bytes) -> Bytes?) {
        func some(_ n: Bytes) -> Bytes? {
            guard let v = value(n) else { return nil }
            // when the last tag, or the comment, is taken away, an empty one can stay
            switch try? PropertyListSerialization.propertyList(from: Data(v), format: nil) {
            case let a as [Any] where a.isEmpty: return nil
            case let t as String where t.isEmpty: return nil
            default: return v
            }
        }
        tags = some(Self.tagsName)
        comment = some(Self.commentName)
        if let i = value(Self.infoName), i.count > 9 { colour = i[9] & Self.colourBits }
    }

    init(of p: Bytes) {
        var e: SysError?
        self.init { n in
            do { return try Sys.xattrIfAny(p, n) } catch { e = error as? SysError; return nil }
        }
        unread = e
    }

    var hasTags: Bool { tags != nil || colour != 0 }
    private var tagsKey: String { hasTags ? String(sha256Hex((tags ?? []) + [colour]).prefix(12)) : "-" }
    private var commentKey: String { comment.map { String(sha256Hex($0).prefix(12)) } ?? "-" }

    /// For the list: what this copier has given, "*" where the person's own stayed.
    func text(_ kept: Kept = Kept()) -> String {
        let t = kept.tags ? "*" : tagsKey, c = kept.comment ? "*" : commentKey
        return t == "-" && c == "-" ? "-" : t + "," + c
    }

    /// These are on something in the copy, and `new` on the source.  `known`: what the list says about the ones in the copy.  What
    /// is not as this copier left it is the person's, also that there is nothing any more.
    func kept(against new: FinderMarks, known: String) -> Kept {
        let k = known.split(separator: ",", omittingEmptySubsequences: false).map(String.init)
        let (t, c) = k.count == 2 ? (k[0], k[1]) : known == "-" ? ("-", "-") : (Self.unknown, Self.unknown)
        func stays(_ there: String, _ then: String, _ new: String) -> Bool { there != new && there != (then == Self.unknown ? "-" : then) }
        var r = Kept()
        r.tags = stays(tagsKey, t, new.tagsKey)
        r.comment = stays(commentKey, c, new.commentKey)
        r.differ = (r.tags && new.hasTags) || (r.comment && new.comment != nil)
        return r
    }

    /// A FinderInfo with the colour of these.
    func coloured(_ info: Bytes) -> Bytes {
        var i = info + Bytes(repeating: 0, count: max(32 - info.count, 0))
        i[9] = i[9] & ~Self.colourBits | colour
        return i
    }

    /// Gives some of these to `p`, instead of what it has.
    func put(_ which: Kept, on p: Bytes) throws {
        func put(_ v: Bytes?, _ n: Bytes) throws { if let v = v { try Sys.setXattr(p, n, v) } else { try? Sys.removeXattr(p, n) } }
        if which.tags {
            try put(tags, Self.tagsName)
            let i = coloured(try Sys.xattrIfAny(p, Self.infoName) ?? [])
            try put(i.contains { $0 != 0 } ? i : nil, Self.infoName)
        }
        if which.comment { try put(comment, Self.commentName) }
    }
}
