// KotlinKit's Kotlin Multiplatform core (Apache-2.0): built by Gradle into KotlinKitCore.framework, which the SwiftUI
// host app links (the Xcode project's "Build KotlinKitCore (Kotlin)" phase runs embedAndSignAppleFrameworkForXcode).
pluginManagement {
    repositories {
        gradlePluginPortal()
        mavenCentral()
    }
}

dependencyResolutionManagement {
    repositories {
        mavenCentral()
    }
}

rootProject.name = "KotlinKitCore"
