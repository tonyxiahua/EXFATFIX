import SwiftUI
import AppKit
import UniformTypeIdentifiers

// The pictures of the two tools: a video as a strip of film that ends with its list of contents (“目录”), and many files as a sheet of
// small frames.  Both are made of the same blue pieces as the disk.

/// The three blues of the pieces.
enum Piece {
    static let plain = Color(light: 0x6BA2F5, dark: 0x4A86EA), light = Color(light: 0x8DB8FA, dark: 0x6A9FF2), dark = Color(light: 0x4D88EA, dark: 0x3570D6)
}

/// A video from its beginning to its end.
struct Film: Equatable {
    /// The list at its end, by which a player finds the pictures: there, not there, or written anew.
    enum Index { case whole, lost, new }
    var index = Index.lost
    /// How far it is lit, while something goes through it.
    var lit = 1.0
    var hasSweep = false
    /// Parts of it that are not there, 0…1.
    var missing: [ClosedRange<Double>] = []
    /// Where something is wrong.
    var marks: [Double] = []
    /// Under its beginning, or at `at`; and under its end.
    var from = "", at = 0.0, to = ""
    /// A spare list lies between the pictures.
    var hasSpare = false
    /// In words.
    var words = ""
}

struct FilmStrip: View {
    let film: Film
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    private static let frames = 13, gap: CGFloat = 3, height: CGFloat = 38, wide: CGFloat = 1.7

    var body: some View {
        VStack(spacing: 7) {
            GeometryReader { g in
                let w = (g.size.width - Self.gap * CGFloat(Self.frames)) / (CGFloat(Self.frames) + Self.wide)
                HStack(spacing: Self.gap) {
                    ForEach(0 ..< Self.frames, id: \.self) { i in frame(i).frame(width: max(w, 1)) }
                    index
                }
                .overlay(alignment: .leading) {
                    if film.hasSweep {
                        let all = w * CGFloat(Self.frames) + Self.gap * CGFloat(Self.frames - 1)
                        Capsule().fill(Color.white).frame(width: 2.5, height: Self.height + 10).shadow(color: DG.blue2, radius: 5)
                            .offset(x: all * film.lit - 1.25)
                    }
                }
            }
            .frame(height: Self.height)
            if !film.from.isEmpty || !film.to.isEmpty { under }
        }
        .frame(maxWidth: 520)
        .animation(reduceMotion ? nil : .easeOut(duration: 0.3), value: film)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(film.words)
        .accessibilityAddTraits(.isImage)
        .accessibilityHidden(film.words.isEmpty)
    }

    private func frame(_ i: Int) -> some View {
        let a = Double(i) / Double(Self.frames), b = Double(i + 1) / Double(Self.frames), mid = (a + b) / 2
        // (what is missing is seen even if it is short)
        let isMissing = film.missing.contains { $0.contains(mid) || $0.lowerBound >= a && $0.upperBound <= b || $0.upperBound >= 0.999 && i == Self.frames - 1 }
        let isMarked = film.marks.contains { $0 >= a && ($0 < b || i == Self.frames - 1 && $0 >= b) }
        let shape = RoundedRectangle(cornerRadius: 5, style: .continuous), color = i % 4 == 0 ? Piece.dark : i % 3 == 2 ? Piece.light : Piece.plain
        return ZStack {
            if isMissing { shape.strokeBorder(DG.orange, style: StrokeStyle(lineWidth: 1.5, dash: [3, 2.5])) } else {
                shape.fill(color.opacity(mid <= film.lit ? 1 : 0.25))
                if isMarked { shape.strokeBorder(DG.orange, lineWidth: 2.5) }
                if film.hasSpare && i == 8 { Image(systemName: "list.bullet").font(.system(size: 13, weight: .bold)).foregroundStyle(.white) }
            }
        }
    }

    @ViewBuilder private var index: some View {
        let shape = RoundedRectangle(cornerRadius: 5, style: .continuous), word = Text("目录").font(.system(size: 12, weight: .semibold))
        ZStack {
            switch film.index {
            case .lost: shape.strokeBorder(DG.orange, lineWidth: 1.5); word.foregroundStyle(DG.orangeInk)
            case .whole: shape.fill(Piece.dark); word.foregroundStyle(.white)
            case .new: shape.fill(DG.tick); word.foregroundStyle(.white)
            }
        }
        .frame(maxWidth: .infinity)
    }

    /// The words under it, each at its place.
    private var under: some View {
        GeometryReader { g in
            let all = g.size.width * CGFloat(Self.frames) / (CGFloat(Self.frames) + Self.wide)
            Text(film.from).fixedSize().frame(width: max(all * film.at, 0), alignment: .trailing).frame(minWidth: film.at > 0.25 ? 0 : all, alignment: film.at > 0.25 ? .trailing : .leading)
            Text(film.to).fixedSize().frame(width: all, alignment: .trailing).opacity(film.at > 0.72 ? 0 : 1)
        }
        .font(.system(size: 12)).monospacedDigit().foregroundStyle(DG.ink2)
        .frame(height: 16)
    }
}

/// Many files.
struct FileSheet: View {
    /// How many of the 36 have something wrong.
    var bad = [16, 29]
    var lit = 1.0
    var words = ""

    var body: some View {
        LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 5), count: 12), spacing: 5) {
            ForEach(0 ..< 36, id: \.self) { i in
                let shape = RoundedRectangle(cornerRadius: 4, style: .continuous), isLit = Double(i) < lit * 36
                ZStack {
                    if bad.contains(i) && isLit { shape.strokeBorder(DG.orange, lineWidth: 1.5) } else {
                        shape.fill(((i + 1) % 5 == 0 ? Piece.dark : (i + 1) % 3 == 0 ? Piece.light : Piece.plain).opacity(isLit ? 1 : 0.25))
                    }
                }
                .aspectRatio(4 / 3, contentMode: .fit)
            }
        }
        .frame(maxWidth: 420)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(words)
        .accessibilityAddTraits(.isImage)
        .accessibilityHidden(words.isEmpty)
    }

    /// The places of so many bad ones of all, all over the sheet, the same each time.
    static func places(_ bad: Int, of all: Int) -> [Int] {
        guard bad > 0, all > 0 else { return [] }
        let n = min(max(Int((Double(bad) / Double(all) * 36).rounded()), min(bad, 3)), 36)
        return (0 ..< n).map { (16 + $0 * 13) % 36 }
    }
}

/// Where files can be dropped; a picture of what they are in it.
struct DropZone<Picture: View>: View {
    /// What to do, at its bottom; "": the picture says it.
    let text: String
    /// Files can be dropped just now.
    var takes = true
    let drop: ([URL]) -> Void
    @ViewBuilder let picture: Picture
    @State private var isOver = false

    var body: some View {
        let shape = RoundedRectangle(cornerRadius: 24, style: .continuous)
        VStack(spacing: 16) {
            picture
            if !text.isEmpty { Text(text).font(.system(size: 13)).foregroundStyle(DG.ink2) }
        }
        .frame(maxWidth: .infinity)
        .padding(EdgeInsets(top: 26, leading: 24, bottom: 22, trailing: 24))
        .background(shape.fill(isOver ? DG.sheetHover : DG.sheet))
        .overlay {
            if isOver { shape.strokeBorder(DG.blue2, lineWidth: 2) } else if !text.isEmpty { shape.strokeBorder(DG.ink3, style: StrokeStyle(lineWidth: 1.5, dash: [4.5, 3])) }
        }
        .onDrop(of: takes ? [.fileURL] : [], isTargeted: $isOver) { all in
            var urls: [URL] = []
            let group = DispatchGroup()
            for p in all where p.hasItemConformingToTypeIdentifier(UTType.fileURL.identifier) {
                group.enter()
                _ = p.loadObject(ofClass: URL.self) { u, _ in
                    DispatchQueue.main.async { if let u { urls.append(u.standardizedFileURL) }; group.leave() }
                }
            }
            group.notify(queue: .main) { if !urls.isEmpty { drop(urls.sorted { $0.path < $1.path }) } }
            return true
        }
    }
}
