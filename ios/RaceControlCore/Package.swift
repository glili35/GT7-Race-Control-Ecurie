// swift-tools-version:5.9
// Cœur du poste pilote iOS : mêmes règles que mobile/core (Kotlin) et le poste PC.
import PackageDescription

let package = Package(
    name: "RaceControlCore",
    platforms: [.iOS(.v16), .macOS(.v13)],
    products: [
        .library(name: "RaceControlCore", targets: ["RaceControlCore"]),
        .executable(name: "rc-interop", targets: ["rc-interop"]),
    ],
    targets: [
        .target(name: "RaceControlCore"),
        .executableTarget(name: "rc-interop", dependencies: ["RaceControlCore"]),
        .testTarget(name: "RaceControlCoreTests", dependencies: ["RaceControlCore"]),
    ]
)
