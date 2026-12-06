// The same plugin, library versions and framework settings as a typical KMP app core (Kotlin 2.4.21, coroutines,
// serialization, datetime; a static framework with the suspend-function thread restriction lifted).
plugins {
    kotlin("multiplatform") version "2.4.21"
    kotlin("plugin.serialization") version "2.4.21"
}

group = "dev.orchard.bench"
version = "1.0.0"

kotlin {
    listOf(iosArm64(), iosSimulatorArm64()).forEach { target ->
        target.binaries.framework {
            baseName = "KotlinKitCore"
            isStatic = true
            binaryOption("objcExportSuspendFunctionLaunchThreadRestriction", "none")
        }
        // The same code as a dynamic framework: built for binary parity only, not linked by the app.
        target.binaries.framework("Dynamic") {
            baseName = "KotlinKitCoreDynamic"
            isStatic = false
            binaryOption("objcExportSuspendFunctionLaunchThreadRestriction", "none")
        }
    }

    compilerOptions {
        optIn.add("kotlin.time.ExperimentalTime")
    }

    sourceSets {
        commonMain.dependencies {
            implementation("org.jetbrains.kotlinx:kotlinx-coroutines-core:1.11.0")
            implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.12.0")
            implementation("org.jetbrains.kotlinx:kotlinx-datetime:0.8.0")
        }
    }
}
