/*
 * orchard: the "Xcode" Kotlin/Native looks for, on a Linux host. Apache-2.0, part of orchard (orchard/kotlin).
 *
 * Kotlin/Native finds Apple's SDK and linker through Xcode.findCurrent(), which runs /usr/bin/xcrun on a Mac. On Linux,
 * `ios kotlin install` adds this class to the compiler and makes Xcode.defaultCurrent() try it first. It describes the
 * same parts of an Xcode installation from a properties file:
 *   - the SDKs: Apple's, from the Darwin SDK bundle that `x86sim dev setup sdk --xip Xcode.xip` unpacks from the user's
 *     Xcode.xip (never redistributed);
 *   - the toolchain: a directory laid out like XcodeDefault.xctoolchain/usr, whose bin/ld, bin/libtool, bin/dsymutil...
 *     run LLVM's Mach-O tools (ld64.lld, llvm-libtool-darwin) and whose lib/clang is Apple's compiler-rt from that SDK.
 * The file is ORCHARD_KOTLIN_XCODE, else konan/orchard-xcode.properties next to the compiler's lib/ directory.
 */
package org.jetbrains.kotlin.konan.target

import java.io.File
import java.util.Properties

internal class OrchardLinuxXcode(private val properties: Properties, private val source: File) : Xcode {
    private fun value(key: String): String =
        properties.getProperty(key)?.takeIf { it.isNotBlank() }
            ?: error("orchard: '$key' is not set in $source (ios kotlin install writes it)")

    override val toolchain: String get() = value("toolchain")
    override val additionalTools: String get() = value("additionalTools")
    override val simulatorRuntimes: String get() = properties.getProperty("simulatorRuntimes") ?: "{\"runtimes\": []}"
    override val macosxSdk: String get() = value("macosxSdk")
    override val iphoneosSdk: String get() = value("iphoneosSdk")
    override val iphonesimulatorSdk: String get() = value("iphonesimulatorSdk")
    override val appletvosSdk: String get() = value("appletvosSdk")
    override val appletvsimulatorSdk: String get() = value("appletvsimulatorSdk")
    override val watchosSdk: String get() = value("watchosSdk")
    override val watchsimulatorSdk: String get() = value("watchsimulatorSdk")
    override val version: XcodeVersion
        get() = XcodeVersion.parse(value("version")) ?: error("orchard: cannot parse the Xcode version in $source")

    companion object {
        fun find(): Xcode? {
            if (!HostManager.hostIsLinux) return null
            val file = System.getenv("ORCHARD_KOTLIN_XCODE")?.takeIf { it.isNotBlank() }?.let(::File) ?: besideCompiler() ?: return null
            if (!file.isFile) return null
            val properties = Properties()
            file.inputStream().use { properties.load(it) }
            return OrchardLinuxXcode(properties, file)
        }

        // <distribution>/konan/lib/kotlin-native-compiler-embeddable.jar -> <distribution>/konan/orchard-xcode.properties
        private fun besideCompiler(): File? = try {
            val jar = File(OrchardLinuxXcode::class.java.protectionDomain.codeSource.location.toURI())
            jar.parentFile?.parentFile?.resolve("orchard-xcode.properties")
        } catch (e: Exception) {
            null
        }
    }
}
