// swift-tools-version:5.9
import PackageDescription

// The app's own sources (copies made by sync.sh, App.swift left out), driven by PageTest without a window.
let package = Package(
    name: "Pages",
    platforms: [.macOS(.v13)],
    targets: [
        .target(name: "ExFATCore", path: "Sources/ExFATCore"),
        .executableTarget(name: "exfat-doctor", dependencies: ["ExFATCore"], path: "Sources/exfat-doctor"),
        .executableTarget(name: "PageTest", dependencies: ["ExFATCore"], path: "Sources/PageTest")
    ]
)
