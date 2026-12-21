import SwiftUI
import AppKit

// The colours of the app, for the light look and for the dark one, and the buttons, after the design 「硬盘医生 新设计」
// (design/设计与动效规范.md, its first chapter).  Words have at least 4.5 : 1 against what they stand on, in both looks;
// design/new_ui_screens/tools/contrast.sh prints the numbers.

extension NSColor {
    /// 0xRRGGBB in sRGB.
    convenience init(hex: UInt32, _ opacity: CGFloat = 1) {
        self.init(srgbRed: CGFloat(hex >> 16 & 0xFF) / 255, green: CGFloat(hex >> 8 & 0xFF) / 255, blue: CGFloat(hex & 0xFF) / 255, alpha: opacity)
    }
}

extension Color {
    /// 0xRRGGBB in sRGB.
    init(hex: UInt32, opacity: Double = 1) { self.init(nsColor: NSColor(hex: hex, opacity)) }

    /// One colour for the light look, another for the dark one; `strong`: what takes their place when the person has asked macOS for more contrast.
    init(_ light: NSColor, _ dark: NSColor, strong: (light: NSColor, dark: NSColor)? = nil) {
        self.init(nsColor: NSColor(name: nil) { a in
            switch a.bestMatch(from: [.aqua, .darkAqua, .accessibilityHighContrastAqua, .accessibilityHighContrastDarkAqua]) {
            case .darkAqua?: return dark
            case .accessibilityHighContrastAqua?: return strong?.light ?? light
            case .accessibilityHighContrastDarkAqua?: return strong?.dark ?? dark
            default: return light
            }
        })
    }
    init(light: UInt32, dark: UInt32) { self.init(NSColor(hex: light), NSColor(hex: dark)) }
}

enum DG {
    // MARK: what things stand on
    static let win = Color(light: 0xFFFFFF, dark: 0x1D1D20)                                // the page
    static let sheet = Color(light: 0xF6F7F9, dark: 0x28282C)                              // lists, cards
    static let sheetHover = Color(light: 0xEFF1F5, dark: 0x303035)                         // ... under the pointer
    static let side = Color(light: 0xFAFBFC, dark: 0x232327)                               // the column with the technical details
    static let wash = Color(NSColor(hex: 0, 0.05), NSColor(hex: 0xFFFFFF, 0.08))           // chips, notes
    static let wash2 = Color(NSColor(hex: 0, 0.085), NSColor(hex: 0xFFFFFF, 0.14))         // grooves, the circles of numbers
    static let sep = Color(NSColor(hex: 0, 0.1), NSColor(hex: 0xFFFFFF, 0.12),
                           strong: (NSColor(hex: 0, 0.45), NSColor(hex: 0xFFFFFF, 0.5)))   // lines of 1 pt

    // MARK: words
    static let ink = Color(light: 0x1D1D1F, dark: 0xF2F2F4)
    static let ink2 = Color(NSColor(hex: 0x66666B), NSColor(hex: 0xA6A6AD),
                            strong: (NSColor(hex: 0x3A3A3E), NSColor(hex: 0xD6D6DB)))      // explanations
    /// The same in the list at the left.  (Before macOS 26 the desktop shines through it: in the dark look it can be much lighter than a page.)
    static let sideInk2: Color = {
        if #available(macOS 26.0, *), !OldLook.on { return ink2 }
        return Color(NSColor(hex: 0x5C5C61), NSColor(hex: 0xC6C6CC), strong: (NSColor(hex: 0x3A3A3E), NSColor(hex: 0xE4E4E8)))
    }()
    static let ink3 = Color(NSColor(hex: 0xA2A2A8), NSColor(hex: 0x6F6F77),
                            strong: (NSColor(hex: 0x6E6E73), NSColor(hex: 0x9A9AA1)))      // what cannot be used now, dots: never words that matter

    // MARK: colours that say something
    static let blue = Color(light: 0x0A6CF0, dark: 0x0C6DF0)                               // the one button that goes on
    static let blue2 = Color(light: 0x2B86FF, dark: 0x3B95FF)                              // progress
    static let blueInk = Color(light: 0x0A5FD6, dark: 0x62ADFF)                            // links, symbols
    static let orange = Color(light: 0xFF8D28, dark: 0xFF9A3C)
    static let orangeInk = Color(light: 0xA84A00, dark: 0xFFB065)
    static let red = Color(light: 0xF0303A, dark: 0xFF5157)
    static let redInk = Color(light: 0xC8101F, dark: 0xFF8085)
    static let green = Color(light: 0x2FBF55, dark: 0x35D162)
    static let greenInk = Color(light: 0x0A7431, dark: 0x5ADE80)
    static let tick = Color(light: 0x1F9E45, dark: 0x1F9E45)                               // the circle behind a white tick

    /// What a bar is filled with as it goes on.
    static let fill = LinearGradient(gradient: Gradient(colors: [blue2, blue]), startPoint: .leading, endPoint: .trailing)
}

/// How a disk or a result is doing.  Red only for what cannot be saved.
enum Tone {
    case neutral, success, caution, warning, danger

    /// Symbols and words.
    var text: Color {
        switch self {
        case .neutral: return DG.ink
        case .success: return DG.greenInk
        case .caution, .warning: return DG.orangeInk
        case .danger: return DG.redInk
        }
    }
    var icon: Color { self == .neutral ? DG.blueInk : text }
    /// The tile behind a symbol.
    var tile: Color {
        switch self {
        case .neutral: return DG.wash
        case .success: return DG.green.opacity(0.13)
        case .caution, .warning: return DG.orange.opacity(0.14)
        case .danger: return DG.red.opacity(0.12)
        }
    }
    var edge: Color {
        switch self {
        case .neutral: return DG.sep
        case .success: return DG.green.opacity(0.35)
        case .caution, .warning: return DG.orange.opacity(0.4)
        case .danger: return DG.red.opacity(0.35)
        }
    }
}

// MARK: - buttons

/// The buttons are those of macOS: on every version they look the way they do elsewhere on that Mac.  The one that goes on is blue, the
/// others are grey; all of a row have the same height (36 pt, on macOS 13 its large size).
struct SystemButton: ViewModifier {
    var main = false
    var large = true

    @ViewBuilder func body(content: Content) -> some View {
        let sized = content.font(.system(size: large ? 14 : 13, weight: large ? .semibold : .medium)).modifier(ButtonSize(large: large))
        if main { sized.buttonStyle(.borderedProminent).tint(DG.blue) } else { sized.buttonStyle(.bordered) }
    }
}

private struct ButtonSize: ViewModifier {
    let large: Bool
    @ViewBuilder func body(content: Content) -> some View {
        if #available(macOS 14.0, *), !OldLook.on {
            content.controlSize(large ? .extraLarge : .large).buttonBorderShape(.capsule)
        } else { content.controlSize(large ? .large : .regular) }
    }
}

/// `EXFATDOCTOR_OLD=1`: what macOS 13 has not got is left out, to see on a newer Mac that nothing depends on it.
enum OldLook { static let on = DevHarness.active && DevHarness.env["EXFATDOCTOR_OLD"] != nil }

struct InkButtonStyle: PrimitiveButtonStyle {
    var large = true
    func makeBody(configuration: Configuration) -> some View { Button(configuration).modifier(SystemButton(main: true, large: large)) }
}

struct QuietButtonStyle: PrimitiveButtonStyle {
    var large = true
    func makeBody(configuration: Configuration) -> some View { Button(configuration).modifier(SystemButton(large: large)) }
}

extension PrimitiveButtonStyle where Self == InkButtonStyle {
    /// The one that goes on.
    static var ink: InkButtonStyle { InkButtonStyle() }
}

extension PrimitiveButtonStyle where Self == QuietButtonStyle {
    static var quiet: QuietButtonStyle { QuietButtonStyle() }
    /// Beside a line of a list.
    static var small: QuietButtonStyle { QuietButtonStyle(large: false) }
}
