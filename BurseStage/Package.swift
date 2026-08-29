// swift-tools-version: 6.0
import PackageDescription

// SPM rather than an Xcode project on purpose. The Mini has no GUI session
// available over ssh, and an .xcodeproj is a merge-conflict machine for a
// one-target app. build.sh compiles this and assembles the .app bundle by
// hand, the same way JarvisAgent.app is put together.
let package = Package(
    name: "BurseStage",
    platforms: [.macOS(.v14)],
    targets: [
        .executableTarget(
            name: "BurseStage",
            path: "Sources/BurseStage"
        )
    ]
)
