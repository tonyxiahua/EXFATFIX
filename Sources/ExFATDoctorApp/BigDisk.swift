import SwiftUI
import AppKit
import ExFATCore

// The disk that every page shows: 48 columns of 6 pieces, each an equal part of the disk, from its beginning at the left to its
// end.  Danger, check, result, copy, and what becomes of it are all drawn on the same one.

/// What is to be seen on a disk.
struct DiskPicture: Equatable {
    enum Cell: UInt8 { case empty, mid, light, dark, other }
    enum Light { case off, ok, warn, busy }
    struct Part: Equatable { let title: String, size: String }

    var name: String
    var size = ""
    /// The disk that the files come from is graphite, every other one silver.
    var isSilver = false
    var light = Light.off
    /// A few words at its right.
    var note = ""
    /// The 288 pieces, line by line.
    var cells: [Cell]
    /// The first column beyond 16 TiB; nil: the disk does not reach that far.
    var line: Int?
    /// Where a file was written into, and where one was lost.
    var hurt: Set<Int> = [], lost: Set<Int> = []
    /// How far from the left the pieces are lit; the others are dim.
    var lit = 1.0
    /// The edge of what is lit is as straight as the light that moves there, or else it is ragged.
    var hasSweep = false
    /// What it looks like once it is formatted.
    var parts: [Part] = []

    static let columns = DiskMap.columns, rows = DiskMap.rows

    /// Where 16 TiB are, between two columns; at least one column is beyond them.
    static func line(_ total: UInt64) -> Int? {
        total <= sixteenTiB ? nil : min(max(Int((Double(sixteenTiB) / Double(total) * Double(columns)).rounded()), 1), columns - 1)
    }

    /// Pieces of which only the share of free ones is known.
    static func cells(free: Double, seed: Int = 7) -> [Cell] {
        var s = seed
        return (0 ..< columns * rows).map { _ in
            s = s * 16807 % 2147483647
            let r = Double(s) / 2147483647
            return r < free ? .empty : r < free + 0.26 ? .light : r < free + 0.5 ? .dark : .mid
        }
    }

    /// Pieces as a check has found them.
    static func cells(_ m: DiskMap) -> [Cell] {
        let look = cells(free: 0)
        return (0 ..< columns * rows).map { n in
            let p = piece(n)
            return p >= m.used.count || m.used[p] == 0 ? .empty : m.used[p] < 50 ? .light : look[n]
        }
    }

    /// A disk that is being written to: first what else is on it, then what is new.
    static func cells(other: Double, new: Double) -> [Cell] {
        (0 ..< columns * rows).map { n in
            let at = Double(n % columns) + Double(n * 7 % 4) / 4, c = Double(columns)
            return at < other * c ? .other : at < (other + new) * c ? [.mid, .light, .dark, .mid, .light][(n * 7 + (n >> 2) * 3) % 5] : .empty
        }
    }

    /// The pieces go down the columns in a `DiskMap`, and line by line here.
    static func piece(_ n: Int) -> Int { n % columns * rows + n / columns }
    static func place(_ piece: Int) -> Int { piece % rows * columns + piece / rows }
}

/// Where the pieces are in a field that is `width` wide.
enum CellGrid {
    static let gap: CGFloat = 2
    static func cell(_ width: CGFloat) -> CGSize {
        let w = max((width - gap * CGFloat(DiskPicture.columns - 1)) / CGFloat(DiskPicture.columns), 0.5)
        return CGSize(width: w, height: w * 0.82)
    }
    static func height(_ width: CGFloat) -> CGFloat { cell(width).height * CGFloat(DiskPicture.rows) + gap * CGFloat(DiskPicture.rows - 1) }
    static func rect(_ n: Int, _ width: CGFloat) -> CGRect {
        let c = cell(width)
        return CGRect(x: CGFloat(n % DiskPicture.columns) * (c.width + gap), y: CGFloat(n / DiskPicture.columns) * (c.height + gap), width: c.width, height: c.height)
    }
    /// The middle of the gap before a column.
    static func edge(_ column: Int, _ width: CGFloat) -> CGFloat { CGFloat(column) * (cell(width).width + gap) - gap / 2 }
    /// From the outside of a disk to its pieces, at the left and the right.
    static let inset: CGFloat = 20
    static let header: CGFloat = 28
    /// From the top of a disk to its pieces.
    static var top: CGFloat { 12 + header + 8 }
    static func diskHeight(_ width: CGFloat) -> CGFloat { top + height(width - 2 * inset) + inset }
}

private struct CellsLayout: Layout {
    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let w = proposal.replacingUnspecifiedDimensions(by: CGSize(width: 656, height: 0)).width
        return CGSize(width: w, height: CellGrid.height(w))
    }
    func placeSubviews(in b: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for s in subviews { s.place(at: b.origin, proposal: ProposedViewSize(b.size)) }
    }
}

/// What a disk is made of, graphite or silver, in both looks.
private struct Metal {
    let base: [Gradient.Stop]
    let rim: Color, shine: Color, shade: Color
    let words: Color, words2: Color
    let well: Color, wellShade: Color, wellShine: Color
    let empty: Color, mid: Color, light: Color, dark: Color, other: Color

    private static func stops(_ hex: [(UInt32, Double)]) -> [Gradient.Stop] { hex.map { .init(color: Color(hex: $0.0), location: $0.1) } }

    static let graphite = Metal(
        base: stops([(0x6B6E77, 0), (0x50535B, 0.09), (0x43454C, 0.52), (0x36383E, 0.93), (0x2A2C31, 1)]),
        rim: .black.opacity(0.45), shine: .white.opacity(0.34), shade: .black.opacity(0.35), words: .white, words2: .white.opacity(0.78),
        well: Color(hex: 0x1B1C20), wellShade: .black.opacity(0.7), wellShine: .white.opacity(0.16),
        empty: .white.opacity(0.075), mid: Color(hex: 0x6EA4F7), light: Color(hex: 0x8DB9FB), dark: Color(hex: 0x4F8AEA), other: .white.opacity(0.26))

    static let silver = Metal(
        base: stops([(0xF7F8FA, 0), (0xECEEF2, 0.1), (0xDFE2E8, 0.55), (0xCDD1DA, 0.94), (0xB4BAC6, 1)]),
        rim: Color(hex: 0x1E263A, opacity: 0.2), shine: .white, shade: .black.opacity(0.1),
        words: Color(hex: 0x17191E), words2: Color(hex: 0x141822, opacity: 0.68),
        well: Color(hex: 0x1E2A48, opacity: 0.085), wellShade: Color(hex: 0x18223C, opacity: 0.24), wellShine: .white.opacity(0.8),
        empty: Color(hex: 0x182442, opacity: 0.1), mid: Color(hex: 0x5B97F3), light: Color(hex: 0x7EB0F8), dark: Color(hex: 0x3F7FE6), other: Color(hex: 0x182442, opacity: 0.34))

    static let silverAtNight = Metal(
        base: stops([(0xD5D8DF, 0), (0xB9BDC6, 0.1), (0xA7ABB5, 0.55), (0x9297A2, 0.94), (0x7D828D, 1)]),
        rim: .black.opacity(0.5), shine: .white, shade: .black.opacity(0.1), words: Color(hex: 0x17191E), words2: Color(hex: 0x0A0C12, opacity: 0.78),
        well: Color(hex: 0x141822, opacity: 0.2), wellShade: Color(hex: 0x18223C, opacity: 0.24), wellShine: .white.opacity(0.4),
        empty: .black.opacity(0.2), mid: Color(hex: 0x2F6FD8), light: Color(hex: 0x4583E6), dark: Color(hex: 0x215CBF), other: .black.opacity(0.42))

    static let beyond = (mid: Color(hex: 0xFFAB52), light: Color(hex: 0xFFC587), dark: Color(hex: 0xFF9330), empty: Color(hex: 0xFFA046, opacity: 0.2))
}

/// One disk.
struct BigDisk: View {
    let picture: DiskPicture
    @Environment(\.colorScheme) private var scheme
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.stillPictures) private var still

    private var metal: Metal { !picture.isSilver ? .graphite : scheme == .dark ? .silverAtNight : .silver }

    var body: some View {
        let m = metal, shape = RoundedRectangle(cornerRadius: 26, style: .continuous)
        VStack(spacing: 0) {
            header(m)
            well(m)
        }
        .padding(12)
        .background {
            ZStack {
                // (the shadow of a disk that stands there, not of one that floats)
                RoundedRectangle(cornerRadius: 6).fill(scheme == .dark ? Color.black.opacity(0.8) : Color(hex: 0x1A284A, opacity: 0.5))
                    .padding(22).offset(y: 22).blur(radius: 15)
                shape.fill(LinearGradient(gradient: Gradient(stops: m.base), startPoint: .top, endPoint: .bottom))
                shape.strokeBorder(LinearGradient(gradient: Gradient(stops: [
                    .init(color: m.shine, location: 0), .init(color: m.shine.opacity(0), location: 0.1),
                    .init(color: m.shade.opacity(0), location: 0.9), .init(color: m.shade, location: 1)]), startPoint: .top, endPoint: .bottom), lineWidth: 1)
                shape.inset(by: -0.5).stroke(m.rim, lineWidth: picture.isSilver ? 1 : 0.5)
            }
        }
    }

    private func header(_ m: Metal) -> some View {
        HStack(spacing: 8) {
            Text(picture.name).fontWeight(.semibold).foregroundStyle(m.words).lineLimit(1).truncationMode(.middle)
            Text(picture.size).foregroundStyle(m.words2).fixedSize()
            Spacer(minLength: 8)
            if !picture.note.isEmpty { Text(picture.note).foregroundStyle(m.words2).lineLimit(1) }
            lamp
        }
        .font(.system(size: 12))
        .monospacedDigit()
        .frame(height: 18)
        .padding(EdgeInsets(top: 1, leading: 8, bottom: 9, trailing: 8))
    }

    @ViewBuilder private var lamp: some View {
        switch picture.light {
        case .off: Circle().fill(Color(hex: 0x80828A, opacity: 0.75)).frame(width: 8, height: 8)
        case .ok: Circle().fill(DG.green).frame(width: 8, height: 8).shadow(color: DG.green.opacity(0.7), radius: 3.5)
        case .warn: Circle().fill(DG.orange).frame(width: 8, height: 8).shadow(color: DG.orange.opacity(0.8), radius: 3.5)
        case .busy: BlinkingLamp(blinks: !reduceMotion && !still).frame(width: 8, height: 8)
        }
    }

    private func well(_ m: Metal) -> some View {
        let shape = RoundedRectangle(cornerRadius: 14, style: .continuous)
        return CellsLayout { Cells(picture: picture, metal: m, lit: picture.lit) }
            .opacity(picture.parts.isEmpty ? 1 : 0)
            .padding(8)
            .overlay {
                if !picture.parts.isEmpty { DiskParts(parts: picture.parts).padding(8).transition(.opacity) }
            }
            .background(shape.fill(m.well.shadow(.inner(color: m.wellShade, radius: 1.5, y: 1))).shadow(color: m.wellShine, radius: 0, y: 0.5))
    }
}

/// The 288 pieces.
private struct Cells: View, Animatable {
    let picture: DiskPicture
    let metal: Metal
    var lit: Double
    var animatableData: Double { get { lit } set { lit = newValue } }

    var body: some View {
        Canvas { g, size in
            let w = size.width, r = min(CellGrid.cell(w).width * 0.24, 2.5), columns = DiskPicture.columns
            // (the light that moves over them cuts the pieces it stands on)
            let edge = w * lit
            var left = g
            left.clip(to: Path(CGRect(x: -8, y: -8, width: edge + 8, height: size.height + 16)))
            for n in picture.cells.indices {
                let c = n % columns, isBeyond = picture.line.map { c >= $0 } ?? false
                let color: Color
                switch picture.cells[n] {
                case .empty: color = isBeyond ? Metal.beyond.empty : metal.empty
                case .mid: color = isBeyond ? Metal.beyond.mid : metal.mid
                case .light: color = isBeyond ? Metal.beyond.light : metal.light
                case .dark: color = isBeyond ? Metal.beyond.dark : metal.dark
                case .other: color = metal.other
                }
                let box = CellGrid.rect(n, w), shape = Path(roundedRect: box, cornerRadius: r)
                if picture.hasSweep {
                    if box.maxX > edge { g.fill(shape, with: .color(color.opacity(0.2))) }
                    if box.minX < edge { (box.maxX > edge ? left : g).fill(shape, with: .color(color)) }
                } else {
                    let isLit = Double(c) + Double(n * 3 % 4) / 4 < lit * Double(columns)
                    g.fill(shape, with: .color(isLit ? color : color.opacity(0.2)))
                }
            }
            // (what is marked stands out of its neighbours)
            for (set, fill, ring) in [(picture.hurt, Color(hex: 0xFF9330), Color(hex: 0xFFB265)), (picture.lost, Color(hex: 0xFF4D4A), Color(hex: 0xFF8A86))] {
                for n in set where Double(n % columns) < lit * Double(columns) || !picture.hasSweep {
                    let box = CellGrid.rect(n, w)
                    g.fill(Path(roundedRect: box.insetBy(dx: -3, dy: -3), cornerRadius: r + 3), with: .color(ring))
                    g.fill(Path(roundedRect: box.insetBy(dx: -1.5, dy: -1.5), cornerRadius: r + 1.5), with: .color(Color(hex: 0x1B1C20)))
                    g.fill(Path(roundedRect: box, cornerRadius: r), with: .color(fill))
                }
            }
        }
        .overlay(alignment: .leading) {
            if picture.hasSweep {
                GeometryReader { g in
                    LinearGradient(gradient: Gradient(stops: [
                        .init(color: Color(hex: 0x78B4FF, opacity: 0), location: 0), .init(color: Color(hex: 0x78B4FF, opacity: 0.5), location: 0.9),
                        .init(color: .white, location: 0.98), .init(color: .white.opacity(0), location: 1)]), startPoint: .leading, endPoint: .trailing)
                        .frame(width: 64, height: g.size.height + 16)
                        .offset(x: g.size.width * lit - 64, y: -8)
                }
                .mask(RoundedRectangle(cornerRadius: 14, style: .continuous).padding(-8))
            }
        }
    }
}

/// What a disk is divided into once it is formatted.
private struct DiskParts: View {
    let parts: [DiskPicture.Part]

    var body: some View {
        HStack(spacing: 8) {
            ForEach(parts.indices, id: \.self) { i in
                let shape = RoundedRectangle(cornerRadius: 8, style: .continuous)
                HStack(spacing: 8) {
                    Text(parts[i].title).font(.system(size: 14, weight: .semibold))
                    Text(parts[i].size).font(.system(size: 13))
                }
                .foregroundStyle(.white)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background(shape.fill(LinearGradient(colors: [Color(hex: 0x2A6FE2), Color(hex: 0x1F62D4)], startPoint: .top, endPoint: .bottom)
                    .shadow(.inner(color: .white.opacity(0.35), radius: 0, y: 1))))
            }
        }
    }
}

// MARK: - what moves for hours
// A copy takes a day: what moves meanwhile is left to Core Animation, so that it costs the app nothing.

/// The lamp of a disk that is at work.
private struct BlinkingLamp: NSViewRepresentable {
    let blinks: Bool

    func makeNSView(context: Context) -> NSView {
        let v = NSView(frame: NSRect(x: 0, y: 0, width: 8, height: 8)), l = CALayer(), color = NSColor(hex: 0x3B95FF).cgColor
        l.frame = v.bounds
        l.cornerRadius = 4
        l.backgroundColor = color
        l.shadowColor = color
        l.shadowOpacity = 1
        l.shadowRadius = 4
        l.shadowOffset = .zero
        l.masksToBounds = false
        v.layer = CALayer()
        v.wantsLayer = true
        v.layer?.masksToBounds = false
        v.layer?.addSublayer(l)
        return v
    }

    func updateNSView(_ v: NSView, context: Context) {
        guard let l = v.layer?.sublayers?.first else { return }
        if blinks, l.animation(forKey: "blink") == nil {
            let a = CABasicAnimation(keyPath: "opacity")
            a.fromValue = 1
            a.toValue = 0.35
            a.duration = 0.55
            a.autoreverses = true
            a.repeatCount = .infinity
            a.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
            a.isRemovedOnCompletion = false
            l.add(a, forKey: "blink")
        } else if !blinks { l.removeAnimation(forKey: "blink") }
    }
}

/// Pieces on their way from one disk to the other.
struct FlyingPieces: NSViewRepresentable {
    /// Where they leave and where they land: the edge of what is done on each disk, and the first line there.
    let from: CGPoint, to: CGPoint
    /// How far the lines are apart.
    let step: CGFloat
    let moves: Bool

    /// A path for each of them: (0…1 of the lines, 0…1 to the side), all different.
    private static let ways: [(row: Int, side: Double)] = [(0, 0.2), (3, 0.8), (5, 0.4), (1, 0.6), (4, 0.1), (2, 0.9), (0, 0.5), (5, 0.7), (3, 0.3), (1, 0.95),
                                                          (4, 0.45), (2, 0.05), (5, 0.65), (0, 0.85), (3, 0.15), (1, 0.35), (4, 0.75), (2, 0.55), (0, 0.25), (5, 0.9)]
    private static let flight = 0.62, every = 0.15

    final class Field: NSView {
        var made: (CGPoint, CGPoint, Bool)?
        override var isFlipped: Bool { true }
        override func hitTest(_ point: NSPoint) -> NSView? { nil }
    }

    func makeNSView(context: Context) -> Field {
        let v = Field()
        let l = CALayer()
        l.isGeometryFlipped = true
        v.layer = l
        v.wantsLayer = true
        return v
    }

    private func start(_ w: (row: Int, side: Double)) -> CGPoint { CGPoint(x: from.x - 6 + CGFloat(w.side * 14 - 7), y: from.y - 4 - CGFloat(w.row) * 3) }
    private func end(_ w: (row: Int, side: Double)) -> CGPoint { CGPoint(x: to.x - 6, y: to.y + CGFloat(w.row) * step) }

    func updateNSView(_ v: Field, context: Context) {
        if let m = v.made, m.2 == moves, abs(m.0.x - from.x) + abs(m.1.x - to.x) < 3, m.0.y == from.y, m.1.y == to.y { return }
        v.made = (from, to, moves)
        guard let field = v.layer else { return }
        field.sublayers?.forEach { $0.removeFromSuperlayer() }
        func piece(_ p: CGPoint) -> CALayer {
            let l = CALayer()
            l.bounds = CGRect(x: 0, y: 0, width: 10, height: 8)
            l.cornerRadius = 2.5
            l.backgroundColor = NSColor(hex: 0x2B86FF).cgColor
            l.position = p
            field.addSublayer(l)
            return l
        }
        guard moves else {
            for i in 0 ..< 4 {
                let q = 0.06 + 0.27 * CGFloat(i), w = Self.ways[i * 3], a = start(w), b = end(w)
                _ = piece(CGPoint(x: a.x + (b.x - a.x) * q, y: a.y + (b.y - a.y) * q))
            }
            return
        }
        // twenty flights, one after the other, again and again
        let all = Self.every * Double(Self.ways.count), now = CACurrentMediaTime()
        for (i, w) in Self.ways.enumerated() {
            let l = piece(start(w)), f = Self.flight / all
            l.opacity = 0
            let move = CAKeyframeAnimation(keyPath: "position")
            move.values = [start(w), end(w), end(w)].map { NSValue(point: $0) }
            move.keyTimes = [0, NSNumber(value: f), 1]
            move.timingFunctions = [CAMediaTimingFunction(controlPoints: 0.5, 0, 0.6, 1), CAMediaTimingFunction(name: .linear)]
            let fade = CAKeyframeAnimation(keyPath: "opacity")
            fade.values = [0, 1, 1, 0, 0]
            fade.keyTimes = [0, NSNumber(value: f * 0.15), NSNumber(value: f * 0.85), NSNumber(value: f), 1]
            let both = CAAnimationGroup()
            both.animations = [move, fade]
            both.duration = all
            both.repeatCount = .infinity
            both.beginTime = now + Self.every * Double(i) - all
            both.isRemovedOnCompletion = false
            l.add(both, forKey: "fly")
        }
    }
}

// MARK: - under the disk

/// What a place on the disk is, in a word or two under it.
struct DiskPin: Equatable {
    /// 0…1 of the width of the pieces.
    let at: Double
    let text: String
    let tone: Tone
}

/// The pins under a disk: each word beside its line; where there is no room for that, one line further down.
struct DiskPins: View {
    let pins: [DiskPin]
    private static let line: CGFloat = 17

    private struct Spot { let pin: DiskPin; let x: CGFloat; let width: CGFloat; var row = 0; var isLeft = false }

    private static func spots(_ pins: [DiskPin], _ width: CGFloat) -> [Spot] {
        func length(_ s: String) -> CGFloat { ceil((s as NSString).size(withAttributes: [.font: NSFont.systemFont(ofSize: 12, weight: .semibold)]).width) + 1 }
        var out: [Spot] = []
        // from the right: a word may go over the line of the next pin only below that
        for p in pins.sorted(by: { $0.at > $1.at }) {
            var s = Spot(pin: p, x: min(max(width * CGFloat(p.at), 0.75), width - 0.75), width: length(p.text))
            s.isLeft = s.x + 7 + s.width > width
            if s.isLeft {
                // (another pin would cut through the word)
                s.row = pins.contains { $0 != p && width * CGFloat($0.at) > s.x - 14 - s.width && width * CGFloat($0.at) <= s.x } ? pins.count - 1 : 0
            } else {
                s.row = (out.filter { o in s.x + 7 + s.width + 8 > (o.isLeft ? o.x - 7 - o.width : o.x) }.map { $0.row }.max() ?? -1) + 1
            }
            out.append(s)
        }
        return out
    }

    private static func rows(_ pins: [DiskPin], _ width: CGFloat) -> Int { (spots(pins, width).map { $0.row }.max() ?? 0) + 1 }

    var body: some View {
        PinLayout(rows: { Self.rows(pins, $0) }, line: Self.line) {
            GeometryReader { g in
                ForEach(Array(Self.spots(pins, g.size.width).enumerated()), id: \.offset) { _, s in
                    let h = 13 + Self.line * CGFloat(s.row + 1), color = s.pin.tone == .danger ? DG.red : DG.orange
                    Rectangle().fill(color).frame(width: 1.5, height: h).offset(x: s.x - 0.75)
                    Text(s.pin.text).font(.system(size: 12, weight: .semibold)).foregroundStyle(s.pin.tone.text).fixedSize()
                        .frame(height: Self.line)
                        .offset(x: s.isLeft ? s.x - 7 - s.width : s.x + 7, y: h - Self.line - 2)
                }
            }
        }
        .accessibilityHidden(true)                     // (the picture says it)
    }
}

private struct PinLayout: Layout {
    let rows: (CGFloat) -> Int
    let line: CGFloat
    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let w = proposal.replacingUnspecifiedDimensions(by: CGSize(width: 656, height: 0)).width
        return CGSize(width: w, height: 13 + line * CGFloat(rows(w)))
    }
    func placeSubviews(in b: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for s in subviews { s.place(at: b.origin, proposal: ProposedViewSize(b.size)) }
    }
}

/// Up to where the Mac writes what it should.
private struct DiskRuler: View {
    let line: Int

    var body: some View {
        GeometryReader { g in
            let x = CellGrid.edge(line, g.size.width)
            ZStack(alignment: .topLeading) {
                Rectangle().fill(DG.sep).frame(width: max(x - 4, 0), height: 1.5)
                Rectangle().fill(DG.orange).frame(width: max(g.size.width - x - 4, 2), height: 1.5).offset(x: min(x + 4, g.size.width - 2))
                Text("前 17.59 TB，Mac 写得准").foregroundStyle(DG.ink2).frame(width: max(x - 4, 0), height: 17).offset(y: 8.5)
                Text("会写错").fontWeight(.semibold).foregroundStyle(DG.orangeInk).frame(width: g.size.width, height: 17, alignment: .trailing).offset(y: 8.5)
            }
            .font(.system(size: 12))
            .lineLimit(1)
        }
        .frame(height: 34)
        .accessibilityHidden(true)
    }
}

// MARK: - the stage

/// One disk, or two of them, with what is said about places on them.
struct DiskStage: View {
    enum Under: Equatable { case nothing, ruler, pins([DiskPin]) }

    var disk: DiskPicture
    var under = Under.nothing
    /// The disk that the files go to.
    var target: DiskPicture?
    /// Files are on their way: how far each disk is, 0…1 of its width.
    var flight: (from: Double, to: Double)?
    /// Shows how the Mac goes wrong, each time this number changes.
    var show = 0
    /// What there is to see, for VoiceOver.
    let words: String
    var value = ""

    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.stillPictures) private var still
    @State private var act: WrongPlace?
    @State private var turn = 0
    private static let gap: CGFloat = 26

    var body: some View {
        VStack(spacing: 0) {
            BigDisk(picture: shown)
                .modifier(Shake(amount: act == .hit && !reduceMotion && !still ? 1 : 0))
                .overlay(alignment: .topLeading) { if let l = disk.line, under != .nothing { mark(l) } }
                .zIndex(1)
            switch under {
            case .nothing: EmptyView()
            case .ruler:
                if let l = disk.line {
                    ZStack(alignment: .top) {
                        DiskRuler(line: l).opacity(act == nil ? 1 : 0)
                        if let a = act {
                            Text(a.words).font(.system(size: 13, weight: .semibold)).foregroundStyle(DG.orangeInk)
                                .frame(maxWidth: .infinity, minHeight: 34, alignment: a == .made ? .trailing : a == .moved ? .center : .leading)
                        }
                    }
                    .padding(.horizontal, CellGrid.inset).padding(.top, 12)
                }
            case .pins(let p): if !p.isEmpty { DiskPins(pins: p).padding(.horizontal, CellGrid.inset) }
            }
            if let t = target { BigDisk(picture: t).padding(.top, Self.gap) }
        }
        .overlay { if act != nil { folder } }
        .overlay { if let f = flight, target != nil { flying(f) } }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(words)
        .accessibilityValue(value)
        .accessibilityAddTraits(flight != nil || disk.hasSweep ? [.isImage, .updatesFrequently] : .isImage)
        .onChange(of: show) { _ in tell() }
    }

    /// 16 TiB: through the pieces, and on to what stands under it.
    private func mark(_ line: Int) -> some View {
        GeometryReader { g in
            let x = CellGrid.inset + CellGrid.edge(line, g.size.width - 2 * CellGrid.inset), below: CGFloat = under == .ruler ? 12 : 0
            VStack(spacing: 0) {
                Capsule().fill(Color.white).frame(width: 2, height: g.size.height - 30)
                Rectangle().fill(DG.ink).frame(width: 2, height: below)
            }
            .offset(x: x - 1, y: 30)
        }
        .allowsHitTesting(false)
    }

    private func flying(_ f: (from: Double, to: Double)) -> some View {
        GeometryReader { g in
            let w = g.size.width, field = w - 2 * CellGrid.inset, h = CellGrid.diskHeight(w)
            FlyingPieces(from: CGPoint(x: CellGrid.inset + field * CGFloat(f.from), y: h - 12), to: CGPoint(x: CellGrid.inset + field * CGFloat(f.to), y: h + Self.gap + CellGrid.top + 4),
                         step: CellGrid.cell(field).height + CellGrid.gap, moves: !reduceMotion && !still)
        }
        .allowsHitTesting(false)
    }

    // MARK: how the Mac goes wrong

    private enum WrongPlace {
        case made, moved, hit
        var words: String {
            switch self {
            case .made: return "新建一个文件夹，本来该放在这里"
            case .moved: return "Mac 往前错了整整 17.59 TB……"
            case .hit: return "……写到了这里，压坏了原来的文件"
            }
        }
    }

    private static let hit: Set<Int> = [98, 99, 146, 147]
    private var shown: DiskPicture {
        guard act == .hit else { return disk }
        var d = disk
        d.hurt.formUnion(Self.hit)
        for n in Self.hit where d.cells[n] == .empty { d.cells[n] = .mid }
        return d
    }

    private var folder: some View {
        GeometryReader { g in
            let w = g.size.width, field = w - 2 * CellGrid.inset, y = CellGrid.top + CellGrid.height(field) / 2
            let line = Double(disk.line ?? 42) / Double(DiskPicture.columns), from = line + (1 - line) / 2
            FolderGlyph()
                .modifier(Flight(q: act == .made ? 0 : 1, from: CGPoint(x: CellGrid.inset + field * CGFloat(from), y: y), to: CGPoint(x: CellGrid.inset + field * 0.064, y: y),
                                 flies: !reduceMotion && !still))
                .transition(reduceMotion || still ? .opacity : .asymmetric(insertion: .offset(y: -64).combined(with: .opacity), removal: .opacity))
        }
        .allowsHitTesting(false)
    }

    private func tell() {
        turn += 1
        let n = turn
        func at(_ t: Double, _ a: WrongPlace?, _ how: Animation) {
            DispatchQueue.main.asyncAfter(deadline: .now() + t) {
                guard n == turn else { return }
                withAnimation(reduceMotion || still ? nil : how) { act = a }
                if let a { speak(a.words) }
            }
        }
        at(0, .made, .timingCurve(0.2, 0.8, 0.2, 1, duration: 0.36))
        at(1.5, .moved, .timingCurve(0.45, 0, 0.4, 1, duration: 0.9))
        at(2.44, .hit, .linear(duration: 0.24))
        at(5.8, nil, .easeOut(duration: 0.26))
    }
}

/// Says something to a person who uses VoiceOver.
func speak(_ s: String) {
    guard NSWorkspace.shared.isVoiceOverEnabled, let w = NSApp.mainWindow else { return }
    NSAccessibility.post(element: w, notification: .announcementRequested, userInfo: [.announcement: s, .priority: NSAccessibilityPriorityLevel.high.rawValue])
}

private struct FolderGlyph: View {
    var body: some View {
        Image(systemName: "folder.fill").font(.system(size: 23)).foregroundStyle(DG.orange)
            .background(Image(systemName: "folder.fill").font(.system(size: 26, weight: .bold)).foregroundStyle(.white))
            .shadow(color: .black.opacity(0.28), radius: 3, y: 4)
    }
}

/// In an arc from one place to the other.
private struct Flight: ViewModifier, Animatable {
    var q: Double
    let from: CGPoint, to: CGPoint
    let flies: Bool
    var animatableData: Double { get { q } set { q = newValue } }

    func body(content: Content) -> some View {
        let up = flies ? sin(.pi * q) : 0
        content.rotationEffect(.degrees(-14 * up)).position(x: from.x + (to.x - from.x) * CGFloat(q), y: from.y - CGFloat(up) * 92)
    }
}

private struct Shake: GeometryEffect {
    var amount: CGFloat
    var animatableData: CGFloat { get { amount } set { amount = newValue } }
    func effectValue(size: CGSize) -> ProjectionTransform { ProjectionTransform(CGAffineTransform(translationX: -3 * sin(amount * .pi * 2) * (1 - amount), y: 0)) }
}

/// A disk that is well below the line: how far it is from there.
struct FarFromLine: View {
    let disk: DiskPicture
    let words: String

    var body: some View {
        GeometryReader { g in
            let w = g.size.width * 0.6, h = CellGrid.diskHeight(w)
            HStack(spacing: 0) {
                BigDisk(picture: disk).frame(width: w)
                Line().stroke(DG.ink3, style: StrokeStyle(lineWidth: 1.5, dash: [4.5, 3])).frame(height: 1.5).padding(.horizontal, 12)
                Rectangle().fill(DG.ink).frame(width: 2, height: 94)
                Text("17.59 TB").font(.system(size: 12, weight: .semibold)).foregroundStyle(DG.ink).fixedSize().padding(.leading, 9)
            }
            .frame(width: g.size.width, height: max(h, 94))
        }
        .frame(height: 112)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(words)
        .accessibilityAddTraits(.isImage)
    }

    private struct Line: Shape {
        func path(in r: CGRect) -> Path { Path { $0.move(to: CGPoint(x: r.minX, y: r.midY)); $0.addLine(to: CGPoint(x: r.maxX, y: r.midY)) } }
    }
}
