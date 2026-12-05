// swift-tools-version: 5.9
// LocalKit: a local package used by the Packages corpus app. A Swift target that depends on a C target
// (CLocalMath, public header in include/) and ships processed resources (Bundle.module).

import PackageDescription

let package = Package(
    name: "LocalKit",
    platforms: [.iOS(.v17)],
    products: [
        .library(name: "LocalKit", targets: ["LocalKit"]),
    ],
    targets: [
        .target(name: "CLocalMath"),
        .target(
            name: "LocalKit",
            dependencies: ["CLocalMath"],
            resources: [.process("Resources")]
        ),
    ]
)
