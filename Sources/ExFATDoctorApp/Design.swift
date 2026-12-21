import SwiftUI

// Small things that every page needs.  The colours and buttons are in Palette.swift, how a page is made in Page.swift.

private struct StillPicturesKey: EnvironmentKey { static let defaultValue = false }
extension EnvironmentValues {
    /// Nothing moves, and what would be moving is drawn as it stands still: for pictures (see DevHarness.swift).
    var stillPictures: Bool {
        get { self[StillPicturesKey.self] }
        set { self[StillPicturesKey.self] = newValue }
    }
}

/// Lays its children out left to right and wraps to a new line when the width runs out.
struct FlowLayout: Layout {
    var spacing: CGFloat = 8

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        arrange(width: proposal.width ?? .infinity, subviews).size
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        let a = arrange(width: bounds.width, subviews)
        for (i, p) in a.points.enumerated() {
            subviews[i].place(at: CGPoint(x: bounds.minX + p.x, y: bounds.minY + p.y), proposal: .unspecified)
        }
    }

    private func arrange(width: CGFloat, _ subviews: Subviews) -> (points: [CGPoint], size: CGSize) {
        var points: [CGPoint] = []
        var x: CGFloat = 0, y: CGFloat = 0, line: CGFloat = 0, widest: CGFloat = 0
        for s in subviews {
            let d = s.sizeThatFits(.unspecified)
            if x > 0 && x + d.width > width { x = 0; y += line + spacing; line = 0 }
            points.append(CGPoint(x: x, y: y))
            widest = max(widest, x + d.width)
            x += d.width + spacing
            line = max(line, d.height)
        }
        return (points, CGSize(width: widest, height: y + line))
    }
}
