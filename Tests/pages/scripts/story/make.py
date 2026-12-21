#!/usr/bin/env python3
"""make.py PROJECT OUT: a copy of the app's sources in OUT (Package.swift and Sources), with Story.swift in it.  The project is only read."""
import filecmp, os, shutil, sys
P, O = sys.argv[1], sys.argv[2]
H = os.path.dirname(os.path.abspath(__file__))


def put(a, b, change=None):
    os.makedirs(os.path.dirname(b), exist_ok=True)
    if change is None:
        if not (os.path.exists(b) and filecmp.cmp(a, b, shallow=False)):
            shutil.copy2(a, b)
        return
    t = open(a, encoding="utf-8").read()
    for old, new in change:
        assert t.count(old) == 1, "%s has changed: %r is there %d times" % (a, old, t.count(old))
        t = t.replace(old, new)
    if not (os.path.exists(b) and open(b, encoding="utf-8").read() == t):
        open(b, "w", encoding="utf-8").write(t)


CHANGES = {
    "DevHarness.swift": [("        let times = (env[\"EXFATDOCTOR_AT\"]", "        if env[\"EXFATDOCTOR_STORY\"] != nil { Task { @MainActor in story(dir) }; return }\n        let times = (env[\"EXFATDOCTOR_AT\"]"),
                         ("private static func draw(", "static func draw(")],
    "Shell.swift": [("if let w = NSApp.keyWindow, let s = w.screen,",
                     "if let w = NSApp.keyWindow ?? (DevHarness.env[\"STORY_KEY\"] != nil ? NSApp.windows.first { $0.identifier?.rawValue.hasPrefix(\"main\") ?? false } : nil), let s = w.screen,"),
                    ("        isShown = opens\n    }\n",
                     "        if DevHarness.env[\"STORY_STILL\"] != nil {\n            var t = Transaction(); t.disablesAnimations = true\n            withTransaction(t) { isShown = opens }\n            return\n        }\n        isShown = opens\n    }\n")]}
there = set()
put(P + "/Package.swift", O + "/Package.swift")
for d, _, files in os.walk(P + "/Sources"):
    for f in files:
        if f.endswith(".swift"):
            rel = os.path.relpath(os.path.join(d, f), P)
            there.add(rel)
            put(P + "/" + rel, O + "/" + rel, CHANGES.get(f) if "ExFATDoctorApp" in rel else None)
there.add("Sources/ExFATDoctorApp/Story.swift")
put(H + "/Story.swift", O + "/Sources/ExFATDoctorApp/Story.swift")
for d, _, files in os.walk(P + "/Tests"):
    for f in files:
        if f.endswith(".swift"):
            put(os.path.join(d, f), O + "/" + os.path.relpath(os.path.join(d, f), P))
old = [os.path.relpath(os.path.join(d, f), O) for d, _, files in os.walk(O + "/Sources") for f in files if f.endswith(".swift")]
old = [r for r in old if r not in there]
for r in old:                                                            # (the project does not have these any more)
    os.makedirs(O + "/aside", exist_ok=True)
    os.rename(O + "/" + r, O + "/aside/" + os.path.basename(r))
print("the sources are in", O)
