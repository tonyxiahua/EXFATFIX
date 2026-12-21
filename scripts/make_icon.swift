// make_icon.swift OUT.iconset - draws the app icon (a hard disk with a pulse line) at every size macOS needs.
// Run: swift scripts/make_icon.swift build/AppIcon.iconset && iconutil -c icns build/AppIcon.iconset
import AppKit

let out = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "AppIcon.iconset"
try? FileManager.default.createDirectory(atPath: out, withIntermediateDirectories: true)

func color(_ r: Double, _ g: Double, _ b: Double, _ a: Double = 1) -> NSColor {
    NSColor(srgbRed: r / 255, green: g / 255, blue: b / 255, alpha: a)
}

func render(_ px: Int) -> Data {
    let s = CGFloat(px)
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8, samplesPerPixel: 4,
                               hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    NSGraphicsContext.current?.imageInterpolation = .high

    // background tile (macOS icon grid: about 80 % of the canvas)
    let inset = s * 0.098
    let tile = NSRect(x: inset, y: inset, width: s - 2 * inset, height: s - 2 * inset)
    let tilePath = NSBezierPath(roundedRect: tile, xRadius: tile.width * 0.225, yRadius: tile.width * 0.225)
    let shadow = NSShadow()
    shadow.shadowColor = color(0, 0, 0, 0.28)
    shadow.shadowBlurRadius = s * 0.02
    shadow.shadowOffset = NSSize(width: 0, height: -s * 0.008)
    NSGraphicsContext.saveGraphicsState()
    shadow.set()
    NSGradient(starting: color(38, 166, 255), ending: color(16, 84, 214))!.draw(in: tilePath, angle: -90)
    NSGraphicsContext.restoreGraphicsState()

    // the disk
    let dw = tile.width * 0.66, dh = tile.height * 0.34
    let disk = NSRect(x: tile.midX - dw / 2, y: tile.minY + tile.height * 0.16, width: dw, height: dh)
    let diskPath = NSBezierPath(roundedRect: disk, xRadius: dh * 0.22, yRadius: dh * 0.22)
    NSGradient(starting: color(255, 255, 255), ending: color(222, 232, 245))!.draw(in: diskPath, angle: -90)
    // a groove and two lights
    let groove = NSBezierPath()
    groove.move(to: NSPoint(x: disk.minX + dw * 0.08, y: disk.minY + dh * 0.3))
    groove.line(to: NSPoint(x: disk.maxX - dw * 0.08, y: disk.minY + dh * 0.3))
    groove.lineWidth = max(1, s * 0.006)
    color(150, 170, 200).setStroke()
    groove.stroke()
    for (k, c) in [(0, color(52, 199, 89)), (1, color(150, 170, 200))] {
        let r = dh * 0.075
        let cx = disk.maxX - dw * 0.1 - CGFloat(k) * r * 3.2
        let dot = NSBezierPath(ovalIn: NSRect(x: cx - r, y: disk.minY + dh * 0.13 - r / 2, width: 2 * r, height: 2 * r))
        c.setFill()
        dot.fill()
    }

    // the pulse line above the disk
    let base = disk.maxY + tile.height * 0.17
    let x0 = tile.minX + tile.width * 0.14, x1 = tile.maxX - tile.width * 0.14
    let w = x1 - x0
    let pts: [(CGFloat, CGFloat)] = [(0, 0), (0.30, 0), (0.38, 0.07), (0.46, -0.10), (0.55, 0.17), (0.63, -0.05), (0.70, 0), (1, 0)]
    let pulse = NSBezierPath()
    for (i, p) in pts.enumerated() {
        let pt = NSPoint(x: x0 + w * p.0, y: base + tile.height * p.1)
        if i == 0 { pulse.move(to: pt) } else { pulse.line(to: pt) }
    }
    pulse.lineWidth = max(1.5, s * 0.035)
    pulse.lineCapStyle = .round
    pulse.lineJoinStyle = .round
    NSColor.white.setStroke()
    pulse.stroke()

    NSGraphicsContext.restoreGraphicsState()
    return rep.representation(using: .png, properties: [:])!
}

let sizes: [(String, Int)] = [("icon_16x16", 16), ("icon_16x16@2x", 32), ("icon_32x32", 32), ("icon_32x32@2x", 64),
                              ("icon_128x128", 128), ("icon_128x128@2x", 256), ("icon_256x256", 256),
                              ("icon_256x256@2x", 512), ("icon_512x512", 512), ("icon_512x512@2x", 1024)]
for (name, px) in sizes {
    try! render(px).write(to: URL(fileURLWithPath: out).appendingPathComponent(name + ".png"))
}
print("wrote \(sizes.count) images to \(out)")
