import Foundation

/// Where things are on a disk, for the picture of it: the disk in equal pieces, from its beginning to its end.
public struct DiskMap: Codable, Equatable {
    public static let columns = 48, rows = 6
    public static var pieces: Int { columns * rows }

    /// How much of each piece is in use, in percent.  The pieces go down the first column, then down the next one.
    public var used: [UInt8]
    /// The pieces in which the Mac has written a folder into a file.
    public var hurt: [Int]
    /// The pieces where a file began whose place others have now.
    public var lost: [Int]

    public init(used: [UInt8], hurt: [Int], lost: [Int]) { self.used = used; self.hurt = hurt; self.lost = lost }

    /// In which piece byte `at` of a disk with `size` bytes is.
    public static func piece(of at: UInt64, size: UInt64) -> Int {
        size == 0 ? 0 : min(Int(Double(at) / Double(size) * Double(pieces)), pieces - 1)
    }
}

extension DiskMap {
    init(_ vol: ExFATVolume, _ items: [Item], _ an: Analyzer) {
        let size = vol.boot.volumeBytes, n = Self.pieces
        func place(_ c: UInt32) -> Int { Self.piece(of: vol.offset(of: c), size: size) }
        // the clusters that begin in a piece
        func cluster(_ piece: Int) -> UInt64 {
            let at = UInt64(Double(size) / Double(n) * Double(piece))
            return at <= vol.boot.heapByte ? 0 : min((at - vol.boot.heapByte) / UInt64(vol.clusterSize), UInt64(vol.clusterCount))
        }
        used = (0 ..< n).map { p in
            let a = cluster(p), b = p == n - 1 ? UInt64(vol.clusterCount) : cluster(p + 1)
            return a < b ? UInt8((Double(countBits(vol.bitmap, a, b)) / Double(b - a) * 100).rounded(.up)) : p == 0 ? 100 : 0
        }
        hurt = Set(an.wrapFindings.filter { $0.verdict == .fileOverwritten }.compactMap { $0.wrappedCluster.map(place) }).sorted()
        lost = Set(an.macStatus.filter { $1 == .overwritten }.keys.map { items[$0] }.filter { !$0.isDirectory && vol.isValid($0.first) }.map { place($0.first) }).sorted()
    }
}
