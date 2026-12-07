// KotlinKit probes of the iOS side (Apache-2.0): Kotlin/Native's platform libraries (platform.Foundation,
// platform.UIKit), its runtime (Platform, GC, weak references) and kotlinx.coroutines on Darwin.
@file:OptIn(
    kotlinx.cinterop.ExperimentalForeignApi::class,
    kotlinx.cinterop.BetaInteropApi::class,
    kotlin.experimental.ExperimentalNativeApi::class,
    kotlin.native.runtime.NativeRuntimeApi::class,
)

package dev.orchard.kotlinkit

import kotlin.coroutines.EmptyCoroutineContext
import kotlin.native.Platform
import kotlin.native.ref.WeakReference
import kotlinx.cinterop.alloc
import kotlinx.cinterop.cstr
import kotlinx.cinterop.memScoped
import kotlinx.cinterop.ptr
import kotlinx.cinterop.readValue
import kotlinx.cinterop.useContents
import kotlinx.cinterop.value
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.joinAll
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.supervisorScope
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import platform.CoreGraphics.CGFloatVar
import platform.CoreGraphics.CGRectMake
import platform.Foundation.NSBundle
import platform.Foundation.NSDate
import platform.Foundation.NSDateFormatter
import platform.Foundation.NSDateFormatterLongStyle
import platform.Foundation.NSDateFormatterShortStyle
import platform.Foundation.NSJSONSerialization
import platform.Foundation.NSJSONWritingSortedKeys
import platform.Foundation.NSLocale
import platform.Foundation.NSNumber
import platform.Foundation.NSNumberFormatter
import platform.Foundation.NSNumberFormatterCurrencyStyle
import platform.Foundation.NSNumberFormatterSpellOutStyle
import platform.Foundation.NSString
import platform.Foundation.NSStringFromClass
import platform.Foundation.NSTemporaryDirectory
import platform.Foundation.NSTimeZone
import platform.Foundation.NSUTF8StringEncoding
import platform.Foundation.NSUUID
import platform.Foundation.create
import platform.Foundation.currentLocale
import platform.Foundation.dateWithTimeIntervalSince1970
import platform.Foundation.localeIdentifier
import platform.Foundation.decomposedStringWithCanonicalMapping
import platform.Foundation.stringWithContentsOfFile
import platform.Foundation.stringWithFormat
import platform.Foundation.timeZoneWithName
import platform.Foundation.uppercaseString
import platform.Foundation.writeToFile
import platform.UIKit.UIColor
import platform.UIKit.UIDevice
import platform.UIKit.UIFont
import platform.UIKit.UILabel
import platform.UIKit.UITraitCollection
import platform.UIKit.UIUserInterfaceIdiomPhone
import platform.UIKit.UIUserInterfaceStyle
import platform.UIKit.UIView
import platform.UIKit.resolvedColorWithTraitCollection
import platform.UIKit.systemBlueColor
import platform.darwin.NSObject

/** A Kotlin subclass of an Objective-C class. */
class Pet(private val name: String) : NSObject() {
    override fun description(): String = "Pet($name)"
}

/** Swift's way to a Pet: the Objective-C header exports no initializer with arguments for a subclass of NSObject. */
fun makePet(name: String): Pet = Pet(name)

private fun components(color: UIColor): List<String> = memScoped {
    val r = alloc<CGFloatVar>()
    val g = alloc<CGFloatVar>()
    val b = alloc<CGFloatVar>()
    val a = alloc<CGFloatVar>()
    val ok = color.getRed(r.ptr, g.ptr, b.ptr, a.ptr)
    listOf(ok.toString()) + listOf(r.value, g.value, b.value, a.value).map { ((it * 1e6).toLong() / 1e6).toString() }
}

/** The iOS probes; call on the main thread (UIKit). With a [sink], each one is handed over as soon as it is computed. */
fun iosProbes(sink: ((ProbeValue) -> Unit)?): List<ProbeValue> {
    val p = ProbeList(sink)
    val kit = WorkoutKit()

    p.run("native.platform") {
        listOf(Platform.osFamily.name, Platform.cpuArchitecture.name, Platform.isDebugBinary.toString(),
            Platform.isLittleEndian.toString(), Platform.canAccessUnaligned.toString())
    }
    p.run("info.native.processors") { Platform.getAvailableProcessors() }
    p.run("native.programName") { Platform.programName }
    p.run("native.weakReference") {
        val o = Any()
        val w = WeakReference(o)
        (w.get() === o).toString()
    }
    p.run("native.gc") {
        kotlin.native.runtime.GC.collect()
        "collected"
    }

    // platform.Foundation from Kotlin.
    p.run("foundation.dateFormatter") {
        val f = NSDateFormatter()
        f.locale = NSLocale(localeIdentifier = "en_US_POSIX")
        f.timeZone = NSTimeZone.timeZoneWithName("UTC")!!
        f.dateFormat = "yyyy-MM-dd'T'HH:mm:ss.SSSZZZZZ EEEE"
        f.stringFromDate(NSDate.dateWithTimeIntervalSince1970(1_700_000_000.5))
    }
    p.run("foundation.dateStyles") {
        listOf("fr_FR", "de_DE", "ja_JP").map { id ->
            val f = NSDateFormatter()
            f.locale = NSLocale(localeIdentifier = id)
            f.timeZone = NSTimeZone.timeZoneWithName("Europe/Paris")!!
            f.dateStyle = NSDateFormatterLongStyle
            f.timeStyle = NSDateFormatterShortStyle
            f.stringFromDate(NSDate.dateWithTimeIntervalSince1970(1_700_000_000.0))
        }
    }
    p.run("foundation.numberFormatter") {
        val currency = NSNumberFormatter()
        currency.numberStyle = NSNumberFormatterCurrencyStyle
        currency.locale = NSLocale(localeIdentifier = "fr_FR")
        val spell = NSNumberFormatter()
        spell.numberStyle = NSNumberFormatterSpellOutStyle
        spell.locale = NSLocale(localeIdentifier = "en_US")
        listOf(currency.stringFromNumber(NSNumber(1234567.891)), spell.stringFromNumber(NSNumber(4321)))
    }
    p.run("foundation.stringWithFormat") {
        @Suppress("CAST_NEVER_SUCCEEDS")
        val obj = "obj" as NSString
        NSString.stringWithFormat("%05.2f|%@|%d|%x|%s", 3.14159, obj, 42, 255, "c".cstr)
    }
    p.run("foundation.nsstring") {
        @Suppress("CAST_NEVER_SUCCEEDS")
        val ns = "héllo 😀" as NSString
        listOf(ns.length.toString(), ns.uppercaseString, ns.decomposedStringWithCanonicalMapping.length.toString())
    }
    p.run("foundation.json") {
        val data = NSJSONSerialization.dataWithJSONObject(mapOf("b" to 2, "a" to listOf(1, "x", true), "c" to 1.5),
            NSJSONWritingSortedKeys, null)
        data?.let { NSString.create(data = it, encoding = NSUTF8StringEncoding)?.toString() }
    }
    p.run("foundation.uuid") { NSUUID(uUIDString = "e621e1f8-c36c-495a-93fc-0c247a3e6e5f").UUIDString }
    p.run("foundation.locale") { NSLocale.currentLocale.localeIdentifier }
    p.run("foundation.bundle") { NSBundle.mainBundle.bundleIdentifier }
    p.run("foundation.file") {
        val path = NSTemporaryDirectory() + "kotlinkit-probe.txt"
        @Suppress("CAST_NEVER_SUCCEEDS")
        val written = ("ligne 1\nzwei ✓" as NSString).writeToFile(path, true, NSUTF8StringEncoding, null)
        listOf(written.toString(), NSString.stringWithContentsOfFile(path, NSUTF8StringEncoding, null).toString())
    }
    p.run("objc.subclass") { listOf(Pet("Rex").description(), NSStringFromClass(Pet("Rex").`class`()!!)) }

    // platform.UIKit from Kotlin.
    p.run("uikit.device") {
        val d = UIDevice.currentDevice
        listOf(d.systemName, d.model, (d.userInterfaceIdiom == UIUserInterfaceIdiomPhone).toString())
    }
    p.run("info.uikit.systemVersion") { UIDevice.currentDevice.systemVersion }
    p.run("uikit.color.rgb") { components(UIColor.colorWithRed(0.2, 0.4, 0.6, 1.0)) }
    p.run("uikit.color.systemBlue") {
        val light = UITraitCollection.traitCollectionWithUserInterfaceStyle(UIUserInterfaceStyle.UIUserInterfaceStyleLight)
        val dark = UITraitCollection.traitCollectionWithUserInterfaceStyle(UIUserInterfaceStyle.UIUserInterfaceStyleDark)
        components(UIColor.systemBlueColor.resolvedColorWithTraitCollection(light)) +
            components(UIColor.systemBlueColor.resolvedColorWithTraitCollection(dark))
    }
    p.run("uikit.font") {
        val f = UIFont.systemFontOfSize(17.0)
        listOf(f.pointSize.toString(), f.familyName, f.fontName)
    }
    p.run("uikit.label") {
        val l = UILabel()
        l.text = "Kotlin on iOS"
        l.font = UIFont.systemFontOfSize(17.0)
        l.intrinsicContentSize.useContents { listOf(width.toString(), height.toString()) }
    }
    p.run("uikit.view") {
        val v = UIView(frame = CGRectMake(0.0, 0.0, 100.0, 50.0))
        val child = UIView(frame = CGRectMake(10.0, 10.0, 20.0, 20.0))
        v.addSubview(child)
        listOf(v.subviews.size.toString(), v.bounds.useContents { "${size.width}x${size.height}" },
            child.convertPoint(child.bounds.useContents { origin.readValue() }, toView = v).useContents { "$x,$y" })
    }

    // kotlinx.coroutines on Darwin.
    p.run("coroutines.runBlocking") { runBlocking { kit.parallelSum(20) } }
    p.run("coroutines.timeout") { runBlocking { kit.timeoutMessage() } }
    p.run("coroutines.channel") {
        runBlocking {
            val ch = Channel<Int>(2)
            launch {
                for (i in 1..5) ch.send(i * i)
                ch.close()
            }
            buildList { for (v in ch) add(v) }
        }
    }
    p.run("coroutines.mutex") {
        runBlocking(Dispatchers.Default) {
            val m = Mutex()
            var c = 0
            (1..50).map { launch { repeat(20) { m.withLock { c++ } } } }.joinAll()
            c
        }
    }
    p.run("coroutines.cancellation") {
        runBlocking {
            var cleaned = false
            val job = launch {
                try {
                    delay(10_000)
                } finally {
                    cleaned = true
                }
            }
            delay(5)
            job.cancelAndJoin()
            listOf(job.isCancelled.toString(), cleaned.toString())
        }
    }
    p.run("coroutines.supervisor") {
        runBlocking {
            supervisorScope {
                val d = async<Int> { throw IllegalStateException("child failed") }
                try {
                    d.await().toString()
                } catch (e: IllegalStateException) {
                    "caught: ${e.message}"
                }
            }
        }
    }
    p.run("coroutines.mainImmediate") { Dispatchers.Main.immediate.isDispatchNeeded(EmptyCoroutineContext).toString() }
    return p.items
}
