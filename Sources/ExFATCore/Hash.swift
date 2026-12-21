import Foundation
import CryptoKit

/// Incremental SHA-256 (CryptoKit).
public struct SHA256Stream {
    private var h = SHA256()
    public init() {}
    public mutating func update(_ p: UnsafeRawBufferPointer) { h.update(bufferPointer: p) }
    public func hexDigest() -> String {
        let hex: [Character] = Array("0123456789abcdef")
        var s = ""
        s.reserveCapacity(64)
        for b in h.finalize() { s.append(hex[Int(b >> 4)]); s.append(hex[Int(b & 15)]) }
        return s
    }
}
