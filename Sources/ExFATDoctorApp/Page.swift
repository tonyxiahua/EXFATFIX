import SwiftUI
import AppKit

// How a page is made: one line that says it, a sentence under it, the picture, one list, and at the bottom what is good to know at the
// left and the buttons at the right – “取消” or “返回” first, the one that goes on last and blue.

/// A short fact with its symbol, at the bottom left.
struct Fact: Identifiable, Equatable {
    var id: String { text }
    let icon: String
    let text: String
    /// What VoiceOver reads, where the symbol says more than the words.
    var said: String?
}

/// A link in the sentence under the title.
struct PageLink {
    let title: String
    let run: () -> Void
}

struct Page<Picture: View, Under: View, Foot: View>: View {
    /// Says which page it is: when that changes, all but the picture fades.
    let key: String
    let title: String
    var text = ""
    var link: PageLink?
    @ViewBuilder let picture: Picture
    @ViewBuilder let under: Under
    @ViewBuilder let foot: Foot
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    static var side: CGFloat { 36 }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            PageHead(title: title, text: text, link: link).id("head " + key).transition(.opacity)
                .padding(.horizontal, Self.side)
            GeometryReader { g in
                ScrollView {
                    Pile {
                        picture
                        under.id("under " + key).transition(.opacity)
                    }
                    .padding(.vertical, 20)
                    .padding(.horizontal, Self.side)
                    .frame(maxWidth: .infinity, minHeight: g.size.height)
                }
                .modifier(NoBounce())
                .overlay { SoftEdges() }
            }
            foot.id("foot " + key).transition(.opacity)
                .frame(maxWidth: .infinity, minHeight: 36, alignment: .bottom)
                .padding(.horizontal, Self.side)
        }
        .padding(.top, 28)
        .padding(.bottom, 24)
        .frame(maxWidth: 1080)                          // (on a big screen the disk does not grow without end)
        // (the window is as high as the person wants it: what does not fit scrolls.  Without the zeros the words would ask for as much room as they need
        // when the page is as narrow as it can be, which is higher than any screen.)
        .frame(minWidth: 0, maxWidth: .infinity, minHeight: 0, maxHeight: .infinity)
        .background(DG.win.ignoresSafeArea())
        .font(.system(size: 13))
        .foregroundStyle(DG.ink)
        .animation(reduceMotion ? nil : .easeOut(duration: 0.16), value: key)
    }
}

private struct NoBounce: ViewModifier {
    @ViewBuilder func body(content: Content) -> some View {
        if #available(macOS 13.3, *) { content.scrollBounceBehavior(.basedOnSize) } else { content }
    }
}

/// What is longer than the page does not end as if cut off with a knife.  (Where nothing is cut off there is nothing but the page under it.)
private struct SoftEdges: View {
    var body: some View {
        VStack(spacing: 0) {
            LinearGradient(colors: [DG.win, DG.win.opacity(0)], startPoint: .top, endPoint: .bottom).frame(height: 14)
            Spacer(minLength: 0)
            LinearGradient(colors: [DG.win.opacity(0), DG.win], startPoint: .top, endPoint: .bottom).frame(height: 14)
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}

/// One thing under the other, with room between them; what has nothing to show takes none.
struct Pile: Layout {
    var spacing: CGFloat = 18

    private func heights(_ width: CGFloat?, _ s: Subviews) -> [CGSize] { s.map { $0.sizeThatFits(ProposedViewSize(width: width, height: nil)) } }

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let all = heights(proposal.width, subviews), shown = all.filter { $0.height > 0 }
        return CGSize(width: proposal.width ?? all.map(\.width).max() ?? 0, height: shown.map(\.height).reduce(0, +) + spacing * CGFloat(max(shown.count - 1, 0)))
    }

    func placeSubviews(in b: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        var y = b.minY
        for (s, d) in zip(subviews, heights(b.width, subviews)) {
            s.place(at: CGPoint(x: b.minX, y: y), proposal: ProposedViewSize(width: b.width, height: nil))
            if d.height > 0 { y += d.height + spacing }
        }
    }
}

struct PageHead: View {
    let title: String
    let text: String
    var link: PageLink?

    var body: some View {
        VStack(alignment: .leading, spacing: 9) {
            Text(title).font(.system(size: 26, weight: .bold)).tracking(-0.2).monospacedDigit().fixedSize(horizontal: false, vertical: true)
                .accessibilityAddTraits(.isHeader)
            if !text.isEmpty || link != nil {
                (Text(text).foregroundColor(DG.ink2) + Text(linked))
                    .font(.system(size: 14)).lineSpacing(4).monospacedDigit().fixedSize(horizontal: false, vertical: true)
                    .tint(DG.blueInk)
                    .environment(\.openURL, OpenURLAction { _ in link?.run(); return .handled })
                    // (VoiceOver finds a link inside a text, but cannot press it)
                    .accessibilityRepresentation {
                        VStack {
                            if !text.isEmpty { Text(text) }
                            if let link { Button(link.title, action: link.run) }
                        }
                    }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var linked: AttributedString {
        guard let link else { return AttributedString() }
        var a = AttributedString(link.title)
        a.link = URL(string: "exfatdoctor:link")
        return a
    }
}

/// What stands at the bottom of a page.
struct PageFoot<Leading: View>: View {
    var buttons: [StepButton] = []
    /// What is seldom wanted: in a menu before the buttons.
    var more: [StepButton] = []
    @ViewBuilder let leading: Leading

    var body: some View {
        HStack(spacing: 18) {
            leading.frame(maxWidth: .infinity, alignment: .leading)
            HStack(spacing: 12) {
                if !more.isEmpty {
                    // (as high as a word, so that it is as high as the buttons beside it)
                    Menu { ForEach(more) { b in Button(b.title, action: b.run).disabled(!b.enabled) } } label: { Text("更").hidden().overlay { Image(systemName: "ellipsis") } }
                        .menuStyle(.button).menuIndicator(.hidden).modifier(SystemButton()).fixedSize()
                        .help("更多").accessibilityLabel("更多")
                }
                StepButtons(buttons)
            }
        }
    }
}

/// The facts at the bottom left.
struct Facts: View {
    let facts: [Fact]
    init(_ facts: [Fact]) { self.facts = facts }

    var body: some View {
        FlowLayout(spacing: 18) {
            ForEach(facts) { f in
                HStack(spacing: 6) {
                    Image(systemName: f.icon).font(.system(size: 12.5, weight: .medium)).frame(width: 16).accessibilityHidden(true)
                    Text(f.text).font(.system(size: 12)).monospacedDigit().lineLimit(1)
                }
                .foregroundStyle(DG.ink2)
                .frame(height: 18)                      // (the symbols are not all of one height)
                .fixedSize()
                .accessibilityElement(children: .combine)
                .accessibilityLabel(f.said ?? f.text)
            }
        }
    }
}

/// A button of a page.
struct StepButton: Identifiable {
    var id: String { title }
    let title: String
    /// The thing to do now.
    var main = false
    var enabled = true
    var help = ""
    let run: () -> Void
}

struct StepButtons: View {
    let buttons: [StepButton]
    init(_ buttons: [StepButton]) { self.buttons = buttons }

    var body: some View {
        HStack(spacing: 12) {
            ForEach(buttons) { b in
                if b.main {
                    Button(b.title, action: b.run).disabled(!b.enabled).buttonStyle(.ink).keyboardShortcut(.defaultAction).help(b.help)
                } else { Button(b.title, action: b.run).disabled(!b.enabled).buttonStyle(.quiet).help(b.help) }
            }
        }
        .fixedSize()
    }
}

// MARK: - the list

/// A line of the list: a symbol, a few bold words, the rest of the sentence; and it may unfold to names, or have a button.
struct PageRow: Identifiable {
    let id: String
    let icon: String
    var tone = Tone.neutral
    let title: String
    var detail = ""
    /// The names that it unfolds to, and what stands under them; or whatever else there is to see.
    var names: [String] = []
    var more = ""
    var inside: (() -> AnyView)?
    /// A sentence of its own under the line.
    var advice = ""
    var buttons: [StepButton] = []
    var help = ""

    /// Something to know, in one sentence.
    static func note(_ icon: String, _ text: String, _ tone: Tone = .neutral) -> PageRow { PageRow(id: text, icon: icon, tone: tone, title: text) }
}

struct RowList: View {
    let rows: [PageRow]
    init(_ rows: [PageRow]) { self.rows = rows }

    var body: some View {
        if !rows.isEmpty {
            ListBox { ForEach(Array(rows.enumerated()), id: \.element.id) { i, r in RowView(row: r, isFirst: i == 0) } }
        }
    }
}

/// The box that lines stand in.
struct ListBox<Content: View>: View {
    @ViewBuilder let content: Content
    var body: some View {
        let shape = RoundedRectangle(cornerRadius: 14, style: .continuous)
        VStack(spacing: 0) { content }.frame(maxWidth: .infinity).background(DG.sheet).clipShape(shape)
    }
}

/// Between two lines.  (Only half of its height is filled: a view that is no higher than a pixel can be rounded to nothing.)
struct RowLine: View {
    var body: some View { Hair().fill(DG.sep).frame(height: 1) }

    private struct Hair: Shape {
        func path(in r: CGRect) -> Path { Path(CGRect(x: r.minX, y: r.minY, width: r.width, height: 0.5)) }
    }
}

/// A line under the pointer is a little darker.
struct HoverWash: ViewModifier {
    var isOn = true
    @State private var hover = false
    func body(content: Content) -> some View { content.onHover { hover = $0 && !DevHarness.active }.background(hover && isOn ? DG.sheetHover : .clear) }
}

private struct RowView: View {
    let row: PageRow
    let isFirst: Bool
    @State private var isOpen = DevHarness.openMore
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    private var opens: Bool { !row.names.isEmpty || row.inside != nil }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            if !isFirst { RowLine() }
            if opens {
                Button { withAnimation(reduceMotion ? nil : .easeOut(duration: 0.16)) { isOpen.toggle() } } label: { line }
                    .buttonStyle(.plain)
                    .modifier(HoverWash())
                    .accessibilityValue(isOpen ? "已展开" : "已折叠")
            } else { line }
            if opens && isOpen { names.transition(.opacity) }
        }
        .help(row.help)
    }

    private var line: some View {
        HStack(spacing: 11) {
            Image(systemName: row.icon).font(.system(size: 15, weight: .medium)).foregroundStyle(row.tone.icon).frame(width: 20)
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 2) {
                (Text(row.title).font(.system(size: 13, weight: .semibold)).foregroundColor(DG.ink)
                    + Text(row.detail.isEmpty ? "" : "\u{2002}\u{2002}" + row.detail).font(.system(size: 12)).foregroundColor(DG.ink2))
                    .monospacedDigit().fixedSize(horizontal: false, vertical: true)
                if !row.advice.isEmpty { Text(row.advice).font(.system(size: 12)).foregroundStyle(DG.ink2).fixedSize(horizontal: false, vertical: true) }
            }
            Spacer(minLength: 8)
            ForEach(row.buttons) { b in Button(b.title, action: b.run).disabled(!b.enabled).buttonStyle(.small) }
            if opens {
                Image(systemName: "chevron.right").font(.system(size: 11, weight: .semibold)).foregroundStyle(DG.ink2)
                    .rotationEffect(.degrees(isOpen ? 90 : 0)).accessibilityHidden(true)
            }
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 8)
        .frame(minHeight: 42)
        .contentShape(Rectangle())
    }

    private var names: some View {
        // (made as they come into view: there may be hundreds)
        LazyVStack(alignment: .leading, spacing: 3) {
            if let i = row.inside { i() }
            ForEach(Array(row.names.prefix(300).enumerated()), id: \.offset) { _, n in
                Text(n).font(.system(size: 12)).foregroundStyle(DG.ink2).textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
            }
            if !row.more.isEmpty { Text(row.more).font(.system(size: 12)).foregroundStyle(DG.ink2) }
        }
        .padding(EdgeInsets(top: 0, leading: 45, bottom: 11, trailing: 14))
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// What is pressed looks like what it is.  (With macOS' own `plain` the words of a line that cannot be chosen would be dimmed until they are hard to read.)
struct AsItIsButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View { configuration.label.opacity(configuration.isPressed ? 0.75 : 1) }
}

extension ButtonStyle where Self == AsItIsButtonStyle {
    static var asItIs: AsItIsButtonStyle { AsItIsButtonStyle() }
}

/// A line that can be chosen, with the round mark of a choice before it.
struct ChoiceRow: View {
    let isFirst: Bool
    let isChosen: Bool
    var enabled = true
    var icon: String?
    let title: String
    var detail = ""
    var tone = Tone.neutral
    let choose: () -> Void

    var body: some View {
        VStack(spacing: 0) {
            if !isFirst { RowLine() }
            Button(action: choose) {
                HStack(spacing: 11) {
                    RadioMark(isOn: isChosen, enabled: enabled)
                    if let icon {
                        Image(systemName: icon).font(.system(size: 15, weight: .medium)).foregroundStyle(enabled ? DG.blueInk : DG.ink2).frame(width: 20)
                    }
                    (Text(title).font(.system(size: 13, weight: .semibold)).foregroundColor(enabled ? DG.ink : DG.ink2)
                        + Text(detail.isEmpty ? "" : "\u{2002}\u{2002}" + detail).font(.system(size: 12)).foregroundColor(tone == .neutral ? DG.ink2 : tone.text))
                        .monospacedDigit().fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 8)
                }
                .padding(.horizontal, 14).padding(.vertical, 8)
                .frame(minHeight: 42)
                .contentShape(Rectangle())
            }
            .buttonStyle(.asItIs)
            .disabled(!enabled)
            .modifier(HoverWash(isOn: enabled))
            .accessibilityAddTraits(isChosen ? .isSelected : [])
        }
    }
}

private struct RadioMark: View {
    let isOn: Bool
    let enabled: Bool

    var body: some View {
        ZStack {
            if isOn {
                Circle().fill(DG.blue)
                Circle().fill(.white).frame(width: 6, height: 6)
            } else { Circle().strokeBorder(enabled ? DG.ink2 : DG.ink3, lineWidth: 1) }
        }
        .frame(width: 16, height: 16)
        .accessibilityHidden(true)
    }
}

/// One of two answers, as a card.
struct ChoiceCard: View {
    let icon: String
    let title: String
    let text: String
    let isChosen: Bool
    let choose: () -> Void

    var body: some View {
        let shape = RoundedRectangle(cornerRadius: 14, style: .continuous)
        Button(action: choose) {
            HStack(spacing: 13) {
                Image(systemName: icon).font(.system(size: 19, weight: .medium)).foregroundStyle(DG.blueInk).frame(width: 24)
                VStack(alignment: .leading, spacing: 3) {
                    Text(title).font(.system(size: 14, weight: .semibold)).foregroundStyle(DG.ink)
                    Text(text).font(.system(size: 12)).foregroundStyle(DG.ink2)
                }
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 15).padding(.vertical, 13)
            .background(shape.fill(DG.sheet))
            .overlay(shape.strokeBorder(isChosen ? DG.blue2 : .clear, lineWidth: 2))
            .contentShape(shape)
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(isChosen ? .isSelected : [])
    }
}
