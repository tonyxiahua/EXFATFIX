// swift-tools-version:5.10
// exFAT 硬盘医生 / ExFAT Doctor
// Finds, explains and safely gets data off exFAT disks larger than 16 TiB that macOS' exFAT driver mishandles.
import PackageDescription

let package = Package(
    name: "ExFATDoctor",
    platforms: [.macOS(.v13)],
    products: [
        .executable(name: "exfat-doctor", targets: ["exfat-doctor"]),
        .executable(name: "ExFATDoctorApp", targets: ["ExFATDoctorApp"]),
    ],
    targets: [
        .target(
            name: "ExFATCore",
            path: "Sources/ExFATCore",
            linkerSettings: [.linkedFramework("IOKit")]
        ),
        .executableTarget(name: "exfat-doctor", dependencies: ["ExFATCore"], path: "Sources/exfat-doctor"),
        .executableTarget(name: "ExFATDoctorApp", dependencies: ["ExFATCore"], path: "Sources/ExFATDoctorApp"),
        .testTarget(name: "ExFATCoreTests", dependencies: ["ExFATCore"], path: "Tests/ExFATCoreTests"),
    ]
)
