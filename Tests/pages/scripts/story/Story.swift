import SwiftUI
import AppKit
import ExFATCore

/// Only in the test copy that make.py makes: somebody works the real window with the mouse, as a story says, line by line.
///
///   see TEXT | SECONDS     waits until this is to be read (or heard) on the page, else the story is wrong; "not TEXT": until it is not
///   click NAME             presses what is called so, or begins so: a button, a link, a line that unfolds, a disk in the sidebar
///   pic NAME  say          a picture of the window; everything that VoiceOver would find in it
///   run COMMAND  rest N    a line for the shell (the faults of the made-up disks are in $VM_FAULTS); wait so many seconds
///   frame X Y W H  key     the window's place; the window comes to the front, as if somebody worked with it
///
/// STORY_KEY=1: the window counts as the one in front (with a locked screen none does).  STORY_STILL=1: the details open without a movement (AppKit's does not
/// come to its end while the screen is locked).

extension DevHarness {
    struct Thing { var role = "", name = "", frame = NSRect.zero, isOn = true }

    /// Everything that VoiceOver would find in the window, with its place on the screen.
    @MainActor static func things(_ x: Any, _ n: Int = 0, _ out: inout [Thing]) {
        guard n < 70, let o = x as? NSObject else { return }
        func get(_ k: String) -> Any? { o.responds(to: NSSelectorFromString(k)) ? o.value(forKey: k) : nil }
        let role = get("accessibilityRole") as? String ?? ""
        let names = [get("accessibilityLabel"), get("accessibilityTitle"), get("accessibilityValue")].map { $0.map { ($0 as? NSAttributedString)?.string ?? "\($0)" } }.compactMap { $0 }.filter { !$0.isEmpty }
        let frame = (get("accessibilityFrame") as? NSValue)?.rectValue ?? .zero
        let on = o.responds(to: NSSelectorFromString("isAccessibilityEnabled")) ? (o.value(forKey: "accessibilityEnabled") as? Bool ?? true) : true
        if env["STORY_MENU"] != nil, role == "AXMenuButton" || role == "AXPopUpButton" {
            print("        MENU \(type(of: o)) label=\(get("accessibilityLabel") ?? "nil") title=\(get("accessibilityTitle") ?? "nil") value=\(get("accessibilityValue") ?? "nil") help=\(get("accessibilityHelp") ?? "nil")")
            let names = NSSelectorFromString("accessibilityAttributeNames"), value = NSSelectorFromString("accessibilityAttributeValue:")
            if o.responds(to: names), let l = o.perform(names)?.takeUnretainedValue() as? [String] {
                for a in l where ["AXDescription", "AXTitle", "AXHelp", "AXValue", "AXRoleDescription", "AXTitleUIElement", "AXChildren"].contains(a) { print("             \(a) = \(o.perform(value, with: a)?.takeUnretainedValue() ?? "nil" as NSString)") }
            }
        }
        if !names.isEmpty || ["AXButton", "AXMenuButton", "AXPopUpButton", "AXCheckBox", "AXRadioButton", "AXLink", "AXImage", "AXMenu"].contains(role) { out.append(Thing(role: role, name: names.joined(separator: " / "), frame: frame, isOn: on)) } else if env["STORY_ALL"] != nil { print("        [\(type(of: o))] \(role) \(frame)") }
        if let t = o as? NSTableView, let w = t.window {
            for r in 0 ..< t.numberOfRows {
                var l: [Thing] = []
                func look(_ v: NSView) { if String(describing: type(of: v)).contains("Hosting") { for c in v.accessibilityChildren() ?? [] { things(c, n + 1, &l) } } else { v.subviews.forEach(look) } }
                if let v = t.rowView(atRow: r, makeIfNecessary: true) { look(v) }
                let f = w.convertToScreen(t.convert(t.rect(ofRow: r), to: nil))
                out.append(Thing(role: "AXRow", name: l.map { $0.name }.joined(separator: " · "), frame: f, isOn: t.selectedRow == r))
            }
            return
        }
        for c in get("accessibilityChildren") as? [Any] ?? [] { things(c, n + 1, &out) }
    }
    @MainActor static func all(_ w: NSWindow) -> [Thing] {
        var l: [Thing] = []
        things(w, 0, &l)
        func views(_ v: NSView) { if String(describing: type(of: v)).contains("Hosting") || v is NSControl || v is NSTableView { for c in v.accessibilityChildren() ?? [] { things(c, 1, &l) } }; v.subviews.forEach(views) }
        if l.count < 3, let r = w.contentView?.superview { views(r) }
        return l
    }
    /// What there is, and how it is nested (to see how the tree can be read from inside).
    @MainActor static func dump(_ x: Any, _ n: Int = 0) {
        guard n < 14, let o = x as? NSObject else { return }
        let c = (o.responds(to: NSSelectorFromString("accessibilityChildren")) ? o.value(forKey: "accessibilityChildren") as? [Any] : nil)
        print(String(repeating: " ", count: n) + String(describing: type(of: o)).prefix(90), "children:", c?.count ?? -1)
        (c ?? []).prefix(12).forEach { dump($0, n + 1) }
        if let v = o as? NSView, (c ?? []).isEmpty { v.subviews.prefix(12).forEach { dump($0, n + 1) } }
    }

    /// A click as it comes from the window server: down, and a moment later up.
    @MainActor static func click(_ p: NSPoint, _ w: NSWindow) {
        let q = w.convertPoint(fromScreen: p), t = ProcessInfo.processInfo.systemUptime
        for (i, k) in [NSEvent.EventType.leftMouseDown, .leftMouseUp].enumerated() {
            guard let e = NSEvent.mouseEvent(with: k, location: q, modifierFlags: [], timestamp: t + Double(i) * 0.08, windowNumber: w.windowNumber, context: nil, eventNumber: i, clickCount: 1, pressure: i == 0 ? 1 : 0) else { continue }
            DispatchQueue.main.asyncAfter(deadline: .now() + Double(i) * 0.08) { NSApp.postEvent(e, atStart: false) }
        }
    }

    /// EXFATDOCTOR_STORY: lines  see TEXT [| SECONDS]   not TEXT   click NAME   pic NAME   say   run COMMAND
    @MainActor static func story(_ dir: String) {
        if let a = env["ASK"] { CLIRun.asker = a }
        // (SwiftUI makes the tree for VoiceOver only when somebody seems to need it)
        NSApp.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        NSApp.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXManualAccessibility"))
        let lines = try! String(contentsOfFile: env["EXFATDOCTOR_STORY"]!, encoding: .utf8).split(separator: "\n").map(String.init).filter { !$0.hasPrefix("#") }
        setvbuf(stdout, nil, _IOLBF, 0)
        Task { @MainActor in
            func sleep(_ s: Double) async { try? await Task.sleep(nanoseconds: UInt64(s * 1e9)) }
            func window() -> NSWindow? {
                let l = NSApp.windows.filter { $0.isVisible && $0.styleMask.contains(.titled) && $0.sheetParent == nil }
                return l.first { $0.identifier?.rawValue.hasPrefix("main") ?? false }
            }
            /// the sheet, if one is open, else the window
            func top() -> NSWindow? { window().map { $0.attachedSheet ?? $0 } }
            await sleep(3)
            var wrong = 0
            func place(_ o: CGPoint?, _ z: CGSize?) { if let w = window() { var f = w.frame; if let z { f.size = z }; if let o { f.origin = o }; w.setFrame(f, display: true); w.makeKey() } }
            for l in lines {
                let p = l.split(separator: " ", maxSplits: 1).map(String.init), x = p.count > 1 ? p[1] : ""
                let a = x.components(separatedBy: " | "), what = a[0], limit = a.count > 1 ? Double(a[1]) ?? 30 : 30
                guard let w = top() else { print("no window"); exit(3) }
                switch p[0] {
                case "see", "not":
                    let t = Date(); var ok = false
                    repeat {
                        ok = all(top() ?? w).contains { $0.name.contains(what) } == (p[0] == "see")
                        if !ok { await sleep(0.2) }
                    } while !ok && Date().timeIntervalSince(t) < limit
                    print("\(ok ? "  ok   " : "  WRONG")  \(p[0]) “\(what)”  after \(String(format: "%.1f", Date().timeIntervalSince(t))) s")
                    if !ok { wrong += 1; for t in all(top() ?? w) { print("           \(t.role) \(t.isOn ? "" : "(off) ")\(t.name.prefix(120))  \(t.frame)") } }
                case "click":
                    await sleep(0.4)
                    let l = all(w).filter { ["AXButton", "AXLink", "AXMenuButton", "AXPopUpButton", "AXCheckBox", "AXRadioButton", "AXStaticText", "AXCell", "AXRow", "AXDisclosureTriangle"].contains($0.role) && ($0.name == what || $0.name.hasPrefix(what)) && $0.frame.width > 1 }
                    let rank = ["AXButton", "AXLink", "AXRadioButton", "AXCheckBox", "AXMenuButton", "AXPopUpButton"]
                    guard let b = l.min(by: { (rank.firstIndex(of: $0.role) ?? 9, $0.name.count) < (rank.firstIndex(of: $1.role) ?? 9, $1.name.count) }) else {
                        print("  WRONG  click “\(what)”: not there"); wrong += 1
                        for t in all(w) { print("           \(t.role) \(t.isOn ? "" : "(off) ")\(t.name.prefix(120))  \(t.frame)") }
                        continue
                    }
                    let m = NSPoint(x: b.frame.midX, y: b.frame.midY)
                    print("  click  “\(what)” (\(b.role)\(b.isOn ? "" : ", off")) at \(Int(m.x - w.frame.minX)),\(Int(w.frame.maxY - m.y)) of the window")
                    click(m, w)
                    await sleep(0.5)
                case "dump": dump(w); if let r = w.contentView?.superview { dump(r) }
                case "say": for t in all(w) { print("           \(t.role) \(t.isOn ? "" : "(off) ")\(t.name.prefix(160))  \(t.frame)") }
                case "pic":
                    if let m = window(), let v = m.contentView?.superview { draw(v, (dir as NSString).appendingPathComponent(what + ".png")) }
                case "run":
                    let q = Process(); q.executableURL = URL(fileURLWithPath: "/bin/sh"); q.arguments = ["-c", what]; try? q.run(); q.waitUntilExit()
                case "frame":       // frame X Y WIDTH HEIGHT
                    let n = what.split(separator: " ").compactMap { Double($0) }
                    if n.count == 4 { place(CGPoint(x: n[0], y: n[1]), CGSize(width: n[2], height: n[3])) }
                    print("  the window is at \(w.frame), key: \(w.isKeyWindow), screen: \(w.screen?.visibleFrame ?? .zero)")
                case "key":         // keyWindow is only there when the app is in front
                    NSApp.setActivationPolicy(.accessory); w.makeKeyAndOrderFront(nil); print("  key window: \(NSApp.keyWindow != nil)")
                case "rest": await sleep(Double(what) ?? 1)
                default: print("? \(l)")
                }
            }
            print("the story is over: \(wrong) wrong")
            AppModel.shared.stopAll()
            exit(wrong > 0 ? 1 : 0)
        }
    }
}
